"""
Sprava alertu SIEM projektu (kolekce `alerts`) - vypis, potvrzeni, uzavreni;
k tomu vypis nakonfigurovanych detekcnich pravidel z rules/rules.yaml.

Umisti tento soubor do korene projektu (vedle docker-compose.yml, slozky rules/),
jinak se rules.yaml nenajde.

INSTALACE: pip install pymongo PyYAML
NASTAVENI: uprav MONGO_PASSWORD nize (načítá se z proměnné prostředí MONGO_APP_PASSWORD (např. ze .env)).

POUZITI:
    python alerts_cli.py list                     # otevrene alerty, nejnovejsi prvni
    python alerts_cli.py list --status all         # i potvrzene/uzavrene
    python alerts_cli.py list --severity high
    python alerts_cli.py show <alert_key>
    python alerts_cli.py ack <alert_key>           # potvrdit (uz to resim)
    python alerts_cli.py close <alert_key>         # uzavrit (vyreseno)
    python alerts_cli.py rules                     # vypsat nakonfigurovana pravidla

Okamzite prehodnoceni pravidel misto cekani na dalsi pravidelny beh:
    docker compose restart detector
"""

import argparse
import os
import json
from datetime import datetime, timezone
from pathlib import Path

import yaml
from pymongo import MongoClient

# ───────────────────────── NASTAVENI ─────────────────────────
MONGO_PASSWORD = os.getenv("MONGO_APP_PASSWORD", "")   # načítá se z proměnné prostředí MONGO_APP_PASSWORD (např. ze .env)
MONGO_HOST = "localhost"
# ───────────────────────────────────────────────────────────────

RULES_PATH = Path(__file__).resolve().parent / "rules" / "rules.yaml"


def get_db():
    client = MongoClient(
        MONGO_HOST, 27017,
        username="siem_app", password=MONGO_PASSWORD,
        authSource="mongo_siemdb", serverSelectionTimeoutMS=5000,
    )
    return client["mongo_siemdb"]


def cmd_list(db, args) -> None:
    query = {}
    if args.status != "all":
        query["status"] = args.status
    if args.severity:
        query["severity"] = args.severity
    rows = list(db.alerts.find(query).sort("last_seen", -1).limit(args.limit))
    if not rows:
        print("Žádné alerty neodpovídají filtru.")
        return
    for a in rows:
        print(
            f"[{a.get('severity', '?'):6}] {a.get('status', '?'):12} "
            f"hit={a.get('hit_count', 1):<3} last_seen={a.get('last_seen')}  "
            f"{a.get('title', '')}  ({a['alert_key']})"
        )


def cmd_show(db, args) -> None:
    a = db.alerts.find_one({"alert_key": args.alert_key})
    if not a:
        print(f"Alert '{args.alert_key}' nenalezen.")
        return
    a["_id"] = str(a["_id"])
    for k in ("created_at", "first_seen", "last_seen", "acknowledged_at", "closed_at"):
        if a.get(k):
            a[k] = a[k].isoformat()
    print(json.dumps(a, indent=2, ensure_ascii=False))


def cmd_ack(db, args) -> None:
    result = db.alerts.update_one(
        {"alert_key": args.alert_key},
        {"$set": {"status": "acknowledged", "acknowledged_at": datetime.now(timezone.utc)}},
    )
    print("Potvrzeno." if result.matched_count else f"Alert '{args.alert_key}' nenalezen.")


def cmd_close(db, args) -> None:
    result = db.alerts.update_one(
        {"alert_key": args.alert_key},
        {"$set": {"status": "closed", "closed_at": datetime.now(timezone.utc)}},
    )
    print("Uzavřeno." if result.matched_count else f"Alert '{args.alert_key}' nenalezen.")


def cmd_rules(db, args) -> None:
    if not RULES_PATH.exists():
        print(f"Nenalezeno: {RULES_PATH} (spusť skript z kořene projektu)")
        return
    data = yaml.safe_load(RULES_PATH.read_text(encoding="utf-8")) or {}
    for r in data.get("rules", []):
        state = "zapnuto" if r.get("enabled", True) else "VYPNUTO"
        print(f"[{r.get('severity', '?'):6}] {state:8} {r['id']:22} ({r['type']:10}) {r.get('description', '')}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("list", help="vypsat alerty")
    p.add_argument("--status", default="open", choices=["open", "acknowledged", "closed", "all"])
    p.add_argument("--severity", choices=["low", "medium", "high"])
    p.add_argument("--limit", type=int, default=50)
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("show", help="detail jednoho alertu")
    p.add_argument("alert_key")
    p.set_defaults(func=cmd_show)

    p = sub.add_parser("ack", help="potvrdit alert")
    p.add_argument("alert_key")
    p.set_defaults(func=cmd_ack)

    p = sub.add_parser("close", help="uzavřít alert")
    p.add_argument("alert_key")
    p.set_defaults(func=cmd_close)

    p = sub.add_parser("rules", help="vypsat nakonfigurovaná pravidla")
    p.set_defaults(func=cmd_rules)

    args = parser.parse_args()
    db = None if args.cmd == "rules" else get_db()
    args.func(db, args)


if __name__ == "__main__":
    main()
