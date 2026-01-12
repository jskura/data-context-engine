"""
Configuration settings for LLM integration.

This module defines settings classes for LLM configuration,
loading from environment variables with sensible defaults.
"""

import os
from typing import Optional
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings

from .models import LLMProvider, LLMModel


class LLMSettings(BaseSettings):
    """LLM configuration settings.

    All settings can be overridden via environment variables with
    the LLM_ prefix.
    """

    # API Keys
    openai_api_key: Optional[str] = Field(
        default=None,
        description="OpenAI API key",
    )
    anthropic_api_key: Optional[str] = Field(
        default=None,
        description="Anthropic API key",
    )
    google_api_key: Optional[str] = Field(
        default=None,
        description="Google AI API key",
    )

    # Defaults
    default_provider: LLMProvider = Field(
        default=LLMProvider.DEMO,
        description="Default LLM provider",
    )
    default_model: Optional[str] = Field(
        default=None,
        description="Default model (auto-selected if None)",
    )

    # Rate Limiting
    requests_per_hour: int = Field(
        default=60,
        ge=1,
        description="Maximum requests per hour per session",
    )
    tokens_per_hour: int = Field(
        default=100000,
        ge=1000,
        description="Maximum tokens per hour per session",
    )
    daily_budget_usd: float = Field(
        default=10.0,
        ge=0.0,
        description="Daily budget cap in USD",
    )
    monthly_budget_usd: float = Field(
        default=100.0,
        ge=0.0,
        description="Monthly budget cap in USD",
    )

    # Caching
    cache_ttl_hours: int = Field(
        default=24,
        ge=1,
        description="Cache TTL in hours",
    )
    cache_max_entries: int = Field(
        default=1000,
        ge=10,
        description="Maximum cache entries",
    )

    # Validation
    validate_sql: bool = Field(
        default=True,
        description="Whether to validate generated SQL",
    )
    sql_dialect: str = Field(
        default="bigquery",
        description="Default SQL dialect",
    )

    # Request settings
    default_max_tokens: int = Field(
        default=2000,
        ge=100,
        le=8000,
        description="Default max tokens for generation",
    )
    default_temperature: float = Field(
        default=0.1,
        ge=0.0,
        le=2.0,
        description="Default temperature for generation",
    )
    request_timeout_seconds: int = Field(
        default=60,
        ge=10,
        description="Request timeout in seconds",
    )

    # Logging
    log_requests: bool = Field(
        default=True,
        description="Whether to log LLM requests",
    )
    log_responses: bool = Field(
        default=False,
        description="Whether to log full LLM responses",
    )

    model_config = {
        "env_prefix": "LLM_",
        "case_sensitive": False,
        "extra": "ignore",
    }

    def get_api_key(self, provider: LLMProvider) -> Optional[str]:
        """Get the API key for a specific provider.

        Args:
            provider: The LLM provider.

        Returns:
            API key string or None if not configured.
        """
        key_map = {
            LLMProvider.OPENAI: self.openai_api_key,
            LLMProvider.ANTHROPIC: self.anthropic_api_key,
            LLMProvider.GOOGLE: self.google_api_key,
        }
        return key_map.get(provider)

    def is_provider_configured(self, provider: LLMProvider) -> bool:
        """Check if a provider has required configuration.

        Args:
            provider: The LLM provider to check.

        Returns:
            True if provider is configured and usable.
        """
        if provider == LLMProvider.DEMO:
            return True
        return self.get_api_key(provider) is not None

    def get_available_providers(self) -> list[LLMProvider]:
        """Get list of configured providers.

        Returns:
            List of providers that are properly configured.
        """
        available = [LLMProvider.DEMO]
        for provider in [LLMProvider.OPENAI, LLMProvider.ANTHROPIC, LLMProvider.GOOGLE]:
            if self.is_provider_configured(provider):
                available.append(provider)
        return available


@lru_cache()
def get_settings() -> LLMSettings:
    """Get cached LLM settings instance.

    Returns:
        LLMSettings instance with values from environment.
    """
    return LLMSettings()


def reload_settings() -> LLMSettings:
    """Reload settings (clears cache).

    Returns:
        Fresh LLMSettings instance.
    """
    get_settings.cache_clear()
    return get_settings()
