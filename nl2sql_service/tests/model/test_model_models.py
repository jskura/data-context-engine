"""
Tests for Model Chat Data Models

Tests the data models for the Talk to My Data Model (Phase 19) interface.
"""

import pytest

from nl2sql_service.model.models import (
    # Enums
    ModelMessageRole,
    ModelMessageType,
    ModelIntent,
    ModelStreamChunkType,
    EntityType,
    RelationshipType,
    # Graph visualization
    GraphNode,
    GraphEdge,
    GraphVisualization,
    # Entity models
    EntityReference,
    EntityDetails,
    Citation,
    # Lineage models
    LineageStep,
    LineageResult,
    # Result models
    GraphResult,
    GraphStatsResult,
    ComparisonResult,
    # Message models
    ModelMessage,
    ModelClarification,
    ModelClarificationOption,
    # Request/Response
    ModelChatRequest,
    ModelChatResponse,
    ModelStreamChunk,
    # Intent
    ParsedIntent,
)


class TestEnums:
    """Tests for enum types."""

    def test_model_intent_values(self):
        """Test ModelIntent enum has expected values."""
        assert ModelIntent.SCHEMA_DISCOVERY.value == "schema_discovery"
        assert ModelIntent.LINEAGE_QUERY.value == "lineage_query"
        assert ModelIntent.RELATIONSHIP_QUERY.value == "relationship_query"
        assert ModelIntent.COMPARISON.value == "comparison"
        assert ModelIntent.IMPACT_ANALYSIS.value == "impact_analysis"
        assert ModelIntent.DEFINITION_LOOKUP.value == "definition_lookup"
        assert ModelIntent.UNKNOWN.value == "unknown"

    def test_entity_type_values(self):
        """Test EntityType enum has expected values."""
        assert EntityType.TABLE.value == "table"
        assert EntityType.COLUMN.value == "column"
        assert EntityType.DATABASE.value == "database"
        assert EntityType.DATASET.value == "dataset"
        assert EntityType.GLOSSARY_TERM.value == "glossary_term"

    def test_relationship_type_values(self):
        """Test RelationshipType enum has expected values."""
        assert RelationshipType.DERIVED_FROM.value == "DERIVED_FROM"
        assert RelationshipType.CONTAINS.value == "CONTAINS"

    def test_stream_chunk_type_values(self):
        """Test ModelStreamChunkType enum has expected values."""
        assert ModelStreamChunkType.THINKING.value == "thinking"
        assert ModelStreamChunkType.TRAVERSING.value == "traversing"
        assert ModelStreamChunkType.GRAPH_UPDATE.value == "graph_update"
        assert ModelStreamChunkType.DONE.value == "done"
        assert ModelStreamChunkType.ERROR.value == "error"


class TestGraphVisualization:
    """Tests for graph visualization models."""

    def test_create_graph_node(self):
        """Test creating a graph node."""
        node = GraphNode(
            id="node_123",
            type=EntityType.TABLE,
            label="customers",
            properties={"schema": "public", "row_count": 10000}
        )

        assert node.id == "node_123"
        assert node.type == EntityType.TABLE
        assert node.label == "customers"
        assert node.properties["schema"] == "public"

    def test_create_graph_edge(self):
        """Test creating a graph edge."""
        edge = GraphEdge(
            source="node_1",
            target="node_2",
            type="DERIVED_FROM",
            label="FK customer_id"
        )

        assert edge.source == "node_1"
        assert edge.target == "node_2"
        assert edge.type == "DERIVED_FROM"
        assert edge.label == "FK customer_id"

    def test_create_graph_visualization(self):
        """Test creating a graph visualization."""
        nodes = [
            GraphNode(id="1", type=EntityType.TABLE, label="customers"),
            GraphNode(id="2", type=EntityType.TABLE, label="orders"),
        ]
        edges = [
            GraphEdge(source="1", target="2", type="DERIVED_FROM")
        ]

        viz = GraphVisualization(nodes=nodes, edges=edges)

        assert len(viz.nodes) == 2
        assert len(viz.edges) == 1


class TestEntityModels:
    """Tests for entity models."""

    def test_create_entity_reference(self):
        """Test creating an entity reference."""
        ref = EntityReference(
            name="dim_customers",
            type=EntityType.TABLE
        )

        assert ref.name == "dim_customers"
        assert ref.type == EntityType.TABLE
        assert ref.confidence == 1.0

    def test_create_entity_details(self):
        """Test creating entity details."""
        details = EntityDetails(
            id="table_1",
            name="dim_customers",
            type=EntityType.TABLE,
            description="Dimension table for customer data",
            owner="data-team",
            tags=["pii", "core"]
        )

        assert details.name == "dim_customers"
        assert details.description.startswith("Dimension table")
        assert details.owner == "data-team"
        assert "pii" in details.tags

    def test_create_citation(self):
        """Test creating a citation."""
        citation = Citation(
            text="Customer dimension table with all customer attributes",
            source="dbt",
            entity_id="table_1"
        )

        assert citation.text.startswith("Customer")
        assert citation.source == "dbt"
        assert citation.entity_id == "table_1"


class TestLineageModels:
    """Tests for lineage models."""

    def test_create_lineage_step(self):
        """Test creating a lineage step."""
        step = LineageStep(
            entity_id="t1",
            entity_name="raw_orders",
            entity_type=EntityType.TABLE,
            source="BigQuery",
            relationship_type="DERIVED_FROM"
        )

        assert step.entity_name == "raw_orders"
        assert step.relationship_type == "DERIVED_FROM"
        assert step.source == "BigQuery"

    def test_create_lineage_result(self):
        """Test creating a lineage result."""
        steps = [
            LineageStep(
                entity_id="t2",
                entity_name="stg_orders",
                entity_type=EntityType.TABLE,
                source="dbt"
            ),
            LineageStep(
                entity_id="t1",
                entity_name="raw_orders",
                entity_type=EntityType.TABLE,
                source="BigQuery"
            ),
        ]

        result = LineageResult(
            target_entity="fct_orders",
            direction="upstream",
            steps=steps,
            total_depth=2
        )

        assert result.target_entity == "fct_orders"
        assert result.direction == "upstream"
        assert len(result.steps) == 2
        assert result.total_depth == 2


class TestResultModels:
    """Tests for result models."""

    def test_create_graph_result(self):
        """Test creating a graph result."""
        entities = [
            EntityDetails(
                id="t1",
                name="customers",
                type=EntityType.TABLE,
                description="Customer table"
            ),
            EntityDetails(
                id="t2",
                name="orders",
                type=EntityType.TABLE,
                description="Orders table"
            ),
        ]

        result = GraphResult(
            intent=ModelIntent.SCHEMA_DISCOVERY,
            entities=entities,
            entity_count=2,
            total_count=50,
            has_more=True
        )

        assert len(result.entities) == 2
        assert result.total_count == 50
        assert result.has_more is True

    def test_create_graph_stats_result(self):
        """Test creating graph statistics result."""
        stats = GraphStatsResult(
            total_tables=100,
            total_columns=2500,
            total_relationships=300,
            with_descriptions=0.85,
            orphan_nodes=5
        )

        assert stats.total_tables == 100
        assert stats.total_columns == 2500
        assert stats.with_descriptions == 0.85

    def test_create_comparison_result(self):
        """Test creating a comparison result."""
        entity_a = EntityDetails(
            id="t1",
            name="customers_v1",
            type=EntityType.TABLE,
            description="Old customer table"
        )
        entity_b = EntityDetails(
            id="t2",
            name="customers_v2",
            type=EntityType.TABLE,
            description="New customer table"
        )

        result = ComparisonResult(
            entity_a=entity_a,
            entity_b=entity_b,
            similarities=["Same primary key: customer_id"],
            differences=[{"aspect": "columns", "a_value": 10, "b_value": 15}],
            summary="V2 has more columns than V1"
        )

        assert result.entity_a.name == "customers_v1"
        assert result.entity_b.name == "customers_v2"
        assert len(result.similarities) == 1
        assert len(result.differences) == 1
        assert result.summary == "V2 has more columns than V1"


class TestMessageModels:
    """Tests for message models."""

    def test_create_model_message(self):
        """Test creating a model message."""
        msg = ModelMessage(
            role=ModelMessageRole.USER,
            content="What tables contain customer data?"
        )

        assert msg.role == ModelMessageRole.USER
        assert msg.type == ModelMessageType.TEXT
        assert msg.content == "What tables contain customer data?"
        assert msg.id.startswith("mmsg_")
        assert msg.timestamp is not None

    def test_create_assistant_message_with_graph(self):
        """Test creating assistant message with graph result."""
        viz = GraphVisualization(
            nodes=[GraphNode(id="1", type=EntityType.TABLE, label="customers")],
            edges=[]
        )
        graph_result = GraphResult(
            intent=ModelIntent.SCHEMA_DISCOVERY,
            entities=[
                EntityDetails(
                    id="1",
                    name="customers",
                    type=EntityType.TABLE,
                    description="Main customer table"
                )
            ],
            entity_count=1,
            visualization=viz
        )

        msg = ModelMessage(
            role=ModelMessageRole.ASSISTANT,
            type=ModelMessageType.GRAPH_RESULT,
            content="Found 1 table containing customer data.",
            graph_result=graph_result,
            suggestions=["Show columns", "Show lineage"]
        )

        assert msg.role == ModelMessageRole.ASSISTANT
        assert msg.type == ModelMessageType.GRAPH_RESULT
        assert msg.graph_result.entity_count == 1
        assert len(msg.suggestions) == 2

    def test_create_clarification_message(self):
        """Test creating a clarification message."""
        clarification = ModelClarification(
            question="Which customer table did you mean?",
            options=[
                ModelClarificationOption(
                    id="dim_customers",
                    label="dim_customers",
                    description="Dimension table in analytics schema"
                ),
                ModelClarificationOption(
                    id="customers",
                    label="customers",
                    description="Source table in raw schema"
                ),
            ],
            reason="Multiple tables match 'customers'"
        )

        msg = ModelMessage(
            role=ModelMessageRole.ASSISTANT,
            type=ModelMessageType.CLARIFICATION,
            content="Which customer table did you mean?",
            clarification=clarification
        )

        assert msg.type == ModelMessageType.CLARIFICATION
        assert len(msg.clarification.options) == 2

    def test_message_json_serialization(self):
        """Test message serializes to JSON correctly."""
        msg = ModelMessage(
            role=ModelMessageRole.USER,
            content="Test message"
        )

        json_data = msg.model_dump()

        assert json_data["role"] == "user"
        assert json_data["type"] == "text"
        assert json_data["content"] == "Test message"


class TestRequestResponse:
    """Tests for request/response models."""

    def test_create_model_chat_request(self):
        """Test creating a model chat request."""
        request = ModelChatRequest(
            message="What tables contain customer data?",
            user_role="data_engineer",
            detail_level="detailed"
        )

        assert request.message == "What tables contain customer data?"
        assert request.user_role == "data_engineer"
        assert request.detail_level == "detailed"
        assert request.conversation_id is None

    def test_create_model_chat_response(self):
        """Test creating a model chat response."""
        message = ModelMessage(
            role=ModelMessageRole.ASSISTANT,
            content="Found 3 tables",
            suggestions=["Show details", "Show lineage"]
        )

        response = ModelChatResponse(
            conversation_id="mconv_123",
            message=message,
            can_query_data=True,
            phase17_context={"relevant_tables": ["dim_customers"]}
        )

        assert response.message.content == "Found 3 tables"
        assert response.conversation_id == "mconv_123"
        assert response.can_query_data is True
        assert response.phase17_context["relevant_tables"] == ["dim_customers"]


class TestStreamChunk:
    """Tests for stream chunk model."""

    def test_thinking_chunk(self):
        """Test thinking progress chunk."""
        chunk = ModelStreamChunk(
            type=ModelStreamChunkType.THINKING,
            content="Searching for tables...",
            progress=0.3
        )

        assert chunk.type == ModelStreamChunkType.THINKING
        assert chunk.progress == 0.3

    def test_traversing_chunk(self):
        """Test traversing progress chunk."""
        chunk = ModelStreamChunk(
            type=ModelStreamChunkType.TRAVERSING,
            content="Following lineage paths...",
            nodes_found=15
        )

        assert chunk.type == ModelStreamChunkType.TRAVERSING
        assert chunk.nodes_found == 15

    def test_graph_update_chunk(self):
        """Test graph update chunk."""
        partial_graph = GraphVisualization(
            nodes=[GraphNode(id="1", type=EntityType.TABLE, label="test")],
            edges=[]
        )

        chunk = ModelStreamChunk(
            type=ModelStreamChunkType.GRAPH_UPDATE,
            partial_graph=partial_graph
        )

        assert chunk.type == ModelStreamChunkType.GRAPH_UPDATE
        assert len(chunk.partial_graph.nodes) == 1

    def test_done_chunk(self):
        """Test completion chunk."""
        chunk = ModelStreamChunk(
            type=ModelStreamChunkType.DONE,
            message_id="mmsg_abc123"
        )

        assert chunk.type == ModelStreamChunkType.DONE
        assert chunk.message_id == "mmsg_abc123"

    def test_error_chunk(self):
        """Test error chunk."""
        chunk = ModelStreamChunk(
            type=ModelStreamChunkType.ERROR,
            content="Failed to traverse graph: connection timeout"
        )

        assert chunk.type == ModelStreamChunkType.ERROR
        assert "connection timeout" in chunk.content


class TestParsedIntent:
    """Tests for parsed intent model."""

    def test_create_parsed_intent_schema_discovery(self):
        """Test creating schema discovery intent."""
        intent = ParsedIntent(
            intent=ModelIntent.SCHEMA_DISCOVERY,
            confidence=0.92,
            entities=[],
            original_question="What tables contain customer data?"
        )

        assert intent.intent == ModelIntent.SCHEMA_DISCOVERY
        assert intent.confidence == 0.92
        assert intent.is_negation is False

    def test_create_parsed_intent_lineage(self):
        """Test creating lineage intent."""
        intent = ParsedIntent(
            intent=ModelIntent.LINEAGE_QUERY,
            confidence=0.88,
            entities=[
                EntityReference(name="dim_customers", type=EntityType.TABLE)
            ],
            lineage_direction="upstream",
            original_question="Where does dim_customers come from?"
        )

        assert intent.intent == ModelIntent.LINEAGE_QUERY
        assert intent.lineage_direction == "upstream"

    def test_create_parsed_intent_comparison(self):
        """Test creating comparison intent."""
        intent = ParsedIntent(
            intent=ModelIntent.COMPARISON,
            confidence=0.85,
            entities=[],
            compare_entity_a="customers_v1",
            compare_entity_b="customers_v2",
            original_question="What's the difference between customers_v1 and customers_v2?"
        )

        assert intent.intent == ModelIntent.COMPARISON
        assert intent.compare_entity_a == "customers_v1"
        assert intent.compare_entity_b == "customers_v2"

    def test_create_parsed_intent_with_negation(self):
        """Test creating intent with negation."""
        intent = ParsedIntent(
            intent=ModelIntent.NEGATION,
            confidence=0.80,
            entities=[],
            is_negation=True,
            negation_target="customer_id",
            original_question="What tables don't have customer_id?"
        )

        assert intent.is_negation is True
        assert intent.negation_target == "customer_id"
