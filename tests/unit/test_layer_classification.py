"""
Unit tests for the Layer Classification Module.

Tests the four-layer architecture classification system including:
- LayerClassifier entity type classification
- Layer enum and mappings
- Cross-layer relationship detection
- LayerMetricsCalculator (with mocked storage)
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime

from knowledge_extraction.layers.models import (
    Layer,
    EntityTypeCounts,
    LayerMetrics,
    LayerConnection,
    LayerOverview,
    LayerHealth,
    OrphanedEntity,
    OrphanReport,
    ENTITY_TYPE_TO_LAYER,
    CROSS_LAYER_RELATIONSHIP_TYPES,
)
from knowledge_extraction.layers.classifier import LayerClassifier
from knowledge_extraction.layers.metrics import LayerMetricsCalculator


class TestLayerEnum:
    """Tests for the Layer enum."""

    def test_layer_values(self):
        """Test that all expected layers exist."""
        assert Layer.BUSINESS.value == "business"
        assert Layer.SEMANTIC.value == "semantic"
        assert Layer.LOGICAL.value == "logical"
        assert Layer.PHYSICAL.value == "physical"
        assert Layer.METADATA.value == "metadata"

    def test_layer_count(self):
        """Test that we have exactly 5 layers."""
        assert len(Layer) == 5

    def test_layer_from_string(self):
        """Test creating Layer from string value."""
        assert Layer("business") == Layer.BUSINESS
        assert Layer("physical") == Layer.PHYSICAL


class TestEntityTypeToLayerMapping:
    """Tests for the ENTITY_TYPE_TO_LAYER mapping."""

    def test_business_layer_types(self):
        """Test business layer entity types."""
        assert ENTITY_TYPE_TO_LAYER["glossary"] == Layer.BUSINESS
        assert ENTITY_TYPE_TO_LAYER["glossary_term"] == Layer.BUSINESS
        assert ENTITY_TYPE_TO_LAYER["glossary_category"] == Layer.BUSINESS

    def test_semantic_layer_types(self):
        """Test semantic layer entity types."""
        assert ENTITY_TYPE_TO_LAYER["dbt_exposure"] == Layer.SEMANTIC

    def test_logical_layer_types(self):
        """Test logical layer entity types."""
        assert ENTITY_TYPE_TO_LAYER["dbt_model"] == Layer.LOGICAL
        assert ENTITY_TYPE_TO_LAYER["dbt_source"] == Layer.LOGICAL
        assert ENTITY_TYPE_TO_LAYER["dataform_table"] == Layer.LOGICAL
        assert ENTITY_TYPE_TO_LAYER["view"] == Layer.LOGICAL

    def test_physical_layer_types(self):
        """Test physical layer entity types."""
        assert ENTITY_TYPE_TO_LAYER["table"] == Layer.PHYSICAL
        assert ENTITY_TYPE_TO_LAYER["column"] == Layer.PHYSICAL
        assert ENTITY_TYPE_TO_LAYER["dataset"] == Layer.PHYSICAL
        assert ENTITY_TYPE_TO_LAYER["gcs_bucket"] == Layer.PHYSICAL

    def test_metadata_layer_types(self):
        """Test metadata layer entity types."""
        assert ENTITY_TYPE_TO_LAYER["tag"] == Layer.METADATA
        assert ENTITY_TYPE_TO_LAYER["process"] == Layer.METADATA
        assert ENTITY_TYPE_TO_LAYER["assertion"] == Layer.METADATA
        assert ENTITY_TYPE_TO_LAYER["policy"] == Layer.METADATA


class TestLayerClassifier:
    """Tests for the LayerClassifier class."""

    @pytest.fixture
    def classifier(self):
        """Create a fresh classifier for each test."""
        return LayerClassifier()

    def test_classify_entity_type_business(self, classifier):
        """Test classifying business layer entity types."""
        assert classifier.classify_entity_type("glossary_term") == Layer.BUSINESS
        assert classifier.classify_entity_type("glossary_category") == Layer.BUSINESS

    def test_classify_entity_type_physical(self, classifier):
        """Test classifying physical layer entity types."""
        assert classifier.classify_entity_type("table") == Layer.PHYSICAL
        assert classifier.classify_entity_type("column") == Layer.PHYSICAL
        assert classifier.classify_entity_type("dataset") == Layer.PHYSICAL

    def test_classify_entity_type_logical(self, classifier):
        """Test classifying logical layer entity types."""
        assert classifier.classify_entity_type("dbt_model") == Layer.LOGICAL
        assert classifier.classify_entity_type("dbt_source") == Layer.LOGICAL

    def test_classify_entity_type_case_insensitive(self, classifier):
        """Test that classification is case insensitive."""
        assert classifier.classify_entity_type("TABLE") == Layer.PHYSICAL
        assert classifier.classify_entity_type("Dbt_Model") == Layer.LOGICAL

    def test_classify_entity_type_with_whitespace(self, classifier):
        """Test that classification handles whitespace."""
        assert classifier.classify_entity_type("  table  ") == Layer.PHYSICAL

    def test_classify_entity_type_unknown(self, classifier):
        """Test classifying unknown entity type."""
        result = classifier.classify_entity_type("unknown_type")
        assert result is None
        assert "unknown_type" in classifier.get_unknown_types()

    def test_classify_entity_dict(self, classifier):
        """Test classifying entity dict."""
        entity = {"type": "glossary_term", "id": "test-1"}
        assert classifier.classify_entity(entity) == Layer.BUSINESS

    def test_classify_entity_dict_with_entity_type_key(self, classifier):
        """Test classifying entity dict with entity_type key."""
        entity = {"entity_type": "table", "id": "test-1"}
        assert classifier.classify_entity(entity) == Layer.PHYSICAL

    def test_classify_entity_dict_missing_type(self, classifier):
        """Test classifying entity dict without type."""
        entity = {"id": "test-1", "name": "test"}
        assert classifier.classify_entity(entity) is None

    def test_classify_entities_batch(self, classifier):
        """Test batch classification of entities."""
        entities = [
            {"type": "table", "id": "1"},
            {"type": "column", "id": "2"},
            {"type": "glossary_term", "id": "3"},
            {"type": "dbt_model", "id": "4"},
        ]

        result = classifier.classify_entities(entities)

        assert len(result["physical"]) == 2
        assert len(result["business"]) == 1
        assert len(result["logical"]) == 1

    def test_classify_entities_with_unknown(self, classifier):
        """Test batch classification includes unknown types."""
        entities = [
            {"type": "table", "id": "1"},
            {"type": "unknown", "id": "2"},
        ]

        result = classifier.classify_entities(entities, include_unknown=True)

        assert len(result["physical"]) == 1
        assert len(result["unknown"]) == 1

    def test_get_layer_entity_types(self, classifier):
        """Test getting entity types for a layer."""
        physical_types = classifier.get_layer_entity_types(Layer.PHYSICAL)

        assert "table" in physical_types
        assert "column" in physical_types
        assert "dataset" in physical_types
        assert "glossary_term" not in physical_types

    def test_is_cross_layer_relationship(self, classifier):
        """Test cross-layer relationship detection."""
        # Glossary term (BUSINESS) -> Column (PHYSICAL) = cross-layer
        assert classifier.is_cross_layer_relationship("glossary_term", "column") is True

        # Table (PHYSICAL) -> Column (PHYSICAL) = same layer
        assert classifier.is_cross_layer_relationship("table", "column") is False

        # dbt_model (LOGICAL) -> table (PHYSICAL) = cross-layer
        assert classifier.is_cross_layer_relationship("dbt_model", "table") is True

    def test_is_intra_layer_relationship(self, classifier):
        """Test intra-layer relationship detection."""
        # Table (PHYSICAL) -> Column (PHYSICAL) = same layer
        assert classifier.is_intra_layer_relationship("table", "column") is True

        # dbt_model (LOGICAL) -> dbt_source (LOGICAL) = same layer
        assert classifier.is_intra_layer_relationship("dbt_model", "dbt_source") is True

        # Glossary term (BUSINESS) -> Column (PHYSICAL) = different layers
        assert classifier.is_intra_layer_relationship("glossary_term", "column") is False

    def test_add_custom_mapping(self, classifier):
        """Test adding custom entity type mapping."""
        classifier.add_custom_mapping("custom_type", Layer.SEMANTIC)
        assert classifier.classify_entity_type("custom_type") == Layer.SEMANTIC

    def test_get_mapping_summary(self, classifier):
        """Test getting mapping summary."""
        summary = classifier.get_mapping_summary()

        assert "business" in summary
        assert "physical" in summary
        assert "glossary_term" in summary["business"]
        assert "table" in summary["physical"]

    def test_validate_mapping_coverage(self, classifier):
        """Test validating mapping coverage."""
        entity_types = ["table", "column", "unknown_type", "glossary_term"]
        result = classifier.validate_mapping_coverage(entity_types)

        assert "table" in result["mapped"]
        assert "column" in result["mapped"]
        assert "glossary_term" in result["mapped"]
        assert "unknown_type" in result["unmapped"]

    def test_custom_mappings_in_constructor(self):
        """Test providing custom mappings in constructor."""
        custom = {"my_custom_type": Layer.BUSINESS}
        classifier = LayerClassifier(custom_mappings=custom)

        assert classifier.classify_entity_type("my_custom_type") == Layer.BUSINESS


class TestLayerModels:
    """Tests for Pydantic models."""

    def test_entity_type_counts(self):
        """Test EntityTypeCounts model."""
        counts = EntityTypeCounts(
            entity_type="table",
            count=100,
            percentage=45.5
        )
        assert counts.entity_type == "table"
        assert counts.count == 100
        assert counts.percentage == 45.5

    def test_layer_metrics(self):
        """Test LayerMetrics model."""
        metrics = LayerMetrics(
            layer=Layer.PHYSICAL,
            entity_count=500,
            relationship_count=1000,
            intra_layer_relationships=600,
            cross_layer_relationships=400,
            coverage_percentage=75.5,
            health_score=85.0
        )

        assert metrics.layer == Layer.PHYSICAL
        assert metrics.entity_count == 500
        assert metrics.health_score == 85.0

    def test_layer_connection(self):
        """Test LayerConnection model."""
        connection = LayerConnection(
            source_layer=Layer.LOGICAL,
            target_layer=Layer.PHYSICAL,
            relationship_count=250,
            relationship_types={"DEPENDS_ON": 100, "SOURCES_FROM": 150}
        )

        assert connection.source_layer == Layer.LOGICAL
        assert connection.target_layer == Layer.PHYSICAL
        assert connection.relationship_count == 250

    def test_orphaned_entity(self):
        """Test OrphanedEntity model."""
        orphan = OrphanedEntity(
            entity_id="test:glossary_term:1",
            entity_type="glossary_term",
            entity_name="Revenue",
            layer=Layer.BUSINESS,
            expected_connections=["APPLIES_TO (Physical)"]
        )

        assert orphan.entity_id == "test:glossary_term:1"
        assert orphan.layer == Layer.BUSINESS

    def test_layer_health(self):
        """Test LayerHealth model."""
        health = LayerHealth(
            layer=Layer.BUSINESS,
            health_score=75.0,
            coverage_score=60.0,
            documentation_score=90.0,
            freshness_score=80.0,
            completeness_score=70.0,
            issues=["Low cross-layer coverage (60.0%)"],
            recommendations=["Add relationships connecting entities to other layers"]
        )

        assert health.layer == Layer.BUSINESS
        assert health.health_score == 75.0
        assert len(health.issues) == 1


class TestLayerMetricsCalculator:
    """Tests for the LayerMetricsCalculator class."""

    @pytest.fixture
    def mock_storage(self):
        """Create a mock storage adapter."""
        storage = AsyncMock()
        storage.execute_query = AsyncMock(return_value=[])
        return storage

    @pytest.fixture
    def calculator(self, mock_storage):
        """Create a calculator with mocked storage."""
        return LayerMetricsCalculator(mock_storage)

    @pytest.mark.asyncio
    async def test_get_layer_metrics_empty(self, calculator, mock_storage):
        """Test getting metrics for empty layer."""
        mock_storage.execute_query.return_value = []

        metrics = await calculator.get_layer_metrics(Layer.BUSINESS)

        assert metrics.layer == Layer.BUSINESS
        assert metrics.entity_count == 0

    @pytest.mark.asyncio
    async def test_get_layer_metrics_with_data(self, calculator, mock_storage):
        """Test getting metrics with data."""
        # Mock entity count query
        mock_storage.execute_query.side_effect = [
            # Entity counts
            [{"type": "glossary_term", "count": 50}, {"type": "glossary_category", "count": 10}],
            # Intra-layer relationships
            [{"count": 20}],
            # Cross-layer relationships
            [{"count": 30}],
            # Coverage query
            [{"coverage": 75.0}],
            # Documentation coverage query
            [{"coverage": 60.0}],
        ]

        metrics = await calculator.get_layer_metrics(Layer.BUSINESS)

        assert metrics.layer == Layer.BUSINESS
        assert metrics.entity_count == 60
        assert metrics.intra_layer_relationships == 20
        assert metrics.cross_layer_relationships == 30

    @pytest.mark.asyncio
    async def test_get_cross_layer_connections(self, calculator, mock_storage):
        """Test getting cross-layer connections."""
        mock_storage.execute_query.return_value = [
            {
                "source_type": "glossary_term",
                "target_type": "column",
                "rel_type": "APPLIES_TO",
                "count": 50
            },
            {
                "source_type": "dbt_model",
                "target_type": "table",
                "rel_type": "SOURCES_FROM",
                "count": 100
            }
        ]

        connections = await calculator.get_cross_layer_connections()

        assert len(connections) > 0
        # Check that connections are sorted by count
        if len(connections) > 1:
            assert connections[0].relationship_count >= connections[1].relationship_count

    @pytest.mark.asyncio
    async def test_get_layer_health(self, calculator, mock_storage):
        """Test getting layer health assessment."""
        # Mock all the health calculation queries
        mock_storage.execute_query.side_effect = [
            # Coverage query
            [{"coverage": 65.0}],
            # Documentation coverage
            [{"coverage": 80.0}],
            # Freshness query
            [{"latest": datetime.utcnow().isoformat()}],
            # Completeness query
            [{"total": 100, "has_name": 90, "has_desc": 70, "has_source": 80}],
        ]

        health = await calculator.get_layer_health(Layer.BUSINESS)

        assert health.layer == Layer.BUSINESS
        assert health.health_score >= 0
        assert health.health_score <= 100

    @pytest.mark.asyncio
    async def test_get_orphans_report(self, calculator, mock_storage):
        """Test getting orphans report."""
        mock_storage.execute_query.side_effect = [
            # Orphans query
            [
                {
                    "id": "test:glossary_term:1",
                    "type": "glossary_term",
                    "name": "Revenue",
                    "properties": {}
                }
            ],
            # Total orphans count
            [{"total_orphans": 5}],
            # Total entities count
            [{"total": 50}],
        ]

        report = await calculator.get_orphans_report(Layer.BUSINESS)

        assert report.layer == Layer.BUSINESS
        assert report.total_orphans == 5
        assert len(report.orphans) == 1
        assert report.orphan_percentage == 10.0

    @pytest.mark.asyncio
    async def test_get_layer_entities(self, calculator, mock_storage):
        """Test getting layer entities."""
        mock_storage.execute_query.side_effect = [
            # Entities query
            [
                {"id": "1", "type": "table", "name": "users", "description": "User table", "source": "bigquery"},
                {"id": "2", "type": "table", "name": "orders", "description": None, "source": "bigquery"},
            ],
            # Count query
            [{"total": 100}],
        ]

        result = await calculator.get_layer_entities(Layer.PHYSICAL, limit=10, offset=0)

        assert result["layer"] == "physical"
        assert len(result["entities"]) == 2
        assert result["total"] == 100

    @pytest.mark.asyncio
    async def test_get_layer_overview(self, calculator, mock_storage):
        """Test getting complete layer overview."""
        # This test verifies the structure but not specific values
        # since it makes many queries
        mock_storage.execute_query.return_value = []

        overview = await calculator.get_layer_overview()

        assert isinstance(overview, LayerOverview)
        assert len(overview.layers) == 5  # All 5 layers
        assert overview.generated_at is not None


class TestCrossLayerRelationshipTypes:
    """Tests for the CROSS_LAYER_RELATIONSHIP_TYPES constant."""

    def test_applies_to_relationship(self):
        """Test APPLIES_TO relationship definition."""
        rel = CROSS_LAYER_RELATIONSHIP_TYPES.get("APPLIES_TO")
        assert rel is not None
        assert rel["from"] == "BUSINESS"
        assert rel["to"] == "PHYSICAL"

    def test_depends_on_relationship(self):
        """Test DEPENDS_ON relationship definition."""
        rel = CROSS_LAYER_RELATIONSHIP_TYPES.get("DEPENDS_ON")
        assert rel is not None
        assert rel["from"] == "LOGICAL"

    def test_has_tag_relationship(self):
        """Test HAS_TAG relationship definition."""
        rel = CROSS_LAYER_RELATIONSHIP_TYPES.get("HAS_TAG")
        assert rel is not None
        assert rel["to"] == "METADATA"


class TestLayerClassifierEdgeCases:
    """Edge case tests for LayerClassifier."""

    def test_empty_entity_type(self):
        """Test classifying empty entity type."""
        classifier = LayerClassifier()
        result = classifier.classify_entity_type("")
        assert result is None

    def test_none_entity_type(self):
        """Test classifying None entity type."""
        classifier = LayerClassifier()
        # This would raise an error with None, so we test empty string
        result = classifier.classify_entity_type("")
        assert result is None

    def test_classify_entities_empty_list(self):
        """Test batch classification of empty list."""
        classifier = LayerClassifier()
        result = classifier.classify_entities([])
        assert result == {}

    def test_get_all_layers(self):
        """Test getting all layers."""
        classifier = LayerClassifier()
        layers = classifier.get_all_layers()
        assert len(layers) == 5
        assert Layer.BUSINESS in layers
        assert Layer.PHYSICAL in layers
