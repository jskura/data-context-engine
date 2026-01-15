"""
Role Defaults - Shared role configuration for Talk to My Data

Centralizes role-based defaults used by both ContextBuilder and LearningManager.
This eliminates duplication and ensures consistency across the codebase.
"""

from typing import Dict, List, Any


# Role-specific default configurations
# Keys should be lowercase with underscores (e.g., "sales_manager")
ROLE_DEFAULTS: Dict[str, Dict[str, Any]] = {
    "sales": {
        "metrics": ["revenue", "deals", "pipeline", "win_rate"],
        "segments": ["region", "rep", "stage"],
        "filters": {},
        "time_period": "calendar"
    },
    "sales_manager": {
        "metrics": ["revenue", "quota_attainment", "team_performance", "pipeline"],
        "segments": ["region", "rep"],
        "filters": {},
        "time_period": "calendar"
    },
    "finance": {
        "metrics": ["revenue", "mrr", "arr", "cash_flow", "burn_rate"],
        "segments": ["segment", "product", "region"],
        "filters": {},
        "time_period": "fiscal"
    },
    "marketing": {
        "metrics": ["leads", "conversions", "cac", "ltv", "campaigns"],
        "segments": ["channel", "campaign", "source"],
        "filters": {},
        "time_period": "calendar"
    },
    "product": {
        "metrics": ["usage", "engagement", "retention", "nps", "dau", "mau"],
        "segments": ["feature", "cohort", "platform"],
        "filters": {},
        "time_period": "calendar"
    },
    "executive": {
        "metrics": ["revenue", "growth", "churn", "efficiency", "runway"],
        "segments": ["business_unit", "region"],
        "filters": {},
        "time_period": "fiscal"
    },
    "analyst": {
        "metrics": [],  # Analysts explore everything
        "segments": [],
        "filters": {},
        "time_period": "calendar"
    },
    "support": {
        "metrics": ["tickets", "resolution_time", "csat", "nps"],
        "segments": ["category", "priority", "agent"],
        "filters": {},
        "time_period": "calendar"
    }
}

# Default values when role is not found
DEFAULT_ROLE_CONFIG: Dict[str, Any] = {
    "metrics": [],
    "segments": [],
    "filters": {},
    "time_period": "calendar"
}


def normalize_role(role: str) -> str:
    """Normalize role string for lookup."""
    return role.lower().replace(" ", "_")


def get_role_defaults(role: str) -> Dict[str, Any]:
    """
    Get default settings for a role.

    Args:
        role: User's role (case-insensitive, spaces converted to underscores)

    Returns:
        Dictionary with metrics, segments, filters, and time_period
    """
    role_key = normalize_role(role)
    return ROLE_DEFAULTS.get(role_key, DEFAULT_ROLE_CONFIG).copy()


def get_role_metrics(role: str) -> List[str]:
    """Get default metrics for a role."""
    return get_role_defaults(role).get("metrics", [])


def get_role_segments(role: str) -> List[str]:
    """Get default segments for a role."""
    return get_role_defaults(role).get("segments", [])


def get_role_time_period(role: str) -> str:
    """Get default time period preference for a role."""
    return get_role_defaults(role).get("time_period", "calendar")
