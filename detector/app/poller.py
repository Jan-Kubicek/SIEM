import logging
import time
from datetime import datetime, timezone

from pymongo import MongoClient

from . import config, engine
from .rules_loader import load_rules

log = logging.getLogger("detector")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    db = MongoClient(config.MONGO_URI, serverSelectionTimeoutMS=5000, appname="siem-detector")[config.MONGO_DB]
    db.alerts.create_index("alert_key", unique=True)   # idempotentni, bezpecne volat opakovane

    log.info("Start: pravidla z %s, interval %ss", config.RULES_PATH, config.POLL_INTERVAL_SECONDS)
    while True:
        try:
            rules = load_rules(config.RULES_PATH)
            results = engine.run_all(db, rules, datetime.now(timezone.utc))
            fired = {k: v for k, v in results.items() if v}
            if fired:
                log.info("Novych alertu: %s", fired)
            else:
                log.info("Beh dokoncen, %d pravidel, zadny novy alert", len(results))
        except Exception:
            log.exception("Vyhodnoceni pravidel selhalo")
        time.sleep(config.POLL_INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
