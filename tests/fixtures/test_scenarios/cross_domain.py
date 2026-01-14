"""
Cross-Domain Join Test Cases (10 tests)

Tests for discovering and executing joins across different data domains.
"""

from tests.fixtures.test_scenarios.models import (
    CrossDomainTest,
    JoinPath,
    ExpectedBehavior,
)


# Finance + Customer Joins (3 tests)

REVENUE_BY_SEGMENT = CrossDomainTest(
    id="revenue_by_segment",
    query="Show me revenue by customer segment",
    domains=["FINANCE", "CUSTOMER"],
    entities_needed=["fct_revenue", "dim_customers"],
    join_paths_found=[
        JoinPath(
            path="fct_revenue.customer_id = dim_customers.customer_id",
            hops=1,
            confidence=0.95,
            reason="Direct foreign key relationship"
        )
    ],
    expected_join="via customer_id",
    description="Simple 1-hop join between finance and customer domains",
    tags=["finance", "customer", "simple_join"]
)

ARR_BY_COHORT = CrossDomainTest(
    id="arr_by_cohort",
    query="ARR by customer cohort",
    domains=["FINANCE", "CUSTOMER"],
    entities_needed=["fct_arr", "int_revenue__cohorts"],
    join_paths_found=[
        JoinPath(
            path="fct_arr.customer_id = int_revenue__cohorts.customer_id",
            hops=1,
            confidence=0.98,
            reason="Direct relationship via customer_id"
        )
    ],
    expected_join="via customer_id",
    description="Join ARR with cohort analysis",
    tags=["finance", "customer", "cohort"]
)

CHURN_BY_MRR_TIER = CrossDomainTest(
    id="churn_by_mrr_tier",
    query="Churn rate by MRR tier",
    domains=["FINANCE", "CUSTOMER"],
    entities_needed=["fct_churn", "dim_customers"],
    join_paths_found=[
        JoinPath(
            path="fct_churn.customer_id = dim_customers.customer_id AND fct_churn.churn_date BETWEEN dim_customers.valid_from AND dim_customers.valid_to",
            hops=1,
            confidence=0.92,
            reason="Type 2 SCD point-in-time join"
        )
    ],
    expected_join="via customer_id with Type 2 SCD",
    description="Churn with historical customer attributes (Type 2 SCD)",
    tags=["finance", "customer", "type2_scd"]
)


# Finance + Product Joins (2 tests)

REVENUE_BY_PRODUCT = CrossDomainTest(
    id="revenue_by_product",
    query="Revenue by product line",
    domains=["FINANCE", "PRODUCT"],
    entities_needed=["fct_revenue", "dim_products"],
    join_paths_found=[
        JoinPath(
            path="fct_revenue.subscription_id → stg_stripe__subscriptions.plan_id → dim_products.product_id",
            hops=2,
            confidence=0.85,
            reason="Indirect via subscription"
        )
    ],
    expected_join="via subscription to product",
    description="2-hop join from revenue to products",
    tags=["finance", "product", "multi_hop"]
)

ARR_BY_PLAN_TIER = CrossDomainTest(
    id="arr_by_plan_tier",
    query="ARR breakdown by plan tier",
    domains=["FINANCE", "PRODUCT"],
    entities_needed=["fct_arr", "dim_plans"],
    join_paths_found=[
        JoinPath(
            path="fct_arr.subscription_id → stg_stripe__subscriptions.plan_id → dim_plans.plan_id",
            hops=2,
            confidence=0.90,
            reason="Via subscription plan"
        )
    ],
    expected_join="via subscription plan",
    description="ARR aggregated by subscription plan tier",
    tags=["finance", "product"]
)


# Customer + Product Joins (2 tests)

CHURN_BY_USAGE = CrossDomainTest(
    id="churn_by_usage",
    query="Customer churn by product usage",
    domains=["CUSTOMER", "PRODUCT"],
    entities_needed=["fct_churn", "fct_usage"],
    join_paths_found=[
        JoinPath(
            path="fct_churn.customer_id → dim_customers.customer_id → fct_usage.user_id",
            hops=2,
            confidence=0.88,
            reason="Via customer to user mapping"
        )
    ],
    expected_join="customer to user",
    description="Relate churn (customer-level) to usage (user-level)",
    tags=["customer", "product", "granularity_mismatch"]
)

FEATURE_ADOPTION_BY_SEGMENT = CrossDomainTest(
    id="feature_adoption_by_segment",
    query="Feature adoption by customer segment",
    domains=["CUSTOMER", "PRODUCT"],
    entities_needed=["fct_adoption", "dim_customers"],
    join_paths_found=[
        JoinPath(
            path="fct_adoption.user_id → dim_users.user_id → dim_customers.customer_id",
            hops=2,
            confidence=0.85,
            reason="User to customer mapping"
        )
    ],
    expected_join="user to customer",
    description="Aggregate user-level adoption to customer segments",
    tags=["customer", "product"]
)


# Multi-Domain Joins (2 tests)

CUSTOMER_HEALTH_COMPREHENSIVE = CrossDomainTest(
    id="customer_health_comprehensive",
    query="Customer health combining revenue, usage, and support",
    domains=["FINANCE", "CUSTOMER", "PRODUCT", "SUPPORT"],
    entities_needed=["fct_customer_health", "fct_arr", "fct_usage", "fct_tickets"],
    join_paths_found=[
        JoinPath(
            path="fct_customer_health.customer_id = fct_arr.customer_id = dim_customers.customer_id",
            hops=2,
            confidence=0.90,
            reason="Customer as central entity"
        ),
        JoinPath(
            path="dim_customers.customer_id → dim_users.user_id → fct_usage.user_id",
            hops=3,
            confidence=0.82,
            reason="Customer to users to usage"
        ),
        JoinPath(
            path="dim_customers.customer_id → dim_users.user_id → fct_tickets.requester_user_id",
            hops=3,
            confidence=0.80,
            reason="Customer to users to support tickets"
        )
    ],
    expected_join="customer as hub",
    description="Complex 4-domain join with customer as central entity",
    tags=["multi_domain", "complex"]
)

LTV_WITH_COSTS = CrossDomainTest(
    id="ltv_with_costs",
    query="Customer LTV accounting for acquisition and support costs",
    domains=["FINANCE", "CUSTOMER", "SUPPORT"],
    entities_needed=["fct_arr", "dim_customers", "fct_tickets"],
    join_paths_found=[
        JoinPath(
            path="dim_customers.customer_id = fct_arr.customer_id",
            hops=1,
            confidence=0.95,
            reason="Direct customer-revenue relationship"
        ),
        JoinPath(
            path="dim_customers.customer_id → dim_users.user_id → fct_tickets.requester_user_id",
            hops=3,
            confidence=0.78,
            reason="Customer to support via users"
        )
    ],
    expected_join="customer with revenue and support",
    description="Calculate LTV with support cost allocation",
    tags=["finance", "customer", "support", "multi_domain"]
)


# Ambiguous Join Paths (1 test)

REVENUE_PER_ORGANIZATION = CrossDomainTest(
    id="revenue_per_organization",
    query="Revenue per organization",
    domains=["FINANCE", "CUSTOMER"],
    entities_needed=["fct_revenue", "dim_accounts"],
    join_paths_found=[
        JoinPath(
            path="fct_revenue.customer_id → dim_customers.customer_id → dim_accounts.account_id",
            hops=2,
            confidence=0.88,
            reason="Via billing account (1 customer per org)"
        ),
        JoinPath(
            path="fct_revenue.customer_id → dim_customers.customer_id → dim_users.user_id → dim_accounts.account_id",
            hops=3,
            confidence=0.82,
            reason="Via users (many users per org, needs rollup)"
        )
    ],
    expected_join="path_1",  # Prefer shorter path
    expected_behavior=ExpectedBehavior.SHOW_BOTH_OPTIONS,
    ui_shows="""Multiple ways to join:
• Via Billing Account (recommended) - 1 account per org
• Via Users - rollup all users in org""",
    description="Multiple valid join paths with different semantics",
    tags=["ambiguous_join", "multi_path"]
)


# All cross-domain tests
CROSS_DOMAIN_TESTS = [
    # Finance + Customer (3)
    REVENUE_BY_SEGMENT,
    ARR_BY_COHORT,
    CHURN_BY_MRR_TIER,

    # Finance + Product (2)
    REVENUE_BY_PRODUCT,
    ARR_BY_PLAN_TIER,

    # Customer + Product (2)
    CHURN_BY_USAGE,
    FEATURE_ADOPTION_BY_SEGMENT,

    # Multi-domain (2)
    CUSTOMER_HEALTH_COMPREHENSIVE,
    LTV_WITH_COSTS,

    # Ambiguous (1)
    REVENUE_PER_ORGANIZATION,
]

# Statistics
CROSS_DOMAIN_STATS = {
    "total": len(CROSS_DOMAIN_TESTS),
    "by_domain_count": {
        "2_domains": 7,
        "3_domains": 1,
        "4_domains": 1,
        "ambiguous_paths": 1,
    },
    "max_hops": 3,
    "type2_scd_joins": 1,
}
