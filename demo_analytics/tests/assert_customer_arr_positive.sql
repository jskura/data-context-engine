/*
Singular Test: Assert Customer ARR is Non-Negative

This test ensures that no customer has a negative Annual Recurring Revenue.
ARR should always be >= 0 as it represents subscription revenue.

If this test fails, investigate:
1. Data quality issues in the source subscription data
2. Calculation errors in the staging or intermediate models
3. Edge cases with refunds or chargebacks

Related models: stg_customers, dim_customers
Related metric: ARR
*/

select
    customer_id,
    arr_amount
from {{ ref('stg_customers') }}
where arr_amount < 0
