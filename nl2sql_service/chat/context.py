"""
Context Builder - Rich context assembly for Talk to My Data

Builds comprehensive context for LLM prompts from:
- Knowledge graph (schema, relationships)
- User profile (preferences, history)
- Conversation history (prior questions, answers)
- Business context (current period, user's domain)

Design Principles:
- Context-aware: Use all available signals
- Role-aware defaults: Adapt to user's role
- Efficient: Only include relevant context
"""

from datetime import datetime, timedelta
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any

from .memory import (
    MemoryManager,
    SessionMemory,
    UserMemory,
    get_memory_manager
)
from .models import Message, Conversation


# =============================================================================
# Context Models
# =============================================================================

@dataclass
class TemporalContext:
    """Time-related context for queries."""
    current_date: str
    current_quarter: str
    current_year: int
    current_month: int

    # Fiscal vs calendar
    use_fiscal: bool = False
    fiscal_year_start_month: int = 1

    # Detected temporal expressions
    detected_period: Optional[str] = None  # e.g., "this quarter", "last month"
    period_start: Optional[str] = None
    period_end: Optional[str] = None


@dataclass
class RoleContext:
    """Role-based context and defaults."""
    role: Optional[str] = None
    department: Optional[str] = None

    # Role-specific defaults
    default_metrics: List[str] = field(default_factory=list)
    default_segments: List[str] = field(default_factory=list)
    default_filters: Dict[str, Any] = field(default_factory=dict)

    # Permissions (for future use)
    can_access_pii: bool = False
    can_see_financials: bool = True


@dataclass
class ConversationContext:
    """
    Full context assembled for a conversation turn.

    Used to enhance prompts and guide SQL generation.
    """
    # Question context
    question: str
    question_intent: Optional[str] = None  # e.g., "aggregate", "compare", "explore"

    # Historical context
    turn_number: int = 0
    prior_questions: List[str] = field(default_factory=list)
    prior_sql: Optional[str] = None
    prior_tables: List[str] = field(default_factory=list)

    # Active context
    active_filters: List[Dict[str, Any]] = field(default_factory=list)
    excluded_segments: List[str] = field(default_factory=list)

    # Term resolution
    resolved_terms: Dict[str, str] = field(default_factory=dict)

    # Tables in context
    tables_in_scope: List[str] = field(default_factory=list)

    # Temporal
    temporal: Optional[TemporalContext] = None

    # Role
    role_context: Optional[RoleContext] = None

    # Context summary for prompts
    context_summary: str = ""

    def to_prompt_context(self) -> str:
        """Generate context string for LLM prompts."""
        parts = []

        if self.turn_number > 1:
            parts.append(f"This is turn {self.turn_number} in the conversation.")

            if self.prior_questions:
                last_q = self.prior_questions[-1]
                parts.append(f"Previous question: \"{last_q}\"")

        if self.active_filters:
            filters = [f"{f['field']} {f.get('operator', '=')} {f['value']}" for f in self.active_filters]
            parts.append(f"Active filters from context: {', '.join(filters)}")

        if self.excluded_segments:
            parts.append(f"Exclude from results: {', '.join(self.excluded_segments)}")

        if self.resolved_terms:
            terms = [f"'{k}' means '{v}'" for k, v in self.resolved_terms.items()]
            parts.append(f"User prefers: {'; '.join(terms)}")

        if self.temporal and self.temporal.detected_period:
            parts.append(f"Time period: {self.temporal.detected_period} ({self.temporal.period_start} to {self.temporal.period_end})")

        if self.role_context and self.role_context.role:
            parts.append(f"User is a {self.role_context.role}")
            if self.role_context.default_metrics:
                parts.append(f"Typically interested in: {', '.join(self.role_context.default_metrics)}")

        if self.tables_in_scope:
            parts.append(f"Tables already mentioned: {', '.join(self.tables_in_scope)}")

        return "\n".join(parts) if parts else "No prior context."


# =============================================================================
# Context Builder
# =============================================================================

class ContextBuilder:
    """
    Builds rich context from multiple sources.

    Sources:
    - Memory layers (session, user, org)
    - Conversation history
    - Knowledge graph
    - Temporal detection
    """

    def __init__(self):
        self._memory_manager: Optional[MemoryManager] = None

    async def initialize(self):
        """Initialize with memory manager."""
        self._memory_manager = get_memory_manager()
        await self._memory_manager.initialize()

    async def build_context(
        self,
        conversation: Conversation,
        question: str,
        user_id: Optional[str] = None,
        user_role: Optional[str] = None
    ) -> ConversationContext:
        """
        Build comprehensive context for a question.

        Args:
            conversation: Current conversation
            question: User's question
            user_id: User identifier
            user_role: User's business role

        Returns:
            ConversationContext with all relevant context
        """
        context = ConversationContext(
            question=question,
            turn_number=len([m for m in conversation.messages if m.role.value == "user"])
        )

        # Get memory context
        if self._memory_manager:
            memory_ctx = await self._memory_manager.build_memory_context(
                session_id=conversation.id,
                conversation_id=conversation.id,
                user_id=user_id,
                question=question
            )

            # Apply memory context
            context.active_filters = memory_ctx.get("merged", {}).get("filters", [])
            context.resolved_terms = memory_ctx.get("merged", {}).get("term_preferences", {})
            context.excluded_segments = memory_ctx.get("merged", {}).get("excluded_segments", [])

        # Build from conversation history
        context = self._build_from_conversation(context, conversation)

        # Build temporal context
        context.temporal = self._build_temporal_context(question)

        # Build role context
        context.role_context = self._build_role_context(user_id, user_role)

        # Detect question intent
        context.question_intent = self._detect_intent(question)

        # Generate summary
        context.context_summary = context.to_prompt_context()

        return context

    def _build_from_conversation(
        self,
        context: ConversationContext,
        conversation: Conversation
    ) -> ConversationContext:
        """Extract context from conversation history."""

        # Get prior user questions
        for msg in conversation.messages:
            if msg.role.value == "user":
                context.prior_questions.append(msg.content)

        # Get last SQL and tables from SQL results
        for msg in reversed(conversation.messages):
            if msg.sql_result:
                if not context.prior_sql:
                    context.prior_sql = msg.sql_result.sql
                if not context.prior_tables:
                    context.prior_tables = msg.sql_result.tables_used
                break

        # Copy conversation's resolved terms
        context.resolved_terms.update(conversation.resolved_terms)

        # Copy tables in context
        context.tables_in_scope = conversation.tables_in_context.copy()

        return context

    def _build_temporal_context(self, question: str) -> TemporalContext:
        """Detect and build temporal context from question."""
        now = datetime.utcnow()

        temporal = TemporalContext(
            current_date=now.strftime("%Y-%m-%d"),
            current_quarter=f"Q{(now.month - 1) // 3 + 1} {now.year}",
            current_year=now.year,
            current_month=now.month
        )

        question_lower = question.lower()

        # Detect temporal expressions
        temporal_patterns = {
            "this quarter": self._get_current_quarter_range(),
            "last quarter": self._get_last_quarter_range(),
            "this month": self._get_current_month_range(),
            "last month": self._get_last_month_range(),
            "this year": self._get_current_year_range(),
            "last year": self._get_last_year_range(),
            "ytd": self._get_ytd_range(),
            "year to date": self._get_ytd_range(),
            "today": (now.strftime("%Y-%m-%d"), now.strftime("%Y-%m-%d")),
            "yesterday": ((now - timedelta(days=1)).strftime("%Y-%m-%d"),
                         (now - timedelta(days=1)).strftime("%Y-%m-%d")),
            "last 7 days": ((now - timedelta(days=7)).strftime("%Y-%m-%d"),
                          now.strftime("%Y-%m-%d")),
            "last 30 days": ((now - timedelta(days=30)).strftime("%Y-%m-%d"),
                           now.strftime("%Y-%m-%d")),
        }

        for phrase, (start, end) in temporal_patterns.items():
            if phrase in question_lower:
                temporal.detected_period = phrase
                temporal.period_start = start
                temporal.period_end = end
                break

        return temporal

    def _get_current_quarter_range(self) -> tuple:
        """Get current quarter date range."""
        now = datetime.utcnow()
        quarter = (now.month - 1) // 3
        start = datetime(now.year, quarter * 3 + 1, 1)
        if quarter == 3:
            end = datetime(now.year + 1, 1, 1) - timedelta(days=1)
        else:
            end = datetime(now.year, (quarter + 1) * 3 + 1, 1) - timedelta(days=1)
        return start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d")

    def _get_last_quarter_range(self) -> tuple:
        """Get last quarter date range."""
        now = datetime.utcnow()
        quarter = (now.month - 1) // 3
        if quarter == 0:
            start = datetime(now.year - 1, 10, 1)
            end = datetime(now.year - 1, 12, 31)
        else:
            start = datetime(now.year, (quarter - 1) * 3 + 1, 1)
            end = datetime(now.year, quarter * 3 + 1, 1) - timedelta(days=1)
        return start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d")

    def _get_current_month_range(self) -> tuple:
        """Get current month date range."""
        now = datetime.utcnow()
        start = datetime(now.year, now.month, 1)
        if now.month == 12:
            end = datetime(now.year + 1, 1, 1) - timedelta(days=1)
        else:
            end = datetime(now.year, now.month + 1, 1) - timedelta(days=1)
        return start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d")

    def _get_last_month_range(self) -> tuple:
        """Get last month date range."""
        now = datetime.utcnow()
        if now.month == 1:
            start = datetime(now.year - 1, 12, 1)
            end = datetime(now.year - 1, 12, 31)
        else:
            start = datetime(now.year, now.month - 1, 1)
            end = datetime(now.year, now.month, 1) - timedelta(days=1)
        return start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d")

    def _get_current_year_range(self) -> tuple:
        """Get current year date range."""
        now = datetime.utcnow()
        return f"{now.year}-01-01", f"{now.year}-12-31"

    def _get_last_year_range(self) -> tuple:
        """Get last year date range."""
        now = datetime.utcnow()
        return f"{now.year - 1}-01-01", f"{now.year - 1}-12-31"

    def _get_ytd_range(self) -> tuple:
        """Get year-to-date range."""
        now = datetime.utcnow()
        return f"{now.year}-01-01", now.strftime("%Y-%m-%d")

    def _build_role_context(
        self,
        user_id: Optional[str],
        user_role: Optional[str]
    ) -> RoleContext:
        """Build role-based context with defaults."""
        role_ctx = RoleContext(role=user_role)

        # Role-specific defaults (from TDD Section 5.3)
        role_defaults = {
            "sales": {
                "metrics": ["revenue", "deals", "pipeline", "win_rate"],
                "segments": ["region", "rep", "stage"],
                "filters": {}
            },
            "sales_manager": {
                "metrics": ["revenue", "quota_attainment", "team_performance"],
                "segments": ["region", "rep"],
                "filters": {}
            },
            "finance": {
                "metrics": ["revenue", "mrr", "arr", "cash_flow"],
                "segments": ["segment", "product"],
                "filters": {}
            },
            "marketing": {
                "metrics": ["leads", "conversions", "cac", "campaigns"],
                "segments": ["channel", "campaign"],
                "filters": {}
            },
            "product": {
                "metrics": ["usage", "engagement", "retention", "nps"],
                "segments": ["feature", "cohort"],
                "filters": {}
            },
            "executive": {
                "metrics": ["revenue", "growth", "churn", "efficiency"],
                "segments": ["business_unit", "region"],
                "filters": {}
            },
            "analyst": {
                "metrics": [],  # Analysts explore everything
                "segments": [],
                "filters": {}
            }
        }

        if user_role:
            role_lower = user_role.lower().replace(" ", "_")
            if role_lower in role_defaults:
                defaults = role_defaults[role_lower]
                role_ctx.default_metrics = defaults["metrics"]
                role_ctx.default_segments = defaults["segments"]
                role_ctx.default_filters = defaults["filters"]

        return role_ctx

    def _detect_intent(self, question: str) -> str:
        """Detect the intent of the question."""
        question_lower = question.lower()

        # Intent patterns
        if any(w in question_lower for w in ["compare", "versus", "vs", "difference"]):
            return "compare"

        if any(w in question_lower for w in ["trend", "over time", "growth", "change"]):
            return "trend"

        if any(w in question_lower for w in ["top", "best", "highest", "most"]):
            return "rank"

        if any(w in question_lower for w in ["bottom", "worst", "lowest", "least"]):
            return "rank"

        if any(w in question_lower for w in ["break down", "by", "segment", "group"]):
            return "segment"

        if any(w in question_lower for w in ["what is", "what's", "how much", "how many"]):
            return "aggregate"

        if any(w in question_lower for w in ["why", "explain", "reason", "cause"]):
            return "explain"

        if any(w in question_lower for w in ["show me", "list", "all"]):
            return "list"

        if any(w in question_lower for w in ["more", "details", "drill", "expand"]):
            return "drill_down"

        return "query"

    def enhance_prompt_with_context(
        self,
        base_prompt: str,
        context: ConversationContext
    ) -> str:
        """Enhance a prompt with conversation context."""
        if not context.context_summary:
            return base_prompt

        return f"""{base_prompt}

## Conversation Context
{context.context_summary}

## Instructions Based on Context
- If active filters are present, apply them to the query unless the user explicitly asks to change them.
- Use the user's term preferences when interpreting ambiguous terms.
- Exclude segments listed in exclusions.
- Consider the detected time period for date filters.
"""


# =============================================================================
# Conversation Summarizer
# =============================================================================

class ConversationSummarizer:
    """
    Summarizes long conversations to fit context windows.

    Uses progressive summarization:
    - Recent turns: Keep in full
    - Older turns: Summarize key points
    - Very old turns: Just key facts
    """

    def __init__(self, max_recent_turns: int = 5, max_summary_length: int = 500):
        self.max_recent_turns = max_recent_turns
        self.max_summary_length = max_summary_length

    def summarize_conversation(
        self,
        conversation: Conversation,
        include_sql: bool = False
    ) -> str:
        """
        Generate a summary of the conversation.

        Args:
            conversation: Conversation to summarize
            include_sql: Whether to include SQL snippets

        Returns:
            Summary string
        """
        messages = conversation.messages
        user_messages = [m for m in messages if m.role.value == "user"]

        if len(user_messages) <= self.max_recent_turns:
            # Short conversation - include all
            return self._format_recent_turns(messages, include_sql)

        # Long conversation - summarize older, keep recent
        older = messages[:-self.max_recent_turns * 2]
        recent = messages[-self.max_recent_turns * 2:]

        older_summary = self._summarize_older_turns(older)
        recent_detail = self._format_recent_turns(recent, include_sql)

        return f"""## Earlier in Conversation
{older_summary}

## Recent Messages
{recent_detail}"""

    def _format_recent_turns(
        self,
        messages: List[Message],
        include_sql: bool
    ) -> str:
        """Format recent messages with detail."""
        lines = []
        for msg in messages:
            if msg.role.value == "system":
                continue

            if msg.role.value == "user":
                lines.append(f"User: {msg.content}")
            else:
                content = msg.content[:200] + "..." if len(msg.content) > 200 else msg.content
                lines.append(f"Assistant: {content}")

                if include_sql and msg.sql_result:
                    sql_preview = msg.sql_result.sql[:100] + "..." if len(msg.sql_result.sql) > 100 else msg.sql_result.sql
                    lines.append(f"  SQL: {sql_preview}")

        return "\n".join(lines)

    def _summarize_older_turns(self, messages: List[Message]) -> str:
        """Summarize older messages to key points."""
        topics = []
        tables_mentioned = set()

        for msg in messages:
            if msg.role.value == "user":
                # Extract key terms from question
                words = msg.content.lower().split()
                key_words = [w for w in words if len(w) > 4 and w not in ["about", "these", "those", "which", "where"]]
                if key_words:
                    topics.extend(key_words[:2])

            if msg.sql_result and msg.sql_result.tables_used:
                tables_mentioned.update(msg.sql_result.tables_used)

        summary_parts = []
        if topics:
            unique_topics = list(dict.fromkeys(topics))[:5]
            summary_parts.append(f"Discussed: {', '.join(unique_topics)}")

        if tables_mentioned:
            summary_parts.append(f"Tables used: {', '.join(tables_mentioned)}")

        return "; ".join(summary_parts) if summary_parts else "General data exploration"


# =============================================================================
# Singleton
# =============================================================================

_context_builder: Optional[ContextBuilder] = None


def get_context_builder() -> ContextBuilder:
    """Get or create context builder singleton."""
    global _context_builder
    if _context_builder is None:
        _context_builder = ContextBuilder()
    return _context_builder
