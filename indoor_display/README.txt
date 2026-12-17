INDOOR DISPLAY (Hosyond ES3C28P, ESP32-S3) - INSTALL
====================================================

MicroPython firmware: ESP32_GENERIC_S3, SPIRAM_OCT variant (the board's N16R8
module has 8 MB octal PSRAM), v1.29. In Thonny: Tools > Options > Interpreter
> Install or update MicroPython (esptool), variant "Espressif - ESP32-S3",
"Octal-SPIRAM". Hold BOOT and tap RESET first if the port doesn't appear.
Check at the >>> prompt: import gc; gc.mem_free() should show several MB.

Pins (set as defaults in ili9341.py and touch.py):
  display ILI9341V: SCK 12, MOSI 11, MISO 13, CS 10, DC 46, backlight 45
  touch FT6336G:    SDA 16, SCL 15, RST 18, INT 17

Installs the program files (main.py, app.py, shared.py, views.py, data.py,
nws.py, ili9341.py, touch.py, mqtt_stream.py, wifi.py) plus umqtt.simple
into the board's root folder.

Views (tap the screen to cycle): Outdoor, Radon, Attic, Crawlspace.
Outdoor shows National Weather Service observations for NWS_STATION in
config.py (default "KCGS"): use the 4-letter ID forecast.weather.gov lists
under "Current conditions at" for your location. The latest observation is
read every 10 min from
https://tgftp.nws.noaa.gov/data/observations/metar/decoded/<STATION>.TXT
(a ~1 KB text file); the 24 h temperature (red, left scale) and humidity
(blue, right scale) chart is built from those readings in RAM, so it starts
empty after a fresh install; it is saved to nws_hist.json on the board, so a
reboot keeps it. Stations report about once an hour.

Memory: each secure connection (MQTT broker, NWS) needs about 45 KB of free
system RAM, with a free block of at least 28 KB (TLS_MIN_FREE and
TLS_MIN_BLOCK in shared.py). Before each connection the display checks.
If the weather read doesn't fit beside MQTT, MQTT is closed for the read and
reconnects after it. If it still doesn't fit, the reading is skipped and the
display shows OUT OF MEM (red, in the status line and the Outdoor view). If
even MQTT can't reconnect, it saves the chart and reboots. Each "system RAM"
log line also shows the MicroPython heap's total size; if that keeps growing,
the heap is taking system RAM it never gives back.

config.py (WiFi and MQTT credentials) is in the repository with placeholder
values but is NOT part of the package. Set it up once per board (see below);
reinstalling never touches it.


ON THE BOARD (REPL, e.g. in Thonny)
-----------------------------------
If an earlier version left precompiled .mpy files on the board, delete them
(MicroPython loads the .py first, so they are unused):

import os
for f in os.listdir():
    if f.endswith(".mpy"):
        os.remove(f); print("deleted", f)

Install: mip needs a WiFi connection. Put in your network name and
password, then either paste this into a new Thonny editor tab and click Run
(it runs on the board), or paste it at the >>> prompt (keep the blank line):

import network, time, mip
w = network.WLAN(network.STA_IF)
w.active(True)
w.connect("your-ssid", "your-password")
while not w.isconnected(): time.sleep(0.5)

mip.install("github:dxdevoe/th_monitor/indoor_display", target="/")

Then upload your config.py (below) and press the RESET button
(or run: import machine; machine.reset()).

If the display app is already running, press Ctrl-C first to get the >>>
prompt.


FROM A COMPUTER (board on USB; no WiFi needed on the board)
----------------------------------------------------------
mpremote mip install --target / github:dxdevoe/th_monitor/indoor_display
mpremote cp config.py :
mpremote reset


CONFIG.PY (once per board)
--------------------------
Edit config.py on your computer (fill in your WiFi networks and MQTT
login; the repository copy has placeholders) and upload it:

mpremote cp config.py :

(or save it to the board from Thonny). Don't commit your filled-in
config.py: the repository copy should keep its placeholders.


NOTES
-----
- target="/" (or --target /) is required: without it mip installs into /lib
  and main.py will not run at boot.
- To install from a branch other than main, add @branch to the end, e.g.
  github:dxdevoe/th_monitor/indoor_display@dev
- If the board's config.py predates the NWS version, the NWS settings default
  to the values in the repository's config.py (station KCGS).

