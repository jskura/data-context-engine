"""
Storage adapters for graph databases.

This package provides concrete implementations of the GraphStorageAdapter
interface for various graph databases.
"""

from .neo4j_adapter import Neo4jAdapter

__all__ = ["Neo4jAdapter"]
