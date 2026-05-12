"""
Unit tests for context package SQL generation enrichment.

Tests cover:
- ColumnRole enum and column classification
- MeasureInfo, MetricDefinition, SavedQueryInfo dataclasses
- Metric resolution (GraphTraverser._resolve_metric_chains)
- Saved query resolution (GraphTraverser._resolve_saved_queries)
- Column classification (GraphTraverser._classify_columns)
- SQL snippet assembly
- SQL guidance building (ContextPackager._build_sql_guidance)
- Role-based metric scoring, join path boosting, filter population
- Prompt context generation with new sections
- Graceful degradation when semantic layer data is absent
"""

import pytest
from unittest.mock import AsyncMock, MagicMock
from typing import Any, Dict, List

from knowledge_extraction.context.models import (
    BusinessConcept,
    ColumnInfo,
    ColumnRole,
    ConceptType,
    ConfidenceLevel,
    ContextPackage,
    ExampleQuery,
    GlossaryTermMatch,
    IntentType,
    JoinCondition,
    JoinPath,
    MatchType,
    MeasureInfo,
    MetricDefinition,
    SavedQueryInfo,
    SemanticMapping,
    TableRecommendation,
    UserContext,
)
from knowledge_extraction.context.traversal import (
    GraphTraverser,
    TraversalConfig,
    TraversalResult,
)
from knowledge_extraction.context.packaging import (
    ContextPackager,
    PackagingConfig,
)
from knowledge_extraction.context.generator import ContextGenerator


# ==============================================================================
# Fixtures
# ==============================================================================

@pytest.fixture
def mock_storage():
    """Create a mock storage adapter."""
    storage = MagicMock()
    storage.query = MagicMock(return_value=[])
    return storage


@pytest.fixture
def sample_measure():
    """Create a sample MeasureInfo."""
    return MeasureInfo(
        id="measure_amount",
        name="amount",
        agg="sum",
        expr="amount",
        description="Total amount",
        semantic_model="orders_model",
        column_id="col_amount",
    )


@pytest.fixture
def sample_metric(sample_measure):
    """Create a sample MetricDefinition."""
    return MetricDefinition(
        id="metric_revenue",
        name="revenue",
        label="Revenue",
        description="Total recognized revenue",
        metric_type="simple",
        measures=[sample_measure],
        dimensions=["date", "customer_segment", "product"],
        filters=["is_refunded = false"],
        sql_snippet="SUM(amount)",
        relevance_score=0.0,
    )


@pytest.fixture
def sample_saved_query():
    """Create a sample SavedQueryInfo."""
    return SavedQueryInfo(
        id="sq_monthly_revenue",
        name="monthly_revenue",
        description="Monthly revenue breakdown",
        metrics=["revenue", "customer_count"],
        group_by=["metric_time__month", "customer_segment"],
        where=["metric_time >= DATE_SUB(CURRENT_DATE(), INTERVAL 12 MONTH)"],
    )


@pytest.fixture
def sample_tables():
    """Create sample tables with columns for classification testing."""
    return [
        TableRecommendation(
            canonical_id="table_orders",
            name="fct_orders",
            description="Fact table: one row per order line item",
            relevance_score=0.9,
            relevance_reason="Direct match",
            columns=[
                ColumnInfo(
                    canonical_id="col_amount",
                    name="amount",
                    data_type="NUMERIC",
                    description="Invoice line amount",
                ),
                ColumnInfo(
                    canonical_id="col_customer_id",
                    name="customer_id",
                    data_type="STRING",
                    description="Links to dim_customers",
                    is_foreign_key=True,
                    foreign_key_target="dim_customers.customer_id",
                ),
                ColumnInfo(
                    canonical_id="col_order_date",
                    name="order_date",
                    data_type="DATE",
                    description="Order creation date",
                ),
                ColumnInfo(
                    canonical_id="col_order_id",
                    name="order_id",
                    data_type="STRING",
                    is_primary_key=True,
                ),
            ],
        ),
    ]


@pytest.fixture
def sample_glossary_matches():
    """Create sample glossary matches with SQL expressions."""
    return [
        GlossaryTermMatch(
            term_id="term_revenue",
            term_name="revenue",
            definition="Total recognized revenue from non-refunded orders",
            match_type=MatchType.EXACT,
            match_confidence=1.0,
            sql_expression="SUM(amount) WHERE is_refunded = false",
        ),
    ]


# ==============================================================================
# Test ColumnRole Enum
# ==============================================================================

class TestColumnRole:
    def test_column_role_values(self):
        assert ColumnRole.DIMENSION == "dimension"
        assert ColumnRole.MEASURE == "measure"
        assert ColumnRole.KEY == "key"
        assert ColumnRole.ATTRIBUTE == "attribute"
        assert ColumnRole.TEMPORAL == "temporal"

    def test_column_info_default_role(self):
        col = ColumnInfo(
            canonical_id="col1",
            name="test",
            data_type="STRING",
        )
        assert col.role == ColumnRole.ATTRIBUTE

    def test_column_info_explicit_role(self):
        col = ColumnInfo(
            canonical_id="col1",
            name="amount",
            data_type="NUMERIC",
            role=ColumnRole.MEASURE,
            measure_agg="sum",
            measure_expr="amount",
        )
        assert col.role == ColumnRole.MEASURE
        assert col.measure_agg == "sum"

    def test_column_info_to_dict_with_role(self):
        col = ColumnInfo(
            canonical_id="col1",
            name="amount",
            data_type="NUMERIC",
            role=ColumnRole.MEASURE,
            measure_agg="sum",
            measure_expr="amount",
        )
        d = col.to_dict()
        assert d["role"] == "measure"
        assert d["measure_agg"] == "sum"
        assert d["measure_expr"] == "amount"

    def test_column_info_to_dict_default_role(self):
        col = ColumnInfo(
            canonical_id="col1",
            name="name",
            data_type="STRING",
        )
        d = col.to_dict()
        assert d["role"] == "attribute"
        assert "measure_agg" not in d
        assert "measure_expr" not in d


# ==============================================================================
# Test MeasureInfo
# ==============================================================================

class TestMeasureInfo:
    def test_measure_info_creation(self, sample_measure):
        assert sample_measure.name == "amount"
        assert sample_measure.agg == "sum"
        assert sample_measure.expr == "amount"
        assert sample_measure.column_id == "col_amount"

    def test_measure_info_to_dict(self, sample_measure):
        d = sample_measure.to_dict()
        assert d["id"] == "measure_amount"
        assert d["agg"] == "sum"
        assert d["expr"] == "amount"
        assert d["semantic_model"] == "orders_model"
        assert d["column_id"] == "col_amount"


# ==============================================================================
# Test MetricDefinition
# ==============================================================================

class TestMetricDefinition:
    def test_metric_definition_creation(self, sample_metric):
        assert sample_metric.name == "revenue"
        assert sample_metric.metric_type == "simple"
        assert sample_metric.sql_snippet == "SUM(amount)"
        assert len(sample_metric.measures) == 1
        assert len(sample_metric.dimensions) == 3
        assert "is_refunded = false" in sample_metric.filters

    def test_metric_definition_to_dict(self, sample_metric):
        d = sample_metric.to_dict()
        assert d["name"] == "revenue"
        assert d["label"] == "Revenue"
        assert d["metric_type"] == "simple"
        assert d["sql_snippet"] == "SUM(amount)"
        assert len(d["measures"]) == 1
        assert d["measures"][0]["agg"] == "sum"
        assert d["dimensions"] == ["date", "customer_segment", "product"]

    def test_metric_definition_defaults(self):
        m = MetricDefinition(
            id="m1",
            name="test",
            label="Test",
            description="A test metric",
            metric_type="simple",
        )
        assert m.measures == []
        assert m.dimensions == []
        assert m.filters == []
        assert m.expression is None
        assert m.sql_snippet is None
        assert m.relevance_score == 0.0


# ==============================================================================
# Test SavedQueryInfo
# ==============================================================================

class TestSavedQueryInfo:
    def test_saved_query_creation(self, sample_saved_query):
        assert sample_saved_query.name == "monthly_revenue"
        assert len(sample_saved_query.metrics) == 2
        assert len(sample_saved_query.group_by) == 2

    def test_saved_query_to_dict(self, sample_saved_query):
        d = sample_saved_query.to_dict()
        assert d["name"] == "monthly_revenue"
        assert d["metrics"] == ["revenue", "customer_count"]
        assert d["group_by"] == ["metric_time__month", "customer_segment"]
        assert len(d["where"]) == 1


# ==============================================================================
# Test ContextPackage with new fields
# ==============================================================================

class TestContextPackageEnriched:
    def test_context_package_new_fields(self, sample_metric, sample_saved_query):
        pkg = ContextPackage(
            question="What is our revenue?",
            confidence=0.9,
            confidence_level=ConfidenceLevel.HIGH,
            business_concepts=[],
            semantic_mappings=[],
            recommended_tables=[],
            join_paths=[],
            example_queries=[],
            prompt_context="test",
            metric_definitions=[sample_metric],
            saved_queries=[sample_saved_query],
            sql_guidance={"metric_expressions": {"revenue": "SUM(amount)"}},
        )
        d = pkg.to_dict()
        assert len(d["metric_definitions"]) == 1
        assert d["metric_definitions"][0]["name"] == "revenue"
        assert len(d["saved_queries"]) == 1
        assert d["saved_queries"][0]["name"] == "monthly_revenue"
        assert d["sql_guidance"]["metric_expressions"]["revenue"] == "SUM(amount)"

    def test_context_package_empty_new_fields(self):
        pkg = ContextPackage(
            question="test",
            confidence=0.5,
            confidence_level=ConfidenceLevel.MEDIUM,
            business_concepts=[],
            semantic_mappings=[],
            recommended_tables=[],
            join_paths=[],
            example_queries=[],
            prompt_context="test",
        )
        d = pkg.to_dict()
        assert d["metric_definitions"] == []
        assert d["saved_queries"] == []
        assert d["sql_guidance"] == {}


# ==============================================================================
# Test SQL Snippet Assembly
# ==============================================================================

class TestSQLSnippetAssembly:
    def test_simple_sum(self):
        measures = [MeasureInfo(id="m1", name="amount", agg="sum", expr="amount")]
        snippet = GraphTraverser._assemble_sql_snippet(measures, "simple", None)
        assert snippet == "SUM(amount)"

    def test_count_distinct(self):
        measures = [MeasureInfo(id="m1", name="users", agg="count_distinct", expr="user_id")]
        snippet = GraphTraverser._assemble_sql_snippet(measures, "simple", None)
        assert snippet == "COUNT(DISTINCT user_id)"

    def test_average(self):
        measures = [MeasureInfo(id="m1", name="avg_order", agg="average", expr="order_total")]
        snippet = GraphTraverser._assemble_sql_snippet(measures, "simple", None)
        assert snippet == "AVERAGE(order_total)"

    def test_derived_metric_uses_expression(self):
        measures = [MeasureInfo(id="m1", name="amount", agg="sum", expr="amount")]
        snippet = GraphTraverser._assemble_sql_snippet(
            measures, "derived", "revenue / customer_count"
        )
        assert snippet == "revenue / customer_count"

    def test_no_measures_returns_expression(self):
        snippet = GraphTraverser._assemble_sql_snippet([], "derived", "a + b")
        assert snippet == "a + b"

    def test_no_measures_no_expression_returns_none(self):
        snippet = GraphTraverser._assemble_sql_snippet([], "simple", None)
        assert snippet is None

    def test_measure_without_agg(self):
        measures = [MeasureInfo(id="m1", name="amount", agg="", expr="amount")]
        snippet = GraphTraverser._assemble_sql_snippet(measures, "simple", None)
        assert snippet is None


# ==============================================================================
# Test Metric Chain Resolution
# ==============================================================================

class TestMetricChainResolution:
    @pytest.mark.asyncio
    async def test_resolve_metric_chains_with_results(self, mock_storage):
        mock_storage.query.return_value = [
            {
                "metric_id": "metric_revenue",
                "metric_name": "revenue",
                "metric_label": "Revenue",
                "metric_description": "Total revenue",
                "metric_type_tag": "dbt_metric",
                "metric_type": "simple",
                "metric_expression": None,
                "metric_filter": "is_refunded = false",
                "measures": [
                    {
                        "id": "meas_amount",
                        "name": "amount",
                        "agg": "sum",
                        "expr": "amount",
                        "description": "Order amount",
                        "semantic_model": "orders",
                        "column_id": "col_amount",
                    }
                ],
                "dimensions": ["date", "segment"],
            },
        ]

        traverser = GraphTraverser(storage=mock_storage)
        semantic_entities = [
            {"id": "metric_revenue", "type": "dbt_metric", "name": "revenue"},
        ]
        result = await traverser._resolve_metric_chains(semantic_entities)

        assert len(result) == 1
        metric = result[0]
        assert metric.name == "revenue"
        assert metric.sql_snippet == "SUM(amount)"
        assert len(metric.measures) == 1
        assert metric.measures[0].agg == "sum"
        assert metric.dimensions == ["date", "segment"]
        assert "is_refunded = false" in metric.filters

    @pytest.mark.asyncio
    async def test_resolve_metric_chains_empty(self, mock_storage):
        traverser = GraphTraverser(storage=mock_storage)
        result = await traverser._resolve_metric_chains([])
        assert result == []

    @pytest.mark.asyncio
    async def test_resolve_metric_chains_no_metrics_in_entities(self, mock_storage):
        traverser = GraphTraverser(storage=mock_storage)
        result = await traverser._resolve_metric_chains([
            {"id": "table1", "type": "table", "name": "orders"},
        ])
        assert result == []

    @pytest.mark.asyncio
    async def test_resolve_metric_chains_query_failure(self, mock_storage):
        mock_storage.query.side_effect = Exception("Neo4j error")
        traverser = GraphTraverser(storage=mock_storage)
        result = await traverser._resolve_metric_chains([
            {"id": "m1", "type": "dbt_metric", "name": "test"},
        ])
        assert result == []

    @pytest.mark.asyncio
    async def test_resolve_metric_chains_list_filter(self, mock_storage):
        """Test that list-type metric filters are handled."""
        mock_storage.query.return_value = [
            {
                "metric_id": "m1",
                "metric_name": "filtered_revenue",
                "metric_label": "Filtered Revenue",
                "metric_description": "",
                "metric_type_tag": "dbt_metric",
                "metric_type": "simple",
                "metric_expression": None,
                "metric_filter": ["status = 'active'", "amount > 0"],
                "measures": [],
                "dimensions": [],
            },
        ]

        traverser = GraphTraverser(storage=mock_storage)
        result = await traverser._resolve_metric_chains([
            {"id": "m1", "type": "dbt_metric", "name": "test"},
        ])
        assert len(result) == 1
        assert result[0].filters == ["status = 'active'", "amount > 0"]


# ==============================================================================
# Test Saved Query Resolution
# ==============================================================================

class TestSavedQueryResolution:
    @pytest.mark.asyncio
    async def test_resolve_saved_queries_with_metrics(self, mock_storage):
        mock_storage.query.return_value = [
            {
                "id": "sq1",
                "name": "monthly_revenue",
                "description": "Monthly revenue report",
                "group_by": "metric_time__month, segment",
                "where_clause": "metric_time >= '2025-01-01'",
                "metrics": ["revenue"],
            },
        ]

        traverser = GraphTraverser(storage=mock_storage)
        result = await traverser._resolve_saved_queries([
            {"id": "m1", "type": "dbt_metric", "name": "revenue"},
        ])

        assert len(result) == 1
        sq = result[0]
        assert sq.name == "monthly_revenue"
        assert sq.group_by == ["metric_time__month", "segment"]
        assert sq.metrics == ["revenue"]

    @pytest.mark.asyncio
    async def test_resolve_saved_queries_empty(self, mock_storage):
        traverser = GraphTraverser(storage=mock_storage)
        result = await traverser._resolve_saved_queries([])
        assert result == []

    @pytest.mark.asyncio
    async def test_resolve_saved_queries_from_direct_entities(self, mock_storage):
        traverser = GraphTraverser(storage=mock_storage)
        result = await traverser._resolve_saved_queries([
            {"id": "sq1", "type": "dbt_saved_query", "name": "my_query", "definition": "A saved query"},
        ])
        assert len(result) == 1
        assert result[0].name == "my_query"
        assert result[0].description == "A saved query"

    @pytest.mark.asyncio
    async def test_resolve_saved_queries_query_failure(self, mock_storage):
        mock_storage.query.side_effect = Exception("Connection error")
        traverser = GraphTraverser(storage=mock_storage)
        result = await traverser._resolve_saved_queries([
            {"id": "m1", "type": "dbt_metric", "name": "revenue"},
        ])
        assert result == []


# ==============================================================================
# Test Column Classification
# ==============================================================================

class TestColumnClassification:
    @pytest.mark.asyncio
    async def test_classify_columns_from_semantic_layer(self, mock_storage, sample_tables):
        mock_storage.query.return_value = [
            {"col_id": "col_amount", "sem_type": "dbt_measure", "dim_type": None, "agg": "sum", "expr": "amount", "entity_type": None},
            {"col_id": "col_order_date", "sem_type": "dbt_dimension", "dim_type": "time", "agg": None, "expr": None, "entity_type": None},
            {"col_id": "col_customer_id", "sem_type": "dbt_entity", "dim_type": None, "agg": None, "expr": None, "entity_type": "primary"},
        ]

        traverser = GraphTraverser(storage=mock_storage)
        await traverser._classify_columns(sample_tables)

        cols = {c.name: c for c in sample_tables[0].columns}
        assert cols["amount"].role == ColumnRole.MEASURE
        assert cols["amount"].measure_agg == "sum"
        assert cols["amount"].measure_expr == "amount"
        assert cols["order_date"].role == ColumnRole.TEMPORAL
        assert cols["customer_id"].role == ColumnRole.KEY
        # order_id has is_primary_key=True, no semantic link, should be KEY
        assert cols["order_id"].role == ColumnRole.KEY

    @pytest.mark.asyncio
    async def test_classify_columns_fallback_to_pk_fk(self, mock_storage, sample_tables):
        """When no semantic layer data, fall back to PK/FK flags."""
        mock_storage.query.return_value = []

        traverser = GraphTraverser(storage=mock_storage)
        await traverser._classify_columns(sample_tables)

        cols = {c.name: c for c in sample_tables[0].columns}
        assert cols["order_id"].role == ColumnRole.KEY
        assert cols["customer_id"].role == ColumnRole.KEY
        # amount → MEASURE via name heuristic (*_amount suffix is not present,
        # but "amount" doesn't match any pattern, so stays ATTRIBUTE)
        assert cols["amount"].role == ColumnRole.ATTRIBUTE
        # order_date → TEMPORAL via name heuristic (*_date suffix)
        assert cols["order_date"].role == ColumnRole.TEMPORAL

    @pytest.mark.asyncio
    async def test_classify_columns_query_failure(self, mock_storage, sample_tables):
        """Query failure should still classify by PK/FK flags."""
        mock_storage.query.side_effect = Exception("Neo4j error")

        traverser = GraphTraverser(storage=mock_storage)
        await traverser._classify_columns(sample_tables)

        cols = {c.name: c for c in sample_tables[0].columns}
        assert cols["order_id"].role == ColumnRole.KEY
        assert cols["customer_id"].role == ColumnRole.KEY

    @pytest.mark.asyncio
    async def test_classify_columns_empty_tables(self, mock_storage):
        traverser = GraphTraverser(storage=mock_storage)
        await traverser._classify_columns([])
        # Should not raise

    @pytest.mark.asyncio
    async def test_classify_dimension_categorical(self, mock_storage):
        tables = [
            TableRecommendation(
                canonical_id="t1", name="test", description=None,
                relevance_score=0.9, relevance_reason="test",
                columns=[
                    ColumnInfo(canonical_id="col_seg", name="segment", data_type="STRING"),
                ],
            ),
        ]
        mock_storage.query.return_value = [
            {"col_id": "col_seg", "sem_type": "dbt_dimension", "dim_type": "categorical", "agg": None, "expr": None, "entity_type": None},
        ]

        traverser = GraphTraverser(storage=mock_storage)
        await traverser._classify_columns(tables)
        assert tables[0].columns[0].role == ColumnRole.DIMENSION


# ==============================================================================
# Test SQL Guidance Building
# ==============================================================================

class TestSQLGuidanceBuilding:
    def test_build_sql_guidance_with_metrics(self, sample_metric, sample_tables, sample_glossary_matches):
        guidance = ContextPackager._build_sql_guidance(
            [sample_metric], sample_tables, sample_glossary_matches
        )
        assert guidance["metric_expressions"]["revenue"] == "SUM(amount)"
        assert len(guidance["business_rules"]) == 1
        assert "revenue" in guidance["business_rules"][0]

    def test_build_sql_guidance_with_measure_columns(self):
        tables = [
            TableRecommendation(
                canonical_id="t1", name="fct_orders", description=None,
                relevance_score=0.9, relevance_reason="test",
                columns=[
                    ColumnInfo(
                        canonical_id="col1", name="amount", data_type="NUMERIC",
                        role=ColumnRole.MEASURE, measure_agg="sum",
                    ),
                ],
            ),
        ]
        guidance = ContextPackager._build_sql_guidance([], tables, None)
        assert len(guidance["recommended_aggregations"]) == 1
        agg = guidance["recommended_aggregations"][0]
        assert agg["column"] == "fct_orders.amount"
        assert agg["agg"] == "SUM"

    def test_build_sql_guidance_with_recommended_filters(self):
        tables = [
            TableRecommendation(
                canonical_id="t1", name="fct_orders", description=None,
                relevance_score=0.9, relevance_reason="test",
                columns=[],
                recommended_filters=["is_refunded = false"],
            ),
        ]
        guidance = ContextPackager._build_sql_guidance([], tables, None)
        assert len(guidance["recommended_filters"]) == 1
        assert guidance["recommended_filters"][0]["condition"] == "is_refunded = false"

    def test_build_sql_guidance_grain_hints(self):
        tables = [
            TableRecommendation(
                canonical_id="t1", name="fct_orders",
                description="Fact table: one row per order line item",
                relevance_score=0.9, relevance_reason="test",
                columns=[],
            ),
        ]
        guidance = ContextPackager._build_sql_guidance([], tables, None)
        assert len(guidance["grain_hints"]) == 1
        assert guidance["grain_hints"][0]["table"] == "fct_orders"

    def test_build_sql_guidance_empty(self):
        guidance = ContextPackager._build_sql_guidance([], [], None)
        assert guidance["metric_expressions"] == {}
        assert guidance["recommended_aggregations"] == []
        assert guidance["recommended_filters"] == []
        assert guidance["business_rules"] == []
        assert guidance["grain_hints"] == []

    def test_build_sql_guidance_metric_filters(self, sample_metric):
        guidance = ContextPackager._build_sql_guidance([sample_metric], [], None)
        metric_filters = [
            f for f in guidance["recommended_filters"]
            if f.get("metric") == "revenue"
        ]
        assert len(metric_filters) == 1
        assert metric_filters[0]["condition"] == "is_refunded = false"


# ==============================================================================
# Test Prompt Context Generation with New Sections
# ==============================================================================

class TestPromptContextEnriched:
    def test_prompt_includes_metric_definitions(self, sample_metric):
        packager = ContextPackager()
        prompt = packager._generate_prompt_context(
            question="What is our revenue?",
            concepts=[],
            intents=[],
            mappings=[],
            tables=[],
            join_paths=[],
            examples=[],
            user_context=None,
            metric_definitions=[sample_metric],
        )
        assert "# Metric Definitions" in prompt
        assert "## revenue (simple metric)" in prompt
        assert "SQL: SUM(amount)" in prompt
        assert "Valid dimensions: date, customer_segment, product" in prompt
        assert "Default filter: is_refunded = false" in prompt

    def test_prompt_includes_column_roles(self):
        tables = [
            TableRecommendation(
                canonical_id="t1", name="fct_orders", description=None,
                relevance_score=0.9, relevance_reason="test",
                columns=[
                    ColumnInfo(
                        canonical_id="c1", name="amount", data_type="NUMERIC",
                        role=ColumnRole.MEASURE, measure_agg="sum",
                        is_relevant=True,
                    ),
                    ColumnInfo(
                        canonical_id="c2", name="order_date", data_type="DATE",
                        role=ColumnRole.TEMPORAL,
                        is_relevant=True,
                    ),
                    ColumnInfo(
                        canonical_id="c3", name="customer_id", data_type="STRING",
                        role=ColumnRole.KEY,
                        is_relevant=True,
                    ),
                    ColumnInfo(
                        canonical_id="c4", name="segment", data_type="STRING",
                        role=ColumnRole.DIMENSION,
                        is_relevant=True,
                    ),
                ],
            ),
        ]
        packager = ContextPackager()
        prompt = packager._generate_prompt_context(
            question="test",
            concepts=[],
            intents=[],
            mappings=[],
            tables=tables,
            join_paths=[],
            examples=[],
            user_context=None,
        )
        assert "[MEASURE: SUM]" in prompt
        assert "[TEMPORAL]" in prompt
        assert "[KEY]" in prompt
        assert "[DIMENSION]" in prompt

    def test_prompt_includes_sql_guidance(self):
        sql_guidance = {
            "metric_expressions": {"revenue": "SUM(amount)"},
            "recommended_aggregations": [],
            "recommended_filters": [
                {"table": "fct_orders", "condition": "is_refunded = false"},
            ],
            "business_rules": ["Revenue = SUM(amount) WHERE is_refunded = false"],
            "grain_hints": [],
        }
        packager = ContextPackager()
        prompt = packager._generate_prompt_context(
            question="test",
            concepts=[],
            intents=[],
            mappings=[],
            tables=[],
            join_paths=[],
            examples=[],
            user_context=None,
            sql_guidance=sql_guidance,
        )
        assert "# SQL Generation Guidance" in prompt
        assert "## Aggregations" in prompt
        assert 'For "revenue": use SUM(amount)' in prompt
        assert "## Business Rules" in prompt
        assert "## Filters" in prompt
        assert "is_refunded = false" in prompt

    def test_prompt_includes_saved_query_templates(self, sample_saved_query):
        packager = ContextPackager()
        prompt = packager._generate_prompt_context(
            question="test",
            concepts=[],
            intents=[],
            mappings=[],
            tables=[],
            join_paths=[],
            examples=[],
            user_context=None,
            saved_queries=[sample_saved_query],
        )
        assert "# Query Templates" in prompt
        assert "## monthly_revenue" in prompt
        assert "Metrics: revenue, customer_count" in prompt
        assert "Group by: metric_time__month, customer_segment" in prompt

    def test_prompt_omits_empty_sections(self):
        packager = ContextPackager()
        prompt = packager._generate_prompt_context(
            question="test",
            concepts=[],
            intents=[],
            mappings=[],
            tables=[],
            join_paths=[],
            examples=[],
            user_context=None,
        )
        assert "# Metric Definitions" not in prompt
        assert "# SQL Generation Guidance" not in prompt
        assert "# Query Templates" not in prompt

    def test_prompt_attribute_columns_no_role_tag(self):
        """Columns with ATTRIBUTE role should not show a role tag."""
        tables = [
            TableRecommendation(
                canonical_id="t1", name="test", description=None,
                relevance_score=0.9, relevance_reason="test",
                columns=[
                    ColumnInfo(
                        canonical_id="c1", name="description", data_type="STRING",
                        role=ColumnRole.ATTRIBUTE,
                        is_relevant=True,
                    ),
                ],
            ),
        ]
        packager = ContextPackager()
        prompt = packager._generate_prompt_context(
            question="test", concepts=[], intents=[], mappings=[],
            tables=tables, join_paths=[], examples=[], user_context=None,
        )
        assert "[ATTRIBUTE]" not in prompt
        assert "- description (STRING)" in prompt


# ==============================================================================
# Test Role-Based Metric Scoring
# ==============================================================================

class TestRoleBasedScoring:
    def test_score_metrics_by_role(self, mock_storage):
        """Test that metrics get scored based on role name patterns."""
        generator = ContextGenerator(storage=mock_storage)

        # Create mock role scorer
        mock_scorer = MagicMock()
        mock_scorer._score_name_patterns = MagicMock(side_effect=lambda name, role: 1.0 if "revenue" in name else 0.0)
        generator._role_scorer = mock_scorer

        from knowledge_extraction.personalization import RoleType
        metrics = [
            MetricDefinition(id="m1", name="revenue", label="Revenue", description="", metric_type="simple"),
            MetricDefinition(id="m2", name="page_views", label="Page Views", description="", metric_type="simple"),
        ]

        generator._score_metrics_by_role(metrics, RoleType.FINANCE)

        assert metrics[0].relevance_score == 1.0  # min(1.0, 0.7 + 0.3 * 1.0)
        assert metrics[1].relevance_score == 0.0
        # Revenue should be first after sorting
        assert metrics[0].name == "revenue"

    def test_score_metrics_empty(self, mock_storage):
        generator = ContextGenerator(storage=mock_storage)
        generator._score_metrics_by_role([], None)  # Should not raise

    def test_boost_join_paths_by_role(self):
        join_paths = [
            JoinPath(tables=["t1", "t2"], path_confidence=0.8),
            JoinPath(tables=["t3", "t4"], path_confidence=0.8),
        ]
        score_map = {"t1": 0.9, "t2": 0.8, "t3": 0.0, "t4": 0.0}

        ContextGenerator._boost_join_paths_by_role(join_paths, score_map)

        # First path should be boosted (both tables have role scores)
        assert join_paths[0].path_confidence == pytest.approx(0.8 * 1.15, rel=1e-3)
        # Second path should not be boosted
        assert join_paths[1].path_confidence == 0.8
        # First path should sort first
        assert join_paths[0].path_confidence > join_paths[1].path_confidence

    def test_boost_join_paths_empty(self):
        ContextGenerator._boost_join_paths_by_role([], {})  # Should not raise

    def test_populate_role_filters_finance(self, mock_storage):
        generator = ContextGenerator(storage=mock_storage)
        tables = [
            TableRecommendation(
                canonical_id="t1", name="fct_orders", description=None,
                relevance_score=0.9, relevance_reason="test", columns=[],
            ),
            TableRecommendation(
                canonical_id="t2", name="fct_invoices", description=None,
                relevance_score=0.8, relevance_reason="test", columns=[],
            ),
        ]
        from knowledge_extraction.personalization import RoleType
        generator._populate_role_filters(tables, RoleType.FINANCE)

        # fct_orders contains "order" -> should get finance filters
        assert "is_refunded = false" in tables[0].recommended_filters
        # fct_invoices contains "invoice" -> should get finance filters
        assert "status = 'paid'" in tables[1].recommended_filters

    def test_populate_role_filters_sales(self, mock_storage):
        generator = ContextGenerator(storage=mock_storage)
        tables = [
            TableRecommendation(
                canonical_id="t1", name="fct_orders", description=None,
                relevance_score=0.9, relevance_reason="test", columns=[],
            ),
        ]
        from knowledge_extraction.personalization import RoleType
        generator._populate_role_filters(tables, RoleType.SALES)
        assert "is_closed_won = true" in tables[0].recommended_filters

    def test_populate_role_filters_no_match(self, mock_storage):
        generator = ContextGenerator(storage=mock_storage)
        tables = [
            TableRecommendation(
                canonical_id="t1", name="dim_countries", description=None,
                relevance_score=0.9, relevance_reason="test", columns=[],
            ),
        ]
        from knowledge_extraction.personalization import RoleType
        generator._populate_role_filters(tables, RoleType.DATA)
        assert tables[0].recommended_filters == []


# ==============================================================================
# Test Packaging Integration
# ==============================================================================

class TestPackagingIntegration:
    def test_package_includes_new_fields(self, sample_metric, sample_saved_query, sample_glossary_matches):
        packager = ContextPackager()
        traversal_result = TraversalResult(
            glossary_matches=sample_glossary_matches,
            semantic_mappings=[],
            recommended_tables=[
                TableRecommendation(
                    canonical_id="t1", name="fct_orders",
                    description="one row per order",
                    relevance_score=0.9, relevance_reason="test",
                    columns=[
                        ColumnInfo(
                            canonical_id="c1", name="amount", data_type="NUMERIC",
                            role=ColumnRole.MEASURE, measure_agg="sum",
                        ),
                    ],
                ),
            ],
            join_paths=[],
            metric_definitions=[sample_metric],
            saved_queries=[sample_saved_query],
        )

        pkg = packager.package(
            question="What is our revenue?",
            concepts=[
                BusinessConcept(concept="revenue", original_text="revenue", position=0, type=ConceptType.METRIC),
            ],
            intents=[IntentType.AGGREGATE],
            traversal_result=traversal_result,
            example_queries=[],
        )

        assert len(pkg.metric_definitions) == 1
        assert pkg.metric_definitions[0].name == "revenue"
        assert len(pkg.saved_queries) == 1
        assert pkg.saved_queries[0].name == "monthly_revenue"
        assert "metric_expressions" in pkg.sql_guidance
        assert pkg.sql_guidance["metric_expressions"]["revenue"] == "SUM(amount)"

        # Check prompt contains new sections
        assert "# Metric Definitions" in pkg.prompt_context
        assert "# SQL Generation Guidance" in pkg.prompt_context
        assert "# Query Templates" in pkg.prompt_context

    def test_package_graceful_degradation_no_metrics(self):
        """Without semantic layer data, package should work identically to before."""
        packager = ContextPackager()
        traversal_result = TraversalResult(
            recommended_tables=[
                TableRecommendation(
                    canonical_id="t1", name="orders", description=None,
                    relevance_score=0.9, relevance_reason="test",
                    columns=[
                        ColumnInfo(canonical_id="c1", name="id", data_type="STRING", is_primary_key=True),
                    ],
                ),
            ],
        )

        pkg = packager.package(
            question="Show me orders",
            concepts=[
                BusinessConcept(concept="orders", original_text="orders", position=0, type=ConceptType.ENTITY),
            ],
            intents=[IntentType.LOOKUP],
            traversal_result=traversal_result,
            example_queries=[],
        )

        assert pkg.metric_definitions == []
        assert pkg.saved_queries == []
        assert pkg.sql_guidance["metric_expressions"] == {}
        assert "# Metric Definitions" not in pkg.prompt_context
        assert "# SQL Generation Guidance" not in pkg.prompt_context
        assert "# Query Templates" not in pkg.prompt_context


# ==============================================================================
# Test TraversalResult with new fields
# ==============================================================================

class TestTraversalResultEnriched:
    def test_traversal_result_new_fields(self, sample_metric, sample_saved_query):
        result = TraversalResult(
            metric_definitions=[sample_metric],
            saved_queries=[sample_saved_query],
        )
        assert len(result.metric_definitions) == 1
        assert len(result.saved_queries) == 1

    def test_traversal_result_defaults(self):
        result = TraversalResult()
        assert result.metric_definitions == []
        assert result.saved_queries == []


# ==============================================================================
# Test Join Inference (Phase A)
# ==============================================================================

def _make_table(name, canonical_id, columns):
    """Helper to build a TableRecommendation with columns."""
    return TableRecommendation(
        canonical_id=canonical_id,
        name=name,
        description=f"Table {name}",
        relevance_score=0.8,
        relevance_reason="test",
        columns=[
            ColumnInfo(canonical_id=f"{canonical_id}:{c}", name=c, data_type="STRING")
            for c in columns
        ],
    )


class TestJoinInferenceColumnNames:
    """Tests for _infer_joins_from_column_names."""

    def test_shared_column_produces_join(self, mock_storage):
        traverser = GraphTraverser(mock_storage)
        t1 = _make_table("fct_orders", "t1", ["order_id", "customer_id", "amount"])
        t2 = _make_table("dim_customers", "t2", ["customer_id", "customer_name", "segment"])
        joins = traverser._infer_joins_from_column_names([t1, t2], [])
        assert len(joins) == 1
        assert joins[0].tables == ["t1", "t2"]
        assert joins[0].conditions[0].left_column_name == "customer_id"
        assert joins[0].conditions[0].source == "column_name_match"

    def test_id_suffix_higher_confidence(self, mock_storage):
        traverser = GraphTraverser(mock_storage)
        t1 = _make_table("a", "t1", ["customer_id", "region"])
        t2 = _make_table("b", "t2", ["customer_id", "region"])
        joins = traverser._infer_joins_from_column_names([t1, t2], [])
        assert len(joins) == 1
        # Only _id/_key/_code columns are used as join keys
        conds = {c.left_column_name: c.confidence for c in joins[0].conditions}
        assert conds["customer_id"] == 0.85  # _id suffix
        assert "region" not in conds  # non-key columns excluded from joins

    def test_generic_names_excluded(self, mock_storage):
        traverser = GraphTraverser(mock_storage)
        t1 = _make_table("a", "t1", ["id", "name", "type", "customer_id"])
        t2 = _make_table("b", "t2", ["id", "name", "type", "customer_id"])
        joins = traverser._infer_joins_from_column_names([t1, t2], [])
        assert len(joins) == 1
        col_names = [c.left_column_name for c in joins[0].conditions]
        assert "id" not in col_names
        assert "name" not in col_names
        assert "type" not in col_names
        assert "customer_id" in col_names

    def test_short_names_excluded(self, mock_storage):
        """Column names <= 3 chars are excluded."""
        traverser = GraphTraverser(mock_storage)
        t1 = _make_table("a", "t1", ["src", "dst", "customer_id"])
        t2 = _make_table("b", "t2", ["src", "dst", "customer_id"])
        joins = traverser._infer_joins_from_column_names([t1, t2], [])
        assert len(joins) == 1
        col_names = [c.left_column_name for c in joins[0].conditions]
        assert "src" not in col_names
        assert "customer_id" in col_names

    def test_skip_already_joined_pairs(self, mock_storage):
        traverser = GraphTraverser(mock_storage)
        t1 = _make_table("a", "t1", ["customer_id"])
        t2 = _make_table("b", "t2", ["customer_id"])
        existing = [JoinPath(
            tables=["t1", "t2"],
            table_names=["a", "b"],
            conditions=[],
            path_confidence=0.95,
            path_length=1,
        )]
        joins = traverser._infer_joins_from_column_names([t1, t2], existing)
        assert len(joins) == 0

    def test_no_shared_columns(self, mock_storage):
        traverser = GraphTraverser(mock_storage)
        t1 = _make_table("a", "t1", ["order_id", "amount"])
        t2 = _make_table("b", "t2", ["customer_id", "name_long"])
        joins = traverser._infer_joins_from_column_names([t1, t2], [])
        assert len(joins) == 0

    def test_single_table_returns_empty(self, mock_storage):
        traverser = GraphTraverser(mock_storage)
        t1 = _make_table("a", "t1", ["customer_id"])
        joins = traverser._infer_joins_from_column_names([t1], [])
        assert len(joins) == 0

    def test_path_confidence_uses_best(self, mock_storage):
        """Path confidence = max condition confidence."""
        traverser = GraphTraverser(mock_storage)
        t1 = _make_table("a", "t1", ["customer_id", "region"])
        t2 = _make_table("b", "t2", ["customer_id", "region"])
        joins = traverser._infer_joins_from_column_names([t1, t2], [])
        assert joins[0].path_confidence == 0.85  # max of 0.85, 0.70


class TestJoinInferenceSemanticEntities:
    """Tests for _infer_joins_from_semantic_entities."""

    @pytest.mark.asyncio
    async def test_semantic_entity_join(self, mock_storage):
        """Two tables sharing a foreign entity produce a join."""
        mock_storage.query = MagicMock(return_value=[
            {"table_id": "t1", "table_name": "fct_mrr", "entity_name": "customer",
             "entity_type": "foreign", "entity_expr": "customer_id", "semantic_model_name": "mrr"},
            {"table_id": "t2", "table_name": "dim_customers", "entity_name": "customer",
             "entity_type": "primary", "entity_expr": "customer_id", "semantic_model_name": "customers"},
        ])
        traverser = GraphTraverser(mock_storage)
        t1 = _make_table("fct_mrr", "t1", ["customer_id", "mrr_amount"])
        t2 = _make_table("dim_customers", "t2", ["customer_id", "segment"])
        joins = await traverser._infer_joins_from_semantic_entities([t1, t2])
        assert len(joins) == 1
        assert joins[0].path_confidence == 0.95
        assert joins[0].conditions[0].source == "semantic_entity"
        assert joins[0].conditions[0].left_column_name == "customer_id"

    @pytest.mark.asyncio
    async def test_semantic_no_results(self, mock_storage):
        """No semantic model entities returns empty."""
        mock_storage.query = MagicMock(return_value=[])
        traverser = GraphTraverser(mock_storage)
        t1 = _make_table("a", "t1", ["x"])
        t2 = _make_table("b", "t2", ["y"])
        joins = await traverser._infer_joins_from_semantic_entities([t1, t2])
        assert len(joins) == 0

    @pytest.mark.asyncio
    async def test_semantic_query_failure(self, mock_storage):
        """Query failure returns empty, doesn't crash."""
        mock_storage.query = MagicMock(side_effect=Exception("Neo4j down"))
        traverser = GraphTraverser(mock_storage)
        t1 = _make_table("a", "t1", ["x"])
        t2 = _make_table("b", "t2", ["y"])
        joins = await traverser._infer_joins_from_semantic_entities([t1, t2])
        assert len(joins) == 0

    @pytest.mark.asyncio
    async def test_semantic_multiple_shared_entities(self, mock_storage):
        """Tables sharing multiple entities get multiple join conditions."""
        mock_storage.query = MagicMock(return_value=[
            {"table_id": "t1", "table_name": "a", "entity_name": "customer",
             "entity_type": "foreign", "entity_expr": "customer_id", "semantic_model_name": "m1"},
            {"table_id": "t1", "table_name": "a", "entity_name": "account",
             "entity_type": "foreign", "entity_expr": "account_id", "semantic_model_name": "m1"},
            {"table_id": "t2", "table_name": "b", "entity_name": "customer",
             "entity_type": "primary", "entity_expr": "customer_id", "semantic_model_name": "m2"},
            {"table_id": "t2", "table_name": "b", "entity_name": "account",
             "entity_type": "foreign", "entity_expr": "account_id", "semantic_model_name": "m2"},
        ])
        traverser = GraphTraverser(mock_storage)
        t1 = _make_table("a", "t1", ["customer_id", "account_id"])
        t2 = _make_table("b", "t2", ["customer_id", "account_id"])
        joins = await traverser._infer_joins_from_semantic_entities([t1, t2])
        assert len(joins) == 1
        assert len(joins[0].conditions) == 2
        cond_names = {c.left_column_name for c in joins[0].conditions}
        assert "customer_id" in cond_names
        assert "account_id" in cond_names


class TestDiscoverJoinPathsIntegration:
    """Tests for the full _discover_join_paths pipeline."""

    @pytest.mark.asyncio
    async def test_discover_combines_semantic_and_name(self, mock_storage):
        """Semantic joins found first, name joins fill gaps."""
        # First call: _discover_observed_joins (returns empty)
        # Second call: _infer_joins_from_semantic_entities (returns semantic entities)
        mock_storage.query = MagicMock(side_effect=[
            [],  # observed joins query
            [    # semantic entities query
                {"table_id": "t1", "table_name": "a", "entity_name": "customer",
                 "entity_type": "foreign", "entity_expr": "customer_id", "semantic_model_name": "m1"},
                {"table_id": "t2", "table_name": "b", "entity_name": "customer",
                 "entity_type": "primary", "entity_expr": "customer_id", "semantic_model_name": "m2"},
            ],
        ])
        traverser = GraphTraverser(mock_storage)
        t1 = _make_table("a", "t1", ["customer_id", "plan_id"])
        t2 = _make_table("b", "t2", ["customer_id", "segment"])
        t3 = _make_table("c", "t3", ["plan_id", "plan_name"])
        joins = await traverser._discover_join_paths([t1, t2, t3])
        # t1-t2: semantic join (customer_id)
        # t1-t3: column name join (plan_id)
        assert len(joins) == 2
        sources = {j.conditions[0].source for j in joins}
        assert "semantic_entity" in sources
        assert "column_name_match" in sources

    @pytest.mark.asyncio
    async def test_discover_single_table_returns_empty(self, mock_storage):
        traverser = GraphTraverser(mock_storage)
        t1 = _make_table("a", "t1", ["x"])
        joins = await traverser._discover_join_paths([t1])
        assert len(joins) == 0


# ==============================================================================
# Test Column Pruning (Phase B)
# ==============================================================================

class TestColumnRelevanceMarking:
    """Tests for _mark_relevant_columns."""

    def _make_packager(self, **kwargs):
        return ContextPackager(PackagingConfig(**kwargs))

    def test_concept_match_marks_relevant(self):
        """Column name matching a concept is marked relevant."""
        packager = self._make_packager()
        tables = [_make_table("t", "t1", ["revenue", "created_at", "misc"])]
        concepts = [BusinessConcept(
            concept="revenue", original_text="revenue",
            position=0, type=ConceptType.METRIC,
        )]
        packager._mark_relevant_columns(tables, concepts, [], None)
        cols = {c.name: c for c in tables[0].columns}
        assert cols["revenue"].is_relevant is True
        assert cols["misc"].is_relevant is False

    def test_concept_synonym_match(self):
        """Column matching a concept synonym is marked relevant."""
        packager = self._make_packager()
        tables = [_make_table("t", "t1", ["mrr_amount", "other"])]
        concepts = [BusinessConcept(
            concept="mrr", original_text="MRR",
            position=0, type=ConceptType.METRIC,
            synonyms=["monthly recurring revenue"],
        )]
        packager._mark_relevant_columns(tables, concepts, [], None)
        cols = {c.name: c for c in tables[0].columns}
        assert cols["mrr_amount"].is_relevant is True

    def test_semantic_role_marks_relevant(self):
        """Columns with non-ATTRIBUTE roles are marked relevant."""
        packager = self._make_packager()
        tables = [TableRecommendation(
            canonical_id="t1", name="t", description=None,
            relevance_score=0.9, relevance_reason="test",
            columns=[
                ColumnInfo(canonical_id="c1", name="amount", data_type="NUMERIC",
                           role=ColumnRole.MEASURE, measure_agg="sum"),
                ColumnInfo(canonical_id="c2", name="order_date", data_type="DATE",
                           role=ColumnRole.TEMPORAL),
                ColumnInfo(canonical_id="c3", name="segment", data_type="STRING",
                           role=ColumnRole.DIMENSION),
                ColumnInfo(canonical_id="c4", name="notes", data_type="STRING",
                           role=ColumnRole.ATTRIBUTE),
            ],
        )]
        packager._mark_relevant_columns(tables, [], [], None)
        cols = {c.name: c for c in tables[0].columns}
        assert cols["amount"].is_relevant is True
        assert cols["order_date"].is_relevant is True
        assert cols["segment"].is_relevant is False
        assert cols["notes"].is_relevant is False

    def test_pk_fk_marks_relevant(self):
        """PK and FK columns are always marked relevant."""
        packager = self._make_packager()
        tables = [TableRecommendation(
            canonical_id="t1", name="t", description=None,
            relevance_score=0.9, relevance_reason="test",
            columns=[
                ColumnInfo(canonical_id="c1", name="order_id", data_type="STRING",
                           is_primary_key=True),
                ColumnInfo(canonical_id="c2", name="customer_id", data_type="STRING",
                           is_foreign_key=True),
                ColumnInfo(canonical_id="c3", name="misc_col", data_type="STRING"),
            ],
        )]
        packager._mark_relevant_columns(tables, [], [], None)
        cols = {c.name: c for c in tables[0].columns}
        assert cols["order_id"].is_relevant is True
        assert cols["customer_id"].is_relevant is True
        assert cols["misc_col"].is_relevant is False

    def test_join_column_marks_relevant(self):
        """Columns used in join conditions are marked relevant."""
        packager = self._make_packager()
        tables = [_make_table("t", "t1", ["customer_id", "amount", "misc"])]
        join_paths = [JoinPath(
            tables=["t1", "t2"],
            table_names=["t", "other"],
            conditions=[JoinCondition(
                left_column="t1:customer_id",
                right_column="t2:customer_id",
                left_column_name="customer_id",
                right_column_name="customer_id",
            )],
            path_confidence=0.85,
            path_length=1,
        )]
        packager._mark_relevant_columns(tables, [], join_paths, None)
        cols = {c.name: c for c in tables[0].columns}
        assert cols["customer_id"].is_relevant is True
        assert cols["misc"].is_relevant is False

    def test_glossary_match_marks_relevant(self):
        """Columns matching glossary terms are marked relevant."""
        packager = self._make_packager()
        tables = [_make_table("t", "t1", ["revenue", "misc", "churn"])]
        glossary = [
            GlossaryTermMatch(
                term_id="g1", term_name="revenue",
                definition="Total revenue", match_type=MatchType.EXACT,
                match_confidence=1.0,
            ),
            GlossaryTermMatch(
                term_id="g2", term_name="churn",
                definition="Customer churn", match_type=MatchType.EXACT,
                match_confidence=1.0,
            ),
        ]
        packager._mark_relevant_columns(tables, [], [], glossary)
        cols = {c.name: c for c in tables[0].columns}
        assert cols["revenue"].is_relevant is True
        assert cols["churn"].is_relevant is True
        assert cols["misc"].is_relevant is False

    def test_empty_inputs_no_crash(self):
        """Empty inputs don't crash."""
        packager = self._make_packager()
        packager._mark_relevant_columns([], [], [], None)

    def test_combined_rules(self):
        """Multiple rules combine to mark all relevant columns."""
        packager = self._make_packager()
        tables = [TableRecommendation(
            canonical_id="t1", name="fct_orders", description=None,
            relevance_score=0.9, relevance_reason="test",
            columns=[
                ColumnInfo(canonical_id="c1", name="order_id", data_type="STRING",
                           is_primary_key=True),
                ColumnInfo(canonical_id="c2", name="amount", data_type="NUMERIC",
                           role=ColumnRole.MEASURE, measure_agg="sum"),
                ColumnInfo(canonical_id="c3", name="customer_id", data_type="STRING",
                           is_foreign_key=True),
                ColumnInfo(canonical_id="c4", name="status", data_type="STRING"),
                ColumnInfo(canonical_id="c5", name="internal_flag", data_type="BOOLEAN"),
            ],
        )]
        concepts = [BusinessConcept(
            concept="status", original_text="status",
            position=0, type=ConceptType.DIMENSION,
        )]
        packager._mark_relevant_columns(tables, concepts, [], None)
        cols = {c.name: c for c in tables[0].columns}
        assert cols["order_id"].is_relevant is True     # PK
        assert cols["amount"].is_relevant is True       # MEASURE role
        assert cols["customer_id"].is_relevant is True  # FK
        assert cols["status"].is_relevant is True       # concept match
        assert cols["internal_flag"].is_relevant is False


class TestTwoTierColumnRendering:
    """Tests for two-tier column display in prompt context."""

    def test_relevant_columns_shown_in_full(self):
        """Relevant columns are rendered with full detail."""
        tables = [TableRecommendation(
            canonical_id="t1", name="fct_orders", description=None,
            relevance_score=0.9, relevance_reason="test",
            columns=[
                ColumnInfo(canonical_id="c1", name="amount", data_type="NUMERIC",
                           role=ColumnRole.MEASURE, measure_agg="sum",
                           description="Order amount", is_relevant=True),
                ColumnInfo(canonical_id="c2", name="misc", data_type="STRING",
                           is_relevant=False),
            ],
        )]
        packager = ContextPackager()
        prompt = packager._generate_prompt_context(
            question="test", concepts=[], intents=[], mappings=[],
            tables=tables, join_paths=[], examples=[], user_context=None,
        )
        assert "- amount (NUMERIC) [MEASURE: SUM]" in prompt
        assert "Order amount" in prompt

    def test_background_columns_shown_compact(self):
        """Non-relevant columns are shown in compact list."""
        tables = [TableRecommendation(
            canonical_id="t1", name="fct_orders", description=None,
            relevance_score=0.9, relevance_reason="test",
            columns=[
                ColumnInfo(canonical_id="c1", name="amount", data_type="NUMERIC",
                           role=ColumnRole.MEASURE, measure_agg="sum",
                           is_relevant=True),
                ColumnInfo(canonical_id="c2", name="internal_flag", data_type="BOOLEAN",
                           is_relevant=False),
                ColumnInfo(canonical_id="c3", name="created_at", data_type="TIMESTAMP",
                           is_relevant=False),
            ],
        )]
        packager = ContextPackager()
        prompt = packager._generate_prompt_context(
            question="test", concepts=[], intents=[], mappings=[],
            tables=tables, join_paths=[], examples=[], user_context=None,
        )
        assert "Other columns: internal_flag (BOOLEAN), created_at (TIMESTAMP)" in prompt

    def test_no_background_when_disabled(self):
        """Background columns hidden when show_background_columns=False."""
        tables = [TableRecommendation(
            canonical_id="t1", name="fct_orders", description=None,
            relevance_score=0.9, relevance_reason="test",
            columns=[
                ColumnInfo(canonical_id="c1", name="amount", data_type="NUMERIC",
                           is_relevant=True),
                ColumnInfo(canonical_id="c2", name="misc", data_type="STRING",
                           is_relevant=False),
            ],
        )]
        packager = ContextPackager(PackagingConfig(show_background_columns=False))
        prompt = packager._generate_prompt_context(
            question="test", concepts=[], intents=[], mappings=[],
            tables=tables, join_paths=[], examples=[], user_context=None,
        )
        assert "Other columns" not in prompt
        assert "misc" not in prompt

    def test_pruning_disabled_shows_all(self):
        """With prune_columns=False, all columns shown in full."""
        tables = [TableRecommendation(
            canonical_id="t1", name="fct_orders", description=None,
            relevance_score=0.9, relevance_reason="test",
            columns=[
                ColumnInfo(canonical_id="c1", name="amount", data_type="NUMERIC",
                           role=ColumnRole.MEASURE, measure_agg="sum"),
                ColumnInfo(canonical_id="c2", name="misc", data_type="STRING"),
            ],
        )]
        packager = ContextPackager(PackagingConfig(prune_columns=False))
        prompt = packager._generate_prompt_context(
            question="test", concepts=[], intents=[], mappings=[],
            tables=tables, join_paths=[], examples=[], user_context=None,
        )
        assert "- amount (NUMERIC) [MEASURE: SUM]" in prompt
        assert "- misc (STRING)" in prompt
        assert "Other columns" not in prompt

    def test_max_relevant_columns_enforced(self):
        """Only max_relevant_columns are shown in full detail."""
        columns = [
            ColumnInfo(canonical_id=f"c{i}", name=f"col_{i}", data_type="STRING",
                       is_relevant=True)
            for i in range(20)
        ]
        tables = [TableRecommendation(
            canonical_id="t1", name="wide_table", description=None,
            relevance_score=0.9, relevance_reason="test",
            columns=columns,
        )]
        packager = ContextPackager(PackagingConfig(max_relevant_columns=5))
        prompt = packager._generate_prompt_context(
            question="test", concepts=[], intents=[], mappings=[],
            tables=tables, join_paths=[], examples=[], user_context=None,
        )
        # Only first 5 should appear in full format
        assert "- col_0 (STRING)" in prompt
        assert "- col_4 (STRING)" in prompt
        # col_5 through col_19 should NOT appear in full format
        assert "- col_5 (STRING)" not in prompt

    def test_all_irrelevant_columns_go_to_background(self):
        """When no columns are relevant, all go to background."""
        tables = [TableRecommendation(
            canonical_id="t1", name="t", description=None,
            relevance_score=0.9, relevance_reason="test",
            columns=[
                ColumnInfo(canonical_id="c1", name="a", data_type="STRING"),
                ColumnInfo(canonical_id="c2", name="b", data_type="INT64"),
            ],
        )]
        packager = ContextPackager()
        prompt = packager._generate_prompt_context(
            question="test", concepts=[], intents=[], mappings=[],
            tables=tables, join_paths=[], examples=[], user_context=None,
        )
        assert "Columns:" not in prompt
        assert "Other columns: a (STRING), b (INT64)" in prompt

    def test_format_column_full_pk(self):
        """PK column without semantic role gets [PK] annotation."""
        packager = ContextPackager()
        col = ColumnInfo(canonical_id="c1", name="order_id", data_type="STRING",
                         is_primary_key=True)
        result = packager._format_column_full(col)
        assert result == "- order_id (STRING) [PK]"

    def test_format_column_full_fk(self):
        """FK column without semantic role gets [FK] annotation."""
        packager = ContextPackager()
        col = ColumnInfo(canonical_id="c1", name="customer_id", data_type="STRING",
                         is_foreign_key=True)
        result = packager._format_column_full(col)
        assert result == "- customer_id (STRING) [FK]"

    def test_format_column_full_measure(self):
        """MEASURE role gets [MEASURE: AGG] annotation."""
        packager = ContextPackager()
        col = ColumnInfo(canonical_id="c1", name="amount", data_type="NUMERIC",
                         role=ColumnRole.MEASURE, measure_agg="sum")
        result = packager._format_column_full(col)
        assert result == "- amount (NUMERIC) [MEASURE: SUM]"

    def test_format_column_full_with_description(self):
        """Column with description includes it."""
        packager = ContextPackager()
        col = ColumnInfo(canonical_id="c1", name="amount", data_type="NUMERIC",
                         description="Invoice amount")
        result = packager._format_column_full(col)
        assert "Invoice amount" in result

    def test_format_column_full_key_role_over_pk_flag(self):
        """KEY role takes precedence over PK flag (no double annotation)."""
        packager = ContextPackager()
        col = ColumnInfo(canonical_id="c1", name="order_id", data_type="STRING",
                         role=ColumnRole.KEY, is_primary_key=True)
        result = packager._format_column_full(col)
        assert "[KEY]" in result
        assert "[PK]" not in result


class TestColumnPruningIntegration:
    """Tests for column pruning through the full package() pipeline."""

    def test_package_marks_relevant_columns(self):
        """package() marks relevant columns before rendering."""
        packager = ContextPackager()
        traversal_result = TraversalResult(
            recommended_tables=[
                TableRecommendation(
                    canonical_id="t1", name="fct_orders", description=None,
                    relevance_score=0.9, relevance_reason="test",
                    columns=[
                        ColumnInfo(canonical_id="c1", name="revenue", data_type="NUMERIC",
                                   role=ColumnRole.MEASURE, measure_agg="sum"),
                        ColumnInfo(canonical_id="c2", name="internal_flag", data_type="BOOLEAN"),
                    ],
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
        # revenue should be in full detail (concept match + MEASURE role)
        assert "- revenue (NUMERIC) [MEASURE: SUM]" in pkg.prompt_context
        # internal_flag should be in compact form
        assert "Other columns: internal_flag (BOOLEAN)" in pkg.prompt_context
