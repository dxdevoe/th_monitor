OUTDOOR SENSOR NODE (Seeed XIAO ESP32-C3 + SHT45) - INSTALL
===========================================================

Installs all files (main.py, config.py, link_tx.py, sht45.py, th_packet.py)
into the board's root folder. Reinstalling overwrites every file, including
config.py, with the GitHub copy, so set INDOOR_MAC in config.py on GitHub
first.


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

Then press RESET (without holding BOOT) to start the node.


FROM A COMPUTER (board on USB and awake; no WiFi needed on the board)
--------------------------------------------------------------------
    mpremote mip install --target / github:dxdevoe/th_monitor/outdoor_node
    mpremote reset


NOTES
-----
- target="/" (or --target /) is required: without it mip installs into /lib
  and main.py will not run at boot.
- To install from a branch other than main, add @branch to the end, e.g.
  github:dxdevoe/th_monitor/outdoor_node@dev
- The node never joins WiFi in normal use (it only sends ESP-NOW packets);
  the WiFi connection above is only for downloading the files.
