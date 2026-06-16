"""
main.py
=======

Orchestrator entry-point. Reads configuration, runs extract -> transform ->
validate -> load, and prints a load-summary at the end.

Usage::

    python -m etl.main --config config/config.ini

Command-line options::

    --config PATH           Path to .ini config (defaults to config/config.ini)
    --force-download        Re-download the source data even if cached
    --skip-ddl              Don't execute DDL (assume schema already exists)
    --synthetic             Skip the UCI download and use the synthetic generator
    --lenient               Don't abort the load when validation warnings occur
    --log-level LEVEL       DEBUG / INFO / WARNING / ERROR (default INFO)
"""

from __future__ import annotations

import argparse
import configparser
import logging
import os
import sys
from pathlib import Path

import psycopg2

from . import extract, transform, validate, load

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config" / "config.ini"
DDL_DIR = PROJECT_ROOT / "sql" / "ddl"


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Healthcare Data Warehouse ETL pipeline")
    p.add_argument("--config",          default=str(DEFAULT_CONFIG_PATH), type=str)
    p.add_argument("--force-download",  action="store_true")
    p.add_argument("--skip-ddl",        action="store_true")
    p.add_argument("--synthetic",       action="store_true",
                   help="Skip the UCI download and use synthetic data")
    p.add_argument("--lenient",         action="store_true",
                   help="Do not abort the load on validation failures")
    p.add_argument("--log-level",       default="INFO")
    return p.parse_args()


# ---------------------------------------------------------------------------
# Config loading
# ---------------------------------------------------------------------------
def _load_db_config(config_path: Path) -> dict:
    """Build psycopg2 connection kwargs from the .ini file plus env-var fallbacks."""
    cp = configparser.ConfigParser()
    if Path(config_path).exists():
        cp.read(config_path)
    section = cp["postgres"] if cp.has_section("postgres") else {}

    return {
        "host":     os.environ.get("PGHOST",     section.get("host",     "localhost")),
        "port": int(os.environ.get("PGPORT",     section.get("port",     "5432"))),
        "dbname":   os.environ.get("PGDATABASE", section.get("dbname",   "healthcare_dw")),
        "user":     os.environ.get("PGUSER",     section.get("user",     "postgres")),
        "password": os.environ.get("PGPASSWORD", section.get("password", "")),
    }


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------
def run() -> int:
    args = _parse_args()
    logging.basicConfig(
        level=getattr(logging, args.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)-7s %(name)s :: %(message)s",
    )
    log = logging.getLogger("etl.main")

    log.info("=" * 72)
    log.info("Healthcare DW ETL starting")
    log.info("=" * 72)

    # ---------- 1. Extract --------------------------------------------------
    log.info("[1/4] Extract")
    if args.synthetic:
        encounters, mapping = extract._generate_synthetic_dataset(5000)  # type: ignore[attr-defined]
    else:
        encounters, mapping = extract.extract(force_download=args.force_download)
    log.info("  source encounters: %d rows", len(encounters))

    # ---------- 2. Transform -------------------------------------------------
    log.info("[2/4] Transform")
    frames = transform.transform(encounters, mapping)

    # ---------- 3. Validate --------------------------------------------------
    log.info("[3/4] Validate")
    errors = validate.run_all(frames, strict=not args.lenient)
    if errors and args.lenient:
        log.warning("Validation reported %d issue(s); continuing because --lenient was set.", len(errors))

    # ---------- 4. Load ------------------------------------------------------
    log.info("[4/4] Load to PostgreSQL")
    db_cfg = _load_db_config(Path(args.config))
    log.info("  connecting to %s@%s:%s/%s", db_cfg["user"], db_cfg["host"], db_cfg["port"], db_cfg["dbname"])

    try:
        conn = psycopg2.connect(**db_cfg)
    except psycopg2.OperationalError as exc:
        log.error("Could not connect to PostgreSQL: %s", exc)
        return 2

    try:
        if not args.skip_ddl:
            load.execute_ddl(conn, DDL_DIR)

        counts = load.load_all(conn, frames)
    finally:
        conn.close()

    log.info("=" * 72)
    log.info("LOAD SUMMARY")
    log.info("=" * 72)
    for tbl, n in counts.items():
        log.info("  %-32s %8d rows", tbl, n)
    log.info("ETL finished successfully.")
    return 0


if __name__ == "__main__":
    sys.exit(run())
