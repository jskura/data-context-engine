"""
Tests for LLMAnalyzer.

Tests prompt construction, response parsing, and feedback creation.
All LLM calls are mocked.
"""

import json
import pytest
from unittest.mock import MagicMock, AsyncMock, patch

from knowledge_extraction.learning.llm_analyzer import (
    LLMAnalyzer,
    LLMAnalysisResult,
    MAX_INTERACTIONS_PER_CALL,
)


class TestBuildPrompt:
    """Tests for prompt construction."""

    def test_prompt_includes_interactions(self):
        """Prompt should include the interaction data."""
        storage = MagicMock()
        analyzer = LLMAnalyzer(storage, api_key="test-key")

        interactions = [{"entity_id": "table1", "action": "query"}]
        prompt = analyzer._build_prompt(interactions)

        assert "table1" in prompt
        assert "Sequential Patterns" in prompt

    def test_prompt_limits_to_max_interactions(self):
        """Prompt should limit interactions to MAX_INTERACTIONS_PER_CALL."""
        storage = MagicMock()
        analyzer = LLMAnalyzer(storage, api_key="test-key")

        interactions = [{"id": f"i{i}"} for i in range(200)]
        prompt = analyzer._build_prompt(interactions)

        # Only first 100 should be in prompt
        assert f'"id": "i99"' in prompt
        assert f'"id": "i100"' not in prompt

    def test_prompt_requests_json_response(self):
        """Prompt should ask for JSON response."""
        storage = MagicMock()
        analyzer = LLMAnalyzer(storage, api_key="test-key")

        prompt = analyzer._build_prompt([{"test": True}])
        assert "JSON" in prompt


class TestParseLlmResponse:
    """Tests for response parsing."""

    def test_valid_json_array(self):
        """Should parse valid JSON array."""
        storage = MagicMock()
        analyzer = LLMAnalyzer(storage, api_key="test-key")

        response = json.dumps([
            {"type": "sequential_pattern", "entities": ["a", "b"]},
        ])
        result = analyzer._parse_llm_response(response)

        assert len(result) == 1
        assert result[0]["type"] == "sequential_pattern"

    def test_empty_array(self):
        """Should handle empty array."""
        storage = MagicMock()
        analyzer = LLMAnalyzer(storage, api_key="test-key")

        result = analyzer._parse_llm_response("[]")
        assert result == []

    def test_malformed_json(self):
        """Should return empty list for malformed JSON."""
        storage = MagicMock()
        analyzer = LLMAnalyzer(storage, api_key="test-key")

        result = analyzer._parse_llm_response("not valid json")
        assert result == []

    def test_empty_response(self):
        """Should return empty list for empty response."""
        storage = MagicMock()
        analyzer = LLMAnalyzer(storage, api_key="test-key")

        result = analyzer._parse_llm_response("")
        assert result == []

    def test_strips_markdown_code_fences(self):
        """Should strip markdown code fences from response."""
        storage = MagicMock()
        analyzer = LLMAnalyzer(storage, api_key="test-key")

        response = '```json\n[{"type": "test"}]\n```'
        result = analyzer._parse_llm_response(response)

        assert len(result) == 1

    def test_json_object_returns_empty(self):
        """Should return empty list if response is object (not array)."""
        storage = MagicMock()
        analyzer = LLMAnalyzer(storage, api_key="test-key")

        result = analyzer._parse_llm_response('{"type": "test"}')
        assert result == []


class TestFeedDiscoveriesToFeedback:
    """Tests for converting discoveries to feedback events."""

    @pytest.mark.asyncio
    async def test_creates_feedback_for_discovery(self):
        """Should create feedback event for each discovery with entities."""
        storage = MagicMock()
        # Mock the storage.query for record_api_feedback
        storage.query.return_value = None

        analyzer = LLMAnalyzer(storage, api_key="test-key")

        discoveries = [
            {
                "type": "sequential_pattern",
                "entities": ["table_a", "table_b"],
                "description": "Tables accessed together",
                "confidence": 0.8,
            },
        ]

        created = await analyzer._feed_discoveries_to_feedback(discoveries)
        assert created == 1

    @pytest.mark.asyncio
    async def test_skips_discovery_without_entities(self):
        """Should skip discoveries with no entities."""
        storage = MagicMock()
        analyzer = LLMAnalyzer(storage, api_key="test-key")

        discoveries = [
            {"type": "test", "entities": [], "description": "empty"},
        ]

        created = await analyzer._feed_discoveries_to_feedback(discoveries)
        assert created == 0


class TestAnalyzeInteractions:
    """Tests for the main analysis method."""

    @pytest.mark.asyncio
    async def test_missing_config_raises_error(self):
        """Should raise ValueError when API key not configured."""
        storage = MagicMock()
        analyzer = LLMAnalyzer(storage, provider="openai", api_key=None)

        # Clear env var
        with patch.dict("os.environ", {}, clear=True):
            analyzer._api_key = None
            result = await analyzer.analyze_interactions([{"test": True}])

        assert len(result.errors) > 0
        assert "API key" in result.errors[0]

    @pytest.mark.asyncio
    async def test_batch_splitting_at_100(self):
        """Should split interactions into batches of 100."""
        storage = MagicMock()
        storage.query.return_value = None
        analyzer = LLMAnalyzer(storage, api_key="test-key")

        interactions = [{"id": i} for i in range(250)]

        call_count = 0
        original_call = analyzer._call_llm

        async def mock_call_llm(prompt):
            nonlocal call_count
            call_count += 1
            return "[]"

        analyzer._call_llm = mock_call_llm

        result = await analyzer.analyze_interactions(interactions)

        assert call_count == 3  # ceil(250/100) = 3 batches
        assert result.interactions_analyzed == 250

    @pytest.mark.asyncio
    async def test_empty_interactions(self):
        """Should handle empty interactions list."""
        storage = MagicMock()
        analyzer = LLMAnalyzer(storage, api_key="test-key")

        result = await analyzer.analyze_interactions([])

        assert result.interactions_analyzed == 0
        assert result.discoveries == []
