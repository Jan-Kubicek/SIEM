from pymongo import MongoClient

from . import config

client = MongoClient(
    config.MONGO_URI,
    serverSelectionTimeoutMS=5000,
    appname="siem-collector",
)
db = client[config.MONGO_DB]
