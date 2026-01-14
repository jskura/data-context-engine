"""
Role-Based Default Interpretations for Business Terms.

This module defines default interpretations for ambiguous terms based on
user department/role. Different roles have different mental models and
expectations for the same terms.

Supports 4 departments:
- Finance: GAAP-compliant, accounting-focused
- Sales: Growth-focused, bookings-oriented
- Product: Engagement-focused, user-centric
- Operations: Support-focused, operational metrics
"""

from typing import Dict, List, Optional
from .models import RoleDefault, Department


# =============================================================================
# ROLE-BASED DEFAULTS BY DEPARTMENT
# =============================================================================

FINANCE_DEFAULTS = {
    "revenue": RoleDefault(
        role=Department.FINANCE,
        term="revenue",
        default_interpretation="Recognized Revenue",
        confidence=0.90,
        rationale="Finance teams focus on GAAP-compliant revenue recognition for financial reporting"
    ),
    "cost": RoleDefault(
        role=Department.FINANCE,
        term="cost",
        default_interpretation="Fully Loaded Cost",
        confidence=0.85,
        rationale="Finance needs full cost picture including overhead allocation"
    ),
    "margin": RoleDefault(
        role=Department.FINANCE,
        term="margin",
        default_interpretation="Net Margin",
        confidence=0.90,
        rationale="Bottom-line profitability is primary concern for finance"
    ),
    "growth": RoleDefault(
        role=Department.FINANCE,
        term="growth",
        default_interpretation="Revenue Growth",
        confidence=0.88,
        rationale="Revenue growth is key metric for financial performance"
    ),
    "profit": RoleDefault(
        role=Department.FINANCE,
        term="profit",
        default_interpretation="Net Income",
        confidence=0.92,
        rationale="Net income (bottom line) is the primary profitability metric"
    ),
    "burn": RoleDefault(
        role=Department.FINANCE,
        term="burn",
        default_interpretation="Net Burn",
        confidence=0.90,
        rationale="Net burn (after revenue) determines actual cash consumption"
    ),
    "bookings": RoleDefault(
        role=Department.FINANCE,
        term="bookings",
        default_interpretation="New Bookings",
        confidence=0.85,
        rationale="New contract value is tracked for revenue forecasting"
    ),
    "payment": RoleDefault(
        role=Department.FINANCE,
        term="payment",
        default_interpretation="Payment Amount",
        confidence=0.92,
        rationale="Cash collection (payment amount) is critical for cash flow"
    ),
    "customer": RoleDefault(
        role=Department.FINANCE,
        term="customer",
        default_interpretation="Billing Account",
        confidence=0.88,
        rationale="Billing accounts are the revenue-generating entities"
    ),
    "active": RoleDefault(
        role=Department.FINANCE,
        term="active",
        default_interpretation="Has Active Subscription",
        confidence=0.90,
        rationale="Active subscription status determines recognized revenue"
    ),
    "churn": RoleDefault(
        role=Department.FINANCE,
        term="churn",
        default_interpretation="Net Revenue Churn",
        confidence=0.88,
        rationale="Net revenue churn accounts for expansion, key for forecasting"
    ),
    "retention": RoleDefault(
        role=Department.FINANCE,
        term="retention",
        default_interpretation="Net Dollar Retention (NDR)",
        confidence=0.90,
        rationale="NDR is the gold standard metric for SaaS financial health"
    ),
    "ltv": RoleDefault(
        role=Department.FINANCE,
        term="ltv",
        default_interpretation="Cohort LTV",
        confidence=0.85,
        rationale="Actual cohort data provides most accurate historical measurement"
    ),
    "segment": RoleDefault(
        role=Department.FINANCE,
        term="segment",
        default_interpretation="By Value (High/Med/Low)",
        confidence=0.82,
        rationale="Value-based segmentation for revenue concentration analysis"
    ),
    "product": RoleDefault(
        role=Department.FINANCE,
        term="product",
        default_interpretation="Plan/Tier",
        confidence=0.85,
        rationale="Pricing plans are the revenue-generating product units"
    ),
    "quarter": RoleDefault(
        role=Department.FINANCE,
        term="quarter",
        default_interpretation="Fiscal Quarter",
        confidence=0.95,
        rationale="Financial reporting follows fiscal calendar"
    ),
    "month": RoleDefault(
        role=Department.FINANCE,
        term="month",
        default_interpretation="Previous Calendar Month",
        confidence=0.90,
        rationale="Closed months for accurate financial reconciliation"
    ),
    "year": RoleDefault(
        role=Department.FINANCE,
        term="year",
        default_interpretation="Fiscal Year",
        confidence=0.95,
        rationale="Financial reporting follows fiscal year"
    ),
    "current": RoleDefault(
        role=Department.FINANCE,
        term="current",
        default_interpretation="Period-to-Date",
        confidence=0.88,
        rationale="Finance tracks period-to-date for accurate in-period reporting"
    ),
    "last": RoleDefault(
        role=Department.FINANCE,
        term="last",
        default_interpretation="Most Recent Complete Period",
        confidence=0.90,
        rationale="Complete periods for closed/reconciled financial data"
    ),
    "ticket": RoleDefault(
        role=Department.FINANCE,
        term="ticket",
        default_interpretation="All Tickets",
        confidence=0.80,
        rationale="Total volume for operational cost analysis"
    ),
    "response_time": RoleDefault(
        role=Department.FINANCE,
        term="response_time",
        default_interpretation="Time to Resolution",
        confidence=0.82,
        rationale="End-to-end efficiency impacts costs"
    ),
    "satisfaction": RoleDefault(
        role=Department.FINANCE,
        term="satisfaction",
        default_interpretation="Net Promoter Score (NPS)",
        confidence=0.85,
        rationale="NPS correlates with retention and revenue growth"
    ),
    "volume": RoleDefault(
        role=Department.FINANCE,
        term="volume",
        default_interpretation="Transaction Volume",
        confidence=0.85,
        rationale="Transaction count for revenue analysis"
    ),
    "trend": RoleDefault(
        role=Department.FINANCE,
        term="trend",
        default_interpretation="Year-over-Year",
        confidence=0.90,
        rationale="YoY comparison is standard for financial reporting"
    )
}


SALES_DEFAULTS = {
    "revenue": RoleDefault(
        role=Department.SALES,
        term="revenue",
        default_interpretation="Annual Recurring Revenue (ARR)",
        confidence=0.92,
        rationale="Sales teams focus on ARR as primary success metric"
    ),
    "cost": RoleDefault(
        role=Department.SALES,
        term="cost",
        default_interpretation="Customer Acquisition Cost (CAC)",
        confidence=0.95,
        rationale="CAC is critical metric for sales efficiency"
    ),
    "margin": RoleDefault(
        role=Department.SALES,
        term="margin",
        default_interpretation="Gross Margin",
        confidence=0.85,
        rationale="Gross margin at product level for pricing decisions"
    ),
    "growth": RoleDefault(
        role=Department.SALES,
        term="growth",
        default_interpretation="ARR Growth",
        confidence=0.93,
        rationale="ARR growth is the primary sales performance metric"
    ),
    "profit": RoleDefault(
        role=Department.SALES,
        term="profit",
        default_interpretation="Gross Profit",
        confidence=0.85,
        rationale="Gross profit relevant for product profitability"
    ),
    "burn": RoleDefault(
        role=Department.SALES,
        term="burn",
        default_interpretation="Gross Burn",
        confidence=0.80,
        rationale="Total spend context for sales targets"
    ),
    "bookings": RoleDefault(
        role=Department.SALES,
        term="bookings",
        default_interpretation="Annual Contract Value (ACV)",
        confidence=0.95,
        rationale="ACV is standard metric for deal size comparison"
    ),
    "payment": RoleDefault(
        role=Department.SALES,
        term="payment",
        default_interpretation="Payment Amount",
        confidence=0.88,
        rationale="Payment collection impacts commission"
    ),
    "customer": RoleDefault(
        role=Department.SALES,
        term="customer",
        default_interpretation="Organization",
        confidence=0.92,
        rationale="Sales manages at organization/account level"
    ),
    "active": RoleDefault(
        role=Department.SALES,
        term="active",
        default_interpretation="Not Churned",
        confidence=0.88,
        rationale="Active = not churned for pipeline management"
    ),
    "churn": RoleDefault(
        role=Department.SALES,
        term="churn",
        default_interpretation="Logo Churn",
        confidence=0.90,
        rationale="Sales tracks account/logo retention"
    ),
    "retention": RoleDefault(
        role=Department.SALES,
        term="retention",
        default_interpretation="Logo Retention",
        confidence=0.90,
        rationale="Account retention is sales responsibility"
    ),
    "ltv": RoleDefault(
        role=Department.SALES,
        term="ltv",
        default_interpretation="Simple LTV",
        confidence=0.85,
        rationale="Quick LTV calculation for quota planning"
    ),
    "segment": RoleDefault(
        role=Department.SALES,
        term="segment",
        default_interpretation="By Size (SMB/Enterprise)",
        confidence=0.95,
        rationale="Sales organized by customer size segments"
    ),
    "new_customer": RoleDefault(
        role=Department.SALES,
        term="new_customer",
        default_interpretation="New This Period",
        confidence=0.92,
        rationale="New logo acquisition is key sales metric"
    ),
    "product": RoleDefault(
        role=Department.SALES,
        term="product",
        default_interpretation="Plan/Tier",
        confidence=0.90,
        rationale="Sales sells pricing plans/tiers"
    ),
    "adoption": RoleDefault(
        role=Department.SALES,
        term="adoption",
        default_interpretation="Product Adoption",
        confidence=0.85,
        rationale="Product adoption indicates successful sale"
    ),
    "conversion": RoleDefault(
        role=Department.SALES,
        term="conversion",
        default_interpretation="Free to Paid",
        confidence=0.90,
        rationale="Free to paid conversion is primary goal"
    ),
    "quarter": RoleDefault(
        role=Department.SALES,
        term="quarter",
        default_interpretation="Calendar Quarter",
        confidence=0.92,
        rationale="Sales operates on calendar quarters"
    ),
    "month": RoleDefault(
        role=Department.SALES,
        term="month",
        default_interpretation="Last 30 Days",
        confidence=0.88,
        rationale="Rolling window for recent performance"
    ),
    "year": RoleDefault(
        role=Department.SALES,
        term="year",
        default_interpretation="Calendar Year",
        confidence=0.90,
        rationale="Sales year aligns with calendar year"
    ),
    "current": RoleDefault(
        role=Department.SALES,
        term="current",
        default_interpretation="Rolling Window",
        confidence=0.85,
        rationale="Recent performance matters most for sales"
    ),
    "last": RoleDefault(
        role=Department.SALES,
        term="last",
        default_interpretation="Trailing N Days",
        confidence=0.88,
        rationale="Recent trends for pipeline management"
    ),
    "ticket": RoleDefault(
        role=Department.SALES,
        term="ticket",
        default_interpretation="Open Tickets",
        confidence=0.82,
        rationale="Open tickets may impact renewals"
    ),
    "response_time": RoleDefault(
        role=Department.SALES,
        term="response_time",
        default_interpretation="First Response Time",
        confidence=0.85,
        rationale="Quick response impacts customer satisfaction"
    ),
    "satisfaction": RoleDefault(
        role=Department.SALES,
        term="satisfaction",
        default_interpretation="Net Promoter Score (NPS)",
        confidence=0.88,
        rationale="NPS impacts renewals and expansion"
    ),
    "volume": RoleDefault(
        role=Department.SALES,
        term="volume",
        default_interpretation="Transaction Volume",
        confidence=0.85,
        rationale="Deal volume for pipeline analysis"
    ),
    "trend": RoleDefault(
        role=Department.SALES,
        term="trend",
        default_interpretation="Moving Average",
        confidence=0.85,
        rationale="Smoothed trends for pipeline forecasting"
    )
}


PRODUCT_DEFAULTS = {
    "revenue": RoleDefault(
        role=Department.PRODUCT,
        term="revenue",
        default_interpretation="Gross Revenue",
        confidence=0.80,
        rationale="Product impact measured by gross revenue"
    ),
    "cost": RoleDefault(
        role=Department.PRODUCT,
        term="cost",
        default_interpretation="Cost of Goods Sold (COGS)",
        confidence=0.82,
        rationale="Product costs for unit economics"
    ),
    "margin": RoleDefault(
        role=Department.PRODUCT,
        term="margin",
        default_interpretation="Contribution Margin",
        confidence=0.85,
        rationale="Per-unit profitability for product decisions"
    ),
    "growth": RoleDefault(
        role=Department.PRODUCT,
        term="growth",
        default_interpretation="User Growth",
        confidence=0.92,
        rationale="User growth indicates product success"
    ),
    "profit": RoleDefault(
        role=Department.PRODUCT,
        term="profit",
        default_interpretation="Gross Profit",
        confidence=0.80,
        rationale="Product-level profitability"
    ),
    "burn": RoleDefault(
        role=Department.PRODUCT,
        term="burn",
        default_interpretation="Gross Burn",
        confidence=0.75,
        rationale="Overall spend context"
    ),
    "payment": RoleDefault(
        role=Department.PRODUCT,
        term="payment",
        default_interpretation="Payment Count",
        confidence=0.85,
        rationale="Transaction volume indicates product usage"
    ),
    "customer": RoleDefault(
        role=Department.PRODUCT,
        term="customer",
        default_interpretation="Active User",
        confidence=0.95,
        rationale="Product focuses on individual user experience"
    ),
    "active": RoleDefault(
        role=Department.PRODUCT,
        term="active",
        default_interpretation="Recent Login (30 days)",
        confidence=0.95,
        rationale="Login activity defines engagement"
    ),
    "churn": RoleDefault(
        role=Department.PRODUCT,
        term="churn",
        default_interpretation="User Churn",
        confidence=0.90,
        rationale="User-level churn for product health"
    ),
    "retention": RoleDefault(
        role=Department.PRODUCT,
        term="retention",
        default_interpretation="User Retention",
        confidence=0.92,
        rationale="User retention indicates product stickiness"
    ),
    "ltv": RoleDefault(
        role=Department.PRODUCT,
        term="ltv",
        default_interpretation="Predicted LTV",
        confidence=0.88,
        rationale="ML-predicted LTV for product optimization"
    ),
    "segment": RoleDefault(
        role=Department.PRODUCT,
        term="segment",
        default_interpretation="By Size (SMB/Enterprise)",
        confidence=0.82,
        rationale="Feature usage differs by segment"
    ),
    "new_customer": RoleDefault(
        role=Department.PRODUCT,
        term="new_customer",
        default_interpretation="First-time Purchaser",
        confidence=0.88,
        rationale="Onboarding experience for new users"
    ),
    "product": RoleDefault(
        role=Department.PRODUCT,
        term="product",
        default_interpretation="Product Line",
        confidence=0.90,
        rationale="Product management at product line level"
    ),
    "usage": RoleDefault(
        role=Department.PRODUCT,
        term="usage",
        default_interpretation="Feature Usage",
        confidence=0.95,
        rationale="Feature-level usage for product decisions"
    ),
    "adoption": RoleDefault(
        role=Department.PRODUCT,
        term="adoption",
        default_interpretation="Feature Adoption",
        confidence=0.95,
        rationale="Feature adoption is key product metric"
    ),
    "engagement": RoleDefault(
        role=Department.PRODUCT,
        term="engagement",
        default_interpretation="Actions Per Session",
        confidence=0.90,
        rationale="Session quality indicates engagement depth"
    ),
    "conversion": RoleDefault(
        role=Department.PRODUCT,
        term="conversion",
        default_interpretation="Trial to Paid",
        confidence=0.88,
        rationale="Product experience drives trial conversion"
    ),
    "quarter": RoleDefault(
        role=Department.PRODUCT,
        term="quarter",
        default_interpretation="Trailing Quarter (90 days)",
        confidence=0.85,
        rationale="Rolling window for recent product trends"
    ),
    "month": RoleDefault(
        role=Department.PRODUCT,
        term="month",
        default_interpretation="Last 30 Days",
        confidence=0.90,
        rationale="Recent engagement trends"
    ),
    "year": RoleDefault(
        role=Department.PRODUCT,
        term="year",
        default_interpretation="Trailing 12 Months",
        confidence=0.88,
        rationale="Rolling annual view for product metrics"
    ),
    "current": RoleDefault(
        role=Department.PRODUCT,
        term="current",
        default_interpretation="Rolling Window",
        confidence=0.92,
        rationale="Real-time product engagement"
    ),
    "last": RoleDefault(
        role=Department.PRODUCT,
        term="last",
        default_interpretation="Trailing N Days",
        confidence=0.90,
        rationale="Recent user behavior"
    ),
    "ticket": RoleDefault(
        role=Department.PRODUCT,
        term="ticket",
        default_interpretation="All Tickets",
        confidence=0.85,
        rationale="Total feedback volume for product insights"
    ),
    "response_time": RoleDefault(
        role=Department.PRODUCT,
        term="response_time",
        default_interpretation="Time to Resolution",
        confidence=0.82,
        rationale="User experience affected by resolution time"
    ),
    "satisfaction": RoleDefault(
        role=Department.PRODUCT,
        term="satisfaction",
        default_interpretation="Customer Effort Score (CES)",
        confidence=0.88,
        rationale="Ease of use directly reflects product quality"
    ),
    "volume": RoleDefault(
        role=Department.PRODUCT,
        term="volume",
        default_interpretation="User Volume",
        confidence=0.92,
        rationale="User count for product scale"
    ),
    "trend": RoleDefault(
        role=Department.PRODUCT,
        term="trend",
        default_interpretation="Moving Average",
        confidence=0.88,
        rationale="Smoothed trends for product metrics"
    )
}


OPERATIONS_DEFAULTS = {
    "revenue": RoleDefault(
        role=Department.OPERATIONS,
        term="revenue",
        default_interpretation="Gross Revenue",
        confidence=0.75,
        rationale="Context for operational decisions"
    ),
    "cost": RoleDefault(
        role=Department.OPERATIONS,
        term="cost",
        default_interpretation="Operating Expenses (OPEX)",
        confidence=0.88,
        rationale="Operational budget management"
    ),
    "margin": RoleDefault(
        role=Department.OPERATIONS,
        term="margin",
        default_interpretation="EBITDA Margin",
        confidence=0.82,
        rationale="Operating efficiency metric"
    ),
    "growth": RoleDefault(
        role=Department.OPERATIONS,
        term="growth",
        default_interpretation="Customer Growth",
        confidence=0.85,
        rationale="Customer growth drives operational scaling"
    ),
    "profit": RoleDefault(
        role=Department.OPERATIONS,
        term="profit",
        default_interpretation="Operating Profit (EBIT)",
        confidence=0.82,
        rationale="Operational profitability"
    ),
    "burn": RoleDefault(
        role=Department.OPERATIONS,
        term="burn",
        default_interpretation="Gross Burn",
        confidence=0.78,
        rationale="Total operational spending"
    ),
    "payment": RoleDefault(
        role=Department.OPERATIONS,
        term="payment",
        default_interpretation="Failed Payments",
        confidence=0.88,
        rationale="Payment failures require operational intervention"
    ),
    "customer": RoleDefault(
        role=Department.OPERATIONS,
        term="customer",
        default_interpretation="Billing Account",
        confidence=0.85,
        rationale="Support tickets tied to billing accounts"
    ),
    "active": RoleDefault(
        role=Department.OPERATIONS,
        term="active",
        default_interpretation="Has Active Subscription",
        confidence=0.88,
        rationale="Support level differs for active vs inactive"
    ),
    "churn": RoleDefault(
        role=Department.OPERATIONS,
        term="churn",
        default_interpretation="Revenue Churn (Gross)",
        confidence=0.82,
        rationale="Revenue impact of churn"
    ),
    "retention": RoleDefault(
        role=Department.OPERATIONS,
        term="retention",
        default_interpretation="Logo Retention",
        confidence=0.85,
        rationale="Customer retention for support planning"
    ),
    "ltv": RoleDefault(
        role=Department.OPERATIONS,
        term="ltv",
        default_interpretation="Simple LTV",
        confidence=0.78,
        rationale="Quick metric for support prioritization"
    ),
    "segment": RoleDefault(
        role=Department.OPERATIONS,
        term="segment",
        default_interpretation="By Value (High/Med/Low)",
        confidence=0.85,
        rationale="Support SLAs vary by customer value"
    ),
    "new_customer": RoleDefault(
        role=Department.OPERATIONS,
        term="new_customer",
        default_interpretation="New This Period",
        confidence=0.82,
        rationale="New customers need onboarding support"
    ),
    "product": RoleDefault(
        role=Department.OPERATIONS,
        term="product",
        default_interpretation="Plan/Tier",
        confidence=0.85,
        rationale="Support level tied to plan tier"
    ),
    "usage": RoleDefault(
        role=Department.OPERATIONS,
        term="usage",
        default_interpretation="API Calls",
        confidence=0.88,
        rationale="Technical usage for capacity planning"
    ),
    "adoption": RoleDefault(
        role=Department.OPERATIONS,
        term="adoption",
        default_interpretation="Feature Adoption",
        confidence=0.80,
        rationale="Feature adoption impacts support volume"
    ),
    "engagement": RoleDefault(
        role=Department.OPERATIONS,
        term="engagement",
        default_interpretation="Login Frequency",
        confidence=0.82,
        rationale="Engagement baseline for support context"
    ),
    "conversion": RoleDefault(
        role=Department.OPERATIONS,
        term="conversion",
        default_interpretation="Trial to Paid",
        confidence=0.78,
        rationale="Trial support for conversion"
    ),
    "quarter": RoleDefault(
        role=Department.OPERATIONS,
        term="quarter",
        default_interpretation="Calendar Quarter",
        confidence=0.85,
        rationale="Operational reporting on calendar quarters"
    ),
    "month": RoleDefault(
        role=Department.OPERATIONS,
        term="month",
        default_interpretation="Previous Calendar Month",
        confidence=0.88,
        rationale="Monthly operational reviews"
    ),
    "year": RoleDefault(
        role=Department.OPERATIONS,
        term="year",
        default_interpretation="Calendar Year",
        confidence=0.85,
        rationale="Annual operational planning"
    ),
    "current": RoleDefault(
        role=Department.OPERATIONS,
        term="current",
        default_interpretation="Period-to-Date",
        confidence=0.85,
        rationale="Current period operational metrics"
    ),
    "last": RoleDefault(
        role=Department.OPERATIONS,
        term="last",
        default_interpretation="Most Recent Complete Period",
        confidence=0.88,
        rationale="Complete periods for operational analysis"
    ),
    "ticket": RoleDefault(
        role=Department.OPERATIONS,
        term="ticket",
        default_interpretation="Open Tickets",
        confidence=0.95,
        rationale="Open tickets are primary operational concern"
    ),
    "response_time": RoleDefault(
        role=Department.OPERATIONS,
        term="response_time",
        default_interpretation="First Response Time",
        confidence=0.95,
        rationale="FRT is key SLA metric"
    ),
    "satisfaction": RoleDefault(
        role=Department.OPERATIONS,
        term="satisfaction",
        default_interpretation="CSAT Score",
        confidence=0.95,
        rationale="CSAT directly measures support quality"
    ),
    "volume": RoleDefault(
        role=Department.OPERATIONS,
        term="volume",
        default_interpretation="Ticket Volume",
        confidence=0.95,
        rationale="Ticket volume for capacity planning"
    ),
    "trend": RoleDefault(
        role=Department.OPERATIONS,
        term="trend",
        default_interpretation="Period-over-Period",
        confidence=0.88,
        rationale="Sequential trends for operational adjustments"
    )
}


# =============================================================================
# AGGREGATE ALL DEFAULTS
# =============================================================================

ALL_ROLE_DEFAULTS = {
    Department.FINANCE: FINANCE_DEFAULTS,
    Department.SALES: SALES_DEFAULTS,
    Department.PRODUCT: PRODUCT_DEFAULTS,
    Department.OPERATIONS: OPERATIONS_DEFAULTS
}


def get_default_for_role(term: str, role: Department) -> Optional[RoleDefault]:
    """Get the default interpretation for a term given a user's role."""
    role_defaults = ALL_ROLE_DEFAULTS.get(role, {})
    return role_defaults.get(term.lower())


def get_all_defaults_for_term(term: str) -> Dict[Department, RoleDefault]:
    """Get all role-based defaults for a specific term."""
    defaults = {}
    for role, role_defaults in ALL_ROLE_DEFAULTS.items():
        if term.lower() in role_defaults:
            defaults[role] = role_defaults[term.lower()]
    return defaults


def compare_role_defaults(term: str) -> List[Dict]:
    """
    Compare how different roles interpret the same term.

    Returns list of role interpretations for cross-functional analysis.
    """
    all_defaults = get_all_defaults_for_term(term)
    comparisons = []

    for role, default in all_defaults.items():
        comparisons.append({
            "role": role.value,
            "interpretation": default.default_interpretation,
            "confidence": default.confidence,
            "rationale": default.rationale
        })

    return comparisons


def get_role_conflicts(term: str) -> bool:
    """
    Check if a term has conflicting interpretations across roles.

    Returns True if different roles have different default interpretations.
    """
    all_defaults = get_all_defaults_for_term(term)
    if len(all_defaults) <= 1:
        return False

    interpretations = set(default.default_interpretation for default in all_defaults.values())
    return len(interpretations) > 1


# Statistics
def get_role_defaults_stats() -> Dict:
    """Get statistics about role-based defaults."""
    total_defaults = sum(len(defaults) for defaults in ALL_ROLE_DEFAULTS.values())
    terms_with_conflicts = sum(
        1 for term in set(
            term for defaults in ALL_ROLE_DEFAULTS.values() for term in defaults.keys()
        ) if get_role_conflicts(term)
    )

    return {
        "total_role_defaults": total_defaults,
        "roles": len(ALL_ROLE_DEFAULTS),
        "finance_defaults": len(FINANCE_DEFAULTS),
        "sales_defaults": len(SALES_DEFAULTS),
        "product_defaults": len(PRODUCT_DEFAULTS),
        "operations_defaults": len(OPERATIONS_DEFAULTS),
        "terms_with_conflicts": terms_with_conflicts
    }


if __name__ == "__main__":
    stats = get_role_defaults_stats()
    print("Role-Based Defaults Statistics:")
    print(f"  Total role defaults: {stats['total_role_defaults']}")
    print(f"  Finance defaults: {stats['finance_defaults']}")
    print(f"  Sales defaults: {stats['sales_defaults']}")
    print(f"  Product defaults: {stats['product_defaults']}")
    print(f"  Operations defaults: {stats['operations_defaults']}")
    print(f"  Terms with role conflicts: {stats['terms_with_conflicts']}")
    print()
    print("Example conflict - 'revenue':")
    for comp in compare_role_defaults("revenue"):
        print(f"  {comp['role']}: {comp['interpretation']}")
