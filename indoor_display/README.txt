INDOOR DISPLAY (ESP32-2432S028R "Cheap Yellow Display") - INSTALL
==================================================================

Installs the program files (main.py, shared.py, views.py, data.py,
ili9341.py, touch.py, mqtt_stream.py, link_rx.py, th_packet.py, wifi.py,
get_mac_address.py) plus umqtt.simple into the board's root folder.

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
- MAC address (for registering on a network, and for INDOOR_MAC on the
  outdoor node):  import get_mac_address
  The display app also prints it at startup as "ESP-NOW MAC: ...".

If an earlier install left precompiled .mpy files on the board, they are
ignored (MicroPython loads the .py first) and can be deleted:
import os; [os.remove(f) for f in os.listdir() if f.endswith(".mpy")]
