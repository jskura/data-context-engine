"""Tests for BigQuery usage ingestion."""

import pytest
from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch

from knowledge_extraction.usage.ingestion import BigQueryUsageIngester, USAGE_QUERY


class TestBigQueryUsageIngester:
    """Tests for BigQueryUsageIngester."""

    def test_query_construction(self):
        """Query uses correct location and lookback days."""
        ingester = BigQueryUsageIngester(
            project_id="my-project",
            location="EU",
            lookback_days=30,
        )
        query = ingester._build_query()
        assert "region-EU" in query
        assert "INTERVAL 30 DAY" in query

    def test_query_default_us_location(self):
        """Default location is 'us'."""
        ingester = BigQueryUsageIngester(project_id="my-project")
        query = ingester._build_query()
        assert "region-us" in query
        assert "INTERVAL 90 DAY" in query

    def test_event_parsing_converts_referenced_tables(self):
        """referenced_tables struct converts to canonical entity IDs."""
        mock_client = MagicMock()
        mock_query_job = MagicMock()
        mock_query_job.__iter__ = lambda self: iter([
            {
                "job_id": "job_1",
                "creation_time": datetime(2026, 2, 1, 10, 0, 0),
                "user_email": "user@example.com",
                "referenced_tables": [
                    {"project_id": "proj", "dataset_id": "ds", "table_id": "orders"},
                    {"project_id": "proj", "dataset_id": "ds", "table_id": "customers"},
                ],
                "total_bytes_processed": 1000,
                "total_slot_ms": 500,
                "statement_type": "SELECT",
            }
        ])
        mock_client.query.return_value = mock_query_job

        ingester = BigQueryUsageIngester(
            project_id="proj",
            client=mock_client,
        )
        events = list(ingester.ingest())

        assert len(events) == 1
        assert "bigquery:proj.ds.orders" in events[0].entity_ids
        assert "bigquery:proj.ds.customers" in events[0].entity_ids

    def test_entity_id_format(self):
        """Entity ID format matches bigquery:{project}.{dataset}.{table}."""
        mock_client = MagicMock()
        mock_query_job = MagicMock()
        mock_query_job.__iter__ = lambda self: iter([
            {
                "job_id": "j1",
                "creation_time": datetime(2026, 2, 1),
                "user_email": None,
                "referenced_tables": [
                    {"project_id": "my-project", "dataset_id": "analytics", "table_id": "events"},
                    {"project_id": "my-project", "dataset_id": "analytics", "table_id": "users"},
                ],
                "statement_type": "SELECT",
            }
        ])
        mock_client.query.return_value = mock_query_job

        ingester = BigQueryUsageIngester(project_id="my-project", client=mock_client)
        events = list(ingester.ingest())

        for entity_id in events[0].entity_ids:
            assert entity_id.startswith("bigquery:")
            parts = entity_id.replace("bigquery:", "").split(".")
            assert len(parts) == 3  # project.dataset.table

    def test_single_table_events_skipped(self):
        """Events with < 2 referenced tables are skipped."""
        mock_client = MagicMock()
        mock_query_job = MagicMock()
        mock_query_job.__iter__ = lambda self: iter([
            {
                "job_id": "j1",
                "creation_time": datetime(2026, 2, 1),
                "user_email": None,
                "referenced_tables": [
                    {"project_id": "proj", "dataset_id": "ds", "table_id": "only_one"},
                ],
                "statement_type": "SELECT",
            }
        ])
        mock_client.query.return_value = mock_query_job

        ingester = BigQueryUsageIngester(project_id="proj", client=mock_client)
        events = list(ingester.ingest())

        assert len(events) == 0

    def test_lookback_days_parameterized(self):
        """Lookback days appear in the generated SQL."""
        ingester = BigQueryUsageIngester(
            project_id="p",
            lookback_days=180,
        )
        query = ingester._build_query()
        assert "INTERVAL 180 DAY" in query
