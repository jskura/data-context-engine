"""Tests for extraction strategy configuration."""

from knowledge_extraction.context.extraction_strategies.config import (
    EmbeddingExtractionConfig,
    ExtractionConfig,
    LLMHybridConfig,
    VocabularyConfig,
)


class TestExtractionConfig:
    def test_defaults(self):
        config = ExtractionConfig()
        assert config.default_strategy == "regex"
        assert config.enable_fallback is True
        assert config.fallback_on_empty is True
        assert config.regex_timeout_ms == 100
        assert config.embedding_timeout_ms == 3000
        assert config.llm_hybrid_timeout_ms == 5000

    def test_nested_defaults(self):
        config = ExtractionConfig()
        assert isinstance(config.embedding, EmbeddingExtractionConfig)
        assert isinstance(config.llm_hybrid, LLMHybridConfig)
        assert isinstance(config.vocabulary, VocabularyConfig)

    def test_custom_values(self):
        config = ExtractionConfig(
            default_strategy="embedding",
            embedding_timeout_ms=5000,
        )
        assert config.default_strategy == "embedding"
        assert config.embedding_timeout_ms == 5000


class TestEmbeddingConfig:
    def test_defaults(self):
        config = EmbeddingExtractionConfig()
        assert config.min_similarity == 0.5
        assert config.max_matches_per_phrase == 3
        assert config.max_phrases == 15
        assert config.include_bigrams is True
        assert config.phrase_cache_size == 1000
        assert config.use_vector_index is True


class TestLLMHybridConfig:
    def test_defaults(self):
        config = LLMHybridConfig()
        assert config.temperature == 0.1
        assert config.grounding_threshold_strong == 0.7
        assert config.grounding_threshold_weak == 0.4
        assert config.ungrounded_confidence_penalty == 0.4
        assert config.enable_supplemental is True
        assert config.parallel_supplemental is True

    def test_confidence_weights_sum(self):
        config = LLMHybridConfig()
        total = config.llm_confidence_weight + config.embedding_confidence_weight
        assert abs(total - 1.0) < 0.01


class TestVocabularyConfig:
    def test_defaults(self):
        config = VocabularyConfig()
        assert config.token_budget == 2000
        assert config.cache_ttl_seconds == 3600
        assert config.tier3_tables_limit == 50

    def test_weights_sum(self):
        config = VocabularyConfig()
        total = (
            config.usage_weight
            + config.relationship_weight
            + config.recency_weight
            + config.quality_weight
        )
        assert abs(total - 1.0) < 0.01
