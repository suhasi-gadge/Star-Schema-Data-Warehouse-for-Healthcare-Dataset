"""
Unit tests for the transform + validate modules.

These tests use the synthetic data generator from ``etl.extract`` so they
require no network access and no PostgreSQL instance.
"""

from __future__ import annotations

import pandas as pd
import pytest

from etl import extract, transform, validate


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def raw_data():
    enc, mp = extract._generate_synthetic_dataset(n_rows=500)
    return enc, mp


@pytest.fixture(scope="module")
def frames(raw_data):
    enc, mp = raw_data
    return transform.transform(enc, mp)


# ---------------------------------------------------------------------------
# Transform tests
# ---------------------------------------------------------------------------
def test_dim_date_has_one_row_per_day(frames):
    assert frames.dim_date["full_date"].is_unique
    assert frames.dim_date["date_key"].is_unique
    assert (frames.dim_date["month_number"].between(1, 12)).all()


def test_dim_patient_natural_key_unique(frames):
    assert frames.dim_patient["patient_nbr"].is_unique
    assert frames.dim_patient["patient_key"].is_unique


def test_fact_encounter_id_unique(frames):
    assert frames.fact_admissions["encounter_id"].is_unique


def test_fact_fk_columns_resolved(frames):
    f = frames.fact_admissions
    # No required FK should be null
    for col in (
        "patient_key", "admission_date_key", "discharge_date_key",
        "primary_diagnosis_key", "admission_type_key",
        "discharge_disposition_key", "admission_source_key",
        "medical_specialty_key",
    ):
        assert f[col].notna().all(), f"{col} contains NULLs"


def test_fact_los_within_bounds(frames):
    los = frames.fact_admissions["length_of_stay_days"]
    assert (los >= 0).all()
    assert (los <= 365).all()


def test_fact_discharge_ge_admission(frames):
    f = frames.fact_admissions
    assert (f["discharge_date_key"] >= f["admission_date_key"]).all()


# ---------------------------------------------------------------------------
# Validation tests
# ---------------------------------------------------------------------------
def test_validation_passes_on_clean_data(frames):
    errors = validate.run_all(frames, strict=False)
    assert errors == [], f"Unexpected validation errors: {errors}"


def test_validation_detects_broken_fk(frames):
    """Corrupt a fact row and confirm the integrity check fires."""
    import copy
    broken = copy.deepcopy(frames)
    broken.fact_admissions = broken.fact_admissions.copy()
    broken.fact_admissions.loc[0, "patient_key"] = 99_999_999  # impossible

    errors = validate.check_referential_integrity(broken)
    assert any("patient_key" in e for e in errors)


def test_validation_detects_negative_los(frames):
    import copy
    broken = copy.deepcopy(frames)
    broken.fact_admissions = broken.fact_admissions.copy()
    broken.fact_admissions.loc[0, "length_of_stay_days"] = -1

    errors = validate.check_measure_ranges(broken)
    assert any("length_of_stay_days" in e for e in errors)


def test_validation_detects_duplicate_pk(frames):
    import copy
    broken = copy.deepcopy(frames)
    broken.dim_patient = pd.concat(
        [broken.dim_patient, broken.dim_patient.head(1)], ignore_index=True
    )
    errors = validate.check_primary_key_uniqueness(broken)
    assert any("dim_patient" in e for e in errors)
