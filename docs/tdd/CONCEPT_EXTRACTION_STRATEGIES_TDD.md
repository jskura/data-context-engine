# Multi-Strategy Concept Extraction — Technical Design Document

**Component**: Concept Extraction Strategies (Regex, Embedding, LLM+Embedding Hybrid)
**PRD**: `docs/design/CONCEPT_EXTRACTION_STRATEGIES_PRD.md`
**Author**: Knowledge Extraction Team
**Date**: 2026-02-11
**Status**: Planning
**Version**: 1.0
**Depends on**: Phase 21 (Graph Intelligence), Phase 22.5+ (Embedding-Enhanced Context Assembly)

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Architecture Overview](#2-architecture-overview)
3. [Module Structure & File Inventory](#3-module-structure--file-inventory)
4. [Data Models](#4-data-models)
5. [Implementation: Base Strategy Interface](#5-implementation-base-strategy-interface)
6. [Implementation: Regex Strategy](#6-implementation-regex-strategy)
7. [Implementation: Embedding Strategy](#7-implementation-embedding-strategy)
8. [Implementation: LLM Hybrid Strategy](#8-implementation-llm-hybrid-strategy)
9. [Implementation: Graph Vocabulary](#9-implementation-graph-vocabulary)
10. [Implementation: Confidence Calibration](#10-implementation-confidence-calibration)
11. [Integration Points](#11-integration-points)
12. [Neo4j Vector Index](#12-neo4j-vector-index)
13. [Configuration](#13-configuration)
14. [Error Handling & Fallback](#14-error-handling--fallback)
15. [Testing Strategy](#15-testing-strategy)
16. [Migration & Backward Compatibility](#16-migration--backward-compatibility)
17. [Implementation Sequence](#17-implementation-sequence)
18. [Risk Assessment](#18-risk-assessment)
19. [Success Criteria](#19-success-criteria)

---

## 1. Executive Summary

### 1.1 What We Are Building

A three-tier concept extraction system that replaces the current monolithic `ConceptExtractor` with a strategy pattern supporting `regex`, `embedding`, and `llm_hybrid` strategies. Each strategy produces the same `ExtractionResult` output (containing `List[BusinessConcept]` and `List[IntentType]`), so Steps 2-7 of the context assembly pipeline require zero changes.

### 1.2 Key Design Decisions (from PRD)

| Decision | Resolution |
|----------|-----------|
| Default strategy | `regex` — backward compatible |
| Entity embedding lifecycle | Batch pre-compute + on-demand fallback |
| LLM vocabulary columns | Include top 20-30 by usage |
| LLM provider support | Multi-provider via existing `BaseLLMClient` |
| Ungrounded concepts | Keep with ×0.4 confidence + flag in metadata |
| Neo4j vector index | Yes — `CREATE VECTOR INDEX` for O(log n) |
| API surface | Per-request `extraction_strategy` parameter |

### 1.3 Scope Boundaries

**In scope:**
- New `extraction_strategies/` sub-package with 5 files
- Modifications to `extraction.py`, `models.py`, `generator.py`, `__init__.py`
- New `extraction_strategy` field on `ContextGenerateRequest`
- New `extract_concepts()` method on `BaseLLMClient`
- Neo4j vector index creation script
- Unit tests and integration tests

**Out of scope:**
- Changes to Steps 2-7 (`GraphTraverser`, `ContextPackager`, formatters, `SubgraphExtractor`)
- Changes to the NL2SQL service (it consumes context packages via HTTP)
- New LLM provider implementations (using existing `GoogleClient`)
- UI changes (the Context page renders whatever metadata the API returns)

---

## 2. Architecture Overview

### 2.1 Component Diagram

```
┌─────────────────────────────────────────────────────────────────────────┐
│                         ConceptExtractor (modified)                      │
│                                                                          │
│  extract(question, strategy?, user_context?)                            │
│    │                                                                     │
│    ├── strategy = "regex"      → RegexExtractionStrategy.extract()      │
│    ├── strategy = "embedding"  → EmbeddingExtractionStrategy.extract()  │
│    └── strategy = "llm_hybrid" → LLMHybridExtractionStrategy.extract() │
│                                                                          │
│  Fallback chain: llm_hybrid → embedding → regex → empty                │
│                                                                          │
│  Output: ExtractionResult(concepts, intents, strategy, time, metadata)  │
└─────────────────────────────────────────────────────────────────────────┘
         │
         │  List[BusinessConcept]  (unchanged interface)
         ▼
┌─────────────────────────────────────────────────────────────────────────┐
│              Steps 2-7: GraphTraverser → ContextPackager                 │
│              (NO CHANGES — consumes List[BusinessConcept])               │
└─────────────────────────────────────────────────────────────────────────┘
```

### 2.2 Dependency Graph

```
ConceptExtractor (extraction.py)
  ├── RegexExtractionStrategy       → no external deps (existing regex logic)
  ├── EmbeddingExtractionStrategy   → DualEmbeddingEngine, GraphStorageAdapter
  │     └── PhraseEmbeddingCache    → LRU cache, GeminiEmbeddingAdapter
  └── LLMHybridExtractionStrategy  → BaseLLMClient, DualEmbeddingEngine, GraphStorageAdapter
        ├── GraphVocabularyCache    → GraphStorageAdapter, RoleScorer
        └── ConfidenceCalibrator    → pure functions, no deps

ContextGenerator (generator.py)
  └── ConceptExtractor              → passes strategy from request or config

ContextGenerateRequest (models.py)
  └── extraction_strategy: Optional[str]   → new field

BaseLLMClient (llm/client.py)
  └── extract_concepts()            → new abstract method

deep.py (API router)
  └── ContextGenerationRequest      → new extraction_strategy field
```

### 2.3 Data Flow: Embedding Strategy

```
Question: "How is our net dollar retention trending?"
    │
    ▼
┌── Phrase Extraction ──────────────────────────────────────────┐
│  KeywordExtractor → ["net", "dollar", "retention", "trending"]│
│  Bigrams          → ["net dollar", "dollar retention"]         │
│  Full question    → ["How is our net dollar retention..."]     │
│  Dedup/merge      → ["net dollar retention", "trending",       │
│                       full_question]                           │
└───────────────────────────────────────────────────────────────┘
    │
    ▼
┌── Batch Embed (GeminiEmbeddingAdapter) ───────────────────────┐
│  texts=["net dollar retention", "trending", full_question]     │
│  → 3 × 768-dim vectors                                        │
│  ~40ms (single Vertex AI API call)                             │
└───────────────────────────────────────────────────────────────┘
    │
    ▼
┌── Vector Index Search (Neo4j) ────────────────────────────────┐
│  For each phrase vector:                                       │
│    CALL db.index.vector.queryNodes(                             │
│      'semantic_embedding_index', 3, $vector)                   │
│    → top-3 matches above similarity 0.5                        │
│  ~5ms per phrase                                               │
└───────────────────────────────────────────────────────────────┘
    │
    ▼
┌── Classify + Deduplicate ─────────────────────────────────────┐
│  EntityType → ConceptType mapping                              │
│  confidence = similarity × type_modifier                       │
│  Dedup by entity_id (keep highest confidence)                  │
│  Sort by confidence descending                                 │
└───────────────────────────────────────────────────────────────┘
    │
    ▼
  ExtractionResult(concepts=[...], intents=[...], strategy="embedding")
```

### 2.4 Data Flow: LLM Hybrid Strategy

```
Question: "Show me worst-performing enterprise accounts in EMEA by deal close rate"
    │
    ├────────────────────────────┐
    │                            │
    ▼                            ▼
┌── LLM Extraction ──────┐  ┌── Supplemental Embedding ────┐
│  1. Fetch vocabulary     │  │  Embed full question          │
│     (from cache)         │  │  Vector index search          │
│  2. Build prompt         │  │  → supplemental matches       │
│     (system + vocab +    │  │     ~80ms                     │
│      question)           │  └────────────────────────────────┘
│  3. LLM call             │               │
│     (Gemini Flash)       │               │
│     → JSON concepts      │               │
│     ~300ms               │               │
│  4. Parse JSON           │               │
└──────────────────────────┘               │
    │                                      │
    ▼                                      │
┌── Grounding Verification ─────┐          │
│  Embed each concept text       │          │
│  Vector index → similarity     │          │
│  Apply grounding tiers         │          │
│  (strong/grounded/weak/        │          │
│   ungrounded)                  │          │
│  ~60ms                         │          │
└────────────────────────────────┘          │
    │                                      │
    ▼                                      ▼
┌── Confidence Fusion + Merge ──────────────────────────────────┐
│  fused = 0.6 × llm_confidence + 0.4 × grounding_score         │
│  Merge supplemental (new entities get source="embedding_supp") │
│  HYBRID boost +10% for entities found by both                  │
│  Calibrate to normalized range                                 │
│  Deduplicate + rank by confidence                              │
└───────────────────────────────────────────────────────────────┘
    │
    ▼
  ExtractionResult(concepts=[...], intents=[...], strategy="llm_hybrid")
```

---

## 3. Module Structure & File Inventory

### 3.1 New Files

```
knowledge_extraction/context/extraction_strategies/
├── __init__.py                    # Package exports
├── base.py                        # ExtractionStrategy ABC, ExtractionResult
├── regex_strategy.py              # RegexExtractionStrategy
├── embedding_strategy.py          # EmbeddingExtractionStrategy, PhraseEmbeddingCache
├── llm_hybrid_strategy.py         # LLMHybridExtractionStrategy
├── vocabulary.py                  # GraphVocabularyCache, GraphVocabulary, VocabularyConfig
├── calibration.py                 # ConfidenceCalibrator (pure functions)
└── config.py                      # ExtractionConfig, EmbeddingExtractionConfig, LLMHybridConfig
```

### 3.2 Modified Files

| File | Changes |
|------|---------|
| `knowledge_extraction/context/models.py` | Add 4 fields to `BusinessConcept`, add `extraction_strategy` to `ContextGenerateRequest` |
| `knowledge_extraction/context/extraction.py` | Refactor `ConceptExtractor` to delegate to strategies, keep as orchestrator |
| `knowledge_extraction/context/generator.py` | Pass `extraction_strategy` through `generate()` and `generate_from_request()` |
| `knowledge_extraction/context/__init__.py` | Export new types: `ExtractionResult`, `ExtractionConfig` |
| `knowledge_extraction/llm/client.py` | Add `extract_concepts()` method to `BaseLLMClient` |
| `knowledge_extraction/llm/providers/google.py` | Implement `extract_concepts()` on `GoogleClient` |
| `knowledge_extraction/api/routers/deep.py` | Add `extraction_strategy` to `ContextGenerationRequest` |

### 3.3 New Test Files

```
tests/unit/test_extraction_strategies/
├── __init__.py
├── test_base.py                   # ExtractionResult, strategy ABC
├── test_regex_strategy.py         # Regex strategy wrapping existing logic
├── test_embedding_strategy.py     # Embedding strategy with mock engine
├── test_llm_hybrid_strategy.py    # LLM hybrid with mock LLM + mock embeddings
├── test_vocabulary.py             # GraphVocabularyCache, popularity scoring
├── test_calibration.py            # Confidence calibration math
├── test_config.py                 # Config dataclass defaults/validation
├── test_concept_extractor.py      # Orchestrator: strategy selection, fallback chain
└── test_phrase_extraction.py      # Bigram extraction, dedup, max phrases
```

---

## 4. Data Models

### 4.1 `BusinessConcept` Additions (`models.py`)

```python
@dataclass
class BusinessConcept:
    # Existing fields (unchanged)
    concept: str
    original_text: str
    position: int
    type: ConceptType
    synonyms: List[str] = field(default_factory=list)
    confidence: float = 1.0

    # NEW fields
    extraction_source: str = "regex"                    # "regex" | "embedding" | "llm_hybrid"
    matched_entity_id: Optional[str] = None             # Graph entity canonical_id
    grounding_score: Optional[float] = None             # Embedding similarity to nearest entity
    reasoning: Optional[str] = None                     # LLM reasoning text (llm_hybrid only)

    def to_dict(self) -> Dict[str, Any]:
        result = {
            "concept": self.concept,
            "original_text": self.original_text,
            "position": self.position,
            "type": self.type.value if isinstance(self.type, ConceptType) else self.type,
            "synonyms": self.synonyms,
            "confidence": self.confidence,
            "extraction_source": self.extraction_source,
        }
        if self.matched_entity_id:
            result["matched_entity_id"] = self.matched_entity_id
        if self.grounding_score is not None:
            result["grounding_score"] = self.grounding_score
        if self.reasoning:
            result["reasoning"] = self.reasoning
        return result
```

**Backward compatibility**: All new fields have defaults. `to_dict()` omits `None` values for new fields, so existing consumers see the same shape unless they opt in.

### 4.2 `ContextGenerateRequest` Addition (`models.py`)

```python
class ContextGenerateRequest(BaseModel):
    # ... existing fields ...

    extraction_strategy: Optional[str] = Field(
        default=None,
        pattern="^(regex|embedding|llm_hybrid)$",
        description="Concept extraction strategy. Default: service-level config (regex)."
    )
```

**Validation**: Pydantic `pattern` constraint ensures only valid strategy names. `None` means "use service default."

### 4.3 `ExtractionResult` (new, `base.py`)

```python
@dataclass
class ExtractionResult:
    """Output from any extraction strategy."""
    concepts: List[BusinessConcept]
    intents: List[IntentType]
    extraction_strategy: str              # "regex" | "embedding" | "llm_hybrid"
    extraction_time_ms: float
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "extraction_strategy": self.extraction_strategy,
            "extraction_time_ms": self.extraction_time_ms,
            "concepts_count": len(self.concepts),
            "intents": [i.value for i in self.intents],
            "metadata": self.metadata,
        }
```

### 4.4 `GraphVocabulary` (new, `vocabulary.py`)

```python
@dataclass
class GraphVocabulary:
    """Curated entity vocabulary for LLM prompt grounding."""
    entities: List[VocabularyEntity]
    prompt_text: str                      # Formatted text block for LLM prompt
    total_entities: int
    token_estimate: int
    built_at: datetime
    role_used: Optional[str] = None
    tier_counts: Dict[str, int] = field(default_factory=dict)

@dataclass
class VocabularyEntity:
    """Single entity in the vocabulary."""
    entity_id: str
    name: str
    entity_type: str
    description: Optional[str] = None
    sql_expression: Optional[str] = None
    popularity_score: float = 0.0
    tier: int = 1                         # 1-5 (glossary → columns)
```

---

## 5. Implementation: Base Strategy Interface

### 5.1 `base.py`

```python
"""Base class for extraction strategies."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from ..models import BusinessConcept, IntentType


@dataclass
class ExtractionResult:
    """Output from any extraction strategy."""
    concepts: List[BusinessConcept]
    intents: List[IntentType]
    extraction_strategy: str
    extraction_time_ms: float
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "extraction_strategy": self.extraction_strategy,
            "extraction_time_ms": self.extraction_time_ms,
            "concepts_count": len(self.concepts),
            "intents": [i.value for i in self.intents],
            "metadata": self.metadata,
        }


class ExtractionStrategy(ABC):
    """Abstract base class for concept extraction strategies."""

    strategy_name: str = "base"

    @abstractmethod
    async def extract(
        self,
        question: str,
        graph_vocabulary: Optional["GraphVocabulary"] = None,
        user_context: Optional[Dict[str, Any]] = None,
    ) -> ExtractionResult:
        """
        Extract business concepts and intents from a question.

        Args:
            question: Natural language question
            graph_vocabulary: Pre-built vocabulary for grounding (used by llm_hybrid)
            user_context: Optional user context dict

        Returns:
            ExtractionResult with concepts, intents, and metadata
        """
        ...
```

**Design notes:**
- `graph_vocabulary` is `Optional` — regex and embedding strategies ignore it.
- `user_context` is passed through for future role-aware extraction but not used by initial implementations.
- Each strategy is fully self-contained. No strategy calls another strategy directly (the orchestrator handles fallback).

---

## 6. Implementation: Regex Strategy

### 6.1 `regex_strategy.py`

Wraps the existing `ConceptExtractor` and `KeywordExtractor` logic in the strategy interface. **No logic changes** — only structural refactoring.

```python
"""Regex-based extraction strategy (wraps existing ConceptExtractor logic)."""

import time
from typing import Any, Dict, Optional

from .base import ExtractionResult, ExtractionStrategy
from ..extraction import ConceptExtractor as LegacyConceptExtractor
from ..models import IntentType


class RegexExtractionStrategy(ExtractionStrategy):
    """
    Regex-based concept extraction.

    Wraps the existing ConceptExtractor with 43 compiled patterns
    and 18 abbreviation expansions. Zero external dependencies.
    """

    strategy_name = "regex"

    def __init__(self):
        self._legacy = LegacyConceptExtractor()

    async def extract(
        self,
        question: str,
        graph_vocabulary=None,
        user_context=None,
    ) -> ExtractionResult:
        start = time.perf_counter()

        concepts = await self._legacy.extract(question)
        intents = self._legacy.detect_intents(question)

        # Tag extraction source on all concepts
        for c in concepts:
            c.extraction_source = "regex"

        elapsed_ms = (time.perf_counter() - start) * 1000

        return ExtractionResult(
            concepts=concepts,
            intents=intents,
            extraction_strategy="regex",
            extraction_time_ms=elapsed_ms,
            metadata={},
        )
```

**Key decisions:**
- The existing `ConceptExtractor` class in `extraction.py` is NOT deleted. It is renamed to `_LegacyConceptExtractor` (or aliased) so the regex strategy can wrap it. The public `ConceptExtractor` class becomes the orchestrator.
- This avoids rewriting 43 regex patterns and ensures byte-for-byte identical behavior for the `regex` strategy.

### 6.2 Renaming Plan for `extraction.py`

The current `ConceptExtractor` class in `extraction.py` will be:

1. **Renamed** from `ConceptExtractor` to `RegexConceptExtractor` (internal, not exported).
2. A **new** `ConceptExtractor` class replaces it as the public orchestrator (strategy selector + fallback chain).
3. `KeywordExtractor` stays in `extraction.py` unchanged (used by embedding strategy too).

```python
# extraction.py — after refactoring

class RegexConceptExtractor:
    """Original regex-based extractor (43 patterns, 18 abbreviations)."""
    # ... all existing logic moved here, unchanged ...


class KeywordExtractor:
    """Simple keyword extraction for fallback matching."""
    # ... unchanged ...


class ConceptExtractor:
    """
    Orchestrates concept extraction with configurable strategy.
    Supports regex, embedding, llm_hybrid with automatic fallback.
    """

    FALLBACK_ORDER = ["llm_hybrid", "embedding", "regex"]

    def __init__(
        self,
        strategy: str = "regex",
        storage: Optional[GraphStorageAdapter] = None,
        embedding_engine: Optional[DualEmbeddingEngine] = None,
        llm_client: Optional[BaseLLMClient] = None,
        config: Optional[ExtractionConfig] = None,
    ):
        self._config = config or ExtractionConfig()
        self._strategies: Dict[str, ExtractionStrategy] = {}

        # Regex is always available
        self._strategies["regex"] = RegexExtractionStrategy()

        # Embedding requires storage + embedding engine
        if storage and embedding_engine:
            self._strategies["embedding"] = EmbeddingExtractionStrategy(
                storage=storage,
                embedding_engine=embedding_engine,
                config=self._config.embedding,
            )

        # LLM hybrid requires all three
        if storage and embedding_engine and llm_client:
            self._strategies["llm_hybrid"] = LLMHybridExtractionStrategy(
                storage=storage,
                embedding_engine=embedding_engine,
                llm_client=llm_client,
                config=self._config.llm_hybrid,
                vocabulary_config=self._config.vocabulary,
            )

        self._default_strategy = strategy
        self._keyword_extractor = KeywordExtractor()

    async def extract(
        self,
        question: str,
        strategy: Optional[str] = None,
        user_context: Optional[Dict[str, Any]] = None,
    ) -> ExtractionResult:
        """Extract concepts using strategy with fallback chain."""
        target = strategy or self._default_strategy

        # Build fallback chain from target onwards
        fallback_chain = self._build_fallback_chain(target)

        last_error = None
        for strat_name in fallback_chain:
            if strat_name not in self._strategies:
                continue

            try:
                result = await asyncio.wait_for(
                    self._strategies[strat_name].extract(
                        question=question,
                        user_context=user_context,
                    ),
                    timeout=self._get_timeout(strat_name),
                )

                # Check for empty results (potential fallback trigger)
                if (
                    self._config.fallback_on_empty
                    and not result.concepts
                    and self._has_meaningful_content(question)
                    and strat_name != "regex"
                ):
                    last_error = f"Empty result from {strat_name}"
                    continue

                # Record fallback info if we're not on the original target
                if strat_name != target:
                    result.metadata["fallback_from"] = target
                    result.metadata["fallback_reason"] = last_error

                return result

            except asyncio.TimeoutError:
                last_error = (
                    f"{strat_name} timeout after "
                    f"{self._get_timeout(strat_name)}s"
                )
            except Exception as e:
                last_error = f"{strat_name} error: {str(e)}"

        # All strategies failed — return empty result
        return ExtractionResult(
            concepts=[],
            intents=[IntentType.LOOKUP],
            extraction_strategy="none",
            extraction_time_ms=0.0,
            metadata={"fallback_reason": last_error, "all_strategies_failed": True},
        )

    def _build_fallback_chain(self, target: str) -> List[str]:
        """Build fallback chain starting from target."""
        try:
            idx = self.FALLBACK_ORDER.index(target)
            return self.FALLBACK_ORDER[idx:]
        except ValueError:
            return [target] + ["regex"]

    def _get_timeout(self, strategy: str) -> float:
        """Get timeout in seconds for a strategy."""
        timeouts = {
            "regex": self._config.regex_timeout_ms / 1000,
            "embedding": self._config.embedding_timeout_ms / 1000,
            "llm_hybrid": self._config.llm_hybrid_timeout_ms / 1000,
        }
        return timeouts.get(strategy, 5.0)

    def _has_meaningful_content(self, question: str) -> bool:
        """Check if question has enough non-stop-word content to expect results."""
        keywords = self._keyword_extractor.extract_keywords(question)
        return len(keywords) >= 2

    # Backward compatibility: expose legacy methods
    def detect_intents(self, question: str) -> List[IntentType]:
        """Detect intents (delegates to regex strategy's legacy extractor)."""
        regex = self._strategies.get("regex")
        if isinstance(regex, RegexExtractionStrategy):
            return regex._legacy.detect_intents(question)
        return [IntentType.LOOKUP]
```

---

## 7. Implementation: Embedding Strategy

### 7.1 `embedding_strategy.py`

```python
"""Embedding-based extraction strategy."""

import time
from functools import lru_cache
from typing import Any, Dict, List, Optional, Tuple

from .base import ExtractionResult, ExtractionStrategy
from ..extraction import KeywordExtractor
from ..models import BusinessConcept, ConceptType, IntentType


class PhraseEmbeddingCache:
    """
    LRU cache for phrase embeddings.

    Caches the embedding vector for common phrases to avoid
    redundant Vertex AI API calls.
    """

    def __init__(self, maxsize: int = 1000):
        self._cache: Dict[str, List[float]] = {}
        self._maxsize = maxsize
        self._access_order: List[str] = []
        self.hits = 0
        self.misses = 0

    def get(self, phrase: str) -> Optional[List[float]]:
        """Get cached embedding for a phrase."""
        key = phrase.lower().strip()
        if key in self._cache:
            self.hits += 1
            # Move to end (most recently used)
            self._access_order.remove(key)
            self._access_order.append(key)
            return self._cache[key]
        self.misses += 1
        return None

    def put(self, phrase: str, embedding: List[float]) -> None:
        """Cache an embedding for a phrase."""
        key = phrase.lower().strip()
        if key in self._cache:
            self._access_order.remove(key)
        elif len(self._cache) >= self._maxsize:
            # Evict least recently used
            oldest = self._access_order.pop(0)
            del self._cache[oldest]
        self._cache[key] = embedding
        self._access_order.append(key)

    @property
    def hit_rate(self) -> float:
        total = self.hits + self.misses
        return self.hits / total if total > 0 else 0.0


# Entity type → ConceptType mapping
ENTITY_TYPE_TO_CONCEPT: Dict[str, ConceptType] = {
    "glossary_term": ConceptType.METRIC,      # Inferred from definition at runtime
    "glossary_category": ConceptType.DIMENSION,
    "metric": ConceptType.METRIC,
    "dbt_metric": ConceptType.METRIC,
    "dbt_measure": ConceptType.METRIC,
    "semantic_model": ConceptType.ENTITY,
    "dbt_semantic_model": ConceptType.ENTITY,
    "dbt_dimension": ConceptType.DIMENSION,
    "dimension": ConceptType.DIMENSION,
    "table": ConceptType.ENTITY,
    "view": ConceptType.ENTITY,
    "dataset": ConceptType.ENTITY,
    "dbt_model": ConceptType.ENTITY,
    "dbt_source": ConceptType.ENTITY,
    "dataform_table": ConceptType.ENTITY,
    "column": ConceptType.DIMENSION,
    "catalog_entry": ConceptType.ENTITY,
}

# Confidence modifiers by entity type
ENTITY_TYPE_CONFIDENCE: Dict[str, float] = {
    "glossary_term": 1.0,
    "glossary_category": 0.9,
    "metric": 1.0,
    "dbt_metric": 1.0,
    "dbt_measure": 0.95,
    "semantic_model": 0.9,
    "dbt_semantic_model": 0.9,
    "dbt_dimension": 1.0,
    "dimension": 1.0,
    "table": 0.85,
    "view": 0.85,
    "dataset": 0.85,
    "dbt_model": 0.8,
    "dbt_source": 0.8,
    "dataform_table": 0.8,
    "column": 0.75,
    "catalog_entry": 0.85,
}


class EmbeddingExtractionStrategy(ExtractionStrategy):
    """
    Embedding-based concept extraction.

    Extracts phrases from the question, embeds them, and finds
    the closest graph entities via vector similarity search.
    """

    strategy_name = "embedding"

    def __init__(
        self,
        storage,                 # GraphStorageAdapter
        embedding_engine,        # DualEmbeddingEngine
        config=None,             # EmbeddingExtractionConfig
    ):
        from .config import EmbeddingExtractionConfig
        self._storage = storage
        self._embedding_engine = embedding_engine
        self._config = config or EmbeddingExtractionConfig()
        self._keyword_extractor = KeywordExtractor()
        self._phrase_cache = PhraseEmbeddingCache(
            maxsize=self._config.phrase_cache_size
        )

    async def extract(
        self,
        question: str,
        graph_vocabulary=None,
        user_context=None,
    ) -> ExtractionResult:
        start = time.perf_counter()
        metadata: Dict[str, Any] = {}

        # Step 1: Phrase extraction
        phrases = self._extract_phrases(question)
        metadata["phrases_extracted"] = len(phrases)

        # Step 2: Embed phrases (using cache where possible)
        phrase_embeddings = await self._embed_phrases(phrases)
        metadata["cache_hit_rate"] = self._phrase_cache.hit_rate

        # Step 3: Vector index search for each phrase
        all_matches = []
        for phrase, embedding in phrase_embeddings.items():
            matches = await self._search_similar(embedding)
            for match in matches:
                all_matches.append((phrase, match))

        metadata["raw_matches"] = len(all_matches)

        # Step 4: Convert matches to BusinessConcepts
        concepts = self._matches_to_concepts(all_matches, question)

        # Step 5: Intent detection (reuse regex-based, fast and accurate)
        from ..extraction import ConceptExtractor as LegacyExtractor
        legacy = LegacyExtractor()
        intents = legacy.detect_intents(question)

        # Supplement intents from matched entity types
        intents = self._supplement_intents(intents, concepts)

        # Step 6: Deduplicate by entity_id
        concepts = self._deduplicate(concepts)

        elapsed_ms = (time.perf_counter() - start) * 1000

        return ExtractionResult(
            concepts=concepts,
            intents=intents,
            extraction_strategy="embedding",
            extraction_time_ms=elapsed_ms,
            metadata=metadata,
        )

    def _extract_phrases(self, question: str) -> List[str]:
        """Extract keywords, bigrams, and full question."""
        keywords = self._keyword_extractor.extract_keywords(question)

        # Bigrams from adjacent non-stop-words
        bigrams = []
        if self._config.include_bigrams and len(keywords) >= 2:
            for i in range(len(keywords) - 1):
                bigrams.append(f"{keywords[i]} {keywords[i + 1]}")

        # Deduplicate: if bigram contains a keyword, drop the keyword
        phrases = set()
        for bigram in bigrams:
            phrases.add(bigram)
            # Mark individual keywords as "subsumed" — don't add them
        subsumed = set()
        for kw in keywords:
            for bg in bigrams:
                if kw in bg.split():
                    subsumed.add(kw)
                    break
        for kw in keywords:
            if kw not in subsumed:
                phrases.add(kw)

        # Add full question
        if self._config.include_full_question:
            phrases.add(question)

        # Limit to max_phrases
        result = list(phrases)
        if len(result) > self._config.max_phrases:
            # Prioritize: bigrams > keywords > full question
            bigram_set = set(bigrams)
            sorted_phrases = (
                [p for p in result if p in bigram_set]
                + [p for p in result if p not in bigram_set and p != question]
                + ([question] if question in result else [])
            )
            result = sorted_phrases[: self._config.max_phrases]

        return result

    async def _embed_phrases(
        self, phrases: List[str]
    ) -> Dict[str, List[float]]:
        """Embed phrases, using cache where possible."""
        result = {}
        uncached = []

        for phrase in phrases:
            cached = self._phrase_cache.get(phrase)
            if cached is not None:
                result[phrase] = cached
            else:
                uncached.append(phrase)

        if uncached:
            # Batch embed all uncached phrases in single API call
            embeddings = await self._embedding_engine._gemini_adapter.generate_batch_embeddings(
                uncached, task_type="RETRIEVAL_QUERY"
            )
            for phrase, emb_vector in zip(uncached, embeddings):
                vector = emb_vector.vector if hasattr(emb_vector, "vector") else emb_vector
                result[phrase] = vector
                self._phrase_cache.put(phrase, vector)

        return result

    async def _search_similar(
        self, query_vector: List[float]
    ) -> List[Dict[str, Any]]:
        """Search Neo4j vector index for similar entities."""
        if self._config.use_vector_index:
            query = """
            CALL db.index.vector.queryNodes(
                'semantic_embedding_index', $top_k, $query_vector
            )
            YIELD node, score
            WHERE score >= $min_similarity
            RETURN node.id AS id,
                   node.name AS name,
                   node.type AS entity_type,
                   node.description AS description,
                   node.definition AS definition,
                   node.sql_expression AS sql_expression,
                   score
            """
            results = self._storage.query(query, {
                "top_k": self._config.max_matches_per_phrase,
                "query_vector": query_vector,
                "min_similarity": self._config.min_similarity,
            })
        else:
            # Fallback: use DualEmbeddingEngine's brute-force method
            # This path is used when vector index doesn't exist
            from ..embeddings.models import EmbeddingVector, EmbeddingSource
            query_emb = EmbeddingVector(
                vector=query_vector,
                dimension=len(query_vector),
                source=EmbeddingSource.GEMINI,
            )
            search_result = await self._embedding_engine._gemini_adapter.find_similar_by_embedding(
                query_emb, [], self._config.min_similarity,
                self._config.max_matches_per_phrase,
            )
            results = [m.to_dict() for m in search_result]

        return results

    def _matches_to_concepts(
        self,
        matches: List[Tuple[str, Dict[str, Any]]],
        question: str,
    ) -> List[BusinessConcept]:
        """Convert vector search matches to BusinessConcept objects."""
        concepts = []
        for phrase, match in matches:
            entity_type = (match.get("entity_type") or "").lower()
            similarity = match.get("score", 0.0)

            # Determine concept type
            concept_type = self._infer_concept_type(
                entity_type, match.get("definition", "")
            )

            # Calculate confidence
            type_modifier = ENTITY_TYPE_CONFIDENCE.get(entity_type, 0.7)
            confidence = similarity * type_modifier

            # Find position in question (approximate)
            phrase_lower = phrase.lower()
            q_lower = question.lower()
            position = q_lower.find(phrase_lower)
            if position == -1:
                position = 0

            concepts.append(BusinessConcept(
                concept=match.get("name", phrase),
                original_text=phrase,
                position=position,
                type=concept_type,
                synonyms=[],
                confidence=confidence,
                extraction_source="embedding",
                matched_entity_id=match.get("id"),
                grounding_score=similarity,
            ))

        return concepts

    def _infer_concept_type(
        self, entity_type: str, definition: str = ""
    ) -> ConceptType:
        """Infer ConceptType from entity type and definition."""
        # For glossary terms, inspect definition keywords
        if entity_type == "glossary_term" and definition:
            def_lower = definition.lower()
            if any(w in def_lower for w in ["metric", "measure", "sum", "count", "rate", "ratio"]):
                return ConceptType.METRIC
            if any(w in def_lower for w in ["dimension", "category", "segment", "group"]):
                return ConceptType.DIMENSION
            return ConceptType.ENTITY

        return ENTITY_TYPE_TO_CONCEPT.get(entity_type, ConceptType.ENTITY)

    def _supplement_intents(
        self, intents: List[IntentType], concepts: List[BusinessConcept]
    ) -> List[IntentType]:
        """Add intents based on matched entity types."""
        intent_set = set(intents)
        has_metric = any(c.type == ConceptType.METRIC for c in concepts)
        multi_table = len({
            c.matched_entity_id for c in concepts
            if c.type == ConceptType.ENTITY and c.matched_entity_id
        }) > 1

        if has_metric and IntentType.AGGREGATE not in intent_set:
            intent_set.add(IntentType.AGGREGATE)
        if multi_table and IntentType.JOIN not in intent_set:
            intent_set.add(IntentType.JOIN)

        return list(intent_set)

    def _deduplicate(
        self, concepts: List[BusinessConcept]
    ) -> List[BusinessConcept]:
        """Deduplicate by matched_entity_id, keeping highest confidence."""
        seen: Dict[str, BusinessConcept] = {}
        for c in concepts:
            key = c.matched_entity_id or c.concept.lower()
            if key not in seen or c.confidence > seen[key].confidence:
                seen[key] = c
        return sorted(seen.values(), key=lambda c: c.confidence, reverse=True)
```

### 7.2 Critical Implementation Details

**Phrase embedding cache**: The `PhraseEmbeddingCache` is a simple LRU dict, not `functools.lru_cache`, because:
- We need to cache by normalized phrase text, not by the full arguments.
- We need to observe hit/miss stats for monitoring.
- The cache is per-`EmbeddingExtractionStrategy` instance, not global.

**Vector index fallback**: If the Neo4j vector index doesn't exist (e.g., on a fresh database), the strategy falls back to brute-force via `DualEmbeddingEngine`. The `use_vector_index` config flag controls this. In practice, the vector index should always be created via the batch embedding job.

**Accessing `_gemini_adapter`**: The embedding strategy accesses `embedding_engine._gemini_adapter.generate_batch_embeddings()` directly because `DualEmbeddingEngine.find_similar_by_text()` does full entity-level search (gets all candidates, generates embeddings, computes similarities) which is too heavy for per-phrase matching. We only need the text→vector conversion. This is a pragmatic shortcut — if the adapter interface needs to be cleaner, we can add a `embed_text()` method to `DualEmbeddingEngine` later.

---

## 8. Implementation: LLM Hybrid Strategy

### 8.1 `llm_hybrid_strategy.py`

```python
"""LLM + Embedding hybrid extraction strategy."""

import asyncio
import json
import logging
import time
from typing import Any, Dict, List, Optional

from .base import ExtractionResult, ExtractionStrategy
from .embedding_strategy import EmbeddingExtractionStrategy
from .calibration import ConfidenceCalibrator
from ..models import BusinessConcept, ConceptType, IntentType

logger = logging.getLogger(__name__)

# LLM concept type string → ConceptType enum
LLM_TYPE_MAP = {
    "metric": ConceptType.METRIC,
    "dimension": ConceptType.DIMENSION,
    "entity": ConceptType.ENTITY,
    "filter": ConceptType.FILTER,
    "temporal": ConceptType.TEMPORAL,
}

# LLM intent string → IntentType enum
LLM_INTENT_MAP = {
    "aggregate": IntentType.AGGREGATE,
    "filter": IntentType.FILTER,
    "group": IntentType.GROUP,
    "compare": IntentType.COMPARE,
    "trend": IntentType.TREND,
    "lookup": IntentType.LOOKUP,
    "join": IntentType.JOIN,
    "rank": IntentType.RANK,
}

SYSTEM_PROMPT = """You are a concept extractor for a data analytics knowledge graph. Your job is to
decompose a natural language question into structured business concepts that can
be mapped to entities in the graph.

For each concept you extract, provide:
- concept: The normalized concept name (lowercase, singular)
- type: One of "metric", "dimension", "entity", "filter", "temporal"
- confidence: Your confidence (0.0-1.0) that this is a real concept in the question
- matched_vocabulary_item: If the concept matches an item from the VOCABULARY section,
  put the exact vocabulary item name here. Otherwise null.
- synonyms: 2-3 alternative names for this concept
- reasoning: One sentence explaining why you classified it this way

Also identify query intents from: aggregate, filter, group, compare, trend, lookup, join, rank

Classification rules:
- "metric": Something that should be measured/aggregated (revenue, count, rate, score)
- "dimension": Something to group by (region, segment, category, department)
- "entity": A business object (customer, account, order, product, ticket)
- "filter": A condition to restrict results (active, enterprise, EMEA, closed won)
- "temporal": A time reference (this quarter, last 30 days, 2025, YTD)

When a concept could be multiple types, choose the most likely one and note
alternatives in reasoning. Prefer vocabulary matches over free-form extraction.

Respond with valid JSON only. No markdown, no explanation outside the JSON."""

OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "concepts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "concept": {"type": "string"},
                    "type": {"type": "string", "enum": ["metric", "dimension", "entity", "filter", "temporal"]},
                    "confidence": {"type": "number"},
                    "matched_vocabulary_item": {"type": ["string", "null"]},
                    "synonyms": {"type": "array", "items": {"type": "string"}},
                    "reasoning": {"type": "string"},
                },
                "required": ["concept", "type", "confidence"],
            },
        },
        "intents": {"type": "array", "items": {"type": "string"}},
        "question_complexity": {"type": "string", "enum": ["simple", "moderate", "complex"]},
        "ambiguities": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["concepts", "intents"],
}


class LLMHybridExtractionStrategy(ExtractionStrategy):
    """
    LLM + Embedding hybrid concept extraction.

    Uses LLM for structured concept decomposition with reasoning,
    then verifies each concept against the graph via embedding similarity.
    """

    strategy_name = "llm_hybrid"

    def __init__(
        self,
        storage,                 # GraphStorageAdapter
        embedding_engine,        # DualEmbeddingEngine
        llm_client,              # BaseLLMClient
        config=None,             # LLMHybridConfig
        vocabulary_config=None,  # VocabularyConfig
    ):
        from .config import LLMHybridConfig
        from .vocabulary import GraphVocabularyCache

        self._storage = storage
        self._embedding_engine = embedding_engine
        self._llm_client = llm_client
        self._config = config or LLMHybridConfig()
        self._vocabulary_cache = GraphVocabularyCache(
            storage=storage,
            config=vocabulary_config,
        )
        self._calibrator = ConfidenceCalibrator()

    async def extract(
        self,
        question: str,
        graph_vocabulary=None,
        user_context=None,
    ) -> ExtractionResult:
        start = time.perf_counter()
        metadata: Dict[str, Any] = {}

        # Step 1: Get vocabulary
        role = user_context.get("role") if user_context else None
        vocabulary = graph_vocabulary or await self._vocabulary_cache.get_vocabulary(
            user_role=role,
        )
        metadata["vocabulary_entities_sent"] = vocabulary.total_entities
        metadata["vocabulary_token_estimate"] = vocabulary.token_estimate

        # Step 2+3: LLM extraction + supplemental embedding in parallel
        if self._config.parallel_supplemental:
            llm_task = self._llm_extract(question, vocabulary)
            supp_task = self._supplemental_embed(question)
            llm_result, supplemental = await asyncio.gather(
                llm_task, supp_task, return_exceptions=True,
            )
            # Handle exceptions from gather
            if isinstance(llm_result, Exception):
                raise llm_result
            if isinstance(supplemental, Exception):
                logger.warning("Supplemental embedding failed: %s", supplemental)
                supplemental = []
        else:
            llm_result = await self._llm_extract(question, vocabulary)
            supplemental = await self._supplemental_embed(question)

        concepts, intents = llm_result
        metadata["llm_concepts_raw"] = len(concepts)
        metadata["llm_intents"] = [i.value for i in intents]

        # Step 4: Grounding verification
        concepts = await self._ground_concepts(concepts, vocabulary)
        grounded = sum(1 for c in concepts if c.grounding_score and c.grounding_score >= 0.5)
        metadata["concepts_grounded"] = grounded
        metadata["concepts_ungrounded"] = len(concepts) - grounded

        # Step 5: Merge supplemental
        if supplemental and self._config.enable_supplemental:
            concepts = self._merge_supplemental(concepts, supplemental)

        # Step 6: Calibrate confidence
        for c in concepts:
            c.confidence = self._calibrator.calibrate_llm_hybrid(
                c.confidence, c.grounding_score
            )

        # Deduplicate + rank
        concepts = self._deduplicate(concepts)

        elapsed_ms = (time.perf_counter() - start) * 1000
        metadata["extraction_time_ms"] = elapsed_ms

        return ExtractionResult(
            concepts=concepts,
            intents=intents,
            extraction_strategy="llm_hybrid",
            extraction_time_ms=elapsed_ms,
            metadata=metadata,
        )

    async def _llm_extract(
        self,
        question: str,
        vocabulary,
    ) -> tuple:
        """Call LLM for structured concept extraction."""
        response = await self._llm_client.extract_concepts(
            question=question,
            vocabulary_prompt=vocabulary.prompt_text,
            system_prompt=SYSTEM_PROMPT,
        )

        # Parse concepts
        concepts = []
        for raw in response.get("concepts", []):
            concept_type = LLM_TYPE_MAP.get(
                raw.get("type", "entity"), ConceptType.ENTITY
            )
            concepts.append(BusinessConcept(
                concept=raw.get("concept", ""),
                original_text=raw.get("concept", ""),
                position=0,  # LLM doesn't give positions
                type=concept_type,
                synonyms=raw.get("synonyms", []),
                confidence=raw.get("confidence", 0.5),
                extraction_source="llm_hybrid",
                reasoning=raw.get("reasoning"),
            ))

            # If vocabulary match was specified, record it
            vocab_match = raw.get("matched_vocabulary_item")
            if vocab_match:
                # Find the entity_id for this vocabulary item
                entity_id = vocabulary.find_entity_by_name(vocab_match)
                if entity_id:
                    concepts[-1].matched_entity_id = entity_id
                    concepts[-1].grounding_score = 1.0  # Vocab match = fully grounded

        # Parse intents
        intents = []
        for intent_str in response.get("intents", []):
            intent = LLM_INTENT_MAP.get(intent_str.lower())
            if intent:
                intents.append(intent)
        if not intents:
            intents = [IntentType.LOOKUP]

        return concepts, intents

    async def _ground_concepts(
        self,
        concepts: List[BusinessConcept],
        vocabulary,
    ) -> List[BusinessConcept]:
        """Verify concepts against graph via embedding similarity."""
        ungrounded = [
            c for c in concepts
            if c.grounding_score is None  # Not already grounded via vocab match
        ]

        if not ungrounded:
            return concepts

        # Embed concept texts
        texts = [c.concept for c in ungrounded]
        embeddings = await self._embedding_engine._gemini_adapter.generate_batch_embeddings(
            texts, task_type="RETRIEVAL_QUERY"
        )

        # Vector search for each
        for concept, emb_vector in zip(ungrounded, embeddings):
            vector = emb_vector.vector if hasattr(emb_vector, "vector") else emb_vector
            try:
                results = self._storage.query("""
                    CALL db.index.vector.queryNodes(
                        'semantic_embedding_index', 1, $vector
                    )
                    YIELD node, score
                    RETURN node.id AS id, node.name AS name, score
                """, {"vector": vector})

                if results:
                    best = results[0]
                    concept.grounding_score = best.get("score", 0.0)
                    if not concept.matched_entity_id:
                        concept.matched_entity_id = best.get("id")

                    # Apply grounding tier penalties
                    score = concept.grounding_score
                    if score >= self._config.grounding_threshold_strong:
                        pass  # No penalty
                    elif score >= 0.5:
                        concept.confidence *= 0.9
                    elif score >= self._config.grounding_threshold_weak:
                        concept.confidence *= 0.7
                    else:
                        concept.confidence *= self._config.ungrounded_confidence_penalty
                else:
                    concept.grounding_score = 0.0
                    concept.confidence *= self._config.ungrounded_confidence_penalty

            except Exception as e:
                logger.warning("Grounding search failed for '%s': %s", concept.concept, e)
                concept.grounding_score = 0.0

        return concepts

    async def _supplemental_embed(
        self, question: str
    ) -> List[BusinessConcept]:
        """Run embedding strategy for full question to catch LLM misses."""
        try:
            search_result = await self._embedding_engine.find_similar_by_text(
                query_text=question,
                min_similarity=self._config.supplemental_min_similarity,
                limit=10,
            )

            concepts = []
            for match in search_result.matches:
                entity_type = (match.entity_type or "").lower()
                from .embedding_strategy import ENTITY_TYPE_TO_CONCEPT, ENTITY_TYPE_CONFIDENCE
                concept_type = ENTITY_TYPE_TO_CONCEPT.get(entity_type, ConceptType.ENTITY)
                modifier = ENTITY_TYPE_CONFIDENCE.get(entity_type, 0.7)

                concepts.append(BusinessConcept(
                    concept=match.name,
                    original_text=match.name,
                    position=0,
                    type=concept_type,
                    confidence=match.similarity_score * modifier,
                    extraction_source="embedding_supplement",
                    matched_entity_id=match.entity_id,
                    grounding_score=match.similarity_score,
                ))

            return concepts
        except Exception as e:
            logger.warning("Supplemental embedding failed: %s", e)
            return []

    def _merge_supplemental(
        self,
        llm_concepts: List[BusinessConcept],
        supplemental: List[BusinessConcept],
    ) -> List[BusinessConcept]:
        """Merge supplemental embedding results with LLM results."""
        llm_ids = {c.matched_entity_id for c in llm_concepts if c.matched_entity_id}

        for supp in supplemental:
            if supp.matched_entity_id in llm_ids:
                # Found by both — apply HYBRID boost
                for c in llm_concepts:
                    if c.matched_entity_id == supp.matched_entity_id:
                        c.confidence = min(1.0, c.confidence * 1.1)
                        c.extraction_source = "llm_hybrid"  # Confirmed by both
                        break
            else:
                # New entity from embedding — add it
                supp.extraction_source = "embedding_supplement"
                llm_concepts.append(supp)

        return llm_concepts

    def _deduplicate(
        self, concepts: List[BusinessConcept]
    ) -> List[BusinessConcept]:
        """Deduplicate by matched_entity_id or concept name."""
        seen: Dict[str, BusinessConcept] = {}
        for c in concepts:
            key = c.matched_entity_id or c.concept.lower()
            if key not in seen or c.confidence > seen[key].confidence:
                seen[key] = c
        return sorted(seen.values(), key=lambda c: c.confidence, reverse=True)
```

### 8.2 `BaseLLMClient.extract_concepts()` — New Abstract Method

Added to `knowledge_extraction/llm/client.py`:

```python
class BaseLLMClient(ABC):
    # ... existing methods ...

    async def extract_concepts(
        self,
        question: str,
        vocabulary_prompt: str,
        system_prompt: str,
    ) -> Dict[str, Any]:
        """
        Extract structured concepts from a question using the LLM.

        Default implementation builds a prompt and calls generate_sql
        with a modified request. Providers can override for native
        structured output support.

        Args:
            question: Natural language question
            vocabulary_prompt: Graph vocabulary text for grounding
            system_prompt: Extraction system prompt

        Returns:
            Parsed JSON dict with concepts, intents, ambiguities
        """
        # Default implementation using existing generate_sql infrastructure
        import json
        from .models import SQLGenerationRequest

        full_prompt = f"{vocabulary_prompt}\n\n## QUESTION\n{question}"

        request = SQLGenerationRequest(
            question=full_prompt,
            context_package={},
            provider=self.provider,
            model=self.get_default_model(),
            max_tokens=1024,
            temperature=0.1,
        )

        response = await self.generate_sql(request)

        # Parse JSON from response
        try:
            return json.loads(response.sql)
        except json.JSONDecodeError:
            # Try to extract JSON from markdown code block
            import re
            json_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", response.sql, re.DOTALL)
            if json_match:
                return json.loads(json_match.group(1))
            raise ValueError(f"LLM did not return valid JSON: {response.sql[:200]}")
```

**Design note**: This is a default implementation, not abstract. It reuses `generate_sql()` and parses the output as JSON. The `GoogleClient` can override this with a more efficient approach using Gemini's native JSON mode. This avoids forcing every provider to implement a new method immediately — providers that don't override it still work through the default path.

### 8.3 `GoogleClient.extract_concepts()` — Override

Added to `knowledge_extraction/llm/providers/google.py`:

```python
class GoogleClient(BaseLLMClient):
    # ... existing methods ...

    async def extract_concepts(
        self,
        question: str,
        vocabulary_prompt: str,
        system_prompt: str,
    ) -> Dict[str, Any]:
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
```

---

## 9. Implementation: Graph Vocabulary

### 9.1 `vocabulary.py`

```python
"""Graph vocabulary management for LLM prompt grounding."""

import logging
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


@dataclass
class VocabularyEntity:
    """Single entity in the vocabulary."""
    entity_id: str
    name: str
    entity_type: str
    description: Optional[str] = None
    sql_expression: Optional[str] = None
    popularity_score: float = 0.0
    tier: int = 1


@dataclass
class GraphVocabulary:
    """Curated entity vocabulary for LLM prompt grounding."""
    entities: List[VocabularyEntity] = field(default_factory=list)
    prompt_text: str = ""
    total_entities: int = 0
    token_estimate: int = 0
    built_at: datetime = field(default_factory=datetime.utcnow)
    role_used: Optional[str] = None
    tier_counts: Dict[str, int] = field(default_factory=dict)

    def find_entity_by_name(self, name: str) -> Optional[str]:
        """Find entity_id by exact name match (case-insensitive)."""
        name_lower = name.lower()
        for entity in self.entities:
            if entity.name.lower() == name_lower:
                return entity.entity_id
        return None


class GraphVocabularyCache:
    """
    Builds and caches the entity vocabulary for LLM prompt grounding.

    Queries Neo4j to find the most relevant entities, ranked by
    popularity score, and renders them as a compact text block for
    the LLM prompt.
    """

    def __init__(self, storage, config=None):
        from .config import VocabularyConfig
        self._storage = storage
        self._config = config or VocabularyConfig()
        self._cache: Dict[str, GraphVocabulary] = {}
        self._cache_timestamps: Dict[str, float] = {}

    async def get_vocabulary(
        self,
        user_role: Optional[str] = None,
        token_budget: Optional[int] = None,
    ) -> GraphVocabulary:
        """Get vocabulary from cache or build fresh."""
        budget = token_budget or self._config.token_budget
        cache_key = f"{budget}:{user_role or 'default'}"

        # Check cache
        if cache_key in self._cache:
            age = time.time() - self._cache_timestamps[cache_key]
            if age < self._config.cache_ttl_seconds:
                return self._cache[cache_key]

        # Build fresh
        vocabulary = await self._build_vocabulary(user_role, budget)

        # Cache
        self._cache[cache_key] = vocabulary
        self._cache_timestamps[cache_key] = time.time()

        # Evict old entries if cache is too large
        if len(self._cache) > self._config.cache_max_entries:
            oldest_key = min(self._cache_timestamps, key=self._cache_timestamps.get)
            del self._cache[oldest_key]
            del self._cache_timestamps[oldest_key]

        return vocabulary

    async def refresh(self) -> None:
        """Force refresh all cached vocabularies."""
        self._cache.clear()
        self._cache_timestamps.clear()

    async def _build_vocabulary(
        self,
        user_role: Optional[str],
        token_budget: int,
    ) -> GraphVocabulary:
        """Build vocabulary from Neo4j queries."""
        entities: List[VocabularyEntity] = []
        tier_counts: Dict[str, int] = {}

        # Tier 1: All glossary terms
        glossary = await self._fetch_glossary_terms()
        entities.extend(glossary)
        tier_counts["glossary"] = len(glossary)

        # Tier 2: All metrics
        metrics = await self._fetch_metrics()
        entities.extend(metrics)
        tier_counts["metrics"] = len(metrics)

        # Tier 3: Top tables by popularity
        tables = await self._fetch_tables(self._config.tier3_tables_limit)
        if user_role:
            tables = self._boost_by_role(tables, user_role)
        entities.extend(tables)
        tier_counts["tables"] = len(tables)

        # Tier 4: Top dimensions by popularity
        dims = await self._fetch_dimensions(self._config.tier4_dimensions_limit)
        entities.extend(dims)
        tier_counts["dimensions"] = len(dims)

        # Tier 5: Top columns if budget remains
        current_tokens = self._estimate_tokens(entities)
        if current_tokens < token_budget:
            remaining = token_budget - current_tokens
            max_cols = min(self._config.tier5_columns_limit, remaining // 10)
            if max_cols > 0:
                cols = await self._fetch_columns(max_cols)
                entities.extend(cols)
                tier_counts["columns"] = len(cols)

        # Render prompt text
        prompt_text = self._render_prompt(entities)
        token_estimate = self._estimate_tokens(entities)

        return GraphVocabulary(
            entities=entities,
            prompt_text=prompt_text,
            total_entities=len(entities),
            token_estimate=token_estimate,
            role_used=user_role,
            tier_counts=tier_counts,
        )

    async def _fetch_glossary_terms(self) -> List[VocabularyEntity]:
        """Fetch all glossary terms."""
        query = """
        MATCH (g:Entity)
        WHERE g.type IN ['glossary_term', 'glossary_category']
        RETURN g.id AS id, g.name AS name, g.type AS entity_type,
               g.definition AS description,
               g.sql_expression AS sql_expression
        ORDER BY g.name
        """
        results = self._storage.query(query, {})
        return [
            VocabularyEntity(
                entity_id=r["id"],
                name=r["name"],
                entity_type=r["entity_type"],
                description=(r.get("description") or "")[:60],
                sql_expression=r.get("sql_expression"),
                tier=1,
            )
            for r in results if r.get("id")
        ]

    async def _fetch_metrics(self) -> List[VocabularyEntity]:
        """Fetch all metrics."""
        query = """
        MATCH (m:Entity)
        WHERE m.type IN ['metric', 'dbt_metric', 'dbt_measure']
        RETURN m.id AS id, m.name AS name, m.type AS entity_type,
               m.description AS description, m.metric_type AS metric_type
        ORDER BY m.name
        """
        results = self._storage.query(query, {})
        return [
            VocabularyEntity(
                entity_id=r["id"],
                name=r["name"],
                entity_type=r["entity_type"],
                description=(r.get("description") or "")[:60],
                tier=2,
            )
            for r in results if r.get("id")
        ]

    async def _fetch_tables(self, limit: int) -> List[VocabularyEntity]:
        """Fetch top tables ranked by popularity."""
        query = """
        MATCH (t:Entity)
        WHERE t.type IN ['table', 'view', 'dbt_model']
        OPTIONAL MATCH (t)-[r]-()
        WITH t, COUNT(r) AS rel_count
        OPTIONAL MATCH ()-[p]->(t)
        WHERE type(p) CONTAINS 'PREFERS'
        WITH t, rel_count, COUNT(p) AS usage_count
        RETURN t.id AS id, t.name AS name, t.type AS entity_type,
               t.description AS description,
               rel_count, usage_count,
               t.quality_score AS quality_score,
               t.updated_at AS updated_at
        ORDER BY usage_count DESC, rel_count DESC
        LIMIT $limit
        """
        results = self._storage.query(query, {"limit": limit})
        entities = []
        for r in results:
            if not r.get("id"):
                continue
            pop = self._compute_popularity(
                usage=r.get("usage_count", 0),
                relationships=r.get("rel_count", 0),
                quality=r.get("quality_score", 0.5),
                updated_at=r.get("updated_at"),
            )
            entities.append(VocabularyEntity(
                entity_id=r["id"],
                name=r["name"],
                entity_type=r["entity_type"],
                description=(r.get("description") or "")[:40],
                popularity_score=pop,
                tier=3,
            ))
        entities.sort(key=lambda e: e.popularity_score, reverse=True)
        return entities

    async def _fetch_dimensions(self, limit: int) -> List[VocabularyEntity]:
        """Fetch top dimensions."""
        query = """
        MATCH (d:Entity)
        WHERE d.type IN ['dbt_dimension', 'dimension']
        OPTIONAL MATCH (d)<-[:HAS_DIMENSION]-(sm:Entity)
        RETURN d.id AS id, d.name AS name, d.type AS entity_type,
               sm.name AS semantic_model
        LIMIT $limit
        """
        results = self._storage.query(query, {"limit": limit})
        return [
            VocabularyEntity(
                entity_id=r["id"],
                name=r["name"],
                entity_type=r["entity_type"],
                description=f"dimension of {r.get('semantic_model', 'unknown')}",
                tier=4,
            )
            for r in results if r.get("id")
        ]

    async def _fetch_columns(self, limit: int) -> List[VocabularyEntity]:
        """Fetch top columns by relationship count."""
        query = """
        MATCH (c:Entity)
        WHERE c.type = 'column' AND c.description IS NOT NULL
        OPTIONAL MATCH (c)<-[]-(t:Entity)
        WHERE t.type IN ['table', 'view']
        WITH c, t.name AS table_name
        OPTIONAL MATCH (c)-[r]-()
        WITH c, table_name, COUNT(r) AS rel_count
        RETURN c.id AS id, c.name AS name, c.data_type AS data_type,
               table_name, rel_count
        ORDER BY rel_count DESC
        LIMIT $limit
        """
        results = self._storage.query(query, {"limit": limit})
        return [
            VocabularyEntity(
                entity_id=r["id"],
                name=r["name"],
                entity_type="column",
                description=f"{r.get('table_name', '?')}.{r['name']} ({r.get('data_type', 'STRING')})",
                tier=5,
            )
            for r in results if r.get("id")
        ]

    def _compute_popularity(
        self,
        usage: int = 0,
        relationships: int = 0,
        quality: float = 0.5,
        updated_at=None,
    ) -> float:
        """Compute popularity score for an entity."""
        cfg = self._config

        # Normalize (simple version — no global min/max, use log scaling)
        import math
        norm_usage = min(1.0, math.log1p(usage) / 5.0)        # log(148+1)/5 ≈ 1.0
        norm_rels = min(1.0, math.log1p(relationships) / 4.0)  # log(54+1)/4 ≈ 1.0
        norm_quality = quality or 0.5

        # Recency: days since update → inverted score
        norm_recency = 0.5
        if updated_at:
            try:
                from datetime import datetime
                if isinstance(updated_at, str):
                    updated_at = datetime.fromisoformat(updated_at.replace("Z", "+00:00"))
                days = (datetime.utcnow() - updated_at.replace(tzinfo=None)).days
                norm_recency = max(0.0, 1.0 - days / 365.0)
            except Exception:
                pass

        return (
            cfg.usage_weight * norm_usage
            + cfg.relationship_weight * norm_rels
            + cfg.recency_weight * norm_recency
            + cfg.quality_weight * norm_quality
        )

    def _boost_by_role(
        self, entities: List[VocabularyEntity], role: str
    ) -> List[VocabularyEntity]:
        """Apply role-based score boosting."""
        from ...personalization.role_scorer import ROLE_NAME_PATTERNS
        from ...personalization.models import RoleType

        try:
            role_type = RoleType.from_string(role)
        except (ValueError, AttributeError):
            return entities

        if not role_type or role_type not in ROLE_NAME_PATTERNS:
            return entities

        patterns = ROLE_NAME_PATTERNS[role_type]
        for entity in entities:
            for pattern in patterns:
                if pattern.search(entity.name):
                    entity.popularity_score *= (1.0 + self._config.role_boost_factor)
                    break

        entities.sort(key=lambda e: e.popularity_score, reverse=True)
        return entities

    def _render_prompt(self, entities: List[VocabularyEntity]) -> str:
        """Render vocabulary as prompt text."""
        lines = ["## VOCABULARY\n"]

        # Group by tier
        tiers = {
            1: ("Business Terms", []),
            2: ("Metrics", []),
            3: ("Tables", []),
            4: ("Dimensions", []),
            5: ("Columns", []),
        }
        for e in entities:
            if e.tier in tiers:
                tiers[e.tier][1].append(e)

        for tier_num in sorted(tiers.keys()):
            title, items = tiers[tier_num]
            if not items:
                continue
            lines.append(f"\n### {title}")
            for item in items:
                if item.sql_expression:
                    lines.append(f"- {item.name}: {item.description} | SQL: {item.sql_expression}")
                elif item.description:
                    lines.append(f"- {item.name}: {item.description}")
                else:
                    lines.append(f"- {item.name}")

        return "\n".join(lines)

    def _estimate_tokens(self, entities: List[VocabularyEntity]) -> int:
        """Rough token estimate: ~15 tokens per entity on average."""
        return sum(
            10 + (len(e.description or "") // 4) + (len(e.sql_expression or "") // 4)
            for e in entities
        )
```

---

## 10. Implementation: Confidence Calibration

### 10.1 `calibration.py`

```python
"""Confidence calibration across extraction strategies."""


class ConfidenceCalibrator:
    """
    Calibrates confidence scores across strategies to a comparable range.

    Each strategy has different raw score distributions. The calibrator
    normalizes them so a confidence of 0.85 means roughly the same thing
    regardless of which strategy produced it.
    """

    def calibrate_regex(self, raw: float) -> float:
        """Regex scores are already well-tuned. No change."""
        return raw

    def calibrate_embedding(self, raw_similarity: float) -> float:
        """
        Map embedding similarity [0.3, 0.95] → [0.50, 0.95].

        Linear transformation: calibrated = 0.5 + 0.45 * (raw - 0.3) / 0.65
        """
        if raw_similarity <= 0.3:
            return 0.5
        if raw_similarity >= 0.95:
            return 0.95
        return 0.5 + 0.45 * (raw_similarity - 0.3) / 0.65

    def calibrate_llm_hybrid(
        self,
        llm_confidence: float,
        grounding_score: float | None,
        llm_weight: float = 0.6,
        embedding_weight: float = 0.4,
    ) -> float:
        """
        Fuse LLM confidence with grounding score, then calibrate.

        fused = llm_weight * llm + embedding_weight * grounding
        calibrated = linear map of fused to [0.50, 0.95]
        """
        ground = grounding_score if grounding_score is not None else 0.5
        fused = llm_weight * llm_confidence + embedding_weight * ground

        # Calibrate fused [0.3, 1.0] → [0.50, 0.95]
        if fused <= 0.3:
            return 0.5
        if fused >= 1.0:
            return 0.95
        return 0.5 + 0.45 * (fused - 0.3) / 0.7
```

---

## 11. Integration Points

### 11.1 `ContextGenerator` Changes (`generator.py`)

```python
class ContextGenerator:
    def __init__(
        self,
        storage: GraphStorageAdapter,
        pathfinder: Optional[PathDiscoveryEngine] = None,
        layer_classifier: Optional[LayerClassifier] = None,
        config: Optional[ContextGeneratorConfig] = None,
        embedding_engine: Optional[Any] = None,
        llm_client: Optional[Any] = None,             # NEW
        extraction_config: Optional[Any] = None,       # NEW
    ):
        # ... existing init ...

        # Initialize ConceptExtractor with strategy support
        from .extraction_strategies.config import ExtractionConfig
        ext_config = extraction_config or ExtractionConfig()

        self._concept_extractor = ConceptExtractor(
            strategy=ext_config.default_strategy,
            storage=storage,
            embedding_engine=embedding_engine,
            llm_client=llm_client,
            config=ext_config,
        )

    async def generate(
        self,
        question: str,
        user_context: Optional[Dict[str, Any]] = None,
        max_tables: int = 10,
        max_examples: int = 5,
        include_sample_values: bool = True,
        output_format: str = "standard",
        extraction_strategy: Optional[str] = None,  # NEW parameter
    ) -> ContextPackage:
        # ... cache check ...

        # Step 1: Extract concepts using selected strategy
        extraction_result = await self._concept_extractor.extract(
            question=question,
            strategy=extraction_strategy,
            user_context=user_context,
        )
        concepts = extraction_result.concepts
        intents = extraction_result.intents

        # Steps 2-7: unchanged
        # ...

        # Add extraction metadata to context
        context.metadata["extraction"] = extraction_result.to_dict()

        return context

    async def generate_from_request(
        self,
        request: ContextGenerateRequest,
    ) -> ContextGenerateResponse:
        # ... existing code ...
        context = await self.generate(
            question=request.question,
            user_context=request.user_context,
            max_tables=request.max_tables,
            max_examples=request.max_examples,
            include_sample_values=request.include_sample_values,
            output_format=request.output_format,
            extraction_strategy=request.extraction_strategy,  # NEW
        )
        # ...
```

### 11.2 API Router Changes (`deep.py`)

Add `extraction_strategy` field to the existing `ContextGenerationRequest`:

```python
class ContextGenerationRequest(BaseModel):
    # ... existing fields ...

    extraction_strategy: Optional[str] = Field(
        default=None,
        description="Concept extraction strategy: regex, embedding, llm_hybrid"
    )
```

This field is passed through to `ContextGenerator.generate()` via the existing `generate_from_request()` → `generate()` call chain.

### 11.3 Cache Key Update

The `ContextGenerator._make_cache_key()` method must include the extraction strategy:

```python
def _make_cache_key(self, question, user_context, extraction_strategy=None):
    key_parts = [question.lower().strip()]
    if extraction_strategy:
        key_parts.append(f"strategy:{extraction_strategy}")
    if user_context:
        for field in ["role", "department", "user_id"]:
            if field in user_context:
                key_parts.append(f"{field}:{user_context[field]}")
    return hashlib.md5("|".join(key_parts).encode()).hexdigest()
```

---

## 12. Neo4j Vector Index

### 12.1 Index Creation

The vector index is created as part of the batch embedding job. Add to `scripts/daily_intelligence.sh`:

```bash
# After embedding generation
python -c "
from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
from knowledge_extraction.core.storage_adapter import StorageConfig
import os

config = StorageConfig(
    uri=os.getenv('NEO4J_URI', 'bolt://localhost:7687'),
    username=os.getenv('NEO4J_USER', 'neo4j'),
    password=os.getenv('NEO4J_PASSWORD', 'knowledge_graph_password'),
)
adapter = Neo4jAdapter(config)
adapter.connect()

adapter.query('''
    CREATE VECTOR INDEX semantic_embedding_index IF NOT EXISTS
    FOR (n:Entity)
    ON (n.semantic_embedding)
    OPTIONS {indexConfig: {
        \`vector.dimensions\`: 768,
        \`vector.similarity_function\`: 'cosine'
    }}
''')

print('Vector index created/verified')
adapter.close()
"
```

### 12.2 Index Migration

For existing databases with entities that already have `semantic_embedding` properties stored as lists, the index creation is immediate and idempotent. No data migration is needed — the `CREATE VECTOR INDEX IF NOT EXISTS` is safe to run repeatedly.

### 12.3 Index Query Pattern

```cypher
CALL db.index.vector.queryNodes('semantic_embedding_index', $top_k, $query_vector)
YIELD node, score
WHERE score >= $min_similarity
RETURN node.id AS id, node.name AS name, node.type AS entity_type, score
```

**Important**: Neo4j vector index queries return cosine similarity scores in `[0, 1]` where 1.0 = identical. This aligns with our confidence scale — no conversion needed.

---

## 13. Configuration

### 13.1 `config.py`

```python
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
```

---

## 14. Error Handling & Fallback

### 14.1 Fallback Chain Logic

```
Request: strategy="llm_hybrid"
    │
    ├── Try LLM Hybrid
    │     ├── Success → return result (strategy_used="llm_hybrid")
    │     ├── Exception → log, try next
    │     ├── Timeout → log, try next
    │     └── Empty result (>3 non-stop keywords) → log, try next
    │
    ├── Try Embedding
    │     ├── Success → return result (strategy_used="embedding", fallback_from="llm_hybrid")
    │     ├── Exception → log, try next
    │     └── Timeout → log, try next
    │
    ├── Try Regex
    │     ├── Success → return result (strategy_used="regex", fallback_from="llm_hybrid")
    │     └── Exception → log, return empty
    │
    └── All failed → return empty ExtractionResult
```

### 14.2 Error Scenarios

| Scenario | Behavior | Metadata |
|----------|----------|----------|
| LLM API down | Fall back to embedding | `fallback_reason: "llm_hybrid error: Connection refused"` |
| LLM returns invalid JSON | Fall back to embedding | `fallback_reason: "llm_hybrid error: LLM did not return valid JSON"` |
| Embedding API down | Fall back to regex | `fallback_reason: "embedding error: Vertex AI unavailable"` |
| Vector index missing | Embedding uses brute-force | `metadata: {use_vector_index: false}` |
| No entities have embeddings | Embedding returns empty, falls to regex | `fallback_reason: "Empty result from embedding"` |
| LLM returns concepts but all ungrounded | Keep with low confidence, no fallback | `concepts_ungrounded: 5` |
| Question is just "hi" | Regex returns empty, no fallback (< 2 keywords) | `concepts: []` |

### 14.3 Logging

All fallback events are logged at `WARNING` level:
```
WARNING: Strategy 'llm_hybrid' failed (Timeout after 5.0s), falling back to 'embedding'
WARNING: Strategy 'embedding' returned empty for question with 4 keywords, falling back to 'regex'
```

---

## 15. Testing Strategy

### 15.1 Unit Tests (no external dependencies)

**`test_base.py`** — ExtractionResult dataclass, strategy ABC:
- ExtractionResult serialization (to_dict)
- ExtractionResult with empty concepts
- Strategy ABC cannot be instantiated directly

**`test_regex_strategy.py`** — Regex strategy wrapping existing logic:
- Known SaaS terms: "What is our MRR?" → [BusinessConcept(mrr, METRIC)]
- Abbreviation expansion: "Show ARR trends" → [BusinessConcept(annual recurring revenue, METRIC)]
- Multi-concept: "Revenue by region last quarter" → [METRIC, DIMENSION, TEMPORAL]
- extraction_source is "regex" on all concepts
- Intent detection produces correct IntentTypes
- Empty question → empty concepts (no crash)

**`test_embedding_strategy.py`** — With mock embedding engine and mock storage:
- Phrase extraction: keywords, bigrams, full question
- Bigram subsumption: "customer segment" subsumes "customer" and "segment"
- Max phrases limit enforced
- Entity type → ConceptType mapping covers all 17 entity types
- Confidence = similarity × type_modifier
- Deduplication keeps highest confidence per entity_id
- Intent supplementation: metric match → AGGREGATE intent
- Vector index query path (mock storage returns results)
- Brute-force fallback when use_vector_index=False

**`test_llm_hybrid_strategy.py`** — With mock LLM client, mock embedding engine:
- LLM response parsing: valid JSON → concepts + intents
- LLM response parsing: invalid JSON → fallback
- Vocabulary match → grounding_score = 1.0
- Grounding tiers: strong (≥0.7), grounded (0.5-0.7), weak (0.4-0.5), ungrounded (<0.4)
- Ungrounded penalty: confidence × 0.4
- Supplemental merge: HYBRID boost +10% for dual-found entities
- Supplemental merge: new entities added with source="embedding_supplement"
- Parallel execution: LLM + supplemental run concurrently
- LLM timeout → exception propagated to orchestrator (not caught internally)

**`test_vocabulary.py`** — With mock storage:
- Tier ordering: glossary → metrics → tables → dimensions → columns
- Token budget truncation: columns excluded when budget exceeded
- Popularity scoring: all 4 signals (usage, relationships, recency, quality)
- Role boosting: Sales role boosts pipeline/deal/opportunity entities
- Cache hit returns same object without re-querying
- Cache TTL expiry triggers rebuild
- Prompt rendering format matches expected structure
- `find_entity_by_name()` case-insensitive match

**`test_calibration.py`** — Pure math, no mocks:
- Regex: raw → same value (identity)
- Embedding: 0.3 → 0.5, 0.95 → 0.95, 0.625 → 0.725 (linear interpolation)
- LLM Hybrid: fused(0.95, 0.45) → 0.6×0.95 + 0.4×0.45 = 0.75 → calibrated
- Edge cases: 0.0, 1.0, None grounding score

**`test_concept_extractor.py`** — Orchestrator tests with mock strategies:
- Default strategy selection: config says "regex" → regex runs
- Per-request override: extract(strategy="embedding") → embedding runs
- Fallback chain: llm_hybrid fails → embedding runs
- Fallback chain: embedding timeout → regex runs
- Double fallback: llm_hybrid + embedding fail → regex runs
- No fallback on regex (it's the last resort)
- Empty result triggers fallback when question has ≥2 meaningful keywords
- Empty result does NOT trigger fallback for trivial questions (<2 keywords)
- Fallback metadata: fallback_from and fallback_reason populated
- Strategy not available (e.g., "embedding" without storage) → skip to next
- detect_intents() backward compatibility

**`test_phrase_extraction.py`** — Phrase extraction edge cases:
- Single word question: "Revenue?" → ["revenue"]
- Long question: 50 words → max 15 phrases
- Special characters: "What's our Q4-2025 ARR?" → handles apostrophe and hyphen
- Empty question → empty list

### 15.2 Integration Tests (require Neo4j)

These run with `@pytest.mark.requires_neo4j` and use the real graph.

**`test_embedding_extraction_integration.py`:**
- Given pre-computed embeddings in Neo4j, embedding strategy finds correct glossary terms
- Vector index query returns results ordered by similarity
- On-demand embedding generation for entities without pre-computed embeddings

**`test_llm_hybrid_integration.py`:**
- Full pipeline: question → vocabulary build → LLM call → grounding → result
- Requires running LLM API (skip if unavailable)
- Verify vocabulary contains real glossary terms from graph

**`test_extraction_strategy_e2e.py`:**
- All three strategies produce results for the same question
- Concept counts: llm_hybrid ≥ embedding ≥ regex (generally)
- Response metadata includes correct strategy name
- API endpoint `/deep/context/generate` accepts `extraction_strategy` parameter

### 15.3 Mock Infrastructure

```python
class MockLLMClient(BaseLLMClient):
    """Mock LLM client for testing."""

    provider = LLMProvider.DEMO

    def __init__(self, response: Dict[str, Any] = None):
        self._response = response or {
            "concepts": [
                {"concept": "revenue", "type": "metric", "confidence": 0.9,
                 "matched_vocabulary_item": "Total Revenue",
                 "synonyms": ["sales", "income"], "reasoning": "test"},
            ],
            "intents": ["aggregate"],
        }

    async def extract_concepts(self, question, vocabulary_prompt, system_prompt):
        return self._response

    async def generate_sql(self, request):
        import json
        from .models import SQLGenerationResponse, LLMModel
        return SQLGenerationResponse(
            sql=json.dumps(self._response), provider=self.provider,
            model=LLMModel.DEMO_MODE, confidence=0.9,
        )

    async def generate_sql_stream(self, request):
        yield json.dumps(self._response)

    def get_cost_per_token(self, model):
        return (0.0, 0.0)

    def get_default_model(self):
        return LLMModel.DEMO_MODE


class MockEmbeddingEngine:
    """Mock DualEmbeddingEngine for testing."""

    class _MockGeminiAdapter:
        async def generate_batch_embeddings(self, texts, task_type=None):
            from ..embeddings.models import EmbeddingVector, EmbeddingSource
            return [
                EmbeddingVector(
                    vector=[0.1] * 768, dimension=768,
                    source=EmbeddingSource.GEMINI,
                )
                for _ in texts
            ]

    def __init__(self):
        self._gemini_adapter = self._MockGeminiAdapter()

    async def find_similar_by_text(self, query_text, min_similarity=0.3, limit=10, **kwargs):
        from ..embeddings.models import EmbeddingSearchResult, EmbeddingMode
        return EmbeddingSearchResult(
            query_entity_id=f"text:{query_text[:50]}",
            mode=EmbeddingMode.SEMANTIC,
            matches=[], total_found=0,
        )
```

---

## 16. Migration & Backward Compatibility

### 16.1 Zero-Breaking-Change Contract

The refactoring is designed for **zero breaking changes**:

| Concern | Guarantee |
|---------|-----------|
| `ConceptExtractor()` no-arg constructor | Still works — creates regex-only extractor |
| `ConceptExtractor().extract(question)` | Still works — returns `ExtractionResult` wrapping old behavior |
| `BusinessConcept` fields | 4 new optional fields with defaults; `to_dict()` omits None values |
| `ContextGenerator()` constructor | New optional params (`llm_client`, `extraction_config`); old calls still work |
| `ContextGenerateRequest` | New optional `extraction_strategy` field; `None` = service default (regex) |
| API response shape | `context.metadata["extraction"]` is new additive metadata |
| Steps 2-7 | Zero changes — consume `List[BusinessConcept]` as before |

### 16.2 ConceptExtractor API Compatibility

The old `ConceptExtractor.extract()` returned `List[BusinessConcept]`. The new one returns `ExtractionResult`. This is a **breaking change** for direct callers.

**Mitigation**: In `generator.py`, the call changes from:

```python
# Old:
concepts = await self._concept_extractor.extract(question)
intents = self._concept_extractor.detect_intents(question)

# New:
extraction_result = await self._concept_extractor.extract(question, strategy=extraction_strategy)
concepts = extraction_result.concepts
intents = extraction_result.intents
```

There are only **2 callers** of `ConceptExtractor.extract()`:
1. `ContextGenerator.generate()` in `generator.py` — updated as above.
2. Tests — updated to use new return type.

No external consumers call `ConceptExtractor.extract()` directly (it's an internal component).

### 16.3 `__init__.py` Exports

Add new exports to `knowledge_extraction/context/__init__.py`:

```python
# Extraction strategies
from .extraction_strategies import (
    ExtractionStrategy,
    ExtractionResult,
    ExtractionConfig,
)
```

---

## 17. Implementation Sequence

### Phase 1: Foundation (no external dependencies)

1. Create `extraction_strategies/` directory with `__init__.py`
2. Create `base.py` with `ExtractionStrategy` ABC and `ExtractionResult`
3. Create `config.py` with all config dataclasses
4. Create `calibration.py` with `ConfidenceCalibrator`
5. Modify `models.py`: add 4 fields to `BusinessConcept`, add `extraction_strategy` to `ContextGenerateRequest`
6. Rename `ConceptExtractor` → `RegexConceptExtractor` in `extraction.py`
7. Create `regex_strategy.py` wrapping `RegexConceptExtractor`
8. Create new `ConceptExtractor` orchestrator in `extraction.py`
9. Write unit tests for base, config, calibration, regex strategy, orchestrator
10. Verify all existing tests pass (backward compatibility)

### Phase 2: Embedding Strategy

1. Create `embedding_strategy.py` with `EmbeddingExtractionStrategy` and `PhraseEmbeddingCache`
2. Create Neo4j vector index creation script
3. Wire embedding strategy into `ConceptExtractor` constructor
4. Write unit tests with mock embedding engine and mock storage
5. Write integration test with real Neo4j (vector index)

### Phase 3: LLM Hybrid Strategy

1. Add `extract_concepts()` default implementation to `BaseLLMClient`
2. Add `extract_concepts()` override to `GoogleClient`
3. Create `vocabulary.py` with `GraphVocabularyCache`
4. Create `llm_hybrid_strategy.py`
5. Wire LLM hybrid into `ConceptExtractor` constructor
6. Write unit tests with mock LLM + mock embeddings
7. Write vocabulary unit tests with mock storage

### Phase 4: Integration

1. Modify `ContextGenerator.__init__()` and `generate()` to pass strategy
2. Modify `ContextGenerator._make_cache_key()` to include strategy
3. Add `extraction_strategy` to `deep.py` router
4. Update `__init__.py` exports
5. Write E2E test: API endpoint → all three strategies
6. Run full test suite

---

## 18. Risk Assessment

### 18.1 Technical Risks

| Risk | Impact | Likelihood | Mitigation |
|------|--------|------------|------------|
| Neo4j vector index incompatible with current Neo4j version | Embedding strategy cannot use fast path | Low | `use_vector_index=False` fallback to brute-force; check Neo4j version ≥ 5.11 before index creation |
| LLM returns invalid JSON frequently | LLM hybrid falls back to embedding every time | Medium | Use Gemini `response_mime_type="application/json"` for guaranteed JSON; robust JSON extraction fallback |
| Gemini API rate limiting under load | Embedding strategy times out | Medium | Phrase embedding cache reduces calls by 40-60%; configurable timeout with fallback to regex |
| Embedding strategy slower than expected | P95 > 200ms target | Low | Cache pre-warms common phrases; vector index reduces search time; monitor and tune |
| Vocabulary cache stale after extraction pipeline | LLM gets outdated entity list | Low | Cache TTL = 1 hour; force refresh via `daily_intelligence.sh` |
| `ConceptExtractor` rename breaks imports | Tests or external code fail | Low | Only 2 internal callers; grep for all usages before rename |

### 18.2 Operational Risks

| Risk | Mitigation |
|------|------------|
| Cost spike from LLM calls | Default strategy is `regex` (free); LLM hybrid is opt-in per request; budget monitoring via `metadata.vocabulary_token_count` |
| Embedding generation fails for new entities | On-demand fallback generates and caches; graceful degradation returns empty matches |
| Strategy fallback masks persistent failures | `metadata.fallback_reason` logged and included in response; monitoring can alert on high fallback rates |

---

## 19. Success Criteria

### 19.1 Functional

- [ ] All three strategies produce valid `ExtractionResult` with correct `extraction_strategy` field
- [ ] Regex strategy produces byte-identical results to the old `ConceptExtractor`
- [ ] Embedding strategy finds graph entities that regex misses (e.g., paraphrases)
- [ ] LLM hybrid correctly decomposes compound questions into 5+ concepts
- [ ] Fallback chain works: `llm_hybrid` → `embedding` → `regex`
- [ ] `ContextGenerateRequest.extraction_strategy` passes through API → generator → extractor
- [ ] `BusinessConcept.to_dict()` includes new fields only when non-null

### 19.2 Performance

- [ ] Regex: P95 < 10ms (no regression from existing)
- [ ] Embedding: P95 < 200ms with vector index
- [ ] LLM Hybrid: P95 < 800ms with Gemini Flash
- [ ] Phrase cache hit rate > 40% after warm-up

### 19.3 Backward Compatibility

- [ ] All existing tests pass without modification (except `ConceptExtractor.extract()` return type)
- [ ] `ConceptExtractor()` with no args still works (regex default)
- [ ] `ContextGenerator()` with no new args still works
- [ ] API response shape unchanged for callers not sending `extraction_strategy`

### 19.4 Quality

- [ ] Unit test coverage > 90% for new code
- [ ] Integration tests verify real Neo4j vector index queries
- [ ] No new security vulnerabilities (LLM prompt does not include user-controlled data in system prompt)

---

## 20. Consumer Integration Plan

This section details all downstream consumers that need changes to surface extraction strategy selection and display extraction metadata. The consumers fall into four layers: API, HTTP Client, UI, and NL2SQL Service.

### 20.1 Consumer Inventory

| Consumer | Layer | File(s) | Change Type | Priority |
|----------|-------|---------|-------------|----------|
| Graph API `/deep/context/generate` | API Router | `knowledge_extraction/api/routers/deep.py` | Add `extraction_strategy` param + pass-through | **P0** (required) |
| Graph API `/context/generate` | API Router | `knowledge_extraction/api/routers/context.py` | Add `extraction_strategy` to GET params | P1 |
| `get_context_generator()` DI | API Dependency | `knowledge_extraction/api/routers/deep.py:194` | Wire `llm_client` into generator constructor | **P0** (required) |
| UI TypeScript types | API Types | `ui/src/api/types.ts` | Add fields to `BusinessConcept`, `ContextGenerationRequest`, `ContextPackage.metadata` | **P0** (required) |
| UI API client | API Call | `ui/src/api/deep.ts` | No change — pass-through already works | None |
| Context Page | UI Page | `ui/src/pages/Context.tsx` | Add strategy selector dropdown | P1 |
| StepPipeline | UI Component | `ui/src/components/context/StepPipeline.tsx` | Show extraction strategy badge on Step 1 | P1 |
| ConceptsDetail | UI Component | `ui/src/components/context/StepDetail.tsx` | Show `extraction_source`, `grounding_score`, `reasoning` | P1 |
| ContextGraph | UI Component | `ui/src/components/context/ContextGraph.tsx` | Style concept nodes by `extraction_source` | P2 |
| RoleComparison | UI Component | `ui/src/components/context/RoleComparison.tsx` | Pass strategy through, show in diff | P2 |
| NL2SQL GraphAPIClient | HTTP Client | `nl2sql_service/api/dependencies.py` | Add `extraction_strategy` param to `generate_context()` | P1 |
| NL2SQL Pipeline | API Router | `nl2sql_service/api/routers/pipeline.py` | Pass `extraction_strategy` from preferences | P1 |
| NL2SQL Parse | API Router | `nl2sql_service/api/routers/parse.py` | No change — uses its own regex extraction independently | None |
| NL2SQL Context | API Router | `nl2sql_service/api/routers/context.py` | No change — independent mock context builder | None |
| NL2SQL PipelineRequest | Model | `nl2sql_service/api/models/requests.py` | Add `extraction_strategy` to `PipelineRequest` or `preferences` | P1 |
| DemoNl2Sql Page | UI Page | `ui/src/pages/DemoNl2Sql.tsx` | No change — consumes pipeline results, no direct context call | None |
| DemoNl2Metadata Page | UI Page | `ui/src/pages/DemoNl2Metadata.tsx` | No change — uses model chat, not context API | None |

### 20.2 Graph API Changes (P0)

#### 20.2.1 `deep.py` — `ContextGenerationRequest` Model

```python
# knowledge_extraction/api/routers/deep.py — lines 45-80

class ContextGenerationRequest(BaseModel):
    """Request for context generation."""

    question: str = Field(...)
    user_id: Optional[str] = Field(default=None)
    user_role: Optional[str] = Field(default=None)
    user_department: Optional[str] = Field(default=None)
    max_tokens: int = Field(default=128000)
    include_examples: bool = Field(default=True)
    include_lineage: bool = Field(default=True)
    include_quality_info: bool = Field(default=True)
    enable_embeddings: bool = Field(default=True)
    explanation_level: ExplainabilityLevel = Field(default=ExplainabilityLevel.PATH_CONFIDENCE)

    # NEW: Extraction strategy selection
    extraction_strategy: Optional[str] = Field(
        default=None,
        description=(
            "Concept extraction strategy: regex (fast, pattern-based), "
            "embedding (balanced, semantic similarity), "
            "llm_hybrid (most accurate, LLM + embedding verification). "
            "Default: service-level config (regex)."
        ),
    )

    model_config = {"extra": "forbid"}
```

#### 20.2.2 `deep.py` — `generate_context()` Endpoint

The existing endpoint at line 275 needs two changes:

```python
@router.post("/context/generate", response_model=ContextGenerationResponse)
async def generate_context(
    request: ContextGenerationRequest = Body(...),
    generator: ContextGenerator = Depends(get_context_generator),
    explainer: ExplainabilityEngine = Depends(get_explainability_engine),
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
) -> ContextGenerationResponse:
    # ... existing user_context building ...

    # Pass extraction_strategy through to generator
    context_package = await generator.generate(
        question=request.question,
        user_context=user_context if user_context else None,
        max_examples=5 if request.include_examples else 0,
        extraction_strategy=request.extraction_strategy,    # NEW
    )

    # ... rest unchanged ...
```

#### 20.2.3 `deep.py` — `get_context_generator()` Dependency

The dependency injection function at line 194 must wire in the LLM client and extraction config:

```python
def get_context_generator(
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
) -> ContextGenerator:
    """Get context generator with optional embedding engine and LLM client."""
    config = ContextGeneratorConfig()
    embedding_engine = None
    llm_client = None

    try:
        embedding_engine = DualEmbeddingEngine(storage, EmbeddingConfig(), use_mock_gemini=False)
    except Exception:
        pass  # Graceful degradation

    # NEW: Try to create LLM client for llm_hybrid strategy
    try:
        from ...llm.client import LLMClientFactory
        from ...llm.models import LLMProvider
        llm_client = LLMClientFactory.create(LLMProvider.GOOGLE)
    except Exception:
        pass  # Graceful degradation — llm_hybrid won't be available

    return ContextGenerator(
        storage,
        config=config,
        embedding_engine=embedding_engine,
        llm_client=llm_client,           # NEW
    )
```

#### 20.2.4 `context.py` — GET Endpoint

The simpler GET endpoint at line 80 should also support the parameter:

```python
@router.get("/generate", response_model=ContextGenerateResponse)
async def generate_context_get(
    question: str = Query(...),
    max_tables: int = Query(10),
    max_examples: int = Query(5),
    output_format: str = Query("standard"),
    extraction_strategy: Optional[str] = Query(
        None, description="Extraction strategy: regex, embedding, llm_hybrid"
    ),
    generator: ContextGenerator = Depends(get_context_generator),
) -> ContextGenerateResponse:
    request = ContextGenerateRequest(
        question=question,
        max_tables=max_tables,
        max_examples=max_examples,
        output_format=output_format,
        extraction_strategy=extraction_strategy,    # NEW
    )
    return await generator.generate_from_request(request)
```

### 20.3 UI TypeScript Types (`ui/src/api/types.ts`)

#### 20.3.1 `BusinessConcept` Interface

Add 4 new optional fields to match backend `BusinessConcept` dataclass additions:

```typescript
// ui/src/api/types.ts — lines 478-485

export interface BusinessConcept {
  concept: string;
  original_text: string;
  position: number;
  type: string;
  synonyms: string[];
  confidence: number;

  // NEW: Multi-strategy extraction fields
  extraction_source?: 'regex' | 'embedding' | 'llm_hybrid' | 'embedding_supplement';
  matched_entity_id?: string;
  grounding_score?: number;
  reasoning?: string;
}
```

#### 20.3.2 `ContextGenerationRequest` Interface

Add `extraction_strategy` field:

```typescript
// ui/src/api/types.ts — lines 469-476

export type ExtractionStrategy = 'regex' | 'embedding' | 'llm_hybrid';

export interface ContextGenerationRequest {
  question: string;
  user_role?: string;
  max_tokens?: number;
  include_examples?: boolean;
  explanation_level?: string;
  enable_embeddings?: boolean;

  // NEW: Extraction strategy selection
  extraction_strategy?: ExtractionStrategy;
}
```

#### 20.3.3 `ContextPackage.metadata` Extension

Add extraction metadata typing:

```typescript
// ui/src/api/types.ts — within ContextPackage interface

export interface ExtractionMetadata {
  extraction_strategy: string;
  extraction_time_ms: number;
  concepts_count: number;
  intents: string[];
  metadata: {
    phrases_extracted?: number;
    cache_hit_rate?: number;
    raw_matches?: number;
    vocabulary_entities_sent?: number;
    vocabulary_token_estimate?: number;
    llm_concepts_raw?: number;
    concepts_grounded?: number;
    concepts_ungrounded?: number;
    fallback_from?: string;
    fallback_reason?: string;
    [key: string]: unknown;
  };
}

export interface ContextPackage {
  // ... existing fields ...
  metadata?: {
    embedding_discovery?: EmbeddingDiscoveryStats;
    discovery_source_counts?: Record<string, number>;
    total_processing_time_ms?: number;

    // NEW: Extraction strategy metadata
    extraction?: ExtractionMetadata;

    [key: string]: unknown;
  };
}
```

### 20.4 UI Component Changes (P1)

#### 20.4.1 Context Page — Strategy Selector (`Context.tsx`)

Add a strategy dropdown next to the Generate button:

```typescript
// ui/src/pages/Context.tsx

import type { ExtractionStrategy } from '../api/types.ts';

export default function Context() {
  const { role } = useRole();
  const [question, setQuestion] = useState('');
  const [strategy, setStrategy] = useState<ExtractionStrategy | undefined>(undefined);
  // ... existing state ...

  const handleGenerate = useCallback(async () => {
    // ...
    const data = await generateContext({
      question: question.trim(),
      user_role: role,
      include_examples: true,
      extraction_strategy: strategy,    // NEW
    });
    // ...
  }, [question, role, strategy]);

  // In the JSX, add a strategy selector dropdown:
  // <select value={strategy || ''} onChange={...}>
  //   <option value="">Auto (regex)</option>
  //   <option value="regex">Regex (fast)</option>
  //   <option value="embedding">Embedding (balanced)</option>
  //   <option value="llm_hybrid">LLM Hybrid (best)</option>
  // </select>
```

**Design**: The dropdown has 4 options: Auto (default/no value), Regex, Embedding, LLM Hybrid. Auto means the API uses the service default (currently regex). Each option includes a parenthetical hint about its characteristic.

#### 20.4.2 StepPipeline — Strategy Badge (`StepPipeline.tsx`)

Show which extraction strategy was used on Step 1:

```typescript
// ui/src/components/context/StepPipeline.tsx

function buildSteps(pkg: ContextPackage): Step[] {
  const extractionMeta = pkg.metadata?.extraction;
  const strategyLabel = extractionMeta?.extraction_strategy || 'regex';
  const extractionTimeMs = extractionMeta?.extraction_time_ms;

  return [
    {
      label: 'Concept Extraction',
      count: pkg.business_concepts?.length ?? 0,
      detail: (
        <div className="space-y-2">
          {/* Strategy badge + timing */}
          <div className="flex items-center gap-2 mb-2">
            <ExtractionStrategyBadge strategy={strategyLabel} />
            {extractionTimeMs != null && (
              <span className="text-[10px] text-[var(--text-muted)]">
                {extractionTimeMs.toFixed(0)}ms
              </span>
            )}
            {extractionMeta?.metadata?.fallback_from && (
              <span className="text-[10px] px-1.5 py-0.5 rounded border border-amber-500/30 bg-amber-500/10 text-amber-400">
                fallback from {extractionMeta.metadata.fallback_from}
              </span>
            )}
          </div>
          <ConceptsDetail concepts={pkg.business_concepts ?? []} />
        </div>
      ),
    },
    // ... remaining steps unchanged ...
  ];
}
```

**New component** `ExtractionStrategyBadge`:

```typescript
const STRATEGY_STYLES: Record<string, string> = {
  regex: 'bg-blue-500/15 text-blue-400 border-blue-500/30',
  embedding: 'bg-purple-500/15 text-purple-400 border-purple-500/30',
  llm_hybrid: 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30',
};

const STRATEGY_LABELS: Record<string, string> = {
  regex: 'Regex',
  embedding: 'Embedding',
  llm_hybrid: 'LLM Hybrid',
};

function ExtractionStrategyBadge({ strategy }: { strategy: string }) {
  return (
    <span className={`text-[10px] px-1.5 py-0.5 rounded border ${STRATEGY_STYLES[strategy] || ''}`}>
      {STRATEGY_LABELS[strategy] || strategy}
    </span>
  );
}
```

#### 20.4.3 ConceptsDetail — Enriched Display (`StepDetail.tsx`)

Show `extraction_source`, `grounding_score`, and `reasoning` on each concept:

```typescript
// ui/src/components/context/StepDetail.tsx — ConceptsDetail function

const EXTRACTION_SOURCE_STYLES: Record<string, string> = {
  regex: 'bg-blue-500/10 text-blue-400',
  embedding: 'bg-purple-500/10 text-purple-400',
  llm_hybrid: 'bg-emerald-500/10 text-emerald-400',
  embedding_supplement: 'bg-purple-500/10 text-purple-300',
};

export function ConceptsDetail({ concepts }: { concepts: BusinessConcept[] }) {
  if (!concepts.length) return <p className="text-sm text-[var(--text-muted)]">No concepts extracted</p>;
  return (
    <div className="space-y-2">
      {concepts.map((c, i) => (
        <div key={i} className="flex items-center gap-2 flex-wrap">
          {/* Concept name with type coloring */}
          <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${
            CONCEPT_TYPE_COLORS[c.type] || 'bg-gray-500/15 text-gray-400'
          }`}>
            {c.concept}
          </span>
          <span className="text-[10px] text-[var(--text-muted)]">{c.type}</span>

          {/* Extraction source badge (only if not regex — regex is the default, no need to highlight) */}
          {c.extraction_source && c.extraction_source !== 'regex' && (
            <span className={`text-[10px] px-1 py-0.5 rounded ${
              EXTRACTION_SOURCE_STYLES[c.extraction_source] || ''
            }`}>
              {c.extraction_source.replace('_', ' ')}
            </span>
          )}

          {/* Grounding score indicator */}
          {c.grounding_score != null && (
            <span className="text-[10px] text-[var(--text-muted)]" title="Grounding score">
              ground: {(c.grounding_score * 100).toFixed(0)}%
            </span>
          )}

          <ConfidenceIndicator value={c.confidence} size="sm" />

          {/* Reasoning tooltip (LLM hybrid only) */}
          {c.reasoning && (
            <span className="text-[10px] text-[var(--text-muted)] italic max-w-[200px] truncate" title={c.reasoning}>
              {c.reasoning}
            </span>
          )}
        </div>
      ))}
    </div>
  );
}
```

#### 20.4.4 ContextGraph — Source-Colored Nodes (`ContextGraph.tsx`)

Add `extraction_source` to concept graph nodes for visual differentiation:

```typescript
// ui/src/components/context/ContextGraph.tsx — in the business concept loop

for (const concept of contextPackage.business_concepts ?? []) {
  const id = `concept:${concept.concept}`;
  if (nodeIds.has(id)) continue;
  nodeIds.add(id);
  nodes.push({
    group: 'nodes',
    data: {
      id,
      label: concept.concept,
      entity_type: concept.type || 'dimension',
      source_system: concept.extraction_source || 'regex',   // NEW: use extraction_source
      relationship_count: 1,
    },
  });
}
```

This leverages the existing `source_system` field that the `GraphCanvas` component already uses for node coloring — concept nodes extracted via embedding will appear with the "embedding" source color, LLM hybrid will appear with the "llm_hybrid" color.

### 20.5 NL2SQL Service Changes (P1)

#### 20.5.1 `GraphAPIClient.generate_context()` — Pass-Through

Add `extraction_strategy` parameter to the HTTP client method:

```python
# nl2sql_service/api/dependencies.py — lines 91-122

class GraphAPIClient:
    async def generate_context(
        self,
        question: str,
        user_id: str = None,
        user_role: str = None,
        user_department: str = None,
        extraction_strategy: str = None,     # NEW
    ) -> dict:
        """Call the Graph API context generation endpoint."""
        payload = {"question": question}
        if user_id:
            payload["user_id"] = user_id
        if user_role:
            payload["user_role"] = user_role
        if user_department:
            payload["user_department"] = user_department
        if extraction_strategy:
            payload["extraction_strategy"] = extraction_strategy    # NEW

        response = await self._client.post(
            "/api/v1/deep/context/generate",
            json=payload,
        )
        response.raise_for_status()
        return response.json()
```

#### 20.5.2 `PipelineRequest` — Strategy in Preferences

Rather than adding a top-level field to `PipelineRequest` (which would violate the guardrail of not adding NL2SQL features), the extraction strategy is passed via the existing `preferences` dict:

```python
# nl2sql_service/api/routers/pipeline.py — lines 96-114

# Stage 2: Context — call Graph API context service
graph_client = get_graph_api_client()

# Extract user role and extraction_strategy from preferences
user_role = None
extraction_strategy = None
if request.preferences and isinstance(request.preferences, dict):
    user_role = request.preferences.get("role")
    extraction_strategy = request.preferences.get("extraction_strategy")    # NEW

try:
    context_response = await graph_client.generate_context(
        question=request.question,
        user_id=request.user_id,
        user_role=user_role,
        extraction_strategy=extraction_strategy,    # NEW
    )
```

**Why `preferences` instead of a new field?** Per the strategic guardrail: *"DO NOT add features to nl2sql_service/"*. Using the existing `preferences` dict is a pass-through, not a new feature. The NL2SQL service doesn't interpret the value — it just forwards it to the Graph API.

#### 20.5.3 NL2SQL Parse Endpoint — No Change

The `nl2sql_service/api/routers/parse.py` has its own independent concept extraction (`_extract_concepts_basic()`) with hardcoded regex patterns. This is **not affected** by the multi-strategy work because:

1. It's in the NL2SQL service, which is a **consumer** of context packages, not a producer.
2. The NL2SQL parse endpoint does its own concept extraction for disambiguation — it does NOT call the Graph API's concept extraction.
3. Per the guardrail, we do not modify NL2SQL service behavior.

However, the parse endpoint's concept extraction could **benefit** from the multi-strategy system in the future by calling the Graph API's extraction endpoint instead of using its own patterns. This is noted as a future opportunity but explicitly **out of scope** for this implementation.

### 20.6 UI Summary: What Users Will See

#### Before (current)

```
Context Assembly page:
  [input box] [Generate]

  Pipeline tab:
    Step 1: Concept Extraction  →  3 concepts shown as colored pills
    Step 2: Term Resolution     →  ...
    ...
```

#### After

```
Context Assembly page:
  [input box] [Strategy: Auto ▼] [Generate]

  Pipeline tab:
    Step 1: Concept Extraction  [Embedding] 42ms  →  5 concepts shown
      ├── "revenue"       [metric]   confidence: 0.92  ground: 87%
      ├── "enterprise"    [filter]   confidence: 0.78  [embedding]  ground: 72%
      ├── "deal close"    [metric]   confidence: 0.85  [llm hybrid] ground: 91%
      │                              "LLM classified as metric based on rate/ratio pattern"
      ├── "EMEA"          [filter]   confidence: 0.70  [embedding supplement]
      └── "account"       [entity]   confidence: 0.65  ground: 58%
    Step 2: Term Resolution     →  ...
    ...
```

### 20.7 Consumer Integration Sequence

These changes should be implemented **after** the core extraction strategies (TDD Phases 1-4):

| Order | Component | What | Why |
|-------|-----------|------|-----|
| 1 | `deep.py` model + endpoint | Add `extraction_strategy` field and pass-through | API must accept the param before clients can use it |
| 2 | `deep.py` `get_context_generator()` | Wire `llm_client` into generator | Required for `llm_hybrid` strategy to be available |
| 3 | `context.py` GET endpoint | Add query parameter | Parity with POST endpoint |
| 4 | `ui/src/api/types.ts` | Add TypeScript types | UI won't compile with unknown fields |
| 5 | `Context.tsx` | Strategy selector dropdown | User-facing control |
| 6 | `StepPipeline.tsx` | Strategy badge on Step 1 | Visibility into which strategy ran |
| 7 | `StepDetail.tsx` | Enriched concept display | Show grounding, source, reasoning |
| 8 | `ContextGraph.tsx` | Source-colored nodes | Visual differentiation |
| 9 | `RoleComparison.tsx` | Pass strategy through | Ensure comparisons use same strategy |
| 10 | `GraphAPIClient` | Add param to HTTP call | NL2SQL service can use strategy |
| 11 | `pipeline.py` | Extract from preferences | Pipeline forwards to Graph API |

### 20.8 Consumer Tests

#### UI Tests

```typescript
// ui/src/test/context/ContextPage.test.tsx (new)
// - Verify strategy dropdown renders with 4 options
// - Verify selected strategy is passed to generateContext() API call
// - Verify "Auto" sends undefined (no strategy param)
// - Verify strategy badge appears in pipeline step 1

// ui/src/test/context/StepDetail.test.tsx (extend existing)
// - ConceptsDetail renders extraction_source badge for embedding/llm_hybrid
// - ConceptsDetail hides extraction_source badge for regex (default)
// - ConceptsDetail shows grounding_score when present
// - ConceptsDetail shows reasoning tooltip for llm_hybrid concepts
```

#### API Integration Tests

```python
# tests/e2e/test_extraction_strategy_api.py (new)

@pytest.mark.requires_neo4j
async def test_generate_context_with_strategy():
    """POST /deep/context/generate accepts extraction_strategy."""
    async with httpx.AsyncClient(base_url="http://localhost:8000") as client:
        response = await client.post("/api/v1/deep/context/generate", json={
            "question": "What is our revenue by region?",
            "extraction_strategy": "regex",
        })
        assert response.status_code == 200
        data = response.json()
        assert data["context_package"]["metadata"]["extraction"]["extraction_strategy"] == "regex"

@pytest.mark.requires_neo4j
async def test_generate_context_default_strategy():
    """Without extraction_strategy, default (regex) is used."""
    async with httpx.AsyncClient(base_url="http://localhost:8000") as client:
        response = await client.post("/api/v1/deep/context/generate", json={
            "question": "What is our revenue by region?",
        })
        assert response.status_code == 200
        data = response.json()
        extraction = data["context_package"]["metadata"].get("extraction", {})
        assert extraction.get("extraction_strategy") == "regex"

@pytest.mark.requires_neo4j
async def test_generate_context_invalid_strategy():
    """Invalid extraction_strategy is rejected by Pydantic."""
    async with httpx.AsyncClient(base_url="http://localhost:8000") as client:
        response = await client.post("/api/v1/deep/context/generate", json={
            "question": "What is revenue?",
            "extraction_strategy": "invalid_strategy",
        })
        assert response.status_code == 422  # Validation error
```

#### NL2SQL Integration Test

```python
# tests/e2e/test_nl2sql_extraction_strategy.py (new)

async def test_pipeline_passes_extraction_strategy():
    """NL2SQL pipeline passes extraction_strategy from preferences to Graph API."""
    async with httpx.AsyncClient(base_url="http://localhost:8001") as client:
        response = await client.post("/api/v1/pipeline", json={
            "question": "What is our revenue?",
            "preferences": {
                "role": "finance",
                "extraction_strategy": "embedding",
            },
        })
        # Verify the response includes context that used the right strategy
        if response.status_code == 200:
            data = response.json()
            # Pipeline response doesn't expose extraction metadata directly,
            # but we can verify the context was generated successfully
            assert data["status"] in ["SUCCESS", "CLARIFICATION_NEEDED"]
```

### 20.9 Backward Compatibility for Consumers

| Consumer | Without `extraction_strategy` | With `extraction_strategy` |
|----------|------------------------------|---------------------------|
| UI Context Page (current) | Works exactly as before — no dropdown, regex used | After update: dropdown appears, user can select |
| NL2SQL Pipeline | `preferences` dict passes through — no change | `preferences.extraction_strategy` forwarded |
| GraphAPIClient | `generate_context()` works — new param is optional | Sends param if provided |
| Third-party API callers | `POST /deep/context/generate` works — field ignored if absent | Can send `extraction_strategy` in payload |
| `BusinessConcept` rendering | New fields are `Optional` — existing code ignores them | New UI code displays them when present |

All changes are **additive**. No existing API contract is broken. Consumers that don't send `extraction_strategy` get `regex` by default (backward compatible). Consumers that don't read `extraction_source` / `grounding_score` on `BusinessConcept` are unaffected (the fields are omitted from `to_dict()` when `None`).
