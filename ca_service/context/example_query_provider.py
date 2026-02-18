"""
Example query provider — supplies curated question/SQL pairs
for CA API structured context.

These example queries help the CA API agent understand common
query patterns for the SaaS analytics dataset.
"""

from __future__ import annotations


def get_example_queries(bq_project: str) -> list[dict]:
    """
    Return curated example question/SQL pairs.

    These are manually crafted to cover the most common question
    patterns for the SaaS analytics demo dataset.
    """
    p = bq_project
    return [
        {
            "question": "What is our total ARR this month?",
            "sql": (
                f"SELECT SUM(arr_value) AS total_arr "
                f"FROM `{p}.analytics.arr_monthly` "
                f"WHERE DATE_TRUNC(month_date, MONTH) = DATE_TRUNC(CURRENT_DATE(), MONTH)"
            ),
        },
        {
            "question": "What is our monthly churn rate?",
            "sql": (
                f"SELECT "
                f"  DATE_TRUNC(event_date, MONTH) AS month, "
                f"  COUNTIF(event_type = 'churn') / COUNT(DISTINCT customer_id) AS churn_rate "
                f"FROM `{p}.analytics.subscription_events` "
                f"GROUP BY 1 ORDER BY 1 DESC LIMIT 12"
            ),
        },
        {
            "question": "How many active customers do we have?",
            "sql": (
                f"SELECT COUNT(DISTINCT customer_id) AS active_customers "
                f"FROM `{p}.analytics.dim_customers` "
                f"WHERE status = 'active'"
            ),
        },
        {
            "question": "What is the revenue breakdown by customer segment?",
            "sql": (
                f"SELECT "
                f"  c.segment, "
                f"  SUM(a.arr_value) AS total_arr "
                f"FROM `{p}.analytics.arr_monthly` a "
                f"JOIN `{p}.analytics.dim_customers` c ON a.customer_id = c.customer_id "
                f"WHERE DATE_TRUNC(a.month_date, MONTH) = DATE_TRUNC(CURRENT_DATE(), MONTH) "
                f"GROUP BY 1 ORDER BY 2 DESC"
            ),
        },
        {
            "question": "Show me the top 10 customers by revenue",
            "sql": (
                f"SELECT "
                f"  c.customer_name, "
                f"  SUM(a.arr_value) AS total_arr "
                f"FROM `{p}.analytics.arr_monthly` a "
                f"JOIN `{p}.analytics.dim_customers` c ON a.customer_id = c.customer_id "
                f"WHERE DATE_TRUNC(a.month_date, MONTH) = DATE_TRUNC(CURRENT_DATE(), MONTH) "
                f"GROUP BY 1 ORDER BY 2 DESC LIMIT 10"
            ),
        },
        {
            "question": "What is the average deal size by quarter?",
            "sql": (
                f"SELECT "
                f"  DATE_TRUNC(close_date, QUARTER) AS quarter, "
                f"  AVG(deal_amount) AS avg_deal_size "
                f"FROM `{p}.analytics.fct_deals` "
                f"WHERE status = 'closed_won' "
                f"GROUP BY 1 ORDER BY 1 DESC LIMIT 8"
            ),
        },
    ]
