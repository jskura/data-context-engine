"""
Tests to verify Neo4j adapter stores BOTH property naming conventions.

This test ensures the fix for the "unknown" entity metadata issue remains in place.
The fix adds source_system and entity_type properties in addition to source_plugin
and type properties for API compatibility.
"""

import pytest
from unittest.mock import Mock, MagicMock, patch
from datetime import datetime

from knowledge_extraction.core.models import ExtractedEntity, EntityType
from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter, StorageConfig


class TestNeo4jAdapterPropertyNaming:
    """
    Tests to verify Neo4j adapter stores both naming conventions for API compatibility.
    """

    @pytest.fixture
    def config(self):
        """Fixture providing storage config."""
        return StorageConfig(
            uri="bolt://localhost:7687",
            username="neo4j",
            password="password",
            database="neo4j"
        )

    @pytest.fixture
    def adapter(self, config):
        """Fixture providing adapter with mocked driver."""
        adapter = Neo4jAdapter(config)
        adapter._driver = MagicMock()
        adapter._connected = True
        return adapter

    def test_batch_create_nodes_includes_entity_type(self, adapter):
        """
        Test that batch_create_nodes includes entity_type in properties.

        This is critical for API queries that filter on n.entity_type.
        """
        entity = ExtractedEntity(
            id="bigquery:project.dataset.table",
            type=EntityType.TABLE,
            source_plugin="BigQueryExtractor",
            properties={"name": "table", "row_count": 1000}
        )

        # Mock the session
        mock_session = MagicMock()
        mock_result = MagicMock()
        mock_result.__iter__ = lambda self: iter([{"id": entity.id}])
        adapter._driver.session.return_value.__enter__ = MagicMock(return_value=mock_session)
        adapter._driver.session.return_value.__exit__ = MagicMock(return_value=None)

        # Capture the query parameters
        captured_params = []

        def capture_run(query, params):
            captured_params.append(params)
            return mock_result

        mock_session.run = capture_run

        # Execute batch create
        adapter.batch_create_nodes([entity])

        # Verify entity_type was included in properties
        assert len(captured_params) > 0
        nodes_param = captured_params[0].get("nodes", [])
        assert len(nodes_param) > 0

        node_props = nodes_param[0].get("properties", {})
        assert "entity_type" in node_props, "entity_type should be in properties for API compatibility"
        assert node_props["entity_type"] == "table", f"Expected 'table', got '{node_props.get('entity_type')}'"

    def test_batch_create_nodes_includes_source_system(self, adapter):
        """
        Test that batch_create_nodes includes source_system in properties.

        This is critical for API queries that filter on n.source_system.
        """
        entity = ExtractedEntity(
            id="bigquery:project.dataset.table",
            type=EntityType.TABLE,
            source_plugin="BigQueryExtractor",
            properties={"name": "table"}
        )

        # Mock the session
        mock_session = MagicMock()
        mock_result = MagicMock()
        mock_result.__iter__ = lambda self: iter([{"id": entity.id}])
        adapter._driver.session.return_value.__enter__ = MagicMock(return_value=mock_session)
        adapter._driver.session.return_value.__exit__ = MagicMock(return_value=None)

        # Capture the query parameters
        captured_params = []

        def capture_run(query, params):
            captured_params.append(params)
            return mock_result

        mock_session.run = capture_run

        # Execute batch create
        adapter.batch_create_nodes([entity])

        # Verify source_system was included in properties
        assert len(captured_params) > 0
        nodes_param = captured_params[0].get("nodes", [])
        assert len(nodes_param) > 0

        node_props = nodes_param[0].get("properties", {})
        assert "source_system" in node_props, "source_system should be in properties for API compatibility"
        assert node_props["source_system"] == "BigQueryExtractor"

    def test_batch_create_nodes_preserves_original_properties(self, adapter):
        """
        Test that batch_create_nodes still includes original type and source_plugin.

        Both naming conventions should be present for backward compatibility.
        """
        entity = ExtractedEntity(
            id="bigquery:project.dataset.table",
            type=EntityType.COLUMN,
            source_plugin="BigQueryExtractor",
            properties={"name": "column", "data_type": "STRING"}
        )

        # Mock the session
        mock_session = MagicMock()
        mock_result = MagicMock()
        mock_result.__iter__ = lambda self: iter([{"id": entity.id}])
        adapter._driver.session.return_value.__enter__ = MagicMock(return_value=mock_session)
        adapter._driver.session.return_value.__exit__ = MagicMock(return_value=None)

        # Capture the query parameters
        captured_params = []

        def capture_run(query, params):
            captured_params.append(params)
            return mock_result

        mock_session.run = capture_run

        # Execute batch create
        adapter.batch_create_nodes([entity])

        # Verify both naming conventions are present
        assert len(captured_params) > 0
        nodes_param = captured_params[0].get("nodes", [])
        assert len(nodes_param) > 0

        node = nodes_param[0]
        node_props = node.get("properties", {})

        # Original properties
        assert node.get("type") == "column", "type should still be set on node"
        assert node_props.get("source_plugin") == "BigQueryExtractor", "source_plugin should be in properties"

        # New properties for API compatibility
        assert node_props.get("entity_type") == "column", "entity_type should be in properties"
        assert node_props.get("source_system") == "BigQueryExtractor", "source_system should be in properties"

    def test_batch_create_nodes_handles_enum_type_value(self, adapter):
        """
        Test that entity_type correctly extracts the enum value (not enum repr).
        """
        entity = ExtractedEntity(
            id="test:entity",
            type=EntityType.VIEW,  # This is an enum
            source_plugin="TestExtractor",
            properties={"name": "test"}
        )

        # Mock the session
        mock_session = MagicMock()
        mock_result = MagicMock()
        mock_result.__iter__ = lambda self: iter([{"id": entity.id}])
        adapter._driver.session.return_value.__enter__ = MagicMock(return_value=mock_session)
        adapter._driver.session.return_value.__exit__ = MagicMock(return_value=None)

        # Capture the query parameters
        captured_params = []

        def capture_run(query, params):
            captured_params.append(params)
            return mock_result

        mock_session.run = capture_run

        # Execute batch create
        adapter.batch_create_nodes([entity])

        # Verify entity_type is the enum VALUE, not the enum repr
        assert len(captured_params) > 0
        nodes_param = captured_params[0].get("nodes", [])
        node_props = nodes_param[0].get("properties", {})

        # Should be "view", not "EntityType.VIEW"
        assert node_props.get("entity_type") == "view", \
            f"entity_type should be 'view', got '{node_props.get('entity_type')}'"


class TestEntityTypeEnumHandling:
    """
    Tests to verify EntityType enum is handled correctly.
    """

    def test_entity_type_value_extraction(self):
        """Test that we correctly extract the string value from EntityType enum."""
        # Test various EntityType enums
        test_cases = [
            (EntityType.TABLE, "table"),
            (EntityType.VIEW, "view"),
            (EntityType.COLUMN, "column"),
            (EntityType.DATASET, "dataset"),
            (EntityType.DBT_MODEL, "dbt_model"),
        ]

        for entity_type, expected_value in test_cases:
            # The fix should use: entity.type.value if hasattr(entity.type, 'value') else str(entity.type)
            actual_value = entity_type.value if hasattr(entity_type, 'value') else str(entity_type)
            assert actual_value == expected_value, \
                f"Expected '{expected_value}' for {entity_type}, got '{actual_value}'"

    def test_entity_type_works_with_string_fallback(self):
        """Test that string entity types also work (for backward compatibility)."""
        # If someone passes a string instead of enum (shouldn't happen, but defensive)
        string_type = "custom_type"

        # The fix should handle this:
        actual_value = string_type.value if hasattr(string_type, 'value') else str(string_type)
        assert actual_value == "custom_type"
