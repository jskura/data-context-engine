{{
  config(
    materialized='table',
    schema='marts',
    tags=['core', 'time_spine']
  )
}}

/*
MetricFlow Time Spine

This model is required by the dbt Semantic Layer for time-based metric calculations.
It provides a standardized date dimension for all metrics with time dimensions.

The time spine contains one row per day from the project start date to the future.
*/

with date_spine as (
    {{ dbt_utils.date_spine(
        datepart="day",
        start_date="cast('2020-01-01' as date)",
        end_date="cast('2027-12-31' as date)"
    ) }}
)

select
    date_day as date_day
from date_spine
