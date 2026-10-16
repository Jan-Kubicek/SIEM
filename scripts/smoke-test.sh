#!/usr/bin/env bash
# Rychlý test: health -> odeslání dávky -> souhrn.
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; source .env; set +a
BASE="http://localhost:${API_PORT:-8000}"
NOW="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
ID="smoke-$(date +%s)"

echo "== /health"; curl -fsS "$BASE/health"; echo
echo "== POST batch"
curl -fsS -X POST "$BASE/api/v1/events/batch" \
  -H "Authorization: Bearer $SENSOR_TOKEN" -H "Content-Type: application/json" \
  -d "{\"sensor_id\":\"smoke\",\"batch_id\":\"$ID\",\"events\":[
        {\"event_id\":\"$ID-1\",\"timestamp\":\"$NOW\",\"event_type\":\"wifi_observation\",\"bssid\":\"AA:BB:CC:DD:EE:FF\",\"channel\":6,\"rssi\":-61},
        {\"event_id\":\"$ID-2\",\"timestamp\":\"$NOW\",\"event_type\":\"ble_advertisement\",\"rssi\":-72}]}"
echo
echo "== opakování stejné dávky (musí vrátit duplicates=2)"
curl -fsS -X POST "$BASE/api/v1/events/batch" \
  -H "Authorization: Bearer $SENSOR_TOKEN" -H "Content-Type: application/json" \
  -d "{\"sensor_id\":\"smoke\",\"batch_id\":\"$ID\",\"events\":[
        {\"event_id\":\"$ID-1\",\"timestamp\":\"$NOW\",\"event_type\":\"wifi_observation\"},
        {\"event_id\":\"$ID-2\",\"timestamp\":\"$NOW\",\"event_type\":\"ble_advertisement\"}]}"
echo
echo "== bez tokenu (musí být 401)"
curl -s -o /dev/null -w "%{http_code}\n" -X POST "$BASE/api/v1/events/batch" -H "Content-Type: application/json" -d '{}'
echo "== /api/v1/summary"
curl -fsS "$BASE/api/v1/summary" -H "Authorization: Bearer $API_READ_TOKEN"; echo
