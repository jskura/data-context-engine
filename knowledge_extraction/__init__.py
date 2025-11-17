"""
Knowledge Extraction Platform

A modular, plugin-based system for extracting knowledge from multiple sources
and building a comprehensive knowledge graph.
"""

__version__ = "0.1.0"
__author__ = "Context Engine Team"

from knowledge_extraction.core.models import ExtractedEntity, ExtractedRelationship
from knowledge_extraction.core.plugin_base import KnowledgeExtractorPlugin

__all__ = [
    "ExtractedEntity",
    "ExtractedRelationship",
    "KnowledgeExtractorPlugin",
]
