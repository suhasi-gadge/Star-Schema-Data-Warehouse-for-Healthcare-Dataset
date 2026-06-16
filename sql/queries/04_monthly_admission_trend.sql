-- =============================================================================
-- 04_monthly_admission_trend.sql
--
-- Business question:
--   "Are there seasonal or month-over-month trends in hospital admissions?
--    What proportion of monthly admissions are emergencies?"
--
-- Demonstrates:
--   * Use of the date dimension for time-series analysis
--   * Aggregation across multiple joined dimensions
--   * Year-over-year ordering
-- =============================================================================

SET search_path TO healthcare_dw, public;

SELECT
    d.year,
    d.month_number,
    d.month_name,
    COUNT(*)                                                              AS total_admissions,
    COUNT(*) FILTER (WHERE at.admission_type_desc = 'Emergency')          AS emergency_admissions,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE at.admission_type_desc = 'Emergency')
              / NULLIF(COUNT(*), 0),
        2
    )                                                                     AS emergency_pct,
    ROUND(AVG(f.length_of_stay_days)::numeric, 2)                         AS avg_los_days,
    SUM(f.num_medications)                                                AS total_medications_dispensed
FROM   fact_admissions   f
JOIN   dim_date          d  ON d.date_key            = f.admission_date_key
JOIN   dim_admission_type at ON at.admission_type_key = f.admission_type_key
GROUP  BY d.year, d.month_number, d.month_name
ORDER  BY d.year, d.month_number;
