{{
  config(
    materialized='view',
    tags=['staging', 'support', 'complex_demo'],
    meta={
      'owner': 'ContextEngine Demo',
      'layer': 'staging',
      'domain': 'support'
    }
  )
}}

/*
Staging model for NPS survey responses.

Purpose:
  - Clean and standardize NPS survey data
  - Classify respondents as Promoters/Passives/Detractors
  - Enable customer satisfaction analysis

Lineage:
  - Depends on: demo_raw.raw_nps_responses (source)
  - Used by: int_customer_health, dim_customers
*/

with source as (
    select * from {{ source('demo_raw', 'raw_nps_responses') }}
),

transformed as (
    select
        -- Primary key
        response_id,

        -- Foreign key
        customer_id,

        -- NPS data
        score as nps_score,
        feedback,
        survey_date,

        -- Derived: NPS category (standard classification)
        case
            when score >= 9 then 'Promoter'
            when score >= 7 then 'Passive'
            else 'Detractor'
        end as nps_category,

        -- Derived: Is promoter flag
        score >= 9 as is_promoter,

        -- Derived: Is detractor flag
        score <= 6 as is_detractor,

        -- Derived: NPS contribution (for NPS calculation)
        -- Promoters = +1, Detractors = -1, Passives = 0
        case
            when score >= 9 then 1
            when score <= 6 then -1
            else 0
        end as nps_contribution,

        -- Metadata
        _loaded_at,
        current_timestamp() as _dbt_loaded_at

    from source
    where response_id is not null
)

select * from transformed
