#!/usr/bin/env bash
set -euo pipefail

owner=${1:-${GITHUB_USER:-}}
if [[ ! "$owner" =~ ^[[:alnum:]][[:alnum:]-]*$ ]]; then
  echo "Utilizare: bash scripts/start-codespaces.sh <proprietarul-repository-ului-GitHub>" >&2
  exit 2
fi

cd "$(dirname "${BASH_SOURCE[0]}")/.."
export LAB4_CORS_ORIGIN="https://${owner,,}.github.io"
export API_DOMAIN="http://:8088"
export COMPOSE_PARALLEL_LIMIT="${COMPOSE_PARALLEL_LIMIT:-2}"
compose=(docker compose -f docker-compose.yml -f compose.cloud.yml -f compose.codespaces.yml)
infrastructure=(
  mongo1-primary mongo1-secondary mongo2-primary mongo2-secondary
  mongo3-primary mongo3-secondary redis
)

"${compose[@]}" up -d --wait "${infrastructure[@]}"
bash scripts/init-shards.sh
"${compose[@]}" up -d --build

health_url=http://127.0.0.1:8088/health
for attempt in {1..60}; do
  if curl --fail --silent --max-time 5 "$health_url" | grep -Eq '"healthyBackends"[[:space:]]*:[[:space:]]*6[[:space:]]*[,}]'; then
    echo "API pregătit. Originea frontendului: $LAB4_CORS_ORIGIN"
    if [[ -n ${CODESPACE_NAME:-} && -n ${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN:-} ]]; then
      echo "În tabul Ports, setează portul 8088 la Public."
      echo "API_BASE_URL=https://${CODESPACE_NAME}-8088.${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN}"
    else
      echo "API local: http://127.0.0.1:8088"
    fi
    exit 0
  fi
  sleep 2
done

"${compose[@]}" ps
echo "API-ul nu a confirmat cele 6 instanțe DW în timpul alocat." >&2
exit 1
