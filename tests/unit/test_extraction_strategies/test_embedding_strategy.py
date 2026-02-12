"""Tests for embedding extraction strategy components (no external deps)."""

from knowledge_extraction.context.extraction_strategies.embedding_strategy import (
    PhraseEmbeddingCache,
    ENTITY_TYPE_TO_CONCEPT,
    ENTITY_TYPE_CONFIDENCE,
)
from knowledge_extraction.context.models import ConceptType


class TestPhraseEmbeddingCache:
    def test_put_and_get(self):
        cache = PhraseEmbeddingCache(maxsize=10)
        cache.put("revenue", [0.1, 0.2, 0.3])
        result = cache.get("revenue")
        assert result == [0.1, 0.2, 0.3]

    def test_case_insensitive(self):
        cache = PhraseEmbeddingCache(maxsize=10)
        cache.put("Revenue", [0.1, 0.2])
        result = cache.get("revenue")
        assert result == [0.1, 0.2]

    def test_miss_returns_none(self):
        cache = PhraseEmbeddingCache(maxsize=10)
        assert cache.get("nonexistent") is None

    def test_hit_rate(self):
        cache = PhraseEmbeddingCache(maxsize=10)
        cache.put("a", [1.0])
        cache.get("a")  # hit
        cache.get("b")  # miss
        assert cache.hit_rate == 0.5

    def test_hit_rate_empty(self):
        cache = PhraseEmbeddingCache(maxsize=10)
        assert cache.hit_rate == 0.0

    def test_eviction(self):
        cache = PhraseEmbeddingCache(maxsize=2)
        cache.put("a", [1.0])
        cache.put("b", [2.0])
        cache.put("c", [3.0])  # Should evict "a"
        assert cache.get("a") is None
        assert cache.get("b") is not None
        assert cache.get("c") is not None

    def test_lru_ordering(self):
        cache = PhraseEmbeddingCache(maxsize=2)
        cache.put("a", [1.0])
        cache.put("b", [2.0])
        cache.get("a")  # Access "a", making "b" least recently used
        cache.put("c", [3.0])  # Should evict "b"
        assert cache.get("a") is not None
        assert cache.get("b") is None
        assert cache.get("c") is not None


class TestEntityTypeMappings:
    def test_glossary_term_maps_to_metric(self):
        assert ENTITY_TYPE_TO_CONCEPT["glossary_term"] == ConceptType.METRIC

    def test_table_maps_to_entity(self):
        assert ENTITY_TYPE_TO_CONCEPT["table"] == ConceptType.ENTITY

    def test_column_maps_to_dimension(self):
        assert ENTITY_TYPE_TO_CONCEPT["column"] == ConceptType.DIMENSION

    def test_all_types_have_confidence(self):
        for entity_type in ENTITY_TYPE_TO_CONCEPT:
            assert entity_type in ENTITY_TYPE_CONFIDENCE

    def test_confidence_range(self):
        for entity_type, conf in ENTITY_TYPE_CONFIDENCE.items():
            assert 0.0 <= conf <= 1.0, f"{entity_type} confidence {conf} out of range"
