"""
Anthropic Claude LLM provider.

This provider integrates with Anthropic's API to generate SQL
queries using Claude models.
"""

import os
import re
import time
import logging
from typing import AsyncIterator, Optional

from ..client import BaseLLMClient, LLMClientFactory
from ..models import (
    SQLGenerationRequest,
    SQLGenerationResponse,
    LLMProvider,
    LLMModel,
)
from ..prompts import build_sql_prompt, get_system_prompt

logger = logging.getLogger(__name__)

# Check if anthropic package is available
try:
    from anthropic import AsyncAnthropic
    ANTHROPIC_AVAILABLE = True
except ImportError:
    ANTHROPIC_AVAILABLE = False
    AsyncAnthropic = None


@LLMClientFactory.register(LLMProvider.ANTHROPIC)
class AnthropicClient(BaseLLMClient):
    """Anthropic Claude client for SQL generation.

    Supports Claude 3.5 Sonnet, Claude 3 Haiku, and Claude 3 Opus.
    """

    provider = LLMProvider.ANTHROPIC

    # Cost per 1K tokens (as of 2026-01)
    COSTS = {
        LLMModel.CLAUDE_35_SONNET: (0.003, 0.015),
        LLMModel.CLAUDE_3_HAIKU: (0.00025, 0.00125),
        LLMModel.CLAUDE_3_OPUS: (0.015, 0.075),
    }

    def __init__(self, api_key: Optional[str] = None):
        """Initialize Anthropic client.

        Args:
            api_key: Optional API key. Falls back to env var.

        Raises:
            ImportError: If anthropic package not installed.
            ValueError: If no API key available.
        """
        if not ANTHROPIC_AVAILABLE:
            raise ImportError(
                "anthropic package not installed. "
                "Install with: pip install anthropic"
            )

        api_key = api_key or os.environ.get("ANTHROPIC_API_KEY")
        if not api_key:
            raise ValueError(
                "ANTHROPIC_API_KEY not set. "
                "Set environment variable or pass api_key parameter."
            )

        self.client = AsyncAnthropic(api_key=api_key)

    async def generate_sql(
        self,
        request: SQLGenerationRequest
    ) -> SQLGenerationResponse:
        """Generate SQL using Claude.

        Args:
            request: The SQL generation request.

        Returns:
            SQLGenerationResponse with generated SQL.
        """
        start = time.perf_counter()

        model = request.model or self.get_default_model()

        # Build the prompt
        prompt = build_sql_prompt(
            question=request.question,
            context_package=request.context_package,
            dialect=request.dialect
        )

        # Get system prompt
        system = get_system_prompt("anthropic")

        # Call Anthropic API
        response = await self.client.messages.create(
            model=model.value,
            max_tokens=request.max_tokens,
            temperature=request.temperature,
            system=system,
            messages=[
                {"role": "user", "content": prompt}
            ]
        )

        latency_ms = int((time.perf_counter() - start) * 1000)

        # Parse the response
        response_text = response.content[0].text
        sql, explanation, confidence, caveats = self._parse_response(response_text)

        # Calculate cost
        input_cost, output_cost = self.get_cost_per_token(model)
        cost = (
            response.usage.input_tokens * input_cost / 1000 +
            response.usage.output_tokens * output_cost / 1000
        )

        return SQLGenerationResponse(
            sql=sql,
            provider=self.provider,
            model=model,
            confidence=confidence,
            explanation=explanation,
            tokens_used=response.usage.input_tokens + response.usage.output_tokens,
            estimated_cost_usd=cost,
            latency_ms=latency_ms,
            caveats=caveats
        )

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
        model = request.model or self.get_default_model()

        prompt = build_sql_prompt(
            question=request.question,
            context_package=request.context_package,
            dialect=request.dialect
        )

        system = get_system_prompt("anthropic")

        async with self.client.messages.stream(
            model=model.value,
            max_tokens=request.max_tokens,
            temperature=request.temperature,
            system=system,
            messages=[{"role": "user", "content": prompt}]
        ) as stream:
            async for text in stream.text_stream:
                yield text

    def get_cost_per_token(self, model: LLMModel) -> tuple[float, float]:
        """Get cost per 1K tokens for a model.

        Args:
            model: The model to get costs for.

        Returns:
            Tuple of (input_cost, output_cost) per 1K tokens.
        """
        return self.COSTS.get(model, (0.003, 0.015))

    def get_default_model(self) -> LLMModel:
        """Get the default model for this provider.

        Returns:
            CLAUDE_35_SONNET as default.
        """
        return LLMModel.CLAUDE_35_SONNET

    def _parse_response(self, text: str) -> tuple[str, str, float, list]:
        """Parse SQL, explanation, and confidence from response.

        Args:
            text: The response text from Claude.

        Returns:
            Tuple of (sql, explanation, confidence, caveats).
        """
        # Extract SQL from code block
        sql_match = re.search(r"```sql\n(.*?)\n```", text, re.DOTALL | re.IGNORECASE)
        if sql_match:
            sql = sql_match.group(1).strip()
        else:
            # Try to find SQL without code blocks
            sql_match = re.search(r"SELECT\s+.*?(?:;|\Z)", text, re.DOTALL | re.IGNORECASE)
            sql = sql_match.group(0).strip() if sql_match else ""

        # Extract explanation
        explanation_match = re.search(
            r"\*\*Explanation[:\*]*\*?\s*(.*?)(?:\*\*Confidence|\*\*Caveats|\Z)",
            text,
            re.DOTALL | re.IGNORECASE
        )
        explanation = explanation_match.group(1).strip() if explanation_match else ""

        # Clean up explanation
        if explanation:
            # Remove the SQL block if it got included
            explanation = re.sub(r"```sql.*?```", "", explanation, flags=re.DOTALL)
            explanation = explanation.strip()

        # Extract confidence if present
        confidence_match = re.search(
            r"\*\*Confidence[:\*]*\*?\s*(\d+(?:\.\d+)?)",
            text,
            re.IGNORECASE
        )
        if confidence_match:
            confidence = float(confidence_match.group(1))
            if confidence > 1:
                confidence = confidence / 100  # Convert percentage
        else:
            confidence = 0.85  # Default high confidence for real LLM

        # Extract caveats
        caveats = []
        caveats_match = re.search(
            r"\*\*Caveats[:\*]*\*?\s*(.*?)(?:\Z)",
            text,
            re.DOTALL | re.IGNORECASE
        )
        if caveats_match:
            caveat_text = caveats_match.group(1).strip()
            if caveat_text.lower() != "none":
                # Split by bullet points or newlines
                for line in caveat_text.split("\n"):
                    line = line.strip().lstrip("-*•").strip()
                    if line:
                        caveats.append(line)

        return sql, explanation, confidence, caveats
