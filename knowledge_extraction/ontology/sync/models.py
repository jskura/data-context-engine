"""
Data models for the Dataplex Glossary Sync system.

SyncConfig is loaded from config/plugins.yaml (sync.dataplex section).
SyncStatus, SyncReport, and SyncItemResult track runtime state in Neo4j.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional


class SyncStatus(str, Enum):
    """Sync state for ontology entities."""

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    SYNCED = "synced"
    MODIFIED = "modified"
    FAILED = "failed"


@dataclass
class SyncConfig:
    """Static sync configuration loaded from plugins.yaml.

    Parsed from the sync.dataplex section by ConfigLoader.
    """

    project_id: str
    location: str
    auth_method: str = "adc"
    credentials_path: Optional[str] = None
    glossary_mapping: Dict[str, str] = field(default_factory=dict)
    max_backoff_seconds: int = 30
    max_sync_runs: int = 20

    @property
    def base_path(self) -> str:
        return f"projects/{self.project_id}/locations/{self.location}"

    def glossary_path(self, dataplex_glossary_id: str) -> str:
        return f"{self.base_path}/glossaries/{dataplex_glossary_id}"

    def entry_group_path(self) -> str:
        return f"{self.base_path}/entryGroups/@dataplex/entries"

    def get_target_glossary_id(self, editor_glossary_id: str) -> Optional[str]:
        """Resolve editor glossary ID to Dataplex glossary ID."""
        return self.glossary_mapping.get(editor_glossary_id)

    def build_entry_name(self, dataplex_glossary_id: str, entity_type: str, entity_id: str) -> str:
        """Build full Dataplex entry resource name."""
        gpath = self.glossary_path(dataplex_glossary_id)
        if entity_type == "term":
            path = f"{gpath}/terms/{entity_id}"
        elif entity_type == "category":
            path = f"{gpath}/categories/{entity_id}"
        else:
            path = gpath
        return f"{self.entry_group_path()}/{path}"

    @classmethod
    def from_yaml_dict(cls, data: Dict[str, Any]) -> "SyncConfig":
        """Parse from the sync.dataplex section of plugins.yaml."""
        return cls(
            project_id=data["project_id"],
            location=data.get("location", "us-central1"),
            auth_method=data.get("auth_method", "adc"),
            credentials_path=data.get("credentials_path"),
            glossary_mapping=data.get("glossary_mapping", {}),
            max_backoff_seconds=data.get("max_backoff_seconds", 30),
            max_sync_runs=data.get("max_sync_runs", 20),
        )


@dataclass
class SyncItemResult:
    """Result for a single entity or relationship sync operation."""

    entity_id: str
    action: str  # "created", "updated", "skipped", "failed"
    dataplex_entry_name: Optional[str] = None
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "entity_id": self.entity_id,
            "action": self.action,
            "dataplex_entry_name": self.dataplex_entry_name,
            "error": self.error,
        }


@dataclass
class SyncReport:
    """Summary of a sync run. Persisted as SYNC_RUN node in Neo4j."""

    run_id: str
    glossary_id: str
    started_at: datetime
    completed_at: Optional[datetime] = None
    status: str = "in_progress"
    terms_created: int = 0
    terms_updated: int = 0
    terms_failed: int = 0
    categories_created: int = 0
    categories_updated: int = 0
    categories_failed: int = 0
    relationships_synced: int = 0
    relationships_skipped: int = 0
    relationships_failed: int = 0
    items: List[SyncItemResult] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    def record_entity(self, entity_type: str, action: str):
        """Increment counters based on entity type and action."""
        if entity_type == "term":
            if action == "created":
                self.terms_created += 1
            elif action == "updated":
                self.terms_updated += 1
            elif action == "failed":
                self.terms_failed += 1
        elif entity_type == "category":
            if action == "created":
                self.categories_created += 1
            elif action == "updated":
                self.categories_updated += 1
            elif action == "failed":
                self.categories_failed += 1

    def record_relationship(self, action: str):
        if action == "synced":
            self.relationships_synced += 1
        elif action == "skipped":
            self.relationships_skipped += 1
        elif action == "failed":
            self.relationships_failed += 1

    def finalize(self, status: Optional[str] = None):
        """Set completion timestamp and compute final status."""
        self.completed_at = datetime.utcnow()
        if status:
            self.status = status
        elif self.errors:
            has_successes = (
                self.terms_created + self.terms_updated
                + self.categories_created + self.categories_updated
                + self.relationships_synced
            ) > 0
            self.status = "partial" if has_successes else "failed"
        else:
            self.status = "success"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "run_id": self.run_id,
            "glossary_id": self.glossary_id,
            "started_at": self.started_at.isoformat(),
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "status": self.status,
            "terms_created": self.terms_created,
            "terms_updated": self.terms_updated,
            "terms_failed": self.terms_failed,
            "categories_created": self.categories_created,
            "categories_updated": self.categories_updated,
            "categories_failed": self.categories_failed,
            "relationships_synced": self.relationships_synced,
            "relationships_skipped": self.relationships_skipped,
            "relationships_failed": self.relationships_failed,
            "errors": self.errors,
            "warnings": self.warnings,
        }
