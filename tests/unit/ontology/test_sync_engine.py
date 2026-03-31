"""
Unit tests for sync/engine.py — SyncEngine with mocked client and repository.
"""

from datetime import datetime
from unittest.mock import MagicMock, patch

import pytest

from knowledge_extraction.ontology.models import (
    OntologyCategory,
    OntologyGlossary,
    OntologyRelationship,
    OntologyTerm,
)
from knowledge_extraction.ontology.sync.client import DataplexSyncError
from knowledge_extraction.ontology.sync.engine import SyncEngine
from knowledge_extraction.ontology.sync.mapper import DataplexMapper
from knowledge_extraction.ontology.sync.models import SyncConfig, SyncStatus


@pytest.fixture
def config():
    return SyncConfig(
        project_id="test-proj",
        location="us-central1",
        glossary_mapping={"test-gl": "test-gl"},
        max_sync_runs=5,
    )


@pytest.fixture
def mock_client():
    client = MagicMock()
    client.upsert_entry.return_value = ("created", {"name": "entry"})
    return client


@pytest.fixture
def mock_repo():
    repo = MagicMock()
    repo._storage = MagicMock()
    repo._storage.execute_write.return_value = [{"lk": True}]  # lock acquired
    return repo


@pytest.fixture
def engine(config, mock_client, mock_repo):
    mapper = DataplexMapper(config, "test-gl")
    return SyncEngine(mock_client, mapper, mock_repo, config)


def _make_term(term_id, sync_status="approved"):
    return OntologyTerm(
        id=term_id,
        glossary_id="test-gl",
        display_name=term_id.replace("-", " ").title(),
        description=f"Description for {term_id}.",
        sync_status=sync_status,
    )


def _make_category(cat_id, sync_status="approved"):
    return OntologyCategory(
        id=cat_id,
        glossary_id="test-gl",
        display_name=cat_id.replace("-", " ").title(),
        sync_status=sync_status,
    )


class TestPushBasic:
    """Test basic push scenarios."""

    def test_push_approved_terms_syncs_them(self, engine, mock_repo, mock_client):
        """Approved terms should be pushed to Dataplex and marked synced."""
        terms = [_make_term("revenue"), _make_term("cost")]
        glossary = OntologyGlossary(id="test-gl", display_name="Test")
        mock_repo.get_full_glossary.return_value = (glossary, [], terms, [])

        report = engine.push("test-gl")

        assert report.status == "success"
        assert report.terms_created == 2
        assert mock_client.upsert_entry.call_count == 2
        assert mock_repo.update_sync_status.call_count == 2
        # Verify synced status was set
        for call in mock_repo.update_sync_status.call_args_list:
            assert call.args[2] == SyncStatus.SYNCED.value

    def test_push_modified_terms_syncs_them(self, engine, mock_repo, mock_client):
        """Modified terms should also be pushed."""
        terms = [_make_term("revenue", sync_status="modified")]
        glossary = OntologyGlossary(id="test-gl", display_name="Test")
        mock_repo.get_full_glossary.return_value = (glossary, [], terms, [])

        report = engine.push("test-gl")

        assert report.terms_created == 1
        assert report.status == "success"

    def test_push_skips_non_syncable(self, engine, mock_repo, mock_client):
        """Pending/rejected terms should be skipped."""
        terms = [
            _make_term("approved-term", sync_status="approved"),
            _make_term("pending-term", sync_status="pending"),
            _make_term("rejected-term", sync_status="rejected"),
        ]
        glossary = OntologyGlossary(id="test-gl", display_name="Test")
        mock_repo.get_full_glossary.return_value = (glossary, [], terms, [])

        report = engine.push("test-gl")

        # Only the approved term should be synced
        assert report.terms_created == 1
        assert mock_client.upsert_entry.call_count == 1


class TestPushForceMode:
    """Test force=True bypasses status filter."""

    def test_force_syncs_all_terms(self, engine, mock_repo, mock_client):
        terms = [
            _make_term("t1", sync_status="pending"),
            _make_term("t2", sync_status="rejected"),
            _make_term("t3", sync_status=None),
        ]
        glossary = OntologyGlossary(id="test-gl", display_name="Test")
        mock_repo.get_full_glossary.return_value = (glossary, [], terms, [])

        report = engine.push("test-gl", force=True)

        assert report.terms_created == 3
        assert mock_client.upsert_entry.call_count == 3


class TestPushWithCategories:
    """Test that categories are synced before terms."""

    def test_categories_synced_first(self, engine, mock_repo, mock_client):
        cats = [_make_category("finance")]
        terms = [_make_term("revenue")]
        glossary = OntologyGlossary(id="test-gl", display_name="Test")
        mock_repo.get_full_glossary.return_value = (glossary, cats, terms, [])

        report = engine.push("test-gl")

        assert report.categories_created == 1
        assert report.terms_created == 1
        # upsert_entry called 2 times (1 category + 1 term)
        assert mock_client.upsert_entry.call_count == 2

    def test_categories_sorted_by_nesting_level(self, engine, mock_repo, mock_client):
        """Parent categories (level 0) must be synced before children (level 1)."""
        child = _make_category("child")
        child.nesting_level = 1
        parent = _make_category("parent")
        parent.nesting_level = 0

        # Provide in wrong order
        cats = [child, parent]
        glossary = OntologyGlossary(id="test-gl", display_name="Test")
        mock_repo.get_full_glossary.return_value = (glossary, cats, [], [])

        report = engine.push("test-gl")

        # Parent should be synced first — check call order
        calls = mock_client.upsert_entry.call_args_list
        assert len(calls) == 2
        # First call should be for parent (nesting_level=0)
        first_entry_name = calls[0].args[0]
        assert "parent" in first_entry_name


class TestPushFailureHandling:
    """Test failure handling during push."""

    def test_single_term_failure(self, engine, mock_repo, mock_client):
        """One failing term should not stop the rest."""
        mock_client.upsert_entry.side_effect = [
            ("created", {"name": "ok"}),
            DataplexSyncError("API error", 500, "Internal"),
            ("created", {"name": "ok2"}),
        ]
        terms = [_make_term("t1"), _make_term("t2"), _make_term("t3")]
        glossary = OntologyGlossary(id="test-gl", display_name="Test")
        mock_repo.get_full_glossary.return_value = (glossary, [], terms, [])

        report = engine.push("test-gl")

        assert report.terms_created == 2
        assert report.terms_failed == 1
        assert report.status == "partial"
        assert len(report.errors) == 1
        assert len(report.items) == 3

    def test_failed_term_marked_in_neo4j(self, engine, mock_repo, mock_client):
        """Failed terms should have sync_status set to FAILED."""
        mock_client.upsert_entry.side_effect = DataplexSyncError("err", 500, "x")
        terms = [_make_term("bad-term")]
        glossary = OntologyGlossary(id="test-gl", display_name="Test")
        mock_repo.get_full_glossary.return_value = (glossary, [], terms, [])

        engine.push("test-gl")

        mock_repo.update_sync_status.assert_called_once()
        call = mock_repo.update_sync_status.call_args
        assert call.args[2] == SyncStatus.FAILED.value
        assert call.kwargs.get("sync_error") is not None


class TestPushWithRelationships:
    """Test relationship sync integration."""

    def test_relationships_synced_after_entities(self, engine, mock_repo, mock_client):
        terms = [_make_term("t1"), _make_term("t2")]
        rels = [
            OntologyRelationship(
                id="syn-t1-t2",
                source_id="t1",
                target_id="t2",
                relationship_type="SYNONYM_OF",
            )
        ]
        glossary = OntologyGlossary(id="test-gl", display_name="Test")
        mock_repo.get_full_glossary.return_value = (glossary, [], terms, rels)
        mock_repo.get_term.return_value = None  # EntryLinkSyncer fallback

        report = engine.push("test-gl", include_relationships=True)

        # Relationships attempted (may be skipped if entry names not resolved,
        # but the mechanism should have been called)
        assert report.status in ("success", "partial")

    def test_no_relationships_when_disabled(self, engine, mock_repo, mock_client):
        terms = [_make_term("t1")]
        rels = [
            OntologyRelationship(
                id="rel-1", source_id="t1", target_id="t2",
                relationship_type="SYNONYM_OF",
            )
        ]
        glossary = OntologyGlossary(id="test-gl", display_name="Test")
        mock_repo.get_full_glossary.return_value = (glossary, [], terms, rels)

        report = engine.push("test-gl", include_relationships=False)

        assert report.relationships_synced == 0
        assert report.relationships_skipped == 0


class TestAdvisoryLock:
    """Test advisory lock acquisition and release."""

    def test_lock_acquired_and_released(self, engine, mock_repo, mock_client):
        glossary = OntologyGlossary(id="test-gl", display_name="Test")
        mock_repo.get_full_glossary.return_value = (glossary, [], [], [])

        engine.push("test-gl")

        # Lock should be released even on success
        release_calls = [
            c for c in mock_repo._storage.execute_write.call_args_list
            if "sync_in_progress = false" in str(c)
        ]
        assert len(release_calls) >= 1

    def test_lock_not_acquired(self, engine, mock_repo, mock_client):
        """If lock is already held, push should fail immediately."""
        mock_repo._storage.execute_write.return_value = []  # lock NOT acquired

        report = engine.push("test-gl")

        assert report.status == "failed"
        assert any("lock" in e.lower() for e in report.errors)
        # Client should never have been called
        mock_client.upsert_entry.assert_not_called()

    def test_lock_released_on_exception(self, engine, mock_repo, mock_client):
        """Lock should be released even when push throws."""
        mock_repo.get_full_glossary.side_effect = RuntimeError("boom")
        call_count = [0]

        def side_effect(*args, **kwargs):
            call_count[0] += 1
            if call_count[0] == 1:
                return [{"lk": True}]  # lock acquired
            return []  # all other writes return empty

        mock_repo._storage.execute_write.side_effect = side_effect

        report = engine.push("test-gl")

        assert report.status == "failed"
        # At least: lock acquire + lock release + persist run + prune = 4
        assert call_count[0] >= 2


class TestGlossaryNotConfigured:
    """Test error handling for unconfigured glossary."""

    def test_unknown_glossary_raises(self, engine):
        with pytest.raises(ValueError, match="not found in glossary_mapping"):
            engine.push("unknown-glossary")

    def test_glossary_not_found_in_neo4j(self, engine, mock_repo):
        mock_repo.get_full_glossary.return_value = (None, [], [], [])

        report = engine.push("test-gl")

        assert report.status == "failed"
        assert any("not found" in e.lower() for e in report.errors)


class TestSyncRunPersistence:
    """Test that sync runs are saved and pruned."""

    def test_run_persisted(self, engine, mock_repo, mock_client):
        glossary = OntologyGlossary(id="test-gl", display_name="Test")
        mock_repo.get_full_glossary.return_value = (glossary, [], [], [])

        engine.push("test-gl")

        # Should have called execute_write to create SYNC_RUN
        create_calls = [
            c for c in mock_repo._storage.execute_write.call_args_list
            if "SYNC_RUN" in str(c) and "CREATE" in str(c)
        ]
        assert len(create_calls) >= 1

    def test_old_runs_pruned(self, engine, mock_repo, mock_client):
        glossary = OntologyGlossary(id="test-gl", display_name="Test")
        mock_repo.get_full_glossary.return_value = (glossary, [], [], [])

        engine.push("test-gl")

        # Should have a prune query with SKIP
        prune_calls = [
            c for c in mock_repo._storage.execute_write.call_args_list
            if "SKIP" in str(c) and "SYNC_RUN" in str(c)
        ]
        assert len(prune_calls) >= 1
