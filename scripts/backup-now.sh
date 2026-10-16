#!/usr/bin/env bash
# Okamžitá záloha mimo plán.
set -euo pipefail
cd "$(dirname "$0")/.."
docker compose exec backup /usr/local/bin/backup.sh once
