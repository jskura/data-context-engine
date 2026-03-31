"""
Unit tests for sync/models.py — SyncStatus, SyncConfig, SyncReport.
"""

import pytest
from datetime import datetime

from knowledge_extraction.ontology.sync.models import (
    SyncConfig,
    SyncItemResult,
    SyncReport,
    SyncStatus,
)


class TestSyncStatus:
    """Tests for SyncStatus enum."""

    def test_all_values(self):
        assert SyncStatus.PENDING.value == "pending"
        assert SyncStatus.APPROVED.value == "approved"
        assert SyncStatus.REJECTED.value == "rejected"
        assert SyncStatus.SYNCED.value == "synced"
        assert SyncStatus.MODIFIED.value == "modified"
        assert SyncStatus.FAILED.value == "failed"

    def test_string_comparison(self):
        """SyncStatus is str-enum, should compare with plain strings."""
        assert SyncStatus.PENDING == "pending"
        assert SyncStatus.SYNCED == "synced"


class TestSyncConfig:
    """Tests for SyncConfig."""

    @pytest.fixture
    def config(self):
        return SyncConfig(
            project_id="my-project",
            location="us-central1",
            glossary_mapping={"editor-gl": "dataplex-gl"},
        )

    def test_base_path(self, config):
        assert config.base_path == "projects/my-project/locations/us-central1"

    def test_glossary_path(self, config):
        assert config.glossary_path("dataplex-gl") == (
            "projects/my-project/locations/us-central1/glossaries/dataplex-gl"
        )

    def test_entry_group_path(self, config):
        assert config.entry_group_path() == (
            "projects/my-project/locations/us-central1/entryGroups/@dataplex/entries"
        )

    def test_build_entry_name_term(self, config):
        name = config.build_entry_name("dataplex-gl", "term", "revenue")
        assert "entryGroups/@dataplex/entries" in name
        assert "glossaries/dataplex-gl/terms/revenue" in name

    def test_build_entry_name_category(self, config):
        name = config.build_entry_name("dataplex-gl", "category", "finance")
        assert "glossaries/dataplex-gl/categories/finance" in name

    def test_build_entry_name_glossary(self, config):
        name = config.build_entry_name("dataplex-gl", "glossary", "")
        assert "glossaries/dataplex-gl" in name
        assert "/terms/" not in name
        assert "/categories/" not in name

    def test_get_target_glossary_id(self, config):
        assert config.get_target_glossary_id("editor-gl") == "dataplex-gl"
        assert config.get_target_glossary_id("unknown") is None

    def test_from_yaml_dict(self):
        data = {
            "project_id": "proj-123",
            "location": "europe-west1",
            "auth_method": "service_account",
            "credentials_path": "/tmp/sa.json",
            "glossary_mapping": {"a": "b"},
            "max_backoff_seconds": 60,
            "max_sync_runs": 50,
        }
        config = SyncConfig.from_yaml_dict(data)
        assert config.project_id == "proj-123"
        assert config.location == "europe-west1"
        assert config.auth_method == "service_account"
        assert config.credentials_path == "/tmp/sa.json"
        assert config.glossary_mapping == {"a": "b"}
        assert config.max_backoff_seconds == 60
        assert config.max_sync_runs == 50

    def test_from_yaml_dict_defaults(self):
        data = {"project_id": "proj"}
        config = SyncConfig.from_yaml_dict(data)
        assert config.location == "us-central1"
        assert config.auth_method == "adc"
        assert config.credentials_path is None
        assert config.glossary_mapping == {}
        assert config.max_backoff_seconds == 30
        assert config.max_sync_runs == 20


class TestSyncReport:
    """Tests for SyncReport aggregation and finalization."""

    @pytest.fixture
    def report(self):
        return SyncReport(
            run_id="run-1",
            glossary_id="test-glossary",
            started_at=datetime(2026, 3, 24, 10, 0, 0),
        )

    def test_record_entity_term(self, report):
        report.record_entity("term", "created")
        report.record_entity("term", "updated")
        report.record_entity("term", "failed")
        assert report.terms_created == 1
        assert report.terms_updated == 1
        assert report.terms_failed == 1

    def test_record_entity_category(self, report):
        report.record_entity("category", "created")
        report.record_entity("category", "updated")
        assert report.categories_created == 1
        assert report.categories_updated == 1

    def test_record_relationship(self, report):
        report.record_relationship("synced")
        report.record_relationship("synced")
        report.record_relationship("skipped")
        report.record_relationship("failed")
        assert report.relationships_synced == 2
        assert report.relationships_skipped == 1
        assert report.relationships_failed == 1

    def test_finalize_success(self, report):
        report.record_entity("term", "created")
        report.finalize()
        assert report.status == "success"
        assert report.completed_at is not None

    def test_finalize_partial(self, report):
        report.record_entity("term", "created")
        report.errors.append("some error")
        report.finalize()
        assert report.status == "partial"

    def test_finalize_failed(self, report):
        report.errors.append("everything broke")
        report.finalize()
        assert report.status == "failed"

    def test_finalize_explicit_status(self, report):
        report.finalize("failed")
        assert report.status == "failed"

    def test_to_dict(self, report):
        report.record_entity("term", "created")
        report.finalize()
        d = report.to_dict()
        assert d["run_id"] == "run-1"
        assert d["glossary_id"] == "test-glossary"
        assert d["terms_created"] == 1
        assert d["status"] == "success"
        assert d["started_at"] is not None
        assert d["completed_at"] is not None


class TestSyncItemResult:
    """Tests for SyncItemResult."""

    def test_to_dict(self):
        item = SyncItemResult(
            entity_id="revenue",
            action="created",
            dataplex_entry_name="projects/.../terms/revenue",
        )
        d = item.to_dict()
        assert d["entity_id"] == "revenue"
        assert d["action"] == "created"
        assert d["dataplex_entry_name"] == "projects/.../terms/revenue"
        assert d["error"] is None

    def test_failed_item(self):
        item = SyncItemResult(
            entity_id="bad-term",
            action="failed",
            error="403 Forbidden",
        )
        d = item.to_dict()
        assert d["action"] == "failed"
        assert d["error"] == "403 Forbidden"
