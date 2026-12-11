OUTDOOR SENSOR NODE (Seeed XIAO ESP32-C3 + SHT45) - INSTALL
===========================================================

Installs the program files (main.py, link_tx.py, sht45.py, th_packet.py)
into the board's root folder.

config.py (INDOOR_MAC and other settings) is NOT in the repository or the
package. Set it up once per board (see below); reinstalling never touches it.


WAKE THE BOARD FIRST
--------------------
The node spends almost all its time in deep sleep, so it won't answer on USB.
Get it to the >>> prompt in one of these ways:
  - Hold BOOT while pressing RESET (safe mode: it stays awake), or
  - Plug it in and press Ctrl-C during the 5-second pause after power-up.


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
    mip.install("github:dxdevoe/th_monitor/outdoor_node", target="/")

Then create config.py (below) and press RESET (without holding BOOT) to
start the node.


FROM A COMPUTER (board on USB and awake; no WiFi needed on the board)
--------------------------------------------------------------------
    mpremote mip install --target / github:dxdevoe/th_monitor/outdoor_node
    mpremote cp config.py :
    mpremote reset


CONFIG.PY (once per board)
--------------------------
Copy config_example.py to config.py on your computer, set INDOOR_MAC to the
indoor display's MAC address (it prints "ESP-NOW MAC: ..." at startup, or run
import get_mac_address on it), and upload it while the node is awake:

    mpremote cp config.py :

(or save it to the board from Thonny). .gitignore keeps config.py out of the
repository.


NOTES
-----
- target="/" (or --target /) is required: without it mip installs into /lib
  and main.py will not run at boot.
- To install from a branch other than main, add @branch to the end, e.g.
  github:dxdevoe/th_monitor/outdoor_node@dev
- The node never joins WiFi in normal use (it only sends ESP-NOW packets);
  the WiFi connection above is only for downloading the files.
