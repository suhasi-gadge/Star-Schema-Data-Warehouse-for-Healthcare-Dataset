#!/usr/bin/env python3
"""
run_queries.py
==============

Convenience helper that runs every ``sql/queries/*.sql`` file against the
loaded data warehouse and prints the results to stdout (and optionally to a
markdown report).

Usage::

    python scripts/run_queries.py
    python scripts/run_queries.py --output reports/results.md
"""

from __future__ import annotations

import argparse
import configparser
import logging
import os
import sys
from pathlib import Path

import pandas as pd
import psycopg2

PROJECT_ROOT = Path(__file__).resolve().parent.parent
QUERY_DIR    = PROJECT_ROOT / "sql" / "queries"
CONFIG_PATH  = PROJECT_ROOT / "config" / "config.ini"


def _load_db_config() -> dict:
    cp = configparser.ConfigParser()
    if CONFIG_PATH.exists():
        cp.read(CONFIG_PATH)
    section = cp["postgres"] if cp.has_section("postgres") else {}
    return {
        "host":     os.environ.get("PGHOST",     section.get("host",     "localhost")),
        "port": int(os.environ.get("PGPORT",     section.get("port",     "5432"))),
        "dbname":   os.environ.get("PGDATABASE", section.get("dbname",   "healthcare_dw")),
        "user":     os.environ.get("PGUSER",     section.get("user",     "postgres")),
        "password": os.environ.get("PGPASSWORD", section.get("password", "")),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=str, help="Optional path to write a markdown report")
    parser.add_argument("--limit",  type=int, default=20,
                        help="Max rows to display per query (default: 20)")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    log = logging.getLogger("run_queries")

    conn = psycopg2.connect(**_load_db_config())
    md_lines: list[str] = []

    try:
        for path in sorted(QUERY_DIR.glob("*.sql")):
            log.info("Running %s", path.name)
            sql_text = path.read_text(encoding="utf-8")
            try:
                with conn.cursor() as cur:
                    cur.execute(sql_text)
                    rows = cur.fetchall()
                    columns = [desc[0] for desc in cur.description]
                df = pd.DataFrame(rows, columns=columns)
            except Exception as exc:                                  # noqa: BLE001
                log.error("Query %s failed: %s", path.name, exc)
                conn.rollback()
                continue

            preview = df.head(args.limit)
            print(f"\n=== {path.name} ({len(df)} rows) ===")
            print(preview.to_string(index=False))

            if args.output:
                md_lines.append(f"\n## `{path.name}`\n")
                md_lines.append(f"Total rows: **{len(df)}**\n")
                md_lines.append("\n" + preview.to_markdown(index=False) + "\n")
    finally:
        conn.close()

    if args.output:
        out = Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("# Query Results\n" + "".join(md_lines), encoding="utf-8")
        log.info("Wrote markdown report to %s", out)

    return 0


if __name__ == "__main__":
    sys.exit(main())
