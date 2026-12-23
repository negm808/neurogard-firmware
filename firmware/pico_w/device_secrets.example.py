# Copy to device_secrets.py on the Pico W. Never commit the real file.
WIFI_SSID = ""          # 2.4 GHz network shared with the laptop (the Pico W has no 5 GHz)
WIFI_PASSWORD = ""
DEVICE_TOKEN = ""       # must equal BRACELET_DEVICE_TOKEN in the project's .env
DEVICE_ID = "pico-w"
BACKEND_HOST = ""       # laptop's private Wi-Fi IPv4 address (backend on port 8100)
BACKEND_PORT = 8100
