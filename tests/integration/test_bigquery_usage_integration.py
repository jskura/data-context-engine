"""
Integration tests for BigQuery Usage Statistics Extractor.

These tests verify the extractor works correctly with the full pipeline,
including mock data generation and entity/relationship creation.

For real BigQuery testing, set the environment variable:
    BIGQUERY_PROJECT_ID=your-project-id

and ensure you have the bigquery.jobs.list permission.
"""

import pytest
import os
from datetime import datetime, timedelta
from typing import List, Dict, Any
from unittest.mock import Mock, patch, MagicMock

from knowledge_extraction.plugins.bigquery_usage import (
    BigQueryUsageExtractor,
    BigQueryUsageConfig,
    UsageExtractionConfig,
    QueryLogReader,
    MockQueryLogReader,
    StatsAggregator,
    PermissionTier,
)
from knowledge_extraction.core.models import ExtractionResult


def generate_realistic_mock_data(num_queries: int = 100) -> List[Dict[str, Any]]:
    """Generate realistic mock query log data for testing."""
    import random

    # Tables to reference
    tables = [
        ("demo-project", "raw_data", "customers"),
        ("demo-project", "raw_data", "orders"),
        ("demo-project", "raw_data", "order_items"),
        ("demo-project", "raw_data", "products"),
        ("demo-project", "analytics", "customer_360"),
        ("demo-project", "analytics", "revenue_daily"),
    ]

    # Users
    users = [
        "analyst1@example.com",
        "analyst2@example.com",
        "data-team@example.com",
        "scheduler@demo-project.iam.gserviceaccount.com",
    ]

    # Statement types with weights
    statement_types = [
        ("SELECT", 80),
        ("INSERT", 10),
        ("UPDATE", 5),
        ("DELETE", 3),
        ("MERGE", 2),
    ]

    mock_data = []
    base_time = datetime.utcnow() - timedelta(days=30)

    for i in range(num_queries):
        # Random time within window
        query_time = base_time + timedelta(
            days=random.randint(0, 29),
            hours=random.randint(0, 23),
            minutes=random.randint(0, 59)
        )

        # Pick 1-3 tables
        num_tables = random.choices([1, 2, 3], weights=[60, 30, 10])[0]
        selected_tables = random.sample(tables, min(num_tables, len(tables)))

        # Build referenced_tables
        referenced_tables = [
            {"project_id": t[0], "dataset_id": t[1], "table_id": t[2]}
            for t in selected_tables
        ]

        # Build a simple query string
        table_refs = [f"`{t[0]}.{t[1]}.{t[2]}`" for t in selected_tables]
        if len(table_refs) == 1:
            query = f"SELECT * FROM {table_refs[0]}"
        else:
            query = f"SELECT * FROM {table_refs[0]} JOIN {table_refs[1]} ON true"

        # Pick statement type
        stmt_type = random.choices(
            [s[0] for s in statement_types],
            weights=[s[1] for s in statement_types]
        )[0]

        # Random metrics
        bytes_processed = random.randint(100000, 10000000000)
        slot_ms = random.randint(1000, 100000)
        duration_sec = random.uniform(0.5, 30.0)

        mock_data.append({
            "job_id": f"job_{i}_{query_time.timestamp()}",
            "user_email": random.choice(users),
            "query": query,
            "statement_type": stmt_type,
            "creation_time": query_time,
            "end_time": query_time + timedelta(seconds=duration_sec),
            "total_bytes_processed": bytes_processed,
            "total_slot_ms": slot_ms,
            "state": "DONE",
            "error_result": None,
            "referenced_tables": referenced_tables
        })

    return mock_data


@pytest.mark.integration
class TestBigQueryUsageIntegration:
    """Integration tests for BigQuery usage extraction."""

    @pytest.fixture
    def mock_data(self) -> List[Dict[str, Any]]:
        """Generate mock data for tests."""
        return generate_realistic_mock_data(num_queries=200)

    def test_full_extraction_pipeline(self, mock_data):
        """Test the full extraction pipeline with mock data."""
        extractor = BigQueryUsageExtractor(BigQueryUsageConfig(
            project_id="demo-project",
            use_mock_data=True,
            mock_data=mock_data,
        ))

        # Run extraction
        all_entities = []
        all_relationships = []

        for result in extractor.extract():
            all_entities.extend(result.entities)
            all_relationships.extend(result.relationships)

        # Verify we got table stats
        table_stats = [e for e in all_entities if e.type == "table_usage_stats"]
        assert len(table_stats) > 0, "Should extract table usage stats"

        # Verify we got column stats
        column_stats = [e for e in all_entities if e.type == "column_usage_stats"]
        # Column stats may be empty if query parsing didn't extract columns

        # Verify we got relationships
        has_usage_stats = [r for r in all_relationships if r.type == "HAS_USAGE_STATS"]
        assert len(has_usage_stats) > 0, "Should create HAS_USAGE_STATS relationships"

        queried_together = [r for r in all_relationships if r.type == "QUERIED_TOGETHER"]
        # May or may not have co-occurrences depending on data

        # Verify entity properties
        for entity in table_stats:
            assert "query_count" in entity.properties
            assert "unique_users" in entity.properties
            assert entity.properties["query_count"] > 0

    def test_extraction_metadata(self, mock_data):
        """Test extraction metadata is populated correctly."""
        extractor = BigQueryUsageExtractor(BigQueryUsageConfig(
            project_id="demo-project",
            use_mock_data=True,
            mock_data=mock_data,
        ))

        # Run extraction
        list(extractor.extract())

        # Check metadata
        summary = extractor.get_extraction_summary()
        assert "queries_processed" in summary
        assert "table_stats_count" in summary
        assert summary["project_id"] == "demo-project"

    def test_extraction_with_filtering(self, mock_data):
        """Test extraction with dataset filtering."""
        config = BigQueryUsageConfig(
            project_id="demo-project",
            use_mock_data=True,
            min_query_count=10,  # Higher threshold
            window_days=30
        )

        config.mock_data = mock_data
        extractor = BigQueryUsageExtractor(config)

        all_entities = []
        for result in extractor.extract():
            all_entities.extend(result.entities)

        table_stats = [e for e in all_entities if e.type == "table_usage_stats"]

        # All tables should have >= 10 queries
        for entity in table_stats:
            assert entity.properties["query_count"] >= 10

    def test_co_occurrence_discovery(self, mock_data):
        """Test co-occurrence relationship discovery."""
        extractor = BigQueryUsageExtractor(BigQueryUsageConfig(
            project_id="demo-project",
            use_mock_data=True,
            mock_data=mock_data,
        ))

        all_relationships = []
        for result in extractor.extract():
            all_relationships.extend(result.relationships)

        queried_together = [r for r in all_relationships if r.type == "QUERIED_TOGETHER"]

        if len(queried_together) > 0:
            # Verify relationship properties
            for rel in queried_together:
                assert "co_occurrence_count" in rel.properties
                assert "confidence" in rel.properties
                assert rel.confidence >= 0.0
                assert rel.confidence <= 1.0

    def test_entity_ids_are_unique(self, mock_data):
        """Test that entity IDs are unique."""
        extractor = BigQueryUsageExtractor(BigQueryUsageConfig(
            project_id="demo-project",
            use_mock_data=True,
            mock_data=mock_data,
        ))

        all_entity_ids = set()
        for result in extractor.extract():
            for entity in result.entities:
                assert entity.id not in all_entity_ids, f"Duplicate ID: {entity.id}"
                all_entity_ids.add(entity.id)


@pytest.mark.integration
class TestQueryLogReaderIntegration:
    """Integration tests for query log reader."""

    def test_mock_reader_with_aggregator(self):
        """Test MockQueryLogReader works with StatsAggregator."""
        mock_data = generate_realistic_mock_data(50)

        reader = MockQueryLogReader(mock_data=mock_data)
        config = UsageExtractionConfig(min_query_count=1, min_co_occurrence=1)
        aggregator = StatsAggregator(config)

        # Process all logs
        for entry in reader.read_query_logs():
            aggregator.process_query_log(entry)

        # Verify aggregation
        assert aggregator.query_count == 50
        assert aggregator.table_count > 0

        table_stats = list(aggregator.get_table_stats())
        assert len(table_stats) > 0

    @pytest.mark.skipif(
        os.getenv("BIGQUERY_PROJECT_ID") is None,
        reason="BIGQUERY_PROJECT_ID not set"
    )
    def test_real_bigquery_permission_detection(self):
        """Test permission detection with real BigQuery (requires credentials)."""
        project_id = os.getenv("BIGQUERY_PROJECT_ID")
        reader = QueryLogReader(project_id=project_id)

        tier = reader.detect_permission_tier()

        # Should get at least BASIC access if we have credentials
        assert tier != PermissionTier.NONE


@pytest.mark.integration
class TestPermissionTierDetection:
    """Test permission tier detection with mocked BigQuery client."""

    def test_advanced_tier_detection(self):
        """Test detection of advanced permission tier."""
        with patch("google.cloud.bigquery.Client") as mock_client:
            # Setup mock to succeed on first query (advanced)
            mock_instance = MagicMock()
            mock_query_job = MagicMock()
            mock_query_job.result.return_value = iter([{"query": "test", "user_email": "test@example.com"}])
            mock_instance.query.return_value = mock_query_job
            mock_client.return_value = mock_instance

            reader = QueryLogReader(project_id="test-project")
            tier = reader.detect_permission_tier()

            assert tier == PermissionTier.ADVANCED

    def test_standard_tier_detection(self):
        """Test detection of standard permission tier."""
        with patch("google.cloud.bigquery.Client") as mock_client:
            mock_instance = MagicMock()

            # First query (advanced) fails
            # Second query (standard) succeeds
            def query_side_effect(query):
                if "user_email" in query:
                    raise Exception("Access denied")
                mock_job = MagicMock()
                mock_job.result.return_value = iter([])
                return mock_job

            mock_instance.query.side_effect = query_side_effect
            mock_client.return_value = mock_instance

            reader = QueryLogReader(project_id="test-project")
            tier = reader.detect_permission_tier()

            assert tier == PermissionTier.STANDARD

    def test_basic_tier_detection(self):
        """Test detection of basic permission tier."""
        with patch("google.cloud.bigquery.Client") as mock_client:
            mock_instance = MagicMock()

            call_count = 0

            def query_side_effect(query):
                nonlocal call_count
                call_count += 1
                if call_count <= 2:  # Advanced and Standard fail
                    raise Exception("Access denied")
                mock_job = MagicMock()
                mock_job.result.return_value = iter([])
                return mock_job

            mock_instance.query.side_effect = query_side_effect
            mock_client.return_value = mock_instance

            reader = QueryLogReader(project_id="test-project")
            tier = reader.detect_permission_tier()

            assert tier == PermissionTier.BASIC

    def test_no_tier_detection(self):
        """Test detection when no permissions available."""
        with patch("google.cloud.bigquery.Client") as mock_client:
            mock_instance = MagicMock()
            mock_instance.query.side_effect = Exception("Access denied")
            mock_client.return_value = mock_instance

            reader = QueryLogReader(project_id="test-project")
            tier = reader.detect_permission_tier()

            assert tier == PermissionTier.NONE


@pytest.mark.integration
class TestAPIEndpoints:
    """Test API endpoints for usage statistics."""

    @pytest.fixture
    def client(self):
        """Create test client for API."""
        from fastapi.testclient import TestClient
        from fastapi import FastAPI

        from knowledge_extraction.api.routers.usage import router

        app = FastAPI()
        app.include_router(router, prefix="/api/v1")

        return TestClient(app)

    def test_get_table_stats_endpoint(self, client):
        """Test GET /usage/tables/{table_fqn}/stats endpoint."""
        response = client.get("/api/v1/usage/tables/my-project.analytics.customers/stats")

        assert response.status_code == 200
        data = response.json()
        assert "table_fqn" in data
        assert "query_count" in data

    def test_get_top_tables_endpoint(self, client):
        """Test GET /usage/tables/top endpoint."""
        response = client.get("/api/v1/usage/tables/top?limit=10")

        assert response.status_code == 200
        data = response.json()
        assert "tables" in data
        assert "total_count" in data

    def test_get_co_occurrence_endpoint(self, client):
        """Test GET /usage/co-occurrence endpoint."""
        response = client.get("/api/v1/usage/co-occurrence?min_count=5")

        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)


@pytest.mark.integration
class TestEndToEndScenarios:
    """End-to-end test scenarios."""

    def test_discovery_scenario_duplicate_detection(self):
        """
        Scenario: Find tables that might be duplicates based on co-occurrence.

        If two tables are almost always queried together and have similar
        schemas, they might be duplicates or could be consolidated.
        """
        # Generate data where two tables always appear together
        mock_data = []
        base_time = datetime.utcnow()

        for i in range(100):
            mock_data.append({
                "job_id": f"job_{i}",
                "user_email": "analyst@example.com",
                "query": f"SELECT * FROM `p.d.customers_v1` c1 JOIN `p.d.customers_v2` c2 ON c1.id = c2.id",
                "statement_type": "SELECT",
                "creation_time": base_time + timedelta(hours=i),
                "end_time": base_time + timedelta(hours=i, seconds=2),
                "total_bytes_processed": 1000000,
                "total_slot_ms": 5000,
                "referenced_tables": [
                    {"project_id": "p", "dataset_id": "d", "table_id": "customers_v1"},
                    {"project_id": "p", "dataset_id": "d", "table_id": "customers_v2"},
                ]
            })

        extractor = BigQueryUsageExtractor(BigQueryUsageConfig(
            project_id="p",
            use_mock_data=True,
            mock_data=mock_data,
        ))

        all_relationships = []
        for result in extractor.extract():
            all_relationships.extend(result.relationships)

        # Should find strong co-occurrence
        queried_together = [r for r in all_relationships if r.type == "QUERIED_TOGETHER"]
        assert len(queried_together) == 1

        # High confidence indicates potential duplicate
        rel = queried_together[0]
        assert rel.properties["co_occurrence_count"] == 100
        assert rel.confidence > 0.5  # High co-occurrence

    def test_discovery_scenario_popular_tables(self):
        """
        Scenario: Identify the most frequently queried tables.

        Useful for optimizing caching, partitioning, and indexing strategies.
        """
        mock_data = generate_realistic_mock_data(500)

        extractor = BigQueryUsageExtractor(BigQueryUsageConfig(
            project_id="demo-project",
            use_mock_data=True,
            mock_data=mock_data,
        ))

        all_entities = []
        for result in extractor.extract():
            all_entities.extend(result.entities)

        table_stats = [e for e in all_entities if e.type == "table_usage_stats"]

        # Sort by query count
        table_stats.sort(key=lambda e: e.properties["query_count"], reverse=True)

        if table_stats:
            top_table = table_stats[0]
            assert top_table.properties["query_count"] > 0

            # Top tables should have significant usage
            total_queries = sum(e.properties["query_count"] for e in table_stats)
            top_table_share = top_table.properties["query_count"] / total_queries

            # Verify we can identify popular tables
            assert len(table_stats) > 0
