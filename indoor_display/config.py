# config.py - network settings for the CYD home display

# WiFi networks to try, in order (passed to wifi.connect)
SSIDS = ["your-ssid"]
PASSWORDS = ["your-password"]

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

# Outdoor sensor node (ESP-NOW). None accepts any outdoor-format packet; to ignore other
# senders, set the outdoor node's MAC here (the display logs it with each packet).
OUTDOOR_MAC = None
OUTDOOR_INTERVAL_S = 300                  # must match INTERVAL_S on the outdoor node
TOPIC_OUTDOOR_STATE = b"outdoor_state"    # latest outdoor reading republished here (retained)
