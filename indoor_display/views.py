# views.py - screen drawing for the CYD home display (all views)

from shared import *
from ili9341 import ILI9341, rgb, W, H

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
HUM = rgb(0x50, 0xA0, 0xFF)         # humidity value and chart line
WET = rgb(0xFF, 0x20, 0x20)
DRY = rgb(0x00, 0xFF, 0x00)
LIVE = rgb(0x00, 0xFF, 0x00)

# Chart area
CL, CR, CT, CB = 34, 6, 72, 14
PW, PH = W - CL - CR, H - CT - CB

tft = ILI9341()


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
    oom = status_txt[0] == "OUT OF MEM"
    tft.fill_rect(W - 106, 8, 10, 10, LIVE if live else RED if oom else GREY)
    tft.text("%-12s" % status_txt[0][:12], W - 92, 9, RED if oom else DIM, BLACK, 1)


def span_of(ts, vals, t0):
    """(min, max) of vals where ts >= t0 and the value is a number, or None."""
    lo = hi = None
    for i in range(len(ts)):
        if ts[i] >= t0:
            x = vals[i]
            if x == x:
                if lo is None or x < lo:
                    lo = x
                if hi is None or x > hi:
                    hi = x
    return None if lo is None else (lo, hi)


def line(ts, vals, X, Y, t0, gap, color):
    """Data line, 2 px, broken across gaps and missing (NaN) values. True if drawn."""
    prev = None
    drawn = False
    for i in range(len(ts)):
        if ts[i] < t0 or vals[i] != vals[i]:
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
    return drawn


def plot(ts, vals, now, span, y_max, step, ticks, color, gap, refs=(), wet=None, interval=0,
         y_min=0, vals2=None, color2=None):
    """Line chart of (ts, vals) over [now - span, now], y axis y_min..y_max.
    vals2 (optional): second series on a 0-100 scale, labelled on the right in color2."""
    tft.fill_rect(0, CT - 6, W, H - CT + 6, BLACK)
    t0 = now - span
    pw = PW - (22 if vals2 is not None else 0)

    def X(t):
        return CL + int((t - t0) * pw / span)

    def Y(v):
        return CT + PH - int((min(max(v, y_min), y_max) - y_min) * PH / (y_max - y_min))

    v = float(y_min)
    while v <= y_max + 1e-9:                          # y grid + labels
        y = Y(v)
        tft.hline(CL, y, pw, GRID)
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
            tft.dashed_hline(CL, Y(ref), pw, col)
    tft.vline(CL, CT, PH + 1, AXIS)                   # axes
    tft.hline(CL, CT + PH, pw, AXIS)

    def Y2(v):
        return CT + PH - int(min(max(v, 0), 100) * PH / 100)
    if vals2 is not None:                             # right axis, 0-100
        tft.vline(CL + pw, CT, PH + 1, AXIS)
        for v in (0, 25, 50, 75, 100):
            y = Y2(v)
            tft.hline(CL + pw - 2, y, 3, color2)
            tft.text("%d" % v, CL + pw + 4, y - 4, color2, BLACK, 1)

    if wet is not None:                               # water events along the bottom
        for i in range(len(ts)):
            if wet[i] and ts[i] >= t0:
                x0, x1 = X(ts[i] - interval // 2), X(ts[i] + interval // 2)
                tft.fill_rect(x0, CT + PH - 4, max(2, x1 - x0), 4, WET)

    drawn = line(ts, vals, X, Y, t0, gap, color)
    if vals2 is not None:
        drawn = line(ts, vals2, X, Y2, t0, gap, color2) or drawn
    if not drawn:
        tft.text("waiting for history...", CL + PW // 2 - 88, CT + PH // 2 - 4, GREY, BLACK, 1)
    draw_page_dots()


def chart_now(ts):
    if not clock_ok() and len(ts):
        return ts[-1]                 # no NTP yet: anchor the window on the newest point
    return unix_now()


# ---------------- outdoor view (National Weather Service) ----------------
def outdoor_value():
    t, rh = outdoor["t"], outdoor["rh"]
    age = unix_now() - outdoor["obs"] if outdoor["obs"] else None
    fresh = age is not None and age < OUT_STALE_S
    if t is None:
        tft.text("  -- ", 4, 30, GREY, BLACK, 4)
    else:
        tft.text("%5.1f" % t, 4, 30, TEMP if fresh else GREY, BLACK, 4)
    tft.fill_rect(170, 32, 6, 6, DIM)                 # degree sign + F
    tft.fill_rect(172, 34, 2, 2, BLACK)
    tft.text("F", 180, 32, DIM, BLACK, 2)
    tft.text("RH %-6s" % (("%.0f%%" % rh) if rh is not None else "--"), 170, 54,
             HUM if fresh else GREY, BLACK, 1)
    if outdoor["oom"]:
        tft.text("OUT OF MEM", 238, 54, RED, BLACK, 1)
    else:
        if age is None:
            a = "no data"
        elif age < 5400:
            a = "%dm ago" % (age // 60)
        else:
            a = "%dh ago" % (age // 3600)
        tft.text("%-10s" % a, 238, 54, DIM if fresh else RED, BLACK, 1)
    tft.text("%-6s" % outdoor["station"][:6], 160, 10, DIM, BLACK, 1)


def outdoor_chart():
    ts, v = outdoor["ts"], outdoor["v"]
    now = chart_now(ts)
    rng = span_of(ts, v, now - 86400)
    if rng:
        lo, hi = rng
        step = 5 if hi - lo <= 25 else 10 if hi - lo <= 60 else 20
        y_min = int((lo - 1) // step) * step
        y_max = int(-((-(hi + 1)) // step)) * step
        if y_max - y_min < 2 * step:
            y_max = y_min + 2 * step
    else:
        y_min, y_max, step = 20, 80, 10
    plot(ts, v, now, 86400, y_max, step, radon_ticks, TEMP_LINE, OUT_GAP_S, y_min=y_min,
         vals2=outdoor["h"], color2=HUM)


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
    rng = span_of(ts, v, now - 86400)
    max_v = rng[1] if rng else 0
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
    rng = span_of(ts, d["t"], now - 7 * 86400)
    y_max = 100
    if rng and rng[1] > 100:
        y_max = (int(rng[1]) // 20 + 1) * 20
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


def set_status(s):
    status_txt[0] = s
    draw_status()
