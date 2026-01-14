"""
Output formatters for different LLM providers.

This package provides formatters that transform ContextPackage into
provider-specific formats optimized for:
- Google Conversational Analytics
- OpenAI function calling
- Anthropic Claude

Each formatter adapts the context to the specific requirements and
best practices of the target LLM provider.
"""

from .google_ca import GoogleCAFormatter
from .openai import OpenAIFormatter
from .anthropic import AnthropicFormatter


__all__ = [
    "GoogleCAFormatter",
    "OpenAIFormatter",
    "AnthropicFormatter",
]
