"""Testy rule enginu bez Dockeru/routeru (mongomock).  Spusteni: cd detector && pytest"""
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import mongomock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import engine  # noqa: E402

T0 = datetime(2026, 10, 17, 12, 0, 0, tzinfo=timezone.utc)


def db():
    return mongomock.MongoClient()["t"]


def test_new_value_fires_once_per_distinct_value():
    d = db()
    d.events.insert_many([
        {"event_type": "wifi_observation", "ssid": "Domov", "timestamp": T0},
        {"event_type": "wifi_observation", "ssid": "Domov", "timestamp": T0 + timedelta(seconds=1)},
        {"event_type": "wifi_observation", "ssid": "Sousedova", "timestamp": T0 + timedelta(seconds=2)},
    ])
    rule = {"id": "new_ssid", "type": "new_value", "collection": "events",
            "match": {"event_type": "wifi_observation"}, "field": "ssid", "severity": "high"}

    results = engine.run_all(d, [rule], T0 + timedelta(minutes=1))
    assert results["new_ssid"] == 2  # Domov + Sousedova, ne 3x
    assert d.alerts.count_documents({}) == 2
    assert d.alerts.find_one({"alert_key": "new_ssid:Domov"})["severity"] == "high"

    # dalsi beh beze zmeny dat -> zadny novy alert, existujici se jen obnovi
    results2 = engine.run_all(d, [rule], T0 + timedelta(minutes=2))
    assert results2["new_ssid"] == 0
    assert d.alerts.count_documents({}) == 2

    # nova hodnota pribude -> presne 1 novy alert
    d.events.insert_one({"event_type": "wifi_observation", "ssid": "Treti", "timestamp": T0 + timedelta(minutes=3)})
    results3 = engine.run_all(d, [rule], T0 + timedelta(minutes=4))
    assert results3["new_ssid"] == 1
    assert d.alerts.count_documents({}) == 3


def test_threshold_alerts_on_matching_devices_and_refreshes():
    d = db()
    d.devices.insert_one({"device_key": "AA:BB", "connection": "ble", "rssi": -45, "last_seen": T0})
    rule = {"id": "strong_ble", "type": "threshold", "collection": "devices",
            "match": {"connection": "ble"}, "field": "rssi", "operator": ">=", "value": -50,
            "time_field": "last_seen", "severity": "low"}

    results = engine.run_all(d, [rule], T0)
    assert results["strong_ble"] == 1
    alert = d.alerts.find_one({"rule_id": "strong_ble"})
    assert alert["hit_count"] == 1 and alert["entity"]["rssi"] == -45

    # zarizeni se znovu ozve (last_seen pokrocil) se stejnym mac -> REFRESH, ne novy alert
    d.devices.update_one({"device_key": "AA:BB"}, {"$set": {"rssi": -48, "last_seen": T0 + timedelta(minutes=5)}})
    results2 = engine.run_all(d, [rule], T0 + timedelta(minutes=5))
    assert results2["strong_ble"] == 0
    assert d.alerts.count_documents({}) == 1
    assert d.alerts.find_one({"rule_id": "strong_ble"})["hit_count"] == 2


def test_threshold_ignores_values_below_limit():
    d = db()
    d.devices.insert_one({"device_key": "CC:DD", "connection": "ble", "rssi": -80, "last_seen": T0})
    rule = {"id": "strong_ble", "type": "threshold", "collection": "devices",
            "match": {"connection": "ble"}, "field": "rssi", "operator": ">=", "value": -50,
            "time_field": "last_seen"}
    assert engine.run_all(d, [rule], T0)["strong_ble"] == 0
    assert d.alerts.count_documents({}) == 0


def test_rate_flapping_grouped_by_mac():
    d = db()
    mac = "11:22:33:44:55:66"
    for i in range(6):
        d.events.insert_one({"event_type": "router_device_observation", "mac": mac, "timestamp": T0 + timedelta(minutes=i)})
    rule = {"id": "flap", "type": "rate", "collection": "events",
            "match": {"event_type": "router_device_observation"}, "group_by": "mac",
            "window_minutes": 15, "threshold": 5, "severity": "medium"}

    results = engine.run_all(d, [rule], T0 + timedelta(minutes=10))
    assert results["flap"] == 1
    alert = d.alerts.find_one({"rule_id": "flap"})
    assert alert["evidence_count"] == 6 and alert["entity"]["mac"] == mac


def test_rate_below_threshold_no_alert():
    d = db()
    d.events.insert_one({"event_type": "router_device_observation", "mac": "X", "timestamp": T0})
    rule = {"id": "flap", "type": "rate", "collection": "events",
            "match": {"event_type": "router_device_observation"}, "group_by": "mac",
            "window_minutes": 15, "threshold": 5}
    assert engine.run_all(d, [rule], T0 + timedelta(minutes=1))["flap"] == 0


def test_disabled_rule_is_skipped():
    d = db()
    rule = {"id": "off", "type": "new_value", "collection": "events", "field": "x", "enabled": False}
    assert engine.run_all(d, [rule], T0) == {}


def test_unknown_rule_type_raises():
    import pytest
    rule = {"id": "bad", "type": "nope", "collection": "events"}
    with pytest.raises(ValueError):
        engine.run_all(d_ := db(), [rule], T0)
