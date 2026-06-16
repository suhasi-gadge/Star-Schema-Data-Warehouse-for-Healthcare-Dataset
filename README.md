# Healthcare Star-Schema Data Warehouse

A reference implementation of a **star-schema data warehouse** for hospital
admissions analytics, built on top of the publicly available
**UCI Diabetes 130-US Hospitals (1999–2008)** dataset and PostgreSQL.

The repository ships:

* SQL DDL scripts that create the schema, dimension tables, fact table,
  constraints and indexes (`sql/ddl/`).
* A Python ETL pipeline that extracts the source CSVs, transforms them into
  the star schema, validates the data, and bulk-loads it into PostgreSQL
  (`etl/`).
* Five analytical SQL queries demonstrating aggregations and multi-table
  joins (`sql/queries/`).
* Unit tests for the transform and validation layers (`tests/`).
* Design documentation, including an ERD (`docs/`).

---

## 1. Repository layout

```
healthcare-dw/
├── README.md                 ← you are here
├── requirements.txt          ← Python dependencies
├── .gitignore
├── config/
│   └── config.example.ini    ← copy to config.ini and edit
├── sql/
│   ├── ddl/                  ← schema, tables, indexes
│   │   ├── 01_create_schema.sql
│   │   ├── 02_create_dimensions.sql
│   │   ├── 03_create_facts.sql
│   │   └── 04_create_indexes.sql
│   └── queries/              ← 5 analytical queries
│       ├── 01_avg_length_of_stay_by_specialty.sql
│       ├── 02_readmission_rate_by_age_group.sql
│       ├── 03_top_diagnoses_by_volume_and_cost_proxy.sql
│       ├── 04_monthly_admission_trend.sql
│       └── 05_discharge_outcome_analysis.sql
├── etl/
│   ├── __init__.py
│   ├── extract.py            ← download / fallback synthetic generator
│   ├── transform.py          ← reshape into star-schema DataFrames
│   ├── validate.py           ← 7 data-quality checks
│   ├── load.py               ← COPY-based bulk loader
│   └── main.py               ← CLI orchestrator
├── scripts/
│   ├── setup_database.sh     ← one-shot bootstrap helper
│   └── run_queries.py        ← run all queries and print/export results
├── tests/
│   ├── __init__.py
│   └── test_validation.py    ← pytest suite (no DB required)
├── docs/
│   ├── schema_design.md
│   └── erd.md
└── data/                     ← raw CSVs downloaded at runtime
    └── .gitkeep
```

---

## 2. Star schema at a glance

* **Fact table:** `fact_admissions` — grain is *one row per hospital
  encounter*.
* **Dimensions (7):** `dim_date`, `dim_patient`, `dim_diagnosis`,
  `dim_admission_type`, `dim_discharge_disposition`,
  `dim_admission_source`, `dim_medical_specialty`.

See [`docs/schema_design.md`](docs/schema_design.md) for the full design
rationale and [`docs/erd.md`](docs/erd.md) for the ER diagram.

---

## 3. Prerequisites

* **Python ≥ 3.9**
* **PostgreSQL ≥ 12** running locally (or reachable via TCP)
* A database user with privileges to create schemas and tables

Tested on macOS 13, Ubuntu 22.04 and Windows 11 (WSL2).

---

## 4. Quick start

### 4.1 Clone & install

```bash
git clone https://github.com/<your-username>/healthcare-dw.git
cd healthcare-dw

python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 4.2 Configure the database connection

```bash
cp config/config.example.ini config/config.ini
$EDITOR config/config.ini          # set host / user / password / dbname
```

You can also override any value through environment variables:

```bash
export PGHOST=localhost
export PGPORT=5432
export PGUSER=postgres
export PGPASSWORD=secret
export PGDATABASE=healthcare_dw
```

### 4.3 Create the database (once)

```bash
createdb -h "$PGHOST" -U "$PGUSER" healthcare_dw
```

### 4.4 Run the ETL pipeline

```bash
python -m etl.main
```

The pipeline will:

1. Download the UCI Diabetes 130-US Hospitals zip into `data/`
   (or fall back to a synthetic generator if the download fails).
2. Build all dimension and fact DataFrames in memory.
3. Run seven data-quality checks and abort on any failure
   (use `--lenient` to downgrade failures to warnings).
4. Execute every DDL file in `sql/ddl/` in lexicographic order.
5. Bulk-load each table with PostgreSQL `COPY ... FROM STDIN`.
6. Print a load-summary similar to:

```
LOAD SUMMARY
============
  dim_date                              4383 rows
  dim_patient                          71518 rows
  dim_diagnosis                          715 rows
  dim_admission_type                       8 rows
  dim_discharge_disposition               28 rows
  dim_admission_source                    21 rows
  dim_medical_specialty                   72 rows
  fact_admissions                     101766 rows
```

### 4.5 Run the analytical queries

```bash
python scripts/run_queries.py
# or save a Markdown report:
python scripts/run_queries.py --output reports/results.md
```

### 4.6 Run unit tests (no DB needed)

```bash
pytest -v
```

---

## 5. CLI reference

```text
python -m etl.main [options]

  --config PATH         Path to config .ini (default: config/config.ini)
  --force-download      Re-download source CSVs even if cached
  --skip-ddl            Don't (re)create schema; assume it already exists
  --synthetic           Skip the UCI download and use the synthetic generator
  --lenient             Don't abort the load on validation failures
  --log-level LEVEL     DEBUG / INFO / WARNING / ERROR (default INFO)
```

Examples:

```bash
# Fast offline demo (no internet required)
python -m etl.main --synthetic --force-download

# Re-load data without re-running DDL
python -m etl.main --skip-ddl

# Verbose tracing
python -m etl.main --log-level DEBUG
```

---

## 6. Data validation

The following checks run before any data is committed:

| Check                                | Purpose                                          |
|--------------------------------------|--------------------------------------------------|
| `check_no_nulls_in_required_columns` | NOT-NULL constraint dry-run                      |
| `check_primary_key_uniqueness`       | PK / natural-key uniqueness                      |
| `check_referential_integrity`        | Every fact FK points to a dimension row          |
| `check_measure_ranges`               | Measures lie within clinically plausible bounds  |
| `check_discharge_after_admission`    | Encounter timeline is valid                      |
| `check_minimum_row_counts`           | Sanity check on result sizes                     |
| `check_gender_domain`                | Patient gender is in allowed enum set            |

In strict mode (the default) any violation aborts the load and rolls back
the transaction. See `etl/validate.py` for the implementation.

---

## 7. Example queries

Every file in `sql/queries/` is a standalone SQL script. They demonstrate:

1. **Multi-table joins** between the fact table and several dimensions.
2. **Aggregations** with `AVG`, `SUM`, `COUNT`, `COUNT FILTER (WHERE …)`.
3. **Window functions** (`RANK() OVER`).
4. **Time-series analysis** via the date dimension.
5. **Cohort comparison** via `GROUP BY` + `HAVING`.

Run them all with:

```bash
python scripts/run_queries.py
```

---

## 8. Dataset citation

> Beata Strack, Jonathan P. DeShazo, Chris Gennings, Juan L. Olmo,
> Sebastian Ventura, Krzysztof J. Cios, and John N. Clore.
> *Impact of HbA1c Measurement on Hospital Readmission Rates: Analysis of
> 70,000 Clinical Database Patient Records.* BioMed Research International,
> 2014. UCI Machine Learning Repository, doi: 10.24432/C5230J.

---

## 9. License

This reference project is released under the MIT License (see `LICENSE`).
The UCI dataset retains its original
[Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/)
license.
