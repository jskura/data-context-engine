"""
dbt Extraction Data Quality Tests.

These tests validate that the DbtExtractor correctly extracts:
- Sources, models, columns
- Model metadata (materialization, tags, descriptions)
- Column-level lineage
- Tests and test relationships
- Dependencies (DEPENDS_ON relationships)
"""

import pytest
from context_engine.extractors.dbt_extractor import DbtExtractor


@pytest.mark.e2e
@pytest.mark.requires_neo4j
@pytest.mark.requires_dbt
class TestDbtExtraction:
    """Test dbt extractor data quality."""

    def test_source_extraction(
        self,
        test_config,
        neo4j_storage,
        dbt_artifacts,
        neo4j_query_helpers,
        neo4j_session,
    ):
        """Test that dbt sources are correctly extracted."""
        # Extract
        extractor = DbtExtractor(
            manifest_path=str(dbt_artifacts["manifest"]),
            catalog_path=str(dbt_artifacts["catalog"]),
        )

        entities = list(extractor.extract_entities())
        for entity in entities:
            neo4j_storage.store_entity(entity)

        # Validate source count
        source_count = neo4j_query_helpers.count_nodes("Source")
        assert source_count >= 3, f"Expected >=3 sources, got {source_count}"

        # Validate source names
        result = neo4j_session.run("""
            MATCH (s:Source)
            RETURN s.name as name, s.source_name as source_name
            ORDER BY name
        """)
        sources = [dict(record) for record in result]

        source_names = [s["name"] for s in sources]
        expected_sources = ["customers", "orders", "products"]

        for source_name in expected_sources:
            assert source_name in source_names, f"Missing source: {source_name}"

        # Validate source has metadata
        result = neo4j_session.run("""
            MATCH (s:Source {name: 'customers'})
            RETURN s.database as database, s.schema as schema
        """)
        customers_source = result.single()

        assert customers_source["database"] is not None, "Source should have database"
        assert customers_source["schema"] == "test_analytics", "Source should reference test_analytics"

    def test_model_extraction(
        self,
        test_config,
        neo4j_storage,
        dbt_artifacts,
        neo4j_query_helpers,
        neo4j_session,
    ):
        """Test that dbt models are correctly extracted with metadata."""
        # Extract
        extractor = DbtExtractor(
            manifest_path=str(dbt_artifacts["manifest"]),
            catalog_path=str(dbt_artifacts["catalog"]),
        )

        entities = list(extractor.extract_entities())
        for entity in entities:
            neo4j_storage.store_entity(entity)

        # Validate model count
        model_count = neo4j_query_helpers.count_nodes("Model")
        assert model_count >= 5, f"Expected >=5 models, got {model_count}"

        # Validate model names
        result = neo4j_session.run("""
            MATCH (m:Model)
            RETURN m.name as name
            ORDER BY name
        """)
        model_names = [record["name"] for record in result]

        expected_models = ["stg_customers", "stg_orders", "stg_products",
                          "customer_metrics", "order_summary"]

        for model_name in expected_models:
            assert model_name in model_names, f"Missing model: {model_name}"

    def test_model_materialization(
        self,
        test_config,
        neo4j_storage,
        dbt_artifacts,
        neo4j_query_helpers,
        neo4j_session,
    ):
        """Test that model materialization is correctly extracted."""
        # Extract
        extractor = DbtExtractor(
            manifest_path=str(dbt_artifacts["manifest"]),
            catalog_path=str(dbt_artifacts["catalog"]),
        )

        entities = list(extractor.extract_entities())
        for entity in entities:
            neo4j_storage.store_entity(entity)

        # Validate staging models are views
        result = neo4j_session.run("""
            MATCH (m:Model)
            WHERE m.name STARTS WITH 'stg_'
            RETURN m.name as name, m.materialization as materialization
        """)
        staging_models = [dict(record) for record in result]

        for model in staging_models:
            assert model["materialization"] == "view", (
                f"Staging model {model['name']} should be view, "
                f"got {model['materialization']}"
            )

        # Validate marts models are tables
        result = neo4j_session.run("""
            MATCH (m:Model)
            WHERE m.name IN ['customer_metrics', 'order_summary']
            RETURN m.name as name, m.materialization as materialization
        """)
        marts_models = [dict(record) for record in result]

        for model in marts_models:
            assert model["materialization"] == "table", (
                f"Marts model {model['name']} should be table, "
                f"got {model['materialization']}"
            )

    def test_model_tags(
        self,
        test_config,
        neo4j_storage,
        dbt_artifacts,
        neo4j_query_helpers,
        neo4j_session,
    ):
        """Test that model tags are correctly extracted."""
        # Extract
        extractor = DbtExtractor(
            manifest_path=str(dbt_artifacts["manifest"]),
            catalog_path=str(dbt_artifacts["catalog"]),
        )

        entities = list(extractor.extract_entities())
        for entity in entities:
            neo4j_storage.store_entity(entity)

        # Validate staging models have 'staging' tag
        result = neo4j_session.run("""
            MATCH (m:Model {name: 'stg_customers'})
            RETURN m.tags as tags
        """)
        stg_customers = result.single()

        tags = stg_customers["tags"]
        assert tags is not None, "Model should have tags"
        assert "staging" in tags, "Staging model should have 'staging' tag"
        assert "test_data" in tags, "Model should have 'test_data' tag"

        # Validate marts models have 'marts' tag
        result = neo4j_session.run("""
            MATCH (m:Model {name: 'customer_metrics'})
            RETURN m.tags as tags
        """)
        customer_metrics = result.single()

        tags = customer_metrics["tags"]
        assert "marts" in tags, "Marts model should have 'marts' tag"

    def test_column_extraction(
        self,
        test_config,
        neo4j_storage,
        dbt_artifacts,
        neo4j_query_helpers,
        neo4j_session,
    ):
        """Test that model columns are correctly extracted."""
        # Extract
        extractor = DbtExtractor(
            manifest_path=str(dbt_artifacts["manifest"]),
            catalog_path=str(dbt_artifacts["catalog"]),
            extract_column_lineage=True,
        )

        entities = list(extractor.extract_entities())
        for entity in entities:
            neo4j_storage.store_entity(entity)

        relationships = list(extractor.extract_relationships())
        for rel in relationships:
            neo4j_storage.store_relationship(rel)

        # Validate column count
        column_count = neo4j_query_helpers.count_nodes("Column")
        assert column_count >= 30, f"Expected >=30 columns, got {column_count}"

        # Validate stg_customers columns
        result = neo4j_session.run("""
            MATCH (m:Model {name: 'stg_customers'})-[:HAS_COLUMN]->(c:Column)
            RETURN c.name as name, c.data_type as type
            ORDER BY name
        """)
        columns = [dict(record) for record in result]

        # Should have at least customer_id, customer_name, email columns
        column_names = [c["name"] for c in columns]
        assert "customer_id" in column_names, "Missing customer_id column"
        assert "customer_name" in column_names, "Missing customer_name column"
        assert "email" in column_names, "Missing email column"

        # Validate data types are present (from catalog.json)
        for col in columns:
            assert col["type"] is not None, f"Column {col['name']} missing data_type"

    def test_model_dependencies(
        self,
        test_config,
        neo4j_storage,
        dbt_artifacts,
        neo4j_query_helpers,
        neo4j_session,
    ):
        """Test that model dependencies (DEPENDS_ON) are correctly extracted."""
        # Extract
        extractor = DbtExtractor(
            manifest_path=str(dbt_artifacts["manifest"]),
            catalog_path=str(dbt_artifacts["catalog"]),
        )

        entities = list(extractor.extract_entities())
        for entity in entities:
            neo4j_storage.store_entity(entity)

        relationships = list(extractor.extract_relationships())
        for rel in relationships:
            neo4j_storage.store_relationship(rel)

        # Validate DEPENDS_ON count
        depends_on_count = neo4j_query_helpers.count_relationships("DEPENDS_ON")
        assert depends_on_count >= 5, f"Expected >=5 DEPENDS_ON relationships, got {depends_on_count}"

        # Validate stg_customers depends on customers source
        result = neo4j_session.run("""
            MATCH (m:Model {name: 'stg_customers'})-[:DEPENDS_ON]->(s:Source {name: 'customers'})
            RETURN count(*) as count
        """)
        count = result.single()["count"]
        assert count == 1, "stg_customers should depend on customers source"

        # Validate customer_metrics depends on staging models
        result = neo4j_session.run("""
            MATCH (m:Model {name: 'customer_metrics'})-[:DEPENDS_ON]->(dep:Model)
            WHERE dep.name STARTS WITH 'stg_'
            RETURN dep.name as name
            ORDER BY name
        """)
        dependencies = [record["name"] for record in result]

        # customer_metrics depends on stg_customers and stg_orders
        assert "stg_customers" in dependencies, "customer_metrics should depend on stg_customers"
        assert "stg_orders" in dependencies, "customer_metrics should depend on stg_orders"

        # Validate order_summary depends on all 3 staging models
        result = neo4j_session.run("""
            MATCH (m:Model {name: 'order_summary'})-[:DEPENDS_ON]->(dep:Model)
            WHERE dep.name STARTS WITH 'stg_'
            RETURN dep.name as name
            ORDER BY name
        """)
        dependencies = [record["name"] for record in result]

        expected_deps = ["stg_customers", "stg_orders", "stg_products"]
        for dep in expected_deps:
            assert dep in dependencies, f"order_summary should depend on {dep}"

    def test_column_lineage(
        self,
        test_config,
        neo4j_storage,
        dbt_artifacts,
        neo4j_query_helpers,
        neo4j_session,
    ):
        """Test that column-level lineage is correctly extracted."""
        # Extract with column lineage enabled
        extractor = DbtExtractor(
            manifest_path=str(dbt_artifacts["manifest"]),
            catalog_path=str(dbt_artifacts["catalog"]),
            extract_column_lineage=True,
        )

        entities = list(extractor.extract_entities())
        for entity in entities:
            neo4j_storage.store_entity(entity)

        relationships = list(extractor.extract_relationships())
        for rel in relationships:
            neo4j_storage.store_relationship(rel)

        # Validate column-level DEPENDS_ON relationships exist
        result = neo4j_session.run("""
            MATCH (c1:Column)-[:DEPENDS_ON]->(c2:Column)
            RETURN count(*) as count
        """)
        col_lineage_count = result.single()["count"]

        # Should have some column lineage (exact count depends on dbt manifest)
        assert col_lineage_count > 0, "Should have column-level lineage relationships"

    def test_test_extraction(
        self,
        test_config,
        neo4j_storage,
        dbt_artifacts,
        neo4j_query_helpers,
        neo4j_session,
    ):
        """Test that dbt tests are correctly extracted."""
        # Extract with tests enabled
        extractor = DbtExtractor(
            manifest_path=str(dbt_artifacts["manifest"]),
            catalog_path=str(dbt_artifacts["catalog"]),
            extract_tests=True,
        )

        entities = list(extractor.extract_entities())
        for entity in entities:
            neo4j_storage.store_entity(entity)

        relationships = list(extractor.extract_relationships())
        for rel in relationships:
            neo4j_storage.store_relationship(rel)

        # Validate test count
        test_count = neo4j_query_helpers.count_nodes("Test")
        assert test_count > 0, "Should have extracted dbt tests"

        # Validate test types
        result = neo4j_session.run("""
            MATCH (t:Test)
            RETURN t.test_type as type, count(*) as count
            ORDER BY type
        """)
        test_types = {record["type"]: record["count"] for record in result}

        # Should have various test types (unique, not_null, relationships, etc.)
        assert len(test_types) > 0, "Should have different test types"

        # Common test types from our dbt project
        common_types = ["unique", "not_null", "relationships", "accepted_values"]
        found_types = [t for t in common_types if t in test_types]
        assert len(found_types) > 0, f"Should have some common test types, found: {list(test_types.keys())}"

    def test_model_descriptions(
        self,
        test_config,
        neo4j_storage,
        dbt_artifacts,
        neo4j_query_helpers,
        neo4j_session,
    ):
        """Test that model and column descriptions are extracted."""
        # Extract
        extractor = DbtExtractor(
            manifest_path=str(dbt_artifacts["manifest"]),
            catalog_path=str(dbt_artifacts["catalog"]),
        )

        entities = list(extractor.extract_entities())
        for entity in entities:
            neo4j_storage.store_entity(entity)

        # Validate model has description
        result = neo4j_session.run("""
            MATCH (m:Model {name: 'customer_metrics'})
            RETURN m.description as description
        """)
        model = result.single()

        assert model["description"] is not None, "Model should have description"
        assert len(model["description"]) > 0, "Model description should not be empty"

        # Validate column has description
        result = neo4j_session.run("""
            MATCH (m:Model {name: 'stg_customers'})-[:HAS_COLUMN]->(c:Column {name: 'customer_id'})
            RETURN c.description as description
        """)
        column = result.single()

        assert column is not None, "Should find customer_id column"
        assert column["description"] is not None, "Column should have description"

    def test_no_orphan_entities(
        self,
        test_config,
        neo4j_storage,
        dbt_artifacts,
        neo4j_query_helpers,
        neo4j_session,
    ):
        """Test that all entities have proper relationships (no orphans)."""
        # Extract
        extractor = DbtExtractor(
            manifest_path=str(dbt_artifacts["manifest"]),
            catalog_path=str(dbt_artifacts["catalog"]),
            extract_column_lineage=True,
        )

        entities = list(extractor.extract_entities())
        for entity in entities:
            neo4j_storage.store_entity(entity)

        relationships = list(extractor.extract_relationships())
        for rel in relationships:
            neo4j_storage.store_relationship(rel)

        # Validate all columns belong to a model or source
        result = neo4j_session.run("""
            MATCH (c:Column)
            WHERE NOT (c)<-[:HAS_COLUMN]-()
            RETURN count(c) as orphan_count
        """)
        orphan_columns = result.single()["orphan_count"]
        assert orphan_columns == 0, f"Found {orphan_columns} columns not linked to models/sources"

        # Validate all models have dependencies (except sources)
        result = neo4j_session.run("""
            MATCH (m:Model)
            WHERE NOT (m)-[:DEPENDS_ON]->()
            RETURN m.name as name
        """)
        orphan_models = [record["name"] for record in result]

        # Staging models should all have dependencies on sources
        staging_orphans = [m for m in orphan_models if m.startswith("stg_")]
        assert len(staging_orphans) == 0, f"Found staging models without dependencies: {staging_orphans}"

    def test_manifest_and_catalog_sync(
        self,
        test_config,
        neo4j_storage,
        dbt_artifacts,
        neo4j_query_helpers,
        neo4j_session,
    ):
        """Test that manifest and catalog data are properly synchronized."""
        # Extract
        extractor = DbtExtractor(
            manifest_path=str(dbt_artifacts["manifest"]),
            catalog_path=str(dbt_artifacts["catalog"]),
        )

        entities = list(extractor.extract_entities())

        # Both manifest and catalog should provide column data
        # Catalog provides actual data types, manifest provides definitions
        # They should be merged correctly

        # Store and validate
        for entity in entities:
            neo4j_storage.store_entity(entity)

        # Check that columns have both manifest data (descriptions) and catalog data (types)
        result = neo4j_session.run("""
            MATCH (c:Column)
            WHERE c.description IS NOT NULL AND c.data_type IS NOT NULL
            RETURN count(c) as count
        """)
        synced_columns = result.single()["count"]

        # Most columns should have both description and type
        total_columns = neo4j_query_helpers.count_nodes("Column")
        sync_ratio = synced_columns / total_columns if total_columns > 0 else 0

        assert sync_ratio > 0.5, (
            f"Only {synced_columns}/{total_columns} columns have both "
            "description and type (expected >50%)"
        )
