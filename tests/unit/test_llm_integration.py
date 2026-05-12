"""
Unit tests for LLM integration module.

Tests cover:
- SQL validation
- Query caching
- Rate limiting
- LLM orchestration
- Demo provider
"""

import pytest
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, patch, MagicMock

from knowledge_extraction.llm.validator import SQLValidator, validate_sql
from knowledge_extraction.llm.cache import QueryCache
from knowledge_extraction.llm.rate_limiter import RateLimiter
from knowledge_extraction.llm.orchestrator import LLMOrchestrator
from knowledge_extraction.llm.providers.demo import DemoLLMClient
from knowledge_extraction.llm.prompts import (
    format_context_for_prompt,
    build_sql_prompt,
    get_system_prompt,
)
from knowledge_extraction.llm.models import (
    SQLGenerationRequest,
    SQLGenerationResponse,
    SQLValidationResult,
    LLMProvider,
    LLMModel,
    CostRecord,
    RateLimitStatus,
)


class TestSQLValidator:
    """Tests for SQL validation."""

    def test_valid_simple_sql(self):
        """Test validation of simple valid SQL."""
        validator = SQLValidator(
            known_tables={"orders", "customers"},
            known_columns={
                "orders": {"id", "customer_id", "amount"},
                "customers": {"id", "name"}
            }
        )

        sql = "SELECT * FROM orders LIMIT 10"
        result = validator.validate(sql)

        assert result.syntax_ok
        assert result.tables_exist
        assert result.is_safe

    def test_valid_join_sql(self):
        """Test validation of SQL with JOIN."""
        validator = SQLValidator(
            known_tables={"orders", "customers"},
            known_columns={
                "orders": {"id", "customer_id", "amount"},
                "customers": {"id", "name"}
            }
        )

        sql = """
        SELECT c.name, SUM(o.amount) as total
        FROM orders o
        JOIN customers c ON o.customer_id = c.id
        GROUP BY c.name
        """

        result = validator.validate(sql)
        assert result.syntax_ok
        assert result.tables_exist
        assert result.is_safe

    def test_unknown_table(self):
        """Test detection of unknown tables."""
        validator = SQLValidator(
            known_tables={"orders"},
            known_columns={"orders": {"id"}}
        )

        sql = "SELECT * FROM unknown_table"
        result = validator.validate(sql)

        assert result.syntax_ok
        assert not result.tables_exist
        assert "unknown_table" in result.errors[0].lower()

    def test_dangerous_drop_sql(self):
        """Test detection of DROP statement."""
        validator = SQLValidator(
            known_tables={"orders"},
            known_columns={"orders": {"id"}}
        )

        sql = "SELECT * FROM orders; DROP TABLE orders;"
        result = validator.validate(sql)

        assert not result.is_safe
        assert any("DROP" in e for e in result.errors)

    def test_dangerous_delete_sql(self):
        """Test detection of DELETE statement."""
        validator = SQLValidator()

        sql = "SELECT 1; DELETE FROM orders;"
        result = validator.validate(sql)

        assert not result.is_safe

    def test_dangerous_update_sql(self):
        """Test detection of UPDATE statement."""
        validator = SQLValidator()

        sql = "SELECT 1; UPDATE orders SET amount = 0;"
        result = validator.validate(sql)

        assert not result.is_safe

    def test_syntax_error(self):
        """Test detection of syntax errors."""
        validator = SQLValidator()

        sql = "SELECT * FROM ("  # Incomplete/broken SQL
        result = validator.validate(sql)

        assert not result.syntax_ok
        assert len(result.errors) > 0

    def test_missing_where_warning(self):
        """Test warning for missing WHERE clause."""
        validator = SQLValidator(
            known_tables={"orders"},
            known_columns={}
        )

        sql = "SELECT * FROM orders"
        result = validator.validate(sql)

        assert any("WHERE" in w for w in result.warnings)

    def test_missing_limit_warning(self):
        """Test warning for missing LIMIT clause."""
        validator = SQLValidator(
            known_tables={"orders"},
            known_columns={}
        )

        sql = "SELECT * FROM orders WHERE id > 0"
        result = validator.validate(sql)

        assert any("LIMIT" in w for w in result.warnings)

    def test_convenience_function(self):
        """Test the validate_sql convenience function."""
        result = validate_sql(
            "SELECT * FROM orders",
            known_tables={"orders"},
            dialect="bigquery"
        )

        assert result.syntax_ok
        assert result.is_valid


class TestQueryCache:
    """Tests for query caching."""

    def test_cache_hit(self):
        """Test cache hit for identical queries."""
        cache = QueryCache()

        response = SQLGenerationResponse(
            sql="SELECT 1",
            provider=LLMProvider.DEMO,
            model=LLMModel.DEMO_MODE,
            confidence=0.9,
            explanation="test",
            tokens_used=100,
            estimated_cost_usd=0.001,
            latency_ms=100
        )

        cache.set("test question", {"tables": ["t1"]}, response)

        cached = cache.get("test question", {"tables": ["t1"]})
        assert cached is not None
        assert cached.cached
        assert cached.sql == "SELECT 1"

    def test_cache_miss_different_question(self):
        """Test cache miss for different question."""
        cache = QueryCache()

        response = SQLGenerationResponse(
            sql="SELECT 1",
            provider=LLMProvider.DEMO,
            model=LLMModel.DEMO_MODE,
            confidence=0.9,
            explanation="test",
            tokens_used=100,
            estimated_cost_usd=0.001,
            latency_ms=100
        )

        cache.set("test question", {"tables": ["t1"]}, response)

        cached = cache.get("different question", {"tables": ["t1"]})
        assert cached is None

    def test_cache_miss_different_context(self):
        """Test cache miss for different context."""
        cache = QueryCache()

        response = SQLGenerationResponse(
            sql="SELECT 1",
            provider=LLMProvider.DEMO,
            model=LLMModel.DEMO_MODE,
            confidence=0.9,
            explanation="test",
            tokens_used=100,
            estimated_cost_usd=0.001,
            latency_ms=100
        )

        cache.set("test question", {"tables": ["t1"]}, response)

        cached = cache.get("test question", {"tables": ["t2"]})
        assert cached is None

    def test_cache_expiration(self):
        """Test cache expiration."""
        cache = QueryCache(ttl_hours=0)  # Immediate expiration

        response = SQLGenerationResponse(
            sql="SELECT 1",
            provider=LLMProvider.DEMO,
            model=LLMModel.DEMO_MODE,
            confidence=0.9,
            explanation="test",
            tokens_used=100,
            estimated_cost_usd=0.001,
            latency_ms=100
        )

        cache.set("test question", {}, response)

        # Should be expired immediately
        cached = cache.get("test question", {})
        assert cached is None

    def test_cache_eviction(self):
        """Test LRU eviction when at capacity."""
        cache = QueryCache(max_entries=2)

        for i in range(3):
            response = SQLGenerationResponse(
                sql=f"SELECT {i}",
                provider=LLMProvider.DEMO,
                model=LLMModel.DEMO_MODE,
                confidence=0.9,
                explanation="test",
                tokens_used=100,
                estimated_cost_usd=0.001,
                latency_ms=100
            )
            cache.set(f"question {i}", {}, response)

        # First entry should be evicted
        assert cache.get("question 0", {}) is None
        assert cache.get("question 1", {}) is not None
        assert cache.get("question 2", {}) is not None

    def test_cache_stats(self):
        """Test cache statistics."""
        cache = QueryCache()

        response = SQLGenerationResponse(
            sql="SELECT 1",
            provider=LLMProvider.DEMO,
            model=LLMModel.DEMO_MODE,
            confidence=0.9,
            explanation="test",
            tokens_used=100,
            estimated_cost_usd=0.001,
            latency_ms=100
        )

        cache.set("question", {}, response)
        cache.get("question", {})  # Hit
        cache.get("other", {})  # Miss

        stats = cache.stats
        assert stats["hits"] == 1
        assert stats["misses"] == 1
        assert stats["size"] == 1


class TestRateLimiter:
    """Tests for rate limiting."""

    def test_initial_limits(self):
        """Test initial rate limit status."""
        limiter = RateLimiter(
            requests_per_hour=10,
            tokens_per_hour=1000,
            daily_budget_usd=1.0
        )

        status = limiter.check_limit("session-1")

        assert status.requests_remaining == 10
        assert status.tokens_remaining == 1000
        assert status.is_allowed

    def test_record_usage(self):
        """Test recording usage decrements limits."""
        limiter = RateLimiter(
            requests_per_hour=10,
            tokens_per_hour=1000
        )

        cost_record = CostRecord(
            provider=LLMProvider.DEMO,
            model=LLMModel.DEMO_MODE,
            input_tokens=100,
            output_tokens=50,
            cost_usd=0.01,
            session_id="session-1"
        )

        limiter.record_usage("session-1", cost_record)

        status = limiter.check_limit("session-1")
        assert status.requests_remaining == 9
        assert status.tokens_remaining == 850  # 1000 - 150

    def test_rate_limit_exceeded(self):
        """Test detection of exceeded rate limits."""
        limiter = RateLimiter(requests_per_hour=1)

        cost_record = CostRecord(
            provider=LLMProvider.DEMO,
            model=LLMModel.DEMO_MODE,
            input_tokens=10,
            output_tokens=10,
            cost_usd=0.001,
            session_id="session-1"
        )

        limiter.record_usage("session-1", cost_record)

        status = limiter.check_limit("session-1")
        assert status.requests_remaining == 0
        assert not status.is_allowed

    def test_budget_exceeded(self):
        """Test detection of exceeded budget."""
        limiter = RateLimiter(daily_budget_usd=0.001)

        cost_record = CostRecord(
            provider=LLMProvider.DEMO,
            model=LLMModel.DEMO_MODE,
            input_tokens=10,
            output_tokens=10,
            cost_usd=0.01,  # Exceeds budget
            session_id="session-1"
        )

        limiter.record_usage("session-1", cost_record)

        status = limiter.check_limit("session-1")
        assert status.budget_remaining_usd == 0
        assert not status.is_allowed

    def test_session_isolation(self):
        """Test that sessions are isolated."""
        limiter = RateLimiter(requests_per_hour=2)

        cost_record = CostRecord(
            provider=LLMProvider.DEMO,
            model=LLMModel.DEMO_MODE,
            input_tokens=10,
            output_tokens=10,
            cost_usd=0.001,
            session_id="session-1"
        )

        limiter.record_usage("session-1", cost_record)

        status_1 = limiter.check_limit("session-1")
        status_2 = limiter.check_limit("session-2")

        assert status_1.requests_remaining == 1
        assert status_2.requests_remaining == 2  # Unaffected

    def test_usage_stats(self):
        """Test usage statistics."""
        limiter = RateLimiter()

        for i in range(3):
            cost_record = CostRecord(
                provider=LLMProvider.DEMO,
                model=LLMModel.DEMO_MODE,
                input_tokens=100,
                output_tokens=50,
                cost_usd=0.01,
                session_id=f"session-{i}"
            )
            limiter.record_usage(f"session-{i}", cost_record)

        stats = limiter.get_usage_stats(period="day")
        assert stats["request_count"] == 3
        assert stats["total_tokens"] == 450  # 3 * 150
        assert stats["total_cost_usd"] == 0.03


class TestDemoLLMClient:
    """Tests for demo LLM client."""

    @pytest.mark.asyncio
    async def test_generate_sql_top_query(self):
        """Test SQL generation for 'top' query type."""
        client = DemoLLMClient()

        request = SQLGenerationRequest(
            question="What are our top 10 customers by revenue?",
            context_package={
                "recommended_tables": [
                    {"name": "customers", "columns": [{"name": "customer_id"}, {"name": "name"}]},
                    {"name": "orders", "columns": [{"name": "order_id"}, {"name": "total_amount"}]},
                ]
            }
        )

        response = await client.generate_sql(request)

        assert response.sql
        assert response.provider == LLMProvider.DEMO
        assert response.model == LLMModel.DEMO_MODE
        assert response.confidence == 0.7
        assert response.estimated_cost_usd == 0.0

    @pytest.mark.asyncio
    async def test_generate_sql_count_query(self):
        """Test SQL generation for count query."""
        client = DemoLLMClient()

        request = SQLGenerationRequest(
            question="How many orders do we have?",
            context_package={
                "recommended_tables": [
                    {"name": "orders", "columns": [{"name": "order_id"}]}
                ]
            }
        )

        response = await client.generate_sql(request)

        assert "COUNT" in response.sql.upper()
        assert response.provider == LLMProvider.DEMO

    @pytest.mark.asyncio
    async def test_generate_sql_with_time_filter(self):
        """Test SQL generation with time filter in question."""
        client = DemoLLMClient()

        request = SQLGenerationRequest(
            question="What were our sales last month?",
            context_package={
                "recommended_tables": [
                    {"name": "orders", "columns": [{"name": "total_amount"}, {"name": "created_at"}]}
                ]
            }
        )

        response = await client.generate_sql(request)

        assert "MONTH" in response.sql.upper() or "WHERE" in response.sql.upper()

    @pytest.mark.asyncio
    async def test_generate_sql_stream(self):
        """Test streaming SQL generation."""
        client = DemoLLMClient()

        request = SQLGenerationRequest(
            question="Show me all products",
            context_package={}
        )

        chunks = []
        async for chunk in client.generate_sql_stream(request):
            chunks.append(chunk)

        full_response = "".join(chunks)
        assert "sql" in full_response.lower() or "SELECT" in full_response

    def test_cost_is_zero(self):
        """Test that demo mode is free."""
        client = DemoLLMClient()

        cost = client.get_cost_per_token(LLMModel.DEMO_MODE)
        assert cost == (0.0, 0.0)

    def test_default_model(self):
        """Test default model is DEMO_MODE."""
        client = DemoLLMClient()

        assert client.get_default_model() == LLMModel.DEMO_MODE


class TestLLMOrchestrator:
    """Tests for LLM orchestrator."""

    @pytest.mark.asyncio
    async def test_generate_sql_with_cache(self):
        """Test that identical queries are cached."""
        orchestrator = LLMOrchestrator()

        request = SQLGenerationRequest(
            question="What are our top customers?",
            context_package={"recommended_tables": []},
            provider=LLMProvider.DEMO,
            session_id="test-session"
        )

        # First request
        response1 = await orchestrator.generate_sql(request, set(), {})
        assert not response1.cached

        # Second request (should be cached)
        response2 = await orchestrator.generate_sql(request, set(), {})
        assert response2.cached
        assert response2.sql == response1.sql

    @pytest.mark.asyncio
    async def test_rate_limit_fallback(self):
        """Test fallback to demo mode when rate limited."""
        orchestrator = LLMOrchestrator()
        orchestrator.rate_limiter.requests_per_hour = 0  # Force rate limit

        request = SQLGenerationRequest(
            question="What is our revenue?",
            context_package={},
            provider=LLMProvider.DEMO,
            session_id="test-session"
        )

        response = await orchestrator.generate_sql(request, set(), {})

        # Should still work via demo fallback
        assert response.sql
        assert any("Rate limit exceeded" in c or "demo mode" in c for c in response.caveats)

    @pytest.mark.asyncio
    async def test_get_rate_limit_status(self):
        """Test getting rate limit status."""
        orchestrator = LLMOrchestrator()

        status = await orchestrator.get_rate_limit_status("test-session")

        assert isinstance(status, RateLimitStatus)
        assert status.requests_remaining > 0

    def test_get_cache_stats(self):
        """Test getting cache statistics."""
        orchestrator = LLMOrchestrator()

        stats = orchestrator.get_cache_stats()

        assert "hits" in stats
        assert "misses" in stats
        assert "size" in stats

    def test_clear_cache(self):
        """Test clearing cache."""
        orchestrator = LLMOrchestrator()

        # Add something to cache
        response = SQLGenerationResponse(
            sql="SELECT 1",
            provider=LLMProvider.DEMO,
            model=LLMModel.DEMO_MODE,
            confidence=0.9,
            explanation="test",
            tokens_used=0,
            estimated_cost_usd=0.0,
            latency_ms=0
        )
        orchestrator.cache.set("question", {}, response)

        count = orchestrator.clear_cache()
        assert count == 1
        assert orchestrator.cache.size == 0


class TestPrompts:
    """Tests for prompt generation."""

    def test_format_context_with_tables(self):
        """Test context formatting with tables."""
        context = {
            "recommended_tables": [
                {
                    "name": "orders",
                    "description": "Order transactions",
                    "columns": [
                        {"name": "id", "data_type": "INT64", "description": "Order ID"},
                        {"name": "amount", "data_type": "FLOAT64"},
                    ]
                }
            ]
        }

        formatted = format_context_for_prompt(context)

        assert "orders" in formatted
        assert "id" in formatted
        assert "amount" in formatted
        assert "INT64" in formatted

    def test_format_context_with_join_paths(self):
        """Test context formatting with join paths."""
        context = {
            "join_paths": [
                {
                    "tables": ["orders", "customers"],
                    "condition": "orders.customer_id = customers.id"
                }
            ]
        }

        formatted = format_context_for_prompt(context)

        assert "orders" in formatted
        assert "customers" in formatted

    def test_format_context_with_semantic_mappings(self):
        """Test context formatting with semantic mappings."""
        context = {
            "semantic_mappings": [
                {"term": "revenue", "sql_expression": "SUM(amount)"}
            ]
        }

        formatted = format_context_for_prompt(context)

        assert "revenue" in formatted
        assert "SUM(amount)" in formatted

    def test_format_empty_context(self):
        """Test formatting of empty context."""
        formatted = format_context_for_prompt({})

        assert "No context available" in formatted

    def test_build_sql_prompt(self):
        """Test full prompt building."""
        prompt = build_sql_prompt(
            question="What is our revenue?",
            context_package={"recommended_tables": []},
            dialect="bigquery"
        )

        assert "What is our revenue?" in prompt
        assert "bigquery" in prompt.lower()

    def test_get_system_prompt(self):
        """Test getting system prompts."""
        default = get_system_prompt("default")
        anthropic = get_system_prompt("anthropic")

        assert "SQL" in default
        assert "Claude" in anthropic

        # Unknown provider should return default
        unknown = get_system_prompt("unknown_provider")
        assert unknown == default


class TestModels:
    """Tests for data models."""

    def test_sql_generation_request_defaults(self):
        """Test SQLGenerationRequest default values."""
        request = SQLGenerationRequest(
            question="Test question"
        )

        assert request.provider == LLMProvider.DEMO
        assert request.model is None
        assert request.max_tokens == 2000
        assert request.temperature == 0.1
        assert request.validate_sql is True

    def test_sql_generation_request_validation(self):
        """Test SQLGenerationRequest validation."""
        # Should raise for empty question
        with pytest.raises(Exception):
            SQLGenerationRequest(question="")

    def test_sql_generation_response(self):
        """Test SQLGenerationResponse creation."""
        response = SQLGenerationResponse(
            sql="SELECT 1",
            provider=LLMProvider.DEMO,
            model=LLMModel.DEMO_MODE,
            confidence=0.85,
            explanation="Test",
            tokens_used=100,
            estimated_cost_usd=0.01,
            latency_ms=50
        )

        assert response.sql == "SELECT 1"
        assert response.cached is False
        assert response.validation_result is None

    def test_cost_record(self):
        """Test CostRecord creation."""
        record = CostRecord(
            provider=LLMProvider.ANTHROPIC,
            model=LLMModel.CLAUDE_35_SONNET,
            input_tokens=500,
            output_tokens=200,
            cost_usd=0.02,
            session_id="session-1"
        )

        assert record.provider == LLMProvider.ANTHROPIC
        assert record.input_tokens + record.output_tokens == 700

    def test_rate_limit_status(self):
        """Test RateLimitStatus creation."""
        status = RateLimitStatus(
            requests_remaining=10,
            tokens_remaining=5000,
            reset_time=datetime.utcnow() + timedelta(hours=1),
            budget_remaining_usd=5.0,
            is_allowed=True
        )

        assert status.requests_remaining == 10
        assert status.is_allowed
