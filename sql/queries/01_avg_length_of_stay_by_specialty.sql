-- =============================================================================
-- 01_avg_length_of_stay_by_specialty.sql
--
-- Business question:
--   "For each medical specialty, what is the average length of stay,
--    and how does that compare across admission types (emergency,
--    urgent, elective)?"
--
-- Demonstrates:
--   * Join of fact_admissions to two dimensions
--   * Aggregation with AVG / COUNT
--   * Grouping and HAVING clause to filter low-volume groups
-- =============================================================================

SET search_path TO healthcare_dw, public;

SELECT
    ms.medical_specialty_name                        AS specialty,
    at.admission_type_desc                           AS admission_type,
    COUNT(*)                                         AS encounters,
    ROUND(AVG(f.length_of_stay_days)::numeric, 2)    AS avg_length_of_stay_days,
    ROUND(AVG(f.num_medications)::numeric, 2)        AS avg_medications,
    ROUND(AVG(f.num_lab_procedures)::numeric, 2)     AS avg_lab_procedures
FROM   fact_admissions       f
JOIN   dim_medical_specialty ms ON ms.medical_specialty_key = f.medical_specialty_key
JOIN   dim_admission_type    at ON at.admission_type_key    = f.admission_type_key
WHERE  ms.medical_specialty_name <> 'Unknown'
GROUP  BY ms.medical_specialty_name, at.admission_type_desc
HAVING COUNT(*) >= 50           -- ignore very small cohorts
ORDER  BY avg_length_of_stay_days DESC, encounters DESC
LIMIT  25;
