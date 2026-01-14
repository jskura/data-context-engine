"""
Type 2 SCD / Temporal Test Cases (5 tests)

Tests for point-in-time queries using Type 2 Slowly Changing Dimensions.
"""

from tests.fixtures.test_scenarios.models import (
    Type2SCDTest,
)


# Point-in-Time Attribute Queries (2 tests)

SEGMENT_DISTRIBUTION_Q1_2024 = Type2SCDTest(
    id="segment_distribution_q1_2024",
    query="What was customer segment distribution in Q1 2024?",
    uses_type2=True,
    entity="dim_customers",
    join_condition="m.month_date BETWEEN c.valid_from AND c.valid_to",
    reason="Customer segments change over time (SMB → Enterprise upgrades), need historical value",
    description="Point-in-time segment distribution",
    test_scenario={
        "customer_id": "cust_001",
        "segment_in_q1_2024": "SMB",
        "segment_in_q2_2024": "Enterprise",  # Upgraded
        "query_result_q1": "SMB",  # Uses historical segment
        "query_result_q2": "Enterprise"
    },
    tags=["type2_scd", "point_in_time", "segment"]
)

PLAN_TIER_HISTORICAL = Type2SCDTest(
    id="plan_tier_historical",
    query="How many customers were on Pro plan in Q4 2023?",
    uses_type2=True,
    entity="dim_customers",
    join_condition="DATE('2023-10-01') BETWEEN c.valid_from AND c.valid_to",
    reason="Plan tiers change as customers upgrade/downgrade",
    description="Count customers by plan tier at specific point in time",
    test_scenario={
        "customer_id": "cust_002",
        "plan_q4_2023": "Pro",
        "plan_current": "Enterprise",  # Upgraded
        "query_result": "Pro",  # Use historical plan
    },
    tags=["type2_scd", "point_in_time", "plan"]
)


# Current vs Historical Comparisons (1 test)

CUSTOMERS_WHO_UPGRADED = Type2SCDTest(
    id="customers_who_upgraded",
    query="Show current customers who were SMB last year",
    uses_type2=True,
    entity="dim_customers",
    join_condition="current.is_current = TRUE AND historical.valid_from BETWEEN '2023-01-01' AND '2023-12-31'",
    logic="""
        Join current dim_customers (is_current = true)
        WITH historical dim_customers (valid_from in 2023)
        WHERE historical.segment = 'SMB'
        AND current.segment != 'SMB'
    """,
    expected_result="Customers who upgraded from SMB",
    reason="Need to compare current state with historical state",
    test_scenario={
        "customer_id": "cust_003",
        "segment_2023": "SMB",
        "segment_current": "Enterprise",
        "query_result": "Included (upgraded from SMB)"
    },
    tags=["type2_scd", "comparison", "upgrade_analysis"]
)


# Revenue Attribution at Point-in-Time (2 tests)

REVENUE_BY_SEGMENT_Q4_2023 = Type2SCDTest(
    id="revenue_by_segment_q4_2023",
    query="Revenue by customer segment in Q4 2023",
    uses_type2=True,
    entity="dim_customers",
    join_condition="r.revenue_date BETWEEN c.valid_from AND c.valid_to",
    importance="""
        Must use customer's segment AS OF Q4 2023,
        not their current segment
    """,
    reason="Revenue must be attributed to the segment customer had at the time",
    test_case={
        "customer": "cust_002",
        "segment_q4_2023": "SMB",
        "segment_current": "Enterprise",
        "revenue_q4_2023": "$5,000",
        "expected_attribution": "SMB"  # Not Enterprise!
    },
    description="Revenue attribution must use historical segment",
    tags=["type2_scd", "revenue", "attribution"]
)

ARR_GROWTH_BY_COHORT_SEGMENT = Type2SCDTest(
    id="arr_growth_by_cohort_segment",
    query="ARR growth by original customer segment (cohort segment)",
    uses_type2=True,
    entity="dim_customers",
    join_condition="cohort_month BETWEEN c.valid_from AND c.valid_to",
    reason="Cohort analysis requires segment at time of acquisition",
    logic="""
        For each customer, use their segment at acquisition date (cohort month)
        Track ARR growth over time while maintaining original segment attribution
    """,
    test_case={
        "customer": "cust_004",
        "segment_at_acquisition": "SMB",
        "current_segment": "Mid-Market",
        "arr_growth": "+$2,000",
        "attributed_to": "SMB cohort"  # Original segment
    },
    importance="Critical for cohort analysis - must use segment at acquisition",
    description="ARR growth attributed to original customer segment (cohort)",
    tags=["type2_scd", "cohort", "attribution", "arr"]
)


# All Type 2 SCD tests
TYPE2_SCD_TESTS = [
    # Point-in-time (2)
    SEGMENT_DISTRIBUTION_Q1_2024,
    PLAN_TIER_HISTORICAL,

    # Comparison (1)
    CUSTOMERS_WHO_UPGRADED,

    # Attribution (2)
    REVENUE_BY_SEGMENT_Q4_2023,
    ARR_GROWTH_BY_COHORT_SEGMENT,
]

# Statistics
TYPE2_SCD_STATS = {
    "total": len(TYPE2_SCD_TESTS),
    "by_use_case": {
        "point_in_time_query": 2,
        "current_vs_historical": 1,
        "revenue_attribution": 2,
    },
    "entities_using_scd": ["dim_customers"],
    "common_join_pattern": "date BETWEEN valid_from AND valid_to",
}
