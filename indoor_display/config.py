# config.py - network settings for the CYD home display

# WiFi networks to try, in order (passed to wifi.connect)
SSIDS = ["notyours"]
PASSWORDS = ["00000fffff"]

# EMQX broker (same deployment and account as the web page; MQTT over TLS)
MQTT_HOST = "sfff2aaf.ala.eu-central-1.emqxsl.com"
MQTT_PORT = 8883
MQTT_USER = "ddev"
MQTT_PASS = "q1q1q1"

# Radon: state {"radon_pci" or "radon_bq", "uptime_s", ...}; history {"points": [[ts, pci], ...]} (24 h)
TOPIC_RADON_STATE = b"radoneye_state"
TOPIC_RADON_HISTORY = b"radoneye_history"

# HVAC zones: hvac_<zone>_state {"ts", "temp_f", "humidity", "wet"}
#             hvac_<zone>_history {"interval_s", "points": [[ts, temp_f, humidity, wet], ...]} (7 d)
HVAC_ZONES = ("attic", "crawlspace")

# Outdoor view: National Weather Service observations (api.weather.gov).
# The station is the one forecast.weather.gov shows under "Current conditions at" for
# this location; set NWS_STATION (e.g. "KDCA") to use a specific station instead.
NWS_LAT, NWS_LON = 38.9849, -77.0927
NWS_STATION = None
NWS_INTERVAL_S = 600                      # read the latest observation every 10 min
NWS_USER_AGENT = "th_monitor CYD home display"   # NWS asks apps to identify themselves
