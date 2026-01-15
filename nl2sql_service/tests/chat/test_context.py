"""
Tests for Context Builder - Phase 17.2

Tests context assembly from multiple sources:
- Temporal detection
- Role-based defaults
- Intent detection
- Conversation summarization
"""

import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

from nl2sql_service.chat.context import (
    TemporalContext,
    RoleContext,
    ConversationContext,
    ContextBuilder,
    ConversationSummarizer,
    get_context_builder,
)
from nl2sql_service.chat.models import (
    Conversation,
    Message,
    MessageRole,
    MessageType,
    SQLResult,
)


class TestTemporalContext:
    """Tests for temporal context model."""

    def test_create_temporal_context(self):
        """Test creating temporal context."""
        temporal = TemporalContext(
            current_date="2026-01-15",
            current_quarter="Q1 2026",
            current_year=2026,
            current_month=1
        )

        assert temporal.current_date == "2026-01-15"
        assert temporal.current_quarter == "Q1 2026"
        assert temporal.use_fiscal is False

    def test_temporal_context_with_period(self):
        """Test temporal context with detected period."""
        temporal = TemporalContext(
            current_date="2026-01-15",
            current_quarter="Q1 2026",
            current_year=2026,
            current_month=1,
            detected_period="this quarter",
            period_start="2026-01-01",
            period_end="2026-03-31"
        )

        assert temporal.detected_period == "this quarter"
        assert temporal.period_start == "2026-01-01"


class TestRoleContext:
    """Tests for role-based context."""

    def test_create_role_context(self):
        """Test creating role context."""
        role_ctx = RoleContext(
            role="sales_manager",
            department="Sales"
        )

        assert role_ctx.role == "sales_manager"
        assert role_ctx.can_see_financials is True

    def test_role_context_defaults(self):
        """Test role context with defaults."""
        role_ctx = RoleContext(
            role="finance",
            default_metrics=["revenue", "mrr", "arr"],
            default_segments=["segment", "product"]
        )

        assert "revenue" in role_ctx.default_metrics
        assert "segment" in role_ctx.default_segments


class TestConversationContext:
    """Tests for conversation context."""

    def test_create_conversation_context(self):
        """Test creating conversation context."""
        context = ConversationContext(
            question="What is revenue?",
            turn_number=1
        )

        assert context.question == "What is revenue?"
        assert context.turn_number == 1
        assert context.question_intent is None

    def test_to_prompt_context_empty(self):
        """Test generating prompt context with minimal data."""
        context = ConversationContext(
            question="What is revenue?",
            turn_number=1
        )

        prompt = context.to_prompt_context()

        assert "No prior context" in prompt

    def test_to_prompt_context_with_filters(self):
        """Test prompt context includes filters."""
        context = ConversationContext(
            question="What is revenue?",
            turn_number=2,
            prior_questions=["Show all customers"],
            active_filters=[{"field": "region", "operator": "=", "value": "APAC"}]
        )

        prompt = context.to_prompt_context()

        assert "region = APAC" in prompt
        assert "turn 2" in prompt
        assert "Show all customers" in prompt

    def test_to_prompt_context_with_resolved_terms(self):
        """Test prompt context includes resolved terms."""
        context = ConversationContext(
            question="What is revenue?",
            turn_number=1,
            resolved_terms={"revenue": "net_revenue"}
        )

        prompt = context.to_prompt_context()

        assert "revenue" in prompt
        assert "net_revenue" in prompt

    def test_to_prompt_context_with_temporal(self):
        """Test prompt context includes temporal."""
        temporal = TemporalContext(
            current_date="2026-01-15",
            current_quarter="Q1 2026",
            current_year=2026,
            current_month=1,
            detected_period="this quarter",
            period_start="2026-01-01",
            period_end="2026-03-31"
        )

        context = ConversationContext(
            question="What is revenue?",
            turn_number=1,
            temporal=temporal
        )

        prompt = context.to_prompt_context()

        assert "this quarter" in prompt
        assert "2026-01-01" in prompt

    def test_to_prompt_context_with_role(self):
        """Test prompt context includes role."""
        role_ctx = RoleContext(
            role="sales_manager",
            default_metrics=["revenue", "quota_attainment"]
        )

        context = ConversationContext(
            question="What is revenue?",
            turn_number=1,
            role_context=role_ctx
        )

        prompt = context.to_prompt_context()

        assert "sales_manager" in prompt
        assert "revenue" in prompt


class TestContextBuilder:
    """Tests for context builder."""

    @pytest.fixture
    def context_builder(self):
        """Create a context builder for testing."""
        return ContextBuilder()

    def test_build_temporal_context_this_quarter(self, context_builder):
        """Test detecting 'this quarter' temporal expression."""
        temporal = context_builder._build_temporal_context(
            "What is our revenue this quarter?"
        )

        assert temporal.detected_period == "this quarter"
        assert temporal.period_start is not None
        assert temporal.period_end is not None

    def test_build_temporal_context_last_month(self, context_builder):
        """Test detecting 'last month' temporal expression."""
        temporal = context_builder._build_temporal_context(
            "Show me sales from last month"
        )

        assert temporal.detected_period == "last month"

    def test_build_temporal_context_ytd(self, context_builder):
        """Test detecting 'ytd' temporal expression."""
        temporal = context_builder._build_temporal_context(
            "What is our YTD revenue?"
        )

        assert temporal.detected_period == "ytd"

    def test_build_temporal_context_last_7_days(self, context_builder):
        """Test detecting 'last 7 days' temporal expression."""
        temporal = context_builder._build_temporal_context(
            "Show orders from the last 7 days"
        )

        assert temporal.detected_period == "last 7 days"

    def test_build_temporal_context_no_temporal(self, context_builder):
        """Test no temporal when not detected."""
        temporal = context_builder._build_temporal_context(
            "Show me the top customers"
        )

        assert temporal.detected_period is None

    def test_build_role_context_sales(self, context_builder):
        """Test role context for sales role."""
        role_ctx = context_builder._build_role_context(
            user_id="user_123",
            user_role="sales"
        )

        assert role_ctx.role == "sales"
        assert "revenue" in role_ctx.default_metrics
        assert "deals" in role_ctx.default_metrics

    def test_build_role_context_finance(self, context_builder):
        """Test role context for finance role."""
        role_ctx = context_builder._build_role_context(
            user_id="user_123",
            user_role="finance"
        )

        assert role_ctx.role == "finance"
        assert "revenue" in role_ctx.default_metrics
        assert "mrr" in role_ctx.default_metrics

    def test_build_role_context_unknown_role(self, context_builder):
        """Test role context for unknown role."""
        role_ctx = context_builder._build_role_context(
            user_id="user_123",
            user_role="unknown_role"
        )

        assert role_ctx.role == "unknown_role"
        assert len(role_ctx.default_metrics) == 0

    def test_detect_intent_compare(self, context_builder):
        """Test detecting compare intent."""
        intent = context_builder._detect_intent(
            "Compare revenue between Q1 and Q2"
        )

        assert intent == "compare"

    def test_detect_intent_trend(self, context_builder):
        """Test detecting trend intent."""
        intent = context_builder._detect_intent(
            "Show me revenue trend over time"
        )

        assert intent == "trend"

    def test_detect_intent_rank(self, context_builder):
        """Test detecting rank intent."""
        intent = context_builder._detect_intent(
            "Who are the top 10 customers?"
        )

        assert intent == "rank"

    def test_detect_intent_segment(self, context_builder):
        """Test detecting segment intent."""
        intent = context_builder._detect_intent(
            "Break down revenue by region"
        )

        assert intent == "segment"

    def test_detect_intent_aggregate(self, context_builder):
        """Test detecting aggregate intent."""
        intent = context_builder._detect_intent(
            "What is the total revenue?"
        )

        assert intent == "aggregate"

    def test_detect_intent_drill_down(self, context_builder):
        """Test detecting drill down intent."""
        intent = context_builder._detect_intent(
            "Can you drill down into those numbers?"
        )

        assert intent == "drill_down"

    def test_detect_intent_default(self, context_builder):
        """Test default intent."""
        intent = context_builder._detect_intent(
            "Some random question"
        )

        assert intent == "query"

    def test_enhance_prompt_with_context(self, context_builder):
        """Test enhancing prompt with context."""
        context = ConversationContext(
            question="What is revenue?",
            turn_number=2,
            context_summary="Active filters: region = APAC"
        )

        enhanced = context_builder.enhance_prompt_with_context(
            "Generate SQL for the question.",
            context
        )

        assert "Generate SQL" in enhanced
        assert "Conversation Context" in enhanced
        assert "region = APAC" in enhanced


class TestConversationSummarizer:
    """Tests for conversation summarizer."""

    @pytest.fixture
    def summarizer(self):
        """Create a summarizer for testing."""
        return ConversationSummarizer(max_recent_turns=3)

    @pytest.fixture
    def short_conversation(self):
        """Create a short conversation."""
        conv = Conversation()
        conv.add_message(Message(
            role=MessageRole.SYSTEM,
            content="Welcome"
        ))
        conv.add_message(Message(
            role=MessageRole.USER,
            content="What is revenue?"
        ))
        conv.add_message(Message(
            role=MessageRole.ASSISTANT,
            content="Total revenue is $1M"
        ))
        return conv

    @pytest.fixture
    def long_conversation(self):
        """Create a long conversation."""
        conv = Conversation()
        conv.add_message(Message(
            role=MessageRole.SYSTEM,
            content="Welcome"
        ))

        # Add 10 exchanges
        for i in range(10):
            conv.add_message(Message(
                role=MessageRole.USER,
                content=f"Question {i} about revenue"
            ))
            conv.add_message(Message(
                role=MessageRole.ASSISTANT,
                content=f"Answer {i} about revenue",
                sql_result=SQLResult(
                    sql=f"SELECT * FROM fct_orders_{i}",
                    explanation="Query explanation",
                    confidence=0.85,
                    tables_used=[f"fct_orders_{i}"]
                )
            ))
        return conv

    def test_summarize_short_conversation(self, summarizer, short_conversation):
        """Test summarizing short conversation keeps all."""
        summary = summarizer.summarize_conversation(short_conversation)

        assert "What is revenue?" in summary
        assert "Total revenue" in summary

    def test_summarize_long_conversation(self, summarizer, long_conversation):
        """Test summarizing long conversation."""
        summary = summarizer.summarize_conversation(long_conversation)

        # Should have sections for earlier and recent
        assert "Earlier" in summary or "Recent" in summary

    def test_summarize_with_sql(self, summarizer, short_conversation):
        """Test summarizing with SQL snippets."""
        # Add a message with SQL
        short_conversation.add_message(Message(
            role=MessageRole.ASSISTANT,
            content="Here is the result",
            sql_result=SQLResult(
                sql="SELECT * FROM fct_orders",
                explanation="Query",
                confidence=0.9,
                tables_used=["fct_orders"]
            )
        ))

        summary = summarizer.summarize_conversation(
            short_conversation,
            include_sql=True
        )

        assert "SQL:" in summary

    def test_format_recent_turns(self, summarizer):
        """Test formatting recent turns."""
        messages = [
            Message(role=MessageRole.USER, content="Question 1"),
            Message(role=MessageRole.ASSISTANT, content="Answer 1"),
        ]

        formatted = summarizer._format_recent_turns(messages, include_sql=False)

        assert "User: Question 1" in formatted
        assert "Assistant: Answer 1" in formatted

    def test_summarize_older_turns(self, summarizer):
        """Test summarizing older turns."""
        messages = [
            Message(role=MessageRole.USER, content="What is revenue for customers?"),
            Message(
                role=MessageRole.ASSISTANT,
                content="Answer",
                sql_result=SQLResult(
                    sql="SELECT * FROM fct_orders",
                    explanation="Q",
                    confidence=0.9,
                    tables_used=["fct_orders", "dim_customers"]
                )
            )
        ]

        summary = summarizer._summarize_older_turns(messages)

        assert "revenue" in summary or "customers" in summary
        assert "fct_orders" in summary or "dim_customers" in summary


class TestContextBuilderSingleton:
    """Tests for singleton pattern."""

    def test_get_context_builder_returns_same_instance(self):
        """Test that get_context_builder returns singleton."""
        builder1 = get_context_builder()
        builder2 = get_context_builder()

        assert builder1 is builder2
