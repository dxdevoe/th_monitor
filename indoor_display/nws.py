# nws.py - current outdoor conditions from the National Weather Service
#
# Reads the station's latest decoded observation, a small text file (~1 KB) on the NWS
# data server:
#   https://tgftp.nws.noaa.gov/data/observations/metar/decoded/<STATION>.TXT
# (plain HTTP is redirected to HTTPS). Every NWS_INTERVAL_S the display reads it and,
# if it is a new observation, adds it to its own 24 h history (kept in RAM; it starts
# empty after a reboot). Stations report about once an hour.
#
# The file looks like this:
#   College Park Airport, MD, United States (KCGS) 38-59N 076-55W 15M
#   Dec 15, 2026 - 07:52 AM EST / 2026.12.15 1252 UTC
#   ...
#   Temperature: 28.9 F (-1.7 C)
#   Relative Humidity: 61%
#   ...
#   ob: KCGS 151252Z 00000KT 10SM CLR M02/M08 A3030 RMK AO2 SLP261 T10171083

from shared import *
import socket
import ssl

HOST = "tgftp.nws.noaa.gov"


def _get(path, wdt=None, limit=4096):
    """HTTPS GET; returns the body (bytes). Stops at Content-Length, so a server that
    keeps the connection open can't stall it."""
    log("NWS GET", HOST + path)
    addr = socket.getaddrinfo(HOST, 443)[0][-1]
    s = socket.socket()
    try:
        s.settimeout(20)
        s.connect(addr)
        log("  TLS handshake")
        log_idf_heap()
        try:
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            ctx.verify_mode = ssl.CERT_NONE
            s = ctx.wrap_socket(s, server_hostname=HOST)
        except AttributeError:                     # older MicroPython: no SSLContext
            s = ssl.wrap_socket(s, server_hostname=HOST)
        s.write(("GET %s HTTP/1.0\r\nHost: %s\r\nUser-Agent: %s\r\nConnection: close\r\n\r\n"
                 % (path, HOST, config.NWS_USER_AGENT)).encode())
        status = s.readline().decode().strip()
        left, where = -1, ""
        while True:                                # headers
            line = s.readline()
            if not line or line == b"\r\n":
                break
            k = line[:16].lower()
            if k.startswith(b"content-length:"):
                left = int(line[15:].strip())
            elif k.startswith(b"location:"):
                where = line[9:].strip().decode()
        log("  " + status, where)
        if status.split(" ")[1:2] != ["200"]:
            raise OSError("NWS HTTP " + status + " " + where)
        body = b""
        while left and len(body) <= limit:
            d = s.read(1024 if left < 0 else min(1024, left))
            if not d:
                break
            body += d
            if left > 0:
                left -= len(d)
            if wdt:
                wdt.feed()
        log("  %d bytes" % len(body))
        return body
    finally:
        s.close()


def _after(text, key):
    """The rest of the line that starts with `key`, or None."""
    i = text.find(key)
    if i < 0:
        return None
    j = text.find("\n", i)
    return text[i + len(key):j if j >= 0 else len(text)].strip()


def parse(text):
    """(unix time, temp F or None, RH % or None) from a decoded observation file."""
    ts = None
    for line in text.split("\n")[:3]:              # "... / 2026.12.15 1252 UTC"
        k = line.find(" UTC")
        if k >= 15:
            d, hm = line[k - 15:k].split(" ")
            y, mo, da = d.split(".")
            ts = time.mktime((int(y), int(mo), int(da), int(hm[:2]), int(hm[2:]), 0, 0, 0)) \
                + EPOCH_DIFF
            break
    if ts is None:
        raise ValueError("no observation time")

    tf = None
    ob = _after(text, "ob:") or ""
    for g in ob.split(" "):                        # T-group: temperature in tenths of a C
        if len(g) == 9 and g[0] == "T" and g[1:].isdigit():
            tc = int(g[2:5]) / 10
            tf = (-tc if g[1] == "1" else tc) * 9 / 5 + 32
            break
    if tf is None:                                 # no T-group: "Temperature: 28.9 F (-1.7 C)"
        t = _after(text, "Temperature:")
        if t and " F" in t:
            tf = float(t.split(" F")[0])

    rh = None
    r = _after(text, "Relative Humidity:")         # "61%"
    if r and r.rstrip("%").isdigit():
        rh = float(r.rstrip("%"))
    return ts, tf, rh


def fetch(wdt=None):
    """Read the latest observation into `outdoor` and add it to the 24 h history.
    Returns True if it is a new observation."""
    stn = config.NWS_STATION.upper()
    body = _get("/data/observations/metar/decoded/%s.TXT" % stn, wdt)
    ts, tf, rh = parse(body.decode())
    body = None
    gc.collect()
    outdoor["station"] = stn
    outdoor["fetched"] = unix_now()
    log("NWS %s: %s F, %s %%RH, observed %d min ago" % (
        stn, "--" if tf is None else "%.1f" % tf,
        "--" if rh is None else "%.0f" % rh, (unix_now() - ts) // 60))
    if ts <= outdoor["obs"]:
        return False                               # same observation as last time
    outdoor["obs"], outdoor["t"], outdoor["rh"] = ts, tf, rh
    if tf is not None:
        cut = ts - 25 * 3600                       # keep ~24 h (+1 h so the chart edge is filled)
        n = 0
        while n < len(outdoor["ts"]) and outdoor["ts"][n] < cut:
            n += 1
        if n:
            outdoor["ts"], outdoor["v"], outdoor["h"] = \
                outdoor["ts"][n:], outdoor["v"][n:], outdoor["h"][n:]
        outdoor["ts"].append(ts)
        outdoor["v"].append(tf)
        outdoor["h"].append(rh if rh is not None else float("nan"))
    save()
    return True


HIST_FILE = "nws_hist.json"


def save():
    """Keep the outdoor history on flash so a reboot (e.g. out of memory) doesn't lose it.
    Written only when a new observation arrives (about once an hour)."""
    try:
        h = [None if x != x else round(x, 1) for x in outdoor["h"]]
        with open(HIST_FILE, "w") as f:
            json.dump({"stn": outdoor["station"], "obs": outdoor["obs"], "t": outdoor["t"],
                       "rh": outdoor["rh"], "ts": list(outdoor["ts"]),
                       "v": [round(x, 1) for x in outdoor["v"]], "h": h}, f)
    except Exception as e:
        log("NWS history not saved:", e)


def load():
    """Restore the outdoor history saved before the last reboot (needs the clock set)."""
    try:
        with open(HIST_FILE) as f:
            d = json.load(f)
    except Exception:
        return
    if d.get("stn") != config.NWS_STATION.upper():
        return
    cut = unix_now() - 25 * 3600
    for t, v, h in zip(d["ts"], d["v"], d["h"]):
        if t >= cut:
            outdoor["ts"].append(t)
            outdoor["v"].append(v)
            outdoor["h"].append(float("nan") if h is None else h)
    if d.get("obs", 0) >= cut:
        outdoor["obs"], outdoor["t"], outdoor["rh"] = d["obs"], d["t"], d["rh"]
    outdoor["station"] = d["stn"]
    log("NWS history restored:", len(outdoor["ts"]), "points")
