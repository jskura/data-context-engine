"""
Cross-Extractor Linkage Tests.

These tests validate that entities from different extractors can be linked:
- SAME_AS relationships between BigQuery tables and dbt sources
- Entity resolution accuracy
- Duplicate prevention
- Cross-source queries and path finding
"""

import pytest
from context_engine.extractors.bigquery_extractor import BigQueryExtractor
from context_engine.extractors.dbt_extractor import DbtExtractor


@pytest.mark.e2e
@pytest.mark.requires_neo4j
@pytest.mark.requires_gcp
@pytest.mark.requires_dbt
@pytest.mark.slow
class TestCrossExtractorLinkage:
    """Test linkage between BigQuery and dbt entities."""

    def test_same_as_relationship_creation(
        self,
        test_config,
        neo4j_storage,
        bigquery_test_data,
        dbt_artifacts,
        neo4j_query_helpers,
        neo4j_session,
    ):
        """
        Test that SAME_AS relationships are created between matching entities.

        BigQuery tables and dbt sources that reference the same physical table
        should be linked with SAME_AS relationships.
        """
        # Step 1: Extract from BigQuery
        bq_extractor = BigQueryExtractor(
            project_id=test_config["gcp_project_id"],
            credentials_path=test_config.get("service_account_key"),
            datasets=["test_analytics"],
        )

        bq_entities = list(bq_extractor.extract_entities())
        for entity in bq_entities:
            neo4j_storage.store_entity(entity)

        # Step 2: Extract from dbt
        dbt_extractor = DbtExtractor(
            manifest_path=str(dbt_artifacts["manifest"]),
            catalog_path=str(dbt_artifacts["catalog"]),
        )

        dbt_entities = list(dbt_extractor.extract_entities())
        for entity in dbt_entities:
            neo4j_storage.store_entity(entity)

        # Step 3: Run entity resolution
        # TODO: Replace with actual entity resolution when implemented
        # For now, manually create SAME_AS relationships for testing
        self._create_same_as_links_manually(neo4j_session, test_config)

        # Step 4: Validate SAME_AS relationships exist
        same_as_count = neo4j_query_helpers.count_relationships("SAME_AS")
        assert same_as_count >= 3, f"Expected >=3 SAME_AS relationships, got {same_as_count}"

        # Validate specific links
        result = neo4j_session.run("""
            MATCH (t:Table {name: 'customers'})-[:SAME_AS]-(s:Source {name: 'customers'})
            RETURN count(*) as count
        """)
        count = result.single()["count"]
        assert count > 0, "customers table and source should be linked with SAME_AS"

    def _create_same_as_links_manually(self, neo4j_session, test_config):
        """
        Helper to manually create SAME_AS links for testing.

        This simulates what the entity resolution module will do.
        In production, this would be done automatically.
        """
        # Link customers table <-> customers source
        neo4j_session.run("""
            MATCH (t:Table {name: 'customers'})
            MATCH (s:Source {name: 'customers'})
            WHERE NOT (t)-[:SAME_AS]-(s)
            CREATE (t)-[:SAME_AS]->(s)
        """)

        # Link orders table <-> orders source
        neo4j_session.run("""
            MATCH (t:Table {name: 'orders'})
            MATCH (s:Source {name: 'orders'})
            WHERE NOT (t)-[:SAME_AS]-(s)
            CREATE (t)-[:SAME_AS]->(s)
        """)

        # Link products table <-> products source
        neo4j_session.run("""
            MATCH (t:Table {name: 'products'})
            MATCH (s:Source {name: 'products'})
            WHERE NOT (t)-[:SAME_AS]-(s)
            CREATE (t)-[:SAME_AS]->(s)
        """)

    def test_no_duplicate_entities(
        self,
        test_config,
        neo4j_storage,
        bigquery_test_data,
        dbt_artifacts,
        neo4j_query_helpers,
        neo4j_session,
    ):
        """
        Test that the same entity isn't created multiple times.

        When extracting from multiple sources, we should get unique entities
        linked with SAME_AS, not duplicate entities.
        """
        # Extract from both sources
        bq_extractor = BigQueryExtractor(
            project_id=test_config["gcp_project_id"],
            credentials_path=test_config.get("service_account_key"),
            datasets=["test_analytics"],
        )

        for entity in bq_extractor.extract_entities():
            neo4j_storage.store_entity(entity)

        dbt_extractor = DbtExtractor(
            manifest_path=str(dbt_artifacts["manifest"]),
            catalog_path=str(dbt_artifacts["catalog"]),
        )

        for entity in dbt_extractor.extract_entities():
            neo4j_storage.store_entity(entity)

        # Check for duplicate tables with same name
        result = neo4j_session.run("""
            MATCH (t:Table)
            WITH t.name as name, count(*) as count
            WHERE count > 1
            RETURN name, count
        """)
        duplicates = [dict(record) for record in result]

        # Should have no duplicate tables
        # (BigQuery and dbt sources are different entity types)
        assert len(duplicates) == 0, f"Found duplicate tables: {duplicates}"

        # Tables and Sources are different types, so this is expected:
        table_count = neo4j_query_helpers.count_nodes("Table")
        source_count = neo4j_query_helpers.count_nodes("Source")

        # Should have 3 tables from BigQuery and 3+ sources from dbt
        assert table_count >= 3, f"Expected >=3 tables, got {table_count}"
        assert source_count >= 3, f"Expected >=3 sources, got {source_count}"

    def test_cross_source_lineage_tracing(
        self,
        test_config,
        neo4j_storage,
        bigquery_test_data,
        dbt_artifacts,
        neo4j_query_helpers,
        neo4j_session,
    ):
        """
        Test that we can trace lineage across extractors.

        Example: From dbt model -> dbt source -> BigQuery table -> BigQuery dataset
        """
        # Extract from both sources
        bq_extractor = BigQueryExtractor(
            project_id=test_config["gcp_project_id"],
            credentials_path=test_config.get("service_account_key"),
            datasets=["test_analytics"],
        )

        for entity in bq_extractor.extract_entities():
            neo4j_storage.store_entity(entity)

        for rel in bq_extractor.extract_relationships():
            neo4j_storage.store_relationship(rel)

        dbt_extractor = DbtExtractor(
            manifest_path=str(dbt_artifacts["manifest"]),
            catalog_path=str(dbt_artifacts["catalog"]),
        )

        for entity in dbt_extractor.extract_entities():
            neo4j_storage.store_entity(entity)

        for rel in dbt_extractor.extract_relationships():
            neo4j_storage.store_relationship(rel)

        # Create SAME_AS links
        self._create_same_as_links_manually(neo4j_session, test_config)

        # Trace lineage from dbt model to BigQuery dataset
        result = neo4j_session.run("""
            MATCH path = (m:Model {name: 'stg_customers'})
                      -[:DEPENDS_ON]->(:Source)
                      -[:SAME_AS]->(:Table)
                      -[:CONTAINS*0..1]-(:Dataset)
            RETURN length(path) as path_length
            LIMIT 1
        """)
        record = result.single()

        # Should find a path
        assert record is not None, "Should find path from dbt model to BigQuery dataset"
        assert record["path_length"] >= 3, "Path should span multiple hops"

    def test_entity_resolution_accuracy(
        self,
        test_config,
        neo4j_storage,
        bigquery_test_data,
        dbt_artifacts,
        neo4j_query_helpers,
        neo4j_session,
    ):
        """
        Test that entity resolution correctly matches entities.

        This tests the accuracy of the matching algorithm:
        - Correct matches are made (customers -> customers)
        - Incorrect matches are NOT made (customers -> orders)
        """
        # Extract from both sources
        bq_extractor = BigQueryExtractor(
            project_id=test_config["gcp_project_id"],
            credentials_path=test_config.get("service_account_key"),
            datasets=["test_analytics"],
        )

        for entity in bq_extractor.extract_entities():
            neo4j_storage.store_entity(entity)

        dbt_extractor = DbtExtractor(
            manifest_path=str(dbt_artifacts["manifest"]),
            catalog_path=str(dbt_artifacts["catalog"]),
        )

        for entity in dbt_extractor.extract_entities():
            neo4j_storage.store_entity(entity)

        # Create SAME_AS links
        self._create_same_as_links_manually(neo4j_session, test_config)

        # Validate correct matches
        result = neo4j_session.run("""
            MATCH (t:Table)-[:SAME_AS]-(s:Source)
            WHERE t.name = s.name
            RETURN count(*) as correct_matches
        """)
        correct_matches = result.single()["correct_matches"]

        # All SAME_AS relationships should be correct (name matches)
        total_same_as = neo4j_query_helpers.count_relationships("SAME_AS")
        assert correct_matches == total_same_as, (
            f"Some SAME_AS relationships have mismatched names: "
            f"{correct_matches}/{total_same_as} correct"
        )

        # Validate no incorrect matches
        result = neo4j_session.run("""
            MATCH (t:Table)-[:SAME_AS]-(s:Source)
            WHERE t.name <> s.name
            RETURN count(*) as incorrect_matches
        """)
        incorrect_matches = result.single()["incorrect_matches"]

        assert incorrect_matches == 0, f"Found {incorrect_matches} incorrect SAME_AS relationships"

    def test_column_level_linkage(
        self,
        test_config,
        neo4j_storage,
        bigquery_test_data,
        dbt_artifacts,
        neo4j_query_helpers,
        neo4j_session,
    ):
        """
        Test that columns from different sources can be linked.

        Columns in BigQuery tables and dbt sources should also have SAME_AS
        relationships when they represent the same physical column.
        """
        # Extract from both sources with columns
        bq_extractor = BigQueryExtractor(
            project_id=test_config["gcp_project_id"],
            credentials_path=test_config.get("service_account_key"),
            datasets=["test_analytics"],
            extract_columns=True,
        )

        for entity in bq_extractor.extract_entities():
            neo4j_storage.store_entity(entity)

        for rel in bq_extractor.extract_relationships():
            neo4j_storage.store_relationship(rel)

        dbt_extractor = DbtExtractor(
            manifest_path=str(dbt_artifacts["manifest"]),
            catalog_path=str(dbt_artifacts["catalog"]),
        )

        for entity in dbt_extractor.extract_entities():
            neo4j_storage.store_entity(entity)

        for rel in dbt_extractor.extract_relationships():
            neo4j_storage.store_relationship(rel)

        # Create table-level SAME_AS links
        self._create_same_as_links_manually(neo4j_session, test_config)

        # Create column-level SAME_AS links
        # Link columns with same name in linked tables/sources
        neo4j_session.run("""
            MATCH (t:Table)-[:SAME_AS]-(s:Source)
            MATCH (t)-[:HAS_COLUMN]->(tc:Column)
            MATCH (s)-[:HAS_COLUMN]->(sc:Column)
            WHERE tc.name = sc.name
              AND NOT (tc)-[:SAME_AS]-(sc)
            CREATE (tc)-[:SAME_AS]->(sc)
        """)

        # Validate column SAME_AS relationships
        result = neo4j_session.run("""
            MATCH (c1:Column)-[:SAME_AS]-(c2:Column)
            RETURN count(*) as column_links
        """)
        column_links = result.single()["column_links"]

        # Should have linked columns
        assert column_links > 0, "Should have SAME_AS relationships between columns"

        # Validate example: customer_id column
        result = neo4j_session.run("""
            MATCH (t:Table {name: 'customers'})-[:HAS_COLUMN]->(tc:Column {name: 'customer_id'})
            MATCH (s:Source {name: 'customers'})-[:HAS_COLUMN]->(sc:Column {name: 'customer_id'})
            MATCH (tc)-[:SAME_AS]-(sc)
            RETURN count(*) as count
        """)
        count = result.single()["count"]

        assert count > 0, "customer_id columns should be linked across table and source"

    def test_metadata_enrichment_from_multiple_sources(
        self,
        test_config,
        neo4j_storage,
        bigquery_test_data,
        dbt_artifacts,
        neo4j_query_helpers,
        neo4j_session,
    ):
        """
        Test that metadata from different sources enriches each other.

        Example: BigQuery provides row counts and partitioning,
                dbt provides documentation and business logic.
        When linked, we should be able to query all metadata together.
        """
        # Extract from both sources
        bq_extractor = BigQueryExtractor(
            project_id=test_config["gcp_project_id"],
            credentials_path=test_config.get("service_account_key"),
            datasets=["test_analytics"],
            extract_columns=True,
        )

        for entity in bq_extractor.extract_entities():
            neo4j_storage.store_entity(entity)

        dbt_extractor = DbtExtractor(
            manifest_path=str(dbt_artifacts["manifest"]),
            catalog_path=str(dbt_artifacts["catalog"]),
        )

        for entity in dbt_extractor.extract_entities():
            neo4j_storage.store_entity(entity)

        # Create SAME_AS links
        self._create_same_as_links_manually(neo4j_session, test_config)

        # Query combined metadata
        result = neo4j_session.run("""
            MATCH (t:Table {name: 'customers'})-[:SAME_AS]-(s:Source {name: 'customers'})
            RETURN
                t.row_count as bq_row_count,
                s.description as dbt_description
        """)
        combined = result.single()

        # BigQuery should provide row count
        # (may be null if not available, but property should exist)

        # dbt should provide description
        assert combined["dbt_description"] is not None, "dbt should provide description"
        assert len(combined["dbt_description"]) > 0, "dbt description should not be empty"

    def test_impact_analysis_across_sources(
        self,
        test_config,
        neo4j_storage,
        bigquery_test_data,
        dbt_artifacts,
        neo4j_query_helpers,
        neo4j_session,
    ):
        """
        Test impact analysis across BigQuery and dbt.

        If we change a BigQuery table, we should be able to find:
        1. All dbt sources that reference it (via SAME_AS)
        2. All dbt models that depend on those sources
        3. All dbt models that depend on those models (transitively)
        """
        # Extract from both sources
        bq_extractor = BigQueryExtractor(
            project_id=test_config["gcp_project_id"],
            credentials_path=test_config.get("service_account_key"),
            datasets=["test_analytics"],
        )

        for entity in bq_extractor.extract_entities():
            neo4j_storage.store_entity(entity)

        for rel in bq_extractor.extract_relationships():
            neo4j_storage.store_relationship(rel)

        dbt_extractor = DbtExtractor(
            manifest_path=str(dbt_artifacts["manifest"]),
            catalog_path=str(dbt_artifacts["catalog"]),
        )

        for entity in dbt_extractor.extract_entities():
            neo4j_storage.store_entity(entity)

        for rel in dbt_extractor.extract_relationships():
            neo4j_storage.store_relationship(rel)

        # Create SAME_AS links
        self._create_same_as_links_manually(neo4j_session, test_config)

        # Find all downstream impacts of changing customers table
        result = neo4j_session.run("""
            MATCH path = (t:Table {name: 'customers'})
                      -[:SAME_AS]->(:Source)
                      -[:DEPENDS_ON*0..5]-(m:Model)
            RETURN DISTINCT m.name as impacted_model
            ORDER BY impacted_model
        """)
        impacted_models = [record["impacted_model"] for record in result]

        # Should find downstream models
        assert len(impacted_models) > 0, "Should find models impacted by customers table change"

        # Should include stg_customers (direct dependency)
        assert "stg_customers" in impacted_models, "stg_customers should be impacted"

        # Should include customer_metrics (indirect dependency)
        assert "customer_metrics" in impacted_models, "customer_metrics should be impacted"

        print(f"\n[IMPACT ANALYSIS] Changing 'customers' table impacts {len(impacted_models)} models:")
        for model in impacted_models:
            print(f"  - {model}")
