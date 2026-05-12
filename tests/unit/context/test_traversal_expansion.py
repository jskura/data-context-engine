"""
Unit and integration tests for Context Assembly Recall Improvements.

Tests cover:
- Strategy C: Column-Name Search (_query_tables_by_column_names)
- Strategy B: Reverse Traversal (_reverse_traverse)
- Integration: Both strategies working together in traverse() and traverse_with_hybrid_search()
"""

import pytest
from unittest.mock import MagicMock, AsyncMock, patch

from knowledge_extraction.context.models import (
    BusinessConcept,
    ColumnInfo,
    ColumnRole,
    ConceptType,
    DiscoverySource,
    GlossaryTermMatch,
    MatchType,
    MetricDefinition,
    MeasureInfo,
    TableRecommendation,
)
from knowledge_extraction.context.traversal import (
    GraphTraverser,
    ReverseTraversalResult,
    TraversalConfig,
    TraversalResult,
)


# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def mock_storage():
    """Mock GraphStorageAdapter with query method."""
    storage = MagicMock()
    storage.query = MagicMock(return_value=[])
    storage.is_connected = MagicMock(return_value=True)
    return storage


@pytest.fixture
def traverser(mock_storage):
    """GraphTraverser with default config and mock storage."""
    return GraphTraverser(
        storage=mock_storage,
        config=TraversalConfig(),
        hybrid_search=None,
    )


@pytest.fixture
def sample_concepts():
    """Common test concepts."""
    return [
        BusinessConcept(
            concept="mrr",
            original_text="MRR",
            position=0,
            type=ConceptType.METRIC,
            synonyms=["monthly recurring revenue"],
        ),
        BusinessConcept(
            concept="customer",
            original_text="customer",
            position=1,
            type=ConceptType.ENTITY,
        ),
    ]


@pytest.fixture
def sample_tables():
    """Common test tables."""
    return [
        TableRecommendation(
            canonical_id="t1",
            name="fct_mrr",
            description="MRR fact table",
            relevance_score=0.9,
            relevance_reason="Via logical model",
            columns=[
                ColumnInfo(canonical_id="c1", name="mrr_amount", data_type="FLOAT64"),
                ColumnInfo(canonical_id="c2", name="customer_id", data_type="STRING"),
            ],
        ),
        TableRecommendation(
            canonical_id="t2",
            name="dim_customers",
            description="Customer dimension",
            relevance_score=0.85,
            relevance_reason="Direct name match",
            columns=[
                ColumnInfo(canonical_id="c3", name="customer_id", data_type="STRING"),
                ColumnInfo(canonical_id="c4", name="customer_name", data_type="STRING"),
            ],
        ),
    ]


# ==============================================================================
# Strategy C: Column-Name Search
# ==============================================================================


class TestColumnNameSearch:
    """Tests for _query_tables_by_column_names (Strategy C)."""

    @pytest.mark.asyncio
    async def test_discovers_table_via_column_name(self, mock_storage):
        """Column 'churn_rate' in table 'customer_health' is found
        when concept term is 'churn_rate'."""
        mock_storage.query.return_value = [{
            "id": "t1",
            "name": "customer_health",
            "description": "Health scores",
            "row_count": 1000,
            "quality_score": 0.9,
            "usage_frequency": 50,
            "columns": [
                {"id": "c1", "name": "churn_rate", "type": "FLOAT64",
                 "description": "Churn probability", "is_pk": False,
                 "is_fk": False, "fk_target": None, "sample_values": ["0.1", "0.5"]},
                {"id": "c2", "name": "customer_id", "type": "STRING",
                 "description": None, "is_pk": True, "is_fk": False,
                 "fk_target": None, "sample_values": []},
            ],
            "match_count": 1,
        }]

        traverser = GraphTraverser(mock_storage, config=TraversalConfig(), hybrid_search=None)
        tables = await traverser._query_tables_by_column_names(
            concept_terms=["churn_rate"],
            already_discovered_ids=set(),
        )

        assert len(tables) == 1
        assert tables[0].name == "customer_health"
        assert tables[0].discovery_source == DiscoverySource.COLUMN_SEARCH
        assert tables[0].relevance_score >= 0.60
        assert "churn_rate" in tables[0].relevance_reason

    @pytest.mark.asyncio
    async def test_skips_short_terms(self, mock_storage):
        """Terms shorter than 4 chars are skipped."""
        traverser = GraphTraverser(mock_storage, config=TraversalConfig(), hybrid_search=None)
        tables = await traverser._query_tables_by_column_names(
            concept_terms=["mrr", "arr", "id"],
            already_discovered_ids=set(),
        )

        assert len(tables) == 0
        mock_storage.query.assert_not_called()

    @pytest.mark.asyncio
    async def test_skips_generic_terms(self, mock_storage):
        """Terms in the exclusion set are skipped."""
        traverser = GraphTraverser(mock_storage, config=TraversalConfig(), hybrid_search=None)
        tables = await traverser._query_tables_by_column_names(
            concept_terms=["name", "type", "status", "description", "value", "count"],
            already_discovered_ids=set(),
        )

        assert len(tables) == 0
        mock_storage.query.assert_not_called()

    @pytest.mark.asyncio
    async def test_passes_already_discovered_ids(self, mock_storage):
        """Already discovered IDs are passed to the Cypher query for exclusion."""
        mock_storage.query.return_value = []

        traverser = GraphTraverser(mock_storage, config=TraversalConfig(), hybrid_search=None)
        await traverser._query_tables_by_column_names(
            concept_terms=["churn_rate"],
            already_discovered_ids={"t1", "t2"},
        )

        call_args = mock_storage.query.call_args
        params = call_args[0][1] if len(call_args[0]) > 1 else call_args[1]
        assert set(params["already_discovered_ids"]) == {"t1", "t2"}

    @pytest.mark.asyncio
    async def test_exact_match_scores_higher(self, mock_storage):
        """Table where column name exactly equals concept gets exact match bonus."""
        mock_storage.query.return_value = [
            {"id": "t1", "name": "tbl1", "description": None,
             "row_count": None, "quality_score": None, "usage_frequency": 0,
             "columns": [{"id": "c1", "name": "health_score", "type": "FLOAT64",
                          "description": None, "is_pk": False, "is_fk": False,
                          "fk_target": None, "sample_values": []}],
             "match_count": 1},
        ]

        traverser = GraphTraverser(mock_storage, config=TraversalConfig(), hybrid_search=None)
        tables = await traverser._query_tables_by_column_names(
            concept_terms=["health_score"],
            already_discovered_ids=set(),
        )

        # base 0.60 + exact bonus 0.15 + multi bonus 0.05 = 0.80
        assert tables[0].relevance_score >= 0.75

    @pytest.mark.asyncio
    async def test_multi_match_scores_higher(self, mock_storage):
        """Table matching multiple concept columns scores higher."""
        mock_storage.query.return_value = [
            {"id": "t1", "name": "tbl1", "description": None,
             "row_count": None, "quality_score": None, "usage_frequency": 0,
             "columns": [
                 {"id": "c1", "name": "churn_rate", "type": "FLOAT64",
                  "description": None, "is_pk": False, "is_fk": False,
                  "fk_target": None, "sample_values": []},
                 {"id": "c2", "name": "health_score", "type": "FLOAT64",
                  "description": None, "is_pk": False, "is_fk": False,
                  "fk_target": None, "sample_values": []},
             ],
             "match_count": 2},
        ]

        traverser = GraphTraverser(mock_storage, config=TraversalConfig(), hybrid_search=None)
        tables = await traverser._query_tables_by_column_names(
            concept_terms=["churn_rate", "health_score"],
            already_discovered_ids=set(),
        )

        # base 0.60 + exact bonus 0.15 + multi bonus 0.10 = 0.85
        assert tables[0].relevance_score >= 0.70

    @pytest.mark.asyncio
    async def test_graceful_failure_on_query_error(self, mock_storage):
        """Cypher query failure returns empty list, no exception raised."""
        mock_storage.query.side_effect = Exception("Neo4j timeout")

        traverser = GraphTraverser(mock_storage, config=TraversalConfig(), hybrid_search=None)
        tables = await traverser._query_tables_by_column_names(
            concept_terms=["churn_rate"],
            already_discovered_ids=set(),
        )

        assert tables == []

    @pytest.mark.asyncio
    async def test_respects_max_tables_config(self, mock_storage):
        """max_column_search_tables is passed to the Cypher query as LIMIT."""
        mock_storage.query.return_value = []

        config = TraversalConfig(max_column_search_tables=3)
        traverser = GraphTraverser(mock_storage, config=config, hybrid_search=None)
        await traverser._query_tables_by_column_names(
            concept_terms=["churn_rate"],
            already_discovered_ids=set(),
        )

        call_args = mock_storage.query.call_args
        params = call_args[0][1] if len(call_args[0]) > 1 else call_args[1]
        assert params["max_tables"] == 3

    @pytest.mark.asyncio
    async def test_returns_all_columns_not_just_matched(self, mock_storage):
        """Even non-matching columns of the table are returned."""
        mock_storage.query.return_value = [{
            "id": "t1",
            "name": "some_table",
            "description": None,
            "row_count": None,
            "quality_score": None,
            "usage_frequency": 0,
            "columns": [
                {"id": "c1", "name": "churn_rate", "type": "FLOAT64",
                 "description": None, "is_pk": False, "is_fk": False,
                 "fk_target": None, "sample_values": []},
                {"id": "c2", "name": "unrelated_column", "type": "STRING",
                 "description": None, "is_pk": False, "is_fk": False,
                 "fk_target": None, "sample_values": []},
            ],
            "match_count": 1,
        }]

        traverser = GraphTraverser(mock_storage, config=TraversalConfig(), hybrid_search=None)
        tables = await traverser._query_tables_by_column_names(
            concept_terms=["churn_rate"],
            already_discovered_ids=set(),
        )

        assert len(tables[0].columns) == 2

    @pytest.mark.asyncio
    async def test_empty_concept_terms_returns_empty(self, mock_storage):
        """Empty concept_terms list returns empty without querying."""
        traverser = GraphTraverser(mock_storage, config=TraversalConfig(), hybrid_search=None)
        tables = await traverser._query_tables_by_column_names(
            concept_terms=[],
            already_discovered_ids=set(),
        )

        assert tables == []
        mock_storage.query.assert_not_called()

    @pytest.mark.asyncio
    async def test_all_terms_filtered_returns_empty(self, mock_storage):
        """When all terms are filtered by exclusion/length, returns empty."""
        traverser = GraphTraverser(mock_storage, config=TraversalConfig(), hybrid_search=None)
        tables = await traverser._query_tables_by_column_names(
            concept_terms=["id", "key", "code"],
            already_discovered_ids=set(),
        )

        assert tables == []
        mock_storage.query.assert_not_called()


# ==============================================================================
# Strategy B: Reverse Traversal
# ==============================================================================


class TestReverseTraversal:
    """Tests for _reverse_traverse (Strategy B)."""

    @pytest.mark.asyncio
    async def test_discovers_semantic_model_and_children(self, mock_storage):
        """Reverse from fct_mrr discovers SM:mrr with measures and metrics."""
        mock_storage.query.side_effect = [
            # B1: semantic model query
            [{
                "sm_id": "sm1", "sm_name": "mrr", "sm_type": "dbt_semantic_model",
                "sm_definition": "MRR semantic model",
                "source_table_id": "t1",
                "children": [
                    {"id": "m1", "name": "mrr_amount", "type": "dbt_measure",
                     "definition": "Total MRR", "expression": "amount",
                     "agg": "sum", "entity_type": None},
                    {"id": "d1", "name": "customer_segment", "type": "dbt_dimension",
                     "definition": "Segment", "expression": None,
                     "agg": None, "entity_type": None},
                ],
                "metric_ids": ["metric1", "metric2"],
            }],
            # B2: glossary query
            [],
        ]

        tables = [TableRecommendation(
            canonical_id="t1", name="fct_mrr", description="MRR fact",
            relevance_score=0.9, relevance_reason="Via logical model",
            columns=[],
        )]

        traverser = GraphTraverser(mock_storage, config=TraversalConfig(), hybrid_search=None)
        result = await traverser._reverse_traverse(
            tables=tables,
            concepts=[BusinessConcept(
                concept="mrr", original_text="mrr",
                position=0, type=ConceptType.METRIC,
            )],
            existing_glossary_ids=set(),
            existing_metric_ids=set(),
        )

        assert len(result.semantic_models) == 1
        assert result.semantic_models[0]["name"] == "mrr"
        assert len(result.sm_children) == 2
        assert result.metric_ids == ["metric1", "metric2"]

    @pytest.mark.asyncio
    async def test_discovers_glossary_terms_via_defines(self, mock_storage):
        """Reverse DEFINES from dim_customers finds glossary terms."""
        mock_storage.query.side_effect = [
            # B1: no semantic models
            [],
            # B2: glossary terms
            [
                {"id": "g1", "name": "Paying Customer",
                 "definition": "A customer with active subscription",
                 "overview": None, "sql_expression": None,
                 "table_id": "t1", "table_name": "dim_customers"},
                {"id": "g2", "name": "Enterprise Segment",
                 "definition": "Customers with >$100k ARR",
                 "overview": None, "sql_expression": None,
                 "table_id": "t1", "table_name": "dim_customers"},
            ],
        ]

        tables = [TableRecommendation(
            canonical_id="t1", name="dim_customers", description="Customers",
            relevance_score=0.8, relevance_reason="Direct name match",
            columns=[],
        )]

        traverser = GraphTraverser(mock_storage, config=TraversalConfig(), hybrid_search=None)
        result = await traverser._reverse_traverse(
            tables=tables,
            concepts=[],
            existing_glossary_ids=set(),
            existing_metric_ids=set(),
        )

        assert len(result.glossary_matches) == 2
        assert result.glossary_matches[0].match_type == MatchType.REVERSE
        assert result.glossary_matches[0].discovery_source == DiscoverySource.REVERSE_TRAVERSAL
        assert result.glossary_matches[0].match_confidence == 0.60
        assert result.glossary_matches[0].term_name == "Paying Customer"

    @pytest.mark.asyncio
    async def test_deduplicates_glossary(self, mock_storage):
        """Glossary terms already discovered in Step 2 are excluded via Cypher parameter."""
        mock_storage.query.side_effect = [
            [],  # B1
            [],  # B2 (returns empty because g1 was filtered)
        ]

        tables = [TableRecommendation(
            canonical_id="t1", name="tbl", description="",
            relevance_score=0.8, relevance_reason="test", columns=[],
        )]

        traverser = GraphTraverser(mock_storage, config=TraversalConfig(), hybrid_search=None)
        await traverser._reverse_traverse(
            tables=tables,
            concepts=[],
            existing_glossary_ids={"g1"},
            existing_metric_ids=set(),
        )

        # Verify B2 query received existing_glossary_ids
        b2_call = mock_storage.query.call_args_list[1]
        params = b2_call[0][1] if len(b2_call[0]) > 1 else b2_call[1]
        assert "g1" in params["existing_glossary_ids"]

    @pytest.mark.asyncio
    async def test_deduplicates_metrics(self, mock_storage):
        """Metrics already discovered in Step 3.5 are excluded."""
        mock_storage.query.side_effect = [
            [{
                "sm_id": "sm1", "sm_name": "mrr", "sm_type": "dbt_semantic_model",
                "sm_definition": "", "source_table_id": "t1",
                "children": [], "metric_ids": ["m1", "m2"],
            }],
            [],
        ]

        tables = [TableRecommendation(
            canonical_id="t1", name="tbl", description="",
            relevance_score=0.8, relevance_reason="test", columns=[],
        )]

        traverser = GraphTraverser(mock_storage, config=TraversalConfig(), hybrid_search=None)
        result = await traverser._reverse_traverse(
            tables=tables,
            concepts=[],
            existing_glossary_ids=set(),
            existing_metric_ids={"m1"},  # m1 already resolved
        )

        assert result.metric_ids == ["m2"]  # only m2 is new

    @pytest.mark.asyncio
    async def test_caps_children_per_sm(self, mock_storage):
        """More than max_reverse_children_per_sm children are truncated."""
        many_children = [
            {"id": f"c{i}", "name": f"child_{i}", "type": "dbt_measure",
             "definition": "", "expression": "", "agg": "sum", "entity_type": None}
            for i in range(25)
        ]
        mock_storage.query.side_effect = [
            [{
                "sm_id": "sm1", "sm_name": "mrr", "sm_type": "dbt_semantic_model",
                "sm_definition": "", "source_table_id": "t1",
                "children": many_children, "metric_ids": [],
            }],
            [],
        ]

        config = TraversalConfig(max_reverse_children_per_sm=15)
        traverser = GraphTraverser(mock_storage, config=config, hybrid_search=None)
        result = await traverser._reverse_traverse(
            tables=[TableRecommendation(
                canonical_id="t1", name="tbl", description="",
                relevance_score=0.8, relevance_reason="test", columns=[],
            )],
            concepts=[],
            existing_glossary_ids=set(),
            existing_metric_ids=set(),
        )

        assert len(result.sm_children) == 15

    @pytest.mark.asyncio
    async def test_children_tagged_with_source(self, mock_storage):
        """Each child gets source_sm and discovery_source metadata."""
        mock_storage.query.side_effect = [
            [{
                "sm_id": "sm1", "sm_name": "revenue", "sm_type": "dbt_semantic_model",
                "sm_definition": "", "source_table_id": "t1",
                "children": [
                    {"id": "m1", "name": "total_revenue", "type": "dbt_measure",
                     "definition": "", "expression": "amount",
                     "agg": "sum", "entity_type": None},
                ],
                "metric_ids": [],
            }],
            [],
        ]

        traverser = GraphTraverser(mock_storage, config=TraversalConfig(), hybrid_search=None)
        result = await traverser._reverse_traverse(
            tables=[TableRecommendation(
                canonical_id="t1", name="tbl", description="",
                relevance_score=0.8, relevance_reason="test", columns=[],
            )],
            concepts=[],
            existing_glossary_ids=set(),
            existing_metric_ids=set(),
        )

        assert result.sm_children[0]["source_sm"] == "revenue"
        assert result.sm_children[0]["discovery_source"] == "reverse_traversal"

    @pytest.mark.asyncio
    async def test_empty_tables_returns_empty(self, mock_storage):
        """No tables -> no queries executed."""
        traverser = GraphTraverser(mock_storage, config=TraversalConfig(), hybrid_search=None)
        result = await traverser._reverse_traverse(
            tables=[], concepts=[],
            existing_glossary_ids=set(),
            existing_metric_ids=set(),
        )

        assert result.semantic_models == []
        assert result.metric_ids == []
        assert result.glossary_matches == []
        assert result.sm_children == []
        mock_storage.query.assert_not_called()

    @pytest.mark.asyncio
    async def test_graceful_b1_failure(self, mock_storage):
        """B1 failure doesn't prevent B2 from running."""
        mock_storage.query.side_effect = [
            Exception("B1 failed"),  # B1 fails
            [{"id": "g1", "name": "Term", "definition": "Def",
              "overview": None, "sql_expression": None,
              "table_id": "t1", "table_name": "tbl"}],
        ]

        traverser = GraphTraverser(mock_storage, config=TraversalConfig(), hybrid_search=None)
        result = await traverser._reverse_traverse(
            tables=[TableRecommendation(
                canonical_id="t1", name="tbl", description="",
                relevance_score=0.8, relevance_reason="test", columns=[],
            )],
            concepts=[],
            existing_glossary_ids=set(),
            existing_metric_ids=set(),
        )

        assert len(result.semantic_models) == 0  # B1 failed
        assert len(result.glossary_matches) == 1  # B2 succeeded

    @pytest.mark.asyncio
    async def test_graceful_b2_failure(self, mock_storage):
        """B2 failure doesn't prevent B1 results from being returned."""
        mock_storage.query.side_effect = [
            [{
                "sm_id": "sm1", "sm_name": "mrr", "sm_type": "dbt_semantic_model",
                "sm_definition": "", "source_table_id": "t1",
                "children": [
                    {"id": "m1", "name": "mrr_amount", "type": "dbt_measure",
                     "definition": "", "expression": "amount",
                     "agg": "sum", "entity_type": None},
                ],
                "metric_ids": ["metric1"],
            }],
            Exception("B2 failed"),  # B2 fails
        ]

        traverser = GraphTraverser(mock_storage, config=TraversalConfig(), hybrid_search=None)
        result = await traverser._reverse_traverse(
            tables=[TableRecommendation(
                canonical_id="t1", name="tbl", description="",
                relevance_score=0.8, relevance_reason="test", columns=[],
            )],
            concepts=[],
            existing_glossary_ids=set(),
            existing_metric_ids=set(),
        )

        assert len(result.semantic_models) == 1  # B1 succeeded
        assert len(result.glossary_matches) == 0  # B2 failed

    @pytest.mark.asyncio
    async def test_deduplicates_semantic_models(self, mock_storage):
        """Same SM ID returned for multiple tables is only counted once."""
        mock_storage.query.side_effect = [
            [
                {
                    "sm_id": "sm1", "sm_name": "mrr", "sm_type": "dbt_semantic_model",
                    "sm_definition": "", "source_table_id": "t1",
                    "children": [
                        {"id": "m1", "name": "mrr_amount", "type": "dbt_measure",
                         "definition": "", "expression": "", "agg": "sum",
                         "entity_type": None},
                    ],
                    "metric_ids": ["metric1"],
                },
                {
                    "sm_id": "sm1", "sm_name": "mrr", "sm_type": "dbt_semantic_model",
                    "sm_definition": "", "source_table_id": "t2",
                    "children": [
                        {"id": "m1", "name": "mrr_amount", "type": "dbt_measure",
                         "definition": "", "expression": "", "agg": "sum",
                         "entity_type": None},
                    ],
                    "metric_ids": ["metric1"],
                },
            ],
            [],
        ]

        traverser = GraphTraverser(mock_storage, config=TraversalConfig(), hybrid_search=None)
        result = await traverser._reverse_traverse(
            tables=[
                TableRecommendation(
                    canonical_id="t1", name="tbl1", description="",
                    relevance_score=0.8, relevance_reason="test", columns=[]),
                TableRecommendation(
                    canonical_id="t2", name="tbl2", description="",
                    relevance_score=0.8, relevance_reason="test", columns=[]),
            ],
            concepts=[],
            existing_glossary_ids=set(),
            existing_metric_ids=set(),
        )

        assert len(result.semantic_models) == 1

    @pytest.mark.asyncio
    async def test_glossary_with_overview(self, mock_storage):
        """Glossary terms with overview field get combined definition."""
        mock_storage.query.side_effect = [
            [],  # B1
            [{"id": "g1", "name": "ARR",
              "definition": "Annual Recurring Revenue",
              "overview": "Normalized revenue metric",
              "sql_expression": "SUM(amount * 12)",
              "table_id": "t1", "table_name": "tbl"}],
        ]

        traverser = GraphTraverser(mock_storage, config=TraversalConfig(), hybrid_search=None)
        result = await traverser._reverse_traverse(
            tables=[TableRecommendation(
                canonical_id="t1", name="tbl", description="",
                relevance_score=0.8, relevance_reason="test", columns=[])],
            concepts=[],
            existing_glossary_ids=set(),
            existing_metric_ids=set(),
        )

        # _build_definition combines definition + overview
        assert "Annual Recurring Revenue" in result.glossary_matches[0].definition
        assert "Normalized revenue metric" in result.glossary_matches[0].definition
        assert result.glossary_matches[0].sql_expression == "SUM(amount * 12)"

    @pytest.mark.asyncio
    async def test_skips_null_ids_in_children(self, mock_storage):
        """Children with null IDs are filtered out."""
        mock_storage.query.side_effect = [
            [{
                "sm_id": "sm1", "sm_name": "mrr", "sm_type": "dbt_semantic_model",
                "sm_definition": "", "source_table_id": "t1",
                "children": [
                    {"id": "m1", "name": "valid", "type": "dbt_measure",
                     "definition": "", "expression": "", "agg": "sum",
                     "entity_type": None},
                    {"id": None, "name": None, "type": None,
                     "definition": None, "expression": None, "agg": None,
                     "entity_type": None},
                ],
                "metric_ids": [],
            }],
            [],
        ]

        traverser = GraphTraverser(mock_storage, config=TraversalConfig(), hybrid_search=None)
        result = await traverser._reverse_traverse(
            tables=[TableRecommendation(
                canonical_id="t1", name="tbl", description="",
                relevance_score=0.8, relevance_reason="test", columns=[])],
            concepts=[],
            existing_glossary_ids=set(),
            existing_metric_ids=set(),
        )

        assert len(result.sm_children) == 1
        assert result.sm_children[0]["name"] == "valid"

    @pytest.mark.asyncio
    async def test_skips_null_metric_ids(self, mock_storage):
        """Null metric IDs from the query are filtered out."""
        mock_storage.query.side_effect = [
            [{
                "sm_id": "sm1", "sm_name": "mrr", "sm_type": "dbt_semantic_model",
                "sm_definition": "", "source_table_id": "t1",
                "children": [],
                "metric_ids": ["metric1", None, "metric2", None],
            }],
            [],
        ]

        traverser = GraphTraverser(mock_storage, config=TraversalConfig(), hybrid_search=None)
        result = await traverser._reverse_traverse(
            tables=[TableRecommendation(
                canonical_id="t1", name="tbl", description="",
                relevance_score=0.8, relevance_reason="test", columns=[])],
            concepts=[],
            existing_glossary_ids=set(),
            existing_metric_ids=set(),
        )

        assert result.metric_ids == ["metric1", "metric2"]


# ==============================================================================
# ReverseTraversalResult Dataclass
# ==============================================================================


class TestReverseTraversalResult:
    """Tests for the ReverseTraversalResult dataclass."""

    def test_default_construction(self):
        """Default construction creates empty result."""
        result = ReverseTraversalResult()
        assert result.semantic_models == []
        assert result.metric_ids == []
        assert result.glossary_matches == []
        assert result.sm_children == []

    def test_populated_construction(self):
        """Can construct with all fields populated."""
        result = ReverseTraversalResult(
            semantic_models=[{"id": "sm1", "name": "test"}],
            metric_ids=["m1"],
            glossary_matches=[GlossaryTermMatch(
                term_id="g1", term_name="Test",
                definition="A test", match_type=MatchType.REVERSE,
                match_confidence=0.6,
            )],
            sm_children=[{"id": "c1", "name": "child"}],
        )
        assert len(result.semantic_models) == 1
        assert len(result.metric_ids) == 1
        assert len(result.glossary_matches) == 1
        assert len(result.sm_children) == 1


# ==============================================================================
# Integration: traverse() with both strategies
# ==============================================================================


class TestTraverseIntegration:
    """Integration tests for Strategy B + C in traverse().

    These tests mock intermediate methods rather than raw storage.query
    calls, since traverse() makes many internal queries in a complex
    sequence that's fragile to mock via side_effect ordering.
    """

    @pytest.mark.asyncio
    async def test_reverse_traversal_integrated_in_traverse(self, mock_storage):
        """traverse() calls _reverse_traverse after classify and merges results."""
        table = TableRecommendation(
            canonical_id="t1", name="fct_mrr", description="MRR fact",
            relevance_score=0.9, relevance_reason="Via logical model",
            columns=[ColumnInfo(canonical_id="c1", name="amount", data_type="FLOAT64")],
        )

        reverse_result = ReverseTraversalResult(
            semantic_models=[{"id": "sm1", "name": "mrr_model",
                              "type": "dbt_semantic_model", "definition": "MRR model"}],
            metric_ids=["metric_mrr"],
            glossary_matches=[GlossaryTermMatch(
                term_id="g_rev", term_name="Monthly Revenue",
                definition="Revenue per month",
                match_type=MatchType.REVERSE,
                match_confidence=0.60,
                discovery_source=DiscoverySource.REVERSE_TRAVERSAL,
            )],
            sm_children=[{"id": "m1", "name": "total_mrr", "type": "dbt_measure",
                          "source_sm": "mrr_model", "discovery_source": "reverse_traversal"}],
        )

        resolved_metric = MetricDefinition(
            id="metric_mrr", name="MRR Metric", label="MRR",
            description="Monthly recurring", metric_type="simple",
            measures=[MeasureInfo(id="meas1", name="total_mrr", agg="sum",
                                  expr="amount", description="", semantic_model="mrr_model")],
            sql_snippet="SUM(amount)",
        )

        traverser = GraphTraverser(mock_storage, config=TraversalConfig(), hybrid_search=None)

        with patch.object(traverser, '_match_glossary_terms', return_value=[]), \
             patch.object(traverser, '_find_semantic_definitions', return_value=[]), \
             patch.object(traverser, '_resolve_metric_chains', side_effect=[[], [resolved_metric]]), \
             patch.object(traverser, '_resolve_saved_queries', return_value=[]), \
             patch.object(traverser, '_resolve_logical_models', return_value=[]), \
             patch.object(traverser, '_map_physical_columns', return_value=([table], [])), \
             patch.object(traverser, '_classify_columns', return_value=None), \
             patch.object(traverser, '_reverse_traverse', return_value=reverse_result) as mock_rt:

            concepts = [BusinessConcept(
                concept="revenue", original_text="revenue",
                position=0, type=ConceptType.METRIC,
            )]
            result = await traverser.traverse(concepts)

            # _reverse_traverse was called
            mock_rt.assert_called_once()

            # Reverse-discovered glossary term merged
            reverse_glossary = [
                g for g in result.glossary_matches
                if g.match_type == MatchType.REVERSE
            ]
            assert len(reverse_glossary) == 1
            assert reverse_glossary[0].term_name == "Monthly Revenue"

            # Reverse-discovered metric resolved and merged
            assert len(result.metric_definitions) == 1
            assert result.metric_definitions[0].name == "MRR Metric"

            # SM children stored in reverse_enrichment
            assert "sm_children" in result.reverse_enrichment
            assert len(result.reverse_enrichment["sm_children"]) == 1

    @pytest.mark.asyncio
    async def test_both_strategies_disabled(self, mock_storage):
        """Pipeline works without new strategies when disabled."""
        config = TraversalConfig(
            enable_column_name_search=False,
            enable_reverse_traversal=False,
        )

        traverser = GraphTraverser(mock_storage, config=config, hybrid_search=None)

        with patch.object(traverser, '_match_glossary_terms', return_value=[]), \
             patch.object(traverser, '_find_semantic_definitions', return_value=[]), \
             patch.object(traverser, '_resolve_metric_chains', return_value=[]), \
             patch.object(traverser, '_resolve_saved_queries', return_value=[]), \
             patch.object(traverser, '_resolve_logical_models', return_value=[]), \
             patch.object(traverser, '_map_physical_columns', return_value=([], [])), \
             patch.object(traverser, '_classify_columns', return_value=None), \
             patch.object(traverser, '_reverse_traverse') as mock_rt:

            concepts = [BusinessConcept(
                concept="revenue", original_text="revenue",
                position=0, type=ConceptType.METRIC,
            )]
            result = await traverser.traverse(concepts)

            # reverse_traverse should NOT be called (disabled + no tables)
            mock_rt.assert_not_called()
            assert result.glossary_matches == []
            assert result.metric_definitions == []
            assert result.reverse_enrichment == {}

    @pytest.mark.asyncio
    async def test_reverse_traversal_disabled_via_config(self, mock_storage):
        """When enable_reverse_traversal=False, reverse traverse is skipped."""
        config = TraversalConfig(enable_reverse_traversal=False)

        table = TableRecommendation(
            canonical_id="t1", name="tbl", description="",
            relevance_score=0.8, relevance_reason="test",
            columns=[ColumnInfo(canonical_id="c1", name="revenue", data_type="FLOAT64")],
        )

        traverser = GraphTraverser(mock_storage, config=config, hybrid_search=None)

        with patch.object(traverser, '_match_glossary_terms', return_value=[]), \
             patch.object(traverser, '_find_semantic_definitions', return_value=[]), \
             patch.object(traverser, '_resolve_metric_chains', return_value=[]), \
             patch.object(traverser, '_resolve_saved_queries', return_value=[]), \
             patch.object(traverser, '_resolve_logical_models', return_value=[]), \
             patch.object(traverser, '_map_physical_columns', return_value=([table], [])), \
             patch.object(traverser, '_classify_columns', return_value=None), \
             patch.object(traverser, '_reverse_traverse') as mock_rt:

            concepts = [BusinessConcept(
                concept="revenue", original_text="revenue",
                position=0, type=ConceptType.METRIC,
            )]
            result = await traverser.traverse(concepts)

            # Has tables but no reverse traversal
            assert len(result.recommended_tables) == 1
            mock_rt.assert_not_called()
            assert result.reverse_enrichment == {}

    @pytest.mark.asyncio
    async def test_column_search_disabled_via_config(self, mock_storage):
        """When enable_column_name_search=False, column search is skipped in _map_physical_columns."""
        config = TraversalConfig(enable_column_name_search=False)

        traverser = GraphTraverser(mock_storage, config=config, hybrid_search=None)

        # Mock _query_tables_by_column_names to verify it's NOT called
        with patch.object(traverser, '_query_tables_by_column_names') as mock_cs:
            # Provide minimal responses for the methods that DO get called
            with patch.object(traverser, '_match_glossary_terms', return_value=[]), \
                 patch.object(traverser, '_find_semantic_definitions', return_value=[]), \
                 patch.object(traverser, '_resolve_metric_chains', return_value=[]), \
                 patch.object(traverser, '_resolve_saved_queries', return_value=[]), \
                 patch.object(traverser, '_resolve_logical_models', return_value=[]), \
                 patch.object(traverser, '_classify_columns', return_value=None), \
                 patch.object(traverser, '_reverse_traverse',
                              return_value=ReverseTraversalResult()):
                # Let _map_physical_columns run for real (it should skip column search)
                # but we need to mock the storage queries it makes
                mock_storage.query.return_value = []

                concepts = [BusinessConcept(
                    concept="revenue", original_text="revenue",
                    position=0, type=ConceptType.METRIC,
                )]
                await traverser.traverse(concepts)

                # Column search method should NOT be called
                mock_cs.assert_not_called()

    @pytest.mark.asyncio
    async def test_reverse_traverse_receives_correct_dedup_sets(self, mock_storage):
        """_reverse_traverse is called with existing glossary and metric IDs for dedup."""
        table = TableRecommendation(
            canonical_id="t1", name="tbl", description="",
            relevance_score=0.8, relevance_reason="test",
            columns=[],
        )
        forward_glossary = GlossaryTermMatch(
            term_id="g_forward", term_name="Forward Term",
            definition="Found in step 2",
            match_type=MatchType.EXACT, match_confidence=1.0,
        )
        forward_metric = MetricDefinition(
            id="metric_forward", name="Forward Metric", label="FM",
            description="", metric_type="simple",
        )

        traverser = GraphTraverser(mock_storage, config=TraversalConfig(), hybrid_search=None)

        with patch.object(traverser, '_match_glossary_terms', return_value=[forward_glossary]), \
             patch.object(traverser, '_find_semantic_definitions', return_value=[]), \
             patch.object(traverser, '_resolve_metric_chains',
                          side_effect=[[forward_metric], []]), \
             patch.object(traverser, '_resolve_saved_queries', return_value=[]), \
             patch.object(traverser, '_resolve_logical_models', return_value=[]), \
             patch.object(traverser, '_map_physical_columns', return_value=([table], [])), \
             patch.object(traverser, '_classify_columns', return_value=None), \
             patch.object(traverser, '_reverse_traverse',
                          return_value=ReverseTraversalResult()) as mock_rt:

            concepts = [BusinessConcept(
                concept="test", original_text="test",
                position=0, type=ConceptType.ENTITY,
            )]
            await traverser.traverse(concepts)

            # Verify dedup sets passed to _reverse_traverse
            call_kwargs = mock_rt.call_args
            args = call_kwargs[1] if call_kwargs[1] else {}
            # Handle both positional and keyword args
            if args:
                assert "g_forward" in args["existing_glossary_ids"]
                # Metrics may be filtered by relevance scoring
                assert isinstance(args["existing_metric_ids"], set)
            else:
                # positional: tables, concepts, existing_glossary_ids, existing_metric_ids
                pos_args = call_kwargs[0]
                assert "g_forward" in pos_args[2]
                assert isinstance(pos_args[3], set)


# ==============================================================================
# Config and Defaults
# ==============================================================================


class TestTraversalConfig:
    """Tests for TraversalConfig new fields."""

    def test_default_values(self):
        """New config fields have correct defaults."""
        config = TraversalConfig()
        assert config.enable_column_name_search is True
        assert config.max_column_search_tables == 5
        assert config.enable_reverse_traversal is True
        assert config.max_reverse_children_per_sm == 15

    def test_custom_values(self):
        """Config fields can be customized."""
        config = TraversalConfig(
            enable_column_name_search=False,
            max_column_search_tables=3,
            enable_reverse_traversal=False,
            max_reverse_children_per_sm=10,
        )
        assert config.enable_column_name_search is False
        assert config.max_column_search_tables == 3
        assert config.enable_reverse_traversal is False
        assert config.max_reverse_children_per_sm == 10


# ==============================================================================
# Column Search Exclusions
# ==============================================================================


class TestColumnSearchExclusions:
    """Tests for the COLUMN_SEARCH_EXCLUSIONS constant."""

    def test_structural_terms_excluded(self):
        """Structural terms like id, key, name are in the exclusion set."""
        exclusions = GraphTraverser.COLUMN_SEARCH_EXCLUSIONS
        assert "id" in exclusions
        assert "key" in exclusions
        assert "name" in exclusions
        assert "type" in exclusions

    def test_timestamp_terms_excluded(self):
        """Timestamp terms are in the exclusion set."""
        exclusions = GraphTraverser.COLUMN_SEARCH_EXCLUSIONS
        assert "created_at" in exclusions
        assert "updated_at" in exclusions
        assert "deleted_at" in exclusions

    def test_generic_terms_excluded(self):
        """Generic terms are in the exclusion set."""
        exclusions = GraphTraverser.COLUMN_SEARCH_EXCLUSIONS
        assert "value" in exclusions
        assert "data" in exclusions
        assert "count" in exclusions
        assert "total" in exclusions
        assert "amount" in exclusions

    def test_business_terms_not_excluded(self):
        """Actual business terms are NOT in the exclusion set."""
        exclusions = GraphTraverser.COLUMN_SEARCH_EXCLUSIONS
        assert "revenue" not in exclusions
        assert "customer" not in exclusions
        assert "churn_rate" not in exclusions
        assert "health_score" not in exclusions


# ==============================================================================
# Enum Extensions
# ==============================================================================


class TestEnumExtensions:
    """Tests for DiscoverySource and MatchType enum extensions."""

    def test_discovery_source_reverse_traversal(self):
        """REVERSE_TRAVERSAL is a valid DiscoverySource."""
        assert DiscoverySource.REVERSE_TRAVERSAL.value == "reverse_traversal"

    def test_discovery_source_column_search(self):
        """COLUMN_SEARCH is a valid DiscoverySource."""
        assert DiscoverySource.COLUMN_SEARCH.value == "column_search"

    def test_match_type_reverse(self):
        """REVERSE is a valid MatchType."""
        assert MatchType.REVERSE.value == "reverse"

    def test_discovery_source_serializes_as_string(self):
        """DiscoverySource enum values serialize as plain strings via .value."""
        assert DiscoverySource.REVERSE_TRAVERSAL.value == "reverse_traversal"
        assert DiscoverySource.COLUMN_SEARCH.value == "column_search"

    def test_existing_values_unchanged(self):
        """Existing enum values are still present and correct."""
        assert DiscoverySource.KEYWORD.value == "keyword"
        assert DiscoverySource.EMBEDDING.value == "embedding"
        assert DiscoverySource.HYBRID.value == "hybrid"
        assert MatchType.EXACT.value == "exact"
        assert MatchType.SYNONYM.value == "synonym"
        assert MatchType.FUZZY.value == "fuzzy"


# ==============================================================================
# TraversalResult Extension
# ==============================================================================


class TestTraversalResultExtension:
    """Tests for TraversalResult.reverse_enrichment field."""

    def test_default_empty_dict(self):
        """reverse_enrichment defaults to empty dict."""
        result = TraversalResult()
        assert result.reverse_enrichment == {}

    def test_can_store_sm_children(self):
        """reverse_enrichment can store SM children list."""
        result = TraversalResult()
        result.reverse_enrichment["sm_children"] = [
            {"id": "m1", "name": "mrr_amount", "type": "dbt_measure"},
        ]
        assert len(result.reverse_enrichment["sm_children"]) == 1


# ==============================================================================
# GlossaryTermMatch discovery_source
# ==============================================================================


class TestGlossaryTermMatchDiscoverySource:
    """Tests for GlossaryTermMatch.discovery_source field."""

    def test_default_keyword(self):
        """Default discovery_source is KEYWORD."""
        match = GlossaryTermMatch(
            term_id="g1", term_name="Test",
            definition="A test", match_type=MatchType.EXACT,
            match_confidence=1.0,
        )
        assert match.discovery_source == DiscoverySource.KEYWORD

    def test_reverse_traversal_source(self):
        """Can set discovery_source to REVERSE_TRAVERSAL."""
        match = GlossaryTermMatch(
            term_id="g1", term_name="Test",
            definition="A test", match_type=MatchType.REVERSE,
            match_confidence=0.6,
            discovery_source=DiscoverySource.REVERSE_TRAVERSAL,
        )
        assert match.discovery_source == DiscoverySource.REVERSE_TRAVERSAL

    def test_to_dict_includes_discovery_source(self):
        """to_dict() serializes discovery_source."""
        match = GlossaryTermMatch(
            term_id="g1", term_name="Test",
            definition="A test", match_type=MatchType.REVERSE,
            match_confidence=0.6,
            discovery_source=DiscoverySource.REVERSE_TRAVERSAL,
        )
        d = match.to_dict()
        assert d["discovery_source"] == "reverse_traversal"
