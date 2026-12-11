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
# Files on the board: main.py, shared.py, views.py, data.py, ili9341.py, touch.py,
#   mqtt_stream.py, link_rx.py, th_packet.py, wifi.py, config.py, get_mac_address.py
#
# The program is split into several modules on purpose: MicroPython compiles each
# .py on the board when it is imported, and compiling one large file takes enough
# RAM that the TLS handshake to the broker no longer fits.
# Needs umqtt.simple:  mpremote mip install umqtt.simple


from shared import *
from views import *
from data import *
from touch import Touch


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
