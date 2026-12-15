# app.py - home display for the ESP32-2432S028R (Cheap Yellow Display); started by main.py
#
# Views, cycled by tapping the screen:
#   0. Outdoor    - latest temperature / humidity from the National Weather Service
#                   (read every 10 min), time since the observation; 24 h chart of
#                   temperature and humidity, built from those readings (kept in RAM)
#   1. Radon      - latest pCi/L (green < 2, amber 2-4, red >= 4), monitor uptime, 24 h chart
#                   with 2.0 / 4.0 reference lines
#   2. Attic      - latest temperature, humidity, water sensor; 7-day temperature chart
#   3. Crawlspace - same as attic
# Values turn grey when stale (radon 25 min, HVAC 5 min), as on the web page.
#
# Files on the board: main.py and config.py (source), and precompiled app.mpy, shared.mpy,
#   views.mpy, data.mpy, nws.mpy, ili9341.mpy, touch.mpy, mqtt_stream.mpy, wifi.mpy
#
# The modules are installed precompiled (.mpy, built with build_mpy.py) on purpose:
# compiling .py source on the board takes so much RAM that the TLS handshakes (MQTT
# broker, NWS) no longer fit. After editing a .py here, run build_mpy.py and commit the
# new .mpy files.
# Needs umqtt.simple:  mpremote mip install umqtt.simple


from shared import *
from views import *
from data import *
import nws
from touch import Touch


# ---------------- main loop ----------------
def is_out_of_memory(e):
    msg = str(e)
    return isinstance(e, MemoryError) or "ALLOC" in msg or "ENOMEM" in msg or \
        (isinstance(e, OSError) and bool(e.args) and e.args[0] == 12)


def close_mqtt(client):
    if client is not None:              # close the TLS socket to free its buffers
        try:
            client.sock.close()
        except Exception:
            pass
    gc.collect()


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
    set_status("clock...")
    log("NTP sync")
    sync_time()
    wdt.feed()

    client = None
    fails = 0
    nws_alone = False       # True once the NWS read has needed the MQTT connection closed
    next_nws = 0            # read NWS first, while the most memory is free
    last_redraw = last_ping = last_ntp = time.time()
    while True:
        now = time.time()
        if now >= next_nws and wlan.isconnected():
            # NWS (plain HTTP, small). If it ever runs out of memory beside the MQTT
            # connection, close MQTT, retry, and from then on always read alone.
            for attempt in (0, 1):
                if nws_alone and client is not None:
                    close_mqtt(client)
                    client = None
                set_status("weather...")
                try:
                    if nws.fetch(wdt) and VIEWS[view[0]] == "outdoor":
                        dirty["value"] = dirty["chart"] = True
                    next_nws = now + config.NWS_INTERVAL_S
                    break
                except Exception as e:
                    log("NWS error:", type(e).__name__, e)
                    log_idf_heap()
                    next_nws = now + NWS_RETRY_S
                    if is_out_of_memory(e) and client is not None and not nws_alone:
                        nws_alone = True
                        log("NWS: not enough RAM beside MQTT; reading it alone from now on")
                        continue
                    break
                finally:
                    gc.collect()
                    wdt.feed()
            set_status("connected" if client is not None else "mqtt...")
            if VIEWS[view[0]] == "outdoor":
                dirty["value"] = True

        try:
            if client is None:
                if not wlan.isconnected():
                    set_status("wifi...")
                    wlan = wifi.connect(config.SSIDS, config.PASSWORDS, wdt)
                set_status("mqtt...")
                gc.collect()
                client = mqtt_connect()
                fails = 0
                set_status("connected")

            client.check_msg()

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
            if is_out_of_memory(e) and time.ticks_ms() > 60_000:
                # system RAM is too fragmented for a TLS handshake; a fresh boot connects
                # before anything else allocates. (Not in the first minute: no boot loop.)
                log("out of memory for TLS; rebooting")
                time.sleep(1)
                reset()
            set_status("reconnecting")
            close_mqtt(client)
            client = None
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
                sync_time()
            else:
                time.sleep(5)

        wdt.feed()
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
