"""
Dataplex Glossary Sync — live push-based synchronization to Google Cloud Dataplex.

Replaces the offline NDJSON exporter with a REST API sync that handles
glossaries, categories, terms, and EntryLink relationships (synonyms,
related terms, definitions).

Configuration lives in config/plugins.yaml under the sync.dataplex section.
Runtime state (sync_status, history) lives in Neo4j.
"""

from .models import SyncStatus, SyncConfig, SyncReport, SyncItemResult
from .mapper import DataplexMapper
from .client import DataplexGlossaryClient
from .engine import SyncEngine
from .entrylinks import EntryLinkSyncer

__all__ = [
    "SyncStatus",
    "SyncConfig",
    "SyncReport",
    "SyncItemResult",
    "DataplexMapper",
    "DataplexGlossaryClient",
    "SyncEngine",
    "EntryLinkSyncer",
]
