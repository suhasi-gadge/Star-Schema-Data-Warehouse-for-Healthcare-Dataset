"""
load.py
=======

Bulk-load the eight star-schema DataFrames into PostgreSQL.

Loading order respects the FK graph:

    1. dim_date
    2. dim_patient
    3. dim_diagnosis
    4. dim_admission_type
    5. dim_discharge_disposition
    6. dim_admission_source
    7. dim_medical_specialty
    8. fact_admissions  (loaded last)
"""

from __future__ import annotations

import csv
import io
import logging
from pathlib import Path
from typing import Iterable

import pandas as pd
import psycopg2
import psycopg2.extensions
from psycopg2 import sql

from .transform import StarSchemaFrames

LOGGER = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# DDL execution
# ---------------------------------------------------------------------------
def execute_ddl(
    conn: psycopg2.extensions.connection,
    ddl_dir: Path | str,
) -> None:
    """Execute every ``*.sql`` file in *ddl_dir* in lexicographic order."""
    ddl_dir = Path(ddl_dir)
    files = sorted(ddl_dir.glob("*.sql"))
    if not files:
        raise FileNotFoundError(f"No DDL .sql files found in {ddl_dir}")

    with conn.cursor() as cur:
        for f in files:
            LOGGER.info("Executing DDL %s", f.name)
            cur.execute(f.read_text(encoding="utf-8"))
    conn.commit()
    LOGGER.info("All DDL files executed (%d file(s))", len(files))


# ---------------------------------------------------------------------------
# Bulk copy helper
# ---------------------------------------------------------------------------
def _copy_dataframe(
    conn: psycopg2.extensions.connection,
    df: pd.DataFrame,
    table: str,
    columns: Iterable[str],
    schema: str = "healthcare_dw",
) -> int:
    """Stream ``df`` into the given table using PostgreSQL ``COPY ... FROM STDIN``.

    Returns the number of rows loaded.
    """
    cols = list(columns)
    if df.empty:
        LOGGER.warning("Skipping empty DataFrame for %s.%s", schema, table)
        return 0

    # Serialise to an in-memory CSV buffer. We deliberately use a unique
    # NULL marker so that empty strings remain distinguishable from NULLs.
    buf = io.StringIO()
    df[cols].to_csv(
        buf,
        index=False,
        header=False,
        na_rep="\\N",
        quoting=csv.QUOTE_MINIMAL,
    )
    buf.seek(0)

    copy_sql = sql.SQL(
        "COPY {schema}.{tbl} ({cols}) FROM STDIN WITH (FORMAT csv, NULL '\\N')"
    ).format(
        schema=sql.Identifier(schema),
        tbl=sql.Identifier(table),
        cols=sql.SQL(", ").join(sql.Identifier(c) for c in cols),
    )

    with conn.cursor() as cur:
        cur.copy_expert(copy_sql.as_string(conn), buf)
    LOGGER.info("Loaded %d rows into %s.%s", len(df), schema, table)
    return len(df)


# ---------------------------------------------------------------------------
# Top-level loader
# ---------------------------------------------------------------------------
def load_all(
    conn: psycopg2.extensions.connection,
    frames: StarSchemaFrames,
    schema: str = "healthcare_dw",
) -> dict:
    """Load every frame in the correct order. Returns a dict of row counts."""
    loaded: dict = {}

    # ---- dimensions ---------------------------------------------------------
    loaded["dim_date"] = _copy_dataframe(
        conn, frames.dim_date, "dim_date",
        ["date_key", "full_date", "day_of_month", "day_of_week", "day_name",
         "week_of_year", "month_number", "month_name", "quarter", "year",
         "is_weekend"],
        schema,
    )

    loaded["dim_patient"] = _copy_dataframe(
        conn, frames.dim_patient, "dim_patient",
        ["patient_key", "patient_nbr", "gender", "age_group",
         "age_lower_bound", "age_upper_bound", "race", "weight_band"],
        schema,
    )

    loaded["dim_diagnosis"] = _copy_dataframe(
        conn, frames.dim_diagnosis, "dim_diagnosis",
        ["diagnosis_key", "icd9_code", "diagnosis_category", "diagnosis_description"],
        schema,
    )

    loaded["dim_admission_type"] = _copy_dataframe(
        conn, frames.dim_admission_type, "dim_admission_type",
        ["admission_type_key", "admission_type_id", "admission_type_desc"],
        schema,
    )

    loaded["dim_discharge_disposition"] = _copy_dataframe(
        conn, frames.dim_discharge_disposition, "dim_discharge_disposition",
        ["discharge_disposition_key", "discharge_disposition_id", "discharge_disposition_desc"],
        schema,
    )

    loaded["dim_admission_source"] = _copy_dataframe(
        conn, frames.dim_admission_source, "dim_admission_source",
        ["admission_source_key", "admission_source_id", "admission_source_desc"],
        schema,
    )

    loaded["dim_medical_specialty"] = _copy_dataframe(
        conn, frames.dim_medical_specialty, "dim_medical_specialty",
        ["medical_specialty_key", "medical_specialty_name"],
        schema,
    )

    # ---- fact ---------------------------------------------------------------
    loaded["fact_admissions"] = _copy_dataframe(
        conn, frames.fact_admissions, "fact_admissions",
        ["encounter_id",
         "patient_key", "admission_date_key", "discharge_date_key",
         "primary_diagnosis_key", "secondary_diagnosis_key", "tertiary_diagnosis_key",
         "admission_type_key", "discharge_disposition_key",
         "admission_source_key", "medical_specialty_key",
         "length_of_stay_days", "num_lab_procedures", "num_procedures",
         "num_medications", "number_outpatient_visits", "number_emergency_visits",
         "number_inpatient_visits", "number_diagnoses",
         "readmitted_within_30_days", "readmitted_after_30_days",
         "insulin_prescribed", "diabetes_med_prescribed"],
        schema,
    )

    # Re-align the SERIAL sequences with the explicit keys we loaded so future
    # inserts (if any) keep working.
    _reset_serial_sequences(conn, schema)

    conn.commit()
    return loaded


def _reset_serial_sequences(conn: psycopg2.extensions.connection, schema: str) -> None:
    """For each SERIAL/BIGSERIAL column we loaded with explicit values, advance
    the sequence past the max value present in the table.
    """
    statements = [
        (f"{schema}.dim_patient",                "patient_key"),
        (f"{schema}.dim_diagnosis",              "diagnosis_key"),
        (f"{schema}.dim_admission_type",         "admission_type_key"),
        (f"{schema}.dim_discharge_disposition",  "discharge_disposition_key"),
        (f"{schema}.dim_admission_source",       "admission_source_key"),
        (f"{schema}.dim_medical_specialty",      "medical_specialty_key"),
        (f"{schema}.fact_admissions",            "admission_key"),
    ]
    with conn.cursor() as cur:
        for tbl, col in statements:
            cur.execute(
                f"""
                SELECT setval(
                    pg_get_serial_sequence('{tbl}', '{col}'),
                    COALESCE((SELECT MAX({col}) FROM {tbl}), 1),
                    true
                );
                """
            )
