"""
Memory Manager - Multi-layer memory for Talk to My Data

Implements the 3-layer memory architecture from TDD Section 5.1:
- Session Memory: Ephemeral, current conversation context
- User Memory: Persistent preferences and patterns
- Organization Memory: Shared knowledge across users

Design Principles:
- User preferences win over org defaults (User Sovereignty)
- Full history retained (Memory Persistence)
- Learn for similar roles (Learning Scope)
"""

import json
from datetime import datetime, timedelta
from dataclasses import dataclass, field, asdict
from typing import Optional, List, Dict, Any, Set
from enum import Enum

from ..memory.session_manager import get_session_manager


# =============================================================================
# Data Models
# =============================================================================

@dataclass
class QueryPattern:
    """A frequently asked query pattern."""
    pattern: str  # e.g., "revenue by {segment}"
    count: int = 1
    last_used: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    avg_confidence: float = 0.0


@dataclass
class TermPreference:
    """User's disambiguation preference for a term."""
    term: str  # e.g., "revenue"
    preferred_meaning: str  # e.g., "net_revenue"
    confidence: float = 1.0  # How confident we are in this preference
    usage_count: int = 1
    last_used: str = field(default_factory=lambda: datetime.utcnow().isoformat())


@dataclass
class FilterContext:
    """An active filter from conversation context."""
    field: str  # e.g., "region"
    operator: str  # e.g., "="
    value: Any  # e.g., "APAC"
    source: str  # "explicit" or "implicit"
    turn_number: int = 0  # When this filter was introduced


@dataclass
class SessionMemory:
    """
    Ephemeral session-level memory.

    Tracks the current conversation state including:
    - Recent turns for context
    - Active filters to carry forward
    - Referenced entities
    - Pending clarifications
    """
    session_id: str
    conversation_id: str

    # Conversation state
    turn_count: int = 0
    recent_questions: List[str] = field(default_factory=list)
    recent_answers: List[str] = field(default_factory=list)

    # Active context
    active_filters: List[FilterContext] = field(default_factory=list)
    referenced_tables: Set[str] = field(default_factory=set)
    referenced_entities: Dict[str, Any] = field(default_factory=dict)

    # Clarification state
    pending_clarification: Optional[str] = None
    clarification_round: int = 0

    # Temporal context
    temporal_context: Optional[str] = None  # e.g., "this quarter", "last month"

    # Carry-over hints
    last_sql: Optional[str] = None
    last_tables: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        """Convert to dictionary for serialization."""
        data = asdict(self)
        data['referenced_tables'] = list(self.referenced_tables)
        data['active_filters'] = [asdict(f) for f in self.active_filters]
        return data

    def add_turn(self, question: str, answer: str):
        """Add a conversation turn."""
        self.turn_count += 1
        self.recent_questions.append(question)
        self.recent_answers.append(answer)

        # Keep only last 10 turns
        if len(self.recent_questions) > 10:
            self.recent_questions = self.recent_questions[-10:]
            self.recent_answers = self.recent_answers[-10:]

    def add_filter(self, filter_ctx: FilterContext):
        """Add an active filter."""
        # Update existing filter for same field or add new
        for i, f in enumerate(self.active_filters):
            if f.field == filter_ctx.field:
                self.active_filters[i] = filter_ctx
                return
        self.active_filters.append(filter_ctx)

    def get_context_summary(self) -> str:
        """Get a summary of current context for LLM prompts."""
        parts = []

        if self.active_filters:
            filters = [f"{f.field} {f.operator} {f.value}" for f in self.active_filters]
            parts.append(f"Active filters: {', '.join(filters)}")

        if self.temporal_context:
            parts.append(f"Time period: {self.temporal_context}")

        if self.referenced_tables:
            parts.append(f"Tables in context: {', '.join(self.referenced_tables)}")

        if self.recent_questions:
            parts.append(f"Previous question: {self.recent_questions[-1]}")

        return "; ".join(parts) if parts else "No prior context"


@dataclass
class UserMemory:
    """
    Persistent user-level memory.

    Stores preferences, patterns, and learning:
    - Default time periods and segments
    - Term disambiguation preferences
    - Frequently asked questions
    - Excluded segments (e.g., test accounts)
    """
    user_id: str
    role: Optional[str] = None
    department: Optional[str] = None

    # Preferences
    default_time_period: str = "calendar"  # "calendar", "fiscal", "trailing"
    preferred_metrics: List[str] = field(default_factory=list)
    default_segments: List[str] = field(default_factory=list)
    visualization_preference: str = "both"  # "charts", "tables", "both"

    # Context defaults
    default_filters: Dict[str, Any] = field(default_factory=dict)
    excluded_segments: List[str] = field(default_factory=list)

    # Disambiguation memory (key feature)
    term_preferences: Dict[str, TermPreference] = field(default_factory=dict)

    # Usage patterns
    frequently_asked: List[QueryPattern] = field(default_factory=list)
    total_queries: int = 0
    successful_queries: int = 0

    # Timestamps
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    last_active: str = field(default_factory=lambda: datetime.utcnow().isoformat())

    def to_dict(self) -> dict:
        """Convert to dictionary for serialization."""
        data = asdict(self)
        data['term_preferences'] = {
            k: asdict(v) for k, v in self.term_preferences.items()
        }
        data['frequently_asked'] = [asdict(q) for q in self.frequently_asked]
        return data

    def learn_term_preference(self, term: str, meaning: str):
        """Learn user's preferred meaning for a term."""
        if term in self.term_preferences:
            pref = self.term_preferences[term]
            if pref.preferred_meaning == meaning:
                pref.usage_count += 1
                pref.confidence = min(1.0, pref.confidence + 0.1)
            else:
                # User changed preference
                pref.preferred_meaning = meaning
                pref.confidence = 0.7  # Reset confidence
                pref.usage_count = 1
            pref.last_used = datetime.utcnow().isoformat()
        else:
            self.term_preferences[term] = TermPreference(
                term=term,
                preferred_meaning=meaning
            )

    def get_term_preference(self, term: str) -> Optional[str]:
        """Get user's preferred meaning for a term."""
        if term in self.term_preferences:
            return self.term_preferences[term].preferred_meaning
        return None

    def record_query(self, pattern: str, confidence: float, success: bool):
        """Record a query pattern for learning."""
        self.total_queries += 1
        if success:
            self.successful_queries += 1

        # Update or add pattern
        for q in self.frequently_asked:
            if q.pattern == pattern:
                q.count += 1
                q.last_used = datetime.utcnow().isoformat()
                q.avg_confidence = (q.avg_confidence * (q.count - 1) + confidence) / q.count
                return

        self.frequently_asked.append(QueryPattern(
            pattern=pattern,
            avg_confidence=confidence
        ))

        # Keep only top 20 patterns
        self.frequently_asked.sort(key=lambda x: x.count, reverse=True)
        self.frequently_asked = self.frequently_asked[:20]


@dataclass
class OrganizationMemory:
    """
    Shared organization-level memory.

    Contains common knowledge:
    - Standard metric definitions
    - Common business terms
    - Popular queries across org
    - Data quality warnings
    """
    org_id: str = "default"

    # Business terms and definitions
    business_terms: Dict[str, str] = field(default_factory=dict)
    metric_definitions: Dict[str, str] = field(default_factory=dict)

    # Popular patterns (aggregated from all users)
    popular_queries: List[QueryPattern] = field(default_factory=list)

    # Data quality
    data_warnings: Dict[str, str] = field(default_factory=dict)
    stale_tables: List[str] = field(default_factory=list)

    # Recent changes
    recent_schema_changes: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict:
        """Convert to dictionary for serialization."""
        data = asdict(self)
        data['popular_queries'] = [asdict(q) for q in self.popular_queries]
        return data


# =============================================================================
# Memory Manager
# =============================================================================

class MemoryManager:
    """
    Manages the 3-layer memory architecture.

    Memory Priority (User Sovereignty):
    1. Session memory (current context)
    2. User memory (personal preferences)
    3. Organization memory (shared knowledge)
    """

    def __init__(self):
        self._session_memories: Dict[str, SessionMemory] = {}
        self._user_memories: Dict[str, UserMemory] = {}
        self._org_memory: Optional[OrganizationMemory] = None
        self._neo4j_manager = None
        self._initialized = False

    async def initialize(self) -> bool:
        """Initialize memory manager with Neo4j connection."""
        try:
            self._neo4j_manager = get_session_manager()
            self._org_memory = OrganizationMemory()
            self._initialized = True
            return True
        except Exception as e:
            print(f"Warning: Memory manager init failed: {e}")
            self._org_memory = OrganizationMemory()
            return False

    # =========================================================================
    # Session Memory
    # =========================================================================

    def get_session_memory(
        self,
        session_id: str,
        conversation_id: str
    ) -> SessionMemory:
        """Get or create session memory."""
        key = f"{session_id}:{conversation_id}"
        if key not in self._session_memories:
            self._session_memories[key] = SessionMemory(
                session_id=session_id,
                conversation_id=conversation_id
            )
        return self._session_memories[key]

    def update_session_from_response(
        self,
        session_memory: SessionMemory,
        question: str,
        answer: str,
        sql: Optional[str] = None,
        tables: Optional[List[str]] = None,
        filters: Optional[List[Dict[str, Any]]] = None
    ):
        """Update session memory after a response."""
        # Add conversation turn
        session_memory.add_turn(question, answer)

        # Store SQL for reference
        if sql:
            session_memory.last_sql = sql

        # Update referenced tables
        if tables:
            session_memory.last_tables = tables
            session_memory.referenced_tables.update(tables)

        # Extract and store filters from response
        if filters:
            for f in filters:
                session_memory.add_filter(FilterContext(
                    field=f.get('field', ''),
                    operator=f.get('operator', '='),
                    value=f.get('value'),
                    source='explicit',
                    turn_number=session_memory.turn_count
                ))

    def extract_implicit_filters(
        self,
        session_memory: SessionMemory,
        question: str
    ) -> List[FilterContext]:
        """
        Extract implicit filters from question context.

        E.g., "Show me more details" carries forward previous filters.
        """
        implicit_filters = []
        question_lower = question.lower()

        # Carry-over keywords
        carry_over_phrases = [
            "more details", "drill down", "break down", "tell me more",
            "show more", "expand on", "same", "those", "that"
        ]

        should_carry_over = any(phrase in question_lower for phrase in carry_over_phrases)

        if should_carry_over and session_memory.active_filters:
            # Carry over existing filters
            for f in session_memory.active_filters:
                implicit_filters.append(FilterContext(
                    field=f.field,
                    operator=f.operator,
                    value=f.value,
                    source='implicit',
                    turn_number=session_memory.turn_count
                ))

        return implicit_filters

    # =========================================================================
    # User Memory
    # =========================================================================

    async def get_user_memory(self, user_id: str) -> UserMemory:
        """Get or create/load user memory."""
        if user_id in self._user_memories:
            return self._user_memories[user_id]

        # Try to load from Neo4j
        user_memory = await self._load_user_memory(user_id)
        if user_memory:
            self._user_memories[user_id] = user_memory
            return user_memory

        # Create new
        user_memory = UserMemory(user_id=user_id)
        self._user_memories[user_id] = user_memory
        return user_memory

    async def save_user_memory(self, user_memory: UserMemory):
        """Persist user memory to Neo4j."""
        user_memory.last_active = datetime.utcnow().isoformat()
        self._user_memories[user_memory.user_id] = user_memory
        await self._persist_user_memory(user_memory)

    async def _load_user_memory(self, user_id: str) -> Optional[UserMemory]:
        """Load user memory from Neo4j."""
        if not self._neo4j_manager or not self._neo4j_manager.is_available:
            return None

        try:
            driver = self._neo4j_manager._driver
            with driver.session() as session:
                result = session.run("""
                    MATCH (u:UserMemory {user_id: $user_id})
                    RETURN u
                """, user_id=user_id)

                record = result.single()
                if not record:
                    return None

                node = record["u"]

                # Reconstruct UserMemory
                memory = UserMemory(
                    user_id=node["user_id"],
                    role=node.get("role"),
                    department=node.get("department"),
                    default_time_period=node.get("default_time_period", "calendar"),
                    preferred_metrics=node.get("preferred_metrics", []),
                    default_segments=node.get("default_segments", []),
                    visualization_preference=node.get("visualization_preference", "both"),
                    default_filters=json.loads(node.get("default_filters", "{}")),
                    excluded_segments=node.get("excluded_segments", []),
                    total_queries=node.get("total_queries", 0),
                    successful_queries=node.get("successful_queries", 0),
                    created_at=node.get("created_at", datetime.utcnow().isoformat()),
                    last_active=node.get("last_active", datetime.utcnow().isoformat())
                )

                # Load term preferences
                prefs_json = node.get("term_preferences", "{}")
                prefs_data = json.loads(prefs_json)
                for term, pref in prefs_data.items():
                    memory.term_preferences[term] = TermPreference(**pref)

                return memory

        except Exception as e:
            print(f"Warning: Failed to load user memory: {e}")
            return None

    async def _persist_user_memory(self, user_memory: UserMemory):
        """Persist user memory to Neo4j."""
        if not self._neo4j_manager or not self._neo4j_manager.is_available:
            return

        try:
            driver = self._neo4j_manager._driver

            # Serialize term preferences
            prefs_json = json.dumps({
                k: asdict(v) for k, v in user_memory.term_preferences.items()
            })

            with driver.session() as session:
                session.run("""
                    MERGE (u:UserMemory {user_id: $user_id})
                    SET u.role = $role,
                        u.department = $department,
                        u.default_time_period = $default_time_period,
                        u.preferred_metrics = $preferred_metrics,
                        u.default_segments = $default_segments,
                        u.visualization_preference = $visualization_preference,
                        u.default_filters = $default_filters,
                        u.excluded_segments = $excluded_segments,
                        u.term_preferences = $term_preferences,
                        u.total_queries = $total_queries,
                        u.successful_queries = $successful_queries,
                        u.created_at = $created_at,
                        u.last_active = $last_active
                """,
                    user_id=user_memory.user_id,
                    role=user_memory.role,
                    department=user_memory.department,
                    default_time_period=user_memory.default_time_period,
                    preferred_metrics=user_memory.preferred_metrics,
                    default_segments=user_memory.default_segments,
                    visualization_preference=user_memory.visualization_preference,
                    default_filters=json.dumps(user_memory.default_filters),
                    excluded_segments=user_memory.excluded_segments,
                    term_preferences=prefs_json,
                    total_queries=user_memory.total_queries,
                    successful_queries=user_memory.successful_queries,
                    created_at=user_memory.created_at,
                    last_active=user_memory.last_active
                )
        except Exception as e:
            print(f"Warning: Failed to persist user memory: {e}")

    # =========================================================================
    # Organization Memory
    # =========================================================================

    def get_org_memory(self) -> OrganizationMemory:
        """Get organization memory."""
        if not self._org_memory:
            self._org_memory = OrganizationMemory()
        return self._org_memory

    def add_popular_query(self, pattern: str, confidence: float):
        """Add a query pattern to org-wide popular queries."""
        org = self.get_org_memory()

        for q in org.popular_queries:
            if q.pattern == pattern:
                q.count += 1
                q.last_used = datetime.utcnow().isoformat()
                return

        org.popular_queries.append(QueryPattern(
            pattern=pattern,
            avg_confidence=confidence
        ))

        # Keep top 50
        org.popular_queries.sort(key=lambda x: x.count, reverse=True)
        org.popular_queries = org.popular_queries[:50]

    # =========================================================================
    # Unified Context
    # =========================================================================

    async def build_memory_context(
        self,
        session_id: str,
        conversation_id: str,
        user_id: Optional[str] = None,
        question: str = ""
    ) -> Dict[str, Any]:
        """
        Build unified context from all memory layers.

        Priority: Session > User > Organization
        """
        context = {
            "session": {},
            "user": {},
            "organization": {},
            "merged": {}
        }

        # Session context
        session_mem = self.get_session_memory(session_id, conversation_id)
        context["session"] = {
            "turn_count": session_mem.turn_count,
            "active_filters": [asdict(f) for f in session_mem.active_filters],
            "referenced_tables": list(session_mem.referenced_tables),
            "temporal_context": session_mem.temporal_context,
            "context_summary": session_mem.get_context_summary()
        }

        # Extract implicit filters
        implicit_filters = self.extract_implicit_filters(session_mem, question)
        if implicit_filters:
            context["session"]["implicit_filters"] = [asdict(f) for f in implicit_filters]

        # User context
        if user_id:
            user_mem = await self.get_user_memory(user_id)
            context["user"] = {
                "role": user_mem.role,
                "default_time_period": user_mem.default_time_period,
                "preferred_metrics": user_mem.preferred_metrics,
                "default_segments": user_mem.default_segments,
                "term_preferences": {
                    k: v.preferred_meaning for k, v in user_mem.term_preferences.items()
                },
                "default_filters": user_mem.default_filters,
                "excluded_segments": user_mem.excluded_segments
            }

        # Organization context
        org_mem = self.get_org_memory()
        context["organization"] = {
            "business_terms": org_mem.business_terms,
            "popular_queries": [q.pattern for q in org_mem.popular_queries[:5]],
            "data_warnings": org_mem.data_warnings
        }

        # Merge with priority: session > user > org
        merged = {}

        # Filters: session > user > org
        merged["filters"] = context["session"].get("active_filters", [])
        if implicit_filters:
            merged["filters"].extend([asdict(f) for f in implicit_filters])
        if user_id and context["user"].get("default_filters"):
            for k, v in context["user"]["default_filters"].items():
                # Only add if not already in session
                if not any(f["field"] == k for f in merged["filters"]):
                    merged["filters"].append({
                        "field": k, "operator": "=", "value": v, "source": "user_default"
                    })

        # Term preferences: user wins
        merged["term_preferences"] = context["user"].get("term_preferences", {})

        # Exclusions: union of user and org
        merged["excluded_segments"] = context["user"].get("excluded_segments", [])

        context["merged"] = merged

        return context


# =============================================================================
# Singleton
# =============================================================================

_memory_manager: Optional[MemoryManager] = None


def get_memory_manager() -> MemoryManager:
    """Get or create memory manager singleton."""
    global _memory_manager
    if _memory_manager is None:
        _memory_manager = MemoryManager()
    return _memory_manager


async def initialize_memory_manager() -> bool:
    """Initialize the memory manager."""
    manager = get_memory_manager()
    return await manager.initialize()
