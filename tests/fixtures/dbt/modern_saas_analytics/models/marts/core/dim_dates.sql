{{
  config(
    materialized='table',
    tags=['mart', 'core', 'dimension']
  )
}}

/*
Dimension: Dates (standard date dimension).

Grain: One row per date
Purpose: Date dimension for time-based analysis
*/

WITH date_spine AS (
  {{ dbt_utils.date_spine(
      datepart="day",
      start_date="cast('2023-01-01' as date)",
      end_date="cast('2027-12-31' as date)"
     )
  }}
),

date_attributes AS (
  SELECT
    date_day AS date_key,

    -- Date components
    EXTRACT(YEAR FROM date_day) AS year,
    EXTRACT(MONTH FROM date_day) AS month,
    EXTRACT(DAY FROM date_day) AS day,
    EXTRACT(DAYOFWEEK FROM date_day) AS day_of_week,  -- 1=Sunday, 7=Saturday
    EXTRACT(DAYOFYEAR FROM date_day) AS day_of_year,
    EXTRACT(WEEK FROM date_day) AS week_of_year,
    EXTRACT(QUARTER FROM date_day) AS quarter,

    -- Formatted dates
    FORMAT_DATE('%Y-%m-%d', date_day) AS date_iso,
    FORMAT_DATE('%B %d, %Y', date_day) AS date_full,
    FORMAT_DATE('%Y-%m', date_day) AS year_month,
    FORMAT_DATE('%Y-Q%Q', date_day) AS year_quarter,

    -- Calendar periods
    DATE_TRUNC(date_day, WEEK) AS week_start_date,
    DATE_TRUNC(date_day, MONTH) AS month_start_date,
    DATE_TRUNC(date_day, QUARTER) AS quarter_start_date,
    DATE_TRUNC(date_day, YEAR) AS year_start_date,

    -- Fiscal periods (fiscal year starts Feb 1)
    CASE
      WHEN EXTRACT(MONTH FROM date_day) >= 2 THEN EXTRACT(YEAR FROM date_day)
      ELSE EXTRACT(YEAR FROM date_day) - 1
    END AS fiscal_year,

    CASE
      WHEN EXTRACT(MONTH FROM date_day) IN (2, 3, 4) THEN 1
      WHEN EXTRACT(MONTH FROM date_day) IN (5, 6, 7) THEN 2
      WHEN EXTRACT(MONTH FROM date_day) IN (8, 9, 10) THEN 3
      ELSE 4
    END AS fiscal_quarter,

    -- Day names
    FORMAT_DATE('%A', date_day) AS day_name,
    FORMAT_DATE('%B', date_day) AS month_name,

    -- Flags
    CASE WHEN EXTRACT(DAYOFWEEK FROM date_day) IN (1, 7) THEN TRUE ELSE FALSE END AS is_weekend,
    CASE WHEN EXTRACT(DAYOFWEEK FROM date_day) BETWEEN 2 AND 6 THEN TRUE ELSE FALSE END AS is_weekday,
    CASE WHEN date_day = CURRENT_DATE() THEN TRUE ELSE FALSE END AS is_today,
    CASE WHEN date_day = DATE_SUB(CURRENT_DATE(), INTERVAL 1 DAY) THEN TRUE ELSE FALSE END AS is_yesterday,
    CASE WHEN EXTRACT(MONTH FROM date_day) = EXTRACT(MONTH FROM CURRENT_DATE())
         AND EXTRACT(YEAR FROM date_day) = EXTRACT(YEAR FROM CURRENT_DATE()) THEN TRUE ELSE FALSE END AS is_current_month,
    CASE WHEN EXTRACT(YEAR FROM date_day) = EXTRACT(YEAR FROM CURRENT_DATE()) THEN TRUE ELSE FALSE END AS is_current_year,

    -- Relative dates
    DATE_DIFF(CURRENT_DATE(), date_day, DAY) AS days_from_today,
    DATE_DIFF(date_day, CURRENT_DATE(), DAY) AS days_until

  FROM date_spine
),

final AS (
  SELECT
    *,
    -- Audit
    CURRENT_TIMESTAMP() AS _loaded_at
  FROM date_attributes
)

SELECT * FROM final
