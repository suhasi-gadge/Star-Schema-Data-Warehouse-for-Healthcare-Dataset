"""
validate.py
===========

Pre-load data-quality checks. Every check is implemented as a small pure
function returning a list of error messages. The orchestrator runs them all,
aggregates the messages, and decides whether to abort the load (strict mode)
or proceed with a warning (lenient mode).
"""

from __future__ import annotations

import logging
from typing import Callable, List

import numpy as np
import pandas as pd

from .transform import StarSchemaFrames

LOGGER = logging.getLogger(__name__)

ValidationCheck = Callable[[StarSchemaFrames], List[str]]


# ---------------------------------------------------------------------------
# Individual checks
# ---------------------------------------------------------------------------
def check_no_nulls_in_required_columns(frames: StarSchemaFrames) -> List[str]:
    """No NULLs in columns that map to NOT-NULL DB columns."""
    errors: list[str] = []

    required = {
        "dim_date": ["date_key", "full_date", "month_number", "year"],
        "dim_patient": ["patient_key", "patient_nbr", "gender", "age_group", "race"],
        "dim_diagnosis": ["diagnosis_key", "icd9_code", "diagnosis_category"],
        "dim_admission_type": ["admission_type_key", "admission_type_id", "admission_type_desc"],
        "dim_discharge_disposition": ["discharge_disposition_key", "discharge_disposition_id", "discharge_disposition_desc"],
        "dim_admission_source": ["admission_source_key", "admission_source_id", "admission_source_desc"],
        "dim_medical_specialty": ["medical_specialty_key", "medical_specialty_name"],
        "fact_admissions": [
            "encounter_id", "patient_key", "admission_date_key",
            "discharge_date_key", "primary_diagnosis_key",
            "admission_type_key", "discharge_disposition_key",
            "admission_source_key", "medical_specialty_key",
            "length_of_stay_days", "num_lab_procedures",
            "num_procedures", "num_medications", "number_diagnoses",
        ],
    }
    for tbl_name, cols in required.items():
        df = getattr(frames, tbl_name)
        for col in cols:
            n_null = int(df[col].isna().sum())
            if n_null:
                errors.append(f"{tbl_name}.{col} contains {n_null} NULL value(s)")
    return errors


def check_primary_key_uniqueness(frames: StarSchemaFrames) -> List[str]:
    """Every PK / natural-key column must be unique."""
    errors: list[str] = []

    pk_columns = {
        "dim_date":                ["date_key", "full_date"],
        "dim_patient":             ["patient_key", "patient_nbr"],
        "dim_diagnosis":           ["diagnosis_key", "icd9_code"],
        "dim_admission_type":      ["admission_type_key", "admission_type_id"],
        "dim_discharge_disposition":["discharge_disposition_key", "discharge_disposition_id"],
        "dim_admission_source":    ["admission_source_key", "admission_source_id"],
        "dim_medical_specialty":   ["medical_specialty_key", "medical_specialty_name"],
        "fact_admissions":         ["encounter_id"],
    }
    for tbl_name, cols in pk_columns.items():
        df = getattr(frames, tbl_name)
        for col in cols:
            dupes = int(df[col].duplicated().sum())
            if dupes:
                errors.append(f"{tbl_name}.{col} has {dupes} duplicate value(s)")
    return errors


def check_referential_integrity(frames: StarSchemaFrames) -> List[str]:
    """Every FK in fact_admissions must point at an existing dim key."""
    f = frames.fact_admissions
    errors: list[str] = []

    fk_targets = {
        "patient_key":               frames.dim_patient["patient_key"],
        "admission_date_key":        frames.dim_date["date_key"],
        "discharge_date_key":        frames.dim_date["date_key"],
        "primary_diagnosis_key":     frames.dim_diagnosis["diagnosis_key"],
        "admission_type_key":        frames.dim_admission_type["admission_type_key"],
        "discharge_disposition_key": frames.dim_discharge_disposition["discharge_disposition_key"],
        "admission_source_key":      frames.dim_admission_source["admission_source_key"],
        "medical_specialty_key":     frames.dim_medical_specialty["medical_specialty_key"],
    }
    for col, allowed in fk_targets.items():
        bad_mask = ~f[col].isin(set(allowed))
        n_bad = int(bad_mask.sum())
        if n_bad:
            errors.append(f"fact_admissions.{col} has {n_bad} value(s) not present in target dimension")

    # Nullable FKs (secondary / tertiary diagnoses)
    for col in ("secondary_diagnosis_key", "tertiary_diagnosis_key"):
        non_null = f[col].dropna()
        bad = int((~non_null.isin(set(frames.dim_diagnosis["diagnosis_key"]))).sum())
        if bad:
            errors.append(f"fact_admissions.{col} has {bad} non-null value(s) not in dim_diagnosis")
    return errors


def check_measure_ranges(frames: StarSchemaFrames) -> List[str]:
    """Measure columns must lie in clinically plausible ranges."""
    f = frames.fact_admissions
    errors: list[str] = []

    ranges = {
        "length_of_stay_days":      (0, 365),
        "num_lab_procedures":       (0, 200),
        "num_procedures":           (0, 50),
        "num_medications":          (0, 100),
        "number_outpatient_visits": (0, 200),
        "number_emergency_visits":  (0, 200),
        "number_inpatient_visits":  (0, 200),
        "number_diagnoses":         (1, 16),
    }
    for col, (lo, hi) in ranges.items():
        bad = int(((f[col] < lo) | (f[col] > hi)).sum())
        if bad:
            errors.append(f"fact_admissions.{col} has {bad} value(s) outside [{lo},{hi}]")
    return errors


def check_discharge_after_admission(frames: StarSchemaFrames) -> List[str]:
    f = frames.fact_admissions
    bad = int((f["discharge_date_key"] < f["admission_date_key"]).sum())
    if bad:
        return [f"fact_admissions: {bad} row(s) where discharge_date_key < admission_date_key"]
    return []


def check_minimum_row_counts(frames: StarSchemaFrames) -> List[str]:
    """Sanity-check the load actually produced data."""
    errors: list[str] = []
    minimums = {
        "dim_date": 365 * 5,  # at least 5 years of calendar
        "dim_patient": 1,
        "dim_diagnosis": 1,
        "dim_admission_type": 1,
        "dim_discharge_disposition": 1,
        "dim_admission_source": 1,
        "dim_medical_specialty": 1,
        "fact_admissions": 1,
    }
    for tbl, min_rows in minimums.items():
        actual = len(getattr(frames, tbl))
        if actual < min_rows:
            errors.append(f"{tbl} has {actual} rows; expected at least {min_rows}")
    return errors


def check_gender_domain(frames: StarSchemaFrames) -> List[str]:
    allowed = {"Male", "Female", "Unknown/Invalid"}
    bad = (~frames.dim_patient["gender"].isin(allowed)).sum()
    if bad:
        return [f"dim_patient.gender has {int(bad)} value(s) outside {allowed}"]
    return []


# ---------------------------------------------------------------------------
# Driver
# ---------------------------------------------------------------------------
ALL_CHECKS: List[ValidationCheck] = [
    check_no_nulls_in_required_columns,
    check_primary_key_uniqueness,
    check_referential_integrity,
    check_measure_ranges,
    check_discharge_after_admission,
    check_minimum_row_counts,
    check_gender_domain,
]


def run_all(frames: StarSchemaFrames, strict: bool = True) -> List[str]:
    """Run every check; raise ``ValueError`` in strict mode on any failure.

    Returns the list of error messages so callers can log them even when
    running in lenient mode.
    """
    all_errors: list[str] = []
    for check in ALL_CHECKS:
        errs = check(frames)
        if errs:
            for e in errs:
                LOGGER.error("VALIDATION FAIL [%s] - %s", check.__name__, e)
        else:
            LOGGER.info("VALIDATION OK   [%s]", check.__name__)
        all_errors.extend(errs)

    if all_errors and strict:
        raise ValueError(
            f"Data validation failed with {len(all_errors)} error(s). "
            "Aborting load. First error: " + all_errors[0]
        )
    return all_errors
