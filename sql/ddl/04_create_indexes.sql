-- =============================================================================
-- 04_create_indexes.sql
-- Performance indexes on the foreign-key columns of the fact table.
-- PostgreSQL does NOT automatically index FK columns, and most star-schema
-- queries filter / join on these columns, so indexing them is essential.
-- =============================================================================

SET search_path TO healthcare_dw, public;

CREATE INDEX idx_fact_admissions_patient        ON fact_admissions (patient_key);
CREATE INDEX idx_fact_admissions_admit_date     ON fact_admissions (admission_date_key);
CREATE INDEX idx_fact_admissions_discharge_date ON fact_admissions (discharge_date_key);
CREATE INDEX idx_fact_admissions_primary_dx     ON fact_admissions (primary_diagnosis_key);
CREATE INDEX idx_fact_admissions_admit_type     ON fact_admissions (admission_type_key);
CREATE INDEX idx_fact_admissions_disch_disp     ON fact_admissions (discharge_disposition_key);
CREATE INDEX idx_fact_admissions_admit_src      ON fact_admissions (admission_source_key);
CREATE INDEX idx_fact_admissions_specialty      ON fact_admissions (medical_specialty_key);

-- Composite index supporting "all admissions for a patient over time"
CREATE INDEX idx_fact_admissions_patient_admit
    ON fact_admissions (patient_key, admission_date_key);

-- Index on dim_date.full_date for between-date filtering
CREATE INDEX idx_dim_date_full_date ON dim_date (full_date);
