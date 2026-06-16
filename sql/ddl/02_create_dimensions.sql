-- =============================================================================
-- 02_create_dimensions.sql
-- Creates the dimension tables of the star schema.
-- Surrogate keys are used everywhere to insulate the warehouse from changes
-- in the natural keys of the source system.
-- =============================================================================

SET search_path TO healthcare_dw, public;

-- -----------------------------------------------------------------------------
-- dim_date
-- A standard calendar dimension. Pre-populated by the ETL pipeline.
-- -----------------------------------------------------------------------------
CREATE TABLE dim_date (
    date_key        INTEGER     PRIMARY KEY,           -- YYYYMMDD
    full_date       DATE        NOT NULL UNIQUE,
    day_of_month    SMALLINT    NOT NULL,
    day_of_week     SMALLINT    NOT NULL,              -- 1=Mon ... 7=Sun
    day_name        VARCHAR(10) NOT NULL,
    week_of_year    SMALLINT    NOT NULL,
    month_number    SMALLINT    NOT NULL,
    month_name      VARCHAR(10) NOT NULL,
    quarter         SMALLINT    NOT NULL,
    year            SMALLINT    NOT NULL,
    is_weekend      BOOLEAN     NOT NULL,
    CONSTRAINT chk_dim_date_month   CHECK (month_number BETWEEN 1 AND 12),
    CONSTRAINT chk_dim_date_quarter CHECK (quarter      BETWEEN 1 AND 4),
    CONSTRAINT chk_dim_date_dow     CHECK (day_of_week  BETWEEN 1 AND 7)
);
COMMENT ON TABLE dim_date IS 'Calendar dimension with one row per day.';


-- -----------------------------------------------------------------------------
-- dim_patient
-- Stores demographic attributes of a patient. A single natural patient may
-- appear multiple times in fact_admissions (one row per encounter).
-- -----------------------------------------------------------------------------
CREATE TABLE dim_patient (
    patient_key     SERIAL      PRIMARY KEY,
    patient_nbr     BIGINT      NOT NULL UNIQUE,       -- natural key from source
    gender          VARCHAR(20) NOT NULL,
    age_group       VARCHAR(15) NOT NULL,              -- e.g. '[60-70)'
    age_lower_bound SMALLINT,
    age_upper_bound SMALLINT,
    race            VARCHAR(40) NOT NULL,
    weight_band     VARCHAR(20) NOT NULL,
    CONSTRAINT chk_dim_patient_gender CHECK (gender IN ('Male','Female','Unknown/Invalid'))
);
COMMENT ON TABLE dim_patient IS 'Patient demographic dimension.';


-- -----------------------------------------------------------------------------
-- dim_diagnosis
-- Conformed dimension for ICD-9 diagnosis codes. Grouped into broad clinical
-- categories so that analysts can roll up easily.
-- -----------------------------------------------------------------------------
CREATE TABLE dim_diagnosis (
    diagnosis_key       SERIAL       PRIMARY KEY,
    icd9_code           VARCHAR(10)  NOT NULL UNIQUE,
    diagnosis_category  VARCHAR(60)  NOT NULL,
    diagnosis_description VARCHAR(200) NOT NULL
);
COMMENT ON TABLE dim_diagnosis IS 'ICD-9 diagnosis codes with clinical groupings.';


-- -----------------------------------------------------------------------------
-- dim_admission_type
-- Lookup-style dimension (emergency, urgent, elective, ...).
-- -----------------------------------------------------------------------------
CREATE TABLE dim_admission_type (
    admission_type_key  SERIAL      PRIMARY KEY,
    admission_type_id   INTEGER     NOT NULL UNIQUE,
    admission_type_desc VARCHAR(60) NOT NULL
);
COMMENT ON TABLE dim_admission_type IS 'Type of admission (emergency, urgent, elective, etc.).';


-- -----------------------------------------------------------------------------
-- dim_discharge_disposition
-- Lookup-style dimension describing how the encounter ended.
-- -----------------------------------------------------------------------------
CREATE TABLE dim_discharge_disposition (
    discharge_disposition_key  SERIAL       PRIMARY KEY,
    discharge_disposition_id   INTEGER      NOT NULL UNIQUE,
    discharge_disposition_desc VARCHAR(150) NOT NULL
);
COMMENT ON TABLE dim_discharge_disposition IS 'How the patient was discharged (home, transferred, expired, ...).';


-- -----------------------------------------------------------------------------
-- dim_admission_source
-- Lookup-style dimension describing where the patient came from.
-- -----------------------------------------------------------------------------
CREATE TABLE dim_admission_source (
    admission_source_key  SERIAL       PRIMARY KEY,
    admission_source_id   INTEGER      NOT NULL UNIQUE,
    admission_source_desc VARCHAR(150) NOT NULL
);
COMMENT ON TABLE dim_admission_source IS 'Referral source for the admission (physician referral, ER, transfer, ...).';


-- -----------------------------------------------------------------------------
-- dim_medical_specialty
-- The specialty of the admitting physician (cardiology, surgery, ...).
-- -----------------------------------------------------------------------------
CREATE TABLE dim_medical_specialty (
    medical_specialty_key  SERIAL      PRIMARY KEY,
    medical_specialty_name VARCHAR(80) NOT NULL UNIQUE
);
COMMENT ON TABLE dim_medical_specialty IS 'Specialty of the admitting physician.';
