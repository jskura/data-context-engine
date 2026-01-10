{{
  config(
    materialized='table',
    schema='marts',
    tags=['core', 'dimension', 'shared'],
    meta={
      'owner': 'ContextEngine Demo',
      'layer': 'marts',
      'domain': 'shared'
    }
  )
}}

/*
Date Dimension Table

Purpose:
  - Calendar dimension for date-based analysis
  - Provides all date attributes needed for time intelligence
  - Enables date-based filtering and grouping
  - Supports fiscal calendar if needed

Lineage:
  - Generated using dbt_utils.date_spine
  - Used by: All fact tables for date joins
*/

with date_spine as (
    {{ dbt_utils.date_spine(
        datepart="day",
        start_date="cast('2020-01-01' as date)",
        end_date="cast('2026-12-31' as date)"
    ) }}
),

final as (
    select
        -- Primary key (YYYYMMDD format)
        cast(format_date('%Y%m%d', date_day) as int64) as date_key,

        -- Calendar date
        date_day,

        -- Day attributes
        extract(dayofweek from date_day) as day_of_week,
        format_date('%A', date_day) as day_of_week_name,
        extract(day from date_day) as day_of_month,
        extract(dayofyear from date_day) as day_of_year,

        -- Week attributes
        extract(week from date_day) as week_of_year,

        -- Month attributes
        extract(month from date_day) as month_of_year,
        format_date('%B', date_day) as month_name,

        -- Quarter attributes
        extract(quarter from date_day) as quarter_of_year,

        -- Year attributes
        extract(year from date_day) as year_number,

        -- Weekend flag
        case
            when extract(dayofweek from date_day) in (1, 7) then true
            else false
        end as is_weekend,

        -- Period boundaries
        date_trunc(date_day, month) as month_start_date,
        last_day(date_day) as month_end_date,
        date_trunc(date_day, quarter) as quarter_start_date,
        last_day(date_trunc(date_day, quarter) + interval 2 month) as quarter_end_date,
        date_trunc(date_day, year) as year_start_date,
        last_day(date_trunc(date_day, year) + interval 11 month) as year_end_date

    from date_spine
)

select * from final
