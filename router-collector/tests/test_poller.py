"""Testy synchronizace zařízení bez routeru i Dockeru (mongomock).  Spuštění: cd router-collector && pytest"""
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import mongomock

os.environ.setdefault("MONGO_URI", "mongodb://x")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.poller import normalize, sync  # noqa: E402

T0 = datetime(2026, 10, 16, 12, 0, 0, tzinfo=timezone.utc)
TOTALS = {"clients_total": 2, "wifi_clients_total": 1, "guest_clients_total": 0, "wired_total": 1}


def dev(mac, ip="198.51.100.10", active=True):
    return {"mac": mac, "ip": ip, "hostname": "h-" + mac[-2:], "connection": "host_2g", "ssid": "x", "signal": -50, "active": active}


def types(db):
    return sorted(e["event_type"] for e in db.events.find())


def test_new_connect_disconnect_cycle():
    db = mongomock.MongoClient()["t"]
    a, b = "AA:AA:AA:AA:AA:01", "AA:AA:AA:AA:AA:02"

    sync(db, [dev(a), dev(b)], TOTALS, T0)
    assert types(db).count("router_new_device") == 2

    sync(db, [dev(a), dev(b)], TOTALS, T0 + timedelta(minutes=1))   # beze změny
    assert types(db).count("router_new_device") == 2
    assert types(db).count("router_clients_snapshot") == 2

    sync(db, [dev(a)], TOTALS, T0 + timedelta(minutes=2))           # b zmizí
    assert types(db).count("router_device_disconnected") == 1
    assert db.devices.find_one({"device_key": b})["router_active"] is False

    sync(db, [dev(a), dev(b)], TOTALS, T0 + timedelta(minutes=3))   # b se vrátí
    assert types(db).count("router_device_connected") == 1
    assert types(db).count("router_new_device") == 2


def test_idempotent_same_timestamp():
    db = mongomock.MongoClient()["t"]
    sync(db, [dev("AA:AA:AA:AA:AA:01")], TOTALS, T0)
    sync(db, [dev("AA:AA:AA:AA:AA:01")], TOTALS, T0)
    assert db.events.count_documents({"event_type": "router_clients_snapshot"}) == 1


def test_inactive_devices_ignored():
    db = mongomock.MongoClient()["t"]
    sync(db, [dev("AA:AA:AA:AA:AA:01", active=False)], TOTALS, T0)
    assert db.devices.count_documents({}) == 0


def test_normalize_library_device():
    from ipaddress import IPv4Address
    from macaddress import EUI48
    from tplinkrouterc6u import Connection, Device

    d = Device(Connection.HOST_5G, EUI48("aa-bb-cc-dd-ee-ff"), IPv4Address("198.51.100.20"), "telefon")
    n = normalize(d)
    assert n["mac"] == "AA:BB:CC:DD:EE:FF" and n["ip"] == "198.51.100.20" and n["connection"] == "host_5g"
