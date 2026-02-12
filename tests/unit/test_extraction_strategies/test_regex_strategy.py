"""Tests for regex extraction strategy."""

import pytest

from knowledge_extraction.context.extraction_strategies.regex_strategy import (
    RegexExtractionStrategy,
)
from knowledge_extraction.context.models import ConceptType, IntentType


class TestRegexExtractionStrategy:
    def setup_method(self):
        self.strategy = RegexExtractionStrategy()

    @pytest.mark.asyncio
    async def test_strategy_name(self):
        assert self.strategy.strategy_name == "regex"

    @pytest.mark.asyncio
    async def test_basic_extraction(self):
        result = await self.strategy.extract("What is our total revenue by region?")
        assert result.extraction_strategy == "regex"
        assert result.extraction_time_ms > 0
        assert len(result.concepts) > 0

        # Check extraction_source tagged
        for c in result.concepts:
            assert c.extraction_source == "regex"

    @pytest.mark.asyncio
    async def test_metric_extraction(self):
        result = await self.strategy.extract("Show total revenue")
        concept_names = [c.concept for c in result.concepts]
        assert any("revenue" in name for name in concept_names)

    @pytest.mark.asyncio
    async def test_intent_detection(self):
        result = await self.strategy.extract("What is the total revenue by region?")
        intent_values = [i.value for i in result.intents]
        assert "aggregate" in intent_values or "group" in intent_values

    @pytest.mark.asyncio
    async def test_empty_question(self):
        result = await self.strategy.extract("")
        assert result.concepts == []

    @pytest.mark.asyncio
    async def test_abbreviation_expansion(self):
        result = await self.strategy.extract("What is our ARR?")
        concepts = result.concepts
        arr_concepts = [c for c in concepts if "annual recurring revenue" in c.concept or "arr" in c.concept.lower()]
        assert len(arr_concepts) > 0

    @pytest.mark.asyncio
    async def test_temporal_extraction(self):
        result = await self.strategy.extract("Show revenue this quarter")
        temporal = [c for c in result.concepts if c.type == ConceptType.TEMPORAL]
        assert len(temporal) > 0

    @pytest.mark.asyncio
    async def test_vocabulary_ignored(self):
        """Regex strategy ignores graph_vocabulary parameter."""
        result = await self.strategy.extract(
            "What is our revenue?",
            graph_vocabulary="should be ignored",
        )
        assert result.extraction_strategy == "regex"
