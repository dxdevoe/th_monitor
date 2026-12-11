# link_rx.py - ESP-NOW receiver for the indoor display (CYD).
#
# Runs alongside the normal WiFi/MQTT connection on the same STA interface.
# The outdoor node finds this board's channel by scanning, so nothing here
# depends on which channel the router uses.
#
# WiFi power saving must be off, or the radio sleeps between beacons and
# misses ESP-NOW packets.

import time
import espnow
import network
import th_packet


def mac_str(b):
    return ":".join("%02x" % x for x in b)


class Receiver:
    def __init__(self, wlan, sender_mac=None):
        """sender_mac: 'aa:bb:..' to accept only the outdoor node (None = accept any TH packet)."""
        self.wlan = wlan
        self.only = bytes(int(x, 16) for x in sender_mac.split(":")) if sender_mac else None
        self.e = None
        self.received = 0
        self.lost = 0
        self._last_seq = None
        self.start()

    @property
    def mac(self):
        return mac_str(self.wlan.config("mac"))

    def start(self):
        """(Re)start ESP-NOW. Call again after the WiFi interface was restarted."""
        try:
            self.wlan.config(pm=network.WLAN.PM_NONE)
        except (AttributeError, ValueError):
            try:
                self.wlan.config(pm=0)
            except Exception:
                pass
        if self.e is None:
            self.e = espnow.ESPNow()
        self.e.active(False)
        self.e.active(True)

    def stop(self):
        """Pause ESP-NOW and release its buffers (e.g. during a TLS handshake, which
        needs ~40 KB of system RAM that ESP-NOW + WiFi otherwise leave too little of)."""
        if self.e is not None:
            self.e.active(False)

    def poll(self):
        """Return a list of decoded packets received since the last call (non-blocking).
        Each dict also has 'mac', 'rssi' (dBm or None), and 'lost' (packets missed before it)."""
        out = []
        while True:
            try:
                mac, msg = self.e.irecv(0)
            except OSError:
                break
            if mac is None:
                break
            if self.only and bytes(mac) != self.only:
                continue
            pkt = th_packet.decode(msg)
            if pkt is None:
                continue
            seq = pkt["seq"]
            lost = 0
            if self._last_seq is not None and not pkt["flags"] & th_packet.FLAG_COLD_BOOT:
                lost = (seq - self._last_seq - 1) & 0xFFFF
                if lost > 1000:          # sender reset or duplicate; don't count
                    lost = 0
            self._last_seq = seq
            self.lost += lost
            self.received += 1
            pkt["lost"] = lost
            pkt["mac"] = mac_str(mac)
            try:
                pkt["rssi"] = self.e.peers_table[bytes(mac)][0]
            except (KeyError, AttributeError, TypeError):
                pkt["rssi"] = None
            pkt["rx_ms"] = time.ticks_ms()
            out.append(pkt)
        return out
