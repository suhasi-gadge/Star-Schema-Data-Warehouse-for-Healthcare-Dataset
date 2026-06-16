-- =============================================================================
-- 01_create_schema.sql
-- Creates the dedicated schema for the healthcare data warehouse.
-- =============================================================================

-- Drop schema if it exists (use with caution in production)
DROP SCHEMA IF EXISTS healthcare_dw CASCADE;

-- Create the data warehouse schema
CREATE SCHEMA healthcare_dw;

-- Set the search path so subsequent scripts do not need to qualify names
SET search_path TO healthcare_dw, public;

COMMENT ON SCHEMA healthcare_dw IS
    'Star-schema data warehouse for hospital admission analytics, '
    'sourced from the UCI Diabetes 130-US Hospitals dataset (1999-2008).';
