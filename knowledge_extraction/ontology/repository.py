"""
Repository layer for ontology CRUD operations.

This module provides data access methods for creating, reading, updating,
and deleting ontology entities (glossaries, categories, terms) in Neo4j.

Design Notes:
- All operations use parameterized Cypher queries for security
- Entities are stored with entity_type labels for filtering
- Relationships use the standard RelationshipType values
- Version numbers enable optimistic locking
- Supports both sync and async operations via storage adapter
"""

from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime

from .models import (
    OntologyGlossary,
    OntologyCategory,
    OntologyTerm,
    OntologyRelationship,
    OntologySourceType,
)
from .exceptions import (
    OntologyNotFoundError,
    OntologyDuplicateError,
    OntologyConcurrencyError,
)
from ..utils.logging import get_logger


class OntologyRepository:
    """
    Repository for ontology CRUD operations in Neo4j.

    Provides methods for creating, reading, updating, and deleting
    glossaries, categories, terms, and their relationships.

    All operations are performed using the provided storage adapter,
    which handles connection pooling and query execution.

    Example:
        >>> from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
        >>> adapter = Neo4jAdapter(config)
        >>> repo = OntologyRepository(adapter)
        >>> glossary = repo.create_glossary(OntologyGlossary(...))
    """

    def __init__(self, storage):
        """
        Initialize repository.

        Args:
            storage: Neo4j storage adapter (sync or async)
        """
        self._storage = storage
        self._logger = get_logger(__name__)

    # =========================================================================
    # Glossary Operations
    # =========================================================================

    def create_glossary(self, glossary: OntologyGlossary) -> OntologyGlossary:
        """
        Create a new glossary.

        Args:
            glossary: Glossary to create.

        Returns:
            Created glossary with populated metadata.

        Raises:
            OntologyDuplicateError: If glossary ID already exists.
        """
        # Check for existing
        existing = self.get_glossary(glossary.id)
        if existing:
            raise OntologyDuplicateError("glossary", glossary.id)

        # Prepare properties
        props = glossary.to_dict()
        props["entity_type"] = "glossary"
        props["canonical_id"] = self._make_glossary_canonical_id(glossary.id)

        query = """
            CREATE (g:Entity:OntologyGlossary $props)
            RETURN g
        """

        self._logger.info(f"Creating glossary: {glossary.id}")
        self._storage.execute_write(query, {"props": props})

        return glossary

    def get_glossary(self, glossary_id: str) -> Optional[OntologyGlossary]:
        """
        Get a glossary by ID.

        Args:
            glossary_id: Glossary ID.

        Returns:
            Glossary if found, None otherwise.
        """
        query = """
            MATCH (g:Entity {entity_type: 'glossary', id: $glossary_id})
            RETURN g
        """

        results = self._storage.execute_read(query, {"glossary_id": glossary_id})

        if not results:
            return None

        node = results[0].get("g")
        if not node:
            return None

        return self._node_to_glossary(dict(node))

    def list_glossaries(
        self,
        offset: int = 0,
        limit: int = 100,
        name_contains: Optional[str] = None,
    ) -> Tuple[List[OntologyGlossary], int]:
        """
        List all glossaries with pagination.

        Args:
            offset: Pagination offset.
            limit: Maximum results to return.
            name_contains: Optional name filter.

        Returns:
            Tuple of (glossaries, total_count).
        """
        where_clauses = ["g.entity_type = 'glossary'"]
        params: Dict[str, Any] = {"offset": offset, "limit": limit}

        if name_contains:
            where_clauses.append("toLower(g.display_name) CONTAINS toLower($name_contains)")
            params["name_contains"] = name_contains

        where_clause = " AND ".join(where_clauses)

        count_query = f"""
            MATCH (g:Entity)
            WHERE {where_clause}
            RETURN count(g) as total
        """

        data_query = f"""
            MATCH (g:Entity)
            WHERE {where_clause}
            RETURN g
            ORDER BY g.display_name ASC
            SKIP $offset
            LIMIT $limit
        """

        count_results = self._storage.execute_read(count_query, params)
        total = count_results[0]["total"] if count_results else 0

        data_results = self._storage.execute_read(data_query, params)

        glossaries = []
        for record in data_results:
            node = record.get("g")
            if node:
                glossaries.append(self._node_to_glossary(dict(node)))

        return glossaries, total

    def update_glossary(
        self,
        glossary_id: str,
        updates: Dict[str, Any],
        expected_version: Optional[int] = None,
    ) -> OntologyGlossary:
        """
        Update a glossary.

        Args:
            glossary_id: Glossary ID.
            updates: Dictionary of fields to update.
            expected_version: Optional version for optimistic locking.

        Returns:
            Updated glossary.

        Raises:
            OntologyNotFoundError: If glossary not found.
            OntologyConcurrencyError: If version mismatch.
        """
        # Get current glossary
        current = self.get_glossary(glossary_id)
        if not current:
            raise OntologyNotFoundError("glossary", glossary_id)

        # Check version if provided
        if expected_version is not None and current.version != expected_version:
            raise OntologyConcurrencyError(
                "glossary", glossary_id, expected_version, current.version
            )

        # Prepare updates
        updates["updated_at"] = datetime.utcnow().isoformat()
        updates["version"] = current.version + 1

        # If imported and being modified, change source_type
        if current.source_type == OntologySourceType.IMPORTED:
            updates["source_type"] = OntologySourceType.MODIFIED.value

        # Build SET clause
        set_parts = [f"g.{key} = ${key}" for key in updates.keys()]
        set_clause = ", ".join(set_parts)

        query = f"""
            MATCH (g:Entity {{entity_type: 'glossary', id: $glossary_id}})
            SET {set_clause}
            RETURN g
        """

        params = {"glossary_id": glossary_id, **updates}

        self._logger.info(f"Updating glossary: {glossary_id}")
        results = self._storage.execute_write(query, params)

        if not results:
            raise OntologyNotFoundError("glossary", glossary_id)

        return self._node_to_glossary(dict(results[0]["g"]))

    def delete_glossary(self, glossary_id: str) -> bool:
        """
        Delete a glossary and all its contents.

        Args:
            glossary_id: Glossary ID.

        Returns:
            True if deleted, False if not found.
        """
        # Delete all related entities (categories, terms) first
        # using DETACH DELETE to remove relationships
        query = """
            MATCH (g:Entity {entity_type: 'glossary', id: $glossary_id})
            OPTIONAL MATCH (g)-[:CONTAINS*]->(child)
            DETACH DELETE child, g
            RETURN count(g) as deleted
        """

        self._logger.info(f"Deleting glossary: {glossary_id}")
        results = self._storage.execute_write(query, {"glossary_id": glossary_id})

        return results[0]["deleted"] > 0 if results else False

    # =========================================================================
    # Category Operations
    # =========================================================================

    def create_category(self, category: OntologyCategory) -> OntologyCategory:
        """
        Create a new category.

        Args:
            category: Category to create.

        Returns:
            Created category.

        Raises:
            OntologyNotFoundError: If parent glossary/category not found.
            OntologyDuplicateError: If category ID already exists.
        """
        # Check for existing
        existing = self.get_category(category.id)
        if existing:
            raise OntologyDuplicateError("category", category.id)

        # Verify glossary exists
        glossary = self.get_glossary(category.glossary_id)
        if not glossary:
            raise OntologyNotFoundError("glossary", category.glossary_id)

        # Verify parent category if specified
        if category.parent_category_id:
            parent = self.get_category(category.parent_category_id)
            if not parent:
                raise OntologyNotFoundError("category", category.parent_category_id)
            # Set nesting level
            category.nesting_level = parent.nesting_level + 1

        # Prepare properties
        props = category.to_dict()
        props["entity_type"] = "glossary_category"
        props["canonical_id"] = self._make_category_canonical_id(
            category.glossary_id, category.id
        )

        # Create category and relationship in single transaction
        if category.parent_category_id:
            # Link to parent category
            query = """
                MATCH (parent:Entity {entity_type: 'glossary_category', id: $parent_id})
                CREATE (c:Entity:OntologyCategory $props)
                CREATE (parent)-[:CONTAINS]->(c)
                RETURN c
            """
            params = {"parent_id": category.parent_category_id, "props": props}
        else:
            # Link to glossary
            query = """
                MATCH (g:Entity {entity_type: 'glossary', id: $glossary_id})
                CREATE (c:Entity:OntologyCategory $props)
                CREATE (g)-[:CONTAINS]->(c)
                RETURN c
            """
            params = {"glossary_id": category.glossary_id, "props": props}

        self._logger.info(f"Creating category: {category.id}")
        self._storage.execute_write(query, params)

        return category

    def get_category(self, category_id: str) -> Optional[OntologyCategory]:
        """
        Get a category by ID.

        Args:
            category_id: Category ID.

        Returns:
            Category if found, None otherwise.
        """
        query = """
            MATCH (c:Entity {entity_type: 'glossary_category', id: $category_id})
            RETURN c
        """

        results = self._storage.execute_read(query, {"category_id": category_id})

        if not results:
            return None

        node = results[0].get("c")
        if not node:
            return None

        return self._node_to_category(dict(node))

    def list_categories(
        self,
        glossary_id: str,
        parent_category_id: Optional[str] = None,
        offset: int = 0,
        limit: int = 100,
    ) -> Tuple[List[OntologyCategory], int]:
        """
        List categories in a glossary.

        Args:
            glossary_id: Glossary ID.
            parent_category_id: Filter by parent category (None = top-level).
            offset: Pagination offset.
            limit: Maximum results.

        Returns:
            Tuple of (categories, total_count).
        """
        params: Dict[str, Any] = {
            "glossary_id": glossary_id,
            "offset": offset,
            "limit": limit,
        }

        if parent_category_id is not None:
            where_clause = """
                c.entity_type = 'glossary_category'
                AND c.glossary_id = $glossary_id
                AND c.parent_category_id = $parent_category_id
            """
            params["parent_category_id"] = parent_category_id
        else:
            where_clause = """
                c.entity_type = 'glossary_category'
                AND c.glossary_id = $glossary_id
                AND c.parent_category_id IS NULL
            """

        count_query = f"""
            MATCH (c:Entity)
            WHERE {where_clause}
            RETURN count(c) as total
        """

        data_query = f"""
            MATCH (c:Entity)
            WHERE {where_clause}
            RETURN c
            ORDER BY c.display_name ASC
            SKIP $offset
            LIMIT $limit
        """

        count_results = self._storage.execute_read(count_query, params)
        total = count_results[0]["total"] if count_results else 0

        data_results = self._storage.execute_read(data_query, params)

        categories = []
        for record in data_results:
            node = record.get("c")
            if node:
                categories.append(self._node_to_category(dict(node)))

        return categories, total

    def update_category(
        self,
        category_id: str,
        updates: Dict[str, Any],
        expected_version: Optional[int] = None,
    ) -> OntologyCategory:
        """
        Update a category.

        Args:
            category_id: Category ID.
            updates: Dictionary of fields to update.
            expected_version: Optional version for optimistic locking.

        Returns:
            Updated category.

        Raises:
            OntologyNotFoundError: If category not found.
            OntologyConcurrencyError: If version mismatch.
        """
        current = self.get_category(category_id)
        if not current:
            raise OntologyNotFoundError("category", category_id)

        if expected_version is not None and current.version != expected_version:
            raise OntologyConcurrencyError(
                "category", category_id, expected_version, current.version
            )

        updates["updated_at"] = datetime.utcnow().isoformat()
        updates["version"] = current.version + 1

        set_parts = [f"c.{key} = ${key}" for key in updates.keys()]
        set_clause = ", ".join(set_parts)

        query = f"""
            MATCH (c:Entity {{entity_type: 'glossary_category', id: $category_id}})
            SET {set_clause}
            RETURN c
        """

        params = {"category_id": category_id, **updates}

        self._logger.info(f"Updating category: {category_id}")
        results = self._storage.execute_write(query, params)

        if not results:
            raise OntologyNotFoundError("category", category_id)

        return self._node_to_category(dict(results[0]["c"]))

    def delete_category(self, category_id: str) -> bool:
        """
        Delete a category and all its contents.

        Args:
            category_id: Category ID.

        Returns:
            True if deleted, False if not found.
        """
        query = """
            MATCH (c:Entity {entity_type: 'glossary_category', id: $category_id})
            OPTIONAL MATCH (c)-[:CONTAINS*]->(child)
            DETACH DELETE child, c
            RETURN count(c) as deleted
        """

        self._logger.info(f"Deleting category: {category_id}")
        results = self._storage.execute_write(query, {"category_id": category_id})

        return results[0]["deleted"] > 0 if results else False

    def move_category(
        self,
        category_id: str,
        new_parent_id: Optional[str] = None,
    ) -> OntologyCategory:
        """
        Move a category to a new parent.

        Args:
            category_id: Category to move.
            new_parent_id: New parent category ID (None = move to glossary root).

        Returns:
            Updated category.

        Raises:
            OntologyNotFoundError: If category or parent not found.
        """
        category = self.get_category(category_id)
        if not category:
            raise OntologyNotFoundError("category", category_id)

        # Calculate new nesting level
        if new_parent_id:
            new_parent = self.get_category(new_parent_id)
            if not new_parent:
                raise OntologyNotFoundError("category", new_parent_id)
            new_level = new_parent.nesting_level + 1
        else:
            new_level = 0

        # Delete old CONTAINS relationship and create new one
        if new_parent_id:
            query = """
                MATCH (c:Entity {entity_type: 'glossary_category', id: $category_id})
                MATCH (new_parent:Entity {entity_type: 'glossary_category', id: $new_parent_id})
                OPTIONAL MATCH (old_parent)-[r:CONTAINS]->(c)
                DELETE r
                CREATE (new_parent)-[:CONTAINS]->(c)
                SET c.parent_category_id = $new_parent_id,
                    c.nesting_level = $new_level,
                    c.updated_at = $updated_at,
                    c.version = c.version + 1
                RETURN c
            """
            params = {
                "category_id": category_id,
                "new_parent_id": new_parent_id,
                "new_level": new_level,
                "updated_at": datetime.utcnow().isoformat(),
            }
        else:
            query = """
                MATCH (c:Entity {entity_type: 'glossary_category', id: $category_id})
                MATCH (g:Entity {entity_type: 'glossary', id: $glossary_id})
                OPTIONAL MATCH (old_parent)-[r:CONTAINS]->(c)
                DELETE r
                CREATE (g)-[:CONTAINS]->(c)
                SET c.parent_category_id = null,
                    c.nesting_level = 0,
                    c.updated_at = $updated_at,
                    c.version = c.version + 1
                RETURN c
            """
            params = {
                "category_id": category_id,
                "glossary_id": category.glossary_id,
                "updated_at": datetime.utcnow().isoformat(),
            }

        self._logger.info(f"Moving category {category_id} to parent {new_parent_id}")
        results = self._storage.execute_write(query, params)

        if not results:
            raise OntologyNotFoundError("category", category_id)

        return self._node_to_category(dict(results[0]["c"]))

    # =========================================================================
    # Term Operations
    # =========================================================================

    def create_term(self, term: OntologyTerm) -> OntologyTerm:
        """
        Create a new term.

        Args:
            term: Term to create.

        Returns:
            Created term.

        Raises:
            OntologyNotFoundError: If glossary or category not found.
            OntologyDuplicateError: If term ID already exists.
        """
        # Check for existing
        existing = self.get_term(term.id)
        if existing:
            raise OntologyDuplicateError("term", term.id)

        # Verify glossary exists
        glossary = self.get_glossary(term.glossary_id)
        if not glossary:
            raise OntologyNotFoundError("glossary", term.glossary_id)

        # Verify category if specified
        if term.category_id:
            category = self.get_category(term.category_id)
            if not category:
                raise OntologyNotFoundError("category", term.category_id)

        # Prepare properties
        props = term.to_dict()
        props["entity_type"] = "glossary_term"
        props["canonical_id"] = self._make_term_canonical_id(
            term.glossary_id, term.id
        )

        # Create term and relationships
        if term.category_id:
            query = """
                MATCH (c:Entity {entity_type: 'glossary_category', id: $category_id})
                CREATE (t:Entity:OntologyTerm $props)
                CREATE (c)-[:CONTAINS]->(t)
                CREATE (t)-[:CATEGORIZED_IN]->(c)
                RETURN t
            """
            params = {"category_id": term.category_id, "props": props}
        else:
            query = """
                MATCH (g:Entity {entity_type: 'glossary', id: $glossary_id})
                CREATE (t:Entity:OntologyTerm $props)
                CREATE (g)-[:CONTAINS]->(t)
                RETURN t
            """
            params = {"glossary_id": term.glossary_id, "props": props}

        self._logger.info(f"Creating term: {term.id}")
        self._storage.execute_write(query, params)

        return term

    def get_term(self, term_id: str) -> Optional[OntologyTerm]:
        """
        Get a term by ID.

        Args:
            term_id: Term ID.

        Returns:
            Term if found, None otherwise.
        """
        query = """
            MATCH (t:Entity {entity_type: 'glossary_term', id: $term_id})
            RETURN t
        """

        results = self._storage.execute_read(query, {"term_id": term_id})

        if not results:
            return None

        node = results[0].get("t")
        if not node:
            return None

        return self._node_to_term(dict(node))

    def list_terms(
        self,
        glossary_id: str,
        category_id: Optional[str] = None,
        name_contains: Optional[str] = None,
        offset: int = 0,
        limit: int = 100,
    ) -> Tuple[List[OntologyTerm], int]:
        """
        List terms in a glossary.

        Args:
            glossary_id: Glossary ID.
            category_id: Filter by category.
            name_contains: Filter by name.
            offset: Pagination offset.
            limit: Maximum results.

        Returns:
            Tuple of (terms, total_count).
        """
        where_clauses = [
            "t.entity_type = 'glossary_term'",
            "t.glossary_id = $glossary_id",
        ]
        params: Dict[str, Any] = {
            "glossary_id": glossary_id,
            "offset": offset,
            "limit": limit,
        }

        if category_id:
            where_clauses.append("t.category_id = $category_id")
            params["category_id"] = category_id

        if name_contains:
            where_clauses.append("toLower(t.display_name) CONTAINS toLower($name_contains)")
            params["name_contains"] = name_contains

        where_clause = " AND ".join(where_clauses)

        count_query = f"""
            MATCH (t:Entity)
            WHERE {where_clause}
            RETURN count(t) as total
        """

        data_query = f"""
            MATCH (t:Entity)
            WHERE {where_clause}
            RETURN t
            ORDER BY t.display_name ASC
            SKIP $offset
            LIMIT $limit
        """

        count_results = self._storage.execute_read(count_query, params)
        total = count_results[0]["total"] if count_results else 0

        data_results = self._storage.execute_read(data_query, params)

        terms = []
        for record in data_results:
            node = record.get("t")
            if node:
                terms.append(self._node_to_term(dict(node)))

        return terms, total

    def update_term(
        self,
        term_id: str,
        updates: Dict[str, Any],
        expected_version: Optional[int] = None,
    ) -> OntologyTerm:
        """
        Update a term.

        Args:
            term_id: Term ID.
            updates: Dictionary of fields to update.
            expected_version: Optional version for optimistic locking.

        Returns:
            Updated term.

        Raises:
            OntologyNotFoundError: If term not found.
            OntologyConcurrencyError: If version mismatch.
        """
        current = self.get_term(term_id)
        if not current:
            raise OntologyNotFoundError("term", term_id)

        if expected_version is not None and current.version != expected_version:
            raise OntologyConcurrencyError(
                "term", term_id, expected_version, current.version
            )

        updates["updated_at"] = datetime.utcnow().isoformat()
        updates["version"] = current.version + 1

        if current.source_type == OntologySourceType.IMPORTED:
            updates["source_type"] = OntologySourceType.MODIFIED.value

        set_parts = [f"t.{key} = ${key}" for key in updates.keys()]
        set_clause = ", ".join(set_parts)

        query = f"""
            MATCH (t:Entity {{entity_type: 'glossary_term', id: $term_id}})
            SET {set_clause}
            RETURN t
        """

        params = {"term_id": term_id, **updates}

        self._logger.info(f"Updating term: {term_id}")
        results = self._storage.execute_write(query, params)

        if not results:
            raise OntologyNotFoundError("term", term_id)

        return self._node_to_term(dict(results[0]["t"]))

    def delete_term(self, term_id: str) -> bool:
        """
        Delete a term.

        Args:
            term_id: Term ID.

        Returns:
            True if deleted, False if not found.
        """
        query = """
            MATCH (t:Entity {entity_type: 'glossary_term', id: $term_id})
            DETACH DELETE t
            RETURN count(t) as deleted
        """

        self._logger.info(f"Deleting term: {term_id}")
        results = self._storage.execute_write(query, {"term_id": term_id})

        return results[0]["deleted"] > 0 if results else False

    # =========================================================================
    # Relationship Operations
    # =========================================================================

    def add_synonym(self, source_term_id: str, target_term_id: str) -> bool:
        """
        Add a synonym relationship between terms.

        Args:
            source_term_id: Source term ID.
            target_term_id: Target term ID.

        Returns:
            True if created, False if already exists.
        """
        query = """
            MATCH (s:Entity {entity_type: 'glossary_term', id: $source_id})
            MATCH (t:Entity {entity_type: 'glossary_term', id: $target_id})
            MERGE (s)-[r:SYNONYM_OF]-(t)
            ON CREATE SET r.created_at = $created_at
            RETURN r
        """

        params = {
            "source_id": source_term_id,
            "target_id": target_term_id,
            "created_at": datetime.utcnow().isoformat(),
        }

        self._logger.info(f"Adding synonym: {source_term_id} <-> {target_term_id}")
        results = self._storage.execute_write(query, params)

        return len(results) > 0

    def remove_synonym(self, source_term_id: str, target_term_id: str) -> bool:
        """
        Remove a synonym relationship.

        Args:
            source_term_id: Source term ID.
            target_term_id: Target term ID.

        Returns:
            True if removed, False if not found.
        """
        query = """
            MATCH (s:Entity {entity_type: 'glossary_term', id: $source_id})
                  -[r:SYNONYM_OF]-
                  (t:Entity {entity_type: 'glossary_term', id: $target_id})
            DELETE r
            RETURN count(r) as deleted
        """

        params = {"source_id": source_term_id, "target_id": target_term_id}

        self._logger.info(f"Removing synonym: {source_term_id} <-> {target_term_id}")
        results = self._storage.execute_write(query, params)

        return results[0]["deleted"] > 0 if results else False

    def get_synonyms(self, term_id: str) -> List[str]:
        """
        Get all synonym term IDs for a term.

        Args:
            term_id: Term ID.

        Returns:
            List of synonym term IDs.
        """
        query = """
            MATCH (t:Entity {entity_type: 'glossary_term', id: $term_id})
                  -[:SYNONYM_OF]-
                  (syn:Entity {entity_type: 'glossary_term'})
            RETURN syn.id as synonym_id
        """

        results = self._storage.execute_read(query, {"term_id": term_id})

        return [r["synonym_id"] for r in results if r.get("synonym_id")]

    def add_related_term(self, source_term_id: str, target_term_id: str) -> bool:
        """
        Add a related term relationship.

        Args:
            source_term_id: Source term ID.
            target_term_id: Target term ID.

        Returns:
            True if created, False if already exists.
        """
        query = """
            MATCH (s:Entity {entity_type: 'glossary_term', id: $source_id})
            MATCH (t:Entity {entity_type: 'glossary_term', id: $target_id})
            MERGE (s)-[r:RELATED_TO]-(t)
            ON CREATE SET r.created_at = $created_at
            RETURN r
        """

        params = {
            "source_id": source_term_id,
            "target_id": target_term_id,
            "created_at": datetime.utcnow().isoformat(),
        }

        self._logger.info(f"Adding related: {source_term_id} <-> {target_term_id}")
        results = self._storage.execute_write(query, params)

        return len(results) > 0

    def remove_related_term(self, source_term_id: str, target_term_id: str) -> bool:
        """
        Remove a related term relationship.

        Args:
            source_term_id: Source term ID.
            target_term_id: Target term ID.

        Returns:
            True if removed, False if not found.
        """
        query = """
            MATCH (s:Entity {entity_type: 'glossary_term', id: $source_id})
                  -[r:RELATED_TO]-
                  (t:Entity {entity_type: 'glossary_term', id: $target_id})
            DELETE r
            RETURN count(r) as deleted
        """

        params = {"source_id": source_term_id, "target_id": target_term_id}

        self._logger.info(f"Removing related: {source_term_id} <-> {target_term_id}")
        results = self._storage.execute_write(query, params)

        return results[0]["deleted"] > 0 if results else False

    def get_related_terms(self, term_id: str) -> List[str]:
        """
        Get all related term IDs for a term.

        Args:
            term_id: Term ID.

        Returns:
            List of related term IDs.
        """
        query = """
            MATCH (t:Entity {entity_type: 'glossary_term', id: $term_id})
                  -[:RELATED_TO]-
                  (rel:Entity {entity_type: 'glossary_term'})
            RETURN rel.id as related_id
        """

        results = self._storage.execute_read(query, {"term_id": term_id})

        return [r["related_id"] for r in results if r.get("related_id")]

    def add_definition_link(self, term_id: str, asset_id: str) -> bool:
        """
        Add a definition link from term to data asset.

        Args:
            term_id: Term ID.
            asset_id: Asset canonical ID.

        Returns:
            True if created, False if already exists.
        """
        query = """
            MATCH (t:Entity {entity_type: 'glossary_term', id: $term_id})
            MATCH (a:Entity {canonical_id: $asset_id})
            MERGE (t)-[r:DEFINES]->(a)
            ON CREATE SET r.created_at = $created_at
            RETURN r
        """

        params = {
            "term_id": term_id,
            "asset_id": asset_id,
            "created_at": datetime.utcnow().isoformat(),
        }

        self._logger.info(f"Adding definition: {term_id} -> {asset_id}")
        results = self._storage.execute_write(query, params)

        return len(results) > 0

    def remove_definition_link(self, term_id: str, asset_id: str) -> bool:
        """
        Remove a definition link.

        Args:
            term_id: Term ID.
            asset_id: Asset canonical ID.

        Returns:
            True if removed, False if not found.
        """
        query = """
            MATCH (t:Entity {entity_type: 'glossary_term', id: $term_id})
                  -[r:DEFINES]->
                  (a:Entity {canonical_id: $asset_id})
            DELETE r
            RETURN count(r) as deleted
        """

        params = {"term_id": term_id, "asset_id": asset_id}

        self._logger.info(f"Removing definition: {term_id} -> {asset_id}")
        results = self._storage.execute_write(query, params)

        return results[0]["deleted"] > 0 if results else False

    def get_definition_links(self, term_id: str) -> List[str]:
        """
        Get all asset IDs that a term defines.

        Args:
            term_id: Term ID.

        Returns:
            List of asset canonical IDs.
        """
        query = """
            MATCH (t:Entity {entity_type: 'glossary_term', id: $term_id})
                  -[:DEFINES]->
                  (a:Entity)
            RETURN a.canonical_id as asset_id
        """

        results = self._storage.execute_read(query, {"term_id": term_id})

        return [r["asset_id"] for r in results if r.get("asset_id")]

    # =========================================================================
    # Bulk Operations
    # =========================================================================

    def get_full_glossary(
        self, glossary_id: str
    ) -> Tuple[
        Optional[OntologyGlossary],
        List[OntologyCategory],
        List[OntologyTerm],
        List[OntologyRelationship],
    ]:
        """
        Get a complete glossary with all contents.

        Args:
            glossary_id: Glossary ID.

        Returns:
            Tuple of (glossary, categories, terms, relationships).
            Glossary is None if not found.
        """
        glossary = self.get_glossary(glossary_id)
        if not glossary:
            return None, [], [], []

        # Get all categories
        categories = []
        offset = 0
        while True:
            batch, _ = self.list_categories(glossary_id, offset=offset, limit=500)
            if not batch:
                break
            categories.extend(batch)
            offset += 500

        # Get all terms
        terms = []
        offset = 0
        while True:
            batch, _ = self.list_terms(glossary_id, offset=offset, limit=500)
            if not batch:
                break
            terms.extend(batch)
            offset += 500

        # Get all relationships
        relationships = self._get_glossary_relationships(glossary_id)

        return glossary, categories, terms, relationships

    def _get_glossary_relationships(self, glossary_id: str) -> List[OntologyRelationship]:
        """Get all relationships for a glossary."""
        query = """
            MATCH (t1:Entity {glossary_id: $glossary_id, entity_type: 'glossary_term'})
                  -[r:SYNONYM_OF|RELATED_TO|DEFINES]-
                  (t2:Entity)
            RETURN t1.id as source_id, t2.id as target_id, type(r) as rel_type,
                   properties(r) as props
        """

        results = self._storage.execute_read(query, {"glossary_id": glossary_id})

        relationships = []
        seen = set()

        for record in results:
            source_id = record.get("source_id")
            target_id = record.get("target_id")
            rel_type = record.get("rel_type")

            # Deduplicate bidirectional relationships
            key = tuple(sorted([source_id, target_id])) + (rel_type,)
            if key in seen:
                continue
            seen.add(key)

            rel = OntologyRelationship(
                id=f"{rel_type.lower()}-{source_id}-{target_id}",
                source_id=source_id,
                target_id=target_id,
                relationship_type=rel_type,
                properties=record.get("props", {}),
            )
            relationships.append(rel)

        return relationships

    # =========================================================================
    # Helper Methods
    # =========================================================================

    def _make_glossary_canonical_id(self, glossary_id: str) -> str:
        """Create canonical ID for a glossary."""
        return f"ontology:glossary:{glossary_id}"

    def _make_category_canonical_id(self, glossary_id: str, category_id: str) -> str:
        """Create canonical ID for a category."""
        return f"ontology:category:{glossary_id}/{category_id}"

    def _make_term_canonical_id(self, glossary_id: str, term_id: str) -> str:
        """Create canonical ID for a term."""
        return f"ontology:term:{glossary_id}/{term_id}"

    def _node_to_glossary(self, node: Dict[str, Any]) -> OntologyGlossary:
        """Convert Neo4j node to OntologyGlossary."""
        return OntologyGlossary.from_dict(node)

    def _node_to_category(self, node: Dict[str, Any]) -> OntologyCategory:
        """Convert Neo4j node to OntologyCategory."""
        return OntologyCategory.from_dict(node)

    def _node_to_term(self, node: Dict[str, Any]) -> OntologyTerm:
        """Convert Neo4j node to OntologyTerm."""
        return OntologyTerm.from_dict(node)
