"""
Unit tests for core data models.

This module tests the ExtractedEntity, ExtractedRelationship, ExtractionMetadata,
and ExtractionResult classes.
"""

import pytest
from datetime import datetime
import json

from knowledge_extraction.core.models import (
    ExtractedEntity,
    ExtractedRelationship,
    ExtractionMetadata,
    ExtractionResult,
    EntityType,
    RelationshipType,
)


class TestExtractedEntity:
    """Tests for ExtractedEntity class."""

    def test_create_valid_entity(self):
        """Test creating a valid entity."""
        entity = ExtractedEntity(
            id="test:entity:1",
            type=EntityType.TABLE,
            source_plugin="TestPlugin",
            properties={"name": "test_table", "row_count": 1000},
            metadata={"schema": "public"},
        )

        assert entity.id == "test:entity:1"
        assert entity.type == EntityType.TABLE
        assert entity.source_plugin == "TestPlugin"
        assert entity.properties["name"] == "test_table"
        assert entity.metadata["schema"] == "public"

    def test_entity_auto_adds_timestamp(self):
        """Test that entity automatically adds extraction timestamp."""
        entity = ExtractedEntity(
            id="test:entity:1",
            type=EntityType.TABLE,
            source_plugin="TestPlugin",
            properties={},
        )

        assert "extraction_timestamp" in entity.metadata
        # Verify it's a valid ISO format timestamp
        timestamp = datetime.fromisoformat(entity.metadata["extraction_timestamp"])
        assert isinstance(timestamp, datetime)

    def test_entity_validation_empty_id(self):
        """Test that entity validation fails with empty ID."""
        with pytest.raises(ValueError, match="Entity id cannot be empty"):
            ExtractedEntity(
                id="",
                type=EntityType.TABLE,
                source_plugin="TestPlugin",
                properties={},
            )

    def test_entity_validation_empty_type(self):
        """Test that entity validation fails with empty type."""
        with pytest.raises(ValueError, match="Entity type cannot be empty"):
            ExtractedEntity(
                id="test:entity:1",
                type="",
                source_plugin="TestPlugin",
                properties={},
            )

    def test_entity_validation_empty_source_plugin(self):
        """Test that entity validation fails with empty source_plugin."""
        with pytest.raises(ValueError, match="Entity source_plugin cannot be empty"):
            ExtractedEntity(
                id="test:entity:1",
                type=EntityType.TABLE,
                source_plugin="",
                properties={},
            )

    def test_entity_validation_invalid_properties_type(self):
        """Test that entity validation fails with non-dict properties."""
        with pytest.raises(ValueError, match="Entity properties must be a dictionary"):
            ExtractedEntity(
                id="test:entity:1",
                type=EntityType.TABLE,
                source_plugin="TestPlugin",
                properties="not a dict",  # type: ignore
            )

    def test_entity_to_dict(self):
        """Test converting entity to dictionary."""
        entity = ExtractedEntity(
            id="test:entity:1",
            type=EntityType.TABLE,
            source_plugin="TestPlugin",
            properties={"name": "test_table"},
            metadata={"schema": "public"},
        )

        entity_dict = entity.to_dict()

        assert entity_dict["id"] == "test:entity:1"
        assert entity_dict["type"] == EntityType.TABLE
        assert entity_dict["source_plugin"] == "TestPlugin"
        assert entity_dict["properties"]["name"] == "test_table"
        assert entity_dict["metadata"]["schema"] == "public"

    def test_entity_to_json(self):
        """Test converting entity to JSON."""
        entity = ExtractedEntity(
            id="test:entity:1",
            type=EntityType.TABLE,
            source_plugin="TestPlugin",
            properties={"name": "test_table"},
        )

        json_str = entity.to_json()
        parsed = json.loads(json_str)

        assert parsed["id"] == "test:entity:1"
        assert parsed["type"] == EntityType.TABLE
        assert parsed["source_plugin"] == "TestPlugin"

    def test_entity_from_dict(self):
        """Test creating entity from dictionary."""
        data = {
            "id": "test:entity:1",
            "type": EntityType.TABLE,
            "source_plugin": "TestPlugin",
            "properties": {"name": "test_table"},
            "metadata": {"schema": "public"},
        }

        entity = ExtractedEntity.from_dict(data)

        assert entity.id == "test:entity:1"
        assert entity.type == EntityType.TABLE
        assert entity.source_plugin == "TestPlugin"
        assert entity.properties["name"] == "test_table"
        assert entity.metadata["schema"] == "public"

    def test_entity_equality(self):
        """Test entity equality comparison."""
        entity1 = ExtractedEntity(
            id="test:entity:1",
            type=EntityType.TABLE,
            source_plugin="TestPlugin",
            properties={},
        )

        entity2 = ExtractedEntity(
            id="test:entity:1",
            type=EntityType.TABLE,
            source_plugin="TestPlugin",
            properties={},
        )

        entity3 = ExtractedEntity(
            id="test:entity:2",
            type=EntityType.TABLE,
            source_plugin="TestPlugin",
            properties={},
        )

        assert entity1 == entity2
        assert entity1 != entity3

    def test_entity_hashable(self):
        """Test that entities can be used in sets and as dict keys."""
        entity1 = ExtractedEntity(
            id="test:entity:1",
            type=EntityType.TABLE,
            source_plugin="TestPlugin",
            properties={},
        )

        entity2 = ExtractedEntity(
            id="test:entity:1",
            type=EntityType.TABLE,
            source_plugin="TestPlugin",
            properties={},
        )

        entity_set = {entity1, entity2}
        assert len(entity_set) == 1  # Same ID means same entity

        entity_dict = {entity1: "value"}
        assert entity_dict[entity2] == "value"

    def test_entity_repr(self):
        """Test entity string representation."""
        entity = ExtractedEntity(
            id="test:entity:1",
            type=EntityType.TABLE,
            source_plugin="TestPlugin",
            properties={},
        )

        repr_str = repr(entity)
        assert "test:entity:1" in repr_str
        assert "TABLE" in repr_str or "table" in repr_str


class TestExtractedRelationship:
    """Tests for ExtractedRelationship class."""

    def test_create_valid_relationship(self):
        """Test creating a valid relationship."""
        rel = ExtractedRelationship(
            source_id="entity:1",
            target_id="entity:2",
            type=RelationshipType.CONTAINS,
            properties={"weight": 1.0},
            confidence=0.95,
        )

        assert rel.source_id == "entity:1"
        assert rel.target_id == "entity:2"
        assert rel.type == RelationshipType.CONTAINS
        assert rel.properties["weight"] == 1.0
        assert rel.confidence == 0.95

    def test_relationship_default_confidence(self):
        """Test that relationship defaults to confidence 1.0."""
        rel = ExtractedRelationship(
            source_id="entity:1",
            target_id="entity:2",
            type=RelationshipType.CONTAINS,
        )

        assert rel.confidence == 1.0

    def test_relationship_validation_empty_source(self):
        """Test that relationship validation fails with empty source_id."""
        with pytest.raises(ValueError, match="Relationship source_id cannot be empty"):
            ExtractedRelationship(
                source_id="",
                target_id="entity:2",
                type=RelationshipType.CONTAINS,
            )

    def test_relationship_validation_empty_target(self):
        """Test that relationship validation fails with empty target_id."""
        with pytest.raises(ValueError, match="Relationship target_id cannot be empty"):
            ExtractedRelationship(
                source_id="entity:1",
                target_id="",
                type=RelationshipType.CONTAINS,
            )

    def test_relationship_validation_self_referential(self):
        """Test that relationship validation fails for self-referential relationships."""
        with pytest.raises(ValueError, match="Relationship cannot be self-referential"):
            ExtractedRelationship(
                source_id="entity:1",
                target_id="entity:1",
                type=RelationshipType.CONTAINS,
            )

    def test_relationship_validation_empty_type(self):
        """Test that relationship validation fails with empty type."""
        with pytest.raises(ValueError, match="Relationship type cannot be empty"):
            ExtractedRelationship(
                source_id="entity:1",
                target_id="entity:2",
                type="",
            )

    def test_relationship_validation_invalid_confidence(self):
        """Test that relationship validation fails with invalid confidence."""
        with pytest.raises(
            ValueError, match="Relationship confidence must be between 0.0 and 1.0"
        ):
            ExtractedRelationship(
                source_id="entity:1",
                target_id="entity:2",
                type=RelationshipType.CONTAINS,
                confidence=1.5,
            )

        with pytest.raises(
            ValueError, match="Relationship confidence must be between 0.0 and 1.0"
        ):
            ExtractedRelationship(
                source_id="entity:1",
                target_id="entity:2",
                type=RelationshipType.CONTAINS,
                confidence=-0.1,
            )

    def test_relationship_to_dict(self):
        """Test converting relationship to dictionary."""
        rel = ExtractedRelationship(
            source_id="entity:1",
            target_id="entity:2",
            type=RelationshipType.CONTAINS,
            properties={"weight": 1.0},
            confidence=0.95,
        )

        rel_dict = rel.to_dict()

        assert rel_dict["source_id"] == "entity:1"
        assert rel_dict["target_id"] == "entity:2"
        assert rel_dict["type"] == RelationshipType.CONTAINS
        assert rel_dict["properties"]["weight"] == 1.0
        assert rel_dict["confidence"] == 0.95

    def test_relationship_from_dict(self):
        """Test creating relationship from dictionary."""
        data = {
            "source_id": "entity:1",
            "target_id": "entity:2",
            "type": RelationshipType.CONTAINS,
            "properties": {"weight": 1.0},
            "confidence": 0.95,
        }

        rel = ExtractedRelationship.from_dict(data)

        assert rel.source_id == "entity:1"
        assert rel.target_id == "entity:2"
        assert rel.type == RelationshipType.CONTAINS
        assert rel.confidence == 0.95

    def test_relationship_equality(self):
        """Test relationship equality comparison."""
        rel1 = ExtractedRelationship(
            source_id="entity:1",
            target_id="entity:2",
            type=RelationshipType.CONTAINS,
        )

        rel2 = ExtractedRelationship(
            source_id="entity:1",
            target_id="entity:2",
            type=RelationshipType.CONTAINS,
        )

        rel3 = ExtractedRelationship(
            source_id="entity:1",
            target_id="entity:3",
            type=RelationshipType.CONTAINS,
        )

        assert rel1 == rel2
        assert rel1 != rel3

    def test_relationship_repr(self):
        """Test relationship string representation."""
        rel = ExtractedRelationship(
            source_id="entity:1",
            target_id="entity:2",
            type=RelationshipType.CONTAINS,
        )

        repr_str = repr(rel)
        assert "entity:1" in repr_str
        assert "entity:2" in repr_str
        assert RelationshipType.CONTAINS in repr_str


class TestExtractionMetadata:
    """Tests for ExtractionMetadata class."""

    def test_create_metadata(self):
        """Test creating extraction metadata."""
        timestamp = datetime.now()
        metadata = ExtractionMetadata(
            plugin_name="TestPlugin",
            plugin_version="1.0.0",
            extraction_timestamp=timestamp,
            source="test_source",
            statistics={"entities": 100, "relationships": 50},
        )

        assert metadata.plugin_name == "TestPlugin"
        assert metadata.plugin_version == "1.0.0"
        assert metadata.extraction_timestamp == timestamp
        assert metadata.source == "test_source"
        assert metadata.statistics["entities"] == 100

    def test_metadata_parse_iso_timestamp(self):
        """Test that metadata can parse ISO format timestamp string."""
        iso_string = "2024-01-01T00:00:00"
        metadata = ExtractionMetadata(
            plugin_name="TestPlugin",
            plugin_version="1.0.0",
            extraction_timestamp=iso_string,  # type: ignore
            source="test_source",
        )

        assert isinstance(metadata.extraction_timestamp, datetime)
        assert metadata.extraction_timestamp.year == 2024

    def test_metadata_add_error(self):
        """Test adding errors to metadata."""
        metadata = ExtractionMetadata(
            plugin_name="TestPlugin",
            plugin_version="1.0.0",
            extraction_timestamp=datetime.now(),
            source="test_source",
        )

        assert not metadata.has_errors
        metadata.add_error("Test error")
        assert metadata.has_errors
        assert len(metadata.errors) == 1
        assert metadata.errors[0] == "Test error"

    def test_metadata_add_warning(self):
        """Test adding warnings to metadata."""
        metadata = ExtractionMetadata(
            plugin_name="TestPlugin",
            plugin_version="1.0.0",
            extraction_timestamp=datetime.now(),
            source="test_source",
        )

        assert not metadata.has_warnings
        metadata.add_warning("Test warning")
        assert metadata.has_warnings
        assert len(metadata.warnings) == 1
        assert metadata.warnings[0] == "Test warning"

    def test_metadata_update_statistics(self):
        """Test updating statistics."""
        metadata = ExtractionMetadata(
            plugin_name="TestPlugin",
            plugin_version="1.0.0",
            extraction_timestamp=datetime.now(),
            source="test_source",
            statistics={"entities": 100},
        )

        metadata.update_statistics(relationships=50, duration=10.5)
        assert metadata.statistics["entities"] == 100
        assert metadata.statistics["relationships"] == 50
        assert metadata.statistics["duration"] == 10.5

    def test_metadata_to_dict(self):
        """Test converting metadata to dictionary."""
        timestamp = datetime.now()
        metadata = ExtractionMetadata(
            plugin_name="TestPlugin",
            plugin_version="1.0.0",
            extraction_timestamp=timestamp,
            source="test_source",
            statistics={"entities": 100},
            errors=["error1"],
            warnings=["warning1"],
        )

        metadata_dict = metadata.to_dict()

        assert metadata_dict["plugin_name"] == "TestPlugin"
        assert metadata_dict["extraction_timestamp"] == timestamp.isoformat()
        assert metadata_dict["statistics"]["entities"] == 100
        assert len(metadata_dict["errors"]) == 1
        assert len(metadata_dict["warnings"]) == 1


class TestExtractionResult:
    """Tests for ExtractionResult class."""

    def test_create_empty_result(self):
        """Test creating an empty extraction result."""
        result = ExtractionResult()

        assert result.entity_count == 0
        assert result.relationship_count == 0
        assert result.success is True
        assert result.metadata is None

    def test_add_entity(self):
        """Test adding entity to result."""
        result = ExtractionResult()
        entity = ExtractedEntity(
            id="test:entity:1",
            type=EntityType.TABLE,
            source_plugin="TestPlugin",
            properties={},
        )

        result.add_entity(entity)
        assert result.entity_count == 1
        assert result.entities[0] == entity

    def test_add_relationship(self):
        """Test adding relationship to result."""
        result = ExtractionResult()
        rel = ExtractedRelationship(
            source_id="entity:1",
            target_id="entity:2",
            type=RelationshipType.CONTAINS,
        )

        result.add_relationship(rel)
        assert result.relationship_count == 1
        assert result.relationships[0] == rel

    def test_result_to_dict(self):
        """Test converting result to dictionary."""
        result = ExtractionResult()

        entity = ExtractedEntity(
            id="test:entity:1",
            type=EntityType.TABLE,
            source_plugin="TestPlugin",
            properties={},
        )
        result.add_entity(entity)

        rel = ExtractedRelationship(
            source_id="entity:1",
            target_id="entity:2",
            type=RelationshipType.CONTAINS,
        )
        result.add_relationship(rel)

        result_dict = result.to_dict()

        assert len(result_dict["entities"]) == 1
        assert len(result_dict["relationships"]) == 1
        assert result_dict["success"] is True

    def test_result_repr(self):
        """Test result string representation."""
        result = ExtractionResult()
        repr_str = repr(result)

        assert "entities=0" in repr_str
        assert "relationships=0" in repr_str
        assert "success=True" in repr_str


class TestEnums:
    """Tests for enum types."""

    def test_entity_type_enum(self):
        """Test EntityType enum values."""
        assert EntityType.TABLE == "table"
        assert EntityType.VIEW == "view"
        assert EntityType.COLUMN == "column"
        assert EntityType.DBT_MODEL == "dbt_model"

    def test_entity_type_physical_layer(self):
        """Test Physical Layer entity types."""
        assert EntityType.DATASET == "dataset"
        assert EntityType.TABLE == "table"
        assert EntityType.VIEW == "view"
        assert EntityType.COLUMN == "column"
        assert EntityType.GCS_BUCKET == "gcs_bucket"
        assert EntityType.GCS_FILE == "gcs_file"

    def test_entity_type_catalog_layer(self):
        """Test Catalog/Metadata Layer entity types."""
        assert EntityType.ENTRY_GROUP == "entry_group"
        assert EntityType.CATALOG_ENTRY == "catalog_entry"
        assert EntityType.ASPECT == "aspect"
        assert EntityType.TAG == "tag"
        assert EntityType.TAG_TEMPLATE == "tag_template"

    def test_entity_type_transformation_layer(self):
        """Test Transformation Layer entity types."""
        # dbt types
        assert EntityType.DBT_MODEL == "dbt_model"
        assert EntityType.DBT_SOURCE == "dbt_source"
        assert EntityType.DBT_SEED == "dbt_seed"
        assert EntityType.DBT_SNAPSHOT == "dbt_snapshot"
        assert EntityType.DBT_TEST == "dbt_test"
        assert EntityType.DBT_MACRO == "dbt_macro"
        assert EntityType.DBT_EXPOSURE == "dbt_exposure"
        # Dataform types
        assert EntityType.DATAFORM_REPOSITORY == "dataform_repository"
        assert EntityType.DATAFORM_WORKFLOW == "dataform_workflow"
        assert EntityType.DATAFORM_TABLE == "dataform_table"
        assert EntityType.DATAFORM_ASSERTION == "dataform_assertion"
        assert EntityType.DATAFORM_OPERATION == "dataform_operation"
        assert EntityType.DATAFORM_DECLARATION == "dataform_declaration"

    def test_entity_type_lineage_layer(self):
        """Test System Lineage Layer entity types."""
        assert EntityType.PROCESS == "process"
        assert EntityType.JOB == "job"
        assert EntityType.QUERY == "query"
        assert EntityType.PIPELINE == "pipeline"

    def test_entity_type_logical_layer(self):
        """Test Logical Layer entity types."""
        assert EntityType.GLOSSARY_CATEGORY == "glossary_category"
        assert EntityType.GLOSSARY_TERM == "glossary_term"

    def test_entity_type_quality_layer(self):
        """Test Quality Layer entity types."""
        assert EntityType.ASSERTION == "assertion"
        assert EntityType.QUALITY_METRIC == "quality_metric"
        assert EntityType.POLICY == "policy"

    def test_relationship_type_enum(self):
        """Test RelationshipType enum values."""
        assert RelationshipType.CONTAINS == "CONTAINS"
        assert RelationshipType.DERIVES_FROM == "DERIVES_FROM"
        assert RelationshipType.HAS_COLUMN == "HAS_COLUMN"

    def test_relationship_type_structural(self):
        """Test structural relationship types."""
        assert RelationshipType.CONTAINS == "CONTAINS"
        assert RelationshipType.PART_OF == "PART_OF"
        assert RelationshipType.HAS_COLUMN == "HAS_COLUMN"

    def test_relationship_type_lineage(self):
        """Test lineage relationship types."""
        # Table-level
        assert RelationshipType.DERIVES_FROM == "DERIVES_FROM"
        assert RelationshipType.DEPENDS_ON == "DEPENDS_ON"
        assert RelationshipType.SOURCES_FROM == "SOURCES_FROM"
        assert RelationshipType.TRANSFORMS_TO == "TRANSFORMS_TO"
        # Column-level
        assert RelationshipType.DERIVED_FROM == "DERIVED_FROM"

    def test_relationship_type_referential(self):
        """Test referential relationship types."""
        assert RelationshipType.REFERENCES == "REFERENCES"
        assert RelationshipType.FOREIGN_KEY == "FOREIGN_KEY"

    def test_relationship_type_semantic(self):
        """Test semantic/glossary relationship types."""
        assert RelationshipType.APPLIES_TO == "APPLIES_TO"
        assert RelationshipType.RELATED_TO == "RELATED_TO"

    def test_relationship_type_metadata(self):
        """Test metadata relationship types."""
        assert RelationshipType.HAS_TAG == "HAS_TAG"
        assert RelationshipType.HAS_ASPECT == "HAS_ASPECT"
        assert RelationshipType.INSTANCE_OF == "INSTANCE_OF"
        assert RelationshipType.SAME_AS == "SAME_AS"

    def test_relationship_type_quality(self):
        """Test quality relationship types."""
        assert RelationshipType.HAS_TEST == "HAS_TEST"
        assert RelationshipType.TESTS == "TESTS"
        assert RelationshipType.HAS_ASSERTION == "HAS_ASSERTION"
        assert RelationshipType.HAS_QUALITY_METRIC == "HAS_QUALITY_METRIC"
        assert RelationshipType.HAS_POLICY == "HAS_POLICY"

    def test_relationship_type_execution(self):
        """Test execution relationship types."""
        assert RelationshipType.READS_FROM == "READS_FROM"
        assert RelationshipType.WRITES_TO == "WRITES_TO"
        assert RelationshipType.EXECUTES == "EXECUTES"
        assert RelationshipType.PRODUCED_BY == "PRODUCED_BY"

    def test_enum_string_comparison(self):
        """Test that enums can be compared with strings."""
        assert EntityType.TABLE == "table"
        assert RelationshipType.CONTAINS == "CONTAINS"

    def test_column_node_creation(self):
        """Test creating a column entity (critical for column-as-nodes architecture)."""
        column = ExtractedEntity(
            id="bigquery:project.dataset.table.column_name",
            type=EntityType.COLUMN,
            source_plugin="BigQueryExtractor",
            properties={
                "name": "customer_id",
                "data_type": "INT64",
                "mode": "REQUIRED",
                "ordinal_position": 1,
                "is_nullable": False,
            },
        )

        assert column.type == EntityType.COLUMN
        assert column.properties["name"] == "customer_id"
        assert column.properties["data_type"] == "INT64"

    def test_column_level_lineage_relationship(self):
        """Test column-to-column lineage relationship."""
        lineage = ExtractedRelationship(
            source_id="bigquery:project.staging.customers.email",
            target_id="bigquery:project.raw.customers.email_address",
            type=RelationshipType.DERIVED_FROM,
            properties={"transformation_logic": "SELECT email_address AS email"},
            confidence=1.0,
        )

        assert lineage.type == RelationshipType.DERIVED_FROM
        assert lineage.properties["transformation_logic"]

    def test_glossary_term_to_column_relationship(self):
        """Test business glossary term mapped to column."""
        mapping = ExtractedRelationship(
            source_id="glossary:term:customer_identifier",
            target_id="bigquery:project.analytics.customers.customer_id",
            type=RelationshipType.APPLIES_TO,
            properties={"approved_by": "data_steward", "approved_date": "2024-01-01"},
            confidence=0.95,
        )

        assert mapping.type == RelationshipType.APPLIES_TO
        assert mapping.confidence == 0.95
