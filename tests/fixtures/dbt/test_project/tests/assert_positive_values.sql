/*
Custom Generic Test: assert_positive_values

Purpose:
  Tests that a numeric column contains only positive values.
  This is a simple custom test to demonstrate dbt test extraction.

Usage in model YAML:
  columns:
    - name: amount
      tests:
        - assert_positive_values

How it works:
  - This SQL should return rows that FAIL the test
  - If it returns 0 rows, the test passes
  - If it returns >0 rows, the test fails
*/

{% test assert_positive_values(model, column_name) %}

select
  {{ column_name }},
  count(*) as negative_count
from {{ model }}
where {{ column_name }} < 0
group by {{ column_name }}

{% endtest %}
