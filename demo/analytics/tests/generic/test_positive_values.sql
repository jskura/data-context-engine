{% test positive_values(model, column_name) %}
{#
    Test that a column contains only positive values.

    Args:
        model: The model to test
        column_name: The column that should have positive values

    Usage in YAML:
        tests:
          - positive_values
#}

select
    {{ column_name }} as failing_value,
    count(*) as occurrences
from {{ model }}
where {{ column_name }} < 0
group by 1

{% endtest %}
