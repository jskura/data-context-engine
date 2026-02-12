"""
Unit tests for Context Assembly Pipeline fixes (Issue #20).

Tests cover:
- Fix 1: Concept synonym preservation (_normalize_concept returns both forms)
- Fix 2: Glossary-to-semantic bridge (2-hop traversal via dbt_model)
- All downstream matching locations that now use synonyms
"""

import pytest
from unittest.mock import MagicMock
from typing import List

from knowledge_extraction.context.extraction import RegexConceptExtractor
from knowledge_extraction.context.models import (
    BusinessConcept,
    ColumnInfo,
    ColumnRole,
    ConceptType,
    GlossaryTermMatch,
    JoinCondition,
    JoinPath,
    MatchType,
    MetricDefinition,
    TableRecommendation,
)
from knowledge_extraction.context.packaging import ContextPackager, PackagingConfig
from knowledge_extraction.context.subgraph import SubgraphExtractor
from knowledge_extraction.context.traversal import (
    GraphTraverser,
    TraversalConfig,
    ExampleQueryFinder,
)


# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def extractor():
    return RegexConceptExtractor()


@pytest.fixture
def mock_storage():
    storage = MagicMock()
    storage.query = MagicMock(return_value=[])
    storage.is_connected = MagicMock(return_value=True)
    return storage


@pytest.fixture
def traverser(mock_storage):
    return GraphTraverser(
        storage=mock_storage,
        config=TraversalConfig(),
        hybrid_search=None,
    )


# ==============================================================================
# Fix 1: _normalize_concept returns synonyms
# ==============================================================================


class TestNormalizeConcept:
    """Test that _normalize_concept returns (normalized, synonyms) tuple."""

    def test_abbreviation_returns_tuple(self, extractor):
        """Abbreviation should return expanded form + synonyms list."""
        normalized, synonyms = extractor._normalize_concept("arr")
        assert normalized == "annual recurring revenue"
        assert "arr" in synonyms
        assert "annual recurring revenue" in synonyms

    def test_non_abbreviation_returns_tuple(self, extractor):
        """Non-abbreviation should return lowercase + self as synonym."""
        normalized, synonyms = extractor._normalize_concept("revenue")
        assert normalized == "revenue"
        assert "revenue" in synonyms

    def test_all_abbreviations_produce_synonyms(self, extractor):
        """Every abbreviation in the mapping should produce at least 2 synonyms."""
        for abbrev in extractor.ABBREVIATIONS:
            normalized, synonyms = extractor._normalize_concept(abbrev)
            assert len(synonyms) >= 2, f"{abbrev} should have at least 2 synonyms"
            assert abbrev in synonyms, f"{abbrev} should be in its own synonyms"
            assert normalized in synonyms, f"Normalized form should be in synonyms"
            assert normalized != abbrev, f"{abbrev} should expand to something different"

    def test_mrr_synonyms(self, extractor):
        """MRR should expand and include abbreviation."""
        normalized, synonyms = extractor._normalize_concept("mrr")
        assert normalized == "monthly recurring revenue"
        assert "mrr" in synonyms
        assert "monthly recurring revenue" in synonyms
        # Should also include significant words
        assert "monthly" in synonyms
        assert "revenue" in synonyms

    def test_clv_synonyms(self, extractor):
        """CLV should expand and include abbreviation."""
        normalized, synonyms = extractor._normalize_concept("clv")
        assert normalized == "customer lifetime value"
        assert "clv" in synonyms
        assert "customer lifetime value" in synonyms

    def test_case_insensitive(self, extractor):
        """Normalization should be case insensitive."""
        normalized, synonyms = extractor._normalize_concept("ARR")
        assert normalized == "annual recurring revenue"
        assert "arr" in synonyms

    def test_whitespace_handling(self, extractor):
        """Extra whitespace should be collapsed."""
        normalized, synonyms = extractor._normalize_concept("  arr  ")
        assert normalized == "annual recurring revenue"

    def test_non_abbreviation_preserves_text(self, extractor):
        """Non-abbreviation should return lowercased text."""
        normalized, synonyms = extractor._normalize_concept("Customer Segment")
        assert normalized == "customer segment"
        assert "customer segment" in synonyms


# ==============================================================================
# Fix 1: BusinessConcept.synonyms populated by extraction
# ==============================================================================


class TestConceptExtractionSynonyms:
    """Test that extracted concepts have synonyms populated."""

    @pytest.mark.asyncio
    async def test_arr_extraction_has_synonyms(self, extractor):
        """ARR in a question should produce a concept with synonyms."""
        concepts = await extractor.extract("What is my ARR per customer segment?")
        arr_concepts = [c for c in concepts if "arr" in c.concept or "annual" in c.concept]
        assert len(arr_concepts) >= 1
        arr = arr_concepts[0]
        assert len(arr.synonyms) >= 2
        assert "arr" in arr.synonyms

    @pytest.mark.asyncio
    async def test_non_abbreviation_has_synonyms(self, extractor):
        """Non-abbreviation concepts should still have synonyms (at least self)."""
        concepts = await extractor.extract("Show revenue by region")
        for concept in concepts:
            assert len(concept.synonyms) >= 1, f"{concept.concept} should have at least 1 synonym"

    @pytest.mark.asyncio
    async def test_metric_abbreviation_synonyms(self, extractor):
        """Metric abbreviations (CLV, MRR, ARPU) should have expanded synonyms."""
        concepts = await extractor.extract("What is the CLV for our users?")
        clv_concepts = [c for c in concepts if "lifetime" in c.concept or "clv" in c.synonyms]
        assert len(clv_concepts) >= 1
        clv = clv_concepts[0]
        assert "clv" in clv.synonyms
        assert "customer lifetime value" in clv.synonyms

    @pytest.mark.asyncio
    async def test_temporal_abbreviation_synonyms(self, extractor):
        """Temporal abbreviations (YTD, MTD) should have synonyms."""
        concepts = await extractor.extract("Show YTD sales")
        ytd_concepts = [c for c in concepts if c.type == ConceptType.TEMPORAL]
        assert len(ytd_concepts) >= 1
        ytd = ytd_concepts[0]
        assert "ytd" in ytd.synonyms
        assert "year to date" in ytd.synonyms

    @pytest.mark.asyncio
    async def test_synonyms_in_to_dict(self, extractor):
        """Synonyms should be included in to_dict() output."""
        concepts = await extractor.extract("What is my ARR?")
        arr_concepts = [c for c in concepts if "arr" in c.synonyms]
        assert len(arr_concepts) >= 1
        data = arr_concepts[0].to_dict()
        assert "synonyms" in data
        assert "arr" in data["synonyms"]


# ==============================================================================
# Fix 1: _match_glossary_terms searches all concept forms
# ==============================================================================


class TestGlossaryMatchingSynonyms:
    """Test that glossary matching searches all synonym forms."""

    @pytest.mark.asyncio
    async def test_glossary_matches_on_abbreviation(self, mock_storage):
        """When concept is 'annual recurring revenue', should also search 'arr'."""
        # Setup: exact match on "arr" returns a glossary term
        def query_side_effect(query_str, params):
            term = params.get("term", "")
            if term == "arr":
                return [{
                    "id": "glossary:arr",
                    "name": "ARR",
                    "definition": "Annual Recurring Revenue",
                    "sql_expression": "SUM(arr_amount)",
                    "related_terms": [],
                }]
            return []

        mock_storage.query.side_effect = query_side_effect

        traverser = GraphTraverser(storage=mock_storage, hybrid_search=None)
        concepts = [
            BusinessConcept(
                concept="annual recurring revenue",
                original_text="ARR",
                position=0,
                type=ConceptType.METRIC,
                confidence=0.95,
                synonyms=["arr", "annual recurring revenue", "annual", "recurring", "revenue"],
            )
        ]

        matches = await traverser._match_glossary_terms(concepts)
        assert len(matches) >= 1
        assert any(m.term_name == "ARR" for m in matches)

    @pytest.mark.asyncio
    async def test_glossary_deduplicates_across_forms(self, mock_storage):
        """Should not return duplicates when multiple forms match same term."""
        def query_side_effect(query_str, params):
            term = params.get("term", "")
            if term in ("arr", "annual recurring revenue"):
                return [{
                    "id": "glossary:arr",
                    "name": "ARR",
                    "definition": "Annual Recurring Revenue",
                    "sql_expression": None,
                    "related_terms": [],
                }]
            return []

        mock_storage.query.side_effect = query_side_effect

        traverser = GraphTraverser(storage=mock_storage, hybrid_search=None)
        concepts = [
            BusinessConcept(
                concept="annual recurring revenue",
                original_text="ARR",
                position=0,
                type=ConceptType.METRIC,
                confidence=0.95,
                synonyms=["arr", "annual recurring revenue"],
            )
        ]

        matches = await traverser._match_glossary_terms(concepts)
        # Should only have 1 match, not 2
        ids = [m.term_id for m in matches]
        assert ids.count("glossary:arr") == 1


# ==============================================================================
# Fix 1: _column_matches_concept uses synonyms
# ==============================================================================


class TestColumnMatchesConcept:
    """Test that column matching uses all synonym forms."""

    def test_matches_on_abbreviation_synonym(self, traverser):
        """Column 'arr_amount' should match concept with 'arr' synonym."""
        col = ColumnInfo(
            canonical_id="test:col",
            name="arr_amount",
            data_type="FLOAT64",
        )
        concept = BusinessConcept(
            concept="annual recurring revenue",
            original_text="ARR",
            position=0,
            type=ConceptType.METRIC,
            confidence=0.95,
            synonyms=["arr", "annual recurring revenue"],
        )
        assert traverser._column_matches_concept(col, concept) is True

    def test_no_match_without_synonyms(self, traverser):
        """Without synonyms, 'annual recurring revenue' should NOT match 'arr_amount'."""
        col = ColumnInfo(
            canonical_id="test:col",
            name="arr_amount",
            data_type="FLOAT64",
        )
        concept = BusinessConcept(
            concept="annual recurring revenue",
            original_text="ARR",
            position=0,
            type=ConceptType.METRIC,
            confidence=0.95,
            synonyms=[],  # Empty synonyms
        )
        # "annual recurring revenue" does not substring-match "arr_amount"
        assert traverser._column_matches_concept(col, concept) is False

    def test_matches_on_normalized_form(self, traverser):
        """Column 'revenue' should match concept with 'revenue' in synonyms."""
        col = ColumnInfo(
            canonical_id="test:col",
            name="revenue",
            data_type="FLOAT64",
        )
        concept = BusinessConcept(
            concept="annual recurring revenue",
            original_text="ARR",
            position=0,
            type=ConceptType.METRIC,
            confidence=0.95,
            synonyms=["arr", "annual recurring revenue", "revenue"],
        )
        assert traverser._column_matches_concept(col, concept) is True

    def test_matches_description_via_synonym(self, traverser):
        """Column description containing synonym should match."""
        col = ColumnInfo(
            canonical_id="test:col",
            name="amount",
            data_type="FLOAT64",
            description="ARR amount for the period",
        )
        concept = BusinessConcept(
            concept="annual recurring revenue",
            original_text="ARR",
            position=0,
            type=ConceptType.METRIC,
            confidence=0.95,
            synonyms=["arr", "annual recurring revenue"],
        )
        assert traverser._column_matches_concept(col, concept) is True


# ==============================================================================
# Fix 1: _mark_relevant_columns uses synonyms (packaging.py)
# ==============================================================================


class TestMarkRelevantColumnsSynonyms:
    """Test that column relevance marking uses synonyms."""

    def test_column_marked_relevant_via_synonym(self):
        """Column matching a synonym should be marked relevant."""
        packager = ContextPackager(PackagingConfig(prune_columns=True))

        table = TableRecommendation(
            canonical_id="test:table",
            name="fct_arr",
            description=None,
            relevance_score=0.9,
            relevance_reason="test",
            columns=[
                ColumnInfo(
                    canonical_id="test:col:arr_amount",
                    name="arr_amount",
                    data_type="FLOAT64",
                ),
            ],
        )

        concepts = [
            BusinessConcept(
                concept="annual recurring revenue",
                original_text="ARR",
                position=0,
                type=ConceptType.METRIC,
                confidence=0.95,
                synonyms=["arr", "annual recurring revenue"],
            ),
        ]

        packager._mark_relevant_columns([table], concepts, [], None)
        assert table.columns[0].is_relevant is True

    def test_column_not_marked_without_synonyms(self):
        """Without synonyms, 'annual recurring revenue' should not match 'arr_amount'."""
        packager = ContextPackager(PackagingConfig(prune_columns=True))

        table = TableRecommendation(
            canonical_id="test:table",
            name="fct_arr",
            description=None,
            relevance_score=0.9,
            relevance_reason="test",
            columns=[
                ColumnInfo(
                    canonical_id="test:col:arr_amount",
                    name="arr_amount",
                    data_type="FLOAT64",
                ),
            ],
        )

        concepts = [
            BusinessConcept(
                concept="annual recurring revenue",
                original_text="ARR",
                position=0,
                type=ConceptType.METRIC,
                confidence=0.95,
                synonyms=[],  # Empty
            ),
        ]

        packager._mark_relevant_columns([table], concepts, [], None)
        assert table.columns[0].is_relevant is False


# ==============================================================================
# Fix 1: SubgraphExtractor focus detection uses synonyms
# ==============================================================================


class TestSubgraphFocusSynonyms:
    """Test that subgraph focus detection uses synonyms."""

    def test_focus_detection_with_synonyms(self):
        """Concepts with synonyms should still detect focus correctly."""
        extractor = SubgraphExtractor()

        table = TableRecommendation(
            canonical_id="test:fct_arr",
            name="fct_arr",
            description=None,
            relevance_score=0.9,
            relevance_reason="test",
            columns=[],
        )

        concepts = [
            BusinessConcept(
                concept="annual recurring revenue",
                original_text="ARR",
                position=0,
                type=ConceptType.METRIC,
                confidence=0.95,
                synonyms=["arr", "annual recurring revenue"],
            ),
        ]

        subgraph = extractor.extract(
            tables=[table],
            join_paths=[],
            metric_definitions=[],
            concepts=concepts,
        )
        # High relevance table should be in focus
        assert "test:fct_arr" in subgraph.focus_node_ids


# ==============================================================================
# Fix 1: ExampleQueryFinder uses synonyms
# ==============================================================================


class TestExampleQueryFinderSynonyms:
    """Test that example query finder uses all synonym forms."""

    def test_relevance_uses_synonyms(self, mock_storage):
        """Relevance calculation should match on synonym forms."""
        finder = ExampleQueryFinder(storage=mock_storage)

        concepts = [
            BusinessConcept(
                concept="annual recurring revenue",
                original_text="ARR",
                position=0,
                type=ConceptType.METRIC,
                confidence=0.95,
                synonyms=["arr", "annual recurring revenue"],
            ),
        ]

        example = {
            "keywords": ["arr", "revenue"],
            "tables_used": [],
            "verified": True,
            "success_rate": 0.9,
        }

        score = finder._calculate_example_relevance(example, concepts, [])
        # "arr" is in synonyms and in example keywords, so overlap should be > 0
        assert score > 0


# ==============================================================================
# Fix 2: Glossary-to-Semantic Bridge (2-hop traversal)
# ==============================================================================


class TestGlossarySemanticBridge:
    """Test the 2-hop bridge query in _find_semantic_definitions."""

    @pytest.mark.asyncio
    async def test_bridge_discovers_semantic_model(self, mock_storage):
        """Bridge query should discover semantic_model via glossary→dbt_model←semantic_model."""

        def query_side_effect(query_str, params):
            # Bridge query: glossary → dbt_model ← semantic_model
            if "model.type" in query_str and "BASED_ON" in query_str:
                return [{
                    "id": "semantic:arr",
                    "name": "arr",
                    "type": "dbt_semantic_model",
                    "definition": "ARR semantic model",
                    "sql_expression": None,
                    "calculation": None,
                }]

            # Direct glossary → semantic entity (returns nothing)
            if "g.id IN $term_ids" in query_str and "model.type" not in query_str:
                return []

            # Concept name search
            if "toLower(s.name) IN $names" in query_str:
                return []

            # Child entity discovery
            if "sm.id IN $sm_ids" in query_str:
                return [{
                    "id": "measure:arr_amount",
                    "name": "arr_amount",
                    "type": "dbt_measure",
                    "definition": None,
                    "sql_expression": "SUM(arr_amount)",
                    "calculation": None,
                }]

            return []

        mock_storage.query.side_effect = query_side_effect

        traverser = GraphTraverser(storage=mock_storage, hybrid_search=None)

        concepts = [
            BusinessConcept(
                concept="annual recurring revenue",
                original_text="ARR",
                position=0,
                type=ConceptType.METRIC,
                confidence=0.95,
                synonyms=["arr", "annual recurring revenue"],
            ),
        ]

        glossary_matches = [
            GlossaryTermMatch(
                term_id="glossary:arr",
                term_name="ARR",
                definition="Annual Recurring Revenue",
                match_type=MatchType.EXACT,
                match_confidence=1.0,
            ),
        ]

        semantic_entities = await traverser._find_semantic_definitions(
            concepts, glossary_matches
        )

        # Should find the semantic model via bridge
        sm_entities = [e for e in semantic_entities if e.get("type") == "dbt_semantic_model"]
        assert len(sm_entities) >= 1
        assert sm_entities[0]["name"] == "arr"

    @pytest.mark.asyncio
    async def test_bridge_discovers_child_entities(self, mock_storage):
        """After finding semantic model via bridge, should discover its children."""
        def query_side_effect(query_str, params):
            # Direct query returns nothing
            if "g.id IN $term_ids" in query_str and "model.type" not in query_str and "child" not in query_str:
                return []

            # Bridge query returns semantic model
            if "model.type" in query_str and "BASED_ON" in query_str:
                return [{
                    "id": "semantic:arr",
                    "name": "arr",
                    "type": "dbt_semantic_model",
                    "definition": None,
                    "sql_expression": None,
                    "calculation": None,
                }]

            # Concept name search
            if "toLower(s.name) IN $names" in query_str:
                return []

            # Child entity discovery from semantic model
            if "sm.id IN $sm_ids" in query_str:
                return [
                    {
                        "id": "measure:arr_amount",
                        "name": "arr_amount",
                        "type": "dbt_measure",
                        "definition": None,
                        "sql_expression": "SUM(arr_amount)",
                        "calculation": None,
                    },
                    {
                        "id": "metric:total_arr",
                        "name": "total_arr",
                        "type": "dbt_metric",
                        "definition": "Total ARR",
                        "sql_expression": None,
                        "calculation": None,
                    },
                    {
                        "id": "dim:customer_segment",
                        "name": "customer_segment",
                        "type": "dbt_dimension",
                        "definition": None,
                        "sql_expression": None,
                        "calculation": None,
                    },
                ]

            return []

        mock_storage.query.side_effect = query_side_effect

        traverser = GraphTraverser(storage=mock_storage, hybrid_search=None)

        concepts = [
            BusinessConcept(
                concept="annual recurring revenue",
                original_text="ARR",
                position=0,
                type=ConceptType.METRIC,
                confidence=0.95,
                synonyms=["arr", "annual recurring revenue"],
            ),
        ]

        glossary_matches = [
            GlossaryTermMatch(
                term_id="glossary:arr",
                term_name="ARR",
                definition="Annual Recurring Revenue",
                match_type=MatchType.EXACT,
                match_confidence=1.0,
            ),
        ]

        semantic_entities = await traverser._find_semantic_definitions(
            concepts, glossary_matches
        )

        # Should find semantic model + its children
        entity_types = {e.get("type") for e in semantic_entities}
        assert "dbt_semantic_model" in entity_types
        assert "dbt_measure" in entity_types
        assert "dbt_metric" in entity_types
        assert "dbt_dimension" in entity_types

        # Verify specific entities
        names = {e.get("name") for e in semantic_entities}
        assert "arr" in names
        assert "arr_amount" in names
        assert "total_arr" in names
        assert "customer_segment" in names

    @pytest.mark.asyncio
    async def test_no_duplicate_entities(self, mock_storage):
        """Entities found by both direct and bridge queries should be deduplicated."""
        def query_side_effect(query_str, params):
            # Direct query returns the semantic model
            if "g.id IN $term_ids" in query_str and "model.type" not in query_str and "child" not in query_str:
                return [{
                    "id": "semantic:arr",
                    "name": "arr",
                    "type": "dbt_semantic_model",
                    "definition": None,
                    "sql_expression": None,
                    "calculation": None,
                }]

            # Bridge also returns the same semantic model
            if "model.type" in query_str and "BASED_ON" in query_str:
                return [{
                    "id": "semantic:arr",
                    "name": "arr",
                    "type": "dbt_semantic_model",
                    "definition": None,
                    "sql_expression": None,
                    "calculation": None,
                }]

            # Concept name search
            if "toLower(s.name) IN $names" in query_str:
                return []

            # Child discovery
            if "sm.id IN $sm_ids" in query_str:
                return []

            return []

        mock_storage.query.side_effect = query_side_effect

        traverser = GraphTraverser(storage=mock_storage, hybrid_search=None)

        concepts = [
            BusinessConcept(
                concept="annual recurring revenue",
                original_text="ARR",
                position=0,
                type=ConceptType.METRIC,
                confidence=0.95,
                synonyms=["arr"],
            ),
        ]

        glossary_matches = [
            GlossaryTermMatch(
                term_id="glossary:arr",
                term_name="ARR",
                definition="Annual Recurring Revenue",
                match_type=MatchType.EXACT,
                match_confidence=1.0,
            ),
        ]

        semantic_entities = await traverser._find_semantic_definitions(
            concepts, glossary_matches
        )

        # Should not have duplicates
        ids = [e.get("id") for e in semantic_entities]
        assert ids.count("semantic:arr") == 1

    @pytest.mark.asyncio
    async def test_concept_name_search_uses_synonyms(self, mock_storage):
        """Direct concept name search should include synonym forms."""
        captured_params = {}

        def query_side_effect(query_str, params):
            if "toLower(s.name) IN $names" in query_str:
                captured_params.update(params)
                return []
            return []

        mock_storage.query.side_effect = query_side_effect

        traverser = GraphTraverser(storage=mock_storage, hybrid_search=None)

        concepts = [
            BusinessConcept(
                concept="annual recurring revenue",
                original_text="ARR",
                position=0,
                type=ConceptType.METRIC,
                confidence=0.95,
                synonyms=["arr", "annual recurring revenue", "revenue"],
            ),
        ]

        await traverser._find_semantic_definitions(concepts, [])

        # The names parameter should include all forms
        names = captured_params.get("names", [])
        assert "arr" in names
        assert "annual recurring revenue" in names
        assert "revenue" in names

    @pytest.mark.asyncio
    async def test_same_as_bridge_discovers_semantic_model(self, mock_storage):
        """SAME_AS bridge: glossary → table ↔ SAME_AS ↔ dbt_model ← semantic_model."""

        def query_side_effect(query_str, params):
            # Direct glossary → semantic (returns nothing)
            if "g.id IN $term_ids" in query_str and "model.type" not in query_str and "child" not in query_str:
                return []

            # 2-hop bridge (returns nothing — no direct dbt_model link)
            if "model.type" in query_str and "BASED_ON" in query_str and "SAME_AS" not in query_str:
                return []

            # SAME_AS bridge (this is the path that works)
            if "SAME_AS" in query_str and "BASED_ON" in query_str:
                return [{
                    "id": "semantic:arr",
                    "name": "arr",
                    "type": "dbt_semantic_model",
                    "definition": "ARR semantic model",
                    "sql_expression": None,
                    "calculation": None,
                }]

            # Concept name search
            if "toLower(s.name) IN $names" in query_str:
                return []

            # Child entity discovery
            if "sm.id IN $sm_ids" in query_str:
                return []

            return []

        mock_storage.query.side_effect = query_side_effect

        traverser = GraphTraverser(storage=mock_storage, hybrid_search=None)

        concepts = [
            BusinessConcept(
                concept="annual recurring revenue",
                original_text="ARR",
                position=0,
                type=ConceptType.METRIC,
                confidence=0.95,
                synonyms=["arr", "annual recurring revenue"],
            ),
        ]

        glossary_matches = [
            GlossaryTermMatch(
                term_id="glossary:arr",
                term_name="ARR",
                definition="Annual Recurring Revenue",
                match_type=MatchType.EXACT,
                match_confidence=1.0,
            ),
        ]

        semantic_entities = await traverser._find_semantic_definitions(
            concepts, glossary_matches
        )

        # Should find the semantic model via SAME_AS bridge
        sm_entities = [e for e in semantic_entities if e.get("type") == "dbt_semantic_model"]
        assert len(sm_entities) >= 1
        assert sm_entities[0]["name"] == "arr"

    @pytest.mark.asyncio
    async def test_bridge_query_failure_non_fatal(self, mock_storage):
        """Bridge query failure should not break the pipeline."""
        call_count = 0

        def query_side_effect(query_str, params):
            nonlocal call_count
            call_count += 1

            # Direct query succeeds
            if "g.id IN $term_ids" in query_str and "model.type" not in query_str and "child" not in query_str:
                return [{
                    "id": "direct:result",
                    "name": "direct_entity",
                    "type": "dbt_metric",
                    "definition": None,
                    "sql_expression": None,
                    "calculation": None,
                }]

            # Bridge query fails
            if "model.type" in query_str and "BASED_ON" in query_str:
                raise Exception("Neo4j connection error")

            # Concept name search
            if "toLower(s.name) IN $names" in query_str:
                return []

            return []

        mock_storage.query.side_effect = query_side_effect

        traverser = GraphTraverser(storage=mock_storage, hybrid_search=None)

        concepts = [
            BusinessConcept(
                concept="test", original_text="test",
                position=0, type=ConceptType.METRIC,
                confidence=0.9, synonyms=["test"],
            ),
        ]

        glossary_matches = [
            GlossaryTermMatch(
                term_id="glossary:test",
                term_name="Test",
                definition="Test term",
                match_type=MatchType.EXACT,
                match_confidence=1.0,
            ),
        ]

        # Should not raise - bridge failure is caught
        result = await traverser._find_semantic_definitions(concepts, glossary_matches)
        assert len(result) >= 1
        assert result[0]["name"] == "direct_entity"


# ==============================================================================
# End-to-end: ARR per customer segment scenario
# ==============================================================================


class TestARRScenario:
    """Test the full 'ARR per customer segment' scenario with both fixes."""

    @pytest.mark.asyncio
    async def test_arr_concept_extraction(self, extractor):
        """Step 1: Extract concepts from 'What is my ARR per customer segment?'"""
        concepts = await extractor.extract("What is my ARR per customer segment?")

        # Should find ARR as a metric with synonyms
        arr_concepts = [c for c in concepts if c.type == ConceptType.METRIC]
        assert len(arr_concepts) >= 1
        arr = arr_concepts[0]
        assert arr.concept == "annual recurring revenue"
        assert "arr" in arr.synonyms

        # Should find segment as a dimension
        dim_concepts = [c for c in concepts if c.type == ConceptType.DIMENSION]
        assert len(dim_concepts) >= 1
        segment_found = any("segment" in c.concept for c in dim_concepts)
        assert segment_found

    @pytest.mark.asyncio
    async def test_arr_glossary_match_via_abbreviation(self, mock_storage):
        """Step 2: Glossary should match via 'arr' abbreviation synonym."""
        # The glossary has "ARR" as a term name
        def query_side_effect(query_str, params):
            term = params.get("term", "")
            if term == "arr":
                return [{
                    "id": "glossary:arr",
                    "name": "ARR",
                    "definition": "Annual Recurring Revenue - total subscription value",
                    "sql_expression": "SUM(arr_amount)",
                    "related_terms": ["MRR", "Revenue"],
                }]
            return []

        mock_storage.query.side_effect = query_side_effect

        traverser = GraphTraverser(storage=mock_storage, hybrid_search=None)
        concepts = [
            BusinessConcept(
                concept="annual recurring revenue",
                original_text="ARR",
                position=0,
                type=ConceptType.METRIC,
                confidence=0.95,
                synonyms=["arr", "annual recurring revenue", "annual", "recurring", "revenue"],
            ),
        ]

        matches = await traverser._match_glossary_terms(concepts)
        assert len(matches) >= 1
        assert matches[0].term_name == "ARR"
        assert matches[0].sql_expression == "SUM(arr_amount)"
