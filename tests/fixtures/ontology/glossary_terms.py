"""
Rich Glossary Terms for NL2SQL Disambiguation Testing.

This module contains 30 ambiguous business terms with multiple interpretations,
organized across 5 domains: Finance, Customer, Product, Temporal, Operations.

Each term includes:
- Multiple interpretations (2-5 per term)
- Synonyms and abbreviations
- Role-based defaults
- Common qualifiers and usage patterns
"""

from datetime import datetime
from .models import (
    GlossaryTerm,
    TermInterpretation,
    Domain,
    Department,
    AmbiguityLevel
)


# =============================================================================
# FINANCIAL TERMS (8 terms)
# =============================================================================

REVENUE = GlossaryTerm(
    id="term:revenue",
    name="Revenue",
    domain=Domain.FINANCE,
    definition="Income generated from business activities",
    synonyms=["sales", "income", "earnings", "bookings", "billings"],
    abbreviations=[],
    jargon_mappings=["top line"],
    level=1,
    ambiguity_level=AmbiguityLevel.HIGH,
    disambiguation_required=True,
    interpretations=[
        TermInterpretation(
            name="Gross Revenue",
            definition="Total revenue before any deductions",
            table="fct_revenue",
            column="gross_amount",
            example_value="$1,250,000",
            typical_use_case="Sales reporting, top-line metrics",
            department_preference=Department.SALES
        ),
        TermInterpretation(
            name="Net Revenue",
            definition="Revenue after returns, discounts, and credits",
            table="fct_net_revenue",
            column="net_amount",
            calculation="gross_revenue - returns - discounts - credits",
            example_value="$1,180,000",
            typical_use_case="Financial reporting, accurate revenue picture"
        ),
        TermInterpretation(
            name="Recognized Revenue",
            definition="Revenue recognized per GAAP/IFRS accounting standards",
            table="fct_revenue_recognition",
            column="recognized_amount",
            example_value="$1,120,000",
            typical_use_case="Financial statements, compliance reporting",
            department_preference=Department.FINANCE
        ),
        TermInterpretation(
            name="Monthly Recurring Revenue (MRR)",
            definition="Predictable monthly subscription revenue",
            table="fct_mrr",
            column="mrr_amount",
            example_value="$85,000",
            typical_use_case="SaaS metrics, subscription tracking"
        ),
        TermInterpretation(
            name="Annual Recurring Revenue (ARR)",
            definition="Annualized recurring revenue (MRR * 12)",
            table="fct_arr",
            column="arr_value",
            calculation="mrr * 12",
            example_value="$1,020,000",
            typical_use_case="SaaS metrics, growth tracking",
            department_preference=Department.SALES
        )
    ],
    role_defaults={
        "FINANCE": "Recognized Revenue",
        "SALES": "Annual Recurring Revenue (ARR)",
        "PRODUCT": "Gross Revenue",
        "OPERATIONS": "Gross Revenue"
    },
    common_qualifiers=["gross", "net", "recurring", "recognized", "annual", "monthly"],
    common_time_periods=["monthly", "quarterly", "annual", "ytd"],
    common_aggregations=["sum", "average"],
    created_at="2026-01-13",
    version="1.0"
)


COST = GlossaryTerm(
    id="term:cost",
    name="Cost",
    domain=Domain.FINANCE,
    definition="Expenses incurred in business operations",
    synonyms=["expense", "spend", "expenditure", "outlay"],
    abbreviations=["COGS", "OPEX", "CAC"],
    jargon_mappings=[],
    level=1,
    ambiguity_level=AmbiguityLevel.HIGH,
    disambiguation_required=True,
    interpretations=[
        TermInterpretation(
            name="Cost of Goods Sold (COGS)",
            definition="Direct costs of producing goods/services sold",
            table="fct_revenue",
            column="cogs",
            example_value="$450,000",
            typical_use_case="Gross margin calculation",
            department_preference=Department.FINANCE
        ),
        TermInterpretation(
            name="Customer Acquisition Cost (CAC)",
            definition="Cost to acquire a new customer",
            table="fct_customer_acquisition",
            column="cac",
            calculation="total_marketing_sales_spend / new_customers",
            example_value="$1,200",
            typical_use_case="Marketing efficiency, unit economics",
            department_preference=Department.SALES
        ),
        TermInterpretation(
            name="Operating Expenses (OPEX)",
            definition="Ongoing costs to run the business",
            table="fct_opex",
            column="amount",
            example_value="$320,000",
            typical_use_case="Budget management, P&L",
            department_preference=Department.FINANCE
        ),
        TermInterpretation(
            name="Fully Loaded Cost",
            definition="Total cost including overhead allocation",
            table="fct_cost_allocation",
            column="fully_loaded",
            calculation="direct_cost + allocated_overhead",
            example_value="$595,000",
            typical_use_case="True profitability analysis",
            department_preference=Department.FINANCE
        )
    ],
    role_defaults={
        "FINANCE": "Fully Loaded Cost",
        "SALES": "Customer Acquisition Cost (CAC)",
        "PRODUCT": "Cost of Goods Sold (COGS)",
        "OPERATIONS": "Operating Expenses (OPEX)"
    },
    common_qualifiers=["direct", "indirect", "fixed", "variable", "allocated"],
    common_time_periods=["monthly", "quarterly", "annual"],
    common_aggregations=["sum", "average"],
    created_at="2026-01-13",
    version="1.0"
)


MARGIN = GlossaryTerm(
    id="term:margin",
    name="Margin",
    domain=Domain.FINANCE,
    definition="Profitability ratio expressed as percentage",
    synonyms=["profit margin", "markup"],
    abbreviations=[],
    jargon_mappings=[],
    level=1,
    ambiguity_level=AmbiguityLevel.HIGH,
    disambiguation_required=True,
    interpretations=[
        TermInterpretation(
            name="Gross Margin",
            definition="Revenue minus COGS as percentage",
            table="fct_revenue",
            column="gross_margin_pct",
            calculation="(gross_revenue - cogs) / gross_revenue * 100",
            example_value="64%",
            typical_use_case="Product profitability",
            department_preference=Department.FINANCE
        ),
        TermInterpretation(
            name="Net Margin",
            definition="Net income as percentage of revenue",
            table="fct_revenue",
            column="net_margin_pct",
            calculation="net_income / revenue * 100",
            example_value="18%",
            typical_use_case="Overall profitability",
            department_preference=Department.FINANCE
        ),
        TermInterpretation(
            name="Contribution Margin",
            definition="Revenue minus variable costs per unit",
            table="fct_revenue",
            column="contribution_margin_pct",
            calculation="(price - variable_cost) / price * 100",
            example_value="72%",
            typical_use_case="Pricing decisions, break-even analysis"
        ),
        TermInterpretation(
            name="EBITDA Margin",
            definition="Operating profitability before interest, tax, depreciation, amortization",
            table="fct_revenue",
            column="ebitda_margin_pct",
            calculation="ebitda / revenue * 100",
            example_value="22%",
            typical_use_case="Operational efficiency comparison",
            department_preference=Department.FINANCE
        )
    ],
    role_defaults={
        "FINANCE": "Net Margin",
        "SALES": "Gross Margin",
        "PRODUCT": "Contribution Margin",
        "OPERATIONS": "EBITDA Margin"
    },
    common_qualifiers=["gross", "net", "operating", "contribution"],
    created_at="2026-01-13",
    version="1.0"
)


GROWTH = GlossaryTerm(
    id="term:growth",
    name="Growth",
    domain=Domain.FINANCE,
    definition="Increase in a metric over time",
    synonyms=["increase", "expansion", "gain", "rise"],
    abbreviations=["CAGR", "YoY", "QoQ", "MoM"],
    jargon_mappings=[],
    level=1,
    ambiguity_level=AmbiguityLevel.MEDIUM,
    disambiguation_required=True,
    interpretations=[
        TermInterpretation(
            name="Revenue Growth",
            definition="Percentage increase in revenue",
            table="fct_revenue",
            column="revenue_growth_pct",
            calculation="(current_revenue - prior_revenue) / prior_revenue * 100",
            example_value="23%",
            typical_use_case="Financial performance tracking",
            department_preference=Department.FINANCE
        ),
        TermInterpretation(
            name="Customer Growth",
            definition="Increase in customer count",
            table="dim_customers",
            column="customer_count",
            calculation="new_customers - churned_customers",
            example_value="120 customers",
            typical_use_case="Customer acquisition tracking",
            department_preference=Department.SALES
        ),
        TermInterpretation(
            name="User Growth",
            definition="Increase in active users",
            table="dim_users",
            column="user_count",
            calculation="new_users - churned_users",
            example_value="540 users",
            typical_use_case="Product adoption, engagement",
            department_preference=Department.PRODUCT
        ),
        TermInterpretation(
            name="ARR Growth",
            definition="Increase in annual recurring revenue",
            table="fct_arr",
            column="arr_growth_pct",
            calculation="(current_arr - prior_arr) / prior_arr * 100",
            example_value="45%",
            typical_use_case="SaaS performance metrics",
            department_preference=Department.SALES
        )
    ],
    role_defaults={
        "FINANCE": "Revenue Growth",
        "SALES": "ARR Growth",
        "PRODUCT": "User Growth",
        "OPERATIONS": "Customer Growth"
    },
    common_qualifiers=["year-over-year", "quarter-over-quarter", "monthly"],
    created_at="2026-01-13",
    version="1.0"
)


PROFIT = GlossaryTerm(
    id="term:profit",
    name="Profit",
    domain=Domain.FINANCE,
    definition="Financial gain; revenue minus expenses",
    synonyms=["earnings", "surplus", "net income"],
    abbreviations=["EBITDA", "EBIT"],
    jargon_mappings=["bottom line"],
    level=1,
    ambiguity_level=AmbiguityLevel.MEDIUM,
    disambiguation_required=True,
    interpretations=[
        TermInterpretation(
            name="Gross Profit",
            definition="Revenue minus cost of goods sold",
            table="fct_revenue",
            column="gross_profit",
            calculation="revenue - cogs",
            example_value="$800,000",
            typical_use_case="Product profitability"
        ),
        TermInterpretation(
            name="Operating Profit (EBIT)",
            definition="Earnings before interest and taxes",
            table="fct_revenue",
            column="operating_profit",
            calculation="revenue - cogs - opex",
            example_value="$275,000",
            typical_use_case="Operational efficiency"
        ),
        TermInterpretation(
            name="Net Income",
            definition="Profit after all expenses including taxes",
            table="fct_revenue",
            column="net_income",
            calculation="revenue - all_expenses - taxes",
            example_value="$220,000",
            typical_use_case="Bottom-line profitability",
            department_preference=Department.FINANCE
        ),
        TermInterpretation(
            name="EBITDA",
            definition="Earnings before interest, tax, depreciation, amortization",
            table="fct_revenue",
            column="ebitda",
            calculation="operating_profit + depreciation + amortization",
            example_value="$310,000",
            typical_use_case="Cash generation, valuation",
            department_preference=Department.FINANCE
        )
    ],
    role_defaults={
        "FINANCE": "Net Income",
        "SALES": "Gross Profit",
        "PRODUCT": "Gross Profit",
        "OPERATIONS": "Operating Profit (EBIT)"
    },
    common_qualifiers=["gross", "operating", "net", "pre-tax", "after-tax"],
    created_at="2026-01-13",
    version="1.0"
)


BURN = GlossaryTerm(
    id="term:burn",
    name="Burn",
    domain=Domain.FINANCE,
    definition="Rate at which company spends cash",
    synonyms=["cash burn", "burn rate"],
    abbreviations=[],
    jargon_mappings=["burn rate", "runway"],
    level=1,
    ambiguity_level=AmbiguityLevel.MEDIUM,
    disambiguation_required=True,
    interpretations=[
        TermInterpretation(
            name="Gross Burn",
            definition="Total operating expenses per month",
            table="fct_cash_flow",
            column="gross_burn",
            calculation="sum(monthly_expenses)",
            example_value="$420,000/mo",
            typical_use_case="Total spend tracking"
        ),
        TermInterpretation(
            name="Net Burn",
            definition="Gross burn minus revenue (cash consumed)",
            table="fct_cash_flow",
            column="net_burn",
            calculation="gross_burn - monthly_revenue",
            example_value="$85,000/mo",
            typical_use_case="Runway calculation",
            department_preference=Department.FINANCE
        ),
        TermInterpretation(
            name="Cash Burn Rate",
            definition="Rate of decrease in cash balance",
            table="fct_cash_flow",
            column="burn_rate",
            calculation="(beginning_cash - ending_cash) / period_months",
            example_value="$90,000/mo",
            typical_use_case="Liquidity management",
            department_preference=Department.FINANCE
        )
    ],
    role_defaults={
        "FINANCE": "Net Burn",
        "SALES": "Gross Burn",
        "PRODUCT": "Gross Burn",
        "OPERATIONS": "Gross Burn"
    },
    common_time_periods=["monthly", "quarterly"],
    created_at="2026-01-13",
    version="1.0"
)


BOOKINGS = GlossaryTerm(
    id="term:bookings",
    name="Bookings",
    domain=Domain.FINANCE,
    definition="Value of contracts signed",
    synonyms=["contracts", "orders"],
    abbreviations=["TCV", "ACV"],
    jargon_mappings=[],
    level=1,
    ambiguity_level=AmbiguityLevel.MEDIUM,
    disambiguation_required=True,
    interpretations=[
        TermInterpretation(
            name="New Bookings",
            definition="Value of new contracts signed this period",
            table="fct_bookings",
            column="new_bookings",
            example_value="$1,250,000",
            typical_use_case="Sales performance",
            department_preference=Department.SALES
        ),
        TermInterpretation(
            name="Total Contract Value (TCV)",
            definition="Total value of contract over lifetime",
            table="fct_bookings",
            column="tcv",
            example_value="$3,600,000",
            typical_use_case="Deal size tracking"
        ),
        TermInterpretation(
            name="Annual Contract Value (ACV)",
            definition="Annualized value of contract",
            table="fct_bookings",
            column="acv",
            calculation="tcv / contract_years",
            example_value="$1,200,000",
            typical_use_case="Normalized deal comparison",
            department_preference=Department.SALES
        )
    ],
    role_defaults={
        "FINANCE": "New Bookings",
        "SALES": "Annual Contract Value (ACV)",
        "PRODUCT": "New Bookings",
        "OPERATIONS": "New Bookings"
    },
    common_qualifiers=["new", "renewal", "expansion"],
    created_at="2026-01-13",
    version="1.0"
)


PAYMENT = GlossaryTerm(
    id="term:payment",
    name="Payment",
    domain=Domain.FINANCE,
    definition="Money received from customers",
    synonyms=["transaction", "charge"],
    abbreviations=[],
    jargon_mappings=[],
    level=1,
    ambiguity_level=AmbiguityLevel.MEDIUM,
    disambiguation_required=True,
    interpretations=[
        TermInterpretation(
            name="Payment Amount",
            definition="Dollar value of payments received",
            table="fct_payments",
            column="payment_amount",
            example_value="$950,000",
            typical_use_case="Cash collection tracking",
            department_preference=Department.FINANCE
        ),
        TermInterpretation(
            name="Payment Count",
            definition="Number of payment transactions",
            table="fct_payments",
            column="payment_count",
            calculation="count(payment_id)",
            example_value="1,240",
            typical_use_case="Transaction volume analysis"
        ),
        TermInterpretation(
            name="Failed Payments",
            definition="Payments that failed to process",
            table="fct_payments",
            column="failed_payment_count",
            calculation="count where status = 'failed'",
            example_value="32",
            typical_use_case="Payment health monitoring",
            department_preference=Department.OPERATIONS
        )
    ],
    role_defaults={
        "FINANCE": "Payment Amount",
        "SALES": "Payment Amount",
        "PRODUCT": "Payment Count",
        "OPERATIONS": "Failed Payments"
    },
    common_qualifiers=["successful", "failed", "pending"],
    created_at="2026-01-13",
    version="1.0"
)


# =============================================================================
# CUSTOMER TERMS (7 terms)
# =============================================================================

CUSTOMER = GlossaryTerm(
    id="term:customer",
    name="Customer",
    domain=Domain.CUSTOMER,
    definition="Entity that purchases products or services",
    synonyms=["client", "account", "buyer", "subscriber", "user"],
    abbreviations=[],
    jargon_mappings=[],
    level=1,
    ambiguity_level=AmbiguityLevel.HIGH,
    disambiguation_required=True,
    interpretations=[
        TermInterpretation(
            name="Billing Account",
            definition="Entity responsible for payment",
            table="dim_customers",
            column="customer_id",
            example_value="10,500 accounts",
            typical_use_case="Financial reporting, revenue attribution",
            department_preference=Department.FINANCE
        ),
        TermInterpretation(
            name="Organization",
            definition="Parent company entity",
            table="dim_accounts",
            column="account_id",
            example_value="8,200 organizations",
            typical_use_case="Account management, enterprise sales",
            department_preference=Department.SALES
        ),
        TermInterpretation(
            name="Active User",
            definition="Individual user of the product",
            table="dim_users",
            column="user_id",
            example_value="54,000 users",
            typical_use_case="Product engagement, usage tracking",
            department_preference=Department.PRODUCT
        ),
        TermInterpretation(
            name="Active Subscriber",
            definition="Entity with active paid subscription",
            table="dim_customers",
            column="customer_id",
            calculation="WHERE subscription_status = 'active'",
            example_value="9,800 subscribers",
            typical_use_case="Subscription health, recurring revenue"
        )
    ],
    role_defaults={
        "FINANCE": "Billing Account",
        "SALES": "Organization",
        "PRODUCT": "Active User",
        "OPERATIONS": "Billing Account"
    },
    common_qualifiers=["active", "new", "churned", "enterprise", "smb"],
    common_aggregations=["count", "count distinct"],
    cross_domain_relationships=[
        {"to_domain": "FINANCE", "type": "GENERATES", "metric": "revenue"},
        {"to_domain": "PRODUCT", "type": "USES", "metric": "features"},
        {"to_domain": "OPERATIONS", "type": "CREATES", "metric": "tickets"}
    ],
    created_at="2026-01-13",
    version="1.0"
)


ACTIVE = GlossaryTerm(
    id="term:active",
    name="Active",
    domain=Domain.CUSTOMER,
    definition="Customer currently engaged with the product",
    synonyms=["engaged", "current"],
    abbreviations=["DAU", "WAU", "MAU"],
    jargon_mappings=[],
    level=2,
    ambiguity_level=AmbiguityLevel.HIGH,
    disambiguation_required=True,
    interpretations=[
        TermInterpretation(
            name="Has Active Subscription",
            definition="Customer with paid subscription in active status",
            table="dim_customers",
            column="subscription_status",
            calculation="WHERE subscription_status = 'active'",
            typical_use_case="Subscription health",
            department_preference=Department.FINANCE
        ),
        TermInterpretation(
            name="Recent Login (30 days)",
            definition="User logged in within last 30 days",
            table="dim_users",
            column="last_login_date",
            calculation="WHERE last_login >= DATE_SUB(TODAY, 30)",
            typical_use_case="Engagement tracking",
            department_preference=Department.PRODUCT
        ),
        TermInterpretation(
            name="Recent Purchase (90 days)",
            definition="Customer made purchase in last 90 days",
            table="dim_customers",
            column="last_purchase_date",
            calculation="WHERE last_purchase >= DATE_SUB(TODAY, 90)",
            typical_use_case="Transaction activity"
        ),
        TermInterpretation(
            name="Not Churned",
            definition="Customer has not cancelled",
            table="dim_customers",
            column="churn_date",
            calculation="WHERE churn_date IS NULL",
            typical_use_case="Customer retention"
        )
    ],
    role_defaults={
        "FINANCE": "Has Active Subscription",
        "SALES": "Not Churned",
        "PRODUCT": "Recent Login (30 days)",
        "OPERATIONS": "Has Active Subscription"
    },
    common_qualifiers=["currently", "still"],
    created_at="2026-01-13",
    version="1.0"
)


# Continue in next file due to length...
