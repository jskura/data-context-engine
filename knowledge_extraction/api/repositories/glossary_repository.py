"""
Glossary repository for querying business glossary entities in the knowledge graph.

This repository provides data access methods for glossary operations, building
optimized Cypher queries for glossaries, categories, terms, and their relationships
(synonyms, related terms, definitions).

Entity Types:
    - glossary: Top-level business glossary container
    - glossary_category: Hierarchical category within a glossary
    - glossary_term: Business term with definitions and relationships

Relationship Types:
    - CONTAINS: Glossary → Category, Category → Subcategory
    - CATEGORIZED_IN: Term → Category
    - SYNONYM_OF: Term ↔ Term (bidirectional equivalence)
    - RELATED_TO: Term ↔ Term (conceptual association)
    - DEFINES: Term → Asset/Column (semantic definition link)
"""

from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime

from ..storage_async import AsyncNeo4jAdapter
from ..models.responses import EntityResponse, RelationshipResponse
from ...utils.logging import get_logger


class GlossaryRepository:
    """
    Repository for business glossary queries.

    Handles all Cypher query construction for glossary operations, ensuring
    proper parameterization, filtering, and pagination.

    Design Notes:
        - All queries are parameterized to prevent injection
        - Entity types are stored lowercase in Neo4j
        - Glossary hierarchy: Glossary → Category → Subcategory → Term
        - Supports up to 3 levels of category nesting
    """

    def __init__(self, storage: AsyncNeo4jAdapter):
        """
        Initialize repository.

        Args:
            storage: Async Neo4j adapter for query execution
        """
        self._storage = storage
        self._logger = get_logger(__name__)

    # =========================================================================
    # Glossary Operations
    # =========================================================================

    async def find_glossaries(
        self,
        name_contains: Optional[str] = None,
        offset: int = 0,
        limit: int = 100
    ) -> Tuple[List[EntityResponse], int]:
        """
        Find all glossaries with optional name filtering.

        Args:
            name_contains: Optional substring filter for glossary name
            offset: Pagination offset
            limit: Max results to return

        Returns:
            Tuple of (glossaries, total_count)
        """
        # Build WHERE clause
        where_clauses = ["n.entity_type = 'glossary'", "NOT n:OntologyGlossary"]
        params: Dict[str, Any] = {"offset": offset, "limit": limit}

        if name_contains:
            where_clauses.append("toLower(n.name) CONTAINS toLower($name_contains)")
            params["name_contains"] = name_contains

        where_clause = " AND ".join(where_clauses)

        # Count query
        count_query = f"""
            MATCH (n:Entity)
            WHERE {where_clause}
            RETURN count(n) as total
        """

        # Data query with category/term counts
        data_query = f"""
            MATCH (n:Entity)
            WHERE {where_clause}
            OPTIONAL MATCH (n)-[:`RelationshipType.CONTAINS`]->(cat:Entity {{entity_type: 'glossary_category'}})
            OPTIONAL MATCH (n)-[:`RelationshipType.CONTAINS`*1..3]->(term:Entity {{entity_type: 'glossary_term'}})
            WITH n, count(DISTINCT cat) as category_count, count(DISTINCT term) as term_count
            RETURN n, category_count, term_count
            ORDER BY n.name ASC
            SKIP $offset
            LIMIT $limit
        """

        self._logger.debug(f"Finding glossaries", extra={"params": params})

        count_results = await self._storage.execute_query(count_query, params)
        total = count_results[0]["total"] if count_results else 0

        data_results = await self._storage.execute_query(data_query, params)

        glossaries = []
        for record in data_results:
            node = record.get("n")
            if node:
                entity = self._node_to_entity(node)
                # Add computed counts to properties
                entity.properties["category_count"] = record.get("category_count", 0)
                entity.properties["term_count"] = record.get("term_count", 0)
                glossaries.append(entity)

        return glossaries, total

    async def get_glossary_by_id(self, glossary_id: str) -> Optional[EntityResponse]:
        """
        Get a glossary by canonical ID.

        Args:
            glossary_id: Glossary canonical ID

        Returns:
            Glossary entity if found, None otherwise
        """
        query = """
            MATCH (n:Entity {id: $glossary_id, entity_type: 'glossary'})
            OPTIONAL MATCH (n)-[:`RelationshipType.CONTAINS`]->(cat:Entity {entity_type: 'glossary_category'})
            OPTIONAL MATCH (n)-[:`RelationshipType.CONTAINS`*1..3]->(term:Entity {entity_type: 'glossary_term'})
            WITH n, count(DISTINCT cat) as category_count, count(DISTINCT term) as term_count
            RETURN n, category_count, term_count
        """

        params = {"glossary_id": glossary_id}

        self._logger.debug(f"Getting glossary: {glossary_id}")

        results = await self._storage.execute_query(query, params)

        if not results:
            return None

        record = results[0]
        node = record.get("n")
        if not node:
            return None

        entity = self._node_to_entity(node)
        entity.properties["category_count"] = record.get("category_count", 0)
        entity.properties["term_count"] = record.get("term_count", 0)

        return entity

    # =========================================================================
    # Category Operations
    # =========================================================================

    async def find_glossary_categories(
        self,
        glossary_id: str,
        include_nested: bool = True,
        offset: int = 0,
        limit: int = 100
    ) -> Tuple[List[EntityResponse], int]:
        """
        Find categories within a glossary.

        Args:
            glossary_id: Glossary canonical ID
            include_nested: Include subcategories (up to 3 levels)
            offset: Pagination offset
            limit: Max results to return

        Returns:
            Tuple of (categories, total_count)
        """
        # Pattern for nested or direct categories
        if include_nested:
            pattern = "(g)-[:`RelationshipType.CONTAINS`*1..3]->(cat:Entity {entity_type: 'glossary_category'})"
        else:
            pattern = "(g)-[:`RelationshipType.CONTAINS`]->(cat:Entity {entity_type: 'glossary_category'})"

        params: Dict[str, Any] = {
            "glossary_id": glossary_id,
            "offset": offset,
            "limit": limit
        }

        # Count query
        count_query = f"""
            MATCH (g:Entity {{id: $glossary_id, entity_type: 'glossary'}})
            MATCH {pattern}
            RETURN count(cat) as total
        """

        # Data query with parent info and term count
        data_query = f"""
            MATCH (g:Entity {{id: $glossary_id, entity_type: 'glossary'}})
            MATCH {pattern}
            OPTIONAL MATCH (parent:Entity)-[:`RelationshipType.CONTAINS`]->(cat)
            WHERE parent.entity_type IN ['glossary', 'glossary_category']
            OPTIONAL MATCH (cat)-[:`RelationshipType.CONTAINS`*0..2]->(term:Entity {{entity_type: 'glossary_term'}})
            WITH cat, parent, count(DISTINCT term) as term_count
            RETURN cat, parent.id as parent_id, parent.name as parent_name, term_count
            ORDER BY cat.name ASC
            SKIP $offset
            LIMIT $limit
        """

        self._logger.debug(f"Finding categories for glossary: {glossary_id}")

        count_results = await self._storage.execute_query(count_query, params)
        total = count_results[0]["total"] if count_results else 0

        data_results = await self._storage.execute_query(data_query, params)

        categories = []
        for record in data_results:
            node = record.get("cat")
            if node:
                entity = self._node_to_entity(node)
                entity.properties["parent_id"] = record.get("parent_id")
                entity.properties["parent_name"] = record.get("parent_name")
                entity.properties["term_count"] = record.get("term_count", 0)
                categories.append(entity)

        return categories, total

    async def get_category_by_id(self, category_id: str) -> Optional[EntityResponse]:
        """
        Get a category by canonical ID.

        Args:
            category_id: Category canonical ID

        Returns:
            Category entity if found, None otherwise
        """
        query = """
            MATCH (cat:Entity {id: $category_id, entity_type: 'glossary_category'})
            OPTIONAL MATCH (parent:Entity)-[:`RelationshipType.CONTAINS`]->(cat)
            WHERE parent.entity_type IN ['glossary', 'glossary_category']
            OPTIONAL MATCH (cat)-[:`RelationshipType.CONTAINS`*0..2]->(term:Entity {entity_type: 'glossary_term'})
            WITH cat, parent, count(DISTINCT term) as term_count
            RETURN cat, parent.id as parent_id, parent.name as parent_name, term_count
        """

        params = {"category_id": category_id}

        self._logger.debug(f"Getting category: {category_id}")

        results = await self._storage.execute_query(query, params)

        if not results:
            return None

        record = results[0]
        node = record.get("cat")
        if not node:
            return None

        entity = self._node_to_entity(node)
        entity.properties["parent_id"] = record.get("parent_id")
        entity.properties["parent_name"] = record.get("parent_name")
        entity.properties["term_count"] = record.get("term_count", 0)

        return entity

    async def find_category_terms(
        self,
        category_id: str,
        include_subcategories: bool = False,
        offset: int = 0,
        limit: int = 100
    ) -> Tuple[List[EntityResponse], int]:
        """
        Find terms within a category.

        Args:
            category_id: Category canonical ID
            include_subcategories: Include terms from subcategories
            offset: Pagination offset
            limit: Max results to return

        Returns:
            Tuple of (terms, total_count)
        """
        # Pattern for terms - direct or through subcategories
        if include_subcategories:
            pattern = """
                MATCH (cat:Entity {id: $category_id, entity_type: 'glossary_category'})
                MATCH (cat)-[:`RelationshipType.CONTAINS`*0..2]->(container)
                WHERE container.entity_type IN ['glossary_category', 'glossary_term']
                WITH DISTINCT container
                WHERE container.entity_type = 'glossary_term' OR EXISTS {
                    MATCH (container)-[:`RelationshipType.CONTAINS`]->(t:Entity {entity_type: 'glossary_term'})
                }
                OPTIONAL MATCH (container)-[:`RelationshipType.CONTAINS`]->(term:Entity {entity_type: 'glossary_term'})
                WITH CASE WHEN container.entity_type = 'glossary_term' THEN container ELSE term END as term
                WHERE term IS NOT NULL
            """
        else:
            pattern = """
                MATCH (cat:Entity {id: $category_id, entity_type: 'glossary_category'})
                MATCH (term:Entity {entity_type: 'glossary_term'})-[:`RelationshipType.CATEGORIZED_IN`]->(cat)
            """

        params: Dict[str, Any] = {
            "category_id": category_id,
            "offset": offset,
            "limit": limit
        }

        # Count query
        count_query = f"""
            {pattern}
            RETURN count(DISTINCT term) as total
        """

        # Data query
        data_query = f"""
            {pattern}
            WITH DISTINCT term
            RETURN term
            ORDER BY term.name ASC
            SKIP $offset
            LIMIT $limit
        """

        self._logger.debug(f"Finding terms for category: {category_id}")

        count_results = await self._storage.execute_query(count_query, params)
        total = count_results[0]["total"] if count_results else 0

        data_results = await self._storage.execute_query(data_query, params)

        terms = []
        for record in data_results:
            node = record.get("term")
            if node:
                entity = self._node_to_entity(node)
                terms.append(entity)

        return terms, total

    # =========================================================================
    # Term Operations
    # =========================================================================

    async def find_glossary_terms(
        self,
        glossary_id: str,
        category_id: Optional[str] = None,
        name_contains: Optional[str] = None,
        offset: int = 0,
        limit: int = 100
    ) -> Tuple[List[EntityResponse], int]:
        """
        Find terms within a glossary.

        Args:
            glossary_id: Glossary canonical ID
            category_id: Optional category filter
            name_contains: Optional name filter
            offset: Pagination offset
            limit: Max results to return

        Returns:
            Tuple of (terms, total_count)
        """
        # Build query based on whether we filter by category
        if category_id:
            base_pattern = """
                MATCH (g:Entity {id: $glossary_id, entity_type: 'glossary'})
                MATCH (cat:Entity {id: $category_id, entity_type: 'glossary_category'})
                MATCH (term:Entity {entity_type: 'glossary_term'})-[:`RelationshipType.CATEGORIZED_IN`]->(cat)
                MATCH (g)-[:`RelationshipType.CONTAINS`*1..3]->(term)
            """
        else:
            base_pattern = """
                MATCH (g:Entity {id: $glossary_id, entity_type: 'glossary'})
                MATCH (g)-[:`RelationshipType.CONTAINS`*1..3]->(term:Entity {entity_type: 'glossary_term'})
            """

        where_clauses = []
        params: Dict[str, Any] = {
            "glossary_id": glossary_id,
            "offset": offset,
            "limit": limit
        }

        if category_id:
            params["category_id"] = category_id

        if name_contains:
            where_clauses.append("toLower(term.name) CONTAINS toLower($name_contains)")
            params["name_contains"] = name_contains

        where_clause = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

        # Count query
        count_query = f"""
            {base_pattern}
            {where_clause}
            RETURN count(DISTINCT term) as total
        """

        # Data query with synonym/related counts
        data_query = f"""
            {base_pattern}
            {where_clause}
            WITH DISTINCT term
            OPTIONAL MATCH (term)-[:`RelationshipType.SYNONYM_OF`]-(syn:Entity)
            OPTIONAL MATCH (term)-[:`RelationshipType.RELATED_TO`]-(rel:Entity)
            OPTIONAL MATCH (term)-[:`RelationshipType.DEFINES`]->(asset:Entity)
            WITH term,
                 count(DISTINCT syn) as synonym_count,
                 count(DISTINCT rel) as related_count,
                 count(DISTINCT asset) as definition_count
            RETURN term, synonym_count, related_count, definition_count
            ORDER BY term.name ASC
            SKIP $offset
            LIMIT $limit
        """

        self._logger.debug(f"Finding terms for glossary: {glossary_id}")

        count_results = await self._storage.execute_query(count_query, params)
        total = count_results[0]["total"] if count_results else 0

        data_results = await self._storage.execute_query(data_query, params)

        terms = []
        for record in data_results:
            node = record.get("term")
            if node:
                entity = self._node_to_entity(node)
                entity.properties["synonym_count"] = record.get("synonym_count", 0)
                entity.properties["related_count"] = record.get("related_count", 0)
                entity.properties["definition_count"] = record.get("definition_count", 0)
                terms.append(entity)

        return terms, total

    async def get_term_by_id(self, term_id: str) -> Optional[EntityResponse]:
        """
        Get a term by canonical ID.

        Args:
            term_id: Term canonical ID

        Returns:
            Term entity if found, None otherwise
        """
        query = """
            MATCH (term:Entity {id: $term_id, entity_type: 'glossary_term'})
            OPTIONAL MATCH (term)-[:`RelationshipType.CATEGORIZED_IN`]->(cat:Entity)
            OPTIONAL MATCH (term)-[:`RelationshipType.SYNONYM_OF`]-(syn:Entity)
            OPTIONAL MATCH (term)-[:`RelationshipType.RELATED_TO`]-(rel:Entity)
            OPTIONAL MATCH (term)-[:`RelationshipType.DEFINES`]->(asset:Entity)
            WITH term, cat,
                 count(DISTINCT syn) as synonym_count,
                 count(DISTINCT rel) as related_count,
                 count(DISTINCT asset) as definition_count
            RETURN term, cat.id as category_id, cat.name as category_name,
                   synonym_count, related_count, definition_count
        """

        params = {"term_id": term_id}

        self._logger.debug(f"Getting term: {term_id}")

        results = await self._storage.execute_query(query, params)

        if not results:
            return None

        record = results[0]
        node = record.get("term")
        if not node:
            return None

        entity = self._node_to_entity(node)
        entity.properties["category_id"] = record.get("category_id")
        entity.properties["category_name"] = record.get("category_name")
        entity.properties["synonym_count"] = record.get("synonym_count", 0)
        entity.properties["related_count"] = record.get("related_count", 0)
        entity.properties["definition_count"] = record.get("definition_count", 0)

        return entity

    async def get_term_synonyms(
        self,
        term_id: str,
        offset: int = 0,
        limit: int = 50
    ) -> Tuple[List[EntityResponse], int]:
        """
        Get synonyms for a term.

        Synonyms are bidirectional SYNONYM_OF relationships between terms.

        Args:
            term_id: Term canonical ID
            offset: Pagination offset
            limit: Max results

        Returns:
            Tuple of (synonym_terms, total_count)
        """
        params: Dict[str, Any] = {
            "term_id": term_id,
            "offset": offset,
            "limit": limit
        }

        count_query = """
            MATCH (term:Entity {id: $term_id, entity_type: 'glossary_term'})
            MATCH (term)-[:`RelationshipType.SYNONYM_OF`]-(syn:Entity {entity_type: 'glossary_term'})
            RETURN count(DISTINCT syn) as total
        """

        data_query = """
            MATCH (term:Entity {id: $term_id, entity_type: 'glossary_term'})
            MATCH (term)-[:`RelationshipType.SYNONYM_OF`]-(syn:Entity {entity_type: 'glossary_term'})
            RETURN DISTINCT syn
            ORDER BY syn.name ASC
            SKIP $offset
            LIMIT $limit
        """

        self._logger.debug(f"Getting synonyms for term: {term_id}")

        count_results = await self._storage.execute_query(count_query, params)
        total = count_results[0]["total"] if count_results else 0

        data_results = await self._storage.execute_query(data_query, params)

        synonyms = []
        for record in data_results:
            node = record.get("syn")
            if node:
                synonyms.append(self._node_to_entity(node))

        return synonyms, total

    async def get_related_terms(
        self,
        term_id: str,
        offset: int = 0,
        limit: int = 50
    ) -> Tuple[List[EntityResponse], int]:
        """
        Get related terms for a term.

        Related terms are bidirectional RELATED_TO relationships.

        Args:
            term_id: Term canonical ID
            offset: Pagination offset
            limit: Max results

        Returns:
            Tuple of (related_terms, total_count)
        """
        params: Dict[str, Any] = {
            "term_id": term_id,
            "offset": offset,
            "limit": limit
        }

        count_query = """
            MATCH (term:Entity {id: $term_id, entity_type: 'glossary_term'})
            MATCH (term)-[:`RelationshipType.RELATED_TO`]-(rel:Entity {entity_type: 'glossary_term'})
            RETURN count(DISTINCT rel) as total
        """

        data_query = """
            MATCH (term:Entity {id: $term_id, entity_type: 'glossary_term'})
            MATCH (term)-[:`RelationshipType.RELATED_TO`]-(rel:Entity {entity_type: 'glossary_term'})
            RETURN DISTINCT rel
            ORDER BY rel.name ASC
            SKIP $offset
            LIMIT $limit
        """

        self._logger.debug(f"Getting related terms for: {term_id}")

        count_results = await self._storage.execute_query(count_query, params)
        total = count_results[0]["total"] if count_results else 0

        data_results = await self._storage.execute_query(data_query, params)

        related = []
        for record in data_results:
            node = record.get("rel")
            if node:
                related.append(self._node_to_entity(node))

        return related, total

    async def get_term_definitions(
        self,
        term_id: str
    ) -> List[RelationshipResponse]:
        """
        Get assets that this term defines.

        Definitions are DEFINES relationships from terms to data assets.

        Args:
            term_id: Term canonical ID

        Returns:
            List of definition relationships
        """
        query = """
            MATCH (term:Entity {id: $term_id, entity_type: 'glossary_term'})
            MATCH (term)-[r:`RelationshipType.DEFINES`]->(asset:Entity)
            RETURN term.id as source_id,
                   asset.id as target_id,
                   type(r) as relationship_type,
                   properties(r) as properties,
                   asset.name as target_name,
                   asset.entity_type as target_type
            ORDER BY asset.name ASC
        """

        params = {"term_id": term_id}

        self._logger.debug(f"Getting definitions for term: {term_id}")

        results = await self._storage.execute_query(query, params)

        definitions = []
        for record in results:
            props = record.get("properties", {}) or {}
            # Convert neo4j DateTime values to ISO strings
            props = {
                k: (v.isoformat() if hasattr(v, 'isoformat') else v)
                for k, v in props.items()
            }
            # Add target info to properties for convenience
            props["target_name"] = record.get("target_name")
            props["target_type"] = record.get("target_type")

            definitions.append(RelationshipResponse(
                source_id=record["source_id"],
                target_id=record["target_id"],
                relationship_type=record["relationship_type"],
                properties=props
            ))

        return definitions

    # =========================================================================
    # Search Operations
    # =========================================================================

    async def search_glossary(
        self,
        query_text: str,
        entity_type: Optional[str] = None,
        limit: int = 50
    ) -> Tuple[List[EntityResponse], int]:
        """
        Search glossary entities by name/description.

        Args:
            query_text: Search query
            entity_type: Optional filter (glossary, glossary_category, glossary_term)
            limit: Max results

        Returns:
            Tuple of (entities, total_count)
        """
        # Filter by entity type if specified
        type_filter = ""
        params: Dict[str, Any] = {
            "query": query_text.lower(),
            "limit": limit
        }

        if entity_type:
            type_filter = "AND n.entity_type = $entity_type"
            params["entity_type"] = entity_type
        else:
            type_filter = "AND n.entity_type IN ['glossary', 'glossary_category', 'glossary_term']"

        # Search in name, display_name, description, and abbreviation fields
        search_predicate = """(
                toLower(coalesce(n.display_name, '')) CONTAINS $query
                OR toLower(n.name) CONTAINS $query
                OR toLower(coalesce(n.description, '')) CONTAINS $query
                OR toLower(coalesce(n.abbreviation, '')) CONTAINS $query
            )"""

        query = f"""
            MATCH (n:Entity)
            WHERE {search_predicate}
            {type_filter}
            WITH n,
                 CASE
                     WHEN toLower(coalesce(n.display_name, '')) = $query THEN 100
                     WHEN toLower(coalesce(n.display_name, '')) STARTS WITH $query THEN 90
                     WHEN toLower(n.name) = $query THEN 80
                     WHEN toLower(coalesce(n.display_name, '')) CONTAINS $query THEN 70
                     WHEN toLower(n.name) STARTS WITH $query THEN 60
                     WHEN toLower(n.name) CONTAINS $query THEN 50
                     WHEN toLower(coalesce(n.abbreviation, '')) = $query THEN 40
                     ELSE 20
                 END as relevance
            RETURN n, relevance
            ORDER BY relevance DESC, n.name ASC
            LIMIT $limit
        """

        # Count query (without limit)
        count_query = f"""
            MATCH (n:Entity)
            WHERE {search_predicate}
            {type_filter}
            RETURN count(n) as total
        """

        self._logger.debug(f"Searching glossary for: {query_text}")

        count_results = await self._storage.execute_query(count_query, params)
        total = count_results[0]["total"] if count_results else 0

        data_results = await self._storage.execute_query(query, params)

        entities = []
        for record in data_results:
            node = record.get("n")
            if node:
                entity = self._node_to_entity(node)
                entity.properties["relevance"] = record.get("relevance", 0)
                entities.append(entity)

        return entities, total

    # =========================================================================
    # Helper Methods
    # =========================================================================

    def _node_to_entity(self, node: Dict[str, Any]) -> EntityResponse:
        """
        Convert Neo4j node to EntityResponse model.

        Args:
            node: Neo4j node dictionary

        Returns:
            EntityResponse model
        """
        # Core fields
        canonical_id = node.get("canonical_id", node.get("id", ""))
        entity_type = node.get("entity_type", "unknown")
        name = node.get("name", "")
        source_system = node.get("source_system", "unknown")
        extracted_at = node.get("extracted_at", "")

        # Convert datetime to ISO string if needed
        if isinstance(extracted_at, datetime):
            extracted_at = extracted_at.isoformat()
        elif not isinstance(extracted_at, str):
            extracted_at = str(extracted_at)

        # All other properties go into properties dict
        core_fields = {
            "canonical_id", "id", "entity_type", "name",
            "source_system", "extracted_at", "last_updated"
        }
        properties = {
            k: v for k, v in node.items()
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
