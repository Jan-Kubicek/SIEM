from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from pymongo.errors import PyMongoError

from ..auth import require_reader
from ..db import db

router = APIRouter(prefix="/api/v1", tags=["query"], dependencies=[Depends(require_reader)])


@router.get("/summary")
def summary() -> dict:
    since = datetime.now(timezone.utc) - timedelta(hours=24)
    try:
        by_type = list(
            db.events.aggregate(
                [
                    {"$match": {"timestamp": {"$gte": since}}},
                    {"$group": {"_id": "$event_type", "count": {"$sum": 1}}},
                    {"$sort": {"count": -1}},
                ]
            )
        )
        return {
            "events_total": db.events.estimated_document_count(),
            "devices_total": db.devices.estimated_document_count(),
            "scans_total": db.network_scans.estimated_document_count(),
            "alerts_total": db.alerts.estimated_document_count(),
            "events_last_24h_by_type": {row["_id"]: row["count"] for row in by_type},
        }
    except PyMongoError as exc:
        raise HTTPException(503, "Databáze není dostupná") from exc


@router.get("/events")
def list_events(
    event_type: str | None = None,
    sensor_id: str | None = None,
    since: datetime | None = None,
    limit: int = Query(100, ge=1, le=1000),
) -> list[dict]:
    flt: dict = {}
    if event_type:
        flt["event_type"] = event_type
    if sensor_id:
        flt["sensor_id"] = sensor_id
    if since:
        flt["timestamp"] = {"$gte": since}
    try:
        return list(db.events.find(flt, {"_id": 0}).sort("timestamp", -1).limit(limit))
    except PyMongoError as exc:
        raise HTTPException(503, "Databáze není dostupná") from exc


@router.get("/alerts")
def list_alerts(limit: int = Query(100, ge=1, le=1000)) -> list[dict]:
    try:
        return list(db.alerts.find({}, {"_id": 0}).sort("created_at", -1).limit(limit))
    except PyMongoError as exc:
        raise HTTPException(503, "Databáze není dostupná") from exc
