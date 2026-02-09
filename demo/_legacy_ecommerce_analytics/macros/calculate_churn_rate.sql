{% macro calculate_churn_rate(churned_count, total_count) %}
    {#
        Calculate churn rate as a percentage.

        Args:
            churned_count: Number of churned customers
            total_count: Total customer count at start of period

        Returns:
            Churn rate as a decimal (e.g., 0.05 for 5%)

        Example:
            {{ calculate_churn_rate('churned_customers', 'starting_customers') }}
    #}
    safe_divide({{ churned_count }}, nullif({{ total_count }}, 0))
{% endmacro %}


{% macro calculate_retention_rate(retained_count, total_count) %}
    {#
        Calculate retention rate as a percentage.

        Args:
            retained_count: Number of retained customers
            total_count: Total customer count at start of period

        Returns:
            Retention rate as a decimal (e.g., 0.95 for 95%)
    #}
    safe_divide({{ retained_count }}, nullif({{ total_count }}, 0))
{% endmacro %}


{% macro calculate_mrr(subscription_amount, billing_frequency) %}
    {#
        Normalize subscription amount to Monthly Recurring Revenue.

        Args:
            subscription_amount: Raw subscription amount
            billing_frequency: 'monthly' or 'annual'

        Returns:
            Monthly Recurring Revenue
    #}
    case
        when {{ billing_frequency }} = 'monthly' then {{ subscription_amount }}
        when {{ billing_frequency }} = 'annual' then {{ subscription_amount }} / 12
        else 0
    end
{% endmacro %}


{% macro calculate_customer_lifetime_value(historical_spend, current_mrr, expected_lifetime_months=24) %}
    {#
        Calculate Customer Lifetime Value.

        CLV = Historical Spend + (Current MRR * Expected Lifetime Months)

        Args:
            historical_spend: Total historical spend from orders
            current_mrr: Current Monthly Recurring Revenue
            expected_lifetime_months: Expected customer lifetime (default: 24)

        Returns:
            Customer Lifetime Value
    #}
    coalesce({{ historical_spend }}, 0) + (coalesce({{ current_mrr }}, 0) * {{ expected_lifetime_months }})
{% endmacro %}
