# link_tx.py - ESP-NOW sender for the outdoor sensor node (XIAO ESP32-C3).
#
# ESP-NOW only works if sender and receiver are on the same WiFi channel. The
# indoor display is joined to the house WiFi, so its channel is whatever the
# router uses (and can change). The sender therefore:
#   1. tries the channel that worked last time (kept across deep sleep by the caller),
#   2. if no ACK, scans channels 1-13 until the indoor node ACKs,
# and reports the channel that worked so the caller can cache it.
#
# Unicast packets are ACKed at the MAC layer, so send(..., True) tells us whether
# the indoor node actually received the packet.

import time
import network
import espnow

CHANNELS = tuple(range(1, 14))
RETRIES_ON_CACHED = 3


def parse_mac(s):
    """'aa:bb:cc:dd:ee:ff' -> 6 bytes."""
    return bytes(int(x, 16) for x in s.replace("-", ":").split(":"))


class Sender:
    def __init__(self, peer_mac):
        self.peer = parse_mac(peer_mac) if isinstance(peer_mac, str) else peer_mac
        self.sta = network.WLAN(network.STA_IF)
        self.sta.active(True)
        try:
            self.sta.disconnect()          # never join a network; ESP-NOW only
        except OSError:
            pass
        self.e = espnow.ESPNow()
        self.e.active(True)
        self.e.add_peer(self.peer)         # channel 0 = follow the radio's current channel

    def _send_on(self, ch, msg):
        self.sta.config(channel=ch)
        try:
            return self.e.send(self.peer, msg, True)   # True only if the peer ACKed
        except OSError:
            return False

    def send(self, make_msg, cached_channel):
        """make_msg(tries, scanned) -> bytes. Returns (channel or None, tries)."""
        tries = 0
        for _ in range(RETRIES_ON_CACHED):
            tries += 1
            if self._send_on(cached_channel, make_msg(tries, False)):
                return cached_channel, tries
            time.sleep_ms(15)
        for ch in CHANNELS:
            if ch == cached_channel:
                continue
            tries += 1
            if self._send_on(ch, make_msg(tries, True)):
                return ch, tries
        return None, tries

    def close(self):
        try:
            self.e.active(False)
        finally:
            self.sta.active(False)
