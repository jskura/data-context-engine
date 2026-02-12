"""Configuration for multi-strategy concept extraction."""

from dataclasses import dataclass, field


@dataclass
class EmbeddingExtractionConfig:
    """Configuration for embedding-based extraction."""
    min_similarity: float = 0.5
    max_matches_per_phrase: int = 3
    max_phrases: int = 15
    include_bigrams: bool = True
    include_full_question: bool = True
    phrase_cache_size: int = 1000
    use_vector_index: bool = True


@dataclass
class LLMHybridConfig:
    """Configuration for LLM+Embedding hybrid extraction."""
    # LLM settings
    model: str = "gemini-2.5-flash"
    temperature: float = 0.1
    max_output_tokens: int = 1024

    # Grounding settings
    grounding_threshold_strong: float = 0.7
    grounding_threshold_weak: float = 0.4
    ungrounded_confidence_penalty: float = 0.4

    # Confidence fusion weights
    llm_confidence_weight: float = 0.6
    embedding_confidence_weight: float = 0.4

    # Supplemental embedding
    enable_supplemental: bool = True
    supplemental_min_similarity: float = 0.5
    parallel_supplemental: bool = True


@dataclass
class VocabularyConfig:
    """Configuration for graph vocabulary management."""
    token_budget: int = 2000
    cache_ttl_seconds: int = 3600
    cache_max_entries: int = 10

    # Popularity scoring weights
    usage_weight: float = 0.35
    relationship_weight: float = 0.30
    recency_weight: float = 0.20
    quality_weight: float = 0.15

    # Role boosting
    role_boost_factor: float = 0.3

    # Tier limits
    tier1_glossary_limit: int = 0   # 0 = unlimited
    tier2_metrics_limit: int = 0
    tier3_tables_limit: int = 50
    tier4_dimensions_limit: int = 30
    tier5_columns_limit: int = 20


@dataclass
class ExtractionConfig:
    """Top-level configuration for multi-strategy extraction."""
    default_strategy: str = "regex"
    embedding: EmbeddingExtractionConfig = field(default_factory=EmbeddingExtractionConfig)
    llm_hybrid: LLMHybridConfig = field(default_factory=LLMHybridConfig)
    vocabulary: VocabularyConfig = field(default_factory=VocabularyConfig)

    # Fallback settings
    enable_fallback: bool = True
    fallback_on_empty: bool = True

    # Timeout per strategy (ms)
    regex_timeout_ms: int = 100
    embedding_timeout_ms: int = 3000
    llm_hybrid_timeout_ms: int = 5000
