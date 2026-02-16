"""
Google Gemini LLM provider.

This provider integrates with Google's Generative AI API to generate
SQL queries using Gemini models.
"""

import os
import re
import time
import logging
from typing import Any, AsyncIterator, Dict, Optional

from ..client import BaseLLMClient, LLMClientFactory
from ..models import (
    SQLGenerationRequest,
    SQLGenerationResponse,
    LLMProvider,
    LLMModel,
)
from ..prompts import build_sql_prompt, get_system_prompt

logger = logging.getLogger(__name__)

# Check if google-generativeai package is available
try:
    import google.generativeai as genai
    GOOGLE_AVAILABLE = True
except ImportError:
    GOOGLE_AVAILABLE = False
    genai = None


@LLMClientFactory.register(LLMProvider.GOOGLE)
class GoogleClient(BaseLLMClient):
    """Google Gemini client for SQL generation.

    Supports Gemini Pro, Gemini 1.5 Flash, and Gemini 1.5 Pro.
    """

    provider = LLMProvider.GOOGLE

    # Cost per 1K characters (Google charges by characters, approximated to tokens)
    # Using approximate conversion: 1 token ≈ 4 characters
    COSTS = {
        LLMModel.GEMINI_PRO: (0.0005, 0.0015),
        LLMModel.GEMINI_FLASH: (0.000075, 0.0003),
        LLMModel.GEMINI_PRO_15: (0.00125, 0.005),
    }

    # Model name mapping for API
    MODEL_NAMES = {
        LLMModel.GEMINI_PRO: "gemini-pro",
        LLMModel.GEMINI_FLASH: "gemini-2.5-flash",
        LLMModel.GEMINI_PRO_15: "gemini-1.5-pro",
    }

    def __init__(self, api_key: Optional[str] = None):
        """Initialize Google client.

        Args:
            api_key: Optional API key. Falls back to env var.

        Raises:
            ImportError: If google-generativeai package not installed.
            ValueError: If no API key available.
        """
        if not GOOGLE_AVAILABLE:
            raise ImportError(
                "google-generativeai package not installed. "
                "Install with: pip install google-generativeai"
            )

        api_key = api_key or os.environ.get("GOOGLE_API_KEY")
        if not api_key:
            raise ValueError(
                "GOOGLE_API_KEY not set. "
                "Set environment variable or pass api_key parameter."
            )

        genai.configure(api_key=api_key)
        self._api_key = api_key

    async def generate_sql(
        self,
        request: SQLGenerationRequest
    ) -> SQLGenerationResponse:
        """Generate SQL using Gemini.

        Args:
            request: The SQL generation request.

        Returns:
            SQLGenerationResponse with generated SQL.
        """
        import asyncio

        start = time.perf_counter()

        model_enum = request.model or self.get_default_model()
        model_name = self.MODEL_NAMES.get(model_enum, "gemini-pro")

        # Build the prompt
        prompt = build_sql_prompt(
            question=request.question,
            context_package=request.context_package,
            dialect=request.dialect
        )

        # Get system prompt and prepend it
        system = get_system_prompt("google")
        full_prompt = f"{system}\n\n{prompt}"

        # Create model
        model = genai.GenerativeModel(model_name)

        # Configure generation
        generation_config = genai.types.GenerationConfig(
            max_output_tokens=request.max_tokens,
            temperature=request.temperature,
        )

        # Generate (sync API, run in executor)
        loop = asyncio.get_event_loop()
        response = await loop.run_in_executor(
            None,
            lambda: model.generate_content(
                full_prompt,
                generation_config=generation_config
            )
        )

        latency_ms = int((time.perf_counter() - start) * 1000)

        # Parse the response
        response_text = response.text if response.text else ""
        sql, explanation, confidence, caveats = self._parse_response(response_text)

        # Estimate tokens (approximate: 1 token ≈ 4 characters)
        input_chars = len(full_prompt)
        output_chars = len(response_text)
        input_tokens = input_chars // 4
        output_tokens = output_chars // 4

        # Calculate cost
        input_cost, output_cost = self.get_cost_per_token(model_enum)
        cost = (
            input_tokens * input_cost / 1000 +
            output_tokens * output_cost / 1000
        )

        return SQLGenerationResponse(
            sql=sql,
            provider=self.provider,
            model=model_enum,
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
        import asyncio

        model_enum = request.model or self.get_default_model()
        model_name = self.MODEL_NAMES.get(model_enum, "gemini-pro")

        prompt = build_sql_prompt(
            question=request.question,
            context_package=request.context_package,
            dialect=request.dialect
        )

        system = get_system_prompt("google")
        full_prompt = f"{system}\n\n{prompt}"

        model = genai.GenerativeModel(model_name)

        generation_config = genai.types.GenerationConfig(
            max_output_tokens=request.max_tokens,
            temperature=request.temperature,
        )

        # Use streaming (sync API)
        loop = asyncio.get_event_loop()

        def stream_generator():
            response = model.generate_content(
                full_prompt,
                generation_config=generation_config,
                stream=True
            )
            for chunk in response:
                if chunk.text:
                    yield chunk.text

        # Convert sync generator to async
        for chunk in stream_generator():
            yield chunk
            await asyncio.sleep(0)  # Yield control

    def get_cost_per_token(self, model: LLMModel) -> tuple[float, float]:
        """Get cost per 1K tokens for a model.

        Args:
            model: The model to get costs for.

        Returns:
            Tuple of (input_cost, output_cost) per 1K tokens.
        """
        return self.COSTS.get(model, (0.0005, 0.0015))

    def get_default_model(self) -> LLMModel:
        """Get the default model for this provider.

        Returns:
            GEMINI_FLASH as default (good balance of speed/cost).
        """
        return LLMModel.GEMINI_FLASH

    async def generate_text(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        max_tokens: int = 1024,
        temperature: float = 0.3,
    ) -> str:
        """Generate text using Gemini without SQL-specific prompt wrapping.

        Args:
            prompt: The user prompt.
            system_prompt: Optional system prompt to prepend.
            max_tokens: Maximum output tokens.
            temperature: Sampling temperature.

        Returns:
            Generated text string.
        """
        import asyncio

        model_enum = self.get_default_model()
        model_name = self.MODEL_NAMES.get(model_enum, "gemini-2.5-flash")
        model = genai.GenerativeModel(model_name)

        full_prompt = f"{system_prompt}\n\n{prompt}" if system_prompt else prompt

        generation_config = genai.types.GenerationConfig(
            max_output_tokens=max_tokens,
            temperature=temperature,
        )

        loop = asyncio.get_event_loop()
        response = await loop.run_in_executor(
            None,
            lambda: model.generate_content(full_prompt, generation_config=generation_config)
        )

        return response.text if response.text else ""

    async def extract_concepts(
        self,
        question: str,
        vocabulary_prompt: str,
        system_prompt: str,
    ) -> dict:
        """Extract concepts using Gemini with JSON mode."""
        import asyncio
        import json

        model = genai.GenerativeModel(
            self.MODEL_NAMES[self.get_default_model()],
            generation_config=genai.types.GenerationConfig(
                response_mime_type="application/json",
                max_output_tokens=1024,
                temperature=0.1,
            ),
        )

        full_prompt = (
            f"{system_prompt}\n\n"
            f"{vocabulary_prompt}\n\n"
            f"## QUESTION\n{question}"
        )

        loop = asyncio.get_event_loop()
        response = await loop.run_in_executor(
            None,
            lambda: model.generate_content(full_prompt),
        )

        return json.loads(response.text)

    def _parse_response(self, text: str) -> tuple[str, str, float, list]:
        """Parse SQL, explanation, and confidence from response.

        Args:
            text: The response text from Gemini.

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
            confidence = 0.80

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
