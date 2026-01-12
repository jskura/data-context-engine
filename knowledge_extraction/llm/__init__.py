"""
LLM Integration Module for NL2SQL.

This module provides LLM-based SQL generation capabilities with:
- Multi-provider support (OpenAI, Anthropic, Google, Demo)
- SQL validation and safety checks
- Rate limiting and cost tracking
- Query caching for performance
- Graceful fallback to demo mode

Usage:
    from knowledge_extraction.llm import LLMOrchestrator, SQLGenerationRequest

    orchestrator = LLMOrchestrator()
    request = SQLGenerationRequest(
        question="What are our top customers?",
        context_package={...},
    )
    response = await orchestrator.generate_sql(request, known_tables, known_columns)
"""

from .models import (
    LLMProvider,
    LLMModel,
    SQLGenerationRequest,
    SQLGenerationResponse,
    SQLValidationResult,
    CostRecord,
    RateLimitStatus,
)
from .client import BaseLLMClient, LLMClientFactory
from .orchestrator import LLMOrchestrator
from .validator import SQLValidator
from .cache import QueryCache
from .rate_limiter import RateLimiter
from .config import LLMSettings, get_settings

__all__ = [
    # Models
    "LLMProvider",
    "LLMModel",
    "SQLGenerationRequest",
    "SQLGenerationResponse",
    "SQLValidationResult",
    "CostRecord",
    "RateLimitStatus",
    # Client
    "BaseLLMClient",
    "LLMClientFactory",
    # Core
    "LLMOrchestrator",
    "SQLValidator",
    "QueryCache",
    "RateLimiter",
    # Config
    "LLMSettings",
    "get_settings",
]
