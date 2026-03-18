"""
Data models for LLM integration.

This module defines Pydantic models for:
- LLM providers and model configurations
- SQL generation requests and responses
- SQL validation results
- Cost tracking and rate limiting
"""

from enum import Enum
from typing import Optional, List, Dict, Any
from datetime import datetime

from pydantic import BaseModel, Field


class LLMProvider(str, Enum):
    """Supported LLM providers."""
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    GOOGLE = "google"
    DEMO = "demo"  # Fallback mode without API calls


class LLMModel(str, Enum):
    """Supported LLM models by provider."""
    # OpenAI models
    GPT4 = "gpt-4"
    GPT4_TURBO = "gpt-4-turbo"
    GPT4O = "gpt-4o"
    GPT4O_MINI = "gpt-4o-mini"
    GPT35_TURBO = "gpt-3.5-turbo"

    # Anthropic models
    CLAUDE_35_SONNET = "claude-3-5-sonnet-20241022"
    CLAUDE_3_HAIKU = "claude-3-haiku-20240307"
    CLAUDE_3_OPUS = "claude-3-opus-20240229"

    # Google models
    GEMINI_PRO = "gemini-pro"
    GEMINI_FLASH = "gemini-2.5-flash"
    GEMINI_PRO_15 = "gemini-1.5-pro"
    GEMINI_25_PRO = "gemini-2.5-pro"
    GEMINI_25_FLASH = "gemini-2.5-flash"
    GEMINI_FLASH_LITE = "gemini-2.5-flash-lite"

    # Demo mode
    DEMO_MODE = "demo"


# Model to provider mapping
MODEL_PROVIDER_MAP: Dict[LLMModel, LLMProvider] = {
    # OpenAI
    LLMModel.GPT4: LLMProvider.OPENAI,
    LLMModel.GPT4_TURBO: LLMProvider.OPENAI,
    LLMModel.GPT4O: LLMProvider.OPENAI,
    LLMModel.GPT4O_MINI: LLMProvider.OPENAI,
    LLMModel.GPT35_TURBO: LLMProvider.OPENAI,
    # Anthropic
    LLMModel.CLAUDE_35_SONNET: LLMProvider.ANTHROPIC,
    LLMModel.CLAUDE_3_HAIKU: LLMProvider.ANTHROPIC,
    LLMModel.CLAUDE_3_OPUS: LLMProvider.ANTHROPIC,
    # Google (GEMINI_FLASH is an alias for GEMINI_25_FLASH)
    LLMModel.GEMINI_PRO: LLMProvider.GOOGLE,
    LLMModel.GEMINI_PRO_15: LLMProvider.GOOGLE,
    LLMModel.GEMINI_25_PRO: LLMProvider.GOOGLE,
    LLMModel.GEMINI_25_FLASH: LLMProvider.GOOGLE,
    LLMModel.GEMINI_FLASH_LITE: LLMProvider.GOOGLE,
    # Demo
    LLMModel.DEMO_MODE: LLMProvider.DEMO,
}


class SQLGenerationRequest(BaseModel):
    """Request to generate SQL from natural language."""

    question: str = Field(
        ...,
        description="The natural language question to convert to SQL",
        min_length=1,
        max_length=2000,
    )
    context_package: Dict[str, Any] = Field(
        default_factory=dict,
        description="Context package from context generator with tables, columns, etc.",
    )
    provider: LLMProvider = Field(
        default=LLMProvider.DEMO,
        description="LLM provider to use",
    )
    model: Optional[LLMModel] = Field(
        default=None,
        description="Specific model to use. Auto-selects default if None.",
    )
    max_tokens: int = Field(
        default=2000,
        ge=100,
        le=8000,
        description="Maximum tokens in response",
    )
    temperature: float = Field(
        default=0.1,
        ge=0.0,
        le=2.0,
        description="Sampling temperature. Lower = more deterministic.",
    )
    validate_sql: bool = Field(
        default=True,
        description="Whether to validate generated SQL",
    )
    stream: bool = Field(
        default=False,
        description="Whether to stream the response",
    )
    session_id: Optional[str] = Field(
        default=None,
        description="Session ID for rate limiting",
    )
    dialect: str = Field(
        default="bigquery",
        description="SQL dialect to generate (bigquery, postgres, etc.)",
    )


class SQLValidationResult(BaseModel):
    """Result of SQL validation."""

    is_valid: bool = Field(
        ...,
        description="Whether the SQL is valid overall",
    )
    syntax_ok: bool = Field(
        default=True,
        description="Whether SQL syntax is correct",
    )
    tables_exist: bool = Field(
        default=True,
        description="Whether all referenced tables exist",
    )
    columns_exist: bool = Field(
        default=True,
        description="Whether all referenced columns exist",
    )
    is_safe: bool = Field(
        default=True,
        description="Whether SQL is safe (no injection patterns)",
    )
    warnings: List[str] = Field(
        default_factory=list,
        description="Non-critical warnings about the SQL",
    )
    errors: List[str] = Field(
        default_factory=list,
        description="Critical errors that make SQL invalid",
    )


class SQLGenerationResponse(BaseModel):
    """Response containing generated SQL."""

    sql: str = Field(
        ...,
        description="The generated SQL query",
    )
    provider: LLMProvider = Field(
        ...,
        description="Provider that generated the SQL",
    )
    model: LLMModel = Field(
        ...,
        description="Model that generated the SQL",
    )
    confidence: float = Field(
        default=0.8,
        ge=0.0,
        le=1.0,
        description="Confidence score for the generated SQL",
    )
    explanation: str = Field(
        default="",
        description="Explanation of the query approach",
    )
    tokens_used: int = Field(
        default=0,
        ge=0,
        description="Total tokens used (input + output)",
    )
    estimated_cost_usd: float = Field(
        default=0.0,
        ge=0.0,
        description="Estimated cost in USD",
    )
    latency_ms: int = Field(
        default=0,
        ge=0,
        description="Response latency in milliseconds",
    )
    cached: bool = Field(
        default=False,
        description="Whether this response was served from cache",
    )
    validation_result: Optional[SQLValidationResult] = Field(
        default=None,
        description="SQL validation result if validation was performed",
    )
    caveats: List[str] = Field(
        default_factory=list,
        description="Caveats or assumptions made in the query",
    )


class CostRecord(BaseModel):
    """Record of LLM cost for tracking."""

    timestamp: datetime = Field(
        default_factory=datetime.utcnow,
        description="When the cost was incurred",
    )
    provider: LLMProvider = Field(
        ...,
        description="LLM provider used",
    )
    model: LLMModel = Field(
        ...,
        description="Model used",
    )
    input_tokens: int = Field(
        default=0,
        ge=0,
        description="Number of input tokens",
    )
    output_tokens: int = Field(
        default=0,
        ge=0,
        description="Number of output tokens",
    )
    cost_usd: float = Field(
        default=0.0,
        ge=0.0,
        description="Cost in USD",
    )
    session_id: Optional[str] = Field(
        default=None,
        description="Session ID associated with this cost",
    )
    question_hash: str = Field(
        default="",
        description="Hash of the question for deduplication",
    )


class RateLimitStatus(BaseModel):
    """Current rate limit status for a session."""

    requests_remaining: int = Field(
        ...,
        ge=0,
        description="Number of requests remaining in current period",
    )
    tokens_remaining: int = Field(
        ...,
        ge=0,
        description="Number of tokens remaining in current period",
    )
    reset_time: datetime = Field(
        ...,
        description="When the rate limit resets",
    )
    budget_remaining_usd: float = Field(
        ...,
        ge=0.0,
        description="Budget remaining in USD",
    )
    is_allowed: bool = Field(
        default=True,
        description="Whether requests are currently allowed",
    )


class ContextRequest(BaseModel):
    """Request for context generation with optional SQL."""

    question: str = Field(
        ...,
        description="Natural language question",
        min_length=1,
        max_length=2000,
    )
    include_examples: bool = Field(
        default=True,
        description="Whether to include example queries",
    )
    max_tables: int = Field(
        default=10,
        ge=1,
        le=50,
        description="Maximum number of tables to include",
    )


class ContextResponse(BaseModel):
    """Response with context and optionally generated SQL."""

    question: str = Field(
        ...,
        description="Original question",
    )
    confidence: float = Field(
        default=0.0,
        ge=0.0,
        le=1.0,
        description="Confidence score for context matching",
    )
    business_concepts: List[str] = Field(
        default_factory=list,
        description="Extracted business concepts",
    )
    recommended_tables: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Recommended tables for the query",
    )
    join_paths: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Recommended join paths",
    )
    semantic_mappings: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Business term to SQL mappings",
    )
    example_queries: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Similar example queries",
    )
    generated_sql: Optional[SQLGenerationResponse] = Field(
        default=None,
        description="Generated SQL if requested",
    )
