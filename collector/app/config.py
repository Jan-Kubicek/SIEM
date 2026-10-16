import os

MONGO_URI = os.environ["MONGO_URI"]
MONGO_DB = os.getenv("MONGO_DB", "mongo_siemdb")

# Oddělené tokeny: senzor smí jen zapisovat, čtení má vlastní token.
SENSOR_TOKEN = os.environ["SENSOR_TOKEN"]
API_READ_TOKEN = os.environ["API_READ_TOKEN"]

MAX_BATCH_EVENTS = int(os.getenv("MAX_BATCH_EVENTS", "1000"))
MAX_BODY_BYTES = int(os.getenv("MAX_BODY_BYTES", "5000000"))
