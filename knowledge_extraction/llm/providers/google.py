"""
Google Gemini LLM provider.

Uses the new google-genai SDK with Vertex AI for authentication via
Application Default Credentials (ADC). Supports Gemini 2.5 Flash/Pro.
"""

import asyncio
import json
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

# Check if google-genai package is available
try:
    from google import genai
    from google.genai import types as genai_types
    GOOGLE_AVAILABLE = True
except ImportError:
    GOOGLE_AVAILABLE = False
    genai = None
    genai_types = None


@LLMClientFactory.register(LLMProvider.GOOGLE)
class GoogleClient(BaseLLMClient):
    """Google Gemini client using the new google-genai SDK with Vertex AI.

    Authenticates via ADC (Application Default Credentials) through Vertex AI,
    so no API key is needed when running on GCP or with gcloud auth configured.
    """

    provider = LLMProvider.GOOGLE

    # Cost per 1K tokens (approximate)
    # Note: GEMINI_FLASH is an alias for GEMINI_25_FLASH in the enum
    COSTS = {
        LLMModel.GEMINI_PRO: (0.0005, 0.0015),
        LLMModel.GEMINI_PRO_15: (0.00125, 0.005),
        LLMModel.GEMINI_25_PRO: (0.00125, 0.01),
        LLMModel.GEMINI_25_FLASH: (0.000075, 0.0003),
        LLMModel.GEMINI_FLASH_LITE: (0.000038, 0.00015),
    }

    # Model name mapping for API
    MODEL_NAMES = {
        LLMModel.GEMINI_PRO: "gemini-pro",
        LLMModel.GEMINI_PRO_15: "gemini-1.5-pro",
        LLMModel.GEMINI_25_PRO: "gemini-2.5-pro",
        LLMModel.GEMINI_25_FLASH: "gemini-2.5-flash",
        LLMModel.GEMINI_FLASH_LITE: "gemini-2.5-flash-lite",
    }

    def __init__(self, api_key: Optional[str] = None):
        """Initialize Google client.

        Tries Vertex AI (ADC) first, falls back to API key auth.

        Args:
            api_key: Optional API key. Falls back to env var or Vertex AI ADC.
        """
        if not GOOGLE_AVAILABLE:
            raise ImportError(
                "google-genai package not installed. "
                "Install with: pip install google-genai"
            )

        api_key = api_key or os.environ.get("GOOGLE_API_KEY")

        # Try Vertex AI with ADC first (no API key needed)
        project = os.environ.get("GOOGLE_CLOUD_PROJECT", os.environ.get("GCP_PROJECT", os.environ.get("GCP_PROJECT_ID", "")))
        location = os.environ.get("GOOGLE_CLOUD_LOCATION", "us-central1")

        if api_key:
            self._client = genai.Client(api_key=api_key)
            logger.info("Google client initialized with API key")
        else:
            self._client = genai.Client(
                vertexai=True,
                project=project,
                location=location,
            )
            logger.info(f"Google client initialized with Vertex AI ADC (project={project}, location={location})")

    async def generate_sql(
        self,
        request: SQLGenerationRequest
    ) -> SQLGenerationResponse:
        """Generate SQL using Gemini."""
        start = time.perf_counter()

        model_enum = request.model or self.get_default_model()
        model_name = self.MODEL_NAMES.get(model_enum, "gemini-2.5-flash")

        prompt = build_sql_prompt(
            question=request.question,
            context_package=request.context_package,
            dialect=request.dialect
        )

        system = get_system_prompt("google")
        full_prompt = f"{system}\n\n{prompt}"

        config = genai_types.GenerateContentConfig(
            max_output_tokens=request.max_tokens,
            temperature=request.temperature,
        )

        loop = asyncio.get_event_loop()
        response = await loop.run_in_executor(
            None,
            lambda: self._client.models.generate_content(
                model=model_name,
                contents=full_prompt,
                config=config,
            )
        )

        latency_ms = int((time.perf_counter() - start) * 1000)

        response_text = response.text if response.text else ""
        sql, explanation, confidence, caveats = self._parse_response(response_text)

        input_tokens = getattr(response, 'usage_metadata', None)
        input_tok = getattr(input_tokens, 'prompt_token_count', len(full_prompt) // 4) if input_tokens else len(full_prompt) // 4
        output_tok = getattr(input_tokens, 'candidates_token_count', len(response_text) // 4) if input_tokens else len(response_text) // 4

        input_cost, output_cost = self.get_cost_per_token(model_enum)
        cost = (input_tok * input_cost / 1000) + (output_tok * output_cost / 1000)

        return SQLGenerationResponse(
            sql=sql,
            provider=self.provider,
            model=model_enum,
            confidence=confidence,
            explanation=explanation,
            tokens_used=input_tok + output_tok,
            estimated_cost_usd=cost,
            latency_ms=latency_ms,
            caveats=caveats
        )

    async def generate_sql_stream(
        self,
        request: SQLGenerationRequest
    ) -> AsyncIterator[str]:
        """Generate SQL with streaming response."""
        model_enum = request.model or self.get_default_model()
        model_name = self.MODEL_NAMES.get(model_enum, "gemini-2.5-flash")

        prompt = build_sql_prompt(
            question=request.question,
            context_package=request.context_package,
            dialect=request.dialect
        )

        system = get_system_prompt("google")
        full_prompt = f"{system}\n\n{prompt}"

        config = genai_types.GenerateContentConfig(
            max_output_tokens=request.max_tokens,
            temperature=request.temperature,
        )

        def stream_generator():
            for chunk in self._client.models.generate_content_stream(
                model=model_name,
                contents=full_prompt,
                config=config,
            ):
                if chunk.text:
                    yield chunk.text

        for chunk in stream_generator():
            yield chunk
            await asyncio.sleep(0)

    def get_cost_per_token(self, model: LLMModel) -> tuple[float, float]:
        return self.COSTS.get(model, (0.0005, 0.0015))

    def get_default_model(self) -> LLMModel:
        return LLMModel.GEMINI_25_FLASH

    async def generate_text(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        max_tokens: int = 1024,
        temperature: float = 0.3,
    ) -> str:
        """Generate text using Gemini without SQL-specific prompt wrapping."""
        model_name = self.MODEL_NAMES.get(self.get_default_model(), "gemini-2.5-flash")
        full_prompt = f"{system_prompt}\n\n{prompt}" if system_prompt else prompt

        config = genai_types.GenerateContentConfig(
            max_output_tokens=max_tokens,
            temperature=temperature,
        )

        loop = asyncio.get_event_loop()
        response = await loop.run_in_executor(
            None,
            lambda: self._client.models.generate_content(
                model=model_name,
                contents=full_prompt,
                config=config,
            )
        )

        return response.text if response.text else ""

    async def extract_concepts(
        self,
        question: str,
        vocabulary_prompt: str,
        system_prompt: str,
    ) -> dict:
        """Extract concepts using Gemini with JSON mode."""
        model_name = self.MODEL_NAMES[self.get_default_model()]

        full_prompt = (
            f"{system_prompt}\n\n"
            f"{vocabulary_prompt}\n\n"
            f"## QUESTION\n{question}"
        )

        config = genai_types.GenerateContentConfig(
            response_mime_type="application/json",
            max_output_tokens=1024,
            temperature=0.1,
        )

        loop = asyncio.get_event_loop()
        response = await loop.run_in_executor(
            None,
            lambda: self._client.models.generate_content(
                model=model_name,
                contents=full_prompt,
                config=config,
            ),
        )

        return json.loads(response.text)

    def _parse_response(self, text: str) -> tuple[str, str, float, list]:
        """Parse SQL, explanation, and confidence from response."""
        sql_match = re.search(r"```sql\n(.*?)\n```", text, re.DOTALL | re.IGNORECASE)
        if sql_match:
            sql = sql_match.group(1).strip()
        else:
            sql_match = re.search(r"SELECT\s+.*?(?:;|\Z)", text, re.DOTALL | re.IGNORECASE)
            sql = sql_match.group(0).strip() if sql_match else ""

        explanation_match = re.search(
            r"\*\*Explanation[:\*]*\*?\s*(.*?)(?:\*\*Confidence|\*\*Caveats|\Z)",
            text, re.DOTALL | re.IGNORECASE
        )
        explanation = explanation_match.group(1).strip() if explanation_match else ""
        if explanation:
            explanation = re.sub(r"```sql.*?```", "", explanation, flags=re.DOTALL).strip()

        confidence_match = re.search(
            r"\*\*Confidence[:\*]*\*?\s*(\d+(?:\.\d+)?)", text, re.IGNORECASE
        )
        if confidence_match:
            confidence = float(confidence_match.group(1))
            if confidence > 1:
                confidence = confidence / 100
        else:
            confidence = 0.80

        caveats = []
        caveats_match = re.search(
            r"\*\*Caveats[:\*]*\*?\s*(.*?)(?:\Z)", text, re.DOTALL | re.IGNORECASE
        )
        if caveats_match:
            caveat_text = caveats_match.group(1).strip()
            if caveat_text.lower() != "none":
                for line in caveat_text.split("\n"):
                    line = line.strip().lstrip("-*•").strip()
                    if line:
                        caveats.append(line)

        return sql, explanation, confidence, caveats
