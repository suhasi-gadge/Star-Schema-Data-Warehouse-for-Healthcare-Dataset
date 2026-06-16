"""
extract.py
==========

Responsible for obtaining the source data for the warehouse.

Primary source:
    UCI Machine Learning Repository - Diabetes 130-US Hospitals (1999-2008)
    https://archive.ics.uci.edu/dataset/296/diabetes+130-us+hospitals+for+years+1999-2008

If the download fails (no internet, mirror down, ...) the module falls back
to a deterministic synthetic generator that produces a statistically similar
dataset, so the pipeline can still be demonstrated end-to-end.
"""

from __future__ import annotations

import io
import logging
import os
import zipfile
from pathlib import Path
from typing import Tuple

import numpy as np
import pandas as pd
import requests

LOGGER = logging.getLogger(__name__)

# Official UCI archive URL for the dataset.
UCI_URL = (
    "https://archive.ics.uci.edu/static/public/296/"
    "diabetes+130-us+hospitals+for+years+1999-2008.zip"
)

DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent / "data"
RAW_CSV_NAME = "diabetic_data.csv"
ID_MAPPING_CSV_NAME = "IDS_mapping.csv"


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def extract(
    data_dir: Path | str = DEFAULT_DATA_DIR,
    force_download: bool = False,
    use_synthetic_on_failure: bool = True,
    synthetic_rows: int = 5000,
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Return (encounters_df, id_mapping_df).

    Parameters
    ----------
    data_dir : Path or str
        Where to cache the downloaded CSVs.
    force_download : bool
        Re-download even if cached files exist.
    use_synthetic_on_failure : bool
        If the network download fails, generate synthetic data instead of
        raising. Allows the demo to run offline.
    synthetic_rows : int
        Number of synthetic encounters to generate as a fallback.
    """
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)

    raw_path = data_dir / RAW_CSV_NAME
    mapping_path = data_dir / ID_MAPPING_CSV_NAME

    if force_download or not raw_path.exists() or not mapping_path.exists():
        try:
            _download_uci_dataset(data_dir)
        except Exception as exc:  # noqa: BLE001
            LOGGER.warning("UCI download failed: %s", exc)
            if not use_synthetic_on_failure:
                raise
            LOGGER.warning(
                "Falling back to synthetic data generator (%d rows).",
                synthetic_rows,
            )
            return _generate_synthetic_dataset(synthetic_rows)

    LOGGER.info("Reading source CSV %s", raw_path)
    encounters = pd.read_csv(raw_path, na_values=["?"], low_memory=False)
    LOGGER.info("Loaded %d encounters with %d columns", *encounters.shape)

    LOGGER.info("Reading ID mapping CSV %s", mapping_path)
    mapping = _parse_ids_mapping(mapping_path)

    return encounters, mapping


# ---------------------------------------------------------------------------
# UCI download helpers
# ---------------------------------------------------------------------------
def _download_uci_dataset(data_dir: Path) -> None:
    """Download and unzip the UCI archive into *data_dir*."""
    LOGGER.info("Downloading UCI dataset from %s", UCI_URL)
    response = requests.get(UCI_URL, timeout=60)
    response.raise_for_status()

    with zipfile.ZipFile(io.BytesIO(response.content)) as outer_zip:
        outer_zip.extractall(data_dir)

    # The archive contains a nested zip in some versions; handle both.
    nested_zips = list(data_dir.glob("*.zip"))
    for nz in nested_zips:
        with zipfile.ZipFile(nz) as zf:
            zf.extractall(data_dir)
        nz.unlink(missing_ok=True)

    if not (data_dir / RAW_CSV_NAME).exists():
        # Some mirrors nest the files under a subdirectory.
        for csv_path in data_dir.rglob(RAW_CSV_NAME):
            csv_path.rename(data_dir / RAW_CSV_NAME)
            break
    if not (data_dir / ID_MAPPING_CSV_NAME).exists():
        for csv_path in data_dir.rglob(ID_MAPPING_CSV_NAME):
            csv_path.rename(data_dir / ID_MAPPING_CSV_NAME)
            break

    if not (data_dir / RAW_CSV_NAME).exists():
        raise FileNotFoundError(
            f"{RAW_CSV_NAME} not found after extraction in {data_dir}"
        )
    LOGGER.info("UCI dataset extracted into %s", data_dir)


def _parse_ids_mapping(path: Path) -> pd.DataFrame:
    """Parse the awkward multi-section IDS_mapping.csv into a tidy DataFrame.

    The source file contains three tables concatenated together with
    section-header rows. We tag each row with its section name.
    """
    if not path.exists():
        LOGGER.warning("ID mapping file missing - returning empty frame.")
        return pd.DataFrame(columns=["section", "id", "description"])

    records: list[dict] = []
    current_section: str | None = None

    with path.open("r", encoding="utf-8") as fh:
        for raw_line in fh:
            line = raw_line.strip()
            if not line:
                current_section = None
                continue
            if "," not in line:
                continue
            first, _, second = line.partition(",")
            first, second = first.strip(), second.strip()
            # A "header row" looks like: admission_type_id,description
            if first.endswith("_id") and second.lower() == "description":
                current_section = first
                continue
            if current_section is None:
                continue
            try:
                rid = int(first)
            except ValueError:
                continue
            records.append(
                {"section": current_section, "id": rid, "description": second or "Not Available"}
            )

    return pd.DataFrame.from_records(records)


# ---------------------------------------------------------------------------
# Synthetic fallback
# ---------------------------------------------------------------------------
def _generate_synthetic_dataset(n_rows: int) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Generate a deterministic synthetic dataset that mimics the UCI schema."""
    rng = np.random.default_rng(seed=42)

    age_groups = [
        "[0-10)", "[10-20)", "[20-30)", "[30-40)", "[40-50)",
        "[50-60)", "[60-70)", "[70-80)", "[80-90)", "[90-100)",
    ]
    races = ["Caucasian", "AfricanAmerican", "Hispanic", "Asian", "Other"]
    genders = ["Male", "Female"]
    weights = ["?", "[50-75)", "[75-100)", "[100-125)", "[125-150)"]
    specialties = [
        "InternalMedicine", "Cardiology", "Surgery-General", "Family/GeneralPractice",
        "Emergency/Trauma", "Nephrology", "Orthopedics", "Pulmonology",
        "Psychiatry", "?",
    ]
    a1c_results = ["None", "Norm", ">7", ">8"]
    max_glu = ["None", "Norm", ">200", ">300"]
    readmitted_vals = ["NO", "<30", ">30"]

    n_patients = max(int(n_rows * 0.7), 1)
    patient_ids = rng.integers(1_000_000, 9_999_999, size=n_patients)

    df = pd.DataFrame({
        "encounter_id": np.arange(1, n_rows + 1),
        "patient_nbr": rng.choice(patient_ids, size=n_rows),
        "race": rng.choice(races, size=n_rows),
        "gender": rng.choice(genders, size=n_rows),
        "age": rng.choice(age_groups, size=n_rows),
        "weight": rng.choice(weights, size=n_rows, p=[0.96, 0.01, 0.01, 0.01, 0.01]),
        "admission_type_id": rng.integers(1, 9, size=n_rows),
        "discharge_disposition_id": rng.integers(1, 30, size=n_rows),
        "admission_source_id": rng.integers(1, 26, size=n_rows),
        "time_in_hospital": rng.integers(1, 15, size=n_rows),
        "medical_specialty": rng.choice(specialties, size=n_rows),
        "num_lab_procedures": rng.integers(1, 100, size=n_rows),
        "num_procedures": rng.integers(0, 7, size=n_rows),
        "num_medications": rng.integers(1, 40, size=n_rows),
        "number_outpatient": rng.integers(0, 5, size=n_rows),
        "number_emergency": rng.integers(0, 5, size=n_rows),
        "number_inpatient": rng.integers(0, 5, size=n_rows),
        "diag_1": rng.choice(["250.83", "276", "428", "414", "401", "486"], size=n_rows),
        "diag_2": rng.choice(["250.83", "276", "428", "414", "401", "486", "?"], size=n_rows),
        "diag_3": rng.choice(["250.83", "276", "428", "414", "401", "486", "?"], size=n_rows),
        "number_diagnoses": rng.integers(1, 10, size=n_rows),
        "max_glu_serum": rng.choice(max_glu, size=n_rows),
        "A1Cresult": rng.choice(a1c_results, size=n_rows),
        "insulin": rng.choice(["No", "Steady", "Up", "Down"], size=n_rows),
        "diabetesMed": rng.choice(["No", "Yes"], size=n_rows, p=[0.23, 0.77]),
        "readmitted": rng.choice(readmitted_vals, size=n_rows, p=[0.54, 0.11, 0.35]),
    })

    LOGGER.info("Generated synthetic dataset with shape %s", df.shape)

    mapping_rows = []
    for adm_id, desc in {
        1: "Emergency", 2: "Urgent", 3: "Elective", 4: "Newborn",
        5: "Not Available", 6: "NULL", 7: "Trauma Center", 8: "Not Mapped",
    }.items():
        mapping_rows.append({"section": "admission_type_id", "id": adm_id, "description": desc})
    for did, desc in {
        1: "Discharged to home", 2: "Discharged/transferred to another short term hospital",
        3: "Discharged/transferred to SNF", 6: "Discharged/transferred to home with home health",
        11: "Expired", 25: "Not Mapped",
    }.items():
        mapping_rows.append({"section": "discharge_disposition_id", "id": did, "description": desc})
    for sid, desc in {
        1: "Physician Referral", 4: "Transfer from a hospital",
        7: "Emergency Room", 17: "NULL", 20: "Not Mapped",
    }.items():
        mapping_rows.append({"section": "admission_source_id", "id": sid, "description": desc})

    mapping = pd.DataFrame(mapping_rows)
    return df, mapping


# ---------------------------------------------------------------------------
# CLI entry-point for ad-hoc download
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    enc, mp = extract()
    print(enc.head())
    print(mp.head())
