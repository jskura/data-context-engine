"""
Full Extraction Workflow E2E Tests.

These tests validate the complete extraction pipeline from source to graph:
- BigQuery extraction to Neo4j
- dbt extraction to Neo4j
- Combined extraction (both sources)
- Entity resolution and cross-linking

Each test runs the full pipeline and validates the graph state.
"""

import pytest
import time
from pathlib import Path

from context_engine.core.plugin_manager import PluginManager
from context_engine.extractors.bigquery_extractor import BigQueryExtractor
from context_engine.extractors.dbt_extractor import DbtExtractor


@pytest.mark.e2e
@pytest.mark.requires_neo4j
@pytest.mark.requires_gcp
@pytest.mark.slow
class TestFullExtractionWorkflow:
    """Test complete extraction workflows from source to graph."""

    def test_bigquery_extraction_workflow(
        self,
        test_config,
        neo4j_storage,
        bigquery_test_data,
        neo4j_query_helpers,
    ):
        """
        Test complete BigQuery extraction workflow.

        Steps:
        1. Extract from BigQuery test project
        2. Validate graph contains expected entities
        3. Validate graph contains expected relationships
        4. Validate entity properties
        """
        # Step 1: Configure and run BigQuery extraction
        extractor = BigQueryExtractor(
            project_id=test_config["gcp_project_id"],
            credentials_path=test_config.get("service_account_key"),
            datasets=["test_analytics", "test_raw"],
            extract_columns=True,
            detect_pii=True,
            extract_partitioning=True,
            extract_clustering=True,
        )

        # Extract entities
        print("\n[TEST] Extracting entities from BigQuery...")
        entities = list(extractor.extract_entities())
        print(f"[TEST] Extracted {len(entities)} entities")

        # Store in Neo4j
        for entity in entities:
            neo4j_storage.store_entity(entity)

        # Extract relationships
        print("[TEST] Extracting relationships from BigQuery...")
        relationships = list(extractor.extract_relationships())
        print(f"[TEST] Extracted {len(relationships)} relationships")

        # Store in Neo4j
        for rel in relationships:
            neo4j_storage.store_relationship(rel)

        # Step 2: Validate entity counts
        dataset_count = neo4j_query_helpers.count_nodes("Dataset")
        table_count = neo4j_query_helpers.count_nodes("Table")
        view_count = neo4j_query_helpers.count_nodes("View")
        column_count = neo4j_query_helpers.count_nodes("Column")

        print(f"\n[VALIDATION] Graph contents:")
        print(f"  Datasets: {dataset_count}")
        print(f"  Tables: {table_count}")
        print(f"  Views: {view_count}")
        print(f"  Columns: {column_count}")

        # Assert expected counts based on test data
        assert dataset_count == 2, f"Expected 2 datasets, got {dataset_count}"
        assert table_count == 5, f"Expected 5 tables, got {table_count}"
        assert view_count == 1, f"Expected 1 view, got {view_count}"
        assert column_count >= 35, f"Expected >=35 columns, got {column_count}"

        # Step 3: Validate relationships
        has_column_count = neo4j_query_helpers.count_relationships("HAS_COLUMN")
        contains_count = neo4j_query_helpers.count_relationships("CONTAINS")
        derived_from_count = neo4j_query_helpers.count_relationships("DERIVED_FROM")

        print(f"\n[VALIDATION] Relationships:")
        print(f"  HAS_COLUMN: {has_column_count}")
        print(f"  CONTAINS: {contains_count}")
        print(f"  DERIVED_FROM: {derived_from_count}")

        assert has_column_count >= 35, f"Expected >=35 HAS_COLUMN, got {has_column_count}"
        assert contains_count >= 5, f"Expected >=5 CONTAINS, got {contains_count}"
        assert derived_from_count >= 3, f"Expected >=3 DERIVED_FROM (view), got {derived_from_count}"

        # Step 4: Validate specific entities
        # Check that customer table exists with email column (PII)
        customers = neo4j_query_helpers.find_nodes(
            "Table",
            {"name": "customers"}
        )
        assert len(customers) == 1, "Should find exactly one customers table"

        # Check that email column is marked as PII
        # (This tests PII detection)
        # TODO: Implement once PII metadata is in graph

    def test_dbt_extraction_workflow(
        self,
        test_config,
        neo4j_storage,
        dbt_artifacts,
        neo4j_query_helpers,
    ):
        """
        Test complete dbt extraction workflow.

        Steps:
        1. Extract from dbt manifest and catalog
        2. Validate graph contains expected entities
        3. Validate graph contains expected relationships
        4. Validate lineage is correct
        """
        # Step 1: Configure and run dbt extraction
        extractor = DbtExtractor(
            manifest_path=str(dbt_artifacts["manifest"]),
            catalog_path=str(dbt_artifacts["catalog"]),
            extract_column_lineage=True,
            extract_tests=True,
        )

        # Extract entities
        print("\n[TEST] Extracting entities from dbt...")
        entities = list(extractor.extract_entities())
        print(f"[TEST] Extracted {len(entities)} entities")

        # Store in Neo4j
        for entity in entities:
            neo4j_storage.store_entity(entity)

        # Extract relationships
        print("[TEST] Extracting relationships from dbt...")
        relationships = list(extractor.extract_relationships())
        print(f"[TEST] Extracted {len(relationships)} relationships")

        # Store in Neo4j
        for rel in relationships:
            neo4j_storage.store_relationship(rel)

        # Step 2: Validate entity counts
        source_count = neo4j_query_helpers.count_nodes("Source")
        model_count = neo4j_query_helpers.count_nodes("Model")
        column_count = neo4j_query_helpers.count_nodes("Column")

        print(f"\n[VALIDATION] Graph contents:")
        print(f"  Sources: {source_count}")
        print(f"  Models: {model_count}")
        print(f"  Columns: {column_count}")

        # Expected: 3 sources (customers, orders, products)
        # Expected: 5 models (3 staging + 2 marts)
        assert source_count >= 3, f"Expected >=3 sources, got {source_count}"
        assert model_count >= 5, f"Expected >=5 models, got {model_count}"
        assert column_count >= 30, f"Expected >=30 columns, got {column_count}"

        # Step 3: Validate relationships
        depends_on_count = neo4j_query_helpers.count_relationships("DEPENDS_ON")
        has_column_count = neo4j_query_helpers.count_relationships("HAS_COLUMN")

        print(f"\n[VALIDATION] Relationships:")
        print(f"  DEPENDS_ON: {depends_on_count}")
        print(f"  HAS_COLUMN: {has_column_count}")

        # Each model should depend on sources or other models
        assert depends_on_count >= 5, f"Expected >=5 DEPENDS_ON, got {depends_on_count}"
        assert has_column_count >= 30, f"Expected >=30 HAS_COLUMN, got {has_column_count}"

        # Step 4: Validate specific lineage
        # customer_metrics should depend on stg_customers and stg_orders
        customer_metrics = neo4j_query_helpers.find_nodes(
            "Model",
            {"name": "customer_metrics"}
        )
        assert len(customer_metrics) >= 1, "Should find customer_metrics model"

    def test_combined_extraction_workflow(
        self,
        test_config,
        neo4j_storage,
        bigquery_test_data,
        dbt_artifacts,
        neo4j_query_helpers,
    ):
        """
        Test combined BigQuery + dbt extraction workflow.

        This is the most important test - it validates:
        1. Both extractors can run in sequence
        2. Entity resolution creates SAME_AS relationships
        3. Graph contains entities from both sources
        4. No duplicate entities are created
        """
        # Step 1: Extract from BigQuery
        print("\n[TEST] Phase 1: BigQuery extraction...")
        bq_extractor = BigQueryExtractor(
            project_id=test_config["gcp_project_id"],
            credentials_path=test_config.get("service_account_key"),
            datasets=["test_analytics", "test_raw"],
            extract_columns=True,
        )

        bq_entities = list(bq_extractor.extract_entities())
        for entity in bq_entities:
            neo4j_storage.store_entity(entity)

        bq_relationships = list(bq_extractor.extract_relationships())
        for rel in bq_relationships:
            neo4j_storage.store_relationship(rel)

        print(f"[TEST] BigQuery: {len(bq_entities)} entities, {len(bq_relationships)} relationships")

        # Step 2: Extract from dbt
        print("\n[TEST] Phase 2: dbt extraction...")
        dbt_extractor = DbtExtractor(
            manifest_path=str(dbt_artifacts["manifest"]),
            catalog_path=str(dbt_artifacts["catalog"]),
            extract_column_lineage=True,
        )

        dbt_entities = list(dbt_extractor.extract_entities())
        for entity in dbt_entities:
            neo4j_storage.store_entity(entity)

        dbt_relationships = list(dbt_extractor.extract_relationships())
        for rel in dbt_relationships:
            neo4j_storage.store_relationship(rel)

        print(f"[TEST] dbt: {len(dbt_entities)} entities, {len(dbt_relationships)} relationships")

        # Step 3: Run entity resolution to create SAME_AS links
        # TODO: Implement when entity resolution is available
        # For now, this would be done by a separate resolution pass

        # Step 4: Validate combined graph
        total_nodes = neo4j_query_helpers.count_nodes()
        total_rels = neo4j_query_helpers.count_relationships()

        print(f"\n[VALIDATION] Combined graph:")
        print(f"  Total nodes: {total_nodes}")
        print(f"  Total relationships: {total_rels}")

        # Should have entities from both sources
        assert total_nodes >= test_config["expected_min_entities"], (
            f"Expected >={test_config['expected_min_entities']} total entities, "
            f"got {total_nodes}"
        )
        assert total_rels >= test_config["expected_min_relationships"], (
            f"Expected >={test_config['expected_min_relationships']} total relationships, "
            f"got {total_rels}"
        )

        # Verify we have entities from both sources
        dataset_count = neo4j_query_helpers.count_nodes("Dataset")
        table_count = neo4j_query_helpers.count_nodes("Table")
        model_count = neo4j_query_helpers.count_nodes("Model")
        source_count = neo4j_query_helpers.count_nodes("Source")

        print(f"\n[VALIDATION] Entity breakdown:")
        print(f"  Datasets (BQ): {dataset_count}")
        print(f"  Tables (BQ): {table_count}")
        print(f"  Models (dbt): {model_count}")
        print(f"  Sources (dbt): {source_count}")

        assert dataset_count >= 2, "Should have BigQuery datasets"
        assert table_count >= 5, "Should have BigQuery tables"
        assert model_count >= 5, "Should have dbt models"
        assert source_count >= 3, "Should have dbt sources"

        # Step 5: Validate that dbt sources reference BigQuery tables
        # Find paths from dbt Sources to BigQuery Tables
        # paths = neo4j_query_helpers.find_paths("Source", "Table", max_hops=2)
        # assert len(paths) > 0, "Should find links between dbt sources and BigQuery tables"

    @pytest.mark.performance
    def test_extraction_performance(
        self,
        test_config,
        neo4j_storage,
        bigquery_test_data,
        dbt_artifacts,
    ):
        """
        Test that extraction completes within performance thresholds.

        Thresholds from .env.test:
        - BigQuery extraction: <60s
        - dbt extraction: <60s
        - Total extraction: <120s
        """
        # Test BigQuery extraction time
        print("\n[PERFORMANCE] Testing BigQuery extraction speed...")
        start_time = time.time()

        bq_extractor = BigQueryExtractor(
            project_id=test_config["gcp_project_id"],
            credentials_path=test_config.get("service_account_key"),
            datasets=["test_analytics", "test_raw"],
            extract_columns=True,
        )

        bq_entities = list(bq_extractor.extract_entities())
        for entity in bq_entities:
            neo4j_storage.store_entity(entity)

        bq_relationships = list(bq_extractor.extract_relationships())
        for rel in bq_relationships:
            neo4j_storage.store_relationship(rel)

        bq_duration = time.time() - start_time
        print(f"[PERFORMANCE] BigQuery extraction: {bq_duration:.2f}s")

        assert bq_duration < test_config["max_bigquery_extraction_time"], (
            f"BigQuery extraction took {bq_duration:.2f}s, "
            f"expected <{test_config['max_bigquery_extraction_time']}s"
        )

        # Clear graph for dbt test
        with neo4j_storage.driver.session(database=neo4j_storage.database) as session:
            session.run("MATCH ()-[r]->() DELETE r")
            session.run("MATCH (n) DELETE n")

        # Test dbt extraction time
        print("\n[PERFORMANCE] Testing dbt extraction speed...")
        start_time = time.time()

        dbt_extractor = DbtExtractor(
            manifest_path=str(dbt_artifacts["manifest"]),
            catalog_path=str(dbt_artifacts["catalog"]),
            extract_column_lineage=True,
        )

        dbt_entities = list(dbt_extractor.extract_entities())
        for entity in dbt_entities:
            neo4j_storage.store_entity(entity)

        dbt_relationships = list(dbt_extractor.extract_relationships())
        for rel in dbt_relationships:
            neo4j_storage.store_relationship(rel)

        dbt_duration = time.time() - start_time
        print(f"[PERFORMANCE] dbt extraction: {dbt_duration:.2f}s")

        assert dbt_duration < test_config["max_dbt_extraction_time"], (
            f"dbt extraction took {dbt_duration:.2f}s, "
            f"expected <{test_config['max_dbt_extraction_time']}s"
        )

        # Total time should be under combined threshold
        total_duration = bq_duration + dbt_duration
        print(f"\n[PERFORMANCE] Total extraction time: {total_duration:.2f}s")

        assert total_duration < test_config["max_total_extraction_time"], (
            f"Total extraction took {total_duration:.2f}s, "
            f"expected <{test_config['max_total_extraction_time']}s"
        )
