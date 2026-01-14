{{
  config(
    materialized='view',
    tags=['staging', 'crm', 'salesforce']
  )
}}

/*
Staging model for Salesforce activities (sales touchpoints).

Source: Salesforce CRM
Grain: One row per activity (call, email, meeting, etc.)
Purpose: Track sales team engagement with prospects/customers
*/

WITH source AS (
  SELECT * FROM {{ source('sfdc', 'activities') }}
),

renamed AS (
  SELECT
    -- Primary Key
    id AS activity_id,

    -- Foreign Keys
    account_id,
    contact_id,

    -- Activity attributes
    activity_type,
    subject AS activity_subject,
    activity_date,

    -- Timestamps
    created_at AS activity_created_at,

    -- Audit
    CURRENT_TIMESTAMP() AS _stg_loaded_at

  FROM source
)

SELECT * FROM renamed
