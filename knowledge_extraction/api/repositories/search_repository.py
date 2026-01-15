"""
Search repository for full-text and advanced search in the knowledge graph.

This repository handles search queries with CRITICAL query sanitization to
prevent Cypher injection attacks via full-text search.

SECURITY NOTE:
    Neo4j full-text search uses Lucene syntax which has special characters
    that could be exploited. All user input MUST be sanitized before use.
"""

import re
import time
from typing import List, Dict, Any, Optional, Tuple

from ..storage_async import AsyncNeo4jAdapter
from ..models.requests import SearchRequest, AdvancedSearchRequest
from ..models.responses import EntityResponse, SearchResultItem
from ...utils.logging import get_logger


class SearchRepository:
    """
    Repository for search operations.

    Handles full-text search and advanced filtering with mandatory query
    sanitization for security.

    Design Notes:
        - ALL search queries are sanitized (prevents injection)
        - Uses Neo4j full-text index if available, falls back to CONTAINS
        - Returns relevance scores for ranking
        - Limits query length and result count
    """

    # Lucene special characters that need escaping/removal
    LUCENE_SPECIAL_CHARS = r'[+\-&|!(){}\[\]^"~*?:\\]'

    # Maximum query length (after sanitization)
    MAX_QUERY_LENGTH = 500

    def __init__(self, storage: AsyncNeo4jAdapter):
        """
        Initialize repository.

        Args:
            storage: Async Neo4j adapter for query execution
        """
        self._storage = storage
        self._logger = get_logger(__name__)

    async def full_text_search(
        self,
        query: str,
        entity_types: Optional[List[str]] = None,
        limit: int = 50,
        fuzzy: bool = False
    ) -> Tuple[List[SearchResultItem], int]:
        """
        Perform full-text search across entities.

        CRITICAL: Query is sanitized to prevent Cypher injection.

        Args:
            query: Search query string (will be sanitized)
            entity_types: Optional filter for entity types
            limit: Maximum results to return
            fuzzy: Enable fuzzy matching (slower)

        Returns:
            Tuple of (results, took_ms)
            - results: List of SearchResultItem with scores
            - took_ms: Query execution time in milliseconds

        Raises:
            ValueError: If query is empty after sanitization
            StorageException: If query fails
        """
        start_time = time.time()

        # CRITICAL: Sanitize query to prevent injection
        sanitized_query = self._sanitize_search_query(query)

        self._logger.debug(
            f"Full-text search",
            extra={
                "original_query": query,
                "sanitized_query": sanitized_query,
                "entity_types": entity_types,
                "fuzzy": fuzzy
            }
        )

        # Build entity type filter
        type_filter = ""
        params: Dict[str, Any] = {"limit": limit}

        if entity_types:
            type_filter = "AND node.entity_type IN $entity_types"
            params["entity_types"] = entity_types

        # Try full-text index first (if it exists)
        # If full-text index doesn't exist, fall back to CONTAINS search
        try:
            search_query = f"""
                CALL db.index.fulltext.queryNodes(
                    'entity_search_index',
                    $query
                ) YIELD node, score
                WHERE 1=1 {type_filter}
                RETURN node, score, ['name', 'description'] as matched_fields
                ORDER BY score DESC
                LIMIT $limit
            """
            params["query"] = sanitized_query + ("~" if fuzzy else "")

            results = await self._storage.execute_query(search_query, params)

        except Exception as e:
            # Full-text index doesn't exist or query failed
            # Fall back to CONTAINS search
            self._logger.warning(
                f"Full-text search failed, falling back to CONTAINS: {e}"
            )
            results = await self._fallback_search(
                sanitized_query,
                entity_types,
                limit
            )

        # Convert to SearchResultItem
        search_results = []
        for record in results:
            node = record["node"]
            score = record.get("score", 0.5)
            matched_fields = record.get("matched_fields", ["name"])

            # Normalize score to 0-1 range
            # Neo4j full-text scores are typically 0-5, normalize them
            normalized_score = min(score / 5.0, 1.0) if score > 1.0 else score

            entity = self._node_to_entity(node)
            search_results.append(
                SearchResultItem(
                    entity=entity,
                    score=normalized_score,
                    matched_fields=matched_fields
                )
            )

        took_ms = int((time.time() - start_time) * 1000)
        return search_results, took_ms

    async def advanced_search(
        self,
        request: AdvancedSearchRequest
    ) -> Tuple[List[EntityResponse], int]:
        """
        Perform advanced search with multiple filter criteria.

        Combines multiple filters with AND logic. More precise than
        full-text search.

        Args:
            request: Advanced search request with filters

        Returns:
            Tuple of (results, took_ms)

        Raises:
            StorageException: If query fails
        """
        start_time = time.time()

        # Build WHERE clauses dynamically
        where_clauses = ["1=1"]
        params: Dict[str, Any] = {"limit": request.limit}

        if request.name:
            # Sanitize name search
            sanitized_name = self._sanitize_search_query(request.name)
            where_clauses.append("toLower(n.name) CONTAINS toLower($name)")
            params["name"] = sanitized_name

        if request.description:
            sanitized_desc = self._sanitize_search_query(request.description)
            where_clauses.append("toLower(n.description) CONTAINS toLower($description)")
            params["description"] = sanitized_desc

        if request.entity_types:
            entity_types = [et.value for et in request.entity_types]
            where_clauses.append("n.entity_type IN $entity_types")
            params["entity_types"] = entity_types

        if request.properties:
            # Match specific properties (exact match)
            for key, value in request.properties.items():
                # Sanitize property key to prevent injection
                safe_key = re.sub(r'[^a-zA-Z0-9_]', '', key)
                where_clauses.append(f"n.{safe_key} = ${safe_key}")
                params[safe_key] = value

        if request.has_relationship:
            # Entity has at least one relationship of this type
            rel_type = request.has_relationship.value
            where_clauses.append(
                f"EXISTS {{ MATCH (n)-[r:{rel_type}]-() }}"
            )

        where_clause = " AND ".join(where_clauses)

        query = f"""
            MATCH (n:Entity)
            WHERE {where_clause}
            RETURN n
            ORDER BY n.name
            LIMIT $limit
        """

        self._logger.debug(
            f"Advanced search",
            extra={"filters": request.model_dump(), "query": query}
        )

        results = await self._storage.execute_query(query, params)

        # Convert to EntityResponse
        entities = []
        for record in results:
            node = record.get("n")
            if node:
                entities.append(self._node_to_entity(node))

        took_ms = int((time.time() - start_time) * 1000)
        return entities, took_ms

    async def _fallback_search(
        self,
        query: str,
        entity_types: Optional[List[str]],
        limit: int
    ) -> List[Dict[str, Any]]:
        """
        Fallback search using CONTAINS (when full-text index unavailable).

        Args:
            query: Sanitized search query
            entity_types: Optional entity type filter
            limit: Max results

        Returns:
            List of result records with node and score
        """
        type_filter = ""
        params: Dict[str, Any] = {"query": query.lower(), "limit": limit}

        if entity_types:
            type_filter = "AND n.entity_type IN $entity_types"
            params["entity_types"] = entity_types

        fallback_query = f"""
            MATCH (n:Entity)
            WHERE (toLower(n.name) CONTAINS $query
                   OR toLower(n.description) CONTAINS $query)
            {type_filter}
            RETURN n as node,
                   CASE
                       WHEN toLower(n.name) = $query THEN 1.0
                       WHEN toLower(n.name) CONTAINS $query THEN 0.8
                       WHEN toLower(n.description) CONTAINS $query THEN 0.6
                       ELSE 0.5
                   END as score,
                   CASE
                       WHEN toLower(n.name) CONTAINS $query THEN ['name']
                       ELSE ['description']
                   END as matched_fields
            ORDER BY score DESC, n.name
            LIMIT $limit
        """

        return await self._storage.execute_query(fallback_query, params)

    def _sanitize_search_query(self, query: str) -> str:
        """
        Sanitize search query to prevent Cypher injection.

        CRITICAL SECURITY FUNCTION.

        Removes Lucene special characters that could be used for injection:
        - Operators: +, -, &, |, !, ~, ^
        - Wildcards: *, ?
        - Grouping: (), [], {}
        - Escaping: \\
        - Quoting: "

        Args:
            query: Raw user input

        Returns:
            Sanitized query string

        Raises:
            ValueError: If query is empty after sanitization
        """
        if not query or not query.strip():
            raise ValueError("Search query cannot be empty")

        # Remove Lucene special characters
        sanitized = re.sub(self.LUCENE_SPECIAL_CHARS, '', query)

        # Limit length
        sanitized = sanitized[:self.MAX_QUERY_LENGTH]

        # Trim whitespace
        sanitized = sanitized.strip()

        # Collapse multiple spaces
        sanitized = re.sub(r'\s+', ' ', sanitized)

        if not sanitized:
            raise ValueError("Search query cannot be empty after sanitization")

        self._logger.debug(
            f"Sanitized search query",
            extra={"original": query, "sanitized": sanitized}
        )

        return sanitized

    def _serialize_value(self, value: Any) -> Any:
        """
        Serialize Neo4j types to JSON-compatible Python types.

        Args:
            value: Any value from Neo4j

        Returns:
            JSON-serializable value
        """
        from datetime import datetime

        if value is None:
            return None
        if isinstance(value, (str, int, float, bool)):
            return value
        if isinstance(value, datetime):
            return value.isoformat()
        if hasattr(value, 'isoformat'):
            # Handle Neo4j DateTime, Date, Time types
            return value.isoformat()
        if isinstance(value, (list, tuple)):
            return [self._serialize_value(v) for v in value]
        if isinstance(value, dict):
            return {k: self._serialize_value(v) for k, v in value.items()}
        # Fallback: convert to string
        return str(value)

    def _node_to_entity(self, node: Dict[str, Any]) -> EntityResponse:
        """
        Convert Neo4j node to EntityResponse model.

        Args:
            node: Neo4j node dictionary

        Returns:
            EntityResponse model
        """
        canonical_id = node.get("canonical_id", node.get("id", ""))
        entity_type = node.get("entity_type", "unknown")
        name = node.get("name", "")
        source_system = node.get("source_system", "unknown")
        extracted_at = node.get("extracted_at", "")

        # Use _serialize_value to handle Neo4j DateTime and other types
        extracted_at = self._serialize_value(extracted_at)
        if not extracted_at:
            extracted_at = ""

        # Extract custom properties
        # Use _serialize_value to handle Neo4j DateTime and other types
        core_fields = {
            "canonical_id", "id", "entity_type", "name",
            "source_system", "extracted_at", "last_updated"
        }
        properties = {
            k: self._serialize_value(v) for k, v in node.items()
            if k not in core_fields and not k.startswith("_")
        }

        return EntityResponse(
            canonical_id=canonical_id,
            entity_type=entity_type,
            name=name,
            source_system=source_system,
            extracted_at=extracted_at,
            properties=properties
        )
