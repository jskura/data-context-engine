"""Tests for Step 1.5 (concept-driven semantic search) and Step 6.8 (reranking).

See docs/tdd/CONCEPT_SEARCH_RERANKING_TDD.md for design specification.
"""
import asyncio
import pytest
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
from unittest.mock import AsyncMock, MagicMock, patch

from knowledge_extraction.context.generator import (
    ContextGenerator,
    ContextGeneratorConfig,
    RerankConfig,
)
from knowledge_extraction.context.models import (
    BusinessConcept,
    ColumnInfo,
    ConceptType,
    DiscoverySource,
    EmbeddingDiscoveryResult,
    GlossaryTermMatch,
    JoinPath,
    MatchType,
    SemanticMapping,
    TableRecommendation,
)
from knowledge_extraction.context.traversal import TraversalResult


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_concept(name, concept_type=ConceptType.METRIC, synonyms=None, confidence=0.9):
    return BusinessConcept(
        concept=name,
        original_text=name,
        position=0,
        type=concept_type,
        confidence=confidence,
        synonyms=synonyms or [name],
    )


def _make_table(canonical_id, name, score=0.7, source=DiscoverySource.KEYWORD,
                columns=None, description=None, discovery_sources=None):
    return TableRecommendation(
        canonical_id=canonical_id,
        name=name,
        description=description or f"Table {name}",
        relevance_score=score,
        relevance_reason="test",
        columns=columns or [],
        discovery_source=source,
        discovery_sources=discovery_sources or [],
    )


def _make_mapping(concept_name, model_refs=None, col_refs=None, confidence=0.9):
    return SemanticMapping(
        concept=_make_concept(concept_name),
        glossary_term=None,
        sql_expression=None,
        column_references=col_refs or [],
        model_references=model_refs or [],
        confidence=confidence,
    )


@pytest.fixture
def mock_storage():
    storage = MagicMock()
    storage.query = MagicMock(return_value=[])
    return storage


@pytest.fixture
def mock_embedding_engine():
    engine = AsyncMock()
    return engine


def _make_generator(storage, embedding_engine=None, rerank_config=None):
    config = ContextGeneratorConfig(
        enable_embedding_discovery=True,
        rerank_config=rerank_config or RerankConfig(),
    )
    return ContextGenerator(
        storage=storage,
        pathfinder=None,
        embedding_engine=embedding_engine,
        config=config,
    )


# ===========================================================================
# Step 1.5: Build Search Phrases
# ===========================================================================

class TestBuildConceptSearchPhrases:

    def test_concept_name_used_directly(self):
        """No type-context suffixes — just the normalized name."""
        concepts = [_make_concept("monthly recurring revenue", ConceptType.METRIC)]
        phrases = ContextGenerator._build_concept_search_phrases(concepts)
        assert "monthly recurring revenue" in phrases
        # Should NOT have "metric measure" suffix
        assert not any("metric" in p for p in phrases if p != "monthly recurring revenue")

    def test_synonym_added_as_extra_phrase(self):
        concepts = [_make_concept(
            "monthly recurring revenue",
            synonyms=["mrr", "monthly recurring revenue", "revenue"],
        )]
        phrases = ContextGenerator._build_concept_search_phrases(concepts)
        assert len(phrases) >= 2
        # "mrr" is only 3 chars, skipped; "revenue" should be picked
        assert any("revenue" in p for p in phrases)

    def test_short_synonyms_skipped(self):
        concepts = [_make_concept("annual recurring revenue", synonyms=["arr"])]
        phrases = ContextGenerator._build_concept_search_phrases(concepts)
        assert "arr" not in phrases

    def test_deduplication(self):
        concepts = [_make_concept("revenue"), _make_concept("revenue")]
        phrases = ContextGenerator._build_concept_search_phrases(concepts)
        assert phrases.count("revenue") == 1

    def test_max_6_phrases(self):
        concepts = [_make_concept(f"concept_{i}") for i in range(20)]
        phrases = ContextGenerator._build_concept_search_phrases(concepts)
        assert len(phrases) <= 6


# ===========================================================================
# Step 1.5: Strategy Coordination
# ===========================================================================

class TestStrategyCoordination:

    @pytest.mark.asyncio
    async def test_skipped_for_embedding_strategy(self, mock_storage, mock_embedding_engine):
        gen = _make_generator(mock_storage, mock_embedding_engine)
        concepts = [_make_concept("revenue")]
        result = await gen._discover_concepts_via_embeddings(concepts, "embedding")
        assert len(result.raw_matches) == 0
        mock_embedding_engine.find_similar_by_text.assert_not_called()

    @pytest.mark.asyncio
    async def test_skipped_for_llm_hybrid_strategy(self, mock_storage, mock_embedding_engine):
        gen = _make_generator(mock_storage, mock_embedding_engine)
        concepts = [_make_concept("revenue")]
        result = await gen._discover_concepts_via_embeddings(concepts, "llm_hybrid")
        assert len(result.raw_matches) == 0

    @pytest.mark.asyncio
    async def test_runs_for_regex_strategy(self, mock_storage, mock_embedding_engine):
        @dataclass
        class FakeSearchResult:
            matches: List[Any] = field(default_factory=list)
            search_time_ms: float = 5.0
            total_found: int = 0

        mock_embedding_engine.find_similar_by_text = AsyncMock(
            return_value=FakeSearchResult()
        )
        gen = _make_generator(mock_storage, mock_embedding_engine)
        concepts = [_make_concept("revenue")]
        result = await gen._discover_concepts_via_embeddings(concepts, "regex")
        mock_embedding_engine.find_similar_by_text.assert_called()


# ===========================================================================
# Step 1.5: Concept Enrichment (Two-Pass)
# ===========================================================================

class TestConceptEnrichment:

    def test_adds_glossary_terms_as_concepts(self):
        concepts = [_make_concept("revenue")]
        embedding_result = EmbeddingDiscoveryResult()
        embedding_result.glossary_matches = [
            GlossaryTermMatch(
                term_id="g:mrr", term_name="Monthly Recurring Revenue",
                definition="Sum of recurring charges",
                match_type=MatchType.RELATED, match_confidence=0.85,
                discovery_source=DiscoverySource.CONCEPT_EMBEDDING,
            ),
        ]
        enriched = ContextGenerator._enrich_concepts(concepts, embedding_result)
        assert len(enriched) == 2
        new_concept = enriched[1]
        assert new_concept.concept == "monthly recurring revenue"
        assert new_concept.extraction_source == "concept_embedding"
        assert new_concept.matched_entity_id == "g:mrr"

    def test_does_not_duplicate_existing_concepts(self):
        concepts = [_make_concept("revenue")]
        embedding_result = EmbeddingDiscoveryResult()
        embedding_result.glossary_matches = [
            GlossaryTermMatch(
                term_id="g:rev", term_name="Revenue",
                definition="Total sales", match_type=MatchType.RELATED,
                match_confidence=0.9,
                discovery_source=DiscoverySource.CONCEPT_EMBEDDING,
            ),
        ]
        enriched = ContextGenerator._enrich_concepts(concepts, embedding_result)
        assert len(enriched) == 1  # not duplicated

    def test_caps_at_3_new_concepts(self):
        concepts = [_make_concept("revenue")]
        embedding_result = EmbeddingDiscoveryResult()
        embedding_result.glossary_matches = [
            GlossaryTermMatch(
                term_id=f"g:{i}", term_name=f"Term {i}",
                definition=f"Def {i}", match_type=MatchType.RELATED,
                match_confidence=0.8,
                discovery_source=DiscoverySource.CONCEPT_EMBEDDING,
            )
            for i in range(10)
        ]
        enriched = ContextGenerator._enrich_concepts(concepts, embedding_result)
        assert len(enriched) == 4  # 1 original + 3 new (capped)


# ===========================================================================
# Step 1.5: Embedding Discovery
# ===========================================================================

class TestDiscoverConceptsViaEmbeddings:

    @pytest.mark.asyncio
    async def test_returns_empty_when_no_concepts(self, mock_storage, mock_embedding_engine):
        gen = _make_generator(mock_storage, mock_embedding_engine)
        result = await gen._discover_concepts_via_embeddings([], "regex")
        assert len(result.raw_matches) == 0

    @pytest.mark.asyncio
    async def test_finds_tables_via_concept_phrases(self, mock_storage, mock_embedding_engine):
        @dataclass
        class FakeMatch:
            entity_id: str = "bigquery:fct_revenue"
            entity_type: str = "table"
            name: str = "fct_revenue"
            similarity_score: float = 0.82
            properties: Dict[str, Any] = field(default_factory=lambda: {"description": "Revenue facts"})
            def to_dict(self): return {"entity_id": self.entity_id, "name": self.name}

        @dataclass
        class FakeSearchResult:
            matches: List[Any] = field(default_factory=lambda: [FakeMatch()])
            search_time_ms: float = 10.0
            total_found: int = 1

        mock_embedding_engine.find_similar_by_text = AsyncMock(
            return_value=FakeSearchResult()
        )
        gen = _make_generator(mock_storage, mock_embedding_engine)
        concepts = [_make_concept("monthly recurring revenue", synonyms=["mrr", "revenue"])]
        result = await gen._discover_concepts_via_embeddings(concepts, "regex")

        assert len(result.table_matches) == 1
        assert result.table_matches[0].discovery_source == DiscoverySource.CONCEPT_EMBEDDING

    @pytest.mark.asyncio
    async def test_deduplicates_across_concept_searches(self, mock_storage, mock_embedding_engine):
        @dataclass
        class FakeMatch:
            entity_id: str = "bigquery:fct_revenue"
            entity_type: str = "table"
            name: str = "fct_revenue"
            similarity_score: float = 0.80
            properties: Dict[str, Any] = field(default_factory=dict)
            def to_dict(self): return {"entity_id": self.entity_id}

        @dataclass
        class FakeSearchResult:
            matches: List[Any] = field(default_factory=lambda: [FakeMatch()])
            search_time_ms: float = 5.0
            total_found: int = 1

        mock_embedding_engine.find_similar_by_text = AsyncMock(
            return_value=FakeSearchResult()
        )
        gen = _make_generator(mock_storage, mock_embedding_engine)
        concepts = [
            _make_concept("revenue", synonyms=["revenue", "sales"]),
            _make_concept("monthly recurring revenue", synonyms=["mrr"]),
        ]
        result = await gen._discover_concepts_via_embeddings(concepts, "regex")
        assert len(result.table_matches) == 1  # deduplicated

    @pytest.mark.asyncio
    async def test_graceful_degradation_on_error(self, mock_storage, mock_embedding_engine):
        mock_embedding_engine.find_similar_by_text = AsyncMock(
            side_effect=RuntimeError("Embedding service down")
        )
        gen = _make_generator(mock_storage, mock_embedding_engine)
        concepts = [_make_concept("revenue")]
        result = await gen._discover_concepts_via_embeddings(concepts, "regex")
        assert len(result.table_matches) == 0

    @pytest.mark.asyncio
    async def test_parallel_execution(self, mock_storage, mock_embedding_engine):
        """All phrase searches should use asyncio.gather (tested by call count)."""
        @dataclass
        class FakeSearchResult:
            matches: List[Any] = field(default_factory=list)
            search_time_ms: float = 5.0
            total_found: int = 0

        mock_embedding_engine.find_similar_by_text = AsyncMock(
            return_value=FakeSearchResult()
        )
        gen = _make_generator(mock_storage, mock_embedding_engine)
        concepts = [
            _make_concept("revenue"),
            _make_concept("customers", ConceptType.ENTITY),
        ]
        await gen._discover_concepts_via_embeddings(concepts, "regex")
        # Should have called find_similar_by_text for each phrase
        assert mock_embedding_engine.find_similar_by_text.call_count >= 2


# ===========================================================================
# Step 6.8: Reranking — 5-Component Weighted Scoring
# ===========================================================================

class TestReranking:

    def _make_traversal(self, tables=None, join_paths=None, mappings=None, glossary=None):
        result = TraversalResult()
        result.recommended_tables = tables or []
        result.join_paths = join_paths or []
        result.semantic_mappings = mappings or []
        result.glossary_matches = glossary or []
        return result

    def test_semantic_mapping_strength_highest_for_direct_refs(self, mock_storage):
        """Table with direct column references scores semantic=1.0."""
        gen = _make_generator(mock_storage)
        t1 = _make_table("t1", "fct_revenue", score=0.7,
                         columns=[ColumnInfo(canonical_id="c1", name="amount", data_type="FLOAT")])
        t2 = _make_table("t2", "dim_other", score=0.7,
                         source=DiscoverySource.EMBEDDING)

        mapping = _make_mapping("revenue", model_refs=["t1"], col_refs=["c1"])
        traversal = self._make_traversal([t1, t2], mappings=[mapping])
        concepts = [_make_concept("revenue")]

        gen._rerank_results(traversal, concepts)

        # t1 has direct mapping, t2 doesn't
        assert t1.rerank_breakdown["semantic_mapping"] > t2.rerank_breakdown["semantic_mapping"]
        assert t1.rerank_breakdown["semantic_mapping"] == 1.0

    def test_embedding_only_table_low_semantic_score(self, mock_storage):
        gen = _make_generator(mock_storage)
        t1 = _make_table("t1", "similar_table", score=0.7, source=DiscoverySource.EMBEDDING)
        traversal = self._make_traversal([t1])
        concepts = []

        gen._rerank_results(traversal, concepts)

        assert t1.rerank_breakdown["semantic_mapping"] == 0.3

    def test_global_normalization_preserves_single_item(self, mock_storage):
        """Single table should get normalized base of 0.5 (not crash)."""
        gen = _make_generator(mock_storage)
        t1 = _make_table("t1", "fct_orders", score=0.8)
        traversal = self._make_traversal([t1])

        gen._rerank_results(traversal, [])

        assert t1.rerank_breakdown["normalized_base"] == 0.5

    def test_global_normalization_uses_global_range(self, mock_storage):
        """Normalization uses global min/max, not per-source."""
        gen = _make_generator(mock_storage)
        t1 = _make_table("t1", "high", score=1.0, source=DiscoverySource.KEYWORD)
        t2 = _make_table("t2", "low", score=0.0, source=DiscoverySource.EMBEDDING)
        traversal = self._make_traversal([t1, t2])

        gen._rerank_results(traversal, [])

        assert t1.rerank_breakdown["normalized_base"] == 1.0
        assert t2.rerank_breakdown["normalized_base"] == 0.0

    def test_multi_source_agreement(self, mock_storage):
        gen = _make_generator(mock_storage)
        t1 = _make_table("t1", "multi", score=0.7,
                         discovery_sources=[DiscoverySource.KEYWORD, DiscoverySource.EMBEDDING])
        t2 = _make_table("t2", "single", score=0.7,
                         discovery_sources=[DiscoverySource.KEYWORD])
        traversal = self._make_traversal([t1, t2])

        gen._rerank_results(traversal, [])

        assert t1.rerank_breakdown["multi_source"] > t2.rerank_breakdown["multi_source"]

    def test_concept_coverage_via_mappings(self, mock_storage):
        """Coverage should use semantic mappings, not text matching."""
        gen = _make_generator(mock_storage)
        t1 = _make_table("t1", "generic_table", score=0.7,
                         columns=[ColumnInfo(canonical_id="c1", name="id", data_type="INT")])
        t2 = _make_table("t2", "other_table", score=0.7,
                         columns=[ColumnInfo(canonical_id="c2", name="id", data_type="INT")])

        # t1 is mapped to "revenue" concept
        mapping = _make_mapping("revenue", model_refs=["t1"])
        traversal = self._make_traversal([t1, t2], mappings=[mapping])
        concepts = [_make_concept("revenue"), _make_concept("customer", ConceptType.ENTITY)]

        gen._rerank_results(traversal, concepts)

        assert "revenue" in t1.concept_coverage
        assert t1.rerank_breakdown["concept_coverage"] > t2.rerank_breakdown["concept_coverage"]

    def test_concept_coverage_fallback_to_column_name(self, mock_storage):
        """Unmapped concepts fall back to column-name matching."""
        gen = _make_generator(mock_storage)
        t1 = _make_table("t1", "fct_orders", score=0.7,
                         columns=[ColumnInfo(canonical_id="c1", name="customer_id", data_type="INT")])
        traversal = self._make_traversal([t1])
        concepts = [_make_concept("customer", ConceptType.ENTITY)]

        gen._rerank_results(traversal, concepts)

        assert "customer" in t1.concept_coverage

    def test_join_connectivity(self, mock_storage):
        gen = _make_generator(mock_storage)
        t1 = _make_table("t1", "fct_orders", score=0.7)
        t2 = _make_table("t2", "dim_products", score=0.7)
        t3 = _make_table("t3", "dim_dates", score=0.7)

        jp1 = JoinPath(tables=["t1", "t2"])
        jp2 = JoinPath(tables=["t1", "t3"])
        jp3 = JoinPath(tables=["t1", "t2"])  # t1 in 3 paths
        traversal = self._make_traversal([t1, t2, t3], [jp1, jp2, jp3])

        gen._rerank_results(traversal, [])

        assert t1.rerank_breakdown["join_connectivity"] == 1.0  # 3+ paths
        assert t2.rerank_breakdown["join_connectivity"] == 0.7  # 2 paths

    def test_score_decomposition_sums_to_rerank_score(self, mock_storage):
        gen = _make_generator(mock_storage)
        t1 = _make_table("t1", "fct_orders", score=0.7)
        traversal = self._make_traversal([t1])

        gen._rerank_results(traversal, [])

        breakdown = t1.rerank_breakdown
        rc = gen._config.rerank_config
        expected = (
            rc.weight_base_score * breakdown["normalized_base"]
            + rc.weight_semantic_mapping * breakdown["semantic_mapping"]
            + rc.weight_multi_source * breakdown["multi_source"]
            + rc.weight_concept_coverage * breakdown["concept_coverage"]
            + rc.weight_join_connectivity * breakdown["join_connectivity"]
        )
        assert abs(t1.rerank_score - round(expected, 4)) < 0.001

    def test_custom_weights_affect_ranking(self, mock_storage):
        """Different weights should produce different rankings."""
        t1 = _make_table("t1", "mapped_table", score=0.5)
        t2 = _make_table("t2", "connected_table", score=0.5)

        mapping = _make_mapping("revenue", model_refs=["t1"])
        jp = JoinPath(tables=["t2", "t3"])
        jp2 = JoinPath(tables=["t2", "t4"])
        jp3 = JoinPath(tables=["t2", "t5"])

        # Config 1: high semantic weight
        gen1 = _make_generator(mock_storage, rerank_config=RerankConfig(
            weight_semantic_mapping=0.80, weight_join_connectivity=0.05,
            weight_base_score=0.05, weight_multi_source=0.05, weight_concept_coverage=0.05,
        ))
        tr1 = TraversalResult()
        tr1.recommended_tables = [
            _make_table("t1", "mapped_table", score=0.5),
            _make_table("t2", "connected_table", score=0.5),
        ]
        tr1.semantic_mappings = [mapping]
        tr1.join_paths = [jp, jp2, jp3]
        tr1.glossary_matches = []
        gen1._rerank_results(tr1, [_make_concept("revenue")])
        # t1 should win with high semantic weight
        assert tr1.recommended_tables[0].canonical_id == "t1"

        # Config 2: high join connectivity weight
        gen2 = _make_generator(mock_storage, rerank_config=RerankConfig(
            weight_join_connectivity=0.80, weight_semantic_mapping=0.05,
            weight_base_score=0.05, weight_multi_source=0.05, weight_concept_coverage=0.05,
        ))
        tr2 = TraversalResult()
        tr2.recommended_tables = [
            _make_table("t1", "mapped_table", score=0.5),
            _make_table("t2", "connected_table", score=0.5),
        ]
        tr2.semantic_mappings = [mapping]
        tr2.join_paths = [jp, jp2, jp3]
        tr2.glossary_matches = []
        gen2._rerank_results(tr2, [_make_concept("revenue")])
        # t2 should win with high join weight
        assert tr2.recommended_tables[0].canonical_id == "t2"

    def test_disabled_reranking_is_noop(self, mock_storage):
        gen = _make_generator(mock_storage, rerank_config=RerankConfig(enabled=False))
        t1 = _make_table("t1", "test", score=0.7)
        traversal = self._make_traversal([t1])

        gen._rerank_results(traversal, [])

        assert t1.rerank_score is None  # not set
        assert t1.relevance_score == 0.7  # unchanged

    def test_empty_tables_is_noop(self, mock_storage):
        gen = _make_generator(mock_storage)
        traversal = self._make_traversal([])
        gen._rerank_results(traversal, [])
        assert traversal.recommended_tables == []

    def test_tables_sorted_by_composite_score(self, mock_storage):
        gen = _make_generator(mock_storage)
        tables = [
            _make_table("t1", "low", score=0.2),
            _make_table("t2", "high", score=0.9),
            _make_table("t3", "mid", score=0.5),
        ]
        traversal = self._make_traversal(tables)

        gen._rerank_results(traversal, [])

        scores = [t.rerank_score for t in traversal.recommended_tables]
        assert scores == sorted(scores, reverse=True)


# ===========================================================================
# Merge results source tracking
# ===========================================================================

class TestMergeResultsSourceTracking:

    def test_merge_records_sources_on_existing_table(self):
        traversal = TraversalResult()
        traversal.recommended_tables = [
            _make_table("t1", "fct_revenue", score=0.7, source=DiscoverySource.KEYWORD),
        ]
        traversal.glossary_matches = []

        embedding_result = EmbeddingDiscoveryResult()
        embedding_result.table_matches = [
            _make_table("t1", "fct_revenue", score=0.8, source=DiscoverySource.EMBEDDING),
        ]

        merged = ContextGenerator._merge_results(traversal, embedding_result)

        t = merged.recommended_tables[0]
        assert t.discovery_source == DiscoverySource.HYBRID
        assert DiscoverySource.KEYWORD in t.discovery_sources
        assert DiscoverySource.EMBEDDING in t.discovery_sources

    def test_merge_new_table_gets_source_list(self):
        traversal = TraversalResult()
        traversal.recommended_tables = []
        traversal.glossary_matches = []

        embedding_result = EmbeddingDiscoveryResult()
        embedding_result.table_matches = [
            _make_table("t2", "dim_products", score=0.6, source=DiscoverySource.CONCEPT_EMBEDDING),
        ]

        merged = ContextGenerator._merge_results(traversal, embedding_result)

        t = merged.recommended_tables[0]
        assert t.discovery_sources == [DiscoverySource.CONCEPT_EMBEDDING]


# ===========================================================================
# Model: DiscoverySource enum + serialization
# ===========================================================================

class TestModels:

    def test_concept_embedding_value(self):
        assert DiscoverySource.CONCEPT_EMBEDDING.value == "concept_embedding"

    def test_table_to_dict_includes_rerank_breakdown(self):
        t = _make_table("t1", "test")
        t.rerank_score = 0.85
        t.rerank_breakdown = {
            "normalized_base": 0.7,
            "semantic_mapping": 1.0,
            "multi_source": 0.3,
            "concept_coverage": 0.5,
            "join_connectivity": 0.4,
        }
        d = t.to_dict()
        assert d["rerank_score"] == 0.85
        assert d["rerank_breakdown"]["semantic_mapping"] == 1.0

    def test_table_to_dict_omits_empty_new_fields(self):
        t = _make_table("t1", "test")
        d = t.to_dict()
        assert "discovery_sources" not in d
        assert "concept_coverage" not in d
        assert "rerank_score" not in d
        assert "rerank_breakdown" not in d
