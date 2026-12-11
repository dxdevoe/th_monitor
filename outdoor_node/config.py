# config.py - outdoor sensor node (Seeed XIAO ESP32-C3)

# MAC address of the indoor display (CYD). The display prints it on its serial
# console at startup ("ESP-NOW MAC: ..."); paste it here.
INDOOR_MAC = "00:00:00:00:00:00"

INTERVAL_S = 300              # seconds between readings
DEFAULT_CHANNEL = 1           # first guess before any channel is known; set to your router's

# SHT45 on the XIAO: SDA = D4 (GPIO6), SCL = D5 (GPIO7)
I2C_SDA, I2C_SCL = 6, 7

# Heater pulse to clear condensation: when RH >= HEATER_RH, every HEATER_EVERY wakes
HEATER_RH = 95.0
HEATER_EVERY = 6              # 6 x 5 min = at most every 30 min

# Hold the BOOT button (GPIO9) while resetting to stay awake at the REPL.
SAFE_MODE_PIN = 9
# After a power-on/reset (not a deep-sleep wake), wait this long before the first
# sleep so you can press Ctrl-C or run mpremote.
COLD_BOOT_DELAY_S = 5
