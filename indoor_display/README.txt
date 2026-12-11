INDOOR DISPLAY (ESP32-2432S028R "Cheap Yellow Display") - INSTALL
==================================================================

Installs the program files (main.py, wifi.py, display/touch/MQTT/ESP-NOW
modules, get_mac_address.py) plus umqtt.simple into the board's root folder.

config.py (WiFi and MQTT credentials) is NOT in the repository or the
package. Set it up once per board (see below); reinstalling never touches it.


ON THE BOARD (REPL, e.g. in Thonny)
-----------------------------------
mip needs a WiFi connection. Paste this at the >>> prompt, with your network
name and password:

import network, time, mip
w = network.WLAN(network.STA_IF)
w.active(True)
w.connect("your-ssid", "your-password")
while not w.isconnected():
    time.sleep(0.5)
mip.install("github:dxdevoe/th_monitor/indoor_display", target="/")

Then create config.py (below) and press the RESET button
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
Copy config_example.py to config.py on your computer, fill in your WiFi
networks and MQTT login, and upload it:

    mpremote cp config.py :

(or save it to the board from Thonny). .gitignore keeps config.py out of the
repository.


NOTES
-----
- target="/" (or --target /) is required: without it mip installs into /lib
  and main.py will not run at boot.
- To install from a branch other than main, add @branch to the end, e.g.
  github:dxdevoe/th_monitor/indoor_display@dev
- MAC address (for registering on a network, and for INDOOR_MAC on the
  outdoor node):  import get_mac_address
  The display app also prints it at startup as "ESP-NOW MAC: ...".
