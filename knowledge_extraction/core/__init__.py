"""
Core abstractions and interfaces for the knowledge extraction platform.
"""

from knowledge_extraction.core.models import (
    ExtractedEntity,
    ExtractedRelationship,
    ExtractionMetadata,
)
from knowledge_extraction.core.plugin_base import KnowledgeExtractorPlugin
from knowledge_extraction.core.storage_adapter import GraphStorageAdapter
from knowledge_extraction.core.exceptions import (
    KnowledgeExtractionException,
    PluginException,
    ConnectionException,
    ExtractionException,
    StorageException,
    ValidationException,
)

__all__ = [
    # Models
    "ExtractedEntity",
    "ExtractedRelationship",
    "ExtractionMetadata",
    # Interfaces
    "KnowledgeExtractorPlugin",
    "GraphStorageAdapter",
    # Exceptions
    "KnowledgeExtractionException",
    "PluginException",
    "ConnectionException",
    "ExtractionException",
    "StorageException",
    "ValidationException",
]
