# touch.py - FT6336G capacitive touch controller on the Hosyond ES3C28P
# I2C: SDA 16, SCL 15; reset 18 (active low); INT 17 (low while touched).
# Only detects taps; no coordinates needed. Register layout from the maker's FT6336 driver.

import time
from machine import Pin, I2C

FT_ADDR = 0x38
REG_TOUCHES = 0x02        # number of touch points (low 4 bits)


class Touch:
    DEBOUNCE_MS = 350

    def __init__(self, sda=16, scl=15, rst=18, irq=17):
        self.rst = Pin(rst, Pin.OUT, value=1)
        self.irq = Pin(irq, Pin.IN, Pin.PULL_UP)
        self.rst(0)                       # hardware reset
        time.sleep_ms(20)
        self.rst(1)
        time.sleep_ms(300)                # controller start-up
        self.i2c = I2C(0, scl=Pin(scl), sda=Pin(sda), freq=400_000)
        self._buf = bytearray(1)
        self._down = False
        self._last = 0

    def pressed(self):
        try:
            self.i2c.readfrom_mem_into(FT_ADDR, REG_TOUCHES, self._buf)
        except OSError:                   # no answer (e.g. controller busy): no touch
            return False
        return 1 <= (self._buf[0] & 0x0F) <= 2

    def tapped(self):
        """True once per touch (on press), with debounce."""
        p = self.pressed()
        now = time.ticks_ms()
        tap = p and not self._down and time.ticks_diff(now, self._last) > self.DEBOUNCE_MS
        if tap:
            self._last = now
        self._down = p
        return tap
