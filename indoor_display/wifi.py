# wifi.py
# Establish WiFi connection; retries until successful

import network
from utime import sleep, time

def scan(wlan):
    # Return list of visible SSIDs (empty list if scan fails)
    scan_ssids = []
    try:
        for (scan_ssid, bssid, channel, RSSI, security, hidden) in wlan.scan():
            if len(scan_ssid) > 0:
                scan_ssids.append(scan_ssid.decode('utf-8'))
    except OSError as e:
        print('Scan failed:', e)
    print('Available networks:')
    for s in scan_ssids:
        print(f'    {s}')
    return scan_ssids

def connect(ssids, passwords, wdt=None):
    # Pass the ssid and password for the desired network
    # Return the WLAN object once connected; retries forever
    # Optional wdt (machine.WDT) is fed during retries

    wlan = network.WLAN(network.STA_IF)   # station (client) mode
    wlan.active(True)

    timeout = 10            # connection timeout [s]

    # Retry rounds: rescan, then try each known network that is visible
    while True:

        if wdt:
            wdt.feed()
        wlan.disconnect()   # Disconnect first to improve reliability
        sleep(1)

        scan_ssids = scan(wlan)   # Rescan every attempt

        for ssid, password in zip(ssids, passwords):
            if ssid in scan_ssids:    # skip networks not in range
                try:
                    print(f'\nConnecting to {ssid}')
                    wlan.connect(ssid, password)
                    now = time()
                    # Wait up to timeout s for connection
                    while (time() < now+timeout) and not wlan.isconnected():
                        if wdt:
                            wdt.feed()
                        sleep(1)
                except OSError as e:
                    print(e)

                if wlan.isconnected():
                    print('Connected:')
                    print(wlan.ifconfig())
                    return wlan
                wlan.disconnect()     # clear failed attempt before next SSID

        print('No connection; retrying in 5 s')
        sleep(5)
