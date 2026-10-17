"""
Dotaz na TP-Link router (pripojena zarizeni, pocty klientu) -> ulozi vysledek
do MongoDB jako udalosti v kolekci events.

INSTALACE (PowerShell staci normalne, NE jako spravce - zadne raw sockets):
    pip install tplinkrouterc6u pymongo

NASTAVENI: uprav 4 hodnoty hned pod timto komentarem.

SPUSTENI:
    python router_scan.py

Opakovani: naplanuj pres Windows Task Scheduler (spoustet kazdych pár minut),
viz scanner/README.md v projektu pro presny priklad prikazu.
"""

from datetime import datetime, timezone
from uuid import uuid4

from pymongo import MongoClient
from pymongo.errors import BulkWriteError
from tplinkrouterc6u import TplinkRouterProvider

# ───────────────────────── NASTAVENI ─────────────────────────
ROUTER_URL = "http://192.0.2.1"    # adresa routeru, "Vychozi brana" v ipconfig
ROUTER_USER = "admin"
ROUTER_PASSWORD = "REPLACED_ROUTER_PASSWORD"      # prihlasovaci heslo do administrace routeru
MONGO_PASSWORD = "REPLACED_DB_PASSWORD"       # hodnota MONGO_APP_PASSWORD z .env
MONGO_HOST = "127.0.0.1"             # pokud mas v .env jinou MONGO_BIND_IP, dej ji sem
# ───────────────────────────────────────────────────────────────


def fetch_router_status():
    """Prihlasi se k routeru, precte stav a vzdy se zase odhlasi (router povoluje
    jen jednu administratorskou relaci najednou)."""
    router = TplinkRouterProvider.get_client(ROUTER_URL, ROUTER_PASSWORD, ROUTER_USER)
    try:
        router.authorize()
        return router.get_status()
    finally:
        try:
            router.logout()
        except Exception:
            pass


def build_events(status, now: datetime) -> list[dict]:
    batch = uuid4().hex[:8]
    events = []

    for device in status.devices:
        mac = str(device.macaddr).upper().replace("-", ":")
        events.append({
            "event_id": f"router-obs-{batch}-{mac}",
            "timestamp": now,
            "event_type": "router_device_observation",
            "sensor_id": "tplink-router",
            "mac": mac,
            "ip": str(device.ipaddr),
            "hostname": getattr(device, "hostname", None),
            "connection": getattr(device.type, "value", str(device.type)),
            "ssid": getattr(device, "ssid", None),
            "signal": getattr(device, "signal", None),
        })

    events.append({
        "event_id": f"router-snapshot-{batch}",
        "timestamp": now,
        "event_type": "router_clients_snapshot",
        "sensor_id": "tplink-router",
        "clients_total": status.clients_total,
        "wifi_clients_total": status.wifi_clients_total,
        "wired_total": status.wired_total,
    })
    return events


def main() -> None:
    print(f"Dotazuji router {ROUTER_URL} ...")
    status = fetch_router_status()
    now = datetime.now(timezone.utc)
    events = build_events(status, now)
    print(f"Pripojenych zarizeni: {len(events) - 1}")

    client = MongoClient(
        MONGO_HOST, 27017,
        username="siem_app", password=MONGO_PASSWORD,
        authSource="mongo_siemdb",
    )
    try:
        client["mongo_siemdb"].events.insert_many(events, ordered=False)
    except BulkWriteError as exc:
        # duplicitni event_id (napr. spusteno 2x ve stejnou chvili) se jen preskoci
        print(f"Pozn.: {len(exc.details.get('writeErrors', []))} udalosti uz existovalo, zbytek ulozen.")

    print("Ulozeno do events.")


if __name__ == "__main__":
    main()
