#!/usr/bin/env bash
# =============================================================================
# setup_database.sh
#
# One-shot helper that:
#   1. Creates the target PostgreSQL database (idempotent),
#   2. Installs Python dependencies into a virtualenv,
#   3. Runs the ETL pipeline.
#
# Override defaults with env vars before invoking:
#   PGHOST=db.example.com PGUSER=etl ./scripts/setup_database.sh
# =============================================================================
set -euo pipefail

PGHOST="${PGHOST:-localhost}"
PGPORT="${PGPORT:-5432}"
PGUSER="${PGUSER:-postgres}"
PGDATABASE="${PGDATABASE:-healthcare_dw}"

echo "[1/3] Creating database '${PGDATABASE}' if missing..."
psql -h "${PGHOST}" -p "${PGPORT}" -U "${PGUSER}" -tc \
  "SELECT 1 FROM pg_database WHERE datname='${PGDATABASE}'" | grep -q 1 \
  || psql -h "${PGHOST}" -p "${PGPORT}" -U "${PGUSER}" -c "CREATE DATABASE ${PGDATABASE};"

echo "[2/3] Installing Python dependencies..."
python3 -m venv .venv
# shellcheck disable=SC1091
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

echo "[3/3] Running ETL..."
python -m etl.main "$@"

echo "Done. Try:  python scripts/run_queries.py"
