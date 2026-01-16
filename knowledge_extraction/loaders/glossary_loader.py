"""
Glossary Loader - Import business terms into the knowledge graph.

This module loads glossary terms with their interpretations from JSON files
into Neo4j, creating the Business Layer of the knowledge graph.

Entity Types Created:
    - glossary: Top-level container
    - glossary_category: Business domain categories
    - glossary_term: Business terms with multiple interpretations

Relationships Created:
    - CONTAINS: glossary -> category, category -> term
    - SYNONYM_OF: term <-> term (bidirectional synonyms)
    - RELATED_TO: term -> term (conceptual relationships)
    - APPLIES_TO: term -> column/table (when mapped)
"""

import json
from pathlib import Path
from typing import List, Dict, Any, Optional, Iterator
from datetime import datetime
from dataclasses import dataclass

from knowledge_extraction.core.models import (
    ExtractedEntity,
    ExtractedRelationship,
    EntityType,
    RelationshipType,
)
from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
from knowledge_extraction.utils.logging import get_logger


@dataclass
class GlossaryLoaderConfig:
    """Configuration for glossary loading."""
    glossary_path: str
    glossary_name: str = "Business Glossary"
    project_name: str = "modern_saas_analytics"
    source_plugin: str = "GlossaryLoader"


class GlossaryLoader:
    """
    Load business glossary terms into Neo4j.

    The glossary JSON format expected:
    {
        "terms": [
            {
                "term": "revenue",
                "category": "financial",
                "interpretations": [
                    {
                        "context": "Finance",
                        "definition": "...",
                        "tables": ["fct_revenue"],
                        "columns": ["gross_revenue"],
                        "confidence": 0.95
                    }
                ]
            }
        ]
    }
    """

    def __init__(self, config: GlossaryLoaderConfig, storage: Neo4jAdapter):
        self.config = config
        self.storage = storage
        self._logger = get_logger(__name__)

    def load(self) -> Dict[str, int]:
        """
        Load glossary from JSON file into Neo4j.

        Returns:
            Statistics dictionary with counts of loaded entities
        """
        self._logger.info(f"Loading glossary from {self.config.glossary_path}")

        # Load JSON file
        glossary_path = Path(self.config.glossary_path)
        if not glossary_path.exists():
            raise FileNotFoundError(f"Glossary file not found: {glossary_path}")

        with open(glossary_path, "r") as f:
            data = json.load(f)

        # Extract entities and relationships
        entities = list(self._extract_entities(data))
        relationships = list(self._extract_relationships(data))

        # Store in Neo4j
        self._store_entities(entities)
        self._store_relationships(relationships)

        stats = {
            "glossaries": 1,
            "categories": len(set(t.get("category", "general") for t in data.get("terms", []))),
            "terms": len(data.get("terms", [])),
            "interpretations": sum(len(t.get("interpretations", [])) for t in data.get("terms", [])),
            "relationships": len(relationships),
        }

        self._logger.info(f"Loaded glossary: {stats}")
        return stats

    def _extract_entities(self, data: Dict[str, Any]) -> Iterator[ExtractedEntity]:
        """Extract glossary entities from JSON data."""
        timestamp = datetime.now().isoformat()

        # Create glossary entity
        glossary_id = f"glossary:{self.config.project_name}"
        yield ExtractedEntity(
            id=glossary_id,
            type=EntityType.GLOSSARY,
            source_plugin=self.config.source_plugin,
            properties={
                "name": self.config.glossary_name,
                "project": self.config.project_name,
                "term_count": len(data.get("terms", [])),
            },
            metadata={"extraction_timestamp": timestamp},
        )

        # Track categories
        categories = set()

        # Handle terms as either a list or a dictionary
        terms_data = data.get("terms", {})
        if isinstance(terms_data, dict):
            # Convert dict format: {"term_name": {...}} to list of dicts
            term_items = [
                {"term": key, **value}
                for key, value in terms_data.items()
            ]
        else:
            # Already a list
            term_items = terms_data

        # Extract terms
        for term_data in term_items:
            term_name = term_data.get("term", "")
            category = term_data.get("category", "general")

            # Create category if not exists
            if category not in categories:
                categories.add(category)
                category_id = f"glossary_category:{self.config.project_name}:{category}"
                yield ExtractedEntity(
                    id=category_id,
                    type=EntityType.GLOSSARY_CATEGORY,
                    source_plugin=self.config.source_plugin,
                    properties={
                        "name": category,
                        "display_name": category.replace("_", " ").title(),
                        "glossary": self.config.project_name,
                    },
                    metadata={"extraction_timestamp": timestamp},
                )

            # Create term entity
            term_id = f"glossary_term:{self.config.project_name}:{term_name}"

            # Aggregate interpretations into properties
            interpretations = term_data.get("interpretations", [])
            # Get labels (context/label can be used interchangeably) - filter out None
            interpretation_contexts = [
                i.get("label", i.get("context", ""))
                for i in interpretations
                if i.get("label") or i.get("context")
            ]
            interpretation_count = len(interpretations)

            # Find best interpretation (first one as default since no confidence score)
            best_interpretation = interpretations[0] if interpretations else {}

            # Extract tables and columns (handle singular/plural)
            tables = []
            columns = []
            for interp in interpretations:
                if "table" in interp and interp["table"]:
                    tables.append(interp["table"])
                if "tables" in interp:
                    tables.extend([t for t in interp["tables"] if t])
                if "column" in interp and interp["column"]:
                    columns.append(interp["column"])
                if "columns" in interp:
                    columns.extend([c for c in interp["columns"] if c])

            # Filter out None values from contexts list
            clean_contexts = [c for c in interpretation_contexts if c]
            clean_tables = [t for t in set(tables) if t]
            clean_columns = [c for c in set(columns) if c]

            yield ExtractedEntity(
                id=term_id,
                type=EntityType.GLOSSARY_TERM,
                source_plugin=self.config.source_plugin,
                properties={
                    "name": term_name,
                    "display_name": term_name.replace("_", " ").title(),
                    "category": category,
                    "description": term_data.get("description", "") or "",
                    "is_ambiguous": term_data.get("disambiguation_required", interpretation_count > 1),
                    "disambiguation_question": term_data.get("disambiguation_question", "") or "",
                    "interpretation_count": interpretation_count,
                    "contexts": clean_contexts,
                    "primary_definition": best_interpretation.get("description", "") or "",
                    "primary_label": best_interpretation.get("label", "") or "",
                    "tables": clean_tables,
                    "columns": clean_columns,
                    # Store all interpretations as JSON for NL2SQL disambiguation
                    "interpretations": interpretations,
                },
                metadata={"extraction_timestamp": timestamp},
            )

    def _extract_relationships(self, data: Dict[str, Any]) -> Iterator[ExtractedRelationship]:
        """Extract relationships between glossary entities."""
        glossary_id = f"glossary:{self.config.project_name}"

        # Track categories for relationships
        categories = {}

        # Handle terms as either a list or a dictionary
        terms_data = data.get("terms", {})
        if isinstance(terms_data, dict):
            term_items = [{"term": key, **value} for key, value in terms_data.items()]
        else:
            term_items = terms_data

        for term_data in term_items:
            term_name = term_data.get("term", "")
            category = term_data.get("category", "general")
            term_id = f"glossary_term:{self.config.project_name}:{term_name}"
            category_id = f"glossary_category:{self.config.project_name}:{category}"

            # Store category for glossary->category relationship
            categories[category] = category_id

            # Category CONTAINS term
            yield ExtractedRelationship(
                source_id=category_id,
                target_id=term_id,
                type=RelationshipType.CONTAINS,
                properties={"relationship": "category_contains_term"},
            )

        # Glossary CONTAINS categories
        for category, category_id in categories.items():
            yield ExtractedRelationship(
                source_id=glossary_id,
                target_id=category_id,
                type=RelationshipType.CONTAINS,
                properties={"relationship": "glossary_contains_category"},
            )

        # Create relationships between related terms
        # Look for terms that share tables/columns
        terms_by_table = {}
        terms_by_column = {}

        for term_data in term_items:
            term_name = term_data.get("term", "")
            term_id = f"glossary_term:{self.config.project_name}:{term_name}"

            for interp in term_data.get("interpretations", []):
                # Handle both singular and plural field names
                tables = interp.get("tables", [])
                if "table" in interp:
                    tables = tables + [interp["table"]]
                for table in tables:
                    if table not in terms_by_table:
                        terms_by_table[table] = []
                    terms_by_table[table].append(term_id)

                columns = interp.get("columns", [])
                if "column" in interp:
                    columns = columns + [interp["column"]]
                for column in columns:
                    if column not in terms_by_column:
                        terms_by_column[column] = []
                    terms_by_column[column].append(term_id)

        # Create RELATED_TO relationships for terms sharing tables
        seen_pairs = set()
        for table, term_ids in terms_by_table.items():
            # Deduplicate term IDs (same term may have multiple interpretations with same table)
            unique_term_ids = list(set(term_ids))
            if len(unique_term_ids) > 1:
                for i, term1 in enumerate(unique_term_ids):
                    for term2 in unique_term_ids[i+1:]:
                        # Skip self-referential relationships
                        if term1 == term2:
                            continue
                        pair = tuple(sorted([term1, term2]))
                        if pair not in seen_pairs:
                            seen_pairs.add(pair)
                            yield ExtractedRelationship(
                                source_id=term1,
                                target_id=term2,
                                type=RelationshipType.RELATED_TO,
                                properties={"reason": f"shared_table:{table}"},
                            )

    def _store_entities(self, entities: List[ExtractedEntity]) -> None:
        """Store entities in Neo4j."""
        import asyncio

        async def _store():
            for entity in entities:
                await self.storage.store_entity(entity)

        asyncio.run(_store())

    def _store_relationships(self, relationships: List[ExtractedRelationship]) -> None:
        """Store relationships in Neo4j."""
        import asyncio

        async def _store():
            for rel in relationships:
                await self.storage.store_relationship(rel)

        asyncio.run(_store())


async def load_glossary_async(
    glossary_path: str,
    neo4j_uri: str = "bolt://localhost:7687",
    neo4j_user: str = "neo4j",
    neo4j_password: str = "password",
    project_name: str = "modern_saas_analytics",
) -> Dict[str, int]:
    """
    Async helper to load glossary into Neo4j.

    Args:
        glossary_path: Path to glossary JSON file
        neo4j_uri: Neo4j connection URI
        neo4j_user: Neo4j username
        neo4j_password: Neo4j password
        project_name: Project name for entity IDs

    Returns:
        Statistics dictionary
    """
    from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter, Neo4jConfig

    config = GlossaryLoaderConfig(
        glossary_path=glossary_path,
        project_name=project_name,
    )

    neo4j_config = Neo4jConfig(
        uri=neo4j_uri,
        username=neo4j_user,
        password=neo4j_password,
    )

    storage = Neo4jAdapter(neo4j_config)
    await storage.connect()

    try:
        loader = GlossaryLoader(config, storage)

        # Extract and store
        glossary_path_obj = Path(glossary_path)
        with open(glossary_path_obj, "r") as f:
            data = json.load(f)

        entities = list(loader._extract_entities(data))
        relationships = list(loader._extract_relationships(data))

        for entity in entities:
            await storage.store_entity(entity)

        for rel in relationships:
            await storage.store_relationship(rel)

        stats = {
            "glossaries": 1,
            "categories": len(set(t.get("category", "general") for t in data.get("terms", []))),
            "terms": len(data.get("terms", [])),
            "interpretations": sum(len(t.get("interpretations", [])) for t in data.get("terms", [])),
            "relationships": len(relationships),
        }

        return stats

    finally:
        await storage.disconnect()


if __name__ == "__main__":
    import asyncio
    import sys

    if len(sys.argv) < 2:
        print("Usage: python -m knowledge_extraction.loaders.glossary_loader <glossary_path>")
        sys.exit(1)

    glossary_path = sys.argv[1]
    stats = asyncio.run(load_glossary_async(glossary_path))
    print(f"Loaded glossary: {stats}")
