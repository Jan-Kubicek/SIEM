import os

MONGO_URI = os.environ["MONGO_URI"]
MONGO_DB = os.getenv("MONGO_DB", "mongo_siemdb")
RULES_PATH = os.getenv("RULES_PATH", "/rules/rules.yaml")
POLL_INTERVAL_SECONDS = int(os.getenv("ALERT_POLL_INTERVAL_SECONDS", "60"))
