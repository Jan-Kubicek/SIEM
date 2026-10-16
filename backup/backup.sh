#!/bin/bash
# Pravidelný mongodump -> /backups/<db>_<UTC čas>.archive.gz + rotace starých záloh.
# Jednorázově: docker compose exec backup /usr/local/bin/backup.sh once
set -uo pipefail

: "${MONGO_URI:?MONGO_URI není nastavené}"
BACKUP_DIR="${BACKUP_DIR:-/backups}"
INTERVAL_HOURS="${BACKUP_INTERVAL_HOURS:-24}"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-14}"
PREFIX="${MONGO_DB:-mongo_siemdb}"

run_backup() {
  local ts file
  ts="$(date -u +%Y%m%dT%H%M%SZ)"
  file="${BACKUP_DIR}/${PREFIX}_${ts}.archive.gz"
  echo "[backup] ${ts} -> ${file}"
  if mongodump --uri="${MONGO_URI}" --archive="${file}.part" --gzip --quiet; then
    mv "${file}.part" "${file}"
    echo "[backup] OK ($(du -h "${file}" | cut -f1))"
  else
    echo "[backup] CHYBA při mongodump" >&2
    rm -f "${file}.part"
    return 1
  fi
  find "${BACKUP_DIR}" -maxdepth 1 -name "${PREFIX}_*.archive.gz" -type f -mtime +"${RETENTION_DAYS}" -print -delete
}

if [ "${1:-}" = "once" ]; then
  run_backup
  exit $?
fi

trap 'echo "[backup] ukončuji"; exit 0' TERM INT

while true; do
  if run_backup; then
    sleep "$((INTERVAL_HOURS * 3600))" &
  else
    sleep 300 &   # při chybě zkusit znovu za 5 minut
  fi
  wait $!
done
