"""
Disambiguation Test Scenarios (20 tests)

Tests for ambiguous term disambiguation requiring user clarification.
"""

from tests.fixtures.test_scenarios.models import (
    DisambiguationScenario,
    ExpectedBehavior,
    QueryContext,
)


# Financial Term Disambiguation (5 tests)

REVENUE_NO_QUALIFIER = DisambiguationScenario(
    id="revenue_no_qualifier",
    query="What was our revenue last quarter?",
    ambiguous_terms=["revenue", "quarter"],
    expected_behavior=ExpectedBehavior.CLARIFY_BOTH,
    clarification_options=["Gross Revenue", "Net Revenue", "Recognized Revenue", "MRR", "ARR"],
    expected_clarifications=["revenue", "quarter"],
    description="Both 'revenue' and 'quarter' are ambiguous and need clarification",
    tags=["financial", "multi-term-ambiguity"]
)

REVENUE_WITH_QUALIFIER = DisambiguationScenario(
    id="revenue_with_qualifier",
    query="What was our gross revenue last quarter?",
    ambiguous_terms=["quarter"],  # "gross" resolves revenue
    expected_behavior=ExpectedBehavior.CLARIFY_QUARTER_ONLY,
    clarification_options=["Calendar Quarter", "Fiscal Quarter", "Trailing 90 Days"],
    expected_clarifications=["quarter"],
    description="'Gross' qualifier resolves revenue, but quarter still ambiguous",
    tags=["financial", "partial-resolution"]
)

COST_AMBIGUOUS = DisambiguationScenario(
    id="cost_ambiguous",
    query="Show me our cost breakdown",
    ambiguous_terms=["cost"],
    expected_behavior=ExpectedBehavior.CLARIFY,
    clarification_options=["COGS", "CAC", "Operating Expenses", "Fully Loaded Cost"],
    expected_clarifications=["cost"],
    description="'Cost' has multiple interpretations in different contexts",
    tags=["financial"]
)

MARGIN_ANALYSIS = DisambiguationScenario(
    id="margin_analysis",
    query="Calculate margin by product",
    ambiguous_terms=["margin", "product"],
    expected_behavior=ExpectedBehavior.CLARIFY_BOTH,
    clarification_options=["Gross Margin", "Net Margin", "Contribution Margin", "EBITDA Margin"],
    expected_clarifications=["margin", "product"],
    description="Both margin type and product level need clarification",
    tags=["financial", "product", "multi-term-ambiguity"]
)

PROFIT_METRIC = DisambiguationScenario(
    id="profit_metric",
    query="What's our profit this year?",
    ambiguous_terms=["profit", "year"],
    expected_behavior=ExpectedBehavior.CLARIFY_BOTH,
    clarification_options=["Gross Profit", "Operating Profit", "Net Income", "EBITDA"],
    expected_clarifications=["profit", "year"],
    description="Profit and year definition both need clarification",
    tags=["financial", "temporal"]
)


# Customer Term Disambiguation (5 tests)

CUSTOMER_COUNT = DisambiguationScenario(
    id="customer_count",
    query="How many customers do we have?",
    ambiguous_terms=["customer"],
    expected_behavior=ExpectedBehavior.CLARIFY,
    clarification_options=["Billing Accounts", "Organizations", "Active Users", "Active Subscribers"],
    expected_clarifications=["customer"],
    description="'Customer' can mean billing account, organization, or user",
    tags=["customer"]
)

ACTIVE_CUSTOMER = DisambiguationScenario(
    id="active_customer",
    query="Show me active customers",
    ambiguous_terms=["active", "customer"],
    expected_behavior=ExpectedBehavior.CLARIFY_BOTH,
    clarification_options=["Has Active Subscription", "Recent Login (30d)", "Recent Purchase (90d)"],
    expected_clarifications=["active", "customer"],
    description="Both 'active' definition and 'customer' type need clarification",
    tags=["customer", "multi-term-ambiguity"]
)

CHURN_RATE = DisambiguationScenario(
    id="churn_rate",
    query="What's our churn rate?",
    ambiguous_terms=["churn"],
    expected_behavior=ExpectedBehavior.CLARIFY,
    clarification_options=["Logo Churn", "Revenue Churn", "Net Revenue Churn", "User Churn"],
    expected_clarifications=["churn"],
    description="Churn can be measured by customer count or revenue",
    tags=["customer", "churn"]
)

RETENTION_METRIC = DisambiguationScenario(
    id="retention_metric",
    query="Show me our retention metrics",
    ambiguous_terms=["retention"],
    expected_behavior=ExpectedBehavior.CLARIFY,
    clarification_options=["Logo Retention", "Revenue Retention", "Net Dollar Retention", "User Retention"],
    expected_clarifications=["retention"],
    description="Multiple ways to measure retention (count vs revenue)",
    tags=["customer", "retention"]
)

NEW_CUSTOMER_DEFINITION = DisambiguationScenario(
    id="new_customer_definition",
    query="How many new customers did we get?",
    ambiguous_terms=["new_customer"],
    expected_behavior=ExpectedBehavior.CLARIFY,
    clarification_options=["New This Period", "First-time Purchaser", "Reactivated", "Expansion"],
    expected_clarifications=["new_customer"],
    description="'New' can mean truly new or reactivated",
    tags=["customer"]
)


# Product Term Disambiguation (3 tests)

PRODUCT_USAGE = DisambiguationScenario(
    id="product_usage",
    query="Show me product usage",
    ambiguous_terms=["product", "usage"],
    expected_behavior=ExpectedBehavior.CLARIFY_BOTH,
    clarification_options=["SKU", "Product Line", "Plan/Tier", "Feature"],
    expected_clarifications=["product", "usage"],
    description="Product level and usage type both ambiguous",
    tags=["product", "usage", "multi-term-ambiguity"]
)

ADOPTION_METRICS = DisambiguationScenario(
    id="adoption_metrics",
    query="What's our adoption rate?",
    ambiguous_terms=["adoption"],
    expected_behavior=ExpectedBehavior.CLARIFY,
    clarification_options=["Feature Adoption", "Product Adoption", "Plan Adoption"],
    expected_clarifications=["adoption"],
    description="Adoption of what - feature, product, or plan?",
    tags=["product", "adoption"]
)

ENGAGEMENT_SCORE = DisambiguationScenario(
    id="engagement_score",
    query="Calculate customer engagement",
    ambiguous_terms=["engagement"],
    expected_behavior=ExpectedBehavior.CLARIFY,
    clarification_options=["Login Frequency", "Feature Touches", "Time Spent", "Actions Per Session"],
    expected_clarifications=["engagement"],
    description="Multiple ways to measure engagement",
    tags=["product", "engagement"]
)


# Temporal Term Disambiguation (3 tests)

LAST_MONTH_AMBIGUOUS = DisambiguationScenario(
    id="last_month_ambiguous",
    query="Show revenue for last month",
    ambiguous_terms=["revenue", "last_month"],
    expected_behavior=ExpectedBehavior.CLARIFY_BOTH,
    clarification_options=["Previous Calendar Month", "Last 30 Days", "Month-to-Date"],
    expected_clarifications=["revenue", "last_month"],
    description="Both revenue type and time period need clarification",
    tags=["financial", "temporal", "multi-term-ambiguity"]
)

QUARTER_DEFINITION = DisambiguationScenario(
    id="quarter_definition",
    query="Q1 performance metrics",
    ambiguous_terms=["quarter"],
    expected_behavior=ExpectedBehavior.CLARIFY,
    clarification_options=["Calendar Q1 (Jan-Mar)", "Fiscal Q1 (Feb-Apr)", "Most Recent Q1"],
    expected_clarifications=["quarter"],
    description="Q1 could be calendar or fiscal quarter",
    tags=["temporal"]
)

CURRENT_PERIOD = DisambiguationScenario(
    id="current_period",
    query="Show current month revenue",
    ambiguous_terms=["current", "revenue"],
    expected_behavior=ExpectedBehavior.CLARIFY_BOTH,
    clarification_options=["Month-to-Date", "Complete Current Month", "Rolling 30 Days"],
    expected_clarifications=["current", "revenue"],
    description="'Current' can mean MTD or complete month",
    tags=["temporal", "financial"]
)


# Multi-Term Ambiguity (4 tests)

COMPLEX_MULTI_TERM = DisambiguationScenario(
    id="complex_multi_term",
    query="Compare customer churn vs revenue growth",
    ambiguous_terms=["customer", "churn", "revenue", "growth"],
    expected_behavior=ExpectedBehavior.BEST_GUESS_WITH_CONFIDENCE,
    confidence_thresholds={
        "customer": 0.55,
        "churn": 0.58,
        "revenue": 0.42,  # Below 60% threshold
        "growth": 0.65
    },
    expected_clarifications=["revenue"],  # Only this below threshold
    description="Multiple ambiguous terms - make best guess with confidence badges",
    tags=["multi-term-ambiguity", "best-guess"]
)

REVENUE_BY_SEGMENT = DisambiguationScenario(
    id="revenue_by_segment",
    query="Revenue by customer segment",
    ambiguous_terms=["revenue", "segment"],
    expected_behavior=ExpectedBehavior.CLARIFY_BOTH,
    clarification_options=["By Size (SMB/Enterprise)", "By Industry", "By Geography", "By Value"],
    expected_clarifications=["revenue", "segment"],
    description="Revenue type and segmentation method both ambiguous",
    tags=["financial", "customer", "multi-term-ambiguity"]
)

GROWTH_TREND = DisambiguationScenario(
    id="growth_trend",
    query="Show me our growth trend",
    ambiguous_terms=["growth", "trend"],
    expected_behavior=ExpectedBehavior.CLARIFY_BOTH,
    clarification_options=["Revenue Growth", "Customer Growth", "User Growth", "ARR Growth"],
    expected_clarifications=["growth", "trend"],
    description="Growth of what metric and what trend calculation?",
    tags=["financial", "temporal"]
)

LTV_CALCULATION = DisambiguationScenario(
    id="ltv_calculation",
    query="Calculate customer lifetime value",
    ambiguous_terms=["customer", "lifetime_value"],
    expected_behavior=ExpectedBehavior.CLARIFY_BOTH,
    clarification_options=["LTV (simple)", "Predicted LTV", "Cohort LTV"],
    expected_clarifications=["customer", "lifetime_value"],
    description="Customer definition and LTV calculation method both ambiguous",
    tags=["customer", "financial"]
)


# All disambiguation scenarios
DISAMBIGUATION_SCENARIOS = [
    # Financial (5)
    REVENUE_NO_QUALIFIER,
    REVENUE_WITH_QUALIFIER,
    COST_AMBIGUOUS,
    MARGIN_ANALYSIS,
    PROFIT_METRIC,

    # Customer (5)
    CUSTOMER_COUNT,
    ACTIVE_CUSTOMER,
    CHURN_RATE,
    RETENTION_METRIC,
    NEW_CUSTOMER_DEFINITION,

    # Product (3)
    PRODUCT_USAGE,
    ADOPTION_METRICS,
    ENGAGEMENT_SCORE,

    # Temporal (3)
    LAST_MONTH_AMBIGUOUS,
    QUARTER_DEFINITION,
    CURRENT_PERIOD,

    # Multi-term (4)
    COMPLEX_MULTI_TERM,
    REVENUE_BY_SEGMENT,
    GROWTH_TREND,
    LTV_CALCULATION,
]

# Statistics
DISAMBIGUATION_STATS = {
    "total": len(DISAMBIGUATION_SCENARIOS),
    "by_category": {
        "financial": 5,
        "customer": 5,
        "product": 3,
        "temporal": 3,
        "multi_term": 4,
    },
    "by_behavior": {
        "CLARIFY": 10,
        "CLARIFY_BOTH": 9,
        "BEST_GUESS_WITH_CONFIDENCE": 1,
    }
}
