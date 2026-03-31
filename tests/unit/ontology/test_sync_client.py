"""
Unit tests for sync/client.py — DataplexGlossaryClient with mocked HTTP.
"""

from unittest.mock import MagicMock, patch

import pytest

from knowledge_extraction.ontology.sync.client import (
    DataplexGlossaryClient,
    DataplexSyncError,
)
from knowledge_extraction.ontology.sync.models import SyncConfig


class FakeResponse:
    """Minimal requests-like response object for testing."""

    def __init__(self, status_code, json_data=None, text=""):
        self.status_code = status_code
        self._json = json_data or {}
        self.text = text

    def json(self):
        return self._json


@pytest.fixture
def config():
    return SyncConfig(
        project_id="test-project",
        location="us-central1",
        glossary_mapping={"gl": "gl"},
    )


@pytest.fixture
def client(config):
    """Client with mocked session (no real auth)."""
    with patch("knowledge_extraction.ontology.sync.client.google.auth") as mock_auth:
        mock_creds = MagicMock()
        mock_auth.default.return_value = (mock_creds, "test-project")
        c = DataplexGlossaryClient(config)
    c._session = MagicMock()
    return c


class TestGetEntry:

    def test_returns_entry_on_200(self, client):
        client._session.request.return_value = FakeResponse(
            200, {"name": "projects/.../terms/revenue"}
        )
        result = client.get_entry("projects/.../terms/revenue")
        assert result is not None
        assert result["name"] == "projects/.../terms/revenue"

    def test_returns_none_on_404(self, client):
        client._session.request.return_value = FakeResponse(404)
        result = client.get_entry("projects/.../terms/nonexistent")
        assert result is None

    def test_raises_on_403(self, client):
        client._session.request.return_value = FakeResponse(403, text="Forbidden")
        with pytest.raises(DataplexSyncError) as exc_info:
            client.get_entry("projects/.../terms/x")
        assert exc_info.value.status_code == 403


class TestCreateEntry:

    def test_returns_created_entry(self, client):
        client._session.request.return_value = FakeResponse(
            201, {"name": "projects/.../terms/new-term"}
        )
        result = client.create_entry("entry-group", "new-term", {"entryType": "..."})
        assert result["name"] == "projects/.../terms/new-term"

    def test_raises_on_409(self, client):
        client._session.request.return_value = FakeResponse(409, text="Already exists")
        with pytest.raises(DataplexSyncError) as exc_info:
            client.create_entry("entry-group", "existing", {"entryType": "..."})
        assert exc_info.value.status_code == 409


class TestUpsertEntry:

    def test_creates_when_not_exists(self, client):
        """GET → 404, then POST → 201."""
        client._session.request.side_effect = [
            FakeResponse(404),                                      # GET
            FakeResponse(201, {"name": "projects/.../terms/new"}),  # POST
        ]
        action, result = client.upsert_entry(
            "entry-name", "entry-group", "new", {"entryType": "..."}
        )
        assert action == "created"

    def test_updates_when_exists(self, client):
        """GET → 200, then PATCH → 200."""
        client._session.request.side_effect = [
            FakeResponse(200, {"name": "projects/.../terms/existing"}),  # GET
            FakeResponse(200, {"name": "projects/.../terms/existing"}),  # PATCH
        ]
        action, result = client.upsert_entry(
            "entry-name", "entry-group", "existing", {"entryType": "..."}
        )
        assert action == "updated"

    def test_handles_race_condition_409(self, client):
        """GET → 404, POST → 409 (race), then PATCH → 200."""
        client._session.request.side_effect = [
            FakeResponse(404),                                       # GET
            FakeResponse(409, text="Already exists"),                 # POST
            FakeResponse(200, {"name": "projects/.../terms/raced"}), # PATCH
        ]
        action, result = client.upsert_entry(
            "entry-name", "entry-group", "raced", {"entryType": "..."}
        )
        assert action == "updated"


class TestAdaptiveBackoff:
    """Test that 429 responses trigger backoff and recovery."""

    def test_backoff_increases_on_429(self, client):
        """First 429 should increase backoff delay."""
        client._session.request.side_effect = [
            FakeResponse(429),  # first attempt
            FakeResponse(200, {"ok": True}),  # retry after backoff
        ]
        with patch("knowledge_extraction.ontology.sync.client.time.sleep"):
            resp = client._request("GET", "https://example.com")
        assert resp.status_code == 200
        assert client._backoff_delay > 0

    def test_backoff_decreases_on_success(self, client):
        """Success after backoff should reduce delay."""
        client._backoff_delay = 4.0
        client._session.request.return_value = FakeResponse(200, {})
        with patch("knowledge_extraction.ontology.sync.client.time.sleep"):
            client._request("GET", "https://example.com")
        assert client._backoff_delay < 4.0

    def test_raises_on_double_429(self, client):
        """Two consecutive 429s should raise."""
        client._session.request.side_effect = [
            FakeResponse(429),  # first attempt
            FakeResponse(429),  # retry also 429
        ]
        with patch("knowledge_extraction.ontology.sync.client.time.sleep"):
            with pytest.raises(DataplexSyncError) as exc_info:
                client._request("GET", "https://example.com")
        assert exc_info.value.status_code == 429


class TestEntryLinkOperations:

    def test_create_entry_link_success(self, client):
        client._session.request.return_value = FakeResponse(
            200, {"name": "projects/.../entryLinks/syn-1"}
        )
        result = client.create_entry_link(
            "entry-name", "link-id", "synonym", "target-entry"
        )
        assert result is not None

    def test_create_entry_link_409_returns_none(self, client):
        client._session.request.return_value = FakeResponse(409)
        result = client.create_entry_link(
            "entry-name", "link-id", "synonym", "target-entry"
        )
        assert result is None

    def test_list_entry_links_pagination(self, client):
        """Multi-page response should aggregate all links."""
        client._session.request.side_effect = [
            FakeResponse(200, {
                "entryLinks": [{"name": "link1"}],
                "nextPageToken": "tok2",
            }),
            FakeResponse(200, {
                "entryLinks": [{"name": "link2"}],
            }),
        ]
        links = client.list_entry_links("entry-name")
        assert len(links) == 2

    def test_list_entry_links_404(self, client):
        client._session.request.return_value = FakeResponse(404)
        links = client.list_entry_links("entry-name")
        assert links == []

    def test_delete_entry_link(self, client):
        client._session.request.return_value = FakeResponse(200)
        assert client.delete_entry_link("link-name") is True

    def test_delete_entry_link_404(self, client):
        """Deleting an already-gone link is fine."""
        client._session.request.return_value = FakeResponse(404)
        assert client.delete_entry_link("link-name") is True


class TestCheckConnectivity:

    def test_connectivity_ok(self, client):
        client._session.request.return_value = FakeResponse(
            200, {"name": "projects/.../glossaries/gl"}
        )
        result = client.check_connectivity()
        assert result["ok"] is True
        assert "gl" in result["glossaries"]

    def test_connectivity_glossary_not_found(self, client):
        client._session.request.return_value = FakeResponse(404)
        result = client.check_connectivity()
        assert result["ok"] is False
