# data.py - MQTT connection and incoming data (radon and HVAC topics)

from shared import *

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
