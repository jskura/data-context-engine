"""
Unit tests for context subgraph extraction and graph triple rendering.

Tests cover:
- SubgraphExtractor.extract() — building nodes/edges from tables, columns, joins, metrics
- SubgraphExtractor.render_triples() — rendering graph triples for LLM prompts
- Integration with ContextPackager — Schema Graph section in prompt context
"""

import pytest
from unittest.mock import MagicMock

from knowledge_extraction.context.models import (
    BusinessConcept,
    ColumnInfo,
    ColumnRole,
    ConceptType,
    ConfidenceLevel,
    IntentType,
    JoinCondition,
    JoinPath,
    MeasureInfo,
    MetricDefinition,
    TableRecommendation,
)
from knowledge_extraction.context.subgraph import (
    ContextSubgraph,
    SubgraphEdge,
    SubgraphExtractor,
    SubgraphNode,
)
from knowledge_extraction.context.packaging import (
    ContextPackager,
    PackagingConfig,
)
from knowledge_extraction.context.traversal import TraversalResult


# ==============================================================================
# Fixtures
# ==============================================================================

@pytest.fixture
def extractor():
    return SubgraphExtractor()


@pytest.fixture
def two_tables():
    """Two tables with relevant columns for subgraph testing."""
    return [
        TableRecommendation(
            canonical_id="t_orders",
            name="fct_orders",
            description="Order fact table",
            relevance_score=0.9,
            relevance_reason="Direct match",
            columns=[
                ColumnInfo(
                    canonical_id="c_amount", name="amount", data_type="NUMERIC",
                    role=ColumnRole.MEASURE, measure_agg="sum",
                    is_relevant=True,
                ),
                ColumnInfo(
                    canonical_id="c_customer_id", name="customer_id", data_type="STRING",
                    role=ColumnRole.KEY, is_foreign_key=True,
                    is_relevant=True,
                ),
                ColumnInfo(
                    canonical_id="c_order_date", name="order_date", data_type="DATE",
                    role=ColumnRole.TEMPORAL,
                    is_relevant=True,
                ),
                ColumnInfo(
                    canonical_id="c_internal", name="internal_flag", data_type="BOOLEAN",
                    is_relevant=False,
                ),
            ],
        ),
        TableRecommendation(
            canonical_id="t_customers",
            name="dim_customers",
            description="Customer dimension",
            relevance_score=0.85,
            relevance_reason="Join target",
            columns=[
                ColumnInfo(
                    canonical_id="c_cust_id", name="customer_id", data_type="STRING",
                    role=ColumnRole.KEY, is_primary_key=True,
                    is_relevant=True,
                ),
                ColumnInfo(
                    canonical_id="c_segment", name="customer_segment", data_type="STRING",
                    role=ColumnRole.DIMENSION,
                    is_relevant=True,
                ),
            ],
        ),
    ]


@pytest.fixture
def join_path():
    """A join path between orders and customers."""
    return JoinPath(
        tables=["t_orders", "t_customers"],
        table_names=["fct_orders", "dim_customers"],
        conditions=[JoinCondition(
            left_column="t_orders:customer_id",
            right_column="t_customers:customer_id",
            left_column_name="customer_id",
            right_column_name="customer_id",
            confidence=0.95,
            source="semantic_entity",
        )],
        path_confidence=0.95,
        path_length=1,
    )


@pytest.fixture
def metric_with_measure():
    """A metric definition with a measure."""
    return MetricDefinition(
        id="metric_revenue",
        name="revenue",
        label="Revenue",
        description="Total recognized revenue",
        metric_type="simple",
        measures=[MeasureInfo(
            id="meas_amount",
            name="amount",
            agg="sum",
            expr="amount",
            description="Order amount",
            semantic_model="orders",
            column_id="c_amount",
        )],
        dimensions=["date", "customer_segment"],
        filters=["is_refunded = false"],
        sql_snippet="SUM(amount)",
        relevance_score=0.9,
    )


@pytest.fixture
def concepts():
    return [BusinessConcept(
        concept="revenue", original_text="revenue",
        position=0, type=ConceptType.METRIC,
    )]


# ==============================================================================
# Test Subgraph Extraction
# ==============================================================================

class TestSubgraphExtraction:
    """Tests for context subgraph extraction."""

    def test_extract_tables_as_nodes(self, extractor, two_tables):
        """Each recommended table becomes a node."""
        subgraph = extractor.extract(two_tables, [], [], [])
        table_nodes = [n for n in subgraph.nodes if n.node_type == "table"]
        assert len(table_nodes) == 2
        labels = {n.label for n in table_nodes}
        assert "fct_orders" in labels
        assert "dim_customers" in labels

    def test_extract_relevant_columns_only(self, extractor, two_tables):
        """Only is_relevant columns become nodes."""
        subgraph = extractor.extract(two_tables, [], [], [])
        col_nodes = [n for n in subgraph.nodes if n.node_type == "column"]
        col_labels = {n.label for n in col_nodes}
        # 3 relevant from fct_orders + 2 from dim_customers = 5
        assert len(col_nodes) == 5
        assert "amount" in col_labels
        assert "customer_id" in col_labels
        assert "internal_flag" not in col_labels

    def test_extract_has_column_edges(self, extractor, two_tables):
        """HAS_COLUMN edges connect tables to relevant columns."""
        subgraph = extractor.extract(two_tables, [], [], [])
        has_col_edges = [e for e in subgraph.edges if e.edge_type == "HAS_COLUMN"]
        assert len(has_col_edges) == 5
        # Check role annotations in labels
        labels = {e.label for e in has_col_edges}
        assert "amount [MEASURE: SUM]" in labels
        assert "customer_id [KEY]" in labels
        assert "order_date [TEMPORAL]" in labels
        assert "customer_segment [DIMENSION]" in labels

    def test_extract_join_edges(self, extractor, two_tables, join_path):
        """Join paths become JOIN edges with column labels."""
        subgraph = extractor.extract(two_tables, [join_path], [], [])
        join_edges = [e for e in subgraph.edges if e.edge_type == "JOIN"]
        assert len(join_edges) == 1
        assert join_edges[0].source_id == "t_orders"
        assert join_edges[0].target_id == "t_customers"
        assert "customer_id = customer_id" in join_edges[0].label
        assert join_edges[0].confidence == 0.95

    def test_extract_metric_nodes(self, extractor, two_tables, metric_with_measure):
        """Metric definitions become metric nodes."""
        subgraph = extractor.extract(two_tables, [], [metric_with_measure], [])
        metric_nodes = [n for n in subgraph.nodes if n.node_type == "metric"]
        assert len(metric_nodes) == 1
        assert metric_nodes[0].label == "revenue"
        assert metric_nodes[0].properties["metric_type"] == "simple"

    def test_extract_computed_from_edges(self, extractor, two_tables, metric_with_measure):
        """Metrics connect to their measure columns via COMPUTED_FROM."""
        subgraph = extractor.extract(two_tables, [], [metric_with_measure], [])
        comp_edges = [e for e in subgraph.edges if e.edge_type == "COMPUTED_FROM"]
        assert len(comp_edges) == 1
        assert comp_edges[0].source_id == "metric_revenue"
        assert comp_edges[0].target_id == "c_amount"
        assert "SUM" in comp_edges[0].label

    def test_focus_nodes_high_relevance(self, extractor, two_tables):
        """High-relevance tables are marked as focus nodes."""
        subgraph = extractor.extract(two_tables, [], [], [])
        assert "t_orders" in subgraph.focus_node_ids  # 0.9
        assert "t_customers" in subgraph.focus_node_ids  # 0.85

    def test_empty_inputs(self, extractor):
        """Empty tables/joins/metrics returns empty subgraph."""
        subgraph = extractor.extract([], [], [], [])
        assert len(subgraph.nodes) == 0
        assert len(subgraph.edges) == 0
        assert len(subgraph.focus_node_ids) == 0

    def test_metric_measure_creates_column_node_if_missing(self, extractor):
        """If measure column_id isn't in existing nodes, a new node is created."""
        metric = MetricDefinition(
            id="m1", name="test_metric", label="Test", description="",
            metric_type="simple",
            measures=[MeasureInfo(
                id="meas1", name="qty", agg="count", expr="quantity",
                semantic_model="sales",
                column_id="orphan_col",
            )],
        )
        subgraph = extractor.extract([], [], [metric], [])
        node_ids = {n.id for n in subgraph.nodes}
        assert "orphan_col" in node_ids

    def test_to_dict(self, extractor, two_tables, join_path):
        """ContextSubgraph.to_dict() produces serializable output."""
        subgraph = extractor.extract(two_tables, [join_path], [], [])
        d = subgraph.to_dict()
        assert "nodes" in d
        assert "edges" in d
        assert "focus_node_ids" in d
        assert len(d["nodes"]) > 0
        assert isinstance(d["focus_node_ids"], list)


# ==============================================================================
# Test Triple Rendering
# ==============================================================================

class TestTripleRendering:
    """Tests for graph triple prompt rendering."""

    def test_render_has_column(self, extractor):
        """HAS_COLUMN renders as: table --[HAS_COLUMN]--> col [ROLE]."""
        subgraph = ContextSubgraph(
            nodes=[
                SubgraphNode(id="t1", label="fct_orders", node_type="table"),
                SubgraphNode(id="c1", label="amount", node_type="column",
                             properties={"role": "measure", "agg": "sum"}),
            ],
            edges=[
                SubgraphEdge(source_id="t1", target_id="c1",
                             edge_type="HAS_COLUMN", label="amount [MEASURE: SUM]"),
            ],
        )
        result = extractor.render_triples(subgraph)
        assert "fct_orders --[HAS_COLUMN]--> amount [MEASURE: SUM]" in result

    def test_render_join(self, extractor):
        """JOIN renders as: t1 --[JOIN: col = col]--> t2."""
        subgraph = ContextSubgraph(
            nodes=[
                SubgraphNode(id="t1", label="fct_orders", node_type="table"),
                SubgraphNode(id="t2", label="dim_customers", node_type="table"),
            ],
            edges=[
                SubgraphEdge(source_id="t1", target_id="t2",
                             edge_type="JOIN", label="customer_id = customer_id"),
            ],
        )
        result = extractor.render_triples(subgraph)
        assert "fct_orders --[JOIN: customer_id = customer_id]--> dim_customers" in result

    def test_render_depends_on(self, extractor):
        """DEPENDS_ON renders as: t1 --[DEPENDS_ON]--> t2."""
        subgraph = ContextSubgraph(
            nodes=[
                SubgraphNode(id="t1", label="fct_mrr", node_type="table"),
                SubgraphNode(id="t2", label="stg_stripe", node_type="table"),
            ],
            edges=[
                SubgraphEdge(source_id="t1", target_id="t2",
                             edge_type="DEPENDS_ON", label="lineage"),
            ],
        )
        result = extractor.render_triples(subgraph)
        assert "fct_mrr --[DEPENDS_ON]--> stg_stripe" in result

    def test_render_metric(self, extractor):
        """Metric renders as: metric (metric) --[COMPUTED_FROM]--> col."""
        subgraph = ContextSubgraph(
            nodes=[
                SubgraphNode(id="m1", label="total_mrr", node_type="metric"),
                SubgraphNode(id="c1", label="mrr_amount", node_type="column",
                             properties={"agg": "sum"}),
            ],
            edges=[
                SubgraphEdge(source_id="m1", target_id="c1",
                             edge_type="COMPUTED_FROM",
                             label="orders.mrr_amount [SUM]"),
            ],
        )
        result = extractor.render_triples(subgraph)
        assert "total_mrr (metric) --[COMPUTED_FROM]--> mrr_amount [SUM]" in result

    def test_render_grouped_by_source(self, extractor):
        """Edges are grouped by source node for readability."""
        subgraph = ContextSubgraph(
            nodes=[
                SubgraphNode(id="a", label="a_table", node_type="table"),
                SubgraphNode(id="b", label="b_table", node_type="table"),
                SubgraphNode(id="c1", label="col1", node_type="column"),
                SubgraphNode(id="c2", label="col2", node_type="column"),
            ],
            edges=[
                SubgraphEdge(source_id="a", target_id="c1",
                             edge_type="HAS_COLUMN", label="col1"),
                SubgraphEdge(source_id="a", target_id="b",
                             edge_type="JOIN", label="id = id"),
                SubgraphEdge(source_id="b", target_id="c2",
                             edge_type="HAS_COLUMN", label="col2"),
            ],
        )
        result = extractor.render_triples(subgraph)
        lines = result.strip().split("\n")
        # a_table edges should come first (sorted by source_id: "a" < "b")
        assert lines[0].startswith("a_table")
        assert lines[1].startswith("a_table")
        assert lines[2].startswith("b_table")

    def test_render_empty_subgraph(self, extractor):
        """Empty subgraph returns empty string."""
        subgraph = ContextSubgraph()
        result = extractor.render_triples(subgraph)
        assert result == ""

    def test_render_skips_missing_nodes(self, extractor):
        """Edges referencing missing nodes are skipped."""
        subgraph = ContextSubgraph(
            nodes=[
                SubgraphNode(id="t1", label="fct_orders", node_type="table"),
            ],
            edges=[
                SubgraphEdge(source_id="t1", target_id="missing",
                             edge_type="JOIN", label="x = y"),
            ],
        )
        result = extractor.render_triples(subgraph)
        assert result == ""


# ==============================================================================
# Test Full Extract + Render Pipeline
# ==============================================================================

class TestExtractAndRender:
    """Tests for the full extract -> render pipeline."""

    def test_full_pipeline(self, extractor, two_tables, join_path, metric_with_measure, concepts):
        """Full extraction + rendering produces expected triples."""
        subgraph = extractor.extract(
            two_tables, [join_path], [metric_with_measure], concepts,
        )
        triples = extractor.render_triples(subgraph)

        # Should contain table-column relationships
        assert "fct_orders --[HAS_COLUMN]--> amount [MEASURE: SUM]" in triples
        assert "fct_orders --[HAS_COLUMN]--> customer_id [KEY]" in triples
        assert "fct_orders --[HAS_COLUMN]--> order_date [TEMPORAL]" in triples

        # Should contain join
        assert "--[JOIN: customer_id = customer_id]-->" in triples

        # Should contain metric
        assert "revenue (metric) --[COMPUTED_FROM]-->" in triples

        # Should contain dim_customers columns
        assert "dim_customers --[HAS_COLUMN]--> customer_segment [DIMENSION]" in triples


# ==============================================================================
# Test Prompt Integration
# ==============================================================================

class TestPromptIntegration:
    """Tests for graph triples in prompt context."""

    def test_prompt_includes_schema_graph(self):
        """Prompt has # Schema Graph section when subgraph exists."""
        packager = ContextPackager()
        prompt = packager._generate_prompt_context(
            question="test", concepts=[], intents=[], mappings=[],
            tables=[], join_paths=[], examples=[], user_context=None,
            graph_triples="fct_orders --[HAS_COLUMN]--> amount [MEASURE: SUM]",
        )
        assert "# Schema Graph" in prompt
        assert "fct_orders --[HAS_COLUMN]--> amount [MEASURE: SUM]" in prompt

    def test_prompt_schema_graph_before_tables(self):
        """Schema Graph section appears before Available Tables."""
        tables = [TableRecommendation(
            canonical_id="t1", name="fct_orders", description=None,
            relevance_score=0.9, relevance_reason="test",
            columns=[ColumnInfo(
                canonical_id="c1", name="amount", data_type="NUMERIC",
                is_relevant=True,
            )],
        )]
        packager = ContextPackager()
        prompt = packager._generate_prompt_context(
            question="test", concepts=[], intents=[], mappings=[],
            tables=tables, join_paths=[], examples=[], user_context=None,
            graph_triples="fct_orders --[HAS_COLUMN]--> amount",
        )
        schema_pos = prompt.index("# Schema Graph")
        tables_pos = prompt.index("# Available Tables")
        assert schema_pos < tables_pos

    def test_prompt_no_schema_graph_when_empty(self):
        """No Schema Graph section when graph_triples is empty."""
        packager = ContextPackager()
        prompt = packager._generate_prompt_context(
            question="test", concepts=[], intents=[], mappings=[],
            tables=[], join_paths=[], examples=[], user_context=None,
            graph_triples="",
        )
        assert "# Schema Graph" not in prompt

    def test_prompt_no_schema_graph_when_none(self):
        """No Schema Graph section when graph_triples is None."""
        packager = ContextPackager()
        prompt = packager._generate_prompt_context(
            question="test", concepts=[], intents=[], mappings=[],
            tables=[], join_paths=[], examples=[], user_context=None,
        )
        assert "# Schema Graph" not in prompt


# ==============================================================================
# Test Package Integration
# ==============================================================================

class TestPackageIntegration:
    """Tests for subgraph through the full package() pipeline."""

    def test_package_includes_subgraph(self):
        """package() includes subgraph dict when tables exist."""
        packager = ContextPackager()
        traversal_result = TraversalResult(
            recommended_tables=[
                TableRecommendation(
                    canonical_id="t1", name="fct_orders", description=None,
                    relevance_score=0.9, relevance_reason="test",
                    columns=[
                        ColumnInfo(
                            canonical_id="c1", name="amount", data_type="NUMERIC",
                            role=ColumnRole.MEASURE, measure_agg="sum",
                        ),
                    ],
                ),
            ],
            metric_definitions=[
                MetricDefinition(
                    id="m1", name="revenue", label="Revenue",
                    description="Total revenue", metric_type="simple",
                    measures=[MeasureInfo(
                        id="meas1", name="amount", agg="sum", expr="amount",
                        column_id="c1",
                    )],
                    sql_snippet="SUM(amount)",
                ),
            ],
        )
        pkg = packager.package(
            question="What is our revenue?",
            concepts=[BusinessConcept(
                concept="revenue", original_text="revenue",
                position=0, type=ConceptType.METRIC,
            )],
            intents=[IntentType.AGGREGATE],
            traversal_result=traversal_result,
            example_queries=[],
        )
        assert pkg.subgraph is not None
        assert "nodes" in pkg.subgraph
        assert "edges" in pkg.subgraph
        assert len(pkg.subgraph["nodes"]) > 0
        # Schema Graph should be in prompt
        assert "# Schema Graph" in pkg.prompt_context

    def test_package_subgraph_none_when_empty(self):
        """package() sets subgraph to None when no tables."""
        packager = ContextPackager()
        traversal_result = TraversalResult()
        pkg = packager.package(
            question="test",
            concepts=[BusinessConcept(
                concept="test", original_text="test",
                position=0, type=ConceptType.ENTITY,
            )],
            intents=[],
            traversal_result=traversal_result,
            example_queries=[],
        )
        assert pkg.subgraph is None
        assert "# Schema Graph" not in pkg.prompt_context

    def test_package_to_dict_includes_subgraph(self):
        """ContextPackage.to_dict() includes subgraph field."""
        packager = ContextPackager()
        traversal_result = TraversalResult(
            recommended_tables=[
                TableRecommendation(
                    canonical_id="t1", name="t", description=None,
                    relevance_score=0.9, relevance_reason="test",
                    columns=[
                        ColumnInfo(canonical_id="c1", name="col", data_type="STRING",
                                   is_relevant=True),
                    ],
                ),
            ],
        )
        pkg = packager.package(
            question="test",
            concepts=[],
            intents=[],
            traversal_result=traversal_result,
            example_queries=[],
        )
        d = pkg.to_dict()
        assert "subgraph" in d
