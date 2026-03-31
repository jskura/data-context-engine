"""
E2E tests for Dataplex Glossary Sync — full API → engine → (mocked) Dataplex flow.

Tests the sync endpoints through FastAPI TestClient with:
- Mocked OntologyRepository (Neo4j adapter doesn't implement execute_read/execute_write)
- Mocked DataplexGlossaryClient (no real GCP calls)
- Full engine orchestration (lock, map, upsert, status update, report)

These tests exercise the complete request→router→engine→mapper→client pipeline
end-to-end through the HTTP layer.
"""

from datetime import datetime
from unittest.mock import MagicMock, patch

import pytest
from starlette.testclient import TestClient

from knowledge_extraction.api.main import app
from knowledge_extraction.ontology.models import (
    OntologyCategory,
    OntologyGlossary,
    OntologyRelationship,
    OntologyTerm,
    OntologySourceType,
)
from knowledge_extraction.ontology.sync.models import SyncConfig, SyncStatus


# =============================================================================
# Fixtures
# =============================================================================

MOCK_SYNC_CONFIG = SyncConfig(
    project_id="test-project",
    location="us-central1",
    glossary_mapping={"test-glossary": "test-glossary"},
    max_sync_runs=5,
)


@pytest.fixture(scope="module")
def test_client():
    """TestClient for the FastAPI app."""
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client


def _mock_sync_config():
    return patch(
        "knowledge_extraction.api.routers.ontology._get_sync_config",
        return_value=MOCK_SYNC_CONFIG,
    )


def _mock_no_sync_config():
    return patch(
        "knowledge_extraction.api.routers.ontology._get_sync_config",
        return_value=None,
    )


def _make_mock_client():
    """Create a mock DataplexGlossaryClient."""
    mock = MagicMock()
    mock.upsert_entry.return_value = ("created", {"name": "mock-entry"})
    mock.create_entry_link.return_value = None  # 409 idempotent
    mock.check_connectivity.return_value = {
        "ok": True,
        "project_id": "test-project",
        "location": "us-central1",
        "glossaries": {
            "test-glossary": {
                "dataplex_id": "test-glossary",
                "exists": True,
            }
        },
    }
    return mock


def _make_test_glossary():
    """Create test glossary data for mocked repository."""
    glossary = OntologyGlossary(
        id="test-glossary", display_name="Test Glossary"
    )
    categories = [
        OntologyCategory(
            id="finance",
            glossary_id="test-glossary",
            display_name="Finance",
            sync_status=SyncStatus.APPROVED.value,
        ),
    ]
    terms = [
        OntologyTerm(
            id="revenue",
            glossary_id="test-glossary",
            display_name="Revenue",
            description="Total income from operations.",
            sync_status=SyncStatus.APPROVED.value,
        ),
        OntologyTerm(
            id="cost",
            glossary_id="test-glossary",
            display_name="Cost",
            description="Total expenditure.",
            sync_status=SyncStatus.MODIFIED.value,
        ),
        OntologyTerm(
            id="pending-metric",
            glossary_id="test-glossary",
            display_name="Pending Metric",
            description="Not yet approved.",
            sync_status=SyncStatus.PENDING.value,
        ),
        OntologyTerm(
            id="rejected-metric",
            glossary_id="test-glossary",
            display_name="Rejected Metric",
            description="Governance rejected.",
            sync_status=SyncStatus.REJECTED.value,
        ),
    ]
    relationships = [
        OntologyRelationship(
            id="syn-revenue-income",
            source_id="revenue",
            target_id="cost",
            relationship_type="RELATED_TO",
        ),
    ]
    return glossary, categories, terms, relationships


def _mock_push_dependencies():
    """Patch all dependencies for push endpoint tests.

    Returns context managers and the mock objects for assertions.
    """
    mock_client = _make_mock_client()
    glossary, cats, terms, rels = _make_test_glossary()

    mock_repo = MagicMock()
    mock_repo.get_full_glossary.return_value = (glossary, cats, terms, rels)
    mock_repo.get_term.return_value = None  # For entrylink resolution fallback
    mock_repo._storage = MagicMock()
    mock_repo._storage.execute_write.return_value = [{"lk": True}]  # Lock acquired

    patches = {
        "sync_config": _mock_sync_config(),
        "client_cls": patch(
            "knowledge_extraction.ontology.sync.client.DataplexGlossaryClient",
            return_value=mock_client,
        ),
        "repo_cls": patch(
            "knowledge_extraction.api.routers.ontology.OntologyRepository",
            return_value=mock_repo,
        ),
    }
    return patches, mock_client, mock_repo


# =============================================================================
# Tests: GET /ontology/sync/config
# =============================================================================


class TestSyncConfigEndpoint:

    def test_returns_config(self, test_client):
        with _mock_sync_config():
            resp = test_client.get("/api/v1/ontology/sync/config")

        assert resp.status_code == 200
        data = resp.json()
        assert data["project_id"] == "test-project"
        assert data["location"] == "us-central1"
        assert "test-glossary" in data["glossary_mapping"]
        assert data["max_backoff_seconds"] == 30

    def test_returns_503_when_not_configured(self, test_client):
        with _mock_no_sync_config():
            resp = test_client.get("/api/v1/ontology/sync/config")

        assert resp.status_code == 503
        assert "not configured" in resp.json()["detail"].lower()


# =============================================================================
# Tests: GET /ontology/sync/health
# =============================================================================


class TestSyncHealthEndpoint:

    def test_returns_health(self, test_client):
        mock_client = _make_mock_client()
        with _mock_sync_config(), patch(
            "knowledge_extraction.ontology.sync.client.DataplexGlossaryClient",
            return_value=mock_client,
        ):
            resp = test_client.get("/api/v1/ontology/sync/health")

        assert resp.status_code == 200
        data = resp.json()
        assert data["ok"] is True
        assert data["project_id"] == "test-project"

    def test_returns_503_when_not_configured(self, test_client):
        with _mock_no_sync_config():
            resp = test_client.get("/api/v1/ontology/sync/health")

        assert resp.status_code == 503


# =============================================================================
# Tests: POST /ontology/sync/push/{glossary_id}
# =============================================================================


class TestSyncPushEndpoint:

    def test_push_syncs_approved_and_modified(self, test_client):
        """Full push: approved + modified terms synced, pending/rejected skipped."""
        patches, mock_client, mock_repo = _mock_push_dependencies()

        with patches["sync_config"], patches["client_cls"], patches["repo_cls"]:
            resp = test_client.post("/api/v1/ontology/sync/push/test-glossary")

        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] in ("success", "partial")

        # 2 terms (approved + modified) + 1 category (approved) = 3 entities
        total_synced = (
            data["terms_created"] + data["terms_updated"]
            + data["categories_created"] + data["categories_updated"]
        )
        assert total_synced == 3

        # Dataplex client should have been called 3 times (1 cat + 2 terms)
        assert mock_client.upsert_entry.call_count == 3

        # Neo4j sync_status should have been updated for each synced entity
        assert mock_repo.update_sync_status.call_count == 3
        for call in mock_repo.update_sync_status.call_args_list:
            assert call.args[2] == SyncStatus.SYNCED.value

    def test_push_force_syncs_all(self, test_client):
        """force=true should sync all terms regardless of status."""
        patches, mock_client, mock_repo = _mock_push_dependencies()

        with patches["sync_config"], patches["client_cls"], patches["repo_cls"]:
            resp = test_client.post(
                "/api/v1/ontology/sync/push/test-glossary?force=true"
            )

        assert resp.status_code == 200
        data = resp.json()

        # All 4 terms + 1 category = 5 entities
        total_synced = (
            data["terms_created"] + data["terms_updated"]
            + data["categories_created"] + data["categories_updated"]
        )
        assert total_synced == 5

    def test_push_unknown_glossary_returns_400(self, test_client):
        with _mock_sync_config():
            resp = test_client.post(
                "/api/v1/ontology/sync/push/nonexistent-glossary"
            )

        assert resp.status_code == 400
        assert "not in glossary_mapping" in resp.json()["detail"]

    def test_push_partial_failure(self, test_client):
        """When some terms fail in Dataplex, report should be partial."""
        patches, mock_client, mock_repo = _mock_push_dependencies()

        from knowledge_extraction.ontology.sync.client import DataplexSyncError

        call_count = [0]

        def upsert_side_effect(*args, **kwargs):
            call_count[0] += 1
            if call_count[0] == 2:  # Second entity fails
                raise DataplexSyncError("Forbidden", 403, "No access")
            return ("created", {"name": "mock"})

        mock_client.upsert_entry.side_effect = upsert_side_effect

        with patches["sync_config"], patches["client_cls"], patches["repo_cls"]:
            resp = test_client.post(
                "/api/v1/ontology/sync/push/test-glossary"
            )

        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "partial"
        assert len(data["errors"]) >= 1

        # Failed entity should have been marked as FAILED
        failed_calls = [
            c for c in mock_repo.update_sync_status.call_args_list
            if c.args[2] == SyncStatus.FAILED.value
        ]
        assert len(failed_calls) == 1

    def test_push_with_relationships(self, test_client):
        """Relationships should be synced via EntryLinks."""
        patches, mock_client, mock_repo = _mock_push_dependencies()

        with patches["sync_config"], patches["client_cls"], patches["repo_cls"]:
            resp = test_client.post(
                "/api/v1/ontology/sync/push/test-glossary?include_relationships=true"
            )

        assert resp.status_code == 200
        data = resp.json()
        # The RELATED_TO relationship should have been attempted
        total_rel = (
            data["relationships_synced"]
            + data["relationships_skipped"]
            + data["relationships_failed"]
        )
        assert total_rel >= 1

    def test_push_without_relationships(self, test_client):
        """include_relationships=false should skip EntryLinks."""
        patches, mock_client, mock_repo = _mock_push_dependencies()

        with patches["sync_config"], patches["client_cls"], patches["repo_cls"]:
            resp = test_client.post(
                "/api/v1/ontology/sync/push/test-glossary"
                "?include_relationships=false"
            )

        assert resp.status_code == 200
        data = resp.json()
        assert data["relationships_synced"] == 0
        assert data["relationships_skipped"] == 0
        assert data["relationships_failed"] == 0

    def test_push_glossary_not_found(self, test_client):
        """Push for a mapped glossary that doesn't exist in Neo4j."""
        patches, mock_client, mock_repo = _mock_push_dependencies()
        mock_repo.get_full_glossary.return_value = (None, [], [], [])

        with patches["sync_config"], patches["client_cls"], patches["repo_cls"]:
            resp = test_client.post(
                "/api/v1/ontology/sync/push/test-glossary"
            )

        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "failed"
        assert any("not found" in e.lower() for e in data["errors"])


# =============================================================================
# Tests: GET /ontology/sync/runs/{glossary_id}
# =============================================================================


class TestSyncRunsEndpoint:

    def test_returns_runs(self, test_client):
        """After a push, runs endpoint should return history."""
        # Do a push first to create a SYNC_RUN
        patches, mock_client, mock_repo = _mock_push_dependencies()
        mock_repo.get_sync_runs.return_value = [
            {
                "run_id": "run-123",
                "glossary_id": "test-glossary",
                "status": "success",
                "started_at": "2026-03-24T10:00:00",
                "terms_created": 3,
            }
        ]

        with _mock_sync_config(), patch(
            "knowledge_extraction.api.routers.ontology.OntologyRepository",
            return_value=mock_repo,
        ):
            resp = test_client.get(
                "/api/v1/ontology/sync/runs/test-glossary"
            )

        assert resp.status_code == 200
        runs = resp.json()
        assert isinstance(runs, list)
        assert len(runs) == 1
        assert runs[0]["glossary_id"] == "test-glossary"

    def test_returns_503_when_not_configured(self, test_client):
        with _mock_no_sync_config():
            resp = test_client.get(
                "/api/v1/ontology/sync/runs/test-glossary"
            )

        assert resp.status_code == 503


# =============================================================================
# Tests: Advisory Lock / Concurrent Sync Protection
# =============================================================================


class TestConcurrentSyncProtection:

    def test_push_fails_when_locked(self, test_client):
        """If lock is already held, push returns failed status."""
        patches, mock_client, mock_repo = _mock_push_dependencies()
        # Simulate lock NOT acquired
        mock_repo._storage.execute_write.return_value = []

        with patches["sync_config"], patches["client_cls"], patches["repo_cls"]:
            resp = test_client.post(
                "/api/v1/ontology/sync/push/test-glossary"
            )

        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "failed"
        assert any("lock" in e.lower() for e in data["errors"])
        # Dataplex client should NOT have been called
        mock_client.upsert_entry.assert_not_called()


# =============================================================================
# Tests: Sync Status Transitions (service layer)
# =============================================================================


class TestSyncStatusTransitions:
    """Test the sync_status lifecycle through the service layer."""

    def test_synced_to_modified_on_update(self):
        """Updating a synced term should mark it as modified."""
        from knowledge_extraction.ontology.service import OntologyEditorService
        from unittest.mock import Mock

        mock_repo = Mock()
        mock_validator = Mock()
        mock_validator.validate_term.return_value = []

        service = OntologyEditorService(mock_repo, mock_validator)

        # Existing term with sync_status=synced
        existing_term = OntologyTerm(
            id="revenue",
            glossary_id="gl",
            display_name="Revenue",
            description="desc",
            sync_status=SyncStatus.SYNCED.value,
        )
        mock_repo.get_term.return_value = existing_term
        mock_repo.update_term.return_value = existing_term

        service.update_term("revenue", description="Updated desc.")

        # Check that update_term was called with sync_status = modified
        update_call = mock_repo.update_term.call_args
        updates = update_call.args[1]
        assert updates["sync_status"] == SyncStatus.MODIFIED.value

    def test_pending_term_not_changed_on_update(self):
        """Updating a pending term should NOT change sync_status."""
        from knowledge_extraction.ontology.service import OntologyEditorService
        from unittest.mock import Mock

        mock_repo = Mock()
        mock_validator = Mock()
        mock_validator.validate_term.return_value = []

        service = OntologyEditorService(mock_repo, mock_validator)

        existing_term = OntologyTerm(
            id="t1",
            glossary_id="gl",
            display_name="T1",
            description="desc",
            sync_status=SyncStatus.PENDING.value,
        )
        mock_repo.get_term.return_value = existing_term
        mock_repo.update_term.return_value = existing_term

        service.update_term("t1", description="Updated.")

        update_call = mock_repo.update_term.call_args
        updates = update_call.args[1]
        assert "sync_status" not in updates


# =============================================================================
# Tests: Description Auto-Split End-to-End
# =============================================================================


class TestDescriptionAutoSplit:
    """Verify that long descriptions are auto-split through the full pipeline."""

    def test_long_description_split_in_push(self, test_client):
        """Term with >1KB description should have gist in entry + overview."""
        patches, mock_client, mock_repo = _mock_push_dependencies()

        # Create a term with a very long description
        long_desc = "First sentence about revenue. " + "X" * 1100
        glossary = OntologyGlossary(id="test-glossary", display_name="TG")
        terms = [
            OntologyTerm(
                id="long-desc-term",
                glossary_id="test-glossary",
                display_name="Long Desc",
                description=long_desc,
                sync_status=SyncStatus.APPROVED.value,
            ),
        ]
        mock_repo.get_full_glossary.return_value = (glossary, [], terms, [])

        with patches["sync_config"], patches["client_cls"], patches["repo_cls"]:
            resp = test_client.post(
                "/api/v1/ontology/sync/push/test-glossary"
            )

        assert resp.status_code == 200

        # Check what was passed to upsert_entry
        upsert_call = mock_client.upsert_entry.call_args
        entry_body = upsert_call.args[3]

        # Description should be the gist (truncated)
        desc = entry_body["entrySource"]["description"]
        assert len(desc.encode("utf-8")) <= 1004

        # Overview should have the full text
        overview = entry_body["aspects"]["dataplex-types.global.overview"]
        assert overview["data"]["content"] == long_desc
