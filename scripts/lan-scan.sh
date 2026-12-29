#!/usr/bin/env bash
# Ovládání pravidelného Linux ARP skeneru; podsíť a interval jsou v .env.
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ "$(uname -s)" != "Linux" ]]; then
  echo "Tento skener je určený pro Linux server s Docker Engine." >&2
  exit 1
fi

action="${1:-}"
if docker info >/dev/null 2>&1; then
  DOCKER=(docker)
elif command -v sudo >/dev/null 2>&1 && sudo docker info >/dev/null 2>&1; then
  DOCKER=(sudo docker)
else
  echo "Docker daemon není dostupný." >&2
  exit 1
fi

case "$action" in
  install)
    "${DOCKER[@]}" compose --profile scan build lan-scanner
    ;;
  start)
    "${DOCKER[@]}" compose --profile scan up -d --build lan-scanner
    ;;
  stop)
    "${DOCKER[@]}" compose --profile scan stop lan-scanner
    ;;
  restart)
    "${DOCKER[@]}" compose --profile scan up -d --build --force-recreate lan-scanner
    ;;
  status)
    "${DOCKER[@]}" compose --profile scan ps lan-scanner
    ;;
  logs)
    "${DOCKER[@]}" compose --profile scan logs -f --tail=100 lan-scanner
    ;;
  *)
    echo "Použití: $0 {install|start|stop|restart|status|logs}" >&2
    exit 2
    ;;
esac
