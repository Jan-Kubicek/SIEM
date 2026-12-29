#!/bin/bash
# Spustí se JEN při prvním vytvoření prázdného svazku mongo_data.
# Samotná logika je v lib/init.js (podsložky entrypoint nespouští).
set -e
echo "[init] Inicializuji databázi ${MONGO_DB}"
# The legacy mongo shell has no process.env. Keep interpolated values restricted
# to the generated/configured identifier alphabet before passing them as JS.
case "${MONGO_DB}${MONGO_APP_USER}${MONGO_APP_PASSWORD}${MONGO_READER_USER}${MONGO_READER_PASSWORD}" in
  *[!A-Za-z0-9_-]*)
    echo "[init] Proměnné MongoDB smějí obsahovat jen písmena, číslice, _ a -." >&2
    exit 1
    ;;
esac
mongo --quiet \
  --username "$MONGO_INITDB_ROOT_USERNAME" \
  --password "$MONGO_INITDB_ROOT_PASSWORD" \
  --authenticationDatabase admin \
  --eval "var MONGO_DB='${MONGO_DB}'; var MONGO_APP_USER='${MONGO_APP_USER}'; var MONGO_APP_PASSWORD='${MONGO_APP_PASSWORD}'; var MONGO_READER_USER='${MONGO_READER_USER}'; var MONGO_READER_PASSWORD='${MONGO_READER_PASSWORD}';" \
  /docker-entrypoint-initdb.d/lib/init.js
echo "[init] Hotovo"
