"""Tests for the ConceptExtractor orchestrator."""

import pytest

from knowledge_extraction.context.extraction import ConceptExtractor
from knowledge_extraction.context.models import IntentType


class TestConceptExtractorOrchestrator:
    def test_default_construction(self):
        """ConceptExtractor() with no args still works (backward compat)."""
        extractor = ConceptExtractor()
        assert "regex" in extractor._strategies

    def test_default_strategy_is_regex(self):
        extractor = ConceptExtractor()
        assert extractor._default_strategy == "regex"

    def test_custom_default_strategy(self):
        extractor = ConceptExtractor(strategy="embedding")
        assert extractor._default_strategy == "embedding"

    @pytest.mark.asyncio
    async def test_regex_extraction(self):
        extractor = ConceptExtractor()
        result = await extractor.extract("What is our total revenue by region?")
        assert hasattr(result, "concepts")
        assert hasattr(result, "intents")
        assert result.extraction_strategy == "regex"

    @pytest.mark.asyncio
    async def test_fallback_on_unavailable_strategy(self):
        """When requested strategy is unavailable, fall back to regex."""
        extractor = ConceptExtractor()
        result = await extractor.extract(
            "What is our revenue?",
            strategy="embedding",  # Not available (no storage/engine)
        )
        # Should fall back to regex
        assert result.extraction_strategy == "regex"
        assert result.metadata.get("fallback_from") == "embedding"

    @pytest.mark.asyncio
    async def test_fallback_chain_ordering(self):
        extractor = ConceptExtractor()
        chain = extractor._build_fallback_chain("llm_hybrid")
        assert chain == ["llm_hybrid", "embedding", "regex"]

    @pytest.mark.asyncio
    async def test_fallback_chain_from_embedding(self):
        extractor = ConceptExtractor()
        chain = extractor._build_fallback_chain("embedding")
        assert chain == ["embedding", "regex"]

    @pytest.mark.asyncio
    async def test_fallback_chain_regex_only(self):
        extractor = ConceptExtractor()
        chain = extractor._build_fallback_chain("regex")
        assert chain == ["regex"]

    @pytest.mark.asyncio
    async def test_fallback_chain_unknown(self):
        extractor = ConceptExtractor()
        chain = extractor._build_fallback_chain("unknown")
        assert chain == ["unknown", "regex"]

    def test_detect_intents_backward_compat(self):
        extractor = ConceptExtractor()
        intents = extractor.detect_intents("What is the total revenue?")
        assert isinstance(intents, list)
        assert len(intents) > 0

    def test_timeout_values(self):
        extractor = ConceptExtractor()
        assert extractor._get_timeout("regex") == 0.1  # 100ms
        assert extractor._get_timeout("embedding") == 3.0  # 3000ms
        assert extractor._get_timeout("llm_hybrid") == 5.0  # 5000ms
        assert extractor._get_timeout("unknown") == 5.0  # default

    def test_has_meaningful_content(self):
        extractor = ConceptExtractor()
        assert extractor._has_meaningful_content("What is the total revenue by region?")
        assert not extractor._has_meaningful_content("hi")
