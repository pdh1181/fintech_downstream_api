#!/usr/bin/env bash
# scripts/run_server.sh  –  Production startup for the Downstream API
set -euo pipefail

ENV=${APP_ENV:-dev}
PORT=${PORT:-8001}
WORKERS=${UVICORN_WORKERS:-2}

echo "========================================="
echo "  FinTech Downstream API"
echo "  ENV:     ${ENV}"
echo "  PORT:    ${PORT}"
echo "  WORKERS: ${WORKERS}"
echo "========================================="

: "${DATABASE_URL:?DATABASE_URL must be set}"
: "${UPSTREAM_API_URL:?UPSTREAM_API_URL must be set}"
: "${UPSTREAM_API_KEY:?UPSTREAM_API_KEY must be set}"

# Run DB migrations before starting
echo "Running database migrations..."
alembic upgrade head
echo "Migrations complete."

if [ "$ENV" = "dev" ]; then
    exec uvicorn src.api.main:app --host 0.0.0.0 --port "$PORT" --reload
else
    exec uvicorn src.api.main:app \
        --host 0.0.0.0 \
        --port "$PORT" \
        --workers "$WORKERS" \
        --proxy-headers \
        --forwarded-allow-ips="*"
fi
