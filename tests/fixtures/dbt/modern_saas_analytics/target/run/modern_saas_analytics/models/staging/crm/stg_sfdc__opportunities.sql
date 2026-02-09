

  create or replace view `jsk-dataplex-demo-380508`.`staging`.`stg_sfdc__opportunities`
  OPTIONS()
  as 

/*
Staging model for Salesforce opportunities (sales deals).

Source: Salesforce CRM
Grain: One row per opportunity
Purpose: Track sales pipeline and won deals
*/

WITH source AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`salesforce`.`opportunities`
),

renamed AS (
  SELECT
    -- Primary Key
    id AS opportunity_id,

    -- Foreign Keys
    account_id,

    -- Opportunity attributes
    name AS opportunity_name,
    stage AS sales_stage,
    amount AS deal_amount,
    close_date,
    is_won,

    -- Derived flags
    CASE
      WHEN is_won = TRUE THEN 'Won'
      WHEN is_won = FALSE AND close_date < CURRENT_DATE() THEN 'Lost'
      WHEN close_date >= CURRENT_DATE() THEN 'Open'
      ELSE 'Unknown'
    END AS opportunity_status,

    -- Timestamps
    created_date AS opportunity_created_at,
    updated_at AS opportunity_updated_at,

    -- Audit
    CURRENT_TIMESTAMP() AS _stg_loaded_at

  FROM source
)

SELECT * FROM renamed;

