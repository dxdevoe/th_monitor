# config.py - network settings for the CYD home display

# WiFi networks to try, in order (passed to wifi.connect)
SSIDS = ["your-ssid"]
PASSWORDS = ["your-password"]

# EMQX broker (same deployment and account as the web page; MQTT over TLS)
MQTT_HOST = "sfff2aaf.ala.eu-central-1.emqxsl.com"
MQTT_PORT = 8883
MQTT_USER = "your-mqtt-user"
MQTT_PASS = "your-mqtt-password"

# Radon: state {"radon_pci" or "radon_bq", "uptime_s", ...}; history {"points": [[ts, pci], ...]} (24 h)
TOPIC_RADON_STATE = b"radoneye_state"
TOPIC_RADON_HISTORY = b"radoneye_history"

# HVAC zones: hvac_<zone>_state {"ts", "temp_f", "humidity", "wet"}
#             hvac_<zone>_history {"interval_s", "points": [[ts, temp_f, humidity, wet], ...]} (7 d)
HVAC_ZONES = ("attic", "crawlspace")

# Outdoor view: National Weather Service observations for this station: the 4-letter ID
# forecast.weather.gov shows under "Current conditions at" for your location.
NWS_STATION = "KCGS"
NWS_INTERVAL_S = 600                      # read the latest observation every 10 min
NWS_USER_AGENT = "th_monitor CYD home display"   # NWS asks apps to identify themselves
