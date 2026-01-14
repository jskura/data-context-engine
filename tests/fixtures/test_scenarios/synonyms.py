"""
Synonym Resolution Test Cases (15 tests)

Tests for synonym matching and resolution across multiple methods.
"""

from tests.fixtures.test_scenarios.models import (
    SynonymTest,
    SynonymMethod,
)


# Explicit Synonyms (3 tests)

SALES_TO_REVENUE = SynonymTest(
    id="sales_to_revenue",
    input_text="Show me our sales",
    synonym="sales",
    resolves_to="revenue",
    method=SynonymMethod.EXPLICIT_SYNONYM,
    confidence=0.95,
    still_ambiguous=True,  # revenue itself is ambiguous
    description="'Sales' is explicit synonym for 'revenue'",
    tags=["explicit", "financial"]
)

CLIENTS_TO_CUSTOMERS = SynonymTest(
    id="clients_to_customers",
    input_text="List our clients",
    synonym="clients",
    resolves_to="customer",
    method=SynonymMethod.EXPLICIT_SYNONYM,
    confidence=0.95,
    still_ambiguous=True,  # customer is ambiguous
    description="'Clients' is explicit synonym for 'customer'",
    tags=["explicit", "customer"]
)

INCOME_TO_REVENUE = SynonymTest(
    id="income_to_revenue",
    input_text="What was our income last quarter?",
    synonym="income",
    resolves_to="revenue",
    method=SynonymMethod.EXPLICIT_SYNONYM,
    confidence=0.95,
    still_ambiguous=True,
    description="'Income' maps to 'revenue'",
    tags=["explicit", "financial"]
)


# Stemming/Lemmatization (2 tests)

CUSTOMERS_STEM = SynonymTest(
    id="customers_stem",
    input_text="How many customers did we lose?",
    synonym="customers",
    resolves_to="customer",
    method=SynonymMethod.STEMMING,
    confidence=0.90,
    description="Plural 'customers' stems to 'customer'",
    tags=["stemming", "customer"]
)

REVENUES_STEM = SynonymTest(
    id="revenues_stem",
    input_text="Show me revenues by region",
    synonym="revenues",
    resolves_to="revenue",
    method=SynonymMethod.STEMMING,
    confidence=0.90,
    description="Plural 'revenues' stems to 'revenue'",
    tags=["stemming", "financial"]
)


# Abbreviations (4 tests)

ARR_ABBREVIATION = SynonymTest(
    id="arr_abbreviation",
    input_text="What's our ARR?",
    synonym="ARR",
    resolves_to="annual_recurring_revenue",
    method=SynonymMethod.ABBREVIATION,
    confidence=0.98,
    still_ambiguous=False,  # ARR is specific
    description="ARR expands to Annual Recurring Revenue",
    tags=["abbreviation", "financial"]
)

MRR_ABBREVIATION = SynonymTest(
    id="mrr_abbreviation",
    input_text="Calculate MRR growth",
    synonym="MRR",
    resolves_to="monthly_recurring_revenue",
    method=SynonymMethod.ABBREVIATION,
    confidence=0.98,
    still_ambiguous=False,
    description="MRR expands to Monthly Recurring Revenue",
    tags=["abbreviation", "financial"]
)

CAC_ABBREVIATION = SynonymTest(
    id="cac_abbreviation",
    input_text="What's our CAC?",
    synonym="CAC",
    resolves_to="customer_acquisition_cost",
    method=SynonymMethod.ABBREVIATION,
    confidence=0.98,
    description="CAC expands to Customer Acquisition Cost",
    tags=["abbreviation", "financial"]
)

LTV_ABBREVIATION = SynonymTest(
    id="ltv_abbreviation",
    input_text="Calculate LTV by segment",
    synonym="LTV",
    resolves_to="lifetime_value",
    method=SynonymMethod.ABBREVIATION,
    confidence=0.98,
    still_ambiguous=True,  # LTV calculation method is ambiguous
    description="LTV expands to Lifetime Value",
    tags=["abbreviation", "customer"]
)


# Business Jargon (2 tests)

TOP_LINE_JARGON = SynonymTest(
    id="top_line_jargon",
    input_text="Show me our top line",
    synonym="top line",
    resolves_to="revenue",
    method=SynonymMethod.JARGON,
    confidence=0.92,
    still_ambiguous=True,
    description="'Top line' is business jargon for revenue",
    tags=["jargon", "financial"]
)

BURN_RATE_JARGON = SynonymTest(
    id="burn_rate_jargon",
    input_text="What's our burn rate?",
    synonym="burn rate",
    resolves_to="cash_burn",
    method=SynonymMethod.JARGON,
    confidence=0.95,
    still_ambiguous=True,  # gross vs net burn
    description="'Burn rate' is jargon for cash burn",
    tags=["jargon", "financial"]
)


# LLM Semantic Matching (2 tests)

HOW_MUCH_WE_MADE = SynonymTest(
    id="how_much_we_made",
    input_text="How much did we make last month?",
    synonym="how much did we make",
    resolves_to="revenue",
    method=SynonymMethod.LLM_SEMANTIC,
    confidence=0.88,
    still_ambiguous=True,
    description="LLM understands 'how much did we make' means revenue",
    tags=["llm_semantic", "financial"]
)

CUSTOMER_LOSS = SynonymTest(
    id="customer_loss",
    input_text="Show me customer loss",
    synonym="customer loss",
    resolves_to="churn",
    method=SynonymMethod.LLM_SEMANTIC,
    confidence=0.92,
    still_ambiguous=True,
    description="'Customer loss' semantically means churn",
    tags=["llm_semantic", "customer"]
)


# Multi-Word Concepts (2 tests)

CUSTOMERS_WHO_CANCELLED = SynonymTest(
    id="customers_who_cancelled",
    input_text="Customers who cancelled their subscription",
    synonym="customers who cancelled",
    resolves_to="churned_customers",
    method=SynonymMethod.LLM_MULTI_WORD,
    confidence=0.90,
    description="Multi-word phrase understanding for churned customers",
    tags=["multi_word", "customer"]
)

REVENUE_FROM_NEW = SynonymTest(
    id="revenue_from_new",
    input_text="Revenue from new customers",
    synonym="revenue from new customers",
    resolves_to="new_customer_revenue",
    method=SynonymMethod.COMPOSITE_TERM,
    confidence=0.87,
    description="Composite term for new customer revenue",
    tags=["composite", "financial", "customer"]
)


# All synonym tests
SYNONYM_TESTS = [
    # Explicit (3)
    SALES_TO_REVENUE,
    CLIENTS_TO_CUSTOMERS,
    INCOME_TO_REVENUE,

    # Stemming (2)
    CUSTOMERS_STEM,
    REVENUES_STEM,

    # Abbreviations (4)
    ARR_ABBREVIATION,
    MRR_ABBREVIATION,
    CAC_ABBREVIATION,
    LTV_ABBREVIATION,

    # Jargon (2)
    TOP_LINE_JARGON,
    BURN_RATE_JARGON,

    # LLM Semantic (2)
    HOW_MUCH_WE_MADE,
    CUSTOMER_LOSS,

    # Multi-word (2)
    CUSTOMERS_WHO_CANCELLED,
    REVENUE_FROM_NEW,
]

# Statistics
SYNONYM_STATS = {
    "total": len(SYNONYM_TESTS),
    "by_method": {
        "EXPLICIT_SYNONYM": 3,
        "STEMMING": 2,
        "ABBREVIATION": 4,
        "JARGON": 2,
        "LLM_SEMANTIC": 2,
        "LLM_MULTI_WORD": 1,
        "COMPOSITE_TERM": 1,
    },
    "still_ambiguous_count": sum(1 for t in SYNONYM_TESTS if t.still_ambiguous),
}
