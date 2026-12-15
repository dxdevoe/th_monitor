INDOOR DISPLAY (ESP32-2432S028R "Cheap Yellow Display") - INSTALL
==================================================================

Installs the program files (main.py, shared.py, views.py, data.py, nws.py,
ili9341.py, touch.py, mqtt_stream.py, wifi.py) plus umqtt.simple into the
board's root folder.

Views (tap the screen to cycle): Outdoor, Radon, Attic, Crawlspace.
Outdoor shows National Weather Service observations (api.weather.gov) for the
station forecast.weather.gov lists under "Current conditions at" for NWS_LAT /
NWS_LON in config.py (or set NWS_STATION, e.g. "KDCA"). The latest observation
is read every 10 min; the 24 h temperature (red, left scale) and humidity
(blue, right scale) chart is built from those readings in RAM, so it starts
empty after a reboot. Stations report about once an hour.

The program is split into several modules on purpose: the board compiles each
.py when it is imported, and compiling one large file takes enough RAM that the
TLS connection to the MQTT broker fails. Keep each module small when editing.

config.py (WiFi and MQTT credentials) is in the repository with placeholder
values but is NOT part of the package. Set it up once per board (see below);
reinstalling never touches it.


ON THE BOARD (REPL, e.g. in Thonny)
-----------------------------------
mip needs a WiFi connection. Put in your network name and password, then
either paste this into a new Thonny editor tab and click Run (it runs on the
board), or paste it at the >>> prompt (keep the blank line):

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
- Files left over from the outdoor-node version (link_rx.py, th_packet.py,
  get_mac_address.py) are no longer used and can be deleted from the board.
- If the board's config.py predates the NWS version, the NWS settings default
  to the values in the repository's config.py.

If an earlier install left precompiled .mpy files on the board, they are
ignored (MicroPython loads the .py first) and can be deleted:
import os; [os.remove(f) for f in os.listdir() if f.endswith(".mpy")]
