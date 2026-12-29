#!/usr/bin/env bash
# Vytvoří .env z .env.example a doplní všechna povinná tajemství.
set -euo pipefail
cd "$(dirname "$0")/.."
if [ -e .env ]; then
  echo ".env už existuje – nepřepisuji." >&2
  exit 1
fi
while IFS= read -r line; do
  if [[ "$line" =~ ^(MONGO_(ROOT|APP|READER)_PASSWORD|SENSOR_TOKEN|API_READ_TOKEN|METABASE_DB_PASSWORD|METABASE_ENCRYPTION_KEY|METABASE_SESSION_SECRET|ME_PASSWORD|ME_SECRET)=$ ]]; then
    echo "${line%%=*}=$(openssl rand -hex 24)"
  else
    echo "$line"
  fi
done < .env.example > .env
chmod 600 .env 2>/dev/null || true
echo ".env vytvořen. Zkontroluj hodnoty (zejména *_BIND_IP) a spusť: docker compose up -d --build"
