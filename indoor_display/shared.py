# shared.py - settings, shared state, logging and time helpers for the CYD home display
# (split out of main.py so no single module is large to compile on the board)

import time
import json
import gc
from array import array
from machine import WDT, reset
import ntptime
from mqtt_stream import StreamClient as MQTTClient, PointsParser

import wifi
import config

# Defaults for settings that older config.py files don't have
for _k, _v in (("NWS_STATION", "KCGS"),
               ("NWS_INTERVAL_S", 600), ("NWS_USER_AGENT", "th_monitor CYD home display"),
               ("TOPIC_RADON_STATE", b"radoneye_state"),
               ("TOPIC_RADON_HISTORY", b"radoneye_history"),
               ("HVAC_ZONES", ("attic", "crawlspace"))):
    if not hasattr(config, _k):
        setattr(config, _k, _v)

DEBUG = True               # print progress to the serial terminal
WDT_MS = 120_000           # reboot if the main loop stalls for 2 min

OUT_STALE_S = 2 * 3600     # NWS observation older than this: grey (stations report hourly)
OUT_GAP_S = 3 * 3600       # break the outdoor chart lines across longer gaps
NWS_RETRY_S = 60           # retry a failed NWS read after this
# A TLS handshake (MQTT broker, NWS) needs this much system RAM: total free and largest
# free block. Below it the handshake can hang, so the connection isn't attempted.
TLS_MIN_FREE = 45000
TLS_MIN_BLOCK = 28000
GC_THRESHOLD = 8192        # collect garbage after this many bytes are allocated
RADON_STALE_S = 25 * 60
HVAC_STALE_S = 5 * 60
RADON_GAP_S = 1500
REDRAW_S = 60              # slide chart windows, re-check staleness
PING_S = 30                # MQTT keepalive ping
WIFI_RESET_AFTER = 3       # consecutive MQTT failures before restarting WiFi
REBOOT_AFTER = 8           # consecutive MQTT failures before rebooting the board
DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")   # gmtime weekday: Mon = 0


# MicroPython on ESP32 may count time from 2000-01-01; MQTT timestamps are Unix (1970)
EPOCH_DIFF = 946684800 if time.gmtime(0)[0] == 2000 else 0

VIEWS = ("outdoor", "radon") + tuple(config.HVAC_ZONES)
view = [0]

status_txt = ["starting"]
dirty = {"all": True, "value": False, "chart": False}

# Compact storage (arrays, not lists of floats) to leave heap for TLS
# Histories: the arrays named with "_" are kept and overwritten in place on each update
# (no new allocations); "ts"/"v"/... are memoryview slices of them, as long as the data.
outdoor = {"t": None, "rh": None, "obs": 0, "fetched": 0, "station": "", "name": "",
           "oom": False, "ts": array("l"), "v": array("f"), "h": array("f")}   # v = F, h = RH %
radon = {"pci": None, "uptime": None, "at": 0, "ts": array("l"), "v": array("f"),
         "_ts": array("l"), "_v": array("f")}
hvac = {z: {"state": None, "ts": array("l"), "t": array("f"), "wet": bytearray(), "interval": 1800,
            "_ts": array("l"), "_t": array("f"), "_wet": bytearray()}
        for z in config.HVAC_ZONES}


def log(*a):
    if DEBUG:
        print("[%8d ms, %6d B free]" % (time.ticks_ms(), gc.mem_free()), *a)


def sys_ram():
    """(free, largest free block) of system (ESP-IDF) RAM, where TLS allocates."""
    try:
        import esp32
        regions = esp32.idf_heap_info(esp32.HEAP_DATA)
        return sum(r[1] for r in regions), max(r[2] for r in regions)
    except Exception:
        return None, None


def log_idf_heap():
    """System RAM, plus the MicroPython heap's total size: if that grows while the
    display runs, it has taken system RAM that it never gives back."""
    if not DEBUG:
        return
    free, largest = sys_ram()
    log("  system RAM: %s B free, largest block %s B; MicroPython heap %d B"
        % (free, largest, gc.mem_free() + gc.mem_alloc()))


def tls_room():
    """True if a TLS handshake fits in system RAM now (after a garbage collection)."""
    gc.collect()
    free, largest = sys_ram()
    log_idf_heap()
    if free is None:
        return True                  # can't tell: try anyway
    return free >= TLS_MIN_FREE and largest >= TLS_MIN_BLOCK


# ---------------- time ----------------
def unix_now():
    return time.time() + EPOCH_DIFF


def clock_ok():
    return time.gmtime()[0] >= 2024


def sync_time():
    for i in range(5):
        try:
            ntptime.settime()          # sets UTC
            log("NTP ok:", time.gmtime())
            return True
        except Exception as e:
            log("NTP attempt", i + 1, "failed:", e)
            time.sleep(2)
    return False


def tz_offset(unix_ts):
    """US Eastern offset in seconds (EST -5 h, EDT -4 h) for a Unix timestamp."""
    t = unix_ts - EPOCH_DIFF
    y = time.gmtime(t)[0]

    def sunday(month, nth):            # nth Sunday of month, as day-of-month
        wd = time.gmtime(time.mktime((y, month, 1, 0, 0, 0, 0, 0)))[6]
        return 1 + (6 - wd) % 7 + 7 * (nth - 1)
    start = time.mktime((y, 3, sunday(3, 2), 7, 0, 0, 0, 0))   # 2:00 EST = 07:00 UTC
    end = time.mktime((y, 11, sunday(11, 1), 6, 0, 0, 0, 0))   # 2:00 EDT = 06:00 UTC
    return -4 * 3600 if start <= t < end else -5 * 3600


def local_tm(unix_ts):
    return time.gmtime(unix_ts + tz_offset(unix_ts) - EPOCH_DIFF)
