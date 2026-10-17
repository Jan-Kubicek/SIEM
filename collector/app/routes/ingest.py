from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pymongo import UpdateOne
from pymongo.errors import BulkWriteError, PyMongoError

from ..auth import require_sensor
from ..db import db
from ..schemas import BatchResult, DeviceBatch, DeviceBatchResult, EventBatch, ScanIn

router = APIRouter(prefix="/api/v1", tags=["ingest"], dependencies=[Depends(require_sensor)])


@router.post("/events/batch", response_model=BatchResult)
def ingest_batch(batch: EventBatch) -> BatchResult:
    """Hromadný příjem událostí. Idempotentní: opakovaná dávka vytvoří jen duplicates, ne nové dokumenty."""
    now = datetime.now(timezone.utc)
    ops = []
    for event in batch.events:
        doc = event.model_dump()
        doc.update(sensor_id=batch.sensor_id, batch_id=batch.batch_id, received_at=now)
        key = doc.pop("event_id")
        ops.append(UpdateOne({"event_id": key}, {"$setOnInsert": doc}, upsert=True))

    try:
        result = db.events.bulk_write(ops, ordered=False)
    except BulkWriteError as exc:
        raise HTTPException(500, f"Částečná chyba zápisu: {len(exc.details.get('writeErrors', []))} dokumentů") from exc
    except PyMongoError as exc:
        raise HTTPException(503, "Databáze není dostupná") from exc

    inserted = result.upserted_count
    return BatchResult(
        batch_id=batch.batch_id,
        received=len(ops),
        inserted=inserted,
        duplicates=len(ops) - inserted,
    )


@router.post("/devices/batch", response_model=DeviceBatchResult)
def ingest_devices(batch: DeviceBatch) -> DeviceBatchResult:
    """Hromadný zápis pozorovaných zařízení (např. BLE) do kolekce `devices`.
    Na rozdíl od /events/batch se existující záznam PŘEPISUJE (poslední stav vyhrává),
    protože `devices` drží aktuální stav, ne historii."""
    now = datetime.now(timezone.utc)
    ops = []
    for device in batch.devices:
        doc = device.model_dump()
        key = doc.pop("mac").upper().replace("-", ":")
        doc.update(sensor_id=batch.sensor_id, last_seen=now)
        ops.append(UpdateOne(
            {"device_key": key},
            {"$set": doc, "$setOnInsert": {"first_seen": now}},
            upsert=True,
        ))

    try:
        result = db.devices.bulk_write(ops, ordered=False)
    except BulkWriteError as exc:
        raise HTTPException(500, f"Částečná chyba zápisu: {len(exc.details.get('writeErrors', []))} zařízení") from exc
    except PyMongoError as exc:
        raise HTTPException(503, "Databáze není dostupná") from exc

    new_devices = result.upserted_count
    return DeviceBatchResult(
        batch_id=batch.batch_id,
        received=len(ops),
        new_devices=new_devices,
        updated=len(ops) - new_devices,
    )


@router.post("/scans")
def ingest_scan(scan: ScanIn) -> dict:
    doc = scan.model_dump()
    key = doc.pop("scan_id")
    try:
        db.network_scans.update_one({"scan_id": key}, {"$setOnInsert": doc}, upsert=True)
    except PyMongoError as exc:
        raise HTTPException(503, "Databáze není dostupná") from exc
    return {"scan_id": key, "stored": True}
