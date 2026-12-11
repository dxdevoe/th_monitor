# main.py - home display for the ESP32-2432S028R (Cheap Yellow Display)
#
# Views, cycled by tapping the screen:
#   0. Outdoor    - latest temperature / humidity from the outdoor ESP-NOW sensor node,
#                   signal strength, time since last packet; 24 h chart (kept in RAM)
#   1. Radon      - latest pCi/L (green < 2, amber 2-4, red >= 4), monitor uptime, 24 h chart
#                   with 2.0 / 4.0 reference lines
#   2. Attic      - latest temperature, humidity, water sensor; 7-day temperature chart
#   3. Crawlspace - same as attic
# Values turn grey when stale (radon 25 min, HVAC 5 min), as on the web page.
#
# Files on the board: main.py, ili9341.py, touch.py, mqtt_stream.py, link_rx.py,
#                     th_packet.py, wifi.py, config.py, get_mac_address.py
# Needs umqtt.simple:  mpremote mip install umqtt.simple

import time
import json
import gc
from array import array
from machine import WDT, reset
import ntptime
from mqtt_stream import StreamClient as MQTTClient, PointsParser

import wifi
import config
from ili9341 import ILI9341, rgb, W, H
from touch import Touch

# ---------------- colours (match the web page) ----------------
BLACK = rgb(0x12, 0x12, 0x12)
TEXT = rgb(0xE0, 0xE0, 0xE0)
DIM = rgb(0x9A, 0x9A, 0x9A)
GRID = rgb(0x26, 0x26, 0x26)
AXIS = rgb(0x55, 0x55, 0x55)
GREY = rgb(0x77, 0x77, 0x77)
GREEN = rgb(0x40, 0xD0, 0x40)
AMBER = rgb(0xFF, 0xB0, 0x20)
RED = rgb(0xFF, 0x40, 0x40)
TEMP = rgb(0xFF, 0x60, 0x60)        # temperature value
TEMP_LINE = rgb(0xD6, 0x20, 0x20)   # temperature chart line (web page colour)
WET = rgb(0xFF, 0x20, 0x20)
DRY = rgb(0x00, 0xFF, 0x00)
LIVE = rgb(0x00, 0xFF, 0x00)

DEBUG = True               # print progress to the serial terminal
WDT_MS = 120_000           # reboot if the main loop stalls for 2 min

OUT_STALE_S = 3 * config.OUTDOOR_INTERVAL_S      # grey after 3 missed packets
OUT_GAP_S = 5 * config.OUTDOOR_INTERVAL_S // 2   # break the chart line across gaps
OUT_CAP = 24 * 3600 // config.OUTDOOR_INTERVAL_S + 12   # points kept (~24 h)
RADON_STALE_S = 25 * 60
HVAC_STALE_S = 5 * 60
RADON_GAP_S = 1500
REDRAW_S = 60              # slide chart windows, re-check staleness
PING_S = 30                # MQTT keepalive ping
WIFI_RESET_AFTER = 3       # consecutive MQTT failures before restarting WiFi
REBOOT_AFTER = 8           # consecutive MQTT failures before rebooting the board
DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")   # gmtime weekday: Mon = 0

# Chart area
CL, CR, CT, CB = 34, 6, 72, 14
PW, PH = W - CL - CR, H - CT - CB

# MicroPython on ESP32 may count time from 2000-01-01; MQTT timestamps are Unix (1970)
EPOCH_DIFF = 946684800 if time.gmtime(0)[0] == 2000 else 0

VIEWS = ("outdoor", "radon") + tuple(config.HVAC_ZONES)
view = [0]

tft = ILI9341()
status_txt = ["starting"]
dirty = {"all": True, "value": False, "chart": False}

# Compact storage (arrays, not lists of floats) to leave heap for TLS
outdoor = {"pkt": None, "at": 0, "ts": array("l"), "v": array("f")}
radon = {"pci": None, "uptime": None, "at": 0, "ts": array("l"), "v": array("f")}
hvac = {z: {"state": None, "ts": array("l"), "t": array("f"), "wet": bytearray(), "interval": 1800}
        for z in config.HVAC_ZONES}


def log(*a):
    if DEBUG:
        print("[%8d ms, %6d B free]" % (time.ticks_ms(), gc.mem_free()), *a)


def log_idf_heap():
    """System (ESP-IDF) RAM, separate from the MicroPython heap shown in each log line.
    The TLS handshake allocates from here: it needs roughly 30-40 KB, with blocks of
    ~16 KB, so watch 'largest block'."""
    if not DEBUG:
        return
    try:
        import esp32
        regions = esp32.idf_heap_info(esp32.HEAP_DATA)
        free = sum(r[1] for r in regions)
        largest = max(r[2] for r in regions)
        log("  system RAM: %d B free, largest block %d B" % (free, largest))
    except Exception as e:
        log("  system RAM: unavailable (%s)" % e)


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


# ---------------- generic drawing ----------------
def fmt_uptime(s):
    s = int(s)
    d, h, m = s // 86400, s % 86400 // 3600, s % 3600 // 60
    return (str(d) + "d " if d else "") + (str(h) + "h " if d or h else "") + str(m) + "m"


def draw_header():
    tft.fill_rect(0, 0, W, 26, BLACK)
    name = VIEWS[view[0]]
    tft.text(name.upper(), 4, 6, TEXT, BLACK, 2)
    x = 4 + 16 * len(name) + 8
    tft.text("7 d" if name in hvac else "24 h", x, 10, DIM, BLACK, 1)
    draw_status()


def draw_page_dots():                                 # bottom-left, under the y labels
    for i in range(len(VIEWS)):
        tft.fill_rect(4 + 8 * i, H - 9, 5, 5, TEXT if i == view[0] else AXIS)


def draw_status():
    live = status_txt[0] == "connected"
    tft.fill_rect(W - 106, 8, 10, 10, LIVE if live else GREY)
    tft.text("%-12s" % status_txt[0][:12], W - 92, 9, DIM, BLACK, 1)


def plot(ts, vals, now, span, y_max, step, ticks, color, gap, refs=(), wet=None, interval=0,
         y_min=0):
    """Line chart of (ts, vals) over [now - span, now], y axis y_min..y_max."""
    tft.fill_rect(0, CT - 6, W, H - CT + 6, BLACK)
    t0 = now - span

    def X(t):
        return CL + int((t - t0) * PW / span)

    def Y(v):
        return CT + PH - int((min(max(v, y_min), y_max) - y_min) * PH / (y_max - y_min))

    v = float(y_min)
    while v <= y_max + 1e-9:                          # y grid + labels
        y = Y(v)
        tft.hline(CL, y, PW, GRID)
        lab = ("%.1f" % v) if step < 1 else ("%d" % v)
        tft.text(lab, CL - 4 - 8 * len(lab), y - 4, DIM, BLACK, 1)
        v += step
    for t, lab in ticks(t0, now):                     # x grid + labels
        x = X(t)
        tft.vline(x, CT, PH, GRID)
        lx = x - 4 * len(lab)
        if CL <= lx and lx + 8 * len(lab) <= W:
            tft.text(lab, lx, CT + PH + 4, DIM, BLACK, 1)
    for ref, col in refs:                             # dashed reference lines
        if ref <= y_max:
            tft.dashed_hline(CL, Y(ref), PW, col)
    tft.vline(CL, CT, PH + 1, AXIS)                   # axes
    tft.hline(CL, CT + PH, PW, AXIS)

    if wet is not None:                               # water events along the bottom
        for i in range(len(ts)):
            if wet[i] and ts[i] >= t0:
                x0, x1 = X(ts[i] - interval // 2), X(ts[i] + interval // 2)
                tft.fill_rect(x0, CT + PH - 4, max(2, x1 - x0), 4, WET)

    prev = None                                       # data line, 2 px, broken across gaps
    drawn = False
    for i in range(len(ts)):
        if ts[i] < t0:
            continue
        x, y = X(ts[i]), Y(vals[i])
        if prev is None or ts[i] - prev[2] > gap:
            tft.fill_rect(x, y - 1, 2, 2, color)
        else:
            px, py = prev[0], prev[1]
            dx = x - px
            if dx <= 0:
                tft.fill_rect(x, min(y, py) - 1, 2, abs(y - py) + 2, color)
            else:
                for k in range(1, dx + 1):
                    yk = py + (y - py) * k // dx
                    yp = py + (y - py) * (k - 1) // dx
                    tft.fill_rect(px + k, min(yk, yp) - 1, 2, abs(yk - yp) + 2, color)
        prev = (x, y, ts[i])
        drawn = True
    if not drawn:
        tft.text("waiting for history...", CL + PW // 2 - 88, CT + PH // 2 - 4, GREY, BLACK, 1)
    draw_page_dots()


def chart_now(ts):
    if not clock_ok() and len(ts):
        return ts[-1]                 # no NTP yet: anchor the window on the newest point
    return unix_now()


# ---------------- outdoor view ----------------
def outdoor_value():
    p = outdoor["pkt"]
    age = unix_now() - outdoor["at"] if p else None
    fresh = p is not None and age < OUT_STALE_S
    if p is None:
        tft.text("  -- ", 4, 30, GREY, BLACK, 4)
    elif p["temp_f"] is None:
        tft.text(" ERR ", 4, 30, RED if fresh else GREY, BLACK, 4)
    else:
        tft.text("%5.1f" % p["temp_f"], 4, 30, TEMP if fresh else GREY, BLACK, 4)
    tft.fill_rect(170, 32, 6, 6, DIM)                 # degree sign + F
    tft.fill_rect(172, 34, 2, 2, BLACK)
    tft.text("F", 180, 32, DIM, BLACK, 2)
    rh = p["rh"] if p else None
    tft.text("RH %-6s" % (("%.1f%%" % rh) if rh is not None else "--"), 170, 54, DIM, BLACK, 1)
    if age is None:
        a = "no data"
    elif age < 90:
        a = "%ds ago" % age
    elif age < 5400:
        a = "%dm ago" % (age // 60)
    else:
        a = "%dh ago" % (age // 3600)
    tft.text("%-8s" % a, 250, 54, DIM if fresh else RED, BLACK, 1)
    rssi = p.get("rssi") if p else None
    tft.text("%-7s" % (("%ddBm" % rssi) if rssi is not None else ""), 160, 10, DIM, BLACK, 1)


def outdoor_chart():
    ts, v = outdoor["ts"], outdoor["v"]
    now = chart_now(ts)
    vis = [v[i] for i in range(len(ts)) if ts[i] >= now - 86400]
    if vis:
        lo, hi = min(vis), max(vis)
        step = 5 if hi - lo <= 25 else 10 if hi - lo <= 60 else 20
        y_min = int((lo - 1) // step) * step
        y_max = int(-((-(hi + 1)) // step)) * step
        if y_max - y_min < 2 * step:
            y_max = y_min + 2 * step
    else:
        y_min, y_max, step = 20, 80, 10
    plot(ts, v, now, 86400, y_max, step, radon_ticks, TEMP_LINE, OUT_GAP_S, y_min=y_min)


def on_outdoor(pkt):
    """New packet from the outdoor node (via link_rx)."""
    outdoor["pkt"] = pkt
    outdoor["at"] = unix_now()
    log("outdoor %s seq %d  %s  rssi %s  lost %d  tries %d" % (
        pkt["mac"], pkt["seq"], ("%.1fF %.1f%%" % (pkt["temp_f"], pkt["rh"])) if pkt["temp_f"] is not None
        else "sensor error", pkt["rssi"], pkt["lost"], pkt["tries"]))
    if pkt["temp_f"] is not None:
        if len(outdoor["ts"]) >= OUT_CAP:
            outdoor["ts"] = outdoor["ts"][1:]
            outdoor["v"] = outdoor["v"][1:]
        outdoor["ts"].append(int(outdoor["at"]))
        outdoor["v"].append(pkt["temp_f"])
    if VIEWS[view[0]] == "outdoor":
        dirty["value"] = dirty["chart"] = True


def outdoor_json():
    p = outdoor["pkt"]
    return json.dumps({"ts": int(outdoor["at"]), "temp_f": p["temp_f"], "humidity": p["rh"],
                       "rssi": p["rssi"], "seq": p["seq"], "lost": p["lost"],
                       "flags": p["flags"]})


# ---------------- radon view ----------------
def radon_value():
    pci = radon["pci"]
    fresh = pci is not None and unix_now() - radon["at"] < RADON_STALE_S
    if pci is None:
        tft.text("  -- ", 4, 30, GREY, BLACK, 4)
    else:
        col = (RED if pci >= 4 else AMBER if pci >= 2 else GREEN) if fresh else GREY
        tft.text("%5.2f" % pci, 4, 30, col, BLACK, 4)
    tft.text("pCi/L", 170, 32, DIM, BLACK, 2)
    up = ("up " + fmt_uptime(radon["uptime"])) if radon["uptime"] is not None else ""
    tft.text("%-17s" % up, 170, 52, DIM, BLACK, 1)


def radon_ticks(t0, now):                             # every 6 h, local clock
    off = tz_offset(now)
    t = ((t0 + off) // 21600 + 1) * 21600 - off
    while t <= now:
        yield t, "%02d:00" % local_tm(t)[3]
        t += 21600


def radon_chart():
    ts, v = radon["ts"], radon["v"]
    now = chart_now(ts)
    vis = [v[i] for i in range(len(ts)) if ts[i] >= now - 86400]
    max_v = max(vis) if vis else 0
    y_max = max(2.5, int(max_v * 1.15 * 2 + 0.999) / 2)
    step = 0.5 if y_max <= 3 else 1 if y_max <= 6 else 2
    plot(ts, v, now, 86400, y_max, step, radon_ticks, AMBER, RADON_GAP_S,
         refs=((4.0, RED), (2.0, AMBER)))


# ---------------- HVAC views ----------------
def hvac_value(z):
    d = hvac[z]
    st = d["state"]
    fresh = st is not None and st.get("ts") and unix_now() - st["ts"] < HVAC_STALE_S
    t = st.get("temp_f") if st else None
    h = st.get("humidity") if st else None
    if t is None:
        tft.text("  -- ", 4, 30, GREY, BLACK, 4)
    else:
        tft.text("%5.1f" % t, 4, 30, TEMP if fresh else GREY, BLACK, 4)
    # degree sign (the built-in font has none) + F
    tft.fill_rect(170, 32, 6, 6, DIM)
    tft.fill_rect(172, 34, 2, 2, BLACK)
    tft.text("F", 180, 32, DIM, BLACK, 2)
    tft.text("RH %-6s" % (("%.1f%%" % h) if h is not None else "--"), 170, 54, DIM, BLACK, 1)
    wet = st.get("wet") if st else None
    lamp = GREY if not fresh or wet is None else WET if wet == 1 else DRY
    tft.fill_rect(250, 53, 9, 9, lamp)
    tft.text("%-5s" % ("--" if wet is None else "WET" if wet == 1 else "dry"), 263, 54,
             DIM, BLACK, 1)


def hvac_ticks(t0, now):                              # local midnights, labelled with the day
    lt = local_tm(t0)
    t = t0 - (lt[3] * 3600 + lt[4] * 60 + lt[5]) + 86400
    while t <= now:
        h = local_tm(t)[3]                            # stay on midnight across DST changes
        if h == 23:
            t += 3600
        elif h == 1:
            t -= 3600
        yield t, DAY_NAMES[local_tm(t)[6]]
        t += 86400


def hvac_chart(z):
    d = hvac[z]
    ts = d["ts"]
    now = chart_now(ts)
    vis = [d["t"][i] for i in range(len(ts)) if ts[i] >= now - 7 * 86400]
    y_max = 100
    if vis and max(vis) > 100:
        y_max = (int(max(vis)) // 20 + 1) * 20
    plot(ts, d["t"], now, 7 * 86400, y_max, 20, hvac_ticks, TEMP_LINE,
         d["interval"] * 3 // 2, wet=d["wet"], interval=d["interval"])


# ---------------- view dispatch ----------------
def draw_value():
    name = VIEWS[view[0]]
    if name == "outdoor":
        outdoor_value()
    elif name == "radon":
        radon_value()
    else:
        hvac_value(name)


def draw_chart():
    name = VIEWS[view[0]]
    if name == "outdoor":
        outdoor_chart()
    elif name == "radon":
        radon_chart()
    else:
        hvac_chart(name)
    gc.collect()


def draw_all():
    tft.fill(BLACK)
    draw_header()
    draw_value()
    draw_chart()


# ---------------- MQTT ----------------
def topic_view(topic):
    if topic in (config.TOPIC_RADON_STATE, config.TOPIC_RADON_HISTORY):
        return "radon"
    t = topic.decode()
    for z in config.HVAC_ZONES:
        if t.startswith("hvac_" + z + "_"):
            return z
    return None


def on_publish(topic, client, size):
    """Called by StreamClient for every message; must consume exactly `size` bytes."""
    log("msg", topic, size, "bytes")
    view_name = topic_view(topic)
    if topic.endswith(b"_history"):
        kind = "chart"
        if topic == config.TOPIC_RADON_HISTORY:
            ts, v = array("l"), array("f")

            def row(r):
                if len(r) > 1 and r[0] is not None and r[1] is not None:
                    ts.append(int(r[0]))
                    v.append(r[1])
            p = PointsParser(row)
            for c in client.chunks(size):
                p.feed(c)
            radon["ts"], radon["v"] = ts, v
        elif view_name in hvac:
            ts, t, wet = array("l"), array("f"), bytearray()

            def row(r):
                if len(r) > 1 and r[0] is not None and r[1] is not None:
                    ts.append(int(r[0]))
                    t.append(r[1])
                    wet.append(1 if len(r) > 3 and r[3] else 0)
            p = PointsParser(row)
            for c in client.chunks(size):
                p.feed(c)
            d = hvac[view_name]
            d["ts"], d["t"], d["wet"] = ts, t, wet
            d["interval"] = int(p.fields.get("interval_s") or 1800)
        else:
            for _ in client.chunks(size):           # unknown topic: discard
                pass
            return
        log("  parsed", len(ts), "points")
    else:
        kind = "value"
        payload = client.readn(size)
        try:
            msg = json.loads(bytes(payload))
        except ValueError as e:
            log("  bad JSON:", e)
            return
        if topic == config.TOPIC_RADON_STATE:
            pci = msg.get("radon_pci")
            if pci is None and msg.get("radon_bq") is not None:
                pci = msg["radon_bq"] / 37
            if pci is None:
                return
            radon["pci"] = float(pci)
            radon["uptime"] = msg.get("uptime_s")
            radon["at"] = msg.get("ts") or unix_now()
        elif view_name in hvac:
            hvac[view_name]["state"] = msg
        else:
            return
    gc.collect()
    if view_name == VIEWS[view[0]]:
        dirty[kind] = True


def mqtt_connect():
    cid = "home-cyd-%08x" % (time.ticks_ms() & 0xFFFFFFFF)
    kw = dict(port=config.MQTT_PORT, user=config.MQTT_USER, password=config.MQTT_PASS,
              keepalive=60)
    try:                                    # older umqtt.simple (ssl=True + ssl_params)
        c = MQTTClient(cid, config.MQTT_HOST, ssl=True,
                       ssl_params={"server_hostname": config.MQTT_HOST}, **kw)
    except TypeError:                       # umqtt.simple >= 1.4: ssl = SSLContext
        import ssl
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.verify_mode = ssl.CERT_NONE
        c = MQTTClient(cid, config.MQTT_HOST, ssl=ctx, **kw)
    c.stream_cb = on_publish
    log("MQTT connecting to", config.MQTT_HOST, config.MQTT_PORT)
    log_idf_heap()
    try:
        c.connect(timeout=15)               # umqtt.simple >= 1.4
    except TypeError:
        c.connect()                         # older: no timeout argument
    log("MQTT connected")
    try:                                    # not supported on MicroPython SSL sockets;
        c.sock.settimeout(15)               # the watchdog covers a stalled subscribe
    except AttributeError:
        pass
    topics = [config.TOPIC_RADON_STATE, config.TOPIC_RADON_HISTORY]
    for z in config.HVAC_ZONES:
        topics += [("hvac_%s_state" % z).encode(), ("hvac_%s_history" % z).encode()]
    for t in topics:                        # retained messages arrive during these calls
        log("subscribe", t)
        c.subscribe(t)
    log("subscribed")
    return c


def set_status(s):
    status_txt[0] = s
    draw_status()


# ---------------- main loop ----------------
def run():
    log("start")
    log_idf_heap()
    touch = Touch()
    draw_all()
    dirty["all"] = False
    wdt = WDT(timeout=WDT_MS)

    set_status("wifi...")
    wlan = wifi.connect(config.SSIDS, config.PASSWORDS, wdt)
    wdt.feed()
    log("MAC:", ":".join("%02x" % b for b in wlan.config("mac")),
        "(put this in the outdoor node's config.py)")
    outdoor_on = getattr(config, "OUTDOOR_ENABLED", True)
    if not outdoor_on:
        log("outdoor link disabled (config.OUTDOOR_ENABLED = False)")
    link = None              # ESP-NOW starts after the first MQTT connection (see below)
    pending_pub = None
    set_status("clock...")
    log("NTP sync")
    sync_time()
    wdt.feed()

    client = None
    fails = 0
    last_redraw = last_ping = last_ntp = time.time()
    while True:
        try:
            if client is None:
                if not wlan.isconnected():
                    set_status("wifi...")
                    wlan = wifi.connect(config.SSIDS, config.PASSWORDS, wdt)
                    if link:
                        link.wlan = wlan
                        link.start()
                set_status("mqtt...")
                if link:
                    link.stop()                 # free system RAM for the TLS handshake
                gc.collect()
                try:
                    client = mqtt_connect()
                finally:
                    if link:
                        link.start()            # resume ESP-NOW (handshake takes ~0.2 s)
                if link is None and outdoor_on:  # first connection done: now start ESP-NOW
                    from link_rx import Receiver
                    link = Receiver(wlan, config.OUTDOOR_MAC)
                    log("ESP-NOW receiver started")
                fails = 0
                set_status("connected")

            client.check_msg()
            if pending_pub is not None:         # republish outdoor reading (retained)
                client.publish(config.TOPIC_OUTDOOR_STATE, pending_pub, retain=True)
                pending_pub = None

            now = time.time()
            if now - last_ping >= PING_S:
                client.ping()
                last_ping = now
                log("ping")
            if now - last_redraw >= REDRAW_S:
                dirty["chart"] = dirty["value"] = True
                last_redraw = now
            if now - last_ntp >= 6 * 3600:
                sync_time()
                last_ntp = now
        except Exception as e:                 # OSError, MQTTException, MemoryError...
            fails += 1
            log("MQTT error (%d in a row):" % fails, type(e).__name__, e)
            log_idf_heap()
            msg = str(e)
            out_of_mem = isinstance(e, MemoryError) or "ALLOC" in msg or "ENOMEM" in msg or \
                (isinstance(e, OSError) and e.args and e.args[0] == 12)
            if out_of_mem and time.ticks_ms() > 60_000:
                # system RAM is too fragmented for a TLS handshake; a fresh boot connects
                # before anything else allocates. (Not in the first minute: no boot loop.)
                log("out of memory for TLS; rebooting")
                time.sleep(1)
                reset()
            set_status("reconnecting")
            if client is not None:              # close the dead TLS socket to free its buffers
                try:
                    client.sock.close()
                except Exception:
                    pass
            client = None
            gc.collect()
            if fails >= REBOOT_AFTER:
                log("too many failures; rebooting")
                time.sleep(1)
                reset()
            if fails % WIFI_RESET_AFTER == 0:
                # WiFi can report "connected" while the link is dead: force a fresh association
                log("restarting WiFi")
                set_status("wifi reset")
                wlan.disconnect()
                wlan.active(False)
                time.sleep(1)
                wlan = wifi.connect(config.SSIDS, config.PASSWORDS, wdt)
                if link:
                    link.wlan = wlan
                    link.start()                # ESP-NOW stops when the interface goes down
                sync_time()
            else:
                time.sleep(5)

        wdt.feed()
        try:
            for pkt in (link.poll() if link else ()):
                on_outdoor(pkt)
                pending_pub = outdoor_json()
        except Exception as e:
            log("ESP-NOW error:", type(e).__name__, e)
        if touch.tapped():
            view[0] = (view[0] + 1) % len(VIEWS)
            dirty["all"] = True

        if dirty["all"]:
            dirty["all"] = dirty["value"] = dirty["chart"] = False
            draw_all()
        if dirty["value"]:
            dirty["value"] = False
            draw_value()
        if dirty["chart"]:
            dirty["chart"] = False
            draw_chart()
        time.sleep_ms(50)


run()
