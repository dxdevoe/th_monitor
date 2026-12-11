# main.py - outdoor temperature/humidity node (Seeed XIAO ESP32-C3 + SHT45)
#
# Each wake: read the SHT45, send one ESP-NOW packet to the indoor display,
# optionally pulse the sensor heater, then deep-sleep. Deep sleep restarts the
# board, so this file runs from the top every INTERVAL_S seconds.
#
# Files on the board: main.py, config.py, link_tx.py, sht45.py, th_packet.py
#
# To get back to the REPL: hold BOOT while pressing RESET, or press Ctrl-C during
# the COLD_BOOT_DELAY_S pause after plugging in.

import time
import struct
import machine
from machine import Pin, I2C

import config
import th_packet
from link_tx import Sender
from sht45 import SHT45

t_start = time.ticks_ms()

# ---- state kept across deep sleep in RTC memory: channel, seq, wakes, heater_ran ----
ST_FMT = "<BHHB"
rtc = machine.RTC()


def load_state():
    try:
        raw = rtc.memory()
        if len(raw) == struct.calcsize(ST_FMT):
            return list(struct.unpack(ST_FMT, raw))
    except Exception:
        pass
    return [config.DEFAULT_CHANNEL, 0, 0, 0]


def save_state(st):
    try:
        rtc.memory(struct.pack(ST_FMT, *st))
    except Exception:
        pass                      # no RTC memory: next wake just rescans channels


def sleep_rest():
    awake = time.ticks_diff(time.ticks_ms(), t_start)
    machine.deepsleep(max(1000, config.INTERVAL_S * 1000 - awake))


def run():
    cold = machine.reset_cause() != machine.DEEPSLEEP_RESET

    if Pin(config.SAFE_MODE_PIN, Pin.IN, Pin.PULL_UP).value() == 0:
        print("BOOT held: safe mode, staying awake")
        return
    if cold:
        print("cold boot: Ctrl-C within %d s to stop" % config.COLD_BOOT_DELAY_S)
        time.sleep(config.COLD_BOOT_DELAY_S)

    st = load_state()
    channel, seq, wakes, heater_ran = st
    seq = (seq + 1) & 0xFFFF
    flags = (th_packet.FLAG_COLD_BOOT if cold else 0) | (th_packet.FLAG_HEATER if heater_ran else 0)

    sensor = SHT45(I2C(0, scl=Pin(config.I2C_SCL), sda=Pin(config.I2C_SDA), freq=100_000))
    try:
        temp_c, rh = sensor.measure()
    except OSError as e:
        print("sensor error:", e)
        temp_c = rh = None

    sender = Sender(config.INDOOR_MAC)
    try:
        def make(tries, scanned):
            f = flags | (th_packet.FLAG_CHANNEL_SCAN if scanned else 0)
            return th_packet.encode(seq, temp_c, rh, f, tries)
        ch, tries = sender.send(make, channel)
    finally:
        sender.close()
    if ch:
        channel = ch
    print("seq %d  %s  ch %s  tries %d" % (
        seq, "%.2f C %.1f %%RH" % (temp_c, rh) if temp_c is not None else "no reading",
        ch, tries))

    heater_ran = 0
    if rh is not None and rh >= config.HEATER_RH and wakes % config.HEATER_EVERY == 0:
        try:
            sensor.heater_pulse()
            heater_ran = 1
        except OSError:
            pass

    save_state([channel, seq, (wakes + 1) & 0xFFFF, heater_ran])
    sleep_rest()


try:
    run()
except KeyboardInterrupt:
    print("stopped")
except Exception as e:            # never get stuck awake on an unexpected error
    print("error:", e)
    time.sleep(1)
    sleep_rest()
