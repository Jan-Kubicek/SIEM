#!/bin/bash
# Spustí se JEN při prvním vytvoření prázdného svazku mongo_data.
# Samotná logika je v lib/init.js (podsložky entrypoint nespouští).
set -e
echo "[init] Inicializuji databázi ${MONGO_DB}"
mongosh --quiet \
  --username "$MONGO_INITDB_ROOT_USERNAME" \
  --password "$MONGO_INITDB_ROOT_PASSWORD" \
  --authenticationDatabase admin \
  --file /docker-entrypoint-initdb.d/lib/init.js
echo "[init] Hotovo"
