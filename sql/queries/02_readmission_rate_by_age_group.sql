-- =============================================================================
-- 02_readmission_rate_by_age_group.sql
--
-- Business question:
--   "What is the 30-day readmission rate by patient age group and gender?
--    Are any cohorts disproportionately affected?"
--
-- Demonstrates:
--   * Conditional aggregation (FILTER clause)
--   * Percent calculation
--   * Joining fact to multiple dimensions
-- =============================================================================

SET search_path TO healthcare_dw, public;

SELECT
    p.age_group,
    p.gender,
    COUNT(*)                                                              AS total_admissions,
    COUNT(*) FILTER (WHERE f.readmitted_within_30_days)                   AS readmitted_30d,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE f.readmitted_within_30_days)
              / NULLIF(COUNT(*), 0),
        2
    )                                                                     AS readmission_rate_pct,
    ROUND(AVG(f.length_of_stay_days)::numeric, 2)                         AS avg_los_days,
    ROUND(AVG(f.num_medications)::numeric, 2)                             AS avg_medications
FROM   fact_admissions f
JOIN   dim_patient     p ON p.patient_key = f.patient_key
WHERE  p.gender IN ('Male','Female')
GROUP  BY p.age_group, p.gender
ORDER  BY p.age_group, p.gender;
