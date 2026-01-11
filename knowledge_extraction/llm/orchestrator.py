"""
LLM Orchestrator for SQL generation.

This module coordinates the LLM generation process, managing:
- Rate limiting checks
- Query caching
- Provider selection and fallback
- SQL validation
- Cost tracking
"""

import hashlib
import logging
from datetime import datetime
from typing import Optional, AsyncIterator, Set, Dict

from .client import LLMClientFactory, BaseLLMClient
from .cache import QueryCache
from .rate_limiter import RateLimiter
from .validator import SQLValidator
from .config import get_settings, LLMSettings
from .models import (
    SQLGenerationRequest,
    SQLGenerationResponse,
    LLMProvider,
    LLMModel,
    CostRecord,
    RateLimitStatus,
)

logger = logging.getLogger(__name__)


class LLMOrchestrator:
    """Orchestrates LLM SQL generation with caching, rate limiting, and validation.

    This is the main entry point for SQL generation. It handles:
    1. Rate limit checking before making requests
    2. Cache lookup for repeated queries
    3. Provider selection and automatic fallback
    4. SQL validation after generation
    5. Cost tracking and logging
    """

    def __init__(
        self,
        settings: Optional[LLMSettings] = None,
        rate_limiter: Optional[RateLimiter] = None,
        cache: Optional[QueryCache] = None,
        fallback_provider: LLMProvider = LLMProvider.DEMO
    ):
        """Initialize orchestrator.

        Args:
            settings: LLM settings. Uses defaults if not provided.
            rate_limiter: Rate limiter instance. Creates one if not provided.
            cache: Query cache instance. Creates one if not provided.
            fallback_provider: Provider to use when primary fails.
        """
        self.settings = settings or get_settings()
        self.rate_limiter = rate_limiter or RateLimiter(
            requests_per_hour=self.settings.requests_per_hour,
            tokens_per_hour=self.settings.tokens_per_hour,
            daily_budget_usd=self.settings.daily_budget_usd,
            monthly_budget_usd=self.settings.monthly_budget_usd,
        )
        self.cache = cache or QueryCache(
            ttl_hours=self.settings.cache_ttl_hours,
            max_entries=self.settings.cache_max_entries,
        )
        self.fallback_provider = fallback_provider
        self._clients: Dict[LLMProvider, BaseLLMClient] = {}

    def _get_client(self, provider: LLMProvider) -> BaseLLMClient:
        """Get or create client for provider.

        Args:
            provider: The LLM provider.

        Returns:
            Client instance for the provider.

        Raises:
            ValueError: If client cannot be created.
        """
        if provider not in self._clients:
            try:
                self._clients[provider] = LLMClientFactory.create(provider)
                logger.debug(f"Created client for provider: {provider}")
            except Exception as e:
                logger.warning(f"Failed to create {provider} client: {e}")
                if provider != self.fallback_provider:
                    logger.info(f"Falling back to {self.fallback_provider}")
                    return self._get_client(self.fallback_provider)
                raise

        return self._clients[provider]

    async def generate_sql(
        self,
        request: SQLGenerationRequest,
        known_tables: Optional[Set[str]] = None,
        known_columns: Optional[Dict[str, Set[str]]] = None
    ) -> SQLGenerationResponse:
        """Generate SQL with all safeguards.

        This is the main method for SQL generation. It:
        1. Checks rate limits
        2. Looks up cache
        3. Calls LLM provider
        4. Validates SQL
        5. Records usage

        Args:
            request: The SQL generation request.
            known_tables: Set of known table names for validation.
            known_columns: Dict mapping table names to column sets.

        Returns:
            SQLGenerationResponse with generated SQL and metadata.
        """
        session_id = request.session_id or "anonymous"

        if self.settings.log_requests:
            logger.info(f"SQL generation request: '{request.question[:100]}...'")

        # Check rate limits
        status = await self.rate_limiter.check_limit_async(session_id)
        if not self.rate_limiter.is_allowed(status):
            logger.warning(f"Rate limit exceeded for session {session_id}")
            # Fall back to demo mode
            return await self._generate_with_fallback(request)

        # Check cache
        cached = self.cache.get(request.question, request.context_package)
        if cached:
            logger.info(f"Cache hit for question: '{request.question[:50]}...'")
            return cached

        # Generate SQL
        try:
            client = self._get_client(request.provider)
            response = await client.generate_sql(request)
        except Exception as e:
            logger.error(f"LLM generation failed: {e}")
            if request.provider != self.fallback_provider:
                # Try fallback
                logger.info(f"Trying fallback provider: {self.fallback_provider}")
                fallback_request = request.model_copy()
                fallback_request.provider = self.fallback_provider
                return await self.generate_sql(
                    fallback_request, known_tables, known_columns
                )
            raise

        # Validate SQL if requested
        if request.validate_sql and (known_tables or known_columns):
            validator = SQLValidator(
                known_tables=known_tables or set(),
                known_columns=known_columns or {}
            )
            response.validation_result = validator.validate(
                response.sql,
                dialect=request.dialect
            )

            if not response.validation_result.is_valid:
                logger.warning(
                    f"Generated SQL validation failed: "
                    f"{response.validation_result.errors}"
                )

        # Record usage
        cost_record = CostRecord(
            timestamp=datetime.utcnow(),
            provider=response.provider,
            model=response.model,
            input_tokens=response.tokens_used // 2,  # Approximate split
            output_tokens=response.tokens_used // 2,
            cost_usd=response.estimated_cost_usd,
            session_id=session_id,
            question_hash=hashlib.sha256(
                request.question.encode()
            ).hexdigest()[:16]
        )
        await self.rate_limiter.record_usage_async(session_id, cost_record)

        # Cache result (only if not demo mode or if caching demo is OK)
        if response.provider != LLMProvider.DEMO or True:
            self.cache.set(request.question, request.context_package, response)

        if self.settings.log_responses:
            logger.debug(f"Generated SQL: {response.sql[:200]}...")

        return response

    async def generate_sql_stream(
        self,
        request: SQLGenerationRequest
    ) -> AsyncIterator[str]:
        """Generate SQL with streaming response.

        Args:
            request: The SQL generation request.

        Yields:
            String chunks of the response.
        """
        session_id = request.session_id or "anonymous"

        # Check rate limits
        status = await self.rate_limiter.check_limit_async(session_id)
        if not self.rate_limiter.is_allowed(status):
            yield "-- Rate limit exceeded, using demo mode\n"
            yield "SELECT * FROM demo_table LIMIT 10;"
            return

        try:
            client = self._get_client(request.provider)
            async for chunk in client.generate_sql_stream(request):
                yield chunk
        except Exception as e:
            logger.error(f"Streaming generation failed: {e}")
            yield f"-- Error: {str(e)}\n"
            yield "SELECT * FROM demo_table LIMIT 10;"

    async def _generate_with_fallback(
        self,
        request: SQLGenerationRequest
    ) -> SQLGenerationResponse:
        """Generate SQL using fallback provider.

        Args:
            request: The original request.

        Returns:
            SQLGenerationResponse from fallback provider.
        """
        fallback_request = request.model_copy()
        fallback_request.provider = self.fallback_provider
        fallback_request.model = None  # Use provider's default

        from .providers.demo import DemoLLMClient
        client = DemoLLMClient()

        response = await client.generate_sql(fallback_request)

        # Mark as rate limited
        response.caveats.append("Rate limit exceeded - generated in demo mode")

        return response

    async def get_rate_limit_status(
        self,
        session_id: str
    ) -> RateLimitStatus:
        """Get current rate limit status for a session.

        Args:
            session_id: Session identifier.

        Returns:
            RateLimitStatus with current limits.
        """
        return await self.rate_limiter.check_limit_async(session_id)

    def get_cache_stats(self) -> Dict:
        """Get cache statistics.

        Returns:
            Dictionary with cache statistics.
        """
        return self.cache.stats

    def get_usage_stats(
        self,
        session_id: Optional[str] = None,
        period: str = "day"
    ) -> Dict:
        """Get usage statistics.

        Args:
            session_id: Optional session filter.
            period: Time period ("hour", "day", "month").

        Returns:
            Dictionary with usage statistics.
        """
        return self.rate_limiter.get_usage_stats(session_id, period)

    def clear_cache(self) -> int:
        """Clear the query cache.

        Returns:
            Number of entries cleared.
        """
        return self.cache.clear()

    def reset_session_limits(self, session_id: str) -> None:
        """Reset rate limits for a session.

        Args:
            session_id: Session to reset.
        """
        self.rate_limiter.reset_session(session_id)

    @property
    def available_providers(self) -> list[LLMProvider]:
        """Get list of available (configured) providers.

        Returns:
            List of available LLMProvider values.
        """
        return self.settings.get_available_providers()


# Global orchestrator instance (lazy initialization)
_global_orchestrator: Optional[LLMOrchestrator] = None


def get_orchestrator() -> LLMOrchestrator:
    """Get or create the global orchestrator instance.

    Returns:
        LLMOrchestrator instance.
    """
    global _global_orchestrator
    if _global_orchestrator is None:
        _global_orchestrator = LLMOrchestrator()
    return _global_orchestrator


def reset_orchestrator() -> None:
    """Reset the global orchestrator (useful for testing)."""
    global _global_orchestrator
    _global_orchestrator = None
