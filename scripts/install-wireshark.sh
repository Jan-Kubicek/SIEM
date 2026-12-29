#!/usr/bin/env bash
# Sestaví volitelný tshark image. Wireshark se instaluje uvnitř Docker image, ne na hostitele.
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ "$(uname -s)" != "Linux" ]]; then
  echo "Tento instalační skript je určený pro Linux server s Docker Engine." >&2
  exit 1
fi

if docker info >/dev/null 2>&1; then
  DOCKER=(docker)
elif command -v sudo >/dev/null 2>&1 && sudo docker info >/dev/null 2>&1; then
  DOCKER=(sudo docker)
else
  echo "Docker daemon není dostupný." >&2
  exit 1
fi

"${DOCKER[@]}" compose --profile capture build wireshark-capture
echo "tshark image je připravený. Sběr zapneš: bash scripts/wireshark-capture.sh start"
