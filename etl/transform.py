"""
transform.py
============

Pure-pandas transformations that convert the raw UCI encounter table into a set
of DataFrames matching the star-schema tables defined in ``sql/ddl``.

Every function here is deterministic and depends only on its inputs, which
makes it straightforward to unit-test (see ``tests/test_validation.py``).
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Dict

import numpy as np
import pandas as pd

LOGGER = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Container for all transformed DataFrames
# ---------------------------------------------------------------------------
@dataclass
class StarSchemaFrames:
    dim_date: pd.DataFrame
    dim_patient: pd.DataFrame
    dim_diagnosis: pd.DataFrame
    dim_admission_type: pd.DataFrame
    dim_discharge_disposition: pd.DataFrame
    dim_admission_source: pd.DataFrame
    dim_medical_specialty: pd.DataFrame
    fact_admissions: pd.DataFrame


# ---------------------------------------------------------------------------
# Top-level transform
# ---------------------------------------------------------------------------
def transform(encounters: pd.DataFrame, id_mapping: pd.DataFrame) -> StarSchemaFrames:
    """Convert raw extract output into the eight star-schema DataFrames."""
    LOGGER.info("Beginning transformation of %d encounters", len(encounters))

    encounters = _basic_cleanup(encounters)

    dim_date = build_dim_date()
    dim_patient = build_dim_patient(encounters)
    dim_diagnosis = build_dim_diagnosis(encounters)
    dim_admission_type = build_dim_admission_type(id_mapping)
    dim_discharge_disposition = build_dim_discharge_disposition(id_mapping)
    dim_admission_source = build_dim_admission_source(id_mapping)
    dim_medical_specialty = build_dim_medical_specialty(encounters)

    fact_admissions = build_fact_admissions(
        encounters=encounters,
        dim_date=dim_date,
        dim_patient=dim_patient,
        dim_diagnosis=dim_diagnosis,
        dim_admission_type=dim_admission_type,
        dim_discharge_disposition=dim_discharge_disposition,
        dim_admission_source=dim_admission_source,
        dim_medical_specialty=dim_medical_specialty,
    )

    frames = StarSchemaFrames(
        dim_date=dim_date,
        dim_patient=dim_patient,
        dim_diagnosis=dim_diagnosis,
        dim_admission_type=dim_admission_type,
        dim_discharge_disposition=dim_discharge_disposition,
        dim_admission_source=dim_admission_source,
        dim_medical_specialty=dim_medical_specialty,
        fact_admissions=fact_admissions,
    )

    LOGGER.info(
        "Transformation complete: facts=%d patients=%d diagnoses=%d specialties=%d",
        len(fact_admissions),
        len(dim_patient),
        len(dim_diagnosis),
        len(dim_medical_specialty),
    )
    return frames


# ---------------------------------------------------------------------------
# Cleanup
# ---------------------------------------------------------------------------
def _basic_cleanup(df: pd.DataFrame) -> pd.DataFrame:
    """Normalise sentinel values and clip obviously invalid rows."""
    df = df.copy()

    # The source uses "?" for missing values; convert to NaN for safety.
    df = df.replace({"?": np.nan})

    # Drop rows missing any of the truly mandatory identifiers.
    must_have = ["encounter_id", "patient_nbr", "admission_type_id",
                 "discharge_disposition_id", "admission_source_id",
                 "time_in_hospital", "diag_1"]
    before = len(df)
    df = df.dropna(subset=must_have)
    if len(df) < before:
        LOGGER.warning("Dropped %d rows with missing mandatory fields", before - len(df))

    # Ensure correct dtypes for ID columns.
    int_cols = ["encounter_id", "patient_nbr", "admission_type_id",
                "discharge_disposition_id", "admission_source_id",
                "time_in_hospital", "num_lab_procedures", "num_procedures",
                "num_medications", "number_outpatient", "number_emergency",
                "number_inpatient", "number_diagnoses"]
    for col in int_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").astype("Int64")

    df = df.dropna(subset=["encounter_id", "patient_nbr"])

    # Clip pathological length-of-stay values (the UCI dataset is bounded but
    # be defensive in case a different source is plugged in later).
    df["time_in_hospital"] = df["time_in_hospital"].clip(lower=0, upper=365)

    # Deduplicate encounters - the natural key is encounter_id.
    df = df.drop_duplicates(subset=["encounter_id"], keep="first")
    return df.reset_index(drop=True)


# ---------------------------------------------------------------------------
# Dimension builders
# ---------------------------------------------------------------------------
def build_dim_date(
    start: date = date(1999, 1, 1),
    end: date = date(2010, 12, 31),
) -> pd.DataFrame:
    """Pre-populate a calendar dimension covering the dataset's time range."""
    days = pd.date_range(start=start, end=end, freq="D")
    df = pd.DataFrame({"full_date": days.date})
    df["full_date"] = pd.to_datetime(df["full_date"])
    df["date_key"]      = df["full_date"].dt.strftime("%Y%m%d").astype(int)
    df["day_of_month"]  = df["full_date"].dt.day.astype("int16")
    df["day_of_week"]   = (df["full_date"].dt.weekday + 1).astype("int16")  # 1=Mon
    df["day_name"]      = df["full_date"].dt.day_name()
    df["week_of_year"]  = df["full_date"].dt.isocalendar().week.astype("int16")
    df["month_number"]  = df["full_date"].dt.month.astype("int16")
    df["month_name"]    = df["full_date"].dt.month_name()
    df["quarter"]       = df["full_date"].dt.quarter.astype("int16")
    df["year"]          = df["full_date"].dt.year.astype("int16")
    df["is_weekend"]    = df["day_of_week"].isin([6, 7])
    df["full_date"]     = df["full_date"].dt.date

    return df[[
        "date_key", "full_date", "day_of_month", "day_of_week", "day_name",
        "week_of_year", "month_number", "month_name", "quarter", "year",
        "is_weekend",
    ]]


_AGE_RE = re.compile(r"\[(\d+)-(\d+)\)")


def build_dim_patient(encounters: pd.DataFrame) -> pd.DataFrame:
    """One row per distinct patient_nbr."""
    patients = (
        encounters
        .sort_values("encounter_id")
        .drop_duplicates(subset=["patient_nbr"], keep="last")
        .copy()
    )

    patients["gender"]      = patients["gender"].fillna("Unknown/Invalid")
    patients["age_group"]   = patients["age"].fillna("Unknown")
    patients["race"]        = patients["race"].fillna("Unknown")
    patients["weight_band"] = patients["weight"].fillna("Not Recorded")

    def _bounds(age_group: str):
        m = _AGE_RE.match(str(age_group))
        if not m:
            return pd.Series([None, None])
        return pd.Series([int(m.group(1)), int(m.group(2))])

    patients[["age_lower_bound", "age_upper_bound"]] = patients["age_group"].apply(_bounds)

    valid_genders = {"Male", "Female"}
    patients.loc[~patients["gender"].isin(valid_genders), "gender"] = "Unknown/Invalid"

    dim = patients[[
        "patient_nbr", "gender", "age_group",
        "age_lower_bound", "age_upper_bound", "race", "weight_band",
    ]].reset_index(drop=True)

    dim.insert(0, "patient_key", np.arange(1, len(dim) + 1, dtype=np.int64))
    return dim


# Broad ICD-9 chapter groupings used to add a category to each diagnosis code.
_ICD9_CHAPTERS = [
    (1, 139,   "Infectious & Parasitic Diseases"),
    (140, 239, "Neoplasms"),
    (240, 279, "Endocrine, Nutritional & Metabolic"),
    (280, 289, "Blood & Blood-forming Organs"),
    (290, 319, "Mental Disorders"),
    (320, 389, "Nervous System & Sense Organs"),
    (390, 459, "Circulatory System"),
    (460, 519, "Respiratory System"),
    (520, 579, "Digestive System"),
    (580, 629, "Genitourinary System"),
    (630, 679, "Pregnancy & Childbirth"),
    (680, 709, "Skin & Subcutaneous Tissue"),
    (710, 739, "Musculoskeletal System"),
    (740, 759, "Congenital Anomalies"),
    (760, 779, "Perinatal Conditions"),
    (780, 799, "Symptoms & Ill-defined Conditions"),
    (800, 999, "Injury & Poisoning"),
]


def _icd9_to_category(code: str) -> str:
    if code is None or (isinstance(code, float) and np.isnan(code)):
        return "Unknown"
    s = str(code).strip()
    if s.startswith(("V", "v")):
        return "Supplementary V-Codes (Health Status & Contact)"
    if s.startswith(("E", "e")):
        return "Supplementary E-Codes (External Causes)"
    try:
        numeric = int(float(s))
    except (ValueError, TypeError):
        return "Unknown"
    for lo, hi, label in _ICD9_CHAPTERS:
        if lo <= numeric <= hi:
            return label
    return "Unknown"


def build_dim_diagnosis(encounters: pd.DataFrame) -> pd.DataFrame:
    """Distinct diagnosis codes appearing in diag_1, diag_2 or diag_3."""
    codes = pd.concat(
        [encounters[c] for c in ("diag_1", "diag_2", "diag_3") if c in encounters.columns],
        ignore_index=True,
    )
    codes = codes.dropna().astype(str).str.strip()
    codes = codes[codes != ""].unique().tolist()

    if "UNKNOWN" not in {c.upper() for c in codes}:
        codes.append("UNKNOWN")

    df = pd.DataFrame({"icd9_code": codes})
    df["diagnosis_category"] = df["icd9_code"].apply(_icd9_to_category)
    df["diagnosis_description"] = "ICD-9 " + df["icd9_code"].astype(str)
    df = df.sort_values("icd9_code").reset_index(drop=True)
    df.insert(0, "diagnosis_key", np.arange(1, len(df) + 1, dtype=np.int64))
    return df


def _mapping_for(section: str, id_mapping: pd.DataFrame) -> pd.DataFrame:
    sub = id_mapping[id_mapping["section"] == section].copy()
    sub["description"] = sub["description"].fillna("Not Available").replace("", "Not Available")
    return sub


def build_dim_admission_type(id_mapping: pd.DataFrame) -> pd.DataFrame:
    sub = _mapping_for("admission_type_id", id_mapping)
    df = pd.DataFrame({
        "admission_type_id":   sub["id"].astype(int).values,
        "admission_type_desc": sub["description"].values,
    })
    df = df.drop_duplicates(subset=["admission_type_id"]).reset_index(drop=True)
    df.insert(0, "admission_type_key", np.arange(1, len(df) + 1, dtype=np.int64))
    return df


def build_dim_discharge_disposition(id_mapping: pd.DataFrame) -> pd.DataFrame:
    sub = _mapping_for("discharge_disposition_id", id_mapping)
    df = pd.DataFrame({
        "discharge_disposition_id":   sub["id"].astype(int).values,
        "discharge_disposition_desc": sub["description"].values,
    })
    df = df.drop_duplicates(subset=["discharge_disposition_id"]).reset_index(drop=True)
    df.insert(0, "discharge_disposition_key", np.arange(1, len(df) + 1, dtype=np.int64))
    return df


def build_dim_admission_source(id_mapping: pd.DataFrame) -> pd.DataFrame:
    sub = _mapping_for("admission_source_id", id_mapping)
    df = pd.DataFrame({
        "admission_source_id":   sub["id"].astype(int).values,
        "admission_source_desc": sub["description"].values,
    })
    df = df.drop_duplicates(subset=["admission_source_id"]).reset_index(drop=True)
    df.insert(0, "admission_source_key", np.arange(1, len(df) + 1, dtype=np.int64))
    return df


def build_dim_medical_specialty(encounters: pd.DataFrame) -> pd.DataFrame:
    specs = (
        encounters["medical_specialty"]
        .fillna("Unknown")
        .replace("", "Unknown")
        .astype(str)
        .unique()
        .tolist()
    )
    if "Unknown" not in specs:
        specs.append("Unknown")
    df = pd.DataFrame({"medical_specialty_name": sorted(set(specs))})
    df.insert(0, "medical_specialty_key", np.arange(1, len(df) + 1, dtype=np.int64))
    return df


# ---------------------------------------------------------------------------
# Fact builder
# ---------------------------------------------------------------------------
def _build_synthetic_admission_dates(n: int, seed: int = 7) -> pd.Series:
    """The source dataset has no real admission timestamps. We deterministically
    distribute encounters across 1999-01-01 .. 2008-12-31 to populate the
    date dimension with realistic values.

    Returns a pandas Series of datetime64[ns] values so that callers can use
    the ``.dt`` accessor.
    """
    rng = np.random.default_rng(seed)
    span = (date(2008, 12, 31) - date(1999, 1, 1)).days
    offsets = rng.integers(0, span + 1, size=n)
    base = pd.Timestamp("1999-01-01")
    admit = base + pd.to_timedelta(offsets, unit="D")
    return pd.Series(pd.DatetimeIndex(admit))


def build_fact_admissions(
    *,
    encounters: pd.DataFrame,
    dim_date: pd.DataFrame,
    dim_patient: pd.DataFrame,
    dim_diagnosis: pd.DataFrame,
    dim_admission_type: pd.DataFrame,
    dim_discharge_disposition: pd.DataFrame,
    dim_admission_source: pd.DataFrame,
    dim_medical_specialty: pd.DataFrame,
) -> pd.DataFrame:
    df = encounters.copy().reset_index(drop=True)

    # ---- synthetic dates -----------------------------------------------------
    # Build admission/discharge timestamps as pandas Series so that the
    # .dt accessor (and downstream arithmetic) work uniformly.
    admit_dates = pd.Series(_build_synthetic_admission_dates(len(df)))
    los_days = df["time_in_hospital"].astype(int).clip(lower=0, upper=365).reset_index(drop=True)
    discharge_dates = admit_dates + pd.to_timedelta(los_days, unit="D")
    df["admission_date_key"] = admit_dates.dt.strftime("%Y%m%d").astype(int).values
    df["discharge_date_key"] = discharge_dates.dt.strftime("%Y%m%d").astype(int).values

    # ---- lookup maps ---------------------------------------------------------
    patient_map  = dict(zip(dim_patient["patient_nbr"], dim_patient["patient_key"]))
    dx_map       = dict(zip(dim_diagnosis["icd9_code"], dim_diagnosis["diagnosis_key"]))
    at_map       = dict(zip(dim_admission_type["admission_type_id"],
                            dim_admission_type["admission_type_key"]))
    dd_map       = dict(zip(dim_discharge_disposition["discharge_disposition_id"],
                            dim_discharge_disposition["discharge_disposition_key"]))
    as_map       = dict(zip(dim_admission_source["admission_source_id"],
                            dim_admission_source["admission_source_key"]))
    spec_map     = dict(zip(dim_medical_specialty["medical_specialty_name"],
                            dim_medical_specialty["medical_specialty_key"]))

    unknown_dx_key   = dx_map.get("UNKNOWN")
    unknown_spec_key = spec_map.get("Unknown")

    def _diag(col: str, *, required: bool):
        series = df[col] if col in df.columns else pd.Series([None] * len(df))
        series = series.astype(str).where(series.notna(), other=None)

        def _resolve(v):
            if v is None or v == "nan" or v == "":
                return unknown_dx_key if required else None
            return dx_map.get(v, unknown_dx_key if required else None)
        return series.map(_resolve)

    # Defensive: fall back to first key in each lookup when a value is missing.
    fallback_at = next(iter(at_map.values()))
    fallback_dd = next(iter(dd_map.values()))
    fallback_as = next(iter(as_map.values()))

    fact = pd.DataFrame({
        "encounter_id": df["encounter_id"].astype(np.int64),

        "patient_key": df["patient_nbr"].map(patient_map).astype("Int64"),
        "admission_date_key": df["admission_date_key"].astype(np.int64),
        "discharge_date_key": df["discharge_date_key"].astype(np.int64),

        "primary_diagnosis_key":   _diag("diag_1", required=True).astype("Int64"),
        "secondary_diagnosis_key": _diag("diag_2", required=False).astype("Int64"),
        "tertiary_diagnosis_key":  _diag("diag_3", required=False).astype("Int64"),

        "admission_type_key":        df["admission_type_id"].map(at_map).fillna(fallback_at).astype("Int64"),
        "discharge_disposition_key": df["discharge_disposition_id"].map(dd_map).fillna(fallback_dd).astype("Int64"),
        "admission_source_key":      df["admission_source_id"].map(as_map).fillna(fallback_as).astype("Int64"),

        "medical_specialty_key": (
            df["medical_specialty"].fillna("Unknown").replace("", "Unknown")
              .map(spec_map).fillna(unknown_spec_key).astype("Int64")
        ),

        "length_of_stay_days":     los_days.astype("int16"),
        "num_lab_procedures":      df["num_lab_procedures"].fillna(0).astype("int16"),
        "num_procedures":          df["num_procedures"].fillna(0).astype("int16"),
        "num_medications":         df["num_medications"].fillna(0).astype("int16"),
        "number_outpatient_visits":df["number_outpatient"].fillna(0).astype("int16"),
        "number_emergency_visits": df["number_emergency"].fillna(0).astype("int16"),
        "number_inpatient_visits": df["number_inpatient"].fillna(0).astype("int16"),
        "number_diagnoses":        df["number_diagnoses"].fillna(1).clip(lower=1, upper=16).astype("int16"),

        "readmitted_within_30_days": df["readmitted"].eq("<30"),
        "readmitted_after_30_days":  df["readmitted"].eq(">30"),
        "insulin_prescribed":        df.get("insulin", pd.Series([], dtype=str)).fillna("No").ne("No"),
        "diabetes_med_prescribed":   df.get("diabetesMed", pd.Series([], dtype=str)).fillna("No").eq("Yes"),
    })

    # Drop rows where the patient FK couldn't be resolved (should not happen
    # because dim_patient is built FROM these encounters, but be safe).
    bad = fact["patient_key"].isna().sum()
    if bad:
        LOGGER.warning("Dropping %d fact rows with unresolvable patient_key", bad)
        fact = fact.dropna(subset=["patient_key"])

    return fact.reset_index(drop=True)
