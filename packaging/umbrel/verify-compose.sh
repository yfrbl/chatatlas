#!/bin/sh
# Offline validation only. The placeholder proxy and digest must never be deployed.
set -eu
cd "$(dirname "$0")"
tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
printf 'services:\n  app_proxy:\n    image: local/validation-only:unused\n' > "$tmp"
export APP_DATA_DIR="$PWD"
export CHATATLAS_DIGEST="sha256:$(printf '%064d' 0)"
docker compose -f docker-compose.yml -f "$tmp" config --quiet
