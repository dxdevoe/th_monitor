# nws.py - current outdoor conditions from the National Weather Service (api.weather.gov)
#
# The station is the one forecast.weather.gov shows under "Current conditions at" for
# config.NWS_LAT / NWS_LON (the nearest station on the NWS forecast grid), looked up once
# at startup, unless config.NWS_STATION names one. Every NWS_INTERVAL_S the display reads
# that station's latest observation and adds it to its own 24 h history (kept in RAM; it
# starts empty after a reboot). Stations report about once an hour.

from shared import *
import socket
import ssl

HOST = "api.weather.gov"


def _get(path, on_chunk, wdt=None):
    """HTTPS GET https://api.weather.gov<path>. Calls on_chunk(bytes) for each piece of the
    body until it returns True (stop early) or the body ends. HTTP/1.0, so the body is
    never chunk-encoded."""
    addr = socket.getaddrinfo(HOST, 443)[0][-1]
    s = socket.socket()
    try:
        s.settimeout(20)
        s.connect(addr)
        try:
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            ctx.verify_mode = ssl.CERT_NONE
            s = ctx.wrap_socket(s, server_hostname=HOST)
        except AttributeError:                   # older MicroPython: no SSLContext
            s = ssl.wrap_socket(s, server_hostname=HOST)
        req = ("GET %s HTTP/1.0\r\nHost: %s\r\nUser-Agent: %s\r\n"
               "Accept: application/geo+json\r\n\r\n" % (path, HOST, config.NWS_USER_AGENT))
        s.write(req.encode())
        status = s.readline()
        parts = status.split(None, 2)
        if len(parts) < 2 or parts[1] != b"200":
            raise OSError("NWS HTTP " + status.decode().strip())
        while True:                              # skip headers
            line = s.readline()
            if not line or line == b"\r\n":
                break
        while True:
            d = s.read(1024)
            if not d or on_chunk(d):
                break
            if wdt:
                wdt.feed()
    finally:
        s.close()


def _get_json(path, wdt=None, limit=24000):
    body = bytearray()

    def add(d):
        body.extend(d)
        if len(body) > limit:
            raise OSError("NWS response too large")
    _get(path, add, wdt)
    return json.loads(bytes(body))


def find_station(wdt=None):
    """(station id, name) for config.NWS_LAT / NWS_LON, as forecast.weather.gov picks it:
    the first station in the forecast grid's observation-station list. That list is long,
    so it is read only up to the first station."""
    if getattr(config, "NWS_STATION", None):
        return config.NWS_STATION, ""
    pt = _get_json("/points/%.4f,%.4f" % (config.NWS_LAT, config.NWS_LON), wdt)
    url = pt["properties"]["observationStations"]
    pt = None
    gc.collect()
    path = url[url.find("/", 8):]                # strip https://api.weather.gov
    found = {}
    buf = [b""]

    def value(key):
        b = buf[0]
        i = b.find(key)
        if i < 0:
            return None
        i = b.find(b'"', b.find(b":", i + len(key)) + 1)
        j = b.find(b'"', i + 1) if i >= 0 else -1
        return b[i + 1:j].decode() if j > i >= 0 else None

    def scan(d):
        buf[0] = (buf[0] + d)[-3000:]
        if "id" not in found:
            v = value(b'"stationIdentifier"')
            if v:
                found["id"] = v
                buf[0] = buf[0][buf[0].find(b'"stationIdentifier"'):]
        if "id" in found:
            n = value(b'"name"')
            if n is not None:
                found["name"] = n
                return True
        return False
    _get(path, scan, wdt)
    if "id" not in found:
        raise OSError("no NWS station found")
    return found["id"], found.get("name", "")


def _unix(iso):
    """'2026-12-15T12:52:00+00:00' (NWS times are UTC) -> Unix seconds."""
    t = time.mktime((int(iso[0:4]), int(iso[5:7]), int(iso[8:10]),
                     int(iso[11:13]), int(iso[14:16]), int(iso[17:19]), 0, 0))
    return t + EPOCH_DIFF


def fetch(wdt=None):
    """Read the latest observation into `outdoor` and add it to the 24 h history.
    Returns True if it is a new observation."""
    if not outdoor["station"]:
        outdoor["station"], outdoor["name"] = find_station(wdt)
        log("NWS station:", outdoor["station"], outdoor["name"])
    j = _get_json("/stations/%s/observations/latest" % outdoor["station"], wdt)
    p = j["properties"]
    j = None
    ts = _unix(p["timestamp"])
    tc = (p.get("temperature") or {}).get("value")
    rh = (p.get("relativeHumidity") or {}).get("value")
    p = None
    gc.collect()
    outdoor["fetched"] = unix_now()
    tf = tc * 9 / 5 + 32 if tc is not None else None
    log("NWS %s: %s F, %s %%RH, observed %d min ago" % (
        outdoor["station"], "--" if tf is None else "%.1f" % tf,
        "--" if rh is None else "%.0f" % rh, (unix_now() - ts) // 60))
    if ts <= outdoor["obs"]:
        return False                             # same observation as last time
    outdoor["obs"], outdoor["t"], outdoor["rh"] = ts, tf, rh
    if tf is not None:
        cut = ts - 25 * 3600                     # keep ~24 h (+1 h so the chart edge is filled)
        n = 0
        while n < len(outdoor["ts"]) and outdoor["ts"][n] < cut:
            n += 1
        if n:
            outdoor["ts"], outdoor["v"], outdoor["h"] = \
                outdoor["ts"][n:], outdoor["v"][n:], outdoor["h"][n:]
        outdoor["ts"].append(ts)
        outdoor["v"].append(tf)
        outdoor["h"].append(rh if rh is not None else float("nan"))
    return True
