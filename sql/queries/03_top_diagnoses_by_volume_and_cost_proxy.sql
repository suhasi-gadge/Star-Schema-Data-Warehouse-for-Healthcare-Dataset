-- =============================================================================
-- 03_top_diagnoses_by_volume_and_cost_proxy.sql
--
-- Business question:
--   "Which primary diagnosis categories drive the most admissions, and
--    what is their average clinical resource consumption (lab procedures,
--    medications, length of stay) - a proxy for cost?"
--
-- Demonstrates:
--   * Join of fact to dim_diagnosis
--   * Aggregation with multiple measures
--   * RANK window function over an aggregate
-- =============================================================================

SET search_path TO healthcare_dw, public;

WITH category_metrics AS (
    SELECT
        d.diagnosis_category,
        COUNT(*)                                       AS total_admissions,
        ROUND(AVG(f.length_of_stay_days)::numeric, 2)  AS avg_los_days,
        ROUND(AVG(f.num_lab_procedures)::numeric, 2)   AS avg_lab_procedures,
        ROUND(AVG(f.num_medications)::numeric, 2)      AS avg_medications,
        COUNT(*) FILTER (WHERE f.readmitted_within_30_days) AS readmits_30d
    FROM   fact_admissions f
    JOIN   dim_diagnosis   d ON d.diagnosis_key = f.primary_diagnosis_key
    GROUP  BY d.diagnosis_category
)
SELECT
    diagnosis_category,
    total_admissions,
    avg_los_days,
    avg_lab_procedures,
    avg_medications,
    readmits_30d,
    ROUND(100.0 * readmits_30d / NULLIF(total_admissions, 0), 2) AS readmit_pct,
    RANK() OVER (ORDER BY total_admissions DESC)                AS volume_rank
FROM   category_metrics
ORDER  BY total_admissions DESC
LIMIT  15;
