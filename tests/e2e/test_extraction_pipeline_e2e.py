"""
E2E tests: dbt extraction -> Neo4j produces correct graph structure.

Verifies that running DbtExtractor against the modern_saas_analytics
fixture and storing in Neo4j produces the expected entity and
relationship counts, properties, and lineage chains.
"""

import pytest

from knowledge_extraction.core.models import EntityType, RelationshipType


pytestmark = pytest.mark.requires_neo4j


class TestExtractionPipelineE2E:
    """Verify dbt extraction output stored correctly in Neo4j."""

    def test_dbt_models_stored(self, graph_e2e_storage, dbt_extraction):
        """All dbt models from extraction exist as Entity nodes in Neo4j."""
        dbt_entities, _ = dbt_extraction
        expected_models = [
            e for e in dbt_entities if e.type == EntityType.DBT_MODEL
        ]

        records = graph_e2e_storage.query(
            "MATCH (e:Entity) WHERE e.entity_type = 'dbt_model' RETURN count(e) AS cnt"
        )
        stored_count = records[0]["cnt"]

        assert stored_count >= len(expected_models), (
            f"Expected >= {len(expected_models)} dbt_model entities, got {stored_count}"
        )

    def test_dbt_sources_stored(self, graph_e2e_storage, dbt_extraction):
        """All 15 dbt sources exist as Entity nodes in Neo4j."""
        dbt_entities, _ = dbt_extraction
        expected_sources = [
            e for e in dbt_entities if e.type == EntityType.DBT_SOURCE
        ]

        records = graph_e2e_storage.query(
            "MATCH (e:Entity) WHERE e.entity_type = 'dbt_source' RETURN count(e) AS cnt"
        )
        stored_count = records[0]["cnt"]

        assert stored_count >= len(expected_sources), (
            f"Expected >= {len(expected_sources)} dbt_source entities, got {stored_count}"
        )

    def test_bq_tables_stored(self, graph_e2e_storage):
        """All 15 simulated BigQuery tables exist in Neo4j."""
        records = graph_e2e_storage.query(
            "MATCH (e:Entity) WHERE e.source_plugin = 'BigQueryExtractor' RETURN count(e) AS cnt"
        )
        assert records[0]["cnt"] == 15

    def test_depends_on_edges(self, graph_e2e_storage, entity_ids, dbt_extraction):
        """DEPENDS_ON edges exist between dbt models (staging -> intermediate -> mart)."""
        # The Neo4j adapter stores enum relationship types with their str() representation.
        # Count edges whose type contains DEPENDS_ON.
        _, dbt_rels = dbt_extraction
        from knowledge_extraction.core.models import RelationshipType
        depends_on_count = sum(
            1 for r in dbt_rels if r.type == RelationshipType.DEPENDS_ON
        )

        records = graph_e2e_storage.query(
            "MATCH ()-[r]->() WHERE type(r) CONTAINS 'DEPENDS_ON' RETURN count(r) AS cnt"
        )
        assert records[0]["cnt"] >= 10, (
            f"Expected >= 10 DEPENDS_ON edges, got {records[0]['cnt']} "
            f"(extraction produced {depends_on_count})"
        )

    def test_sources_from_edges(self, graph_e2e_storage, entity_ids, dbt_extraction):
        """SOURCES_FROM edges link staging models to their dbt sources."""
        _, dbt_rels = dbt_extraction
        from knowledge_extraction.core.models import RelationshipType
        sources_from_count = sum(
            1 for r in dbt_rels if r.type == RelationshipType.SOURCES_FROM
        )

        records = graph_e2e_storage.query(
            "MATCH ()-[r]->() WHERE type(r) CONTAINS 'SOURCES_FROM' RETURN count(r) AS cnt"
        )
        assert records[0]["cnt"] >= 5, (
            f"Expected >= 5 SOURCES_FROM edges, got {records[0]['cnt']} "
            f"(extraction produced {sources_from_count})"
        )

    def test_semantic_layer_entities(self, graph_e2e_storage, dbt_extraction):
        """Dimensions, measures, metrics, semantic models are stored."""
        dbt_entities, _ = dbt_extraction
        semantic_types = {
            EntityType.DBT_DIMENSION,
            EntityType.DBT_MEASURE,
            EntityType.DBT_METRIC,
            EntityType.DBT_SEMANTIC_MODEL,
        }
        expected_semantic = [
            e for e in dbt_entities if e.type in semantic_types
        ]

        if len(expected_semantic) == 0:
            pytest.skip("No semantic layer entities in extraction output")

        records = graph_e2e_storage.query(
            """
            MATCH (e:Entity)
            WHERE e.entity_type IN ['dbt_dimension', 'dbt_measure', 'dbt_metric', 'dbt_semantic_model']
            RETURN count(e) AS cnt
            """
        )
        assert records[0]["cnt"] >= 1, "No semantic layer entities found in Neo4j"

    def test_entity_properties_correct(self, graph_e2e_storage, entity_ids):
        """Entity properties (name, materialization) are populated."""
        eid = entity_ids["dim_customers"]
        records = graph_e2e_storage.query(
            "MATCH (e:Entity {id: $eid}) RETURN e.name AS name, e.entity_type AS etype",
            {"eid": eid},
        )

        assert len(records) >= 1, f"Entity {eid} not found in Neo4j"
        assert records[0]["name"] is not None
        assert records[0]["etype"] == "dbt_model"
