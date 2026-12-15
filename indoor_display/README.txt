INDOOR DISPLAY (ESP32-2432S028R "Cheap Yellow Display") - INSTALL
==================================================================

Installs main.py plus the precompiled program modules (app.mpy, shared.mpy,
views.mpy, data.mpy, nws.mpy, ili9341.mpy, touch.mpy, mqtt_stream.mpy,
wifi.mpy) and umqtt.simple into the board's root folder.

Views (tap the screen to cycle): Outdoor, Radon, Attic, Crawlspace.
Outdoor shows National Weather Service observations for NWS_STATION in
config.py (default "KCGS"): use the 4-letter ID forecast.weather.gov lists
under "Current conditions at" for your location. The latest observation is
read every 10 min from
https://tgftp.nws.noaa.gov/data/observations/metar/decoded/<STATION>.TXT
(a ~1 KB text file); the 24 h temperature (red, left scale) and humidity
(blue, right scale) chart is built from those readings in RAM, so it starts
empty after a reboot. Stations report about once an hour.

The modules are installed precompiled (.mpy) on purpose: compiling .py source
on the board takes so much RAM that the TLS handshakes (MQTT broker, NWS) no
longer fit. The .py sources are in this folder for reading and editing; the
installed files come from the mpy/ folder.

AFTER EDITING A .py: rebuild the .mpy files on a computer and commit mpy/:
  pip install mpy-cross==1.29.0      (must match the board's MicroPython, v1.29)
  python build_mpy.py

config.py (WiFi and MQTT credentials) is in the repository with placeholder
values but is NOT part of the package. Set it up once per board (see below);
reinstalling never touches it.


ON THE BOARD (REPL, e.g. in Thonny)
-----------------------------------
FIRST, once, if an earlier version is on the board: delete its .py modules.
MicroPython loads a .py in preference to a .mpy of the same name, so old .py
copies would be used instead of the new modules (and would bring back the
memory problem). This keeps main.py, boot.py and config.py:

import os
for f in os.listdir():
    if f.endswith(".py") and f not in ("main.py", "boot.py", "config.py"):
        os.remove(f); print("deleted", f)

Then install. mip needs a WiFi connection. Put in your network name and
password, then either paste this into a new Thonny editor tab and click Run
(it runs on the board), or paste it at the >>> prompt (keep the blank line):

import network, time, mip
w = network.WLAN(network.STA_IF)
w.active(True)
w.connect("notyours", "00000fffff")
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
- Files left over from the outdoor-node version (link_rx.py, th_packet.py,
  get_mac_address.py) are no longer used and can be deleted from the board.
- If the board's config.py predates the NWS version, the NWS settings default
  to the values in the repository's config.py (station KCGS).

- The .mpy files must be built by mpy-cross for the same MicroPython version as
  the board (v1.29, mpy format 6.3). After a firmware upgrade that changes the
  .mpy format, rebuild with the matching mpy-cross.
