#!/usr/bin/env bash
# Ovládání volitelného sběru metadat přes tshark; rozvrh se nastavuje v .env.
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ "$(uname -s)" != "Linux" ]]; then
  echo "Tento capture skript je určený pro Linux server s Docker Engine." >&2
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
    "${DOCKER[@]}" compose --profile capture build wireshark-capture
    ;;
  start)
    "${DOCKER[@]}" compose --profile capture up -d --build wireshark-capture
    ;;
  stop)
    "${DOCKER[@]}" compose --profile capture stop wireshark-capture
    ;;
  restart)
    "${DOCKER[@]}" compose --profile capture up -d --build --force-recreate wireshark-capture
    ;;
  status)
    "${DOCKER[@]}" compose --profile capture ps wireshark-capture
    ;;
  logs)
    "${DOCKER[@]}" compose --profile capture logs -f --tail=100 wireshark-capture
    ;;
  *)
    echo "Použití: $0 {install|start|stop|restart|status|logs}" >&2
    exit 2
    ;;
esac
