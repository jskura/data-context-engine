"""
Role filter — prioritizes and filters tables based on user role.

Different roles care about different tables. A FINANCE user cares most
about revenue/ARR tables; a MARKETING user cares about campaigns.
"""

from __future__ import annotations


# Tables that each role considers most important (by name substring)
ROLE_PRIORITIES: dict[str, list[str]] = {
    "SALES": ["deal", "opportunity", "pipeline", "customer", "account", "arr"],
    "MARKETING": ["campaign", "lead", "funnel", "conversion", "channel", "attribution"],
    "FINANCE": ["arr", "revenue", "invoice", "payment", "subscription", "churn"],
    "ENGINEERING": ["event", "log", "metric", "usage", "performance", "error"],
    "DATA": [],  # Data team sees everything equally
    "EXECUTIVE": ["arr", "revenue", "churn", "customer", "growth", "kpi"],
}


def filter_for_role(tables: list[dict], role: str) -> list[dict]:
    """
    Reorder tables to prioritize role-relevant ones.

    Does not remove tables — just moves role-relevant ones to the top.
    """
    role_upper = role.upper()
    priorities = ROLE_PRIORITIES.get(role_upper, [])
    if not priorities:
        return tables

    def priority_score(table: dict) -> int:
        name = table.get("name", "").lower()
        desc = table.get("description", "").lower()
        for i, keyword in enumerate(priorities):
            if keyword in name or keyword in desc:
                return i
        return len(priorities) + 1

    return sorted(tables, key=priority_score)
