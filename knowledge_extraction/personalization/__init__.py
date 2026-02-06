"""
Personalization Engine.

Provides role-based entity scoring, user preference storage,
and context personalization.
"""

from .models import UserProfile, RoleType, RoleRelevanceScore
from .role_scorer import RoleScorer
from .preferences import UserPreferenceStore

__all__ = [
    "UserProfile",
    "RoleType",
    "RoleRelevanceScore",
    "RoleScorer",
    "UserPreferenceStore",
]
