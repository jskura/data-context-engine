"""
Role-Based Default Test Cases (10 tests)

Tests for role-specific default interpretations of ambiguous terms.
"""

from tests.fixtures.test_scenarios.models import (
    RoleBasedTest,
    QueryContext,
)


# Finance Role Tests (3 tests)

FINANCE_REVENUE_DEFAULTS = RoleBasedTest(
    id="finance_revenue_defaults",
    user_role="FINANCE",
    query="Show me revenue by quarter",
    default_interpretations={
        "revenue": "recognized_revenue",  # GAAP-compliant
        "quarter": "fiscal_quarter"  # Finance uses fiscal calendar
    },
    ui_shows="Using Finance defaults: Recognized Revenue, Fiscal Quarters",
    description="Finance team gets GAAP-compliant revenue and fiscal calendar",
    tags=["finance", "revenue", "temporal"]
)

FINANCE_CUSTOMER_LTV = RoleBasedTest(
    id="finance_customer_ltv",
    user_role="FINANCE",
    query="Calculate customer lifetime value",
    default_interpretations={
        "customer": "billing_account",  # Finance cares about billing
        "lifetime_value": "ltv_simple"  # Simple calculation for finance
    },
    ui_shows="Using Finance defaults: Billing Accounts, Simple LTV",
    description="Finance uses billing account definition of customer",
    tags=["finance", "customer", "ltv"]
)

FINANCE_MARGIN = RoleBasedTest(
    id="finance_margin",
    user_role="FINANCE",
    query="What's our net margin?",
    default_interpretations={
        "margin": "net_margin"  # Net Income / Revenue
    },
    ui_shows="Using Finance defaults: Net Margin (Net Income / Revenue)",
    description="Finance defaults to net margin for profitability",
    tags=["finance", "margin"]
)


# Sales Role Tests (3 tests)

SALES_REVENUE_DEFAULTS = RoleBasedTest(
    id="sales_revenue_defaults",
    user_role="SALES",
    query="Show me revenue by quarter",
    default_interpretations={
        "revenue": "arr",  # Sales focuses on ARR
        "quarter": "calendar_quarter"  # Sales uses calendar
    },
    ui_shows="Using Sales defaults: ARR, Calendar Quarters",
    description="Sales team gets ARR (not recognized revenue) and calendar quarters",
    tags=["sales", "revenue", "temporal"]
)

SALES_ACTIVE_CUSTOMERS = RoleBasedTest(
    id="sales_active_customers",
    user_role="SALES",
    query="How many active customers do we have?",
    default_interpretations={
        "customer": "organization",  # Sales manages at org level
        "active": "has_active_subscription"  # Active = paying
    },
    ui_shows="Using Sales defaults: Organizations with Active Subscriptions",
    description="Sales defines customer as organization (not user) with active subscription",
    tags=["sales", "customer", "active"]
)

SALES_USING_FINANCE_METRIC = RoleBasedTest(
    id="sales_using_finance_metric",
    user_role="SALES",
    query="What's our net margin?",
    default_interpretations={},
    expected_warning=True,
    warning_message='"Net margin" is typically a Finance metric. Using Finance definition: Net Income / Revenue',
    warning_options=[
        "Use Finance definition (recommended)",
        "Cancel and rephrase"
    ],
    description="Sales user asking for Finance metric triggers cross-functional warning",
    tags=["sales", "cross_functional", "warning"]
)


# Product Role Tests (2 tests)

PRODUCT_ACTIVE_USERS = RoleBasedTest(
    id="product_active_users",
    user_role="PRODUCT",
    query="Show me active users",
    default_interpretations={
        "active": "recent_login_30d",  # Product cares about logins
        "users": "individual_users"  # Product tracks individuals
    },
    ui_shows="Using Product defaults: Users with Recent Login (30 days)",
    description="Product defines active as recent login, not subscription status",
    tags=["product", "active", "users"]
)

PRODUCT_FEATURE_ADOPTION = RoleBasedTest(
    id="product_feature_adoption",
    user_role="PRODUCT",
    query="Feature adoption rate",
    default_interpretations={
        "adoption": "feature_adoption",  # Feature-level
        "rate": "percent_users_using_feature"
    },
    ui_shows="Using Product defaults: Feature Adoption (% of users using feature)",
    description="Product defaults to feature-level adoption",
    tags=["product", "adoption"]
)


# Operations Role Tests (2 tests)

OPERATIONS_TICKET_VOLUME = RoleBasedTest(
    id="operations_ticket_volume",
    user_role="OPERATIONS",
    query="Show me ticket volume",
    default_interpretations={
        "ticket": "open_tickets",  # Ops cares about open
        "volume": "ticket_count"
    },
    ui_shows="Using Operations defaults: Open Tickets Count",
    description="Operations defaults to open tickets (not resolved)",
    tags=["operations", "tickets"]
)

OPERATIONS_RESPONSE_TIME = RoleBasedTest(
    id="operations_response_time",
    user_role="OPERATIONS",
    query="What's our average response time?",
    default_interpretations={
        "response_time": "first_response_time",  # First response is key SLA
    },
    ui_shows="Using Operations defaults: First Response Time",
    description="Operations measures first response time (SLA metric)",
    tags=["operations", "response_time"]
)


# All role-based tests
ROLE_TESTS = [
    # Finance (3)
    FINANCE_REVENUE_DEFAULTS,
    FINANCE_CUSTOMER_LTV,
    FINANCE_MARGIN,

    # Sales (3)
    SALES_REVENUE_DEFAULTS,
    SALES_ACTIVE_CUSTOMERS,
    SALES_USING_FINANCE_METRIC,

    # Product (2)
    PRODUCT_ACTIVE_USERS,
    PRODUCT_FEATURE_ADOPTION,

    # Operations (2)
    OPERATIONS_TICKET_VOLUME,
    OPERATIONS_RESPONSE_TIME,
]

# Statistics
ROLE_STATS = {
    "total": len(ROLE_TESTS),
    "by_role": {
        "FINANCE": 3,
        "SALES": 3,
        "PRODUCT": 2,
        "OPERATIONS": 2,
    },
    "cross_functional_warnings": 1,
}
