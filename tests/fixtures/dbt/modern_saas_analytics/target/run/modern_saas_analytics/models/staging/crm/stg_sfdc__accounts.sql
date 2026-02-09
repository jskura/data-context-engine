

  create or replace view `jsk-dataplex-demo-380508`.`staging`.`stg_sfdc__accounts`
  OPTIONS()
  as 

/*
Staging model for Salesforce accounts (organizations/companies).

Source: Salesforce CRM
Grain: One row per account (organization)
Purpose: Clean and standardize Salesforce account data
*/

WITH source AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`salesforce`.`accounts`
),

renamed AS (
  SELECT
    -- Primary Key
    id AS account_id,

    -- Account attributes
    name AS account_name,
    industry,
    annual_revenue,
    employee_count,

    -- Segment classification (based on employee count)
    CASE
      WHEN employee_count < 50 THEN 'SMB'
      WHEN employee_count < 500 THEN 'Mid-Market'
      WHEN employee_count >= 500 THEN 'Enterprise'
      ELSE 'Unknown'
    END AS account_segment,

    -- Timestamps
    created_date AS account_created_at,
    updated_at AS account_updated_at,

    -- Audit
    CURRENT_TIMESTAMP() AS _stg_loaded_at

  FROM source
)

SELECT * FROM renamed;

