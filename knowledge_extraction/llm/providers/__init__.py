"""
LLM Provider Implementations.

This package contains provider-specific LLM client implementations:
- demo: Fallback demo mode without API calls
- anthropic: Anthropic Claude models
- openai: OpenAI GPT models
- google: Google Gemini models

Each provider implements the BaseLLMClient interface.
"""

from .demo import DemoLLMClient

# Lazy imports for optional dependencies
def get_anthropic_client():
    """Get Anthropic client (lazy import)."""
    from .anthropic import AnthropicClient
    return AnthropicClient

def get_openai_client():
    """Get OpenAI client (lazy import)."""
    from .openai import OpenAIClient
    return OpenAIClient

def get_google_client():
    """Get Google client (lazy import)."""
    from .google import GoogleClient
    return GoogleClient

__all__ = [
    "DemoLLMClient",
    "get_anthropic_client",
    "get_openai_client",
    "get_google_client",
]
