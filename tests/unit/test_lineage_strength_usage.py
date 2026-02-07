"""Tests for lineage strength usage data fetch."""

from unittest.mock import MagicMock

import pytest

from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
from knowledge_extraction.api.routers.lineage_strength import _fetch_usage_data


def make_mock_storage(query_responses=None):
    """Create a mock Neo4jAdapter with configurable query responses."""
    storage = MagicMock(spec=Neo4jAdapter)
    if query_responses is not None:
        storage.query.side_effect = query_responses
    else:
        storage.query.return_value = []
    return storage


class TestFetchUsageData:
    """Test _fetch_usage_data helper function."""

    def test_with_data(self):
        usage_records = [
            {
                "fqn": "proj.ds.table_a",
                "query_count": 150,
                "unique_users": 12,
                "last_query_date": "2026-02-01T00:00:00",
            },
            {
                "fqn": "proj.ds.table_b",
                "query_count": 50,
                "unique_users": 5,
                "last_query_date": "2026-01-15T00:00:00",
            },
        ]
        co_occ_records = [
            {
                "table1_fqn": "proj.ds.table_a",
                "table2_fqn": "proj.ds.table_b",
                "co_occurrence_count": 45,
                "weighted_count": 38.5,
            }
        ]
        storage = make_mock_storage([usage_records, co_occ_records])

        usage_stats, co_occurrences = _fetch_usage_data(storage)

        assert len(usage_stats) == 2
        assert "proj.ds.table_a" in usage_stats
        assert usage_stats["proj.ds.table_a"]["query_count"] == 150
        assert usage_stats["proj.ds.table_a"]["unique_users"] == 12

        assert len(co_occurrences) == 1
        assert co_occurrences[0]["table1_fqn"] == "proj.ds.table_a"
        assert co_occurrences[0]["table2_fqn"] == "proj.ds.table_b"
        assert co_occurrences[0]["co_occurrence_count"] == 45

    def test_empty_graph(self):
        storage = make_mock_storage([[], []])

        usage_stats, co_occurrences = _fetch_usage_data(storage)

        assert usage_stats == {}
        assert co_occurrences == []

    def test_missing_properties_handled(self):
        usage_records = [
            {
                "fqn": "proj.ds.table_a",
                "query_count": None,
                "unique_users": None,
                "last_query_date": None,
            }
        ]
        storage = make_mock_storage([usage_records, []])

        usage_stats, co_occurrences = _fetch_usage_data(storage)

        assert len(usage_stats) == 1
        assert usage_stats["proj.ds.table_a"]["query_count"] == 0
        assert usage_stats["proj.ds.table_a"]["unique_users"] == 0

    def test_co_occurrence_format_matches_updater(self):
        """Verify output format is compatible with LineageStrengthUpdater."""
        co_occ_records = [
            {
                "table1_fqn": "a",
                "table2_fqn": "b",
                "co_occurrence_count": 10,
                "weighted_count": 8.0,
            }
        ]
        storage = make_mock_storage([[], co_occ_records])

        _, co_occurrences = _fetch_usage_data(storage)

        co = co_occurrences[0]
        # These fields are expected by LineageStrengthUpdater.update_all_strengths()
        assert "table1_fqn" in co
        assert "table2_fqn" in co
        assert "co_occurrence_count" in co
        assert "join_count" in co
        assert "common_users" in co
        assert "common_join_columns" in co
        assert co["join_count"] == 0
        assert co["common_users"] == 0
        assert co["common_join_columns"] == []

    def test_usage_stats_format_matches_updater(self):
        """Verify output format is compatible with LineageStrengthUpdater."""
        usage_records = [
            {
                "fqn": "proj.ds.t",
                "query_count": 100,
                "unique_users": 10,
                "last_query_date": "2026-02-01",
            }
        ]
        storage = make_mock_storage([usage_records, []])

        usage_stats, _ = _fetch_usage_data(storage)

        stats = usage_stats["proj.ds.t"]
        # These fields are expected by LineageStrengthUpdater.update_all_strengths()
        assert "query_count" in stats
        assert "unique_users" in stats
        assert "last_query_date" in stats
