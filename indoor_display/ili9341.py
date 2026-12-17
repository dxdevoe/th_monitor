# ili9341.py - minimal ILI9341V driver for the Hosyond ES3C28P (ESP32-S3, 2.8" IPS)
# Pins (lcdwiki ES3C28P): SCK 12, MOSI 11, MISO 13, CS 10, DC 46, backlight 45 (high = on);
# the panel's reset is tied to the ESP32-S3 reset, so a software reset is used.
# Everything is drawn straight to the panel with clipped rectangles (no framebuffer).

import time
import framebuf
from machine import Pin, SPI

W, H = 320, 240
MADCTL = 0xA8   # landscape (0x68: landscape turned 180 degrees; clear 0x08 if red/blue swapped)


def rgb(r, g, b):
    """RGB888 -> RGB565 as 2 bytes in panel (big-endian) order."""
    c = ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)
    return bytes((c >> 8, c & 0xFF))


class ILI9341:
    def __init__(self, sck=12, mosi=11, miso=13, cs=10, dc=46, bl=45, baud=40_000_000):
        self.spi = SPI(1, baudrate=baud, sck=Pin(sck), mosi=Pin(mosi), miso=Pin(miso))
        self.cs = Pin(cs, Pin.OUT, value=1)
        self.dc = Pin(dc, Pin.OUT, value=0)
        self.bl = Pin(bl, Pin.OUT, value=0)
        self._cmd(0x01)                     # software reset
        time.sleep_ms(150)
        # power, timing and gamma settings from the maker's ES3C28P driver
        for c, d in ((0xCF, b"\x00\xC1\x30"), (0xED, b"\x64\x03\x12\x81"),
                     (0xE8, b"\x85\x00\x78"), (0xCB, b"\x39\x2C\x00\x34\x02"),
                     (0xF7, b"\x20"), (0xEA, b"\x00\x00"), (0xC0, b"\x13"), (0xC1, b"\x13"),
                     (0xC5, b"\x22\x35"), (0xC7, b"\xBD"), (0xB6, b"\x0A\xA2"),
                     (0x3A, b"\x55"),                       # 16-bit colour
                     (0xF6, b"\x01\x30"), (0xB1, b"\x00\x1B"), (0xF2, b"\x00"), (0x26, b"\x01"),
                     (0xE0, b"\x0F\x35\x31\x0B\x0E\x06\x49\xA7\x33\x07\x0F\x03\x0C\x0A\x00"),
                     (0xE1, b"\x00\x0A\x0F\x04\x11\x08\x36\x58\x4D\x07\x10\x0C\x32\x34\x0F")):
            self._cmd(c, d)
        self._cmd(0x36, bytes((MADCTL,)))   # orientation
        self._cmd(0x21)                     # display inversion on (this IPS panel needs it)
        self._cmd(0x11)                     # sleep out
        time.sleep_ms(120)
        self._cmd(0x29)                     # display on
        self.bl.value(1)

    def _cmd(self, c, data=None):
        self.cs(0)
        self.dc(0)
        self.spi.write(bytes((c,)))
        if data:
            self.dc(1)
            self.spi.write(data)
        self.cs(1)

    def _window(self, x, y, w, h):
        x1, y1 = x + w - 1, y + h - 1
        self._cmd(0x2A, bytes((x >> 8, x & 0xFF, x1 >> 8, x1 & 0xFF)))
        self._cmd(0x2B, bytes((y >> 8, y & 0xFF, y1 >> 8, y1 & 0xFF)))
        self.cs(0)
        self.dc(0)
        self.spi.write(b"\x2C")
        self.dc(1)

    def fill_rect(self, x, y, w, h, color):
        # clip to screen (an oversize window makes the panel wrap pixels into the next row)
        if x < 0:
            w += x
            x = 0
        if y < 0:
            h += y
            y = 0
        w = min(w, W - x)
        h = min(h, H - y)
        if w <= 0 or h <= 0:
            return
        self._window(x, y, w, h)
        n = w * h
        if n >= 256:
            chunk = color * 256
            while n >= 256:
                self.spi.write(chunk)
                n -= 256
        if n:
            self.spi.write(color * n)
        self.cs(1)

    def fill(self, color):
        self.fill_rect(0, 0, W, H, color)

    def hline(self, x, y, w, color):
        self.fill_rect(x, y, w, 1, color)

    def vline(self, x, y, h, color):
        self.fill_rect(x, y, 1, h, color)

    def dashed_hline(self, x, y, w, color, on=4, off=3):
        end = x + w
        while x < end:
            self.fill_rect(x, y, min(on, end - x), 1, color)
            x += on + off

    def text(self, s, x, y, fg, bg, scale=1):
        """8x8 built-in font scaled by pixel replication; clipped to the screen."""
        s = s[:max(0, (W - x) // (8 * scale))]
        if not s or y < 0 or y + 8 * scale > H:
            return
        w = 8 * len(s)
        mono = framebuf.FrameBuffer(bytearray(w), w, 8, framebuf.MONO_VLSB)
        mono.text(s, 0, 0, 1)
        self._window(x, y, w * scale, 8 * scale)
        row = bytearray(w * scale * 2)
        f0, f1, b0, b1 = fg[0], fg[1], bg[0], bg[1]
        for py in range(8):
            i = 0
            for px in range(w):
                on = mono.pixel(px, py)
                c0, c1 = (f0, f1) if on else (b0, b1)
                for _ in range(scale):
                    row[i] = c0
                    row[i + 1] = c1
                    i += 2
            for _ in range(scale):
                self.spi.write(row)
        self.cs(1)
