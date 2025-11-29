"""
BigQuery Extraction Data Quality Tests.

These tests validate that the BigQueryExtractor correctly extracts:
- Datasets, tables, views, columns
- Column metadata (types, modes, descriptions)
- Table metadata (descriptions, partitioning, clustering)
- PII detection
- Relationships (CONTAINS, HAS_COLUMN, DERIVED_FROM)
"""

import pytest
from knowledge_extraction.plugins.bigquery_extractor import BigQueryExtractor, BigQueryExtractorConfig


@pytest.mark.e2e
@pytest.mark.requires_neo4j
@pytest.mark.requires_gcp
class TestBigQueryExtraction:
    """Test BigQuery extractor data quality."""

    def test_dataset_extraction(
        self,
        test_config,
        neo4j_storage,
        bigquery_test_data,
        neo4j_query_helpers,
        neo4j_session,
    ):
        """Test that datasets are correctly extracted with metadata."""
        # Extract
        extractor = BigQueryExtractor(
            project_id=test_config["gcp_project_id"],
            credentials_path=test_config.get("service_account_key"),
            datasets=["test_analytics", "test_raw"],
        )

        entities = list(extractor.extract_entities())
        for entity in entities:
            neo4j_storage.store_entity(entity)

        # Validate dataset count
        dataset_count = neo4j_query_helpers.count_nodes("Dataset")
        assert dataset_count == 2, f"Expected 2 datasets, got {dataset_count}"

        # Validate dataset names
        result = neo4j_session.run(
            "MATCH (d:Dataset) RETURN d.name as name ORDER BY name"
        )
        dataset_names = [record["name"] for record in result]

        assert "test_analytics" in dataset_names, "Missing test_analytics dataset"
        assert "test_raw" in dataset_names, "Missing test_raw dataset"

        # Validate dataset has required properties
        result = neo4j_session.run("""
            MATCH (d:Dataset {name: 'test_analytics'})
            RETURN d
        """)
        dataset = result.single()["d"]

        assert dataset["project_id"] == test_config["gcp_project_id"]
        # Description should be set (from TestDataManager)
        # Location should be present

    def test_table_extraction(
        self,
        test_config,
        neo4j_storage,
        bigquery_test_data,
        neo4j_query_helpers,
        neo4j_session,
    ):
        """Test that tables are correctly extracted with metadata."""
        # Extract
        extractor = BigQueryExtractor(
            project_id=test_config["gcp_project_id"],
            credentials_path=test_config.get("service_account_key"),
            datasets=["test_analytics", "test_raw"],
            extract_columns=True,
        )

        entities = list(extractor.extract_entities())
        for entity in entities:
            neo4j_storage.store_entity(entity)

        relationships = list(extractor.extract_relationships())
        for rel in relationships:
            neo4j_storage.store_relationship(rel)

        # Validate table count
        table_count = neo4j_query_helpers.count_nodes("Table")
        assert table_count == 5, f"Expected 5 tables, got {table_count}"

        # Validate table names in test_analytics
        result = neo4j_session.run("""
            MATCH (d:Dataset {name: 'test_analytics'})-[:CONTAINS]->(t:Table)
            RETURN t.name as name
            ORDER BY name
        """)
        table_names = [record["name"] for record in result]

        expected_tables = ["customers", "orders", "products"]
        for table_name in expected_tables:
            assert table_name in table_names, f"Missing table: {table_name}"

        # Validate table metadata
        result = neo4j_session.run("""
            MATCH (t:Table {name: 'customers'})
            RETURN t
        """)
        customers_table = result.single()["t"]

        assert "description" in customers_table, "Table should have description"
        # Row count should be present if available

    def test_view_extraction(
        self,
        test_config,
        neo4j_storage,
        bigquery_test_data,
        neo4j_query_helpers,
        neo4j_session,
    ):
        """Test that views are correctly extracted and linked to source tables."""
        # Extract
        extractor = BigQueryExtractor(
            project_id=test_config["gcp_project_id"],
            credentials_path=test_config.get("service_account_key"),
            datasets=["test_analytics"],
            extract_columns=True,
        )

        entities = list(extractor.extract_entities())
        for entity in entities:
            neo4j_storage.store_entity(entity)

        relationships = list(extractor.extract_relationships())
        for rel in relationships:
            neo4j_storage.store_relationship(rel)

        # Validate view count
        view_count = neo4j_query_helpers.count_nodes("View")
        assert view_count == 1, f"Expected 1 view, got {view_count}"

        # Validate view name
        result = neo4j_session.run("""
            MATCH (v:View)
            RETURN v.name as name
        """)
        view = result.single()
        assert view["name"] == "customer_orders", "Expected customer_orders view"

        # Validate view lineage (DERIVED_FROM relationships)
        # customer_orders view uses customers, orders, products tables
        result = neo4j_session.run("""
            MATCH (v:View {name: 'customer_orders'})-[:DERIVED_FROM]->(t:Table)
            RETURN t.name as name
            ORDER BY name
        """)
        source_tables = [record["name"] for record in result]

        # Should have lineage to source tables
        assert len(source_tables) >= 1, "View should have DERIVED_FROM relationships"

    def test_column_extraction(
        self,
        test_config,
        neo4j_storage,
        bigquery_test_data,
        neo4j_query_helpers,
        neo4j_session,
    ):
        """Test that columns are correctly extracted with types and modes."""
        # Extract
        extractor = BigQueryExtractor(
            project_id=test_config["gcp_project_id"],
            credentials_path=test_config.get("service_account_key"),
            datasets=["test_analytics"],
            extract_columns=True,
        )

        entities = list(extractor.extract_entities())
        for entity in entities:
            neo4j_storage.store_entity(entity)

        relationships = list(extractor.extract_relationships())
        for rel in relationships:
            neo4j_storage.store_relationship(rel)

        # Validate column count
        column_count = neo4j_query_helpers.count_nodes("Column")
        assert column_count >= 20, f"Expected >=20 columns, got {column_count}"

        # Validate columns for customers table
        result = neo4j_session.run("""
            MATCH (t:Table {name: 'customers'})-[:HAS_COLUMN]->(c:Column)
            RETURN c.name as name, c.data_type as type, c.mode as mode
            ORDER BY c.ordinal_position
        """)
        columns = [dict(record) for record in result]

        # Should have 7 columns as defined in TestDataManager
        assert len(columns) == 7, f"Expected 7 columns in customers, got {len(columns)}"

        # Validate specific columns
        column_names = [c["name"] for c in columns]
        expected_cols = ["customer_id", "customer_name", "email", "signup_date",
                        "country", "total_orders", "lifetime_value"]

        for col_name in expected_cols:
            assert col_name in column_names, f"Missing column: {col_name}"

        # Validate data types are present
        for col in columns:
            assert col["type"] is not None, f"Column {col['name']} missing data_type"

        # Validate customer_id is REQUIRED
        customer_id_col = next(c for c in columns if c["name"] == "customer_id")
        assert customer_id_col["mode"] == "REQUIRED", "customer_id should be REQUIRED"

    def test_partitioning_clustering_metadata(
        self,
        test_config,
        neo4j_storage,
        bigquery_test_data,
        neo4j_query_helpers,
        neo4j_session,
    ):
        """Test that partitioning and clustering metadata is extracted."""
        # Extract with partitioning/clustering enabled
        extractor = BigQueryExtractor(
            project_id=test_config["gcp_project_id"],
            credentials_path=test_config.get("service_account_key"),
            datasets=["test_raw"],
            extract_partitioning=True,
            extract_clustering=True,
        )

        entities = list(extractor.extract_entities())
        for entity in entities:
            neo4j_storage.store_entity(entity)

        # Validate events table has partitioning metadata
        result = neo4j_session.run("""
            MATCH (t:Table {name: 'events'})
            RETURN t.partitioning_type as part_type,
                   t.partitioning_field as part_field,
                   t.clustering_fields as cluster_fields
        """)
        events_table = result.single()

        # events table is partitioned by event_timestamp (DAY)
        assert events_table["part_type"] == "DAY", "events should be DAY partitioned"
        assert events_table["part_field"] == "event_timestamp", "Should partition by event_timestamp"

        # events table is clustered by user_id, event_type
        cluster_fields = events_table["cluster_fields"]
        assert cluster_fields is not None, "Should have clustering fields"
        assert "user_id" in cluster_fields, "Should cluster by user_id"
        assert "event_type" in cluster_fields, "Should cluster by event_type"

    def test_pii_detection(
        self,
        test_config,
        neo4j_storage,
        bigquery_test_data,
        neo4j_query_helpers,
        neo4j_session,
    ):
        """Test that PII columns are correctly detected."""
        # Extract with PII detection enabled
        extractor = BigQueryExtractor(
            project_id=test_config["gcp_project_id"],
            credentials_path=test_config.get("service_account_key"),
            datasets=["test_analytics"],
            extract_columns=True,
            detect_pii=True,
        )

        entities = list(extractor.extract_entities())
        for entity in entities:
            neo4j_storage.store_entity(entity)

        # Validate email column is marked as PII
        result = neo4j_session.run("""
            MATCH (c:Column {name: 'email'})
            RETURN c.is_pii as is_pii, c.pii_type as pii_type
        """)
        email_column = result.single()

        # Email should be detected as PII
        assert email_column["is_pii"] is True, "Email column should be marked as PII"
        assert email_column["pii_type"] == "email", "PII type should be 'email'"

    def test_relationship_contains(
        self,
        test_config,
        neo4j_storage,
        bigquery_test_data,
        neo4j_query_helpers,
        neo4j_session,
    ):
        """Test CONTAINS relationships (Dataset -> Table)."""
        # Extract
        extractor = BigQueryExtractor(
            project_id=test_config["gcp_project_id"],
            credentials_path=test_config.get("service_account_key"),
            datasets=["test_analytics", "test_raw"],
        )

        entities = list(extractor.extract_entities())
        for entity in entities:
            neo4j_storage.store_entity(entity)

        relationships = list(extractor.extract_relationships())
        for rel in relationships:
            neo4j_storage.store_relationship(rel)

        # Validate CONTAINS count
        contains_count = neo4j_query_helpers.count_relationships("CONTAINS")
        assert contains_count >= 6, f"Expected >=6 CONTAINS relationships, got {contains_count}"

        # Validate all tables are contained in datasets
        result = neo4j_session.run("""
            MATCH (t:Table)
            WHERE NOT (t)<-[:CONTAINS]-(:Dataset)
            RETURN count(t) as orphan_count
        """)
        orphan_count = result.single()["orphan_count"]
        assert orphan_count == 0, f"Found {orphan_count} tables not contained in datasets"

    def test_relationship_has_column(
        self,
        test_config,
        neo4j_storage,
        bigquery_test_data,
        neo4j_query_helpers,
        neo4j_session,
    ):
        """Test HAS_COLUMN relationships (Table -> Column)."""
        # Extract
        extractor = BigQueryExtractor(
            project_id=test_config["gcp_project_id"],
            credentials_path=test_config.get("service_account_key"),
            datasets=["test_analytics"],
            extract_columns=True,
        )

        entities = list(extractor.extract_entities())
        for entity in entities:
            neo4j_storage.store_entity(entity)

        relationships = list(extractor.extract_relationships())
        for rel in relationships:
            neo4j_storage.store_relationship(rel)

        # Validate HAS_COLUMN count
        has_column_count = neo4j_query_helpers.count_relationships("HAS_COLUMN")
        assert has_column_count >= 20, f"Expected >=20 HAS_COLUMN relationships, got {has_column_count}"

        # Validate all columns belong to a table
        result = neo4j_session.run("""
            MATCH (c:Column)
            WHERE NOT (c)<-[:HAS_COLUMN]-(:Table)
            RETURN count(c) as orphan_count
        """)
        orphan_count = result.single()["orphan_count"]
        assert orphan_count == 0, f"Found {orphan_count} columns not linked to tables"

        # Validate ordinal positions
        result = neo4j_session.run("""
            MATCH (t:Table {name: 'customers'})-[r:HAS_COLUMN]->(c:Column)
            RETURN r.ordinal_position as pos
            ORDER BY pos
        """)
        positions = [record["pos"] for record in result]

        # Positions should start at 1 and increment
        assert positions == list(range(1, len(positions) + 1)), "Ordinal positions should be sequential"

    def test_dataset_filtering(
        self,
        test_config,
        neo4j_storage,
        bigquery_test_data,
        neo4j_query_helpers,
    ):
        """Test that dataset filtering works correctly."""
        # Extract only test_analytics
        extractor = BigQueryExtractor(
            project_id=test_config["gcp_project_id"],
            credentials_path=test_config.get("service_account_key"),
            datasets=["test_analytics"],  # Only one dataset
        )

        entities = list(extractor.extract_entities())
        for entity in entities:
            neo4j_storage.store_entity(entity)

        # Should only have 1 dataset
        dataset_count = neo4j_query_helpers.count_nodes("Dataset")
        assert dataset_count == 1, f"Expected 1 dataset when filtering, got {dataset_count}"

        # Should only have tables from test_analytics (3 tables + 1 view)
        table_count = neo4j_query_helpers.count_nodes("Table")
        view_count = neo4j_query_helpers.count_nodes("View")
        total_tables = table_count + view_count

        assert total_tables == 4, f"Expected 4 tables/views from test_analytics, got {total_tables}"

    def test_error_handling_invalid_dataset(
        self,
        test_config,
        neo4j_storage,
    ):
        """Test that invalid dataset names are handled gracefully."""
        # Try to extract from non-existent dataset
        extractor = BigQueryExtractor(
            project_id=test_config["gcp_project_id"],
            credentials_path=test_config.get("service_account_key"),
            datasets=["non_existent_dataset"],
        )

        # Should not crash, but return empty or error gracefully
        try:
            entities = list(extractor.extract_entities())
            # If it doesn't error, should return 0 entities
            assert len(entities) == 0, "Non-existent dataset should return 0 entities"
        except Exception as e:
            # If it errors, should be a clear error message
            assert "not found" in str(e).lower() or "does not exist" in str(e).lower()
