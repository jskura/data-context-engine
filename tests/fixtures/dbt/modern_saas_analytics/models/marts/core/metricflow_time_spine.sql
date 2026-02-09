{{
  config(
    materialized='table',
    tags=['mart', 'core']
  )
}}

WITH date_spine AS (
  SELECT
    date_day
  FROM UNNEST(
    GENERATE_DATE_ARRAY(
      DATE '2020-01-01',
      DATE '2027-12-31',
      INTERVAL 1 DAY
    )
  ) AS date_day
)

SELECT date_day AS ds
FROM date_spine