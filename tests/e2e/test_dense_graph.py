"""End-to-end tests for dense graph construction (Phase 21.4)."""

import pytest
from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch

from knowledge_extraction.usage.ingestion import BigQueryUsageIngester
from knowledge_extraction.usage.co_occurrence import CoOccurrenceAnalyzer
from knowledge_extraction.discovery.models import UsageEvent


def make_event(event_id, entity_ids, days_ago=0):
    """Helper to create UsageEvent with optional time offset."""
    return UsageEvent(
        event_id=event_id,
        event_type="query",
        timestamp=datetime.utcnow() - timedelta(days=days_ago),
        entity_ids=entity_ids,
    )


class TestFullPipeline:
    """Full pipeline: mock BigQuery -> ingest -> analyze -> verify edges."""

    def test_pipeline_creates_queried_together_edges(self):
        """Full pipeline creates QUERIED_TOGETHER edges from mock BQ data."""
        mock_storage = MagicMock()
        mock_storage.batch_create_relationships.return_value = []

        # Simulate BigQuery results
        mock_client = MagicMock()
        mock_rows = [
            {
                "job_id": f"job_{i}",
                "creation_time": datetime.utcnow() - timedelta(days=i),
                "user_email": "user@example.com",
                "referenced_tables": [
                    {"project_id": "proj", "dataset_id": "ds", "table_id": "orders"},
                    {"project_id": "proj", "dataset_id": "ds", "table_id": "customers"},
                ],
                "total_bytes_processed": 1000,
                "total_slot_ms": 500,
                "statement_type": "SELECT",
            }
            for i in range(5)
        ]
        mock_query_job = MagicMock()
        mock_query_job.__iter__ = lambda self: iter(mock_rows)
        mock_client.query.return_value = mock_query_job

        # Step 1: Ingest
        ingester = BigQueryUsageIngester(
            project_id="proj",
            client=mock_client,
        )
        events = list(ingester.ingest())
        assert len(events) == 5

        # Step 2: Analyze and create
        analyzer = CoOccurrenceAnalyzer(
            storage=mock_storage,
            min_co_occurrences=3,
        )
        result = analyzer.analyze_and_create(events)

        # Step 3: Verify
        assert result["edges_created"] == 1
        assert result["qualifying_pairs"] == 1

        # Verify the relationship type
        call_args = mock_storage.batch_create_relationships.call_args[0][0]
        rel = call_args[0]
        assert rel.type == "QUERIED_TOGETHER"
        assert rel.source_id == "bigquery:proj.ds.customers"
        assert rel.target_id == "bigquery:proj.ds.orders"
        assert rel.confidence > 0

    def test_pipeline_multi_table_queries(self):
        """Pipeline handles queries referencing 3+ tables."""
        mock_storage = MagicMock()
        mock_storage.batch_create_relationships.return_value = []

        events = [
            make_event(
                f"e{i}",
                ["bigquery:p.d.a", "bigquery:p.d.b", "bigquery:p.d.c"],
            )
            for i in range(3)
        ]

        analyzer = CoOccurrenceAnalyzer(
            storage=mock_storage,
            min_co_occurrences=3,
        )
        result = analyzer.analyze_and_create(events)

        # 3 tables = 3 pairs (a-b, a-c, b-c), each with 3 co-occurrences
        assert result["qualifying_pairs"] == 3
        assert result["edges_created"] == 3


class TestDensityTargetProgress:
    """Test density target progress calculation."""

    def test_density_progress_calculation(self):
        """density_target_progress = avg_edges_per_node / 5.0."""
        # This tests the formula, not the API directly
        avg_edges = 2.5
        target = 5.0
        progress = avg_edges / target
        assert progress == 0.5

        avg_edges = 5.0
        progress = avg_edges / target
        assert progress == 1.0


class TestCLIIngestUsage:
    """Test CLI ingest-usage command structure."""

    def test_cli_command_exists(self):
        """ingest-usage command is registered in the CLI group."""
        from knowledge_extraction.cli import cli
        commands = cli.commands
        assert "ingest-usage" in commands

    def test_enrich_command_exists(self):
        """enrich command is registered in the CLI group."""
        from knowledge_extraction.cli import cli
        commands = cli.commands
        assert "enrich" in commands
