"""Pravidelně čte z TP-Link routeru seznam připojených zařízení a zapisuje do MongoDB:
  - kolekce `devices`: aktuální stav (první/poslední spatření, IP, hostname, aktivní ano/ne)
  - kolekce `events`: jen ZMĚNY (router_new_device, router_device_connected, router_device_disconnected)
    + jednou za cyklus router_clients_snapshot (počty klientů pro grafy)
"""
import logging
import time
from datetime import datetime, timezone

from pymongo import MongoClient, UpdateOne

from . import config

log = logging.getLogger("router-collector")


def normalize(device) -> dict:
    """Převod objektu Device z knihovny tplinkrouterc6u na obyčejný slovník."""
    conn = getattr(device, "type", None)
    return {
        "mac": str(device.macaddr).upper().replace("-", ":"),
        "ip": str(device.ipaddr),
        "hostname": getattr(device, "hostname", None) or None,
        "connection": getattr(conn, "value", str(conn)) if conn is not None else None,
        "ssid": getattr(device, "ssid", None),
        "signal": getattr(device, "signal", None),
        "active": bool(getattr(device, "active", True)),
    }


def _event(kind: str, now: datetime, mac: str | None = None, extra: dict | None = None) -> dict:
    stamp = int(now.timestamp())
    suffix = f"{mac}-{stamp}" if mac else str(stamp)
    doc = {
        "event_id": f"router-{kind}-{suffix}",   # deterministické ID = idempotentní zápis
        "timestamp": now,
        "event_type": kind,
        "sensor_id": config.SENSOR_ID,
        "received_at": now,
    }
    if mac:
        doc["mac"] = mac
    doc.update(extra or {})
    return doc


def sync(db, devices: list[dict], totals: dict, now: datetime) -> dict:
    """Porovná aktuální stav routeru s databází a zapíše změny. Vrací počty pro log."""
    current = {d["mac"]: d for d in devices if d["active"]}
    known_active = {
        doc["device_key"]
        for doc in db.devices.find({"router_active": True}, {"device_key": 1})
    }
    events: list[dict] = []

    for mac, d in current.items():
        result = db.devices.update_one(
            {"device_key": mac},
            {
                "$set": {
                    "ip": d["ip"], "hostname": d["hostname"], "connection": d["connection"],
                    "ssid": d["ssid"], "signal": d["signal"],
                    "router_active": True, "last_seen": now,
                },
                "$setOnInsert": {"first_seen": now},
            },
            upsert=True,
        )
        info = {k: d[k] for k in ("ip", "hostname", "connection", "ssid") if d.get(k) is not None}
        if result.upserted_id is not None:
            events.append(_event("router_new_device", now, mac, info))
        elif mac not in known_active:
            events.append(_event("router_device_connected", now, mac, info))

    for mac in known_active - current.keys():
        db.devices.update_one({"device_key": mac}, {"$set": {"router_active": False, "last_disconnect": now}})
        events.append(_event("router_device_disconnected", now, mac))

    events.append(_event("router_clients_snapshot", now, None, totals))
    db.events.bulk_write(
        [UpdateOne({"event_id": e["event_id"]}, {"$setOnInsert": {k: v for k, v in e.items() if k != "event_id"}}, upsert=True) for e in events],
        ordered=False,
    )
    return {"active": len(current), "events": len(events)}


def fetch_status():
    """Přihlásí se k routeru, přečte stav a odhlásí se (router povoluje jen jednu admin relaci)."""
    from tplinkrouterc6u import TplinkRouterProvider

    router = TplinkRouterProvider.get_client(config.ROUTER_URL, config.ROUTER_PASSWORD, config.ROUTER_USER)
    try:
        router.authorize()
        return router.get_status()
    finally:
        try:
            router.logout()
        except Exception:  # noqa: BLE001
            pass


def poll_once(db) -> dict:
    status = fetch_status()
    devices = [normalize(d) for d in status.devices]
    totals = {
        "clients_total": status.clients_total,
        "wifi_clients_total": status.wifi_clients_total,
        "guest_clients_total": status.guest_clients_total,
        "wired_total": status.wired_total,
    }
    return sync(db, devices, totals, datetime.now(timezone.utc).replace(microsecond=0))


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if not config.ROUTER_PASSWORD:
        log.error("ROUTER_PASSWORD není nastavené v .env - poller nic nedělá. Doplň ho a spusť: docker compose up -d")
        while True:
            time.sleep(3600)

    db = MongoClient(config.MONGO_URI, serverSelectionTimeoutMS=5000, appname="siem-router-collector")[config.MONGO_DB]
    log.info("Start: router %s, interval %ss", config.ROUTER_URL, config.POLL_INTERVAL_SECONDS)
    failures = 0
    while True:
        try:
            result = poll_once(db)
            failures = 0
            log.info("OK: aktivních zařízení %d, zapsaných událostí %d", result["active"], result["events"])
        except Exception as exc:  # noqa: BLE001  (heslo se nikdy neloguje)
            failures += 1
            log.error("Chyba při čtení routeru (%d. v řadě): %s: %s", failures, type(exc).__name__, exc)
        time.sleep(min(config.POLL_INTERVAL_SECONDS * (2 ** min(failures, 3)), 600) if failures else config.POLL_INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
