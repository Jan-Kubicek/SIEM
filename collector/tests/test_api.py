"""Testy běží proti mongomock – není potřeba Docker ani Mongo.  Spuštění: cd collector && pytest"""
import os
import sys
from pathlib import Path

import mongomock
import pymongo
import pytest

os.environ.update(
    MONGO_URI="mongodb://x:y@localhost/test", MONGO_DB="test",
    SENSOR_TOKEN="sensor-token", API_READ_TOKEN="read-token", MAX_BATCH_EVENTS="5",
)
pymongo.MongoClient = mongomock.MongoClient  # před importem aplikace
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

SENSOR = {"Authorization": "Bearer sensor-token"}
READER = {"Authorization": "Bearer read-token"}
client = TestClient(app)


def batch(n=2, prefix="a"):
    return {
        "sensor_id": "esp32-test",
        "batch_id": f"b-{prefix}",
        "events": [
            {"event_id": f"{prefix}-{i}", "timestamp": "2026-10-16T08:40:00Z",
             "event_type": "wifi_observation", "rssi": -60}
            for i in range(n)
        ],
    }


def test_health():
    assert client.get("/health").json() == {"status": "ok"}


def test_requires_token():
    assert client.post("/api/v1/events/batch", json=batch()).status_code == 401
    assert client.post("/api/v1/events/batch", json=batch(), headers=READER).status_code == 401
    assert client.get("/api/v1/summary", headers=SENSOR).status_code == 401


def test_bulk_insert_and_idempotency():
    first = client.post("/api/v1/events/batch", json=batch(3, "x"), headers=SENSOR).json()
    assert (first["inserted"], first["duplicates"]) == (3, 0)
    again = client.post("/api/v1/events/batch", json=batch(3, "x"), headers=SENSOR).json()
    assert (again["inserted"], again["duplicates"]) == (0, 3)


def test_batch_limit_and_validation():
    assert client.post("/api/v1/events/batch", json=batch(6, "big"), headers=SENSOR).status_code == 422
    bad = batch(1, "bad")
    bad["events"][0]["$set"] = 1
    assert client.post("/api/v1/events/batch", json=bad, headers=SENSOR).status_code == 422


def test_query():
    client.post("/api/v1/events/batch", json=batch(2, "q"), headers=SENSOR)
    events = client.get("/api/v1/events?event_type=wifi_observation&limit=10", headers=READER).json()
    assert len(events) >= 2 and "_id" not in events[0]
    assert client.get("/api/v1/summary", headers=READER).json()["events_total"] >= 2
