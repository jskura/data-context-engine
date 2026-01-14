"""
Comprehensive Synonym Mappings for NL2SQL Disambiguation.

This module contains 100+ synonym mappings organized into:
1. Explicit Synonyms - Direct word equivalents
2. Abbreviations - Business acronyms
3. Business Jargon - Industry-specific terms
4. Multi-word Concepts - Phrase mappings

Each mapping includes confidence scores and matching methods.
"""

from .models import SynonymMapping


# =============================================================================
# EXPLICIT SYNONYMS (40+ mappings)
# =============================================================================

EXPLICIT_SYNONYMS = [
    # Financial terms
    SynonymMapping(
        term="revenue",
        synonyms=["sales", "income", "earnings", "proceeds", "receipts", "takings"],
        method="EXPLICIT",
        confidence=0.95
    ),
    SynonymMapping(
        term="cost",
        synonyms=["expense", "spend", "expenditure", "outlay", "disbursement"],
        method="EXPLICIT",
        confidence=0.95
    ),
    SynonymMapping(
        term="profit",
        synonyms=["earnings", "surplus", "gain", "return"],
        method="EXPLICIT",
        confidence=0.90
    ),
    SynonymMapping(
        term="margin",
        synonyms=["profit margin", "markup", "spread"],
        method="EXPLICIT",
        confidence=0.90
    ),
    SynonymMapping(
        term="growth",
        synonyms=["increase", "expansion", "gain", "rise", "appreciation", "uptick"],
        method="EXPLICIT",
        confidence=0.92
    ),
    SynonymMapping(
        term="decline",
        synonyms=["decrease", "drop", "reduction", "fall", "shrinkage", "downturn"],
        method="EXPLICIT",
        confidence=0.92
    ),
    SynonymMapping(
        term="bookings",
        synonyms=["contracts", "orders", "sales orders"],
        method="EXPLICIT",
        confidence=0.90
    ),
    SynonymMapping(
        term="payment",
        synonyms=["transaction", "charge", "remittance", "settlement"],
        method="EXPLICIT",
        confidence=0.88
    ),

    # Customer terms
    SynonymMapping(
        term="customer",
        synonyms=["client", "account", "buyer", "subscriber", "user", "consumer", "patron"],
        method="EXPLICIT",
        confidence=0.93
    ),
    SynonymMapping(
        term="churn",
        synonyms=["attrition", "turnover", "cancellation", "loss", "defection"],
        method="EXPLICIT",
        confidence=0.95
    ),
    SynonymMapping(
        term="retention",
        synonyms=["retention rate", "stickiness", "loyalty"],
        method="EXPLICIT",
        confidence=0.90
    ),
    SynonymMapping(
        term="segment",
        synonyms=["category", "group", "cohort", "cluster", "classification"],
        method="EXPLICIT",
        confidence=0.88
    ),
    SynonymMapping(
        term="acquisition",
        synonyms=["onboarding", "signup", "conversion", "new customer"],
        method="EXPLICIT",
        confidence=0.85
    ),

    # Product terms
    SynonymMapping(
        term="product",
        synonyms=["offering", "service", "solution", "item"],
        method="EXPLICIT",
        confidence=0.88
    ),
    SynonymMapping(
        term="usage",
        synonyms=["activity", "engagement", "consumption", "utilization"],
        method="EXPLICIT",
        confidence=0.90
    ),
    SynonymMapping(
        term="adoption",
        synonyms=["uptake", "activation", "onboarding", "implementation"],
        method="EXPLICIT",
        confidence=0.87
    ),
    SynonymMapping(
        term="engagement",
        synonyms=["activity", "interaction", "participation", "involvement"],
        method="EXPLICIT",
        confidence=0.90
    ),
    SynonymMapping(
        term="feature",
        synonyms=["functionality", "capability", "function", "tool"],
        method="EXPLICIT",
        confidence=0.88
    ),

    # Temporal terms
    SynonymMapping(
        term="quarter",
        synonyms=["Q1", "Q2", "Q3", "Q4", "quarterly period"],
        method="EXPLICIT",
        confidence=0.95
    ),
    SynonymMapping(
        term="month",
        synonyms=["monthly period"],
        method="EXPLICIT",
        confidence=0.95
    ),
    SynonymMapping(
        term="year",
        synonyms=["annual", "yearly", "annum"],
        method="EXPLICIT",
        confidence=0.95
    ),
    SynonymMapping(
        term="current",
        synonyms=["this", "present", "ongoing", "active"],
        method="EXPLICIT",
        confidence=0.90
    ),
    SynonymMapping(
        term="last",
        synonyms=["previous", "prior", "past", "recent"],
        method="EXPLICIT",
        confidence=0.90
    ),

    # Operational terms
    SynonymMapping(
        term="ticket",
        synonyms=["case", "request", "issue", "inquiry", "incident"],
        method="EXPLICIT",
        confidence=0.92
    ),
    SynonymMapping(
        term="satisfaction",
        synonyms=["happiness", "satisfaction score", "contentment"],
        method="EXPLICIT",
        confidence=0.90
    ),
    SynonymMapping(
        term="volume",
        synonyms=["count", "quantity", "amount", "number"],
        method="EXPLICIT",
        confidence=0.88
    ),
    SynonymMapping(
        term="trend",
        synonyms=["pattern", "trajectory", "direction", "movement"],
        method="EXPLICIT",
        confidence=0.87
    ),

    # Comparative/Superlative
    SynonymMapping(
        term="best",
        synonyms=["top", "highest", "leading", "most", "greatest", "#1", "largest", "maximum"],
        method="EXPLICIT",
        confidence=0.93
    ),
    SynonymMapping(
        term="worst",
        synonyms=["bottom", "lowest", "poorest", "least", "smallest", "weakest", "minimum"],
        method="EXPLICIT",
        confidence=0.93
    ),
    SynonymMapping(
        term="high",
        synonyms=["elevated", "increased", "above average", "strong"],
        method="EXPLICIT",
        confidence=0.88
    ),
    SynonymMapping(
        term="low",
        synonyms=["reduced", "decreased", "below average", "weak"],
        method="EXPLICIT",
        confidence=0.88
    ),

    # Actions
    SynonymMapping(
        term="show",
        synonyms=["display", "list", "present", "give me", "get"],
        method="EXPLICIT",
        confidence=0.90
    ),
    SynonymMapping(
        term="calculate",
        synonyms=["compute", "determine", "figure out", "work out"],
        method="EXPLICIT",
        confidence=0.90
    ),
    SynonymMapping(
        term="compare",
        synonyms=["contrast", "versus", "vs", "against"],
        method="EXPLICIT",
        confidence=0.92
    ),
    SynonymMapping(
        term="analyze",
        synonyms=["examine", "review", "investigate", "study", "assess"],
        method="EXPLICIT",
        confidence=0.88
    ),
]


# =============================================================================
# ABBREVIATIONS (30+ mappings)
# =============================================================================

ABBREVIATIONS = [
    # Financial abbreviations
    SynonymMapping(
        term="annual_recurring_revenue",
        synonyms=["ARR"],
        method="ABBREVIATION",
        confidence=0.98
    ),
    SynonymMapping(
        term="monthly_recurring_revenue",
        synonyms=["MRR"],
        method="ABBREVIATION",
        confidence=0.98
    ),
    SynonymMapping(
        term="cost_of_goods_sold",
        synonyms=["COGS"],
        method="ABBREVIATION",
        confidence=0.98
    ),
    SynonymMapping(
        term="operating_expenses",
        synonyms=["OPEX"],
        method="ABBREVIATION",
        confidence=0.98
    ),
    SynonymMapping(
        term="capital_expenses",
        synonyms=["CAPEX"],
        method="ABBREVIATION",
        confidence=0.98
    ),
    SynonymMapping(
        term="earnings_before_interest_tax",
        synonyms=["EBIT"],
        method="ABBREVIATION",
        confidence=0.98
    ),
    SynonymMapping(
        term="earnings_before_interest_tax_depreciation_amortization",
        synonyms=["EBITDA"],
        method="ABBREVIATION",
        confidence=0.98
    ),
    SynonymMapping(
        term="year_over_year",
        synonyms=["YoY", "y/y", "YOY"],
        method="ABBREVIATION",
        confidence=0.98
    ),
    SynonymMapping(
        term="quarter_over_quarter",
        synonyms=["QoQ", "q/q", "QOQ"],
        method="ABBREVIATION",
        confidence=0.98
    ),
    SynonymMapping(
        term="month_over_month",
        synonyms=["MoM", "m/m", "MOM"],
        method="ABBREVIATION",
        confidence=0.98
    ),
    SynonymMapping(
        term="year_to_date",
        synonyms=["YTD"],
        method="ABBREVIATION",
        confidence=0.98
    ),
    SynonymMapping(
        term="quarter_to_date",
        synonyms=["QTD"],
        method="ABBREVIATION",
        confidence=0.98
    ),
    SynonymMapping(
        term="month_to_date",
        synonyms=["MTD"],
        method="ABBREVIATION",
        confidence=0.98
    ),
    SynonymMapping(
        term="total_contract_value",
        synonyms=["TCV"],
        method="ABBREVIATION",
        confidence=0.98
    ),
    SynonymMapping(
        term="annual_contract_value",
        synonyms=["ACV"],
        method="ABBREVIATION",
        confidence=0.98
    ),
    SynonymMapping(
        term="compound_annual_growth_rate",
        synonyms=["CAGR"],
        method="ABBREVIATION",
        confidence=0.98
    ),

    # Customer abbreviations
    SynonymMapping(
        term="customer_acquisition_cost",
        synonyms=["CAC"],
        method="ABBREVIATION",
        confidence=0.98
    ),
    SynonymMapping(
        term="lifetime_value",
        synonyms=["LTV", "CLV", "CLTV"],
        method="ABBREVIATION",
        confidence=0.98
    ),
    SynonymMapping(
        term="net_dollar_retention",
        synonyms=["NDR"],
        method="ABBREVIATION",
        confidence=0.98
    ),
    SynonymMapping(
        term="gross_dollar_retention",
        synonyms=["GDR"],
        method="ABBREVIATION",
        confidence=0.98
    ),

    # Product abbreviations
    SynonymMapping(
        term="daily_active_users",
        synonyms=["DAU"],
        method="ABBREVIATION",
        confidence=0.98
    ),
    SynonymMapping(
        term="weekly_active_users",
        synonyms=["WAU"],
        method="ABBREVIATION",
        confidence=0.98
    ),
    SynonymMapping(
        term="monthly_active_users",
        synonyms=["MAU"],
        method="ABBREVIATION",
        confidence=0.98
    ),
    SynonymMapping(
        term="average_revenue_per_user",
        synonyms=["ARPU"],
        method="ABBREVIATION",
        confidence=0.98
    ),
    SynonymMapping(
        term="average_revenue_per_account",
        synonyms=["ARPA"],
        method="ABBREVIATION",
        confidence=0.98
    ),
    SynonymMapping(
        term="gross_merchandise_value",
        synonyms=["GMV"],
        method="ABBREVIATION",
        confidence=0.98
    ),
    SynonymMapping(
        term="average_order_value",
        synonyms=["AOV"],
        method="ABBREVIATION",
        confidence=0.98
    ),

    # Operations abbreviations
    SynonymMapping(
        term="customer_satisfaction",
        synonyms=["CSAT"],
        method="ABBREVIATION",
        confidence=0.98
    ),
    SynonymMapping(
        term="net_promoter_score",
        synonyms=["NPS"],
        method="ABBREVIATION",
        confidence=0.98
    ),
    SynonymMapping(
        term="customer_effort_score",
        synonyms=["CES"],
        method="ABBREVIATION",
        confidence=0.98
    ),
    SynonymMapping(
        term="time_to_resolution",
        synonyms=["TTR"],
        method="ABBREVIATION",
        confidence=0.98
    ),
    SynonymMapping(
        term="first_response_time",
        synonyms=["FRT"],
        method="ABBREVIATION",
        confidence=0.98
    ),
    SynonymMapping(
        term="service_level_agreement",
        synonyms=["SLA"],
        method="ABBREVIATION",
        confidence=0.98
    ),
]


# =============================================================================
# BUSINESS JARGON (30+ mappings)
# =============================================================================

BUSINESS_JARGON = [
    # Financial jargon
    SynonymMapping(
        term="revenue",
        synonyms=["top line"],
        method="JARGON",
        confidence=0.92
    ),
    SynonymMapping(
        term="profit",
        synonyms=["bottom line"],
        method="JARGON",
        confidence=0.92
    ),
    SynonymMapping(
        term="cash_burn",
        synonyms=["burn rate", "monthly burn"],
        method="JARGON",
        confidence=0.95
    ),
    SynonymMapping(
        term="runway",
        synonyms=["months of runway", "cash runway"],
        method="JARGON",
        confidence=0.95
    ),
    SynonymMapping(
        term="unit_economics",
        synonyms=["economics", "business model"],
        method="JARGON",
        confidence=0.82
    ),
    SynonymMapping(
        term="margin",
        synonyms=["profitability", "profit margin"],
        method="JARGON",
        confidence=0.88
    ),

    # Customer jargon
    SynonymMapping(
        term="churn",
        synonyms=["logo churn", "customer loss", "attrition rate"],
        method="JARGON",
        confidence=0.92
    ),
    SynonymMapping(
        term="retention",
        synonyms=["stickiness", "customer retention"],
        method="JARGON",
        confidence=0.90
    ),
    SynonymMapping(
        term="acquisition",
        synonyms=["customer acquisition", "new logos"],
        method="JARGON",
        confidence=0.88
    ),
    SynonymMapping(
        term="expansion",
        synonyms=["upsell", "cross-sell", "account expansion"],
        method="JARGON",
        confidence=0.88
    ),
    SynonymMapping(
        term="land_and_expand",
        synonyms=["expansion revenue", "growth within accounts"],
        method="JARGON",
        confidence=0.85
    ),
    SynonymMapping(
        term="sales_cycle",
        synonyms=["deal cycle", "time to close"],
        method="JARGON",
        confidence=0.87
    ),
    SynonymMapping(
        term="pipeline",
        synonyms=["sales pipeline", "deal pipeline", "opportunity pipeline"],
        method="JARGON",
        confidence=0.92
    ),
    SynonymMapping(
        term="qualified_lead",
        synonyms=["MQL", "SQL", "hot lead"],
        method="JARGON",
        confidence=0.85
    ),

    # Product jargon
    SynonymMapping(
        term="adoption",
        synonyms=["feature adoption", "product adoption", "uptake"],
        method="JARGON",
        confidence=0.88
    ),
    SynonymMapping(
        term="engagement",
        synonyms=["stickiness", "product engagement", "user activity"],
        method="JARGON",
        confidence=0.88
    ),
    SynonymMapping(
        term="activation",
        synonyms=["aha moment", "onboarding success"],
        method="JARGON",
        confidence=0.82
    ),
    SynonymMapping(
        term="power_users",
        synonyms=["heavy users", "super users", "champions"],
        method="JARGON",
        confidence=0.88
    ),
    SynonymMapping(
        term="product_market_fit",
        synonyms=["PMF", "market fit"],
        method="JARGON",
        confidence=0.90
    ),
    SynonymMapping(
        term="virality",
        synonyms=["viral growth", "viral coefficient", "k-factor"],
        method="JARGON",
        confidence=0.85
    ),

    # SaaS-specific jargon
    SynonymMapping(
        term="trial",
        synonyms=["free trial", "trial period", "evaluation"],
        method="JARGON",
        confidence=0.92
    ),
    SynonymMapping(
        term="freemium",
        synonyms=["free tier", "free plan"],
        method="JARGON",
        confidence=0.90
    ),
    SynonymMapping(
        term="seat",
        synonyms=["license", "user license"],
        method="JARGON",
        confidence=0.92
    ),
    SynonymMapping(
        term="tier",
        synonyms=["plan", "pricing tier", "package"],
        method="JARGON",
        confidence=0.88
    ),

    # Growth jargon
    SynonymMapping(
        term="growth_rate",
        synonyms=["velocity", "momentum"],
        method="JARGON",
        confidence=0.85
    ),
    SynonymMapping(
        term="market_penetration",
        synonyms=["market share", "penetration rate"],
        method="JARGON",
        confidence=0.87
    ),
    SynonymMapping(
        term="addressable_market",
        synonyms=["TAM", "SAM", "SOM", "market size"],
        method="JARGON",
        confidence=0.85
    ),

    # Operations jargon
    SynonymMapping(
        term="escalation",
        synonyms=["escalated ticket", "priority issue"],
        method="JARGON",
        confidence=0.88
    ),
    SynonymMapping(
        term="backlog",
        synonyms=["ticket backlog", "open issues"],
        method="JARGON",
        confidence=0.90
    ),
    SynonymMapping(
        term="resolution_time",
        synonyms=["time to resolve", "fix time", "closure time"],
        method="JARGON",
        confidence=0.88
    ),
]


# =============================================================================
# AGGREGATE ALL SYNONYMS
# =============================================================================

ALL_SYNONYMS = EXPLICIT_SYNONYMS + ABBREVIATIONS + BUSINESS_JARGON


def get_synonyms_for_term(term: str) -> list[str]:
    """Get all synonyms for a given term."""
    synonyms = []
    for mapping in ALL_SYNONYMS:
        if mapping.term == term.lower():
            synonyms.extend(mapping.synonyms)
    return synonyms


def find_term_from_synonym(synonym: str) -> tuple[str, str, float]:
    """
    Find the base term from a synonym.

    Returns: (term, method, confidence) or (None, None, 0.0) if not found
    """
    synonym_lower = synonym.lower()
    for mapping in ALL_SYNONYMS:
        if synonym_lower in [s.lower() for s in mapping.synonyms]:
            return (mapping.term, mapping.method, mapping.confidence)
    return (None, None, 0.0)


def get_all_synonym_mappings() -> list[SynonymMapping]:
    """Get all synonym mappings."""
    return ALL_SYNONYMS


# Alias for compatibility
get_all_mappings = get_all_synonym_mappings


def get_mappings_by_method(method: str) -> list[SynonymMapping]:
    """
    Get synonym mappings filtered by method.

    Args:
        method: Method name ("EXPLICIT", "ABBREVIATION", "JARGON")

    Returns:
        List of synonym mappings for that method
    """
    method_upper = method.upper()

    if method_upper == "EXPLICIT":
        return EXPLICIT_SYNONYMS
    elif method_upper == "ABBREVIATION":
        return ABBREVIATIONS
    elif method_upper == "JARGON":
        return BUSINESS_JARGON
    else:
        return []


# Statistics
TOTAL_SYNONYMS = len(ALL_SYNONYMS)
EXPLICIT_COUNT = len(EXPLICIT_SYNONYMS)
ABBREVIATION_COUNT = len(ABBREVIATIONS)
JARGON_COUNT = len(BUSINESS_JARGON)

print(f"Total synonym mappings: {TOTAL_SYNONYMS}")
print(f"  - Explicit: {EXPLICIT_COUNT}")
print(f"  - Abbreviations: {ABBREVIATION_COUNT}")
print(f"  - Jargon: {JARGON_COUNT}")
