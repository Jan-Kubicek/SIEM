"""Vyhodnocovac detekcnich pravidel. Kazde pravidlo z rules.yaml se vyhodnoti proti
aktualnim datum v Mongu; shody se zapisi (upsert) do kolekce `alerts`. Opakovana shoda
stejneho pravidla+entity NEVYTVARI novy alert, jen obnovi `last_seen` a zvysi `hit_count`
existujiciho - jinak by jedna sit nebo jedno zarizeni zaplavilo alerty na kazdem pollu.

Mezi pollovanymi pravidly `new_value` a `threshold` si engine pamatuje, odkud naposledy
cetl (kolekce `rule_state`), aby pri kazdem behu neprochazel celou historii udalosti.
"""
from __future__ import annotations

import operator as op
from datetime import datetime, timedelta, timezone

RULE_TYPES: dict[str, callable] = {}

_OPS = {">=": op.ge, ">": op.gt, "<=": op.le, "<": op.lt, "==": op.eq}


def rule_type(name: str):
    def deco(fn):
        RULE_TYPES[name] = fn
        return fn
    return deco


def upsert_alert(db, alert_key: str, rule: dict, now: datetime, **fields) -> bool:
    """Zapise/obnovi alert. Vraci True, pokud jde o NOVY alert (ne jen refresh)."""
    result = db.alerts.update_one(
        {"alert_key": alert_key},
        {
            "$set": {
                "rule_id": rule["id"],
                "title": rule.get("description", rule["id"]),
                "severity": rule.get("severity", "medium"),
                "last_seen": now,
                **fields,
            },
            "$setOnInsert": {"created_at": now, "first_seen": now, "status": "open"},
            "$inc": {"hit_count": 1},
        },
        upsert=True,
    )
    return result.upserted_id is not None


def _load_state(db, state_id: str) -> dict:
    return db.rule_state.find_one({"_id": state_id}) or {"known": [], "last_ts": None}


@rule_type("new_value")
def check_new_value(db, rule: dict, now: datetime) -> int:
    """Alert, kdyz se v `collection` poprve objevi nova hodnota pole `field`
    (napr. nova SSID, nova MAC) - typicky pouziti: nezname/nove zarizeni ci sit."""
    time_field = rule.get("time_field", "timestamp")
    state_id = f"new_value:{rule['id']}"
    state = _load_state(db, state_id)
    known = set(state["known"])

    query = dict(rule.get("match") or {})
    query[rule["field"]] = {"$exists": True, "$ne": None}
    if state["last_ts"]:
        query[time_field] = {"$gt": state["last_ts"]}

    new_hits = 0
    last_ts = state["last_ts"]
    for doc in db[rule["collection"]].find(query).sort(time_field, 1):
        value = doc.get(rule["field"])
        last_ts = doc.get(time_field, last_ts)
        if value in known:
            continue
        known.add(value)
        if upsert_alert(db, f"{rule['id']}:{value}", rule, now, entity={rule["field"]: value}):
            new_hits += 1

    db.rule_state.update_one({"_id": state_id}, {"$set": {"known": list(known), "last_ts": last_ts}}, upsert=True)
    return new_hits


@rule_type("threshold")
def check_threshold(db, rule: dict, now: datetime) -> int:
    """Alert pro kazdy novy/zmeneny dokument, kde `field` prekroci `value`
    (operator >=, >, <=, <, ==) - napr. velmi silny BLE signal (blizke zarizeni)."""
    time_field = rule.get("time_field", "timestamp")
    cmp = _OPS[rule.get("operator", ">=")]
    state_id = f"threshold:{rule['id']}"
    state = _load_state(db, state_id)

    query = dict(rule.get("match") or {})
    if state["last_ts"]:
        query[time_field] = {"$gt": state["last_ts"]}

    new_hits = 0
    last_ts = state["last_ts"]
    for doc in db[rule["collection"]].find(query).sort(time_field, 1):
        last_ts = doc.get(time_field, last_ts)
        value = doc.get(rule["field"])
        if value is None or not cmp(value, rule["value"]):
            continue
        key = f"{rule['id']}:{doc.get('event_id') or doc.get('device_key') or doc['_id']}"
        extra = {k: doc[k] for k in ("mac", "ssid", "sensor_id") if k in doc}
        if upsert_alert(db, key, rule, now, entity={rule["field"]: value, **extra}):
            new_hits += 1

    db.rule_state.update_one({"_id": state_id}, {"$set": {"last_ts": last_ts}}, upsert=True)
    return new_hits


@rule_type("rate")
def check_rate(db, rule: dict, now: datetime) -> int:
    """Alert, kdyz pocet dokumentu za poslednich `window_minutes` (volitelne po
    skupinach `group_by`) dosahne `threshold` - napr. opakovane (od)pojovani (flapping)."""
    time_field = rule.get("time_field", "timestamp")
    window_start = now - timedelta(minutes=rule["window_minutes"])
    query = dict(rule.get("match") or {})
    query[time_field] = {"$gte": window_start}
    group_by = rule.get("group_by")
    bucket = now.strftime("%Y%m%d%H")   # hodinovy bucket - brzdi opakovany spam stejne entity

    coll = db[rule["collection"]]
    if group_by:
        groups = list(coll.aggregate([{"$match": query}, {"$group": {"_id": f"${group_by}", "count": {"$sum": 1}}}]))
    else:
        groups = [{"_id": None, "count": coll.count_documents(query)}]

    new_hits = 0
    for g in groups:
        if g["count"] < rule["threshold"]:
            continue
        suffix = f":{g['_id']}" if group_by else ""
        entity = {group_by: g["_id"]} if group_by else {}
        if upsert_alert(db, f"{rule['id']}{suffix}:{bucket}", rule, now, entity=entity, evidence_count=g["count"]):
            new_hits += 1
    return new_hits


@rule_type("distinct_rate")
def check_distinct_rate(db, rule: dict, now: datetime) -> int:
    """Alert when one group contacts many distinct values in a time window."""
    time_field = rule.get("time_field", "timestamp")
    window_start = now - timedelta(minutes=rule["window_minutes"])
    group_by = rule["group_by"]
    distinct_field = rule["distinct_field"]
    query = dict(rule.get("match") or {})
    query[time_field] = {"$gte": window_start}

    groups = list(
        db[rule["collection"]].aggregate(
            [
                {"$match": query},
                {
                    "$group": {
                        "_id": f"${group_by}",
                        "values": {"$addToSet": f"${distinct_field}"},
                    }
                },
                {"$project": {"count": {"$size": "$values"}}},
            ]
        )
    )

    bucket = now.strftime("%Y%m%d%H")
    new_hits = 0
    for group in groups:
        if group["count"] < rule["threshold"]:
            continue
        key = f"{rule['id']}:{group['_id']}:{bucket}"
        entity = {group_by: group["_id"]}
        if upsert_alert(
            db,
            key,
            rule,
            now,
            entity=entity,
            evidence_count=group["count"],
            distinct_field=distinct_field,
        ):
            new_hits += 1
    return new_hits


def run_all(db, rules: list[dict], now: datetime | None = None) -> dict[str, int]:
    now = now or datetime.now(timezone.utc)
    results = {}
    for rule in rules:
        if not rule.get("enabled", True):
            continue
        checker = RULE_TYPES.get(rule["type"])
        if checker is None:
            raise ValueError(f"Neznamy typ pravidla '{rule['type']}' u pravidla '{rule['id']}'")
        results[rule["id"]] = checker(db, rule, now)
    return results
