"""
LLM Analyzer for the Learning Loop.

Uses an LLM to analyze interaction patterns and extract insights:
- Sequential entity access patterns
- Entity name corrections
- Recurring filter expressions

Discoveries are fed back into the feedback system for confidence adjustment
and pattern creation.

Part of Phase 21.6: Usage-Based Learning Loop.
"""

import json
import logging
import os
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from ..core.storage_adapter import GraphStorageAdapter
from .feedback import FeedbackProcessor

logger = logging.getLogger(__name__)

MAX_INTERACTIONS_PER_CALL = 100


@dataclass
class LLMAnalysisResult:
    """Result of an LLM analysis run."""

    interactions_analyzed: int = 0
    discoveries: List[Dict[str, Any]] = field(default_factory=list)
    feedback_events_created: int = 0
    errors: List[str] = field(default_factory=list)


class LLMAnalyzer:
    """
    Analyzes user interactions using an LLM to extract patterns.

    Supports 3 LLM providers:
    - vertex_ai (default): Google Vertex AI (Gemini models)
    - openai: OpenAI API
    - anthropic: Anthropic API

    Configuration via environment variables:
    - LLM_PROVIDER: Provider name (default: vertex_ai)
    - LLM_MODEL: Model name (default: gemini-2.0-flash)
    - LLM_API_KEY: API key for the provider
    """

    def __init__(
        self,
        storage: GraphStorageAdapter,
        provider: Optional[str] = None,
        model: Optional[str] = None,
        api_key: Optional[str] = None,
    ):
        self._storage = storage
        self._feedback_processor = FeedbackProcessor(storage)
        self._provider = provider or os.environ.get("LLM_PROVIDER", "vertex_ai")
        self._model = model or os.environ.get("LLM_MODEL", "gemini-2.0-flash")
        self._api_key = api_key or os.environ.get("LLM_API_KEY")

    def _validate_config(self) -> None:
        """Validate LLM configuration. Raises ValueError if incomplete."""
        if not self._api_key:
            raise ValueError(
                f"LLM API key not configured. Set LLM_API_KEY environment variable "
                f"or pass api_key to constructor. Provider: {self._provider}"
            )
        if self._provider not in ("vertex_ai", "openai", "anthropic"):
            raise ValueError(
                f"Unsupported LLM provider: {self._provider}. "
                f"Supported: vertex_ai, openai, anthropic"
            )

    def _build_prompt(self, interactions: List[Dict]) -> str:
        """
        Build a structured prompt for the LLM to analyze interactions.

        Args:
            interactions: List of interaction dicts with entity access data

        Returns:
            Prompt string for the LLM
        """
        interactions_text = json.dumps(interactions[:MAX_INTERACTIONS_PER_CALL], indent=2)

        return f"""Analyze the following user interaction data from a knowledge graph platform.
Extract any patterns you find in these categories:

1. **Sequential Patterns**: Entities that are frequently accessed in sequence
   (e.g., users often look at entity A right before entity B)

2. **Entity Corrections**: Cases where users correct entity references
   (e.g., they search for "revenue" but then select "total_revenue" instead)

3. **Recurring Filters**: Filter expressions that users consistently apply
   (e.g., always filtering by "region = 'US'" when querying sales data)

Return your analysis as a JSON array of discovery objects. Each discovery should have:
- "type": one of "sequential_pattern", "entity_correction", "recurring_filter"
- "entities": list of entity IDs involved
- "description": brief explanation of the pattern
- "confidence": estimated confidence (0.0-1.0)
- "details": additional info specific to the pattern type

If no patterns are found, return an empty array: []

Interaction data:
{interactions_text}

Respond ONLY with a valid JSON array. No markdown, no explanation outside the JSON."""

    def _parse_llm_response(self, response_text: str) -> List[Dict]:
        """
        Parse the LLM response into structured discoveries.

        Handles malformed JSON gracefully by returning empty list.

        Args:
            response_text: Raw LLM response text

        Returns:
            List of discovery dicts
        """
        if not response_text:
            return []

        # Strip markdown code fences if present
        text = response_text.strip()
        if text.startswith("```"):
            lines = text.split("\n")
            # Remove first and last lines (code fences)
            lines = [l for l in lines if not l.strip().startswith("```")]
            text = "\n".join(lines)

        try:
            parsed = json.loads(text)
            if isinstance(parsed, list):
                return parsed
            return []
        except (json.JSONDecodeError, TypeError):
            logger.warning(f"Failed to parse LLM response as JSON: {text[:200]}")
            return []

    async def _call_llm(self, prompt: str) -> str:
        """
        Call the configured LLM provider.

        Args:
            prompt: The prompt to send

        Returns:
            Response text from the LLM

        Raises:
            ValueError: If configuration is invalid
            RuntimeError: If the LLM call fails
        """
        self._validate_config()

        if self._provider == "vertex_ai":
            return await self._call_vertex_ai(prompt)
        elif self._provider == "openai":
            return await self._call_openai(prompt)
        elif self._provider == "anthropic":
            return await self._call_anthropic(prompt)
        else:
            raise ValueError(f"Unsupported provider: {self._provider}")

    async def _call_vertex_ai(self, prompt: str) -> str:
        """Call Vertex AI / Gemini."""
        import urllib.request

        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self._model}:generateContent?key={self._api_key}"
        )
        payload = json.dumps({
            "contents": [{"parts": [{"text": prompt}]}]
        }).encode()

        req = urllib.request.Request(
            url, data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read().decode())
            return data["candidates"][0]["content"]["parts"][0]["text"]

    async def _call_openai(self, prompt: str) -> str:
        """Call OpenAI API."""
        import urllib.request

        url = "https://api.openai.com/v1/chat/completions"
        payload = json.dumps({
            "model": self._model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.1,
        }).encode()

        req = urllib.request.Request(
            url, data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self._api_key}",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read().decode())
            return data["choices"][0]["message"]["content"]

    async def _call_anthropic(self, prompt: str) -> str:
        """Call Anthropic API."""
        import urllib.request

        url = "https://api.anthropic.com/v1/messages"
        payload = json.dumps({
            "model": self._model,
            "max_tokens": 4096,
            "messages": [{"role": "user", "content": prompt}],
        }).encode()

        req = urllib.request.Request(
            url, data=payload,
            headers={
                "Content-Type": "application/json",
                "x-api-key": self._api_key,
                "anthropic-version": "2023-06-01",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read().decode())
            return data["content"][0]["text"]

    async def _feed_discoveries_to_feedback(
        self, discoveries: List[Dict]
    ) -> int:
        """
        Convert LLM discoveries to feedback events via FeedbackProcessor.

        Args:
            discoveries: List of discovery dicts from LLM analysis

        Returns:
            Number of feedback events created
        """
        created = 0

        for discovery in discoveries:
            discovery_type = discovery.get("type", "unknown")
            entities = discovery.get("entities", [])
            confidence = discovery.get("confidence", 0.5)

            if not entities:
                continue

            # Map discovery type to feedback signal
            signal_map = {
                "sequential_pattern": "positive",
                "entity_correction": "correction",
                "recurring_filter": "positive",
            }
            signal = signal_map.get(discovery_type, "positive")

            feedback_event = {
                "feedback_type": f"llm_discovery_{discovery_type}",
                "signal": signal,
                "entity_ids": entities,
                "user_id": "llm_analyzer",
                "source_service": "llm_analyzer",
                "session_id": None,
                "context": {
                    "discovery_type": discovery_type,
                    "description": discovery.get("description", ""),
                    "confidence": confidence,
                    "details": discovery.get("details", {}),
                },
            }

            try:
                await self._feedback_processor.record_api_feedback(feedback_event)
                created += 1
            except Exception as e:
                logger.warning(f"Failed to create feedback for discovery: {e}")

        return created

    async def analyze_interactions(
        self, interactions: List[Dict]
    ) -> LLMAnalysisResult:
        """
        Analyze user interactions using an LLM.

        Splits large interaction lists into batches of MAX_INTERACTIONS_PER_CALL,
        sends each batch to the LLM, parses results, and feeds discoveries
        back to the feedback system.

        Args:
            interactions: List of interaction dicts

        Returns:
            LLMAnalysisResult with analysis statistics
        """
        result = LLMAnalysisResult()

        if not interactions:
            return result

        # Split into batches
        batches = []
        for i in range(0, len(interactions), MAX_INTERACTIONS_PER_CALL):
            batches.append(interactions[i:i + MAX_INTERACTIONS_PER_CALL])

        for batch in batches:
            result.interactions_analyzed += len(batch)

            try:
                prompt = self._build_prompt(batch)
                response_text = await self._call_llm(prompt)
                discoveries = self._parse_llm_response(response_text)
                result.discoveries.extend(discoveries)

                # Feed discoveries back
                created = await self._feed_discoveries_to_feedback(discoveries)
                result.feedback_events_created += created

            except ValueError as e:
                error_msg = f"Configuration error: {e}"
                logger.error(error_msg)
                result.errors.append(error_msg)
                break  # Config error applies to all batches
            except Exception as e:
                error_msg = f"LLM analysis error: {e}"
                logger.warning(error_msg)
                result.errors.append(error_msg)

        return result
