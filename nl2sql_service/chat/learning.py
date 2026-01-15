"""
Learning Module - Role-based learning for Talk to My Data

Phase 17.3: Implements learning and personalization features:
- Role-based learning: Corrections apply to similar roles
- Feedback integration: Skip clarification after learning
- Token budget tracking with warnings

Design Principle:
- "Learn for similar roles" - When a Sales Manager clarifies "revenue" means
  "net_revenue", other Sales Managers benefit from that learning.
"""

import json
from datetime import datetime, timedelta
from dataclasses import dataclass, field, asdict
from typing import Optional, List, Dict, Any, Tuple
from enum import Enum

from .memory import MemoryManager, UserMemory, get_memory_manager


# =============================================================================
# Data Models
# =============================================================================

class LearningSource(str, Enum):
    """Source of a learned preference."""
    USER_CLARIFICATION = "user_clarification"  # User selected from options
    USER_CORRECTION = "user_correction"  # User edited SQL
    ROLE_LEARNING = "role_learning"  # Learned from similar role
    ADMIN_DEFAULT = "admin_default"  # Admin-set default


@dataclass
class RoleLearning:
    """
    Learning shared across users with the same role.

    When a user clarifies a term, this learning propagates to all users
    with the same role (with lower confidence than personal preference).
    """
    role: str  # e.g., "sales_manager"
    term: str  # e.g., "revenue"
    preferred_meaning: str  # e.g., "net_revenue"
    confidence: float = 0.7  # Lower than user preference (1.0)

    # Learning metadata
    learned_from_user: str = ""  # First user who taught this
    confirmed_by_count: int = 1  # How many users confirmed
    confirmed_by_users: List[str] = field(default_factory=list)

    # Timestamps
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    last_confirmed: str = field(default_factory=lambda: datetime.utcnow().isoformat())

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "RoleLearning":
        return cls(**data)


@dataclass
class LearningResult:
    """Result of checking if we've learned a term's meaning."""
    is_learned: bool = False
    preferred_meaning: Optional[str] = None
    confidence: float = 0.0
    source: Optional[LearningSource] = None
    should_show_note: bool = False  # Show "Using your preferred definition"
    note_text: Optional[str] = None


@dataclass
class TokenBudget:
    """Token budget tracking for context size."""
    max_tokens: int = 8000  # Default context window budget
    warning_threshold: float = 0.8  # Warn at 80%

    current_tokens: int = 0
    messages_included: int = 0
    tables_included: int = 0

    is_warning: bool = False
    warning_message: Optional[str] = None

    def update(self, tokens: int, messages: int = 0, tables: int = 0):
        """Update token count."""
        self.current_tokens = tokens
        self.messages_included = messages
        self.tables_included = tables

        usage_pct = self.current_tokens / self.max_tokens
        if usage_pct >= self.warning_threshold:
            self.is_warning = True
            self.warning_message = (
                f"Context is {usage_pct:.0%} full ({self.current_tokens:,}/{self.max_tokens:,} tokens). "
                f"Consider starting a new conversation for best results."
            )
        else:
            self.is_warning = False
            self.warning_message = None

    @property
    def usage_percentage(self) -> float:
        return self.current_tokens / self.max_tokens if self.max_tokens > 0 else 0


# =============================================================================
# Learning Manager
# =============================================================================

class LearningManager:
    """
    Manages role-based learning and personalization.

    Learning Priority:
    1. User's personal preference (confidence 1.0)
    2. Role-based learning (confidence 0.7-0.95)
    3. Organization defaults (confidence 0.5)
    """

    def __init__(self):
        self._memory_manager: Optional[MemoryManager] = None
        self._role_learnings: Dict[str, Dict[str, RoleLearning]] = {}  # role -> term -> learning
        self._token_budgets: Dict[str, TokenBudget] = {}  # conversation_id -> budget
        self._initialized = False

    async def initialize(self) -> bool:
        """Initialize learning manager."""
        try:
            self._memory_manager = get_memory_manager()
            await self._memory_manager.initialize()

            # Load role learnings from Neo4j
            await self._load_role_learnings()

            self._initialized = True
            return True
        except Exception as e:
            print(f"Warning: Learning manager init failed: {e}")
            return False

    # =========================================================================
    # Learning Check
    # =========================================================================

    async def check_term_learned(
        self,
        term: str,
        user_id: Optional[str] = None,
        user_role: Optional[str] = None
    ) -> LearningResult:
        """
        Check if we've learned the meaning of a term.

        Priority:
        1. User's personal preference
        2. Role-based learning
        3. No learning found

        Args:
            term: The ambiguous term
            user_id: User identifier
            user_role: User's business role

        Returns:
            LearningResult with preferred meaning if learned
        """
        result = LearningResult()

        # 1. Check user's personal preference (highest priority)
        if user_id and self._memory_manager:
            user_memory = await self._memory_manager.get_user_memory(user_id)
            user_pref = user_memory.get_term_preference(term)

            if user_pref:
                pref = user_memory.term_preferences.get(term)
                result.is_learned = True
                result.preferred_meaning = user_pref
                result.confidence = pref.confidence if pref else 1.0
                result.source = LearningSource.USER_CLARIFICATION
                result.should_show_note = True
                result.note_text = f"Using your preferred definition: {user_pref}"
                return result

        # 2. Check role-based learning
        if user_role:
            role_learning = self._get_role_learning(user_role, term)
            if role_learning and role_learning.confidence >= 0.7:
                result.is_learned = True
                result.preferred_meaning = role_learning.preferred_meaning
                result.confidence = role_learning.confidence
                result.source = LearningSource.ROLE_LEARNING
                result.should_show_note = True
                result.note_text = (
                    f"Based on preferences of other {user_role}s: "
                    f"{role_learning.preferred_meaning}"
                )
                return result

        # 3. No learning found
        return result

    # =========================================================================
    # Learning Recording
    # =========================================================================

    async def record_learning(
        self,
        term: str,
        preferred_meaning: str,
        user_id: str,
        user_role: Optional[str] = None,
        source: LearningSource = LearningSource.USER_CLARIFICATION
    ):
        """
        Record a learned preference.

        Updates:
        1. User's personal preference
        2. Role-based learning (if role provided)

        Args:
            term: The clarified term
            preferred_meaning: User's chosen meaning
            user_id: User identifier
            user_role: User's business role
            source: How the learning was acquired
        """
        # 1. Update user's personal preference
        if self._memory_manager:
            user_memory = await self._memory_manager.get_user_memory(user_id)
            user_memory.learn_term_preference(term, preferred_meaning)

            # Update role if provided
            if user_role and not user_memory.role:
                user_memory.role = user_role

            await self._memory_manager.save_user_memory(user_memory)

        # 2. Update role-based learning
        if user_role:
            await self._update_role_learning(
                role=user_role,
                term=term,
                preferred_meaning=preferred_meaning,
                user_id=user_id
            )

    async def _update_role_learning(
        self,
        role: str,
        term: str,
        preferred_meaning: str,
        user_id: str
    ):
        """Update role-based learning when a user clarifies a term."""
        role_lower = role.lower().replace(" ", "_")

        if role_lower not in self._role_learnings:
            self._role_learnings[role_lower] = {}

        existing = self._role_learnings[role_lower].get(term)

        if existing:
            if existing.preferred_meaning == preferred_meaning:
                # Same meaning - increase confidence
                if user_id not in existing.confirmed_by_users:
                    existing.confirmed_by_count += 1
                    existing.confirmed_by_users.append(user_id)
                    existing.last_confirmed = datetime.utcnow().isoformat()

                    # Increase confidence based on confirmations
                    existing.confidence = min(0.95, 0.7 + (existing.confirmed_by_count - 1) * 0.05)
            else:
                # Different meaning - check if new is more popular
                # For now, keep the more confirmed one
                pass
        else:
            # New learning for this role
            self._role_learnings[role_lower][term] = RoleLearning(
                role=role_lower,
                term=term,
                preferred_meaning=preferred_meaning,
                learned_from_user=user_id,
                confirmed_by_users=[user_id]
            )

        # Persist to Neo4j
        await self._persist_role_learning(role_lower, term)

    def _get_role_learning(self, role: str, term: str) -> Optional[RoleLearning]:
        """Get role-based learning for a term."""
        role_lower = role.lower().replace(" ", "_")
        if role_lower in self._role_learnings:
            return self._role_learnings[role_lower].get(term)
        return None

    # =========================================================================
    # Token Budget
    # =========================================================================

    def get_token_budget(self, conversation_id: str) -> TokenBudget:
        """Get or create token budget for a conversation."""
        if conversation_id not in self._token_budgets:
            self._token_budgets[conversation_id] = TokenBudget()
        return self._token_budgets[conversation_id]

    def update_token_budget(
        self,
        conversation_id: str,
        tokens: int,
        messages: int = 0,
        tables: int = 0
    ) -> TokenBudget:
        """Update token budget and check for warnings."""
        budget = self.get_token_budget(conversation_id)
        budget.update(tokens, messages, tables)
        return budget

    def estimate_tokens(self, text: str) -> int:
        """
        Estimate token count for text.

        Rough estimate: ~4 characters per token for English.
        """
        return len(text) // 4

    # =========================================================================
    # Personalization Features
    # =========================================================================

    async def get_personalized_defaults(
        self,
        user_id: Optional[str],
        user_role: Optional[str]
    ) -> Dict[str, Any]:
        """
        Get personalized defaults for a user.

        Combines:
        1. User's personal settings
        2. Role-based defaults
        3. Organization defaults
        """
        defaults = {
            "time_period": "calendar",
            "metrics": [],
            "segments": [],
            "filters": {},
            "excluded_segments": [],
            "term_preferences": {}
        }

        # 1. Organization defaults (lowest priority)
        if self._memory_manager:
            org_memory = self._memory_manager.get_org_memory()
            # Use org defaults as base

        # 2. Role-based defaults
        if user_role:
            role_defaults = self._get_role_defaults(user_role)
            defaults.update(role_defaults)

            # Add role learnings
            role_lower = user_role.lower().replace(" ", "_")
            if role_lower in self._role_learnings:
                for term, learning in self._role_learnings[role_lower].items():
                    if learning.confidence >= 0.7:
                        defaults["term_preferences"][term] = learning.preferred_meaning

        # 3. User personal settings (highest priority)
        if user_id and self._memory_manager:
            user_memory = await self._memory_manager.get_user_memory(user_id)

            if user_memory.default_time_period:
                defaults["time_period"] = user_memory.default_time_period
            if user_memory.preferred_metrics:
                defaults["metrics"] = user_memory.preferred_metrics
            if user_memory.default_segments:
                defaults["segments"] = user_memory.default_segments
            if user_memory.default_filters:
                defaults["filters"] = user_memory.default_filters
            if user_memory.excluded_segments:
                defaults["excluded_segments"] = user_memory.excluded_segments

            # User's term preferences override role learnings
            for term, pref in user_memory.term_preferences.items():
                defaults["term_preferences"][term] = pref.preferred_meaning

        return defaults

    def _get_role_defaults(self, role: str) -> Dict[str, Any]:
        """Get default settings for a role."""
        role_lower = role.lower().replace(" ", "_")

        role_configs = {
            "sales": {
                "metrics": ["revenue", "deals", "pipeline", "win_rate"],
                "segments": ["region", "rep", "stage"],
                "time_period": "calendar"
            },
            "sales_manager": {
                "metrics": ["revenue", "quota_attainment", "team_performance", "pipeline"],
                "segments": ["region", "rep"],
                "time_period": "calendar"
            },
            "finance": {
                "metrics": ["revenue", "mrr", "arr", "cash_flow", "burn_rate"],
                "segments": ["segment", "product", "region"],
                "time_period": "fiscal"
            },
            "marketing": {
                "metrics": ["leads", "conversions", "cac", "ltv", "campaigns"],
                "segments": ["channel", "campaign", "source"],
                "time_period": "calendar"
            },
            "product": {
                "metrics": ["usage", "engagement", "retention", "nps", "dau", "mau"],
                "segments": ["feature", "cohort", "platform"],
                "time_period": "calendar"
            },
            "executive": {
                "metrics": ["revenue", "growth", "churn", "efficiency", "runway"],
                "segments": ["business_unit", "region"],
                "time_period": "fiscal"
            },
            "analyst": {
                "metrics": [],  # Analysts explore everything
                "segments": [],
                "time_period": "calendar"
            },
            "support": {
                "metrics": ["tickets", "resolution_time", "csat", "nps"],
                "segments": ["category", "priority", "agent"],
                "time_period": "calendar"
            }
        }

        return role_configs.get(role_lower, {"metrics": [], "segments": [], "time_period": "calendar"})

    # =========================================================================
    # Feedback Integration
    # =========================================================================

    async def process_feedback(
        self,
        conversation_id: str,
        message_id: str,
        feedback_type: str,  # "thumbs_up", "thumbs_down", "correction"
        feedback_data: Optional[Dict[str, Any]] = None,
        user_id: Optional[str] = None,
        user_role: Optional[str] = None
    ):
        """
        Process user feedback on a response.

        Feedback types:
        - thumbs_up: Positive feedback, reinforces learning
        - thumbs_down: Negative feedback, marks for review
        - correction: User provided correct answer, learn from it
        """
        if feedback_type == "correction" and feedback_data and user_id:
            # User corrected the answer - learn from it
            if "term" in feedback_data and "correct_meaning" in feedback_data:
                await self.record_learning(
                    term=feedback_data["term"],
                    preferred_meaning=feedback_data["correct_meaning"],
                    user_id=user_id,
                    user_role=user_role,
                    source=LearningSource.USER_CORRECTION
                )

        elif feedback_type == "thumbs_up" and user_id:
            # Positive feedback - reinforce current learning
            # Could increase confidence of recent clarifications
            pass

        elif feedback_type == "thumbs_down":
            # Negative feedback - log for analysis
            # Don't automatically change learning
            pass

    # =========================================================================
    # Neo4j Persistence
    # =========================================================================

    async def _load_role_learnings(self):
        """Load role learnings from Neo4j."""
        if not self._memory_manager or not self._memory_manager._neo4j_manager:
            return

        try:
            manager = self._memory_manager._neo4j_manager
            if not manager.is_available:
                return

            driver = manager._driver
            with driver.session() as session:
                result = session.run("""
                    MATCH (rl:RoleLearning)
                    RETURN rl
                """)

                for record in result:
                    node = record["rl"]
                    role = node["role"]
                    term = node["term"]

                    if role not in self._role_learnings:
                        self._role_learnings[role] = {}

                    self._role_learnings[role][term] = RoleLearning(
                        role=role,
                        term=term,
                        preferred_meaning=node["preferred_meaning"],
                        confidence=node.get("confidence", 0.7),
                        learned_from_user=node.get("learned_from_user", ""),
                        confirmed_by_count=node.get("confirmed_by_count", 1),
                        confirmed_by_users=node.get("confirmed_by_users", []),
                        created_at=node.get("created_at", datetime.utcnow().isoformat()),
                        last_confirmed=node.get("last_confirmed", datetime.utcnow().isoformat())
                    )
        except Exception as e:
            print(f"Warning: Failed to load role learnings: {e}")

    async def _persist_role_learning(self, role: str, term: str):
        """Persist role learning to Neo4j."""
        if not self._memory_manager or not self._memory_manager._neo4j_manager:
            return

        try:
            manager = self._memory_manager._neo4j_manager
            if not manager.is_available:
                return

            learning = self._role_learnings.get(role, {}).get(term)
            if not learning:
                return

            driver = manager._driver
            with driver.session() as session:
                session.run("""
                    MERGE (rl:RoleLearning {role: $role, term: $term})
                    SET rl.preferred_meaning = $preferred_meaning,
                        rl.confidence = $confidence,
                        rl.learned_from_user = $learned_from_user,
                        rl.confirmed_by_count = $confirmed_by_count,
                        rl.confirmed_by_users = $confirmed_by_users,
                        rl.created_at = $created_at,
                        rl.last_confirmed = $last_confirmed
                """,
                    role=learning.role,
                    term=learning.term,
                    preferred_meaning=learning.preferred_meaning,
                    confidence=learning.confidence,
                    learned_from_user=learning.learned_from_user,
                    confirmed_by_count=learning.confirmed_by_count,
                    confirmed_by_users=learning.confirmed_by_users,
                    created_at=learning.created_at,
                    last_confirmed=learning.last_confirmed
                )
        except Exception as e:
            print(f"Warning: Failed to persist role learning: {e}")


# =============================================================================
# Singleton
# =============================================================================

_learning_manager: Optional[LearningManager] = None


def get_learning_manager() -> LearningManager:
    """Get or create learning manager singleton."""
    global _learning_manager
    if _learning_manager is None:
        _learning_manager = LearningManager()
    return _learning_manager


async def initialize_learning_manager() -> bool:
    """Initialize the learning manager."""
    manager = get_learning_manager()
    return await manager.initialize()
