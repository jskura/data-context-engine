"""Tests for extraction strategy base classes."""

import pytest

from knowledge_extraction.context.extraction_strategies.base import (
    ExtractionResult,
    ExtractionStrategy,
)
from knowledge_extraction.context.models import BusinessConcept, ConceptType, IntentType


class TestExtractionResult:
    def test_to_dict_basic(self):
        result = ExtractionResult(
            concepts=[
                BusinessConcept(
                    concept="revenue",
                    original_text="revenue",
                    position=0,
                    type=ConceptType.METRIC,
                )
            ],
            intents=[IntentType.AGGREGATE],
            extraction_strategy="regex",
            extraction_time_ms=5.2,
        )
        d = result.to_dict()
        assert d["extraction_strategy"] == "regex"
        assert d["extraction_time_ms"] == 5.2
        assert d["concepts_count"] == 1
        assert d["intents"] == ["aggregate"]
        assert d["metadata"] == {}

    def test_to_dict_with_metadata(self):
        result = ExtractionResult(
            concepts=[],
            intents=[IntentType.LOOKUP],
            extraction_strategy="embedding",
            extraction_time_ms=120.5,
            metadata={"cache_hit_rate": 0.45, "phrases_extracted": 8},
        )
        d = result.to_dict()
        assert d["metadata"]["cache_hit_rate"] == 0.45
        assert d["concepts_count"] == 0

    def test_to_dict_empty(self):
        result = ExtractionResult(
            concepts=[],
            intents=[],
            extraction_strategy="none",
            extraction_time_ms=0.0,
        )
        d = result.to_dict()
        assert d["concepts_count"] == 0
        assert d["intents"] == []

    def test_strategy_is_abstract(self):
        with pytest.raises(TypeError):
            ExtractionStrategy()


class TestExtractionStrategyInterface:
    def test_subclass_must_implement_extract(self):
        class IncompleteStrategy(ExtractionStrategy):
            strategy_name = "incomplete"

        with pytest.raises(TypeError):
            IncompleteStrategy()

    def test_valid_subclass(self):
        class ValidStrategy(ExtractionStrategy):
            strategy_name = "valid"

            async def extract(self, question, graph_vocabulary=None, user_context=None):
                return ExtractionResult(
                    concepts=[],
                    intents=[IntentType.LOOKUP],
                    extraction_strategy="valid",
                    extraction_time_ms=0.0,
                )

        strategy = ValidStrategy()
        assert strategy.strategy_name == "valid"
