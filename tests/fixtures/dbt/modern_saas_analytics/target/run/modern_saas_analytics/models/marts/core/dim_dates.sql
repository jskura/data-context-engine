
  
    

    create or replace table `jsk-dataplex-demo-380508`.`analytics`.`dim_dates`
      
    
    

    
    OPTIONS()
    as (
      

/*
Dimension: Dates (standard date dimension).

Grain: One row per date
Purpose: Date dimension for time-based analysis
*/

WITH date_spine AS (
  





with rawdata as (

    

    

    with p as (
        select 0 as generated_number union all select 1
    ), unioned as (

    select

    
    p0.generated_number * power(2, 0)
     + 
    
    p1.generated_number * power(2, 1)
     + 
    
    p2.generated_number * power(2, 2)
     + 
    
    p3.generated_number * power(2, 3)
     + 
    
    p4.generated_number * power(2, 4)
     + 
    
    p5.generated_number * power(2, 5)
     + 
    
    p6.generated_number * power(2, 6)
     + 
    
    p7.generated_number * power(2, 7)
     + 
    
    p8.generated_number * power(2, 8)
     + 
    
    p9.generated_number * power(2, 9)
     + 
    
    p10.generated_number * power(2, 10)
    
    
    + 1
    as generated_number

    from

    
    p as p0
     cross join 
    
    p as p1
     cross join 
    
    p as p2
     cross join 
    
    p as p3
     cross join 
    
    p as p4
     cross join 
    
    p as p5
     cross join 
    
    p as p6
     cross join 
    
    p as p7
     cross join 
    
    p as p8
     cross join 
    
    p as p9
     cross join 
    
    p as p10
    
    

    )

    select *
    from unioned
    where generated_number <= 1825
    order by generated_number



),

all_periods as (

    select (
        

        datetime_add(
            cast( cast('2023-01-01' as date) as datetime),
        interval row_number() over (order by 1) - 1 day
        )


    ) as date_day
    from rawdata

),

filtered as (

    select *
    from all_periods
    where date_day <= cast('2027-12-31' as date)

)

select * from filtered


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
    );
  