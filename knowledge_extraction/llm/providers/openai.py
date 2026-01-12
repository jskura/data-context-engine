"""
OpenAI GPT LLM provider.

This provider integrates with OpenAI's API to generate SQL
queries using GPT models.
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

# Check if openai package is available
try:
    from openai import AsyncOpenAI
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False
    AsyncOpenAI = None


@LLMClientFactory.register(LLMProvider.OPENAI)
class OpenAIClient(BaseLLMClient):
    """OpenAI GPT client for SQL generation.

    Supports GPT-4, GPT-4 Turbo, GPT-4o, and GPT-3.5 Turbo.
    """

    provider = LLMProvider.OPENAI

    # Cost per 1K tokens (as of 2026-01)
    COSTS = {
        LLMModel.GPT4: (0.03, 0.06),
        LLMModel.GPT4_TURBO: (0.01, 0.03),
        LLMModel.GPT4O: (0.005, 0.015),
        LLMModel.GPT4O_MINI: (0.00015, 0.0006),
        LLMModel.GPT35_TURBO: (0.0005, 0.0015),
    }

    def __init__(self, api_key: Optional[str] = None):
        """Initialize OpenAI client.

        Args:
            api_key: Optional API key. Falls back to env var.

        Raises:
            ImportError: If openai package not installed.
            ValueError: If no API key available.
        """
        if not OPENAI_AVAILABLE:
            raise ImportError(
                "openai package not installed. "
                "Install with: pip install openai"
            )

        api_key = api_key or os.environ.get("OPENAI_API_KEY")
        if not api_key:
            raise ValueError(
                "OPENAI_API_KEY not set. "
                "Set environment variable or pass api_key parameter."
            )

        self.client = AsyncOpenAI(api_key=api_key)

    async def generate_sql(
        self,
        request: SQLGenerationRequest
    ) -> SQLGenerationResponse:
        """Generate SQL using GPT.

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
        system = get_system_prompt("openai")

        # Call OpenAI API
        response = await self.client.chat.completions.create(
            model=model.value,
            max_tokens=request.max_tokens,
            temperature=request.temperature,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": prompt}
            ]
        )

        latency_ms = int((time.perf_counter() - start) * 1000)

        # Parse the response
        response_text = response.choices[0].message.content or ""
        sql, explanation, confidence, caveats = self._parse_response(response_text)

        # Calculate cost
        input_tokens = response.usage.prompt_tokens if response.usage else 0
        output_tokens = response.usage.completion_tokens if response.usage else 0

        input_cost, output_cost = self.get_cost_per_token(model)
        cost = (
            input_tokens * input_cost / 1000 +
            output_tokens * output_cost / 1000
        )

        return SQLGenerationResponse(
            sql=sql,
            provider=self.provider,
            model=model,
            confidence=confidence,
            explanation=explanation,
            tokens_used=input_tokens + output_tokens,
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

        system = get_system_prompt("openai")

        stream = await self.client.chat.completions.create(
            model=model.value,
            max_tokens=request.max_tokens,
            temperature=request.temperature,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": prompt}
            ],
            stream=True
        )

        async for chunk in stream:
            if chunk.choices and chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content

    def get_cost_per_token(self, model: LLMModel) -> tuple[float, float]:
        """Get cost per 1K tokens for a model.

        Args:
            model: The model to get costs for.

        Returns:
            Tuple of (input_cost, output_cost) per 1K tokens.
        """
        return self.COSTS.get(model, (0.005, 0.015))

    def get_default_model(self) -> LLMModel:
        """Get the default model for this provider.

        Returns:
            GPT4O as default.
        """
        return LLMModel.GPT4O

    def _parse_response(self, text: str) -> tuple[str, str, float, list]:
        """Parse SQL, explanation, and confidence from response.

        Args:
            text: The response text from GPT.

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
            explanation = re.sub(r"```sql.*?```", "", explanation, flags=re.DOTALL)
            explanation = explanation.strip()

        # Extract confidence
        confidence_match = re.search(
            r"\*\*Confidence[:\*]*\*?\s*(\d+(?:\.\d+)?)",
            text,
            re.IGNORECASE
        )
        if confidence_match:
            confidence = float(confidence_match.group(1))
            if confidence > 1:
                confidence = confidence / 100
        else:
            confidence = 0.85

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
                for line in caveat_text.split("\n"):
                    line = line.strip().lstrip("-*•").strip()
                    if line:
                        caveats.append(line)

        return sql, explanation, confidence, caveats
