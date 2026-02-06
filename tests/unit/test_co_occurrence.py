"""Tests for co-occurrence analysis."""

import pytest
import math
from datetime import datetime, timedelta
from unittest.mock import MagicMock

from knowledge_extraction.usage.co_occurrence import CoOccurrenceAnalyzer
from knowledge_extraction.discovery.models import UsageEvent


@pytest.fixture
def mock_storage():
    """Create mock Neo4j storage."""
    storage = MagicMock()
    storage.batch_create_relationships.return_value = []
    return storage


@pytest.fixture
def analyzer(mock_storage):
    """Create CoOccurrenceAnalyzer with mock storage."""
    return CoOccurrenceAnalyzer(mock_storage, min_co_occurrences=3, half_life_days=30)


def make_event(event_id, entity_ids, timestamp=None):
    """Helper to create UsageEvent."""
    return UsageEvent(
        event_id=event_id,
        event_type="query",
        timestamp=timestamp or datetime.utcnow(),
        entity_ids=entity_ids,
    )


class TestPairBelowThreshold:
    """Test that pairs below threshold are not created."""

    def test_pair_below_threshold_not_created(self, analyzer, mock_storage):
        """2 co-occurrences with threshold 3 creates no edge."""
        events = [
            make_event("e1", ["bigquery:p.d.t1", "bigquery:p.d.t2"]),
            make_event("e2", ["bigquery:p.d.t1", "bigquery:p.d.t2"]),
        ]

        result = analyzer.analyze_and_create(events)
        assert result["edges_created"] == 0
        mock_storage.batch_create_relationships.assert_not_called()


class TestPairAtThreshold:
    """Test that pairs at threshold ARE created."""

    def test_pair_at_threshold_created(self, analyzer, mock_storage):
        """Exactly 3 co-occurrences creates an edge."""
        events = [
            make_event("e1", ["bigquery:p.d.t1", "bigquery:p.d.t2"]),
            make_event("e2", ["bigquery:p.d.t1", "bigquery:p.d.t2"]),
            make_event("e3", ["bigquery:p.d.t1", "bigquery:p.d.t2"]),
        ]

        result = analyzer.analyze_and_create(events)
        assert result["edges_created"] == 1
        assert result["qualifying_pairs"] == 1
        mock_storage.batch_create_relationships.assert_called_once()


class TestTimeDecay:
    """Test time-decay weighting."""

    def test_today_has_weight_1(self, analyzer):
        """Event from right now has weight ~1.0."""
        weight = analyzer._calculate_time_weight(datetime.utcnow())
        assert abs(weight - 1.0) < 0.01

    def test_30_day_old_has_weight_half(self, analyzer):
        """Event from 30 days ago has weight ~0.5."""
        thirty_days_ago = datetime.utcnow() - timedelta(days=30)
        weight = analyzer._calculate_time_weight(thirty_days_ago)
        assert abs(weight - 0.5) < 0.05

    def test_60_day_old_has_weight_quarter(self, analyzer):
        """Event from 60 days ago has weight ~0.25."""
        sixty_days_ago = datetime.utcnow() - timedelta(days=60)
        weight = analyzer._calculate_time_weight(sixty_days_ago)
        assert abs(weight - 0.25) < 0.05


class TestConfidenceNormalization:
    """Test confidence normalization."""

    def test_highest_pair_gets_confidence_1(self, mock_storage):
        """Pair with highest weighted frequency gets confidence ~1.0."""
        analyzer = CoOccurrenceAnalyzer(mock_storage, min_co_occurrences=1)

        now = datetime.utcnow()
        # Pair A-B: 5 co-occurrences, Pair A-C: 2 co-occurrences
        events = [
            make_event(f"e{i}", ["bigquery:p.d.a", "bigquery:p.d.b"], now)
            for i in range(5)
        ] + [
            make_event(f"f{i}", ["bigquery:p.d.a", "bigquery:p.d.c"], now)
            for i in range(2)
        ]

        result = analyzer.analyze_and_create(events)
        assert result["edges_created"] == 2

        # Check that relationships were created with correct confidence
        call_args = mock_storage.batch_create_relationships.call_args[0][0]
        confidences = {(r.source_id, r.target_id): r.confidence for r in call_args}

        # The pair with highest frequency should have confidence ~1.0
        ab_key = ("bigquery:p.d.a", "bigquery:p.d.b")
        ac_key = ("bigquery:p.d.a", "bigquery:p.d.c")
        assert confidences[ab_key] > confidences[ac_key]
        assert abs(confidences[ab_key] - 1.0) < 0.01


class TestSingleTableQuery:
    """Test single-table queries produce no pairs."""

    def test_single_table_no_pairs(self, analyzer, mock_storage):
        """Events with 1 entity_id produce no co-occurrence pairs."""
        events = [
            make_event("e1", ["bigquery:p.d.t1"]),
            make_event("e2", ["bigquery:p.d.t1"]),
            make_event("e3", ["bigquery:p.d.t1"]),
        ]

        result = analyzer.analyze_and_create(events)
        assert result["total_pairs"] == 0
        assert result["edges_created"] == 0


class TestCanonicalOrdering:
    """Test entity IDs are canonically ordered."""

    def test_entity_ids_sorted(self, analyzer, mock_storage):
        """Entity IDs in pairs are always (min, max) ordered."""
        events = [
            make_event("e1", ["bigquery:p.d.zzz", "bigquery:p.d.aaa"]),
            make_event("e2", ["bigquery:p.d.aaa", "bigquery:p.d.zzz"]),
            make_event("e3", ["bigquery:p.d.zzz", "bigquery:p.d.aaa"]),
        ]

        result = analyzer.analyze_and_create(events)
        assert result["qualifying_pairs"] == 1

        call_args = mock_storage.batch_create_relationships.call_args[0][0]
        rel = call_args[0]
        # Source should be the smaller ID
        assert rel.source_id == "bigquery:p.d.aaa"
        assert rel.target_id == "bigquery:p.d.zzz"


class TestDryRun:
    """Test dry run mode."""

    def test_dry_run_no_edges(self, analyzer, mock_storage):
        """dry_run=True computes stats without Neo4j writes."""
        events = [
            make_event("e1", ["bigquery:p.d.t1", "bigquery:p.d.t2"]),
            make_event("e2", ["bigquery:p.d.t1", "bigquery:p.d.t2"]),
            make_event("e3", ["bigquery:p.d.t1", "bigquery:p.d.t2"]),
        ]

        result = analyzer.analyze_and_create(events, dry_run=True)
        assert result["qualifying_pairs"] == 1
        assert result["edges_created"] == 0
        assert result["dry_run"] is True
        mock_storage.batch_create_relationships.assert_not_called()


class TestIdempotent:
    """Test idempotent re-runs."""

    def test_idempotent_rerun(self, mock_storage):
        """Running twice calls batch_create_relationships both times (MERGE prevents dups)."""
        analyzer = CoOccurrenceAnalyzer(mock_storage, min_co_occurrences=1)

        events = [
            make_event("e1", ["bigquery:p.d.t1", "bigquery:p.d.t2"]),
            make_event("e2", ["bigquery:p.d.t1", "bigquery:p.d.t2"]),
        ]

        # First run
        result1 = analyzer.analyze_and_create(events)
        # Second run
        result2 = analyzer.analyze_and_create(events)

        # Both runs should attempt to create edges (MERGE handles dedup in Neo4j)
        assert result1["edges_created"] == result2["edges_created"]
        assert mock_storage.batch_create_relationships.call_count == 2


class TestEmptyEvents:
    """Test empty event list."""

    def test_empty_events(self, analyzer, mock_storage):
        """Empty event list returns zero results."""
        result = analyzer.analyze_and_create([])
        assert result["events_processed"] == 0
        assert result["total_pairs"] == 0
        assert result["edges_created"] == 0
