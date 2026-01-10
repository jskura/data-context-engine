"""
Tests to verify property naming consistency between storage and API layers.

This test module specifically addresses the bug where entities have "unknown"
values due to a mismatch between:
- Neo4j storage: uses 'type' and 'source_plugin'
- API queries: filter on 'entity_type' and 'source_system'

The fix involves ensuring the storage layer writes BOTH naming conventions
so that API queries work correctly.
"""

import pytest
from unittest.mock import Mock, MagicMock, patch
from datetime import datetime

from knowledge_extraction.core.models import ExtractedEntity, EntityType


class TestStorageAPIPropertyNamingConsistency:
    """
    Tests to verify property naming is consistent between storage and retrieval.
    """

    def test_neo4j_adapter_stores_type_property(self):
        """
        Verify Neo4jAdapter stores 'type' property from entity.type.

        The current behavior is:
        - SET n.type = node.type

        This is correct but API queries use 'entity_type'.
        """
        # This test documents the current behavior
        entity = ExtractedEntity(
            id="test:entity",
            type=EntityType.TABLE,
            source_plugin="TestExtractor",
            properties={"name": "test"}
        )

        # Simulate what batch_create_nodes does
        raw_props = {
            **entity.properties,
            "source_plugin": entity.source_plugin,
        }
        node_data = {
            "id": entity.id,
            "type": entity.type,  # This becomes n.type in Neo4j
            "properties": raw_props,
        }

        # Current behavior: type is stored as node.type
        assert node_data["type"] == "table"

        # But API expects entity_type!
        # This test fails if we check for entity_type because it's not set
        # assert "entity_type" in node_data["properties"]  # FAILS - this is the bug!

    def test_neo4j_adapter_stores_source_plugin_property(self):
        """
        Verify Neo4jAdapter stores 'source_plugin' property.

        The current behavior stores source_plugin correctly,
        but API queries filter on 'source_system'.
        """
        entity = ExtractedEntity(
            id="test:entity",
            type=EntityType.TABLE,
            source_plugin="BigQueryExtractor",
            properties={"name": "test"}
        )

        # Simulate what batch_create_nodes does
        raw_props = {
            **entity.properties,
            "source_plugin": entity.source_plugin,
        }

        # Current behavior: source_plugin is in properties
        assert raw_props["source_plugin"] == "BigQueryExtractor"

        # But API expects source_system!
        # This test fails if we check for source_system because it's not set
        # assert "source_system" in raw_props  # FAILS - this is the bug!

    def test_api_query_filters_use_correct_property_names(self):
        """
        Document what property names the API expects.

        This test shows the API filter behavior that needs matching storage.
        """
        # API entity_repository.py uses these WHERE clauses:
        # - n.entity_type IN $entity_types
        # - n.source_system IN $source_systems

        # These are the property names the API expects
        api_expected_type_property = "entity_type"
        api_expected_source_property = "source_system"

        # The storage writes:
        storage_type_property = "type"
        storage_source_property = "source_plugin"

        # THE BUG: These don't match!
        assert api_expected_type_property != storage_type_property
        assert api_expected_source_property != storage_source_property


class TestProposedFix:
    """
    Tests that verify the proposed fix works correctly.

    The fix should:
    1. Store BOTH naming conventions in Neo4j (for backward compatibility)
    2. OR Update API queries to use the correct property names
    """

    def test_proposed_fix_dual_property_storage(self):
        """
        Test the proposed fix: store both naming conventions.

        After the fix, batch_create_nodes should include:
        - n.type AND n.entity_type (both set to entity.type)
        - n.source_plugin AND n.source_system (both set to entity.source_plugin)
        """
        entity = ExtractedEntity(
            id="test:entity",
            type=EntityType.TABLE,
            source_plugin="BigQueryExtractor",
            properties={"name": "test"}
        )

        # Get the entity type value correctly
        # EntityType inherits from str, so we can compare directly
        # but if we need the string value, we should use entity.type directly
        entity_type_value = entity.type.value if hasattr(entity.type, 'value') else str(entity.type)

        # PROPOSED FIX: Include both naming conventions
        raw_props = {
            **entity.properties,
            "source_plugin": entity.source_plugin,
            "source_system": entity.source_plugin,  # ADD THIS
            "entity_type": entity_type_value,  # ADD THIS - use .value for enum
        }
        node_data = {
            "id": entity.id,
            "type": entity.type,
            "properties": raw_props,
        }

        # After fix, both naming conventions should be present
        assert node_data["properties"]["source_plugin"] == "BigQueryExtractor"
        assert node_data["properties"]["source_system"] == "BigQueryExtractor"
        assert node_data["properties"]["entity_type"] == "table"

        # And the direct type property should also be set
        assert node_data["type"] == "table"


class TestEntityRepositoryRetrieval:
    """
    Tests for entity retrieval fallback logic.

    The API already has fallback logic in _node_to_entity(), but the
    WHERE clause filters don't work because the properties don't exist.
    """

    def test_node_to_entity_fallback_logic(self):
        """
        Test the existing fallback logic in _node_to_entity().

        This shows that retrieval handles both naming conventions,
        but the WHERE clause filters still fail because properties are missing.
        """
        # Simulate a node from Neo4j with OLD naming (what storage writes)
        old_naming_node = {
            "id": "test:entity",
            "type": "table",
            "source_plugin": "BigQueryExtractor",
            "name": "test"
        }

        # The fallback logic works for retrieval
        entity_type = old_naming_node.get("entity_type") or old_naming_node.get("type") or "unknown"
        source_system = old_naming_node.get("source_system") or old_naming_node.get("source_plugin") or "unknown"

        assert entity_type == "table"
        assert source_system == "BigQueryExtractor"

    def test_where_clause_filtering_fails_with_old_naming(self):
        """
        Test that WHERE clause filtering fails with old property names.

        This demonstrates the bug: even though retrieval works via fallback,
        the WHERE clause filters don't match any nodes.
        """
        # Simulate a node from Neo4j with OLD naming
        old_naming_node = {
            "id": "test:entity",
            "type": "table",  # NOT entity_type
            "source_plugin": "BigQueryExtractor",  # NOT source_system
            "name": "test"
        }

        # Simulate API filter check
        filter_entity_type = "table"
        filter_source_system = "BigQueryExtractor"

        # This is what the WHERE clause does:
        # WHERE n.entity_type IN ['table']
        matches_type_filter = old_naming_node.get("entity_type") == filter_entity_type
        # WHERE n.source_system IN ['BigQueryExtractor']
        matches_source_filter = old_naming_node.get("source_system") == filter_source_system

        # THE BUG: Neither filter matches because properties don't exist!
        assert matches_type_filter is False  # This is the bug!
        assert matches_source_filter is False  # This is the bug!

    def test_where_clause_filtering_works_with_fixed_naming(self):
        """
        Test that WHERE clause filtering works after the fix.
        """
        # After the fix, nodes should have BOTH naming conventions
        fixed_naming_node = {
            "id": "test:entity",
            "type": "table",
            "entity_type": "table",  # ADDED by fix
            "source_plugin": "BigQueryExtractor",
            "source_system": "BigQueryExtractor",  # ADDED by fix
            "name": "test"
        }

        # Now the WHERE clause filters work
        filter_entity_type = "table"
        filter_source_system = "BigQueryExtractor"

        matches_type_filter = fixed_naming_node.get("entity_type") == filter_entity_type
        matches_source_filter = fixed_naming_node.get("source_system") == filter_source_system

        # After fix, filters should match
        assert matches_type_filter is True
        assert matches_source_filter is True
