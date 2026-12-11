# sht45.py - minimal Sensirion SHT45 driver (I2C address 0x44)

import time

ADDR = 0x44
CMD_MEASURE_HIGH = 0xFD       # high repeatability, ~8.3 ms
CMD_HEATER_200MW_1S = 0x39    # 200 mW heater for 1 s, then a measurement
CMD_SOFT_RESET = 0x94


def _crc8(data):
    crc = 0xFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = ((crc << 1) ^ 0x31) & 0xFF if crc & 0x80 else (crc << 1) & 0xFF
    return crc


class SHT45:
    def __init__(self, i2c, addr=ADDR):
        self.i2c, self.addr = i2c, addr

    def _cmd(self, cmd, wait_ms):
        self.i2c.writeto(self.addr, bytes((cmd,)))
        time.sleep_ms(wait_ms)
        d = self.i2c.readfrom(self.addr, 6)
        if _crc8(d[0:2]) != d[2] or _crc8(d[3:5]) != d[5]:
            raise OSError("SHT45 CRC error")
        t_raw = (d[0] << 8) | d[1]
        h_raw = (d[3] << 8) | d[4]
        temp_c = -45 + 175 * t_raw / 65535
        rh = min(100.0, max(0.0, -6 + 125 * h_raw / 65535))
        return temp_c, rh

    def measure(self):
        """(temp_c, rh_percent)"""
        return self._cmd(CMD_MEASURE_HIGH, 10)

    def heater_pulse(self):
        """Drive off condensation / creep after long periods at high RH.
        The sensor reads high for a few minutes afterwards, so call this
        right before sleeping, not before a measurement."""
        self._cmd(CMD_HEATER_200MW_1S, 1100)

    def reset(self):
        self.i2c.writeto(self.addr, bytes((CMD_SOFT_RESET,)))
        time.sleep_ms(2)
