-- =============================================================================
-- 05_discharge_outcome_analysis.sql
--
-- Business question:
--   "For each discharge disposition (sent home, transferred, expired, etc.),
--    how do clinical characteristics differ? This helps planners understand
--    care transitions."
--
-- Demonstrates:
--   * Multi-dimension join across the star
--   * Aggregations including SUM, AVG, COUNT DISTINCT
--   * Use of HAVING to focus on meaningful groups
-- =============================================================================

SET search_path TO healthcare_dw, public;

SELECT
    dd.discharge_disposition_desc                         AS discharge_disposition,
    COUNT(*)                                              AS encounters,
    COUNT(DISTINCT f.patient_key)                         AS unique_patients,
    ROUND(AVG(f.length_of_stay_days)::numeric, 2)         AS avg_los_days,
    ROUND(AVG(f.number_diagnoses)::numeric, 2)            AS avg_num_diagnoses,
    SUM(f.num_medications)                                AS total_meds_dispensed,
    COUNT(*) FILTER (WHERE f.readmitted_within_30_days)   AS readmit_30d,
    COUNT(*) FILTER (WHERE f.diabetes_med_prescribed)     AS diabetes_med_count,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE f.diabetes_med_prescribed)
              / NULLIF(COUNT(*), 0),
        2
    )                                                     AS diabetes_med_pct
FROM   fact_admissions             f
JOIN   dim_discharge_disposition   dd ON dd.discharge_disposition_key = f.discharge_disposition_key
GROUP  BY dd.discharge_disposition_desc
HAVING COUNT(*) >= 20
ORDER  BY encounters DESC;
