#!/usr/bin/env bash
# Obnova ze zálohy: scripts/restore.sh backups/mongo_siemdb_YYYYMMDDTHHMMSSZ.archive.gz
# POZOR: --drop smaže aktuální kolekce v databázi a nahradí je zálohou.
set -euo pipefail
cd "$(dirname "$0")/.."
FILE="${1:?Použití: scripts/restore.sh backups/<soubor>.archive.gz}"
[ -f "$FILE" ] || { echo "Soubor neexistuje: $FILE" >&2; exit 1; }
read -r -p "Obnova PŘEPÍŠE data v databázi. Pokračovat? [y/N] " answer
[[ "$answer" =~ ^[yY]$ ]] || { echo "Zrušeno."; exit 1; }
docker compose exec -T mongo sh -c \
  'mongorestore --uri="mongodb://$MONGO_INITDB_ROOT_USERNAME:$MONGO_INITDB_ROOT_PASSWORD@localhost:27017/?authSource=admin" --archive --gzip --drop --nsInclude="$MONGO_DB.*"' \
  < "$FILE"
echo "Obnova dokončena."
