import os

MONGO_URI = os.environ["MONGO_URI"]
MONGO_DB = os.getenv("MONGO_DB", "mongo_siemdb")

ROUTER_URL = os.getenv("ROUTER_URL", "http://192.0.2.1")
ROUTER_USER = os.getenv("ROUTER_USER", "admin")
ROUTER_PASSWORD = os.getenv("ROUTER_PASSWORD", "")

POLL_INTERVAL_SECONDS = int(os.getenv("POLL_INTERVAL_SECONDS", "60"))
SENSOR_ID = os.getenv("ROUTER_SENSOR_ID", "tplink-router")
