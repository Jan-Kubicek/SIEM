#!/usr/bin/env bash
# Hromadný import souboru přímo do MongoDB (mongoimport, upsert podle klíče).
# Použití: scripts/bulk-import.sh <events|network_scans|devices|alerts> <soubor.ndjson|soubor.json> [klíč]
#   *.ndjson / *.jsonl = jeden JSON dokument na řádek
#   *.json             = JSON pole dokumentů
# Pozor: datumy musí být v Extended JSON ({"$date": "..."}), jinak se uloží jako text.
#        Pro běžné ESP32 dávky použij raději API /api/v1/events/batch.
set -euo pipefail
cd "$(dirname "$0")/.."
COLL="${1:?kolekce}"
FILE="${2:?soubor}"
case "$COLL" in
  events)        KEY="${3:-event_id}" ;;
  network_scans) KEY="${3:-scan_id}" ;;
  devices)       KEY="${3:-device_key}" ;;
  alerts)        KEY="${3:-_id}" ;;
  *) echo "Neznámá kolekce: $COLL" >&2; exit 1 ;;
esac
[ -f "$FILE" ] || { echo "Soubor neexistuje: $FILE" >&2; exit 1; }
EXTRA=""
[[ "$FILE" == *.json ]] && EXTRA="--jsonArray"
docker compose exec -T mongo sh -c \
  'mongoimport --uri="mongodb://$MONGO_APP_USER:$MONGO_APP_PASSWORD@localhost:27017/$MONGO_DB?authSource=$MONGO_DB" --collection="$1" --mode=upsert --upsertFields="$2" $3' \
  _ "$COLL" "$KEY" "$EXTRA" < "$FILE"
