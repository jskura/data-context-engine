

  create or replace view `jsk-dataplex-demo-380508`.`staging`.`stg_sfdc__contacts`
  OPTIONS()
  as 

/*
Staging model for Salesforce contacts (individual people).

Source: Salesforce CRM
Grain: One row per contact
Purpose: Clean and standardize contact information
*/

WITH source AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`salesforce`.`contacts`
),

renamed AS (
  SELECT
    -- Primary Key
    id AS contact_id,

    -- Foreign Keys
    account_id,

    -- Contact attributes
    email AS contact_email,
    CONCAT(COALESCE(first_name, ''), ' ', COALESCE(last_name, '')) AS contact_name,
    first_name,
    last_name,
    title AS job_title,

    -- Timestamps
    created_date AS contact_created_at,
    updated_at AS contact_updated_at,

    -- Audit
    CURRENT_TIMESTAMP() AS _stg_loaded_at

  FROM source
  WHERE email IS NOT NULL  -- Must have email
)

SELECT * FROM renamed;

