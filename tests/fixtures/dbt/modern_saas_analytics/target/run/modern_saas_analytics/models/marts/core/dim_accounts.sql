
  
    

    create or replace table `jsk-dataplex-demo-380508`.`analytics`.`dim_accounts`
      
    
    

    
    OPTIONS()
    as (
      

/*
Dimension: Accounts (organizations/companies from Salesforce).

Grain: One row per account (organization)
Purpose: Organization-level dimension for CRM and sales analytics

Note: In ModernSaaS:
      - "Account" = Organization/Company (from Salesforce)
      - "Customer" = Billing entity (from Stripe)
      - "User" = Individual person using product (from Segment)

      These can be joined via email or external mappings.
*/

WITH sfdc_accounts AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`staging`.`stg_sfdc__accounts`
),

-- Aggregate opportunity data
account_opportunities AS (
  SELECT
    account_id,
    COUNT(opportunity_id) AS total_opportunities,
    SUM(CASE WHEN is_won = TRUE THEN 1 ELSE 0 END) AS won_opportunities,
    SUM(CASE WHEN is_won = TRUE THEN deal_amount ELSE 0 END) AS total_won_amount,
    MAX(CASE WHEN is_won = TRUE THEN close_date END) AS latest_won_date
  FROM `jsk-dataplex-demo-380508`.`staging`.`stg_sfdc__opportunities`
  GROUP BY account_id
),

final AS (
  SELECT
    -- Primary key
    a.account_id,

    -- Account attributes
    a.account_name,
    a.industry,
    a.annual_revenue,
    a.employee_count,
    a.account_segment,  -- SMB, Mid-Market, Enterprise

    -- Opportunity metrics
    COALESCE(o.total_opportunities, 0) AS total_opportunities,
    COALESCE(o.won_opportunities, 0) AS won_opportunities,
    COALESCE(o.total_won_amount, 0) AS total_won_amount,
    o.latest_won_date,

    -- Derived flags
    CASE
      WHEN o.won_opportunities > 0 THEN TRUE
      ELSE FALSE
    END AS has_won_deals,

    CASE
      WHEN o.latest_won_date >= DATE_SUB(CURRENT_DATE(), INTERVAL 180 DAY) THEN TRUE
      ELSE FALSE
    END AS recent_win_last_6mo,

    -- Timestamps
    a.account_created_at,
    a.account_updated_at,

    -- Audit
    CURRENT_TIMESTAMP() AS _loaded_at

  FROM sfdc_accounts a
  LEFT JOIN account_opportunities o ON a.account_id = o.account_id
)

SELECT * FROM final
    );
  