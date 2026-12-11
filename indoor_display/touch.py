# touch.py - XPT2046 resistive touch controller on the ESP32-2432S028R
# Only detects taps (pressure); no coordinate calibration needed.
# CYD touch pins: CLK 25, MOSI 32, MISO 39, CS 33, IRQ 36 (low while touched).

import time
from machine import Pin, SoftSPI


class Touch:
    Z_MIN = 300            # pressure threshold; raise if you get phantom taps
    DEBOUNCE_MS = 350

    def __init__(self, sck=25, mosi=32, miso=39, cs=33, irq=36):
        # Bit-banged SPI: the touch chip needs only a few bytes per poll, and a hardware
        # SPI host would reserve system RAM that the TLS handshake needs.
        self.spi = SoftSPI(baudrate=1_000_000, polarity=0, phase=0,
                           sck=Pin(sck), mosi=Pin(mosi), miso=Pin(miso))
        self.cs = Pin(cs, Pin.OUT, value=1)
        self.irq = Pin(irq, Pin.IN)
        self._buf = bytearray(2)
        self._down = False
        self._last = 0
        self._read(0xD0)   # any conversion with PD bits = 00 leaves PENIRQ enabled

    def _read(self, cmd):
        self.cs(0)
        self.spi.write(bytes((cmd,)))
        self.spi.readinto(self._buf)
        self.cs(1)
        return ((self._buf[0] << 8) | self._buf[1]) >> 3      # 12-bit result

    def pressed(self):
        if self.irq.value():                                   # IRQ high = not touched
            return False
        z = self._read(0xB0) + 4095 - self._read(0xC0)         # Z1 + 4095 - Z2
        self._read(0xD0)
        return z > self.Z_MIN

    def tapped(self):
        """True once per touch (on press), with debounce."""
        p = self.pressed()
        now = time.ticks_ms()
        tap = p and not self._down and time.ticks_diff(now, self._last) > self.DEBOUNCE_MS
        if tap:
            self._last = now
        self._down = p
        return tap
