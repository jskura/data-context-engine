"""
Rich Glossary Terms (Continued) - Customer, Product, Temporal, Operations.

This is a continuation of glossary_terms.py containing the remaining terms.
"""

from .models import (
    GlossaryTerm,
    TermInterpretation,
    Domain,
    Department,
    AmbiguityLevel
)
from .glossary_terms import (
    REVENUE,
    COST,
    MARGIN,
    GROWTH,
    PROFIT,
    BURN,
    BOOKINGS,
    PAYMENT,
    CUSTOMER,
    ACTIVE,
)


# =============================================================================
# CUSTOMER TERMS (Continued)
# =============================================================================

CHURN = GlossaryTerm(
    id="term:churn",
    name="Churn",
    domain=Domain.CUSTOMER,
    definition="Loss of customers or revenue",
    synonyms=["attrition", "turnover", "cancellation", "loss"],
    abbreviations=[],
    jargon_mappings=["logo churn", "revenue churn"],
    level=1,
    ambiguity_level=AmbiguityLevel.HIGH,
    disambiguation_required=True,
    interpretations=[
        TermInterpretation(
            name="Logo Churn",
            definition="Percentage of customers lost",
            table="fct_churn",
            column="logo_churn_rate",
            calculation="churned_count / starting_count * 100",
            example_value="3.2%",
            typical_use_case="Customer retention tracking",
            department_preference=Department.SALES
        ),
        TermInterpretation(
            name="Revenue Churn (Gross)",
            definition="Percentage of MRR lost from churned customers",
            table="fct_revenue_churn",
            column="gross_revenue_churn",
            calculation="lost_mrr / starting_mrr * 100",
            example_value="4.5%",
            typical_use_case="Revenue impact measurement"
        ),
        TermInterpretation(
            name="Net Revenue Churn",
            definition="Revenue churn minus expansion revenue",
            table="fct_revenue_churn",
            column="net_revenue_churn",
            calculation="(lost_mrr - expansion_mrr) / starting_mrr * 100",
            example_value="-2.1% (negative is good)",
            typical_use_case="SaaS growth metric",
            department_preference=Department.FINANCE
        ),
        TermInterpretation(
            name="User Churn",
            definition="Percentage of users who stopped using product",
            table="fct_user_churn",
            column="user_churn_rate",
            calculation="churned_users / starting_users * 100",
            example_value="8.5%",
            typical_use_case="Product engagement",
            department_preference=Department.PRODUCT
        )
    ],
    role_defaults={
        "FINANCE": "Net Revenue Churn",
        "SALES": "Logo Churn",
        "PRODUCT": "User Churn",
        "OPERATIONS": "Revenue Churn (Gross)"
    },
    common_qualifiers=["monthly", "annual", "cohort-based"],
    created_at="2026-01-13",
    version="1.0"
)


RETENTION = GlossaryTerm(
    id="term:retention",
    name="Retention",
    domain=Domain.CUSTOMER,
    definition="Percentage of customers/revenue retained over time",
    synonyms=["retention rate", "stickiness"],
    abbreviations=["NDR"],
    jargon_mappings=["net dollar retention"],
    level=1,
    ambiguity_level=AmbiguityLevel.MEDIUM,
    disambiguation_required=True,
    interpretations=[
        TermInterpretation(
            name="Logo Retention",
            definition="Percentage of customers retained",
            table="fct_retention",
            column="logo_retention_rate",
            calculation="(starting_count - churned) / starting_count * 100",
            example_value="96.8%",
            typical_use_case="Customer retention"
        ),
        TermInterpretation(
            name="Gross Revenue Retention",
            definition="Revenue retained from existing customers (no expansion)",
            table="fct_retention",
            column="gross_revenue_retention",
            calculation="retained_mrr / starting_mrr * 100",
            example_value="95.5%",
            typical_use_case="Base retention tracking"
        ),
        TermInterpretation(
            name="Net Dollar Retention (NDR)",
            definition="Revenue retained plus expansion from existing customers",
            table="fct_retention",
            column="net_dollar_retention",
            calculation="(retained_mrr + expansion_mrr) / starting_mrr * 100",
            example_value="112%",
            typical_use_case="SaaS growth quality",
            department_preference=Department.FINANCE
        ),
        TermInterpretation(
            name="User Retention",
            definition="Percentage of users still active after period",
            table="fct_user_retention",
            column="user_retention_rate",
            calculation="active_users_end / active_users_start * 100",
            example_value="85%",
            typical_use_case="Product engagement",
            department_preference=Department.PRODUCT
        )
    ],
    role_defaults={
        "FINANCE": "Net Dollar Retention (NDR)",
        "SALES": "Logo Retention",
        "PRODUCT": "User Retention",
        "OPERATIONS": "Logo Retention"
    },
    common_time_periods=["monthly", "quarterly", "annual", "cohort"],
    created_at="2026-01-13",
    version="1.0"
)


LIFETIME_VALUE = GlossaryTerm(
    id="term:ltv",
    name="Lifetime Value",
    domain=Domain.CUSTOMER,
    definition="Total revenue expected from customer over their lifetime",
    synonyms=["customer lifetime value", "CLV"],
    abbreviations=["LTV", "CLV", "CLTV"],
    jargon_mappings=[],
    level=1,
    ambiguity_level=AmbiguityLevel.MEDIUM,
    disambiguation_required=True,
    interpretations=[
        TermInterpretation(
            name="Simple LTV",
            definition="Average revenue per customer * average lifespan",
            table="dim_customers",
            column="ltv_simple",
            calculation="arpu * (1 / churn_rate)",
            example_value="$18,500",
            typical_use_case="Quick estimation"
        ),
        TermInterpretation(
            name="Predicted LTV",
            definition="ML model predicted lifetime value",
            table="dim_customers",
            column="ltv_predicted",
            example_value="$22,300",
            typical_use_case="Advanced analytics, segmentation",
            department_preference=Department.PRODUCT
        ),
        TermInterpretation(
            name="Cohort LTV",
            definition="Actual LTV from cohort analysis",
            table="fct_cohort_analysis",
            column="ltv_actual",
            calculation="sum(cohort_revenue) / cohort_size",
            example_value="$19,800",
            typical_use_case="Accurate historical measurement",
            department_preference=Department.FINANCE
        )
    ],
    role_defaults={
        "FINANCE": "Cohort LTV",
        "SALES": "Simple LTV",
        "PRODUCT": "Predicted LTV",
        "OPERATIONS": "Simple LTV"
    },
    created_at="2026-01-13",
    version="1.0"
)


SEGMENT = GlossaryTerm(
    id="term:segment",
    name="Segment",
    domain=Domain.CUSTOMER,
    definition="Customer grouping category",
    synonyms=["category", "group", "cohort"],
    abbreviations=["SMB", "ENT"],
    jargon_mappings=[],
    level=1,
    ambiguity_level=AmbiguityLevel.MEDIUM,
    disambiguation_required=True,
    interpretations=[
        TermInterpretation(
            name="By Size (SMB/Enterprise)",
            definition="Segmentation by company size or revenue",
            table="dim_customers",
            column="size_segment",
            example_value="Enterprise",
            typical_use_case="Sales strategy, pricing",
            department_preference=Department.SALES
        ),
        TermInterpretation(
            name="By Industry",
            definition="Vertical industry classification",
            table="dim_customers",
            column="industry",
            example_value="Technology",
            typical_use_case="Market analysis"
        ),
        TermInterpretation(
            name="By Geography",
            definition="Geographic region grouping",
            table="dim_customers",
            column="region",
            example_value="North America",
            typical_use_case="Regional performance"
        ),
        TermInterpretation(
            name="By Value (High/Med/Low)",
            definition="Segmentation by MRR or LTV",
            table="dim_customers",
            column="value_segment",
            calculation="CASE WHEN mrr > 5000 THEN 'High'...",
            example_value="High Value",
            typical_use_case="Account prioritization",
            department_preference=Department.SALES
        )
    ],
    role_defaults={
        "FINANCE": "By Value (High/Med/Low)",
        "SALES": "By Size (SMB/Enterprise)",
        "PRODUCT": "By Size (SMB/Enterprise)",
        "OPERATIONS": "By Value (High/Med/Low)"
    },
    created_at="2026-01-13",
    version="1.0"
)


NEW_CUSTOMER = GlossaryTerm(
    id="term:new_customer",
    name="New Customer",
    domain=Domain.CUSTOMER,
    definition="Recently acquired customer",
    synonyms=["new account", "new subscriber"],
    abbreviations=[],
    jargon_mappings=[],
    level=2,
    ambiguity_level=AmbiguityLevel.MEDIUM,
    disambiguation_required=True,
    interpretations=[
        TermInterpretation(
            name="New This Period",
            definition="Customer acquired in specified time period",
            table="dim_customers",
            column="acquisition_date",
            calculation="WHERE acquisition_date BETWEEN period_start AND period_end",
            typical_use_case="Growth tracking",
            department_preference=Department.SALES
        ),
        TermInterpretation(
            name="First-time Purchaser",
            definition="Customer making first purchase ever",
            table="fct_orders",
            column="is_first_purchase",
            calculation="WHERE order_number = 1",
            typical_use_case="Conversion tracking"
        ),
        TermInterpretation(
            name="Reactivated",
            definition="Previously churned customer who returned",
            table="dim_customers",
            column="reactivation_date",
            typical_use_case="Win-back campaigns",
            department_preference=Department.SALES
        ),
        TermInterpretation(
            name="Expansion",
            definition="Existing customer expanding to new product/team",
            table="fct_expansion",
            column="expansion_date",
            typical_use_case="Land and expand strategy"
        )
    ],
    role_defaults={
        "FINANCE": "New This Period",
        "SALES": "New This Period",
        "PRODUCT": "First-time Purchaser",
        "OPERATIONS": "New This Period"
    },
    created_at="2026-01-13",
    version="1.0"
)


# =============================================================================
# PRODUCT TERMS (5 terms)
# =============================================================================

PRODUCT = GlossaryTerm(
    id="term:product",
    name="Product",
    domain=Domain.PRODUCT,
    definition="Goods or services sold to customers",
    synonyms=["offering", "service", "SKU"],
    abbreviations=[],
    jargon_mappings=[],
    level=1,
    ambiguity_level=AmbiguityLevel.HIGH,
    disambiguation_required=True,
    interpretations=[
        TermInterpretation(
            name="SKU (Product)",
            definition="Individual sellable item",
            table="dim_products",
            column="product_id",
            example_value="5,200 SKUs",
            typical_use_case="Inventory, catalog management"
        ),
        TermInterpretation(
            name="Product Line",
            definition="Family of related products",
            table="dim_product_lines",
            column="product_line_id",
            example_value="24 product lines",
            typical_use_case="Strategic planning",
            department_preference=Department.PRODUCT
        ),
        TermInterpretation(
            name="Plan/Tier",
            definition="Subscription pricing tier",
            table="dim_plans",
            column="plan_id",
            example_value="5 plans (Free, Basic, Pro, Enterprise, Custom)",
            typical_use_case="SaaS pricing, packaging",
            department_preference=Department.SALES
        ),
        TermInterpretation(
            name="Feature",
            definition="Specific capability within product",
            table="dim_features",
            column="feature_id",
            example_value="180 features",
            typical_use_case="Feature adoption tracking",
            department_preference=Department.PRODUCT
        ),
        TermInterpretation(
            name="Module/Add-on",
            definition="Optional component",
            table="dim_modules",
            column="module_id",
            example_value="12 modules",
            typical_use_case="Upsell opportunities"
        )
    ],
    role_defaults={
        "FINANCE": "Plan/Tier",
        "SALES": "Plan/Tier",
        "PRODUCT": "Product Line",
        "OPERATIONS": "Plan/Tier"
    },
    common_aggregations=["count", "count distinct"],
    cross_domain_relationships=[
        {"to_domain": "CUSTOMER", "type": "USED_BY", "metric": "users"},
        {"to_domain": "FINANCE", "type": "GENERATES", "metric": "revenue"}
    ],
    created_at="2026-01-13",
    version="1.0"
)


USAGE = GlossaryTerm(
    id="term:usage",
    name="Usage",
    domain=Domain.PRODUCT,
    definition="How customers interact with product",
    synonyms=["activity", "engagement", "consumption"],
    abbreviations=["DAU", "MAU", "WAU"],
    jargon_mappings=[],
    level=1,
    ambiguity_level=AmbiguityLevel.HIGH,
    disambiguation_required=True,
    interpretations=[
        TermInterpretation(
            name="API Calls",
            definition="Number of API requests made",
            table="fct_api_usage",
            column="api_call_count",
            example_value="1.2M calls/day",
            typical_use_case="Technical usage, rate limits",
            department_preference=Department.PRODUCT
        ),
        TermInterpretation(
            name="Feature Usage",
            definition="Specific feature interaction count",
            table="fct_feature_usage",
            column="feature_touch_count",
            example_value="850K touches/week",
            typical_use_case="Feature adoption",
            department_preference=Department.PRODUCT
        ),
        TermInterpretation(
            name="Session Count",
            definition="Number of user sessions",
            table="fct_sessions",
            column="session_count",
            example_value="45K sessions/day",
            typical_use_case="Engagement measurement"
        ),
        TermInterpretation(
            name="Storage",
            definition="Data volume stored",
            table="fct_storage_usage",
            column="storage_gb",
            example_value="12.5 TB",
            typical_use_case="Capacity planning, billing"
        ),
        TermInterpretation(
            name="Seat Utilization",
            definition="Active users out of licensed seats",
            table="fct_seat_usage",
            column="seats_used",
            calculation="active_users / total_seats * 100",
            example_value="85%",
            typical_use_case="License optimization"
        )
    ],
    role_defaults={
        "FINANCE": "Seat Utilization",
        "SALES": "Session Count",
        "PRODUCT": "Feature Usage",
        "OPERATIONS": "API Calls"
    },
    common_time_periods=["daily", "weekly", "monthly"],
    created_at="2026-01-13",
    version="1.0"
)


ADOPTION = GlossaryTerm(
    id="term:adoption",
    name="Adoption",
    domain=Domain.PRODUCT,
    definition="Rate at which users start using product/feature",
    synonyms=["uptake", "activation"],
    abbreviations=[],
    jargon_mappings=[],
    level=1,
    ambiguity_level=AmbiguityLevel.MEDIUM,
    disambiguation_required=True,
    interpretations=[
        TermInterpretation(
            name="Feature Adoption",
            definition="Percentage of users who have used a feature",
            table="fct_feature_adoption",
            column="adoption_rate",
            calculation="users_who_used_feature / total_users * 100",
            example_value="42%",
            typical_use_case="Feature success measurement",
            department_preference=Department.PRODUCT
        ),
        TermInterpretation(
            name="Product Adoption",
            definition="Progression through onboarding/activation",
            table="fct_adoption_funnel",
            column="activation_rate",
            calculation="activated_users / signup_users * 100",
            example_value="68%",
            typical_use_case="Onboarding optimization",
            department_preference=Department.PRODUCT
        ),
        TermInterpretation(
            name="Plan Adoption",
            definition="Distribution of customers across pricing tiers",
            table="dim_customers",
            column="plan_tier",
            example_value="45% on Pro, 30% Enterprise",
            typical_use_case="Pricing strategy"
        )
    ],
    role_defaults={
        "FINANCE": "Plan Adoption",
        "SALES": "Product Adoption",
        "PRODUCT": "Feature Adoption",
        "OPERATIONS": "Feature Adoption"
    },
    created_at="2026-01-13",
    version="1.0"
)


ENGAGEMENT = GlossaryTerm(
    id="term:engagement",
    name="Engagement",
    domain=Domain.PRODUCT,
    definition="Level of user interaction with product",
    synonyms=["activity", "usage intensity"],
    abbreviations=["DAU/MAU"],
    jargon_mappings=["stickiness"],
    level=1,
    ambiguity_level=AmbiguityLevel.MEDIUM,
    disambiguation_required=True,
    interpretations=[
        TermInterpretation(
            name="Login Frequency",
            definition="How often user logs in",
            table="fct_user_activity",
            column="login_days_per_month",
            example_value="18 days/month",
            typical_use_case="Engagement baseline",
            department_preference=Department.PRODUCT
        ),
        TermInterpretation(
            name="Feature Touches",
            definition="Number of features user interacts with",
            table="fct_user_activity",
            column="features_touched",
            example_value="12 features",
            typical_use_case="Depth of engagement"
        ),
        TermInterpretation(
            name="Time Spent",
            definition="Total time in product",
            table="fct_sessions",
            column="total_session_minutes",
            example_value="240 minutes/week",
            typical_use_case="Engagement intensity"
        ),
        TermInterpretation(
            name="Actions Per Session",
            definition="Activity level within sessions",
            table="fct_sessions",
            column="actions_per_session",
            calculation="total_actions / session_count",
            example_value="28 actions",
            typical_use_case="Quality of sessions",
            department_preference=Department.PRODUCT
        )
    ],
    role_defaults={
        "FINANCE": "Login Frequency",
        "SALES": "Time Spent",
        "PRODUCT": "Actions Per Session",
        "OPERATIONS": "Login Frequency"
    },
    created_at="2026-01-13",
    version="1.0"
)


CONVERSION = GlossaryTerm(
    id="term:conversion",
    name="Conversion",
    domain=Domain.PRODUCT,
    definition="User moving from one state to another",
    synonyms=["conversion rate", "upgrade"],
    abbreviations=[],
    jargon_mappings=[],
    level=1,
    ambiguity_level=AmbiguityLevel.MEDIUM,
    disambiguation_required=True,
    interpretations=[
        TermInterpretation(
            name="Free to Paid",
            definition="Users converting from free to paid plan",
            table="fct_conversions",
            column="free_to_paid_rate",
            calculation="paid_conversions / free_users * 100",
            example_value="12%",
            typical_use_case="Freemium model success",
            department_preference=Department.SALES
        ),
        TermInterpretation(
            name="Trial to Paid",
            definition="Trial users converting to subscription",
            table="fct_conversions",
            column="trial_to_paid_rate",
            calculation="paid_conversions / trial_starts * 100",
            example_value="28%",
            typical_use_case="Trial effectiveness",
            department_preference=Department.SALES
        ),
        TermInterpretation(
            name="Tier Upgrade",
            definition="Users upgrading to higher pricing tier",
            table="fct_conversions",
            column="upgrade_rate",
            calculation="upgrades / eligible_users * 100",
            example_value="8%",
            typical_use_case="Expansion revenue",
            department_preference=Department.SALES
        )
    ],
    role_defaults={
        "FINANCE": "Trial to Paid",
        "SALES": "Free to Paid",
        "PRODUCT": "Trial to Paid",
        "OPERATIONS": "Trial to Paid"
    },
    created_at="2026-01-13",
    version="1.0"
)


# =============================================================================
# TEMPORAL TERMS (5 terms)
# =============================================================================

QUARTER = GlossaryTerm(
    id="term:quarter",
    name="Quarter",
    domain=Domain.TEMPORAL,
    definition="Three-month period",
    synonyms=["Q1", "Q2", "Q3", "Q4"],
    abbreviations=["Q"],
    jargon_mappings=[],
    level=1,
    ambiguity_level=AmbiguityLevel.HIGH,
    disambiguation_required=True,
    interpretations=[
        TermInterpretation(
            name="Calendar Quarter",
            definition="Standard calendar quarters (Jan-Mar, Apr-Jun, etc.)",
            table="dim_dates",
            column="calendar_quarter",
            calculation="DATE_TRUNC(date, QUARTER)",
            example_value="2026-Q1",
            typical_use_case="Standard reporting"
        ),
        TermInterpretation(
            name="Fiscal Quarter",
            definition="Company-specific fiscal quarters",
            table="dim_dates",
            column="fiscal_quarter",
            example_value="FY26-Q1 (Oct-Dec)",
            typical_use_case="Financial reporting",
            department_preference=Department.FINANCE
        ),
        TermInterpretation(
            name="Trailing Quarter (90 days)",
            definition="Last 90 days rolling window",
            table="dim_dates",
            column="date",
            calculation="DATE_SUB(TODAY, 90)",
            example_value="Last 90 days",
            typical_use_case="Trend analysis"
        ),
        TermInterpretation(
            name="Same Quarter Last Year",
            definition="Year-over-year comparison",
            table="dim_dates",
            column="calendar_quarter",
            calculation="DATE_SUB(quarter_start, INTERVAL 1 YEAR)",
            example_value="2025-Q1",
            typical_use_case="YoY growth"
        )
    ],
    role_defaults={
        "FINANCE": "Fiscal Quarter",
        "SALES": "Calendar Quarter",
        "PRODUCT": "Trailing Quarter (90 days)",
        "OPERATIONS": "Calendar Quarter"
    },
    common_qualifiers=["current", "last", "this", "next"],
    created_at="2026-01-13",
    version="1.0"
)


MONTH = GlossaryTerm(
    id="term:month",
    name="Month",
    domain=Domain.TEMPORAL,
    definition="Monthly time period",
    synonyms=["monthly"],
    abbreviations=["Mo", "MTD"],
    jargon_mappings=[],
    level=1,
    ambiguity_level=AmbiguityLevel.MEDIUM,
    disambiguation_required=True,
    interpretations=[
        TermInterpretation(
            name="Previous Calendar Month",
            definition="Most recently completed month",
            table="dim_dates",
            column="month",
            calculation="DATE_TRUNC(DATE_SUB(TODAY, 1 MONTH), MONTH)",
            example_value="December 2025",
            typical_use_case="Monthly reporting",
            department_preference=Department.FINANCE
        ),
        TermInterpretation(
            name="Last 30 Days",
            definition="Rolling 30-day window",
            table="dim_dates",
            column="date",
            calculation="DATE_SUB(TODAY, 30)",
            example_value="Last 30 days",
            typical_use_case="Trend analysis",
            department_preference=Department.PRODUCT
        ),
        TermInterpretation(
            name="Month-to-Date",
            definition="Current month from start to today",
            table="dim_dates",
            column="date",
            calculation="DATE_TRUNC(TODAY, MONTH)",
            example_value="Jan 1-13, 2026",
            typical_use_case="Current period tracking"
        ),
        TermInterpretation(
            name="Closed Month",
            definition="Most recent finalized/reconciled month",
            table="dim_dates",
            column="closed_month",
            example_value="November 2025",
            typical_use_case="Financial close",
            department_preference=Department.FINANCE
        )
    ],
    role_defaults={
        "FINANCE": "Previous Calendar Month",
        "SALES": "Last 30 Days",
        "PRODUCT": "Last 30 Days",
        "OPERATIONS": "Previous Calendar Month"
    },
    common_qualifiers=["this", "last", "previous", "current"],
    created_at="2026-01-13",
    version="1.0"
)


YEAR = GlossaryTerm(
    id="term:year",
    name="Year",
    domain=Domain.TEMPORAL,
    definition="Yearly time period",
    synonyms=["annual", "yearly"],
    abbreviations=["YoY", "YTD", "FY"],
    jargon_mappings=[],
    level=1,
    ambiguity_level=AmbiguityLevel.MEDIUM,
    disambiguation_required=True,
    interpretations=[
        TermInterpretation(
            name="Calendar Year",
            definition="January to December",
            table="dim_dates",
            column="calendar_year",
            example_value="2026",
            typical_use_case="Standard reporting"
        ),
        TermInterpretation(
            name="Fiscal Year",
            definition="Company's 12-month financial period",
            table="dim_dates",
            column="fiscal_year",
            example_value="FY26 (Oct 2025 - Sep 2026)",
            typical_use_case="Financial reporting",
            department_preference=Department.FINANCE
        ),
        TermInterpretation(
            name="Trailing 12 Months",
            definition="Rolling 12-month window",
            table="dim_dates",
            column="date",
            calculation="DATE_SUB(TODAY, 365)",
            example_value="Last 12 months",
            typical_use_case="TTM metrics"
        ),
        TermInterpretation(
            name="Year-over-Year",
            definition="Comparison to same period last year",
            table="dim_dates",
            column="calendar_year",
            calculation="DATE_SUB(date, INTERVAL 1 YEAR)",
            example_value="2025 vs 2026",
            typical_use_case="Growth analysis"
        )
    ],
    role_defaults={
        "FINANCE": "Fiscal Year",
        "SALES": "Calendar Year",
        "PRODUCT": "Trailing 12 Months",
        "OPERATIONS": "Calendar Year"
    },
    created_at="2026-01-13",
    version="1.0"
)


LAST = GlossaryTerm(
    id="term:last",
    name="Last",
    domain=Domain.TEMPORAL,
    definition="Most recent time period",
    synonyms=["previous", "prior"],
    abbreviations=[],
    jargon_mappings=[],
    level=2,
    ambiguity_level=AmbiguityLevel.MEDIUM,
    disambiguation_required=True,
    interpretations=[
        TermInterpretation(
            name="Most Recent Complete Period",
            definition="Last fully completed time period",
            table="dim_dates",
            column="period_end",
            example_value="Last complete month: December 2025",
            typical_use_case="Standard reporting",
            department_preference=Department.FINANCE
        ),
        TermInterpretation(
            name="Previous Period",
            definition="Period immediately before current",
            table="dim_dates",
            column="date",
            example_value="If current is Q1 2026, previous is Q4 2025",
            typical_use_case="Sequential comparison"
        ),
        TermInterpretation(
            name="Trailing N Days",
            definition="Last N days from today",
            table="dim_dates",
            column="date",
            calculation="DATE_SUB(TODAY, N)",
            example_value="Last 7 days, last 30 days",
            typical_use_case="Recent trends",
            department_preference=Department.PRODUCT
        )
    ],
    role_defaults={
        "FINANCE": "Most Recent Complete Period",
        "SALES": "Trailing N Days",
        "PRODUCT": "Trailing N Days",
        "OPERATIONS": "Most Recent Complete Period"
    },
    created_at="2026-01-13",
    version="1.0"
)


CURRENT = GlossaryTerm(
    id="term:current",
    name="Current",
    domain=Domain.TEMPORAL,
    definition="Present time period",
    synonyms=["this", "present"],
    abbreviations=["MTD", "QTD", "YTD"],
    jargon_mappings=[],
    level=2,
    ambiguity_level=AmbiguityLevel.MEDIUM,
    disambiguation_required=True,
    interpretations=[
        TermInterpretation(
            name="Current Complete Period",
            definition="Fully elapsed current period",
            table="dim_dates",
            column="current_period",
            example_value="Current quarter (if complete)",
            typical_use_case="Period comparison"
        ),
        TermInterpretation(
            name="Period-to-Date",
            definition="From period start to today",
            table="dim_dates",
            column="date",
            calculation="BETWEEN period_start AND TODAY",
            example_value="January 1-13, 2026",
            typical_use_case="In-progress tracking",
            department_preference=Department.FINANCE
        ),
        TermInterpretation(
            name="Rolling Window",
            definition="Most recent N days/weeks/months",
            table="dim_dates",
            column="date",
            calculation="DATE_SUB(TODAY, interval)",
            example_value="Last 7 days, last 30 days",
            typical_use_case="Recent performance",
            department_preference=Department.PRODUCT
        )
    ],
    role_defaults={
        "FINANCE": "Period-to-Date",
        "SALES": "Rolling Window",
        "PRODUCT": "Rolling Window",
        "OPERATIONS": "Period-to-Date"
    },
    created_at="2026-01-13",
    version="1.0"
)


# =============================================================================
# OPERATIONAL TERMS (5 terms)
# =============================================================================

TICKET = GlossaryTerm(
    id="term:ticket",
    name="Ticket",
    domain=Domain.OPERATIONS,
    definition="Customer support request",
    synonyms=["case", "request", "issue"],
    abbreviations=[],
    jargon_mappings=[],
    level=1,
    ambiguity_level=AmbiguityLevel.MEDIUM,
    disambiguation_required=True,
    interpretations=[
        TermInterpretation(
            name="All Tickets",
            definition="Total ticket count",
            table="fct_tickets",
            column="ticket_id",
            calculation="count(ticket_id)",
            example_value="15,200 tickets",
            typical_use_case="Volume tracking"
        ),
        TermInterpretation(
            name="Open Tickets",
            definition="Tickets not yet resolved",
            table="fct_tickets",
            column="status",
            calculation="WHERE status IN ('open', 'pending', 'in_progress')",
            example_value="850 open tickets",
            typical_use_case="Backlog management",
            department_preference=Department.OPERATIONS
        ),
        TermInterpretation(
            name="Resolved Tickets",
            definition="Successfully closed tickets",
            table="fct_tickets",
            column="status",
            calculation="WHERE status = 'resolved'",
            example_value="14,100 resolved",
            typical_use_case="Resolution tracking"
        ),
        TermInterpretation(
            name="High Priority Tickets",
            definition="Tickets marked urgent/high priority",
            table="fct_tickets",
            column="priority",
            calculation="WHERE priority IN ('urgent', 'high')",
            example_value="320 high priority",
            typical_use_case="Escalation management",
            department_preference=Department.OPERATIONS
        )
    ],
    role_defaults={
        "FINANCE": "All Tickets",
        "SALES": "Open Tickets",
        "PRODUCT": "All Tickets",
        "OPERATIONS": "Open Tickets"
    },
    common_qualifiers=["open", "closed", "urgent", "pending"],
    created_at="2026-01-13",
    version="1.0"
)


RESPONSE_TIME = GlossaryTerm(
    id="term:response_time",
    name="Response Time",
    domain=Domain.OPERATIONS,
    definition="Time taken to respond to support request",
    synonyms=["response duration", "time to respond"],
    abbreviations=["TTR", "FRT"],
    jargon_mappings=["first response time"],
    level=1,
    ambiguity_level=AmbiguityLevel.MEDIUM,
    disambiguation_required=True,
    interpretations=[
        TermInterpretation(
            name="First Response Time",
            definition="Time from ticket creation to first agent response",
            table="fct_tickets",
            column="first_response_minutes",
            calculation="first_response_timestamp - created_timestamp",
            example_value="45 minutes",
            typical_use_case="SLA tracking",
            department_preference=Department.OPERATIONS
        ),
        TermInterpretation(
            name="Average Response Time",
            definition="Average time for all responses on ticket",
            table="fct_tickets",
            column="avg_response_minutes",
            calculation="avg(response_timestamp - prior_message_timestamp)",
            example_value="120 minutes",
            typical_use_case="Overall responsiveness"
        ),
        TermInterpretation(
            name="Time to Resolution",
            definition="Total time from creation to resolution",
            table="fct_tickets",
            column="resolution_hours",
            calculation="resolved_timestamp - created_timestamp",
            example_value="18 hours",
            typical_use_case="End-to-end efficiency",
            department_preference=Department.OPERATIONS
        )
    ],
    role_defaults={
        "FINANCE": "Time to Resolution",
        "SALES": "First Response Time",
        "PRODUCT": "Time to Resolution",
        "OPERATIONS": "First Response Time"
    },
    common_qualifiers=["first", "average", "median"],
    common_aggregations=["average", "median", "p95"],
    created_at="2026-01-13",
    version="1.0"
)


SATISFACTION = GlossaryTerm(
    id="term:satisfaction",
    name="Satisfaction",
    domain=Domain.OPERATIONS,
    definition="Customer satisfaction measurement",
    synonyms=["happiness", "satisfaction score"],
    abbreviations=["CSAT", "NPS", "CES"],
    jargon_mappings=[],
    level=1,
    ambiguity_level=AmbiguityLevel.MEDIUM,
    disambiguation_required=True,
    interpretations=[
        TermInterpretation(
            name="CSAT Score",
            definition="Customer Satisfaction Score (1-5 or 1-10 scale)",
            table="fct_csat",
            column="csat_score",
            calculation="avg(satisfaction_rating)",
            example_value="4.3/5",
            typical_use_case="Support quality measurement",
            department_preference=Department.OPERATIONS
        ),
        TermInterpretation(
            name="Net Promoter Score (NPS)",
            definition="Likelihood to recommend (-100 to +100)",
            table="fct_nps",
            column="nps_score",
            calculation="% promoters - % detractors",
            example_value="52",
            typical_use_case="Overall customer loyalty"
        ),
        TermInterpretation(
            name="Customer Effort Score (CES)",
            definition="Ease of getting issue resolved (1-7 scale)",
            table="fct_ces",
            column="ces_score",
            calculation="avg(effort_rating)",
            example_value="2.1/7 (lower is better)",
            typical_use_case="Process improvement"
        )
    ],
    role_defaults={
        "FINANCE": "Net Promoter Score (NPS)",
        "SALES": "Net Promoter Score (NPS)",
        "PRODUCT": "Customer Effort Score (CES)",
        "OPERATIONS": "CSAT Score"
    },
    common_time_periods=["monthly", "quarterly"],
    created_at="2026-01-13",
    version="1.0"
)


VOLUME = GlossaryTerm(
    id="term:volume",
    name="Volume",
    domain=Domain.OPERATIONS,
    definition="Quantity or amount",
    synonyms=["count", "quantity", "amount"],
    abbreviations=[],
    jargon_mappings=[],
    level=1,
    ambiguity_level=AmbiguityLevel.MEDIUM,
    disambiguation_required=True,
    interpretations=[
        TermInterpretation(
            name="Ticket Volume",
            definition="Number of support tickets",
            table="fct_tickets",
            column="ticket_count",
            calculation="count(ticket_id)",
            example_value="15,200 tickets",
            typical_use_case="Workload planning",
            department_preference=Department.OPERATIONS
        ),
        TermInterpretation(
            name="User Volume",
            definition="Number of users",
            table="dim_users",
            column="user_count",
            calculation="count(user_id)",
            example_value="54,000 users",
            typical_use_case="Scale tracking"
        ),
        TermInterpretation(
            name="Transaction Volume",
            definition="Number of transactions/orders",
            table="fct_orders",
            column="order_count",
            calculation="count(order_id)",
            example_value="8,900 orders",
            typical_use_case="Business activity"
        )
    ],
    role_defaults={
        "FINANCE": "Transaction Volume",
        "SALES": "Transaction Volume",
        "PRODUCT": "User Volume",
        "OPERATIONS": "Ticket Volume"
    },
    created_at="2026-01-13",
    version="1.0"
)


TREND = GlossaryTerm(
    id="term:trend",
    name="Trend",
    domain=Domain.OPERATIONS,
    definition="Pattern of change over time",
    synonyms=["pattern", "trajectory", "direction"],
    abbreviations=["YoY", "MoM", "QoQ"],
    jargon_mappings=[],
    level=1,
    ambiguity_level=AmbiguityLevel.MEDIUM,
    disambiguation_required=True,
    interpretations=[
        TermInterpretation(
            name="Linear Trend",
            definition="Simple line of best fit over time",
            table="analytics",
            column="trend_line",
            calculation="linear_regression(metric, time)",
            typical_use_case="Simple forecasting"
        ),
        TermInterpretation(
            name="Moving Average",
            definition="Smoothed average over rolling window",
            table="analytics",
            column="moving_avg",
            calculation="avg(metric) OVER (ORDER BY date ROWS 7 PRECEDING)",
            example_value="7-day moving average",
            typical_use_case="Noise reduction"
        ),
        TermInterpretation(
            name="Year-over-Year",
            definition="Comparison to same period last year",
            table="analytics",
            column="yoy_change",
            calculation="(current - prior_year) / prior_year * 100",
            example_value="+23% YoY",
            typical_use_case="Annual growth",
            department_preference=Department.FINANCE
        ),
        TermInterpretation(
            name="Period-over-Period",
            definition="Sequential period comparison",
            table="analytics",
            column="pop_change",
            calculation="(current - prior_period) / prior_period * 100",
            example_value="+5% MoM",
            typical_use_case="Sequential growth"
        )
    ],
    role_defaults={
        "FINANCE": "Year-over-Year",
        "SALES": "Moving Average",
        "PRODUCT": "Moving Average",
        "OPERATIONS": "Period-over-Period"
    },
    created_at="2026-01-13",
    version="1.0"
)


# Export all terms as a dictionary
ALL_TERMS = {
    # Financial
    "revenue": REVENUE,
    "cost": COST,
    "margin": MARGIN,
    "growth": GROWTH,
    "profit": PROFIT,
    "burn": BURN,
    "bookings": BOOKINGS,
    "payment": PAYMENT,

    # Customer
    "customer": CUSTOMER,
    "active": ACTIVE,
    "churn": CHURN,
    "retention": RETENTION,
    "ltv": LIFETIME_VALUE,
    "lifetime_value": LIFETIME_VALUE,
    "segment": SEGMENT,
    "new_customer": NEW_CUSTOMER,

    # Product
    "product": PRODUCT,
    "usage": USAGE,
    "adoption": ADOPTION,
    "engagement": ENGAGEMENT,
    "conversion": CONVERSION,

    # Temporal
    "quarter": QUARTER,
    "month": MONTH,
    "year": YEAR,
    "last": LAST,
    "current": CURRENT,

    # Operations
    "ticket": TICKET,
    "response_time": RESPONSE_TIME,
    "satisfaction": SATISFACTION,
    "volume": VOLUME,
    "trend": TREND,
}


def get_term(term_id_or_name: str) -> GlossaryTerm:
    """Get a glossary term by ID or name."""
    return ALL_TERMS.get(term_id_or_name.lower())


def get_ambiguous_terms() -> list[GlossaryTerm]:
    """Get all terms that require disambiguation."""
    return [term for term in ALL_TERMS.values() if term.disambiguation_required]


def get_terms_by_domain(domain: Domain) -> list[GlossaryTerm]:
    """Get all terms in a specific domain."""
    return [term for term in ALL_TERMS.values() if term.domain == domain]


def get_high_ambiguity_terms() -> list[GlossaryTerm]:
    """Get all terms with high ambiguity level."""
    return [term for term in ALL_TERMS.values() if term.ambiguity_level == AmbiguityLevel.HIGH]


def get_terms_requiring_disambiguation() -> list[GlossaryTerm]:
    """Get all terms that require disambiguation (same as get_ambiguous_terms)."""
    return get_ambiguous_terms()
