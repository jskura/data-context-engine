
  
    

    create or replace table `jsk-dataplex-demo-380508`.`intermediate`.`int_customer__mrr_history`
      
    
    

    
    OPTIONS()
    as (
      

/*
Intermediate: Customer MRR history (Type 2 SCD for MRR changes).

Grain: One row per customer per month
Purpose: Track MRR changes over time for cohort and retention analysis
*/

WITH subscriptions AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`staging`.`stg_stripe__subscriptions`
),

-- Generate month spine
months AS (
  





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
    
    

    )

    select *
    from unioned
    where generated_number <= 47
    order by generated_number



),

all_periods as (

    select (
        

        datetime_add(
            cast( cast('2023-01-01' as date) as datetime),
        interval row_number() over (order by 1) - 1 month
        )


    ) as date_month
    from rawdata

),

filtered as (

    select *
    from all_periods
    where date_month <= cast('2026-12-31' as date)

)

select * from filtered


),

-- Get subscription periods
subscription_periods AS (
  SELECT
    stripe_customer_id AS customer_id,
    subscription_id,
    plan_id,
    seat_count,

    -- Calculate MRR
    CASE
      WHEN plan_id LIKE '%monthly%' THEN 9.99 * seat_count
      WHEN plan_id LIKE '%annual%' THEN (99.99 * seat_count) / 12
      WHEN plan_id LIKE '%basic%' THEN 9.99 * seat_count
      WHEN plan_id LIKE '%pro%' THEN 29.99 * seat_count
      WHEN plan_id LIKE '%enterprise%' THEN 99.99 * seat_count
      ELSE 0
    END AS mrr_amount,

    DATE_TRUNC(CAST(period_start_date AS DATE), MONTH) AS start_month,
    COALESCE(DATE_TRUNC(CAST(period_end_date AS DATE), MONTH), DATE('2099-12-31')) AS end_month,
    is_active

  FROM subscriptions
),

-- Expand to monthly grain
customer_month_mrr AS (
  SELECT
    sp.customer_id,
    m.date_month AS month_date,
    SUM(sp.mrr_amount) AS mrr_amount,
    COUNT(DISTINCT sp.subscription_id) AS subscription_count,
    MAX(CASE WHEN sp.is_active THEN 1 ELSE 0 END) AS has_active_subscription

  FROM months m
  CROSS JOIN subscription_periods sp
  WHERE m.date_month >= sp.start_month
    AND m.date_month < sp.end_month
  GROUP BY sp.customer_id, m.date_month
)

SELECT * FROM customer_month_mrr
    );
  