# Entity-Relationship Diagram

The diagram below renders directly on GitHub thanks to its native Mermaid
support. (If you are viewing this in a renderer that does not support
Mermaid, fall back to the table layout in [`schema_design.md`](schema_design.md).)

```mermaid
erDiagram
    DIM_DATE ||--o{ FACT_ADMISSIONS : "admission / discharge"
    DIM_PATIENT ||--o{ FACT_ADMISSIONS : "has"
    DIM_DIAGNOSIS ||--o{ FACT_ADMISSIONS : "primary / 2ndary / 3rdary"
    DIM_ADMISSION_TYPE ||--o{ FACT_ADMISSIONS : "type"
    DIM_DISCHARGE_DISPOSITION ||--o{ FACT_ADMISSIONS : "discharge"
    DIM_ADMISSION_SOURCE ||--o{ FACT_ADMISSIONS : "source"
    DIM_MEDICAL_SPECIALTY ||--o{ FACT_ADMISSIONS : "treated by"

    FACT_ADMISSIONS {
        bigserial   admission_key PK
        bigint      encounter_id
        int         patient_key FK
        int         admission_date_key FK
        int         discharge_date_key FK
        int         primary_diagnosis_key FK
        int         secondary_diagnosis_key FK
        int         tertiary_diagnosis_key FK
        int         admission_type_key FK
        int         discharge_disposition_key FK
        int         admission_source_key FK
        int         medical_specialty_key FK
        smallint    length_of_stay_days
        smallint    num_lab_procedures
        smallint    num_procedures
        smallint    num_medications
        smallint    number_outpatient_visits
        smallint    number_emergency_visits
        smallint    number_inpatient_visits
        smallint    number_diagnoses
        boolean     readmitted_within_30_days
        boolean     readmitted_after_30_days
        boolean     insulin_prescribed
        boolean     diabetes_med_prescribed
        timestamp   etl_loaded_at
    }

    DIM_DATE {
        int     date_key PK
        date    full_date
        smallint day_of_month
        smallint day_of_week
        varchar day_name
        smallint week_of_year
        smallint month_number
        varchar month_name
        smallint quarter
        smallint year
        boolean is_weekend
    }

    DIM_PATIENT {
        serial   patient_key PK
        bigint   patient_nbr
        varchar  gender
        varchar  age_group
        smallint age_lower_bound
        smallint age_upper_bound
        varchar  race
        varchar  weight_band
    }

    DIM_DIAGNOSIS {
        serial  diagnosis_key PK
        varchar icd9_code
        varchar diagnosis_category
        varchar diagnosis_description
    }

    DIM_ADMISSION_TYPE {
        serial  admission_type_key PK
        int     admission_type_id
        varchar admission_type_desc
    }

    DIM_DISCHARGE_DISPOSITION {
        serial  discharge_disposition_key PK
        int     discharge_disposition_id
        varchar discharge_disposition_desc
    }

    DIM_ADMISSION_SOURCE {
        serial  admission_source_key PK
        int     admission_source_id
        varchar admission_source_desc
    }

    DIM_MEDICAL_SPECIALTY {
        serial  medical_specialty_key PK
        varchar medical_specialty_name
    }
```
