# Star Schema Design

This document describes the design rationale, grain, and conformed dimensions
of the healthcare data warehouse.

## 1. Source Dataset

We use the **UCI Diabetes 130-US Hospitals (1999-2008)** dataset:

* URL: <https://archive.ics.uci.edu/dataset/296/diabetes+130-us+hospitals+for+years+1999-2008>
* Size: ~101 766 hospital encounters, 130 US hospitals, 10 years
* Granularity: one row per patient encounter (admission)
* Why: publicly available, large enough to be interesting, contains both
  transactional (encounter-level) and descriptive (demographic, clinical)
  attributes — a classic OLTP-to-OLAP modelling exercise.

## 2. Business Process & Grain

* **Business process modelled:** hospital inpatient admissions.
* **Grain:** *one row per hospital encounter (admission)*.

Choosing the encounter as the grain lets us answer most questions a hospital
operations team would actually ask: utilisation, length of stay, readmission,
case-mix, etc.

## 3. Star Schema

```
                          ┌──────────────────────┐
                          │      dim_date        │
                          └──────────┬───────────┘
                                     │ admission_date_key
                                     │ discharge_date_key
┌──────────────┐                     │
│ dim_patient  │─────┐               │
└──────────────┘     │               │
                     ▼               ▼
                ┌──────────────────────────┐
                │     fact_admissions      │
                │  (1 row / encounter)     │
                └──────────────────────────┘
                  ▲   ▲   ▲   ▲   ▲   ▲
                  │   │   │   │   │   │
       dim_diagnosis  │   │   │   │   │
                      │   │   │   │   │
      dim_admission_type  │   │   │   │
                          │   │   │   │
          dim_discharge_disposition  │
                              │   │
              dim_admission_source  │
                                  │
                  dim_medical_specialty
```

### 3.1 Fact table — `fact_admissions`

| Column                       | Type      | Purpose                                  |
|------------------------------|-----------|------------------------------------------|
| `admission_key`              | BIGSERIAL | Surrogate PK                             |
| `encounter_id`               | BIGINT    | Degenerate key from source               |
| `patient_key`                | INT FK    | → `dim_patient`                          |
| `admission_date_key`         | INT FK    | → `dim_date`                             |
| `discharge_date_key`         | INT FK    | → `dim_date` (role-playing dimension)    |
| `primary_diagnosis_key`      | INT FK    | → `dim_diagnosis`                        |
| `secondary_diagnosis_key`    | INT FK    | → `dim_diagnosis` (nullable)             |
| `tertiary_diagnosis_key`     | INT FK    | → `dim_diagnosis` (nullable)             |
| `admission_type_key`         | INT FK    | → `dim_admission_type`                   |
| `discharge_disposition_key`  | INT FK    | → `dim_discharge_disposition`            |
| `admission_source_key`       | INT FK    | → `dim_admission_source`                 |
| `medical_specialty_key`      | INT FK    | → `dim_medical_specialty`                |
| `length_of_stay_days`        | SMALLINT  | Additive measure                         |
| `num_lab_procedures`         | SMALLINT  | Additive measure                         |
| `num_procedures`             | SMALLINT  | Additive measure                         |
| `num_medications`            | SMALLINT  | Additive measure                         |
| `number_outpatient_visits`   | SMALLINT  | Additive measure                         |
| `number_emergency_visits`    | SMALLINT  | Additive measure                         |
| `number_inpatient_visits`    | SMALLINT  | Additive measure                         |
| `number_diagnoses`           | SMALLINT  | Additive measure                         |
| `readmitted_within_30_days`  | BOOLEAN   | Flag measure                             |
| `readmitted_after_30_days`   | BOOLEAN   | Flag measure                             |
| `insulin_prescribed`         | BOOLEAN   | Flag measure                             |
| `diabetes_med_prescribed`    | BOOLEAN   | Flag measure                             |
| `etl_loaded_at`              | TIMESTAMP | Audit column                             |

### 3.2 Dimension tables

| Dimension                      | Grain                            | Notes                                              |
|--------------------------------|----------------------------------|----------------------------------------------------|
| `dim_date`                     | One row per calendar day         | Pre-populated for 1999-01-01 .. 2010-12-31         |
| `dim_patient`                  | One row per distinct patient_nbr | Demographic SCD type 0                             |
| `dim_diagnosis`                | One row per ICD-9 code           | Includes a `diagnosis_category` for roll-ups       |
| `dim_admission_type`           | Lookup                           | From `IDS_mapping.csv`                             |
| `dim_discharge_disposition`    | Lookup                           | From `IDS_mapping.csv`                             |
| `dim_admission_source`         | Lookup                           | From `IDS_mapping.csv`                             |
| `dim_medical_specialty`        | One row per specialty name       | Includes an "Unknown" placeholder                  |

## 4. Modelling Choices

* **Surrogate keys everywhere.** All dimension PKs are integer surrogates
  (`SERIAL`), even when a clean natural key exists. This insulates the
  warehouse from source-system changes and keeps fact-table FKs narrow.

* **Role-playing date dimension.** `admission_date_key` and
  `discharge_date_key` both reference `dim_date`. Views (or aliases inside
  queries) can give them analyst-friendly names like `admission_date` /
  `discharge_date`.

* **Synthetic admission dates.** The source dataset records
  `time_in_hospital` (length of stay) but no real admission date. The ETL
  layer deterministically distributes encounters across the 1999-2008 window
  so that the date dimension is exercised. This is documented openly so it
  can be swapped for real timestamps if a different source is plugged in.

* **Diagnoses snowflake-light.** Rather than snowflaking ICD-9 chapters
  into their own table, the chapter label is denormalised onto
  `dim_diagnosis.diagnosis_category`. This keeps the schema flat and fast
  for analytics while still allowing roll-ups by category.

* **Multi-valued diagnoses handled by repeated FKs.** The source captures up
  to three diagnoses per encounter (`diag_1`, `diag_2`, `diag_3`), so the
  fact table carries three nullable diagnosis FKs. A bridge table was
  considered but rejected as overkill for the analytical questions in
  scope.

## 5. Data Quality

See `etl/validate.py` for the full set of checks. The pipeline runs (and
logs) every check before issuing the first `COPY`, and by default aborts on
any failure. Pass `--lenient` to downgrade failures to warnings (useful
when iterating).
