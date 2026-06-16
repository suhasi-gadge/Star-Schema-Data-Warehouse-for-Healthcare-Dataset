-- =============================================================================
-- 03_create_facts.sql
-- Creates the central fact table of the star schema.
-- Grain: one row per hospital encounter (admission).
-- =============================================================================

SET search_path TO healthcare_dw, public;

CREATE TABLE fact_admissions (
    -- Surrogate key
    admission_key                BIGSERIAL PRIMARY KEY,

    -- Natural / degenerate key from source system (kept for traceability)
    encounter_id                 BIGINT    NOT NULL UNIQUE,

    -- Foreign keys to dimensions
    patient_key                  INTEGER   NOT NULL REFERENCES dim_patient(patient_key),
    admission_date_key           INTEGER   NOT NULL REFERENCES dim_date(date_key),
    discharge_date_key           INTEGER   NOT NULL REFERENCES dim_date(date_key),
    primary_diagnosis_key        INTEGER   NOT NULL REFERENCES dim_diagnosis(diagnosis_key),
    secondary_diagnosis_key      INTEGER            REFERENCES dim_diagnosis(diagnosis_key),
    tertiary_diagnosis_key       INTEGER            REFERENCES dim_diagnosis(diagnosis_key),
    admission_type_key           INTEGER   NOT NULL REFERENCES dim_admission_type(admission_type_key),
    discharge_disposition_key    INTEGER   NOT NULL REFERENCES dim_discharge_disposition(discharge_disposition_key),
    admission_source_key         INTEGER   NOT NULL REFERENCES dim_admission_source(admission_source_key),
    medical_specialty_key        INTEGER   NOT NULL REFERENCES dim_medical_specialty(medical_specialty_key),

    -- Additive measures
    length_of_stay_days          SMALLINT  NOT NULL,
    num_lab_procedures           SMALLINT  NOT NULL,
    num_procedures               SMALLINT  NOT NULL,
    num_medications              SMALLINT  NOT NULL,
    number_outpatient_visits     SMALLINT  NOT NULL,
    number_emergency_visits      SMALLINT  NOT NULL,
    number_inpatient_visits      SMALLINT  NOT NULL,
    number_diagnoses             SMALLINT  NOT NULL,

    -- Semi-additive / flag measures
    readmitted_within_30_days    BOOLEAN   NOT NULL,
    readmitted_after_30_days     BOOLEAN   NOT NULL,
    insulin_prescribed           BOOLEAN   NOT NULL,
    diabetes_med_prescribed      BOOLEAN   NOT NULL,

    -- Audit columns
    etl_loaded_at                TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    -- Data quality constraints
    CONSTRAINT chk_fact_los          CHECK (length_of_stay_days  >= 0 AND length_of_stay_days  <= 365),
    CONSTRAINT chk_fact_lab          CHECK (num_lab_procedures   >= 0),
    CONSTRAINT chk_fact_proc         CHECK (num_procedures       >= 0),
    CONSTRAINT chk_fact_meds         CHECK (num_medications      >= 0),
    CONSTRAINT chk_fact_out          CHECK (number_outpatient_visits >= 0),
    CONSTRAINT chk_fact_emerg        CHECK (number_emergency_visits  >= 0),
    CONSTRAINT chk_fact_in           CHECK (number_inpatient_visits  >= 0),
    CONSTRAINT chk_fact_dx           CHECK (number_diagnoses     >= 1 AND number_diagnoses <= 16),
    CONSTRAINT chk_fact_discharge_ge_admit CHECK (discharge_date_key >= admission_date_key)
);

COMMENT ON TABLE fact_admissions IS
    'Central fact table. Grain: one row per hospital admission/encounter. '
    'Connects to seven dimensions and stores additive metrics describing '
    'the clinical resource consumption and outcome of the encounter.';
