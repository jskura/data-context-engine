"""
Context assembly for the Metadata Wizard.

Traverses the knowledge graph to gather rich context for description generation.
Each table/column gets a context snapshot assembled from schema, lineage, glossary,
usage, quality, tags, and semantic layer data.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from ..storage.neo4j_adapter import Neo4jAdapter
from ..utils.logging import get_logger
from .models import GenerationStrategy

logger = get_logger(__name__)


@dataclass
class TableContext:
    """Assembled context for a table entity."""

    entity_id: str
    entity_type: str
    name: str
    dataset: str
    project: str
    current_description: Optional[str]
    columns: List[Dict[str, Any]]  # Column schema info
    row_count: Optional[int]
    size_bytes: Optional[int]
    created_at: Optional[str]
    partition_column: Optional[str]
    partition_type: Optional[str]
    clustering_columns: List[str]

    # Graph context
    upstream_tables: List[Dict[str, Any]] = field(
        default_factory=list
    )  # [{ name, entity_id, relationship_type }]
    downstream_tables: List[Dict[str, Any]] = field(default_factory=list)
    glossary_terms: List[Dict[str, Any]] = field(
        default_factory=list
    )  # [{ term, definition, match_type }]
    dbt_description: Optional[str] = None  # From SAME_AS linked dbt_model
    dbt_model_name: Optional[str] = None
    usage_stats: Optional[Dict[str, Any]] = None  # { query_count, co_queried_tables }
    quality_info: Dict[str, Any] = field(
        default_factory=dict
    )  # { test_count, assertion_count, quality_score }
    tags: List[Dict[str, str]] = field(
        default_factory=list
    )  # [{ key, value }]
    semantic_layer: List[Dict[str, Any]] = field(
        default_factory=list
    )  # [{ metric_name, type, description }]
    sample_data: Optional[List[Dict[str, Any]]] = None  # From column sample_values


@dataclass
class ColumnContext:
    """Assembled context for a column entity."""

    entity_id: str
    name: str
    full_path: str
    data_type: str
    is_nullable: bool
    is_repeated: bool
    current_description: Optional[str]
    table_name: str
    table_entity_id: str

    # Graph context
    upstream_columns: List[Dict[str, Any]] = field(
        default_factory=list
    )  # [{ name, table, transformation }]
    foreign_key_refs: List[Dict[str, Any]] = field(
        default_factory=list
    )  # [{ target_column, target_table }]
    glossary_terms: List[Dict[str, Any]] = field(default_factory=list)
    dbt_description: Optional[str] = None  # From SAME_AS linked dbt column
    tags: List[Dict[str, str]] = field(default_factory=list)
    pii_detected: bool = False
    pii_types: List[str] = field(default_factory=list)
    sample_values: Optional[List[str]] = None
    sibling_descriptions: List[Dict[str, str]] = field(
        default_factory=list
    )  # [{ column_name, description }] for INCREMENTAL


class WizardContextAssembler:
    """Assemble rich graph context for description generation.

    Traverses the knowledge graph to gather all relevant context for a table
    or column entity. The amount of context gathered depends on the strategy:

    - NAIVE: Schema only (query 1)
    - GRAPH_ENRICHED: Full graph context (queries 1-8)
    - INCREMENTAL: Full context + sibling column descriptions
    """

    def __init__(self, storage: Neo4jAdapter):
        self.storage = storage

    def assemble_table_context(
        self,
        entity_id: str,
        strategy: GenerationStrategy,
        depth: int = 2,
    ) -> TableContext:
        """Assemble full context for a table entity.

        Runs ~8 Cypher queries against Neo4j:
        1. Entity properties + columns (HAS_COLUMN)
        2. Lineage (DERIVES_FROM, DEPENDS_ON, SOURCES_FROM) -- up to ``depth`` hops
        3. SAME_AS linked entities (dbt_model, catalog_entry, dbt_source)
        4. Glossary terms (DEFINES, APPLIES_TO via columns)
        5. Usage stats (HAS_USAGE_STATS, QUERIED_TOGETHER)
        6. Quality (HAS_TEST, HAS_ASSERTION, HAS_QUALITY_METRIC)
        7. Tags (HAS_TAG)
        8. Semantic layer (via SAME_AS -> dbt semantic model)

        For NAIVE strategy, only query 1 is executed.

        Args:
            entity_id: The entity ID of the table.
            strategy: Context gathering strategy.
            depth: Maximum traversal hops for lineage (1-3).

        Returns:
            TableContext with assembled data.

        Raises:
            ValueError: If entity is not found.
        """
        # Query 1: Entity properties + columns
        entity_props, columns = self._query_schema(entity_id)

        if not entity_props:
            raise ValueError(f"Entity not found: {entity_id}")

        # Parse entity ID for project/dataset (bigquery:proj.ds.table)
        project, dataset = self._parse_entity_id(entity_id)

        # Parse clustering columns from entity properties
        clustering_raw = entity_props.get("clustering_columns")
        if isinstance(clustering_raw, list):
            clustering_columns = clustering_raw
        elif isinstance(clustering_raw, str) and clustering_raw:
            clustering_columns = [c.strip() for c in clustering_raw.split(",")]
        else:
            clustering_columns = []

        context = TableContext(
            entity_id=entity_id,
            entity_type=entity_props.get("entity_type", "table"),
            name=entity_props.get("name", ""),
            dataset=dataset,
            project=project,
            current_description=entity_props.get("description"),
            columns=columns,
            row_count=entity_props.get("row_count"),
            size_bytes=entity_props.get("size_bytes"),
            created_at=entity_props.get("created_at"),
            partition_column=entity_props.get("partition_column"),
            partition_type=entity_props.get("partition_type"),
            clustering_columns=clustering_columns,
        )

        # For NAIVE strategy, return schema-only context
        if strategy == GenerationStrategy.NAIVE:
            return context

        # Queries 2-8: graph-enriched context
        context.upstream_tables = self._query_upstream_lineage(entity_id, depth)
        context.downstream_tables = self._query_downstream_lineage(entity_id)
        context.glossary_terms = self._query_glossary_terms(entity_id)

        dbt_desc, dbt_name = self._query_same_as_dbt(entity_id)
        context.dbt_description = dbt_desc
        context.dbt_model_name = dbt_name

        context.usage_stats = self._query_usage_stats(entity_id)
        context.quality_info = self._query_quality_info(entity_id)
        context.tags = self._query_tags(entity_id)
        context.semantic_layer = self._query_semantic_layer(entity_id)
        context.sample_data = self._build_sample_data(columns)

        return context

    def assemble_column_context(
        self,
        column_entity_id: str,
        table_context: TableContext,
        include_siblings: bool = False,
    ) -> ColumnContext:
        """Assemble context for a single column.

        Runs ~4 Cypher queries:
        1. Column entity properties
        2. SAME_AS linked columns + their descriptions
        3. DERIVED_FROM upstream columns, FOREIGN_KEY references
        4. DEFINES/APPLIES_TO glossary terms, HAS_TAG tags

        If include_siblings=True (INCREMENTAL strategy), also gathers
        descriptions of sibling columns in the same table.

        Args:
            column_entity_id: The entity ID of the column.
            table_context: The parent table's assembled context.
            include_siblings: If True, gather sibling column descriptions.

        Returns:
            ColumnContext with assembled data.

        Raises:
            ValueError: If column entity is not found.
        """
        # Query 1: Column entity properties
        col_props = self._query_column_properties(column_entity_id)

        if not col_props:
            raise ValueError(f"Column entity not found: {column_entity_id}")

        # Determine PII info from tags
        pii_detected = bool(col_props.get("pii_detected", False))
        pii_types_raw = col_props.get("pii_types")
        if isinstance(pii_types_raw, list):
            pii_types = pii_types_raw
        elif isinstance(pii_types_raw, str) and pii_types_raw:
            pii_types = [t.strip() for t in pii_types_raw.split(",")]
        else:
            pii_types = []

        context = ColumnContext(
            entity_id=column_entity_id,
            name=col_props.get("name", ""),
            full_path=col_props.get("full_path", column_entity_id),
            data_type=col_props.get("data_type", "STRING"),
            is_nullable=bool(col_props.get("is_nullable", True)),
            is_repeated=bool(col_props.get("is_repeated", False)),
            current_description=col_props.get("description"),
            table_name=table_context.name,
            table_entity_id=table_context.entity_id,
            pii_detected=pii_detected,
            pii_types=pii_types,
            sample_values=col_props.get("sample_values"),
        )

        # Query 2: SAME_AS linked columns (get dbt description)
        context.dbt_description = self._query_column_same_as(column_entity_id)

        # Query 3: DERIVED_FROM upstream columns + FOREIGN_KEY references
        context.upstream_columns = self._query_column_upstream(column_entity_id)
        context.foreign_key_refs = self._query_column_foreign_keys(column_entity_id)

        # Query 4: Glossary terms + tags for this column
        context.glossary_terms = self._query_column_glossary(column_entity_id)
        context.tags = self._query_column_tags(column_entity_id)

        # PII detection from tags
        if not pii_detected:
            for tag in context.tags:
                if "pii" in tag.get("key", "").lower() or "pii" in tag.get(
                    "value", ""
                ).lower():
                    context.pii_detected = True
                    context.pii_types.append(tag.get("value", "PII"))

        # Sibling descriptions for INCREMENTAL strategy
        if include_siblings:
            context.sibling_descriptions = self._query_sibling_descriptions(
                table_context.entity_id, column_entity_id
            )

        return context

    # ------------------------------------------------------------------ #
    #  Private query methods                                              #
    # ------------------------------------------------------------------ #

    def _query_schema(self, entity_id: str) -> tuple:
        """Query entity properties and its columns.

        Returns:
            Tuple of (entity_properties_dict, list_of_column_dicts).
        """
        # Get entity properties
        entity_results = self.storage.query(
            """
            MATCH (e:Entity {id: $entity_id})
            RETURN e.name AS name,
                   e.entity_type AS entity_type,
                   e.description AS description,
                   e.row_count AS row_count,
                   e.size_bytes AS size_bytes,
                   e.created_at AS created_at,
                   e.partition_column AS partition_column,
                   e.partition_type AS partition_type,
                   e.clustering_columns AS clustering_columns
            """,
            {"entity_id": entity_id},
        )

        if not entity_results:
            return None, []

        entity_props = entity_results[0]

        # Get columns via HAS_COLUMN relationship
        # Use CONTAINS pattern due to RelationshipType enum prefix gotcha
        column_results = self.storage.query(
            """
            MATCH (e:Entity {id: $entity_id})-[r]->(c:Entity)
            WHERE type(r) CONTAINS 'HAS_COLUMN'
              AND c.entity_type = 'column'
            RETURN c.id AS entity_id,
                   c.name AS name,
                   c.data_type AS data_type,
                   c.description AS description,
                   c.is_nullable AS is_nullable,
                   c.is_repeated AS is_repeated,
                   c.ordinal_position AS ordinal_position,
                   c.sample_values AS sample_values
            ORDER BY c.ordinal_position
            """,
            {"entity_id": entity_id},
        )

        columns = [dict(r) for r in column_results]
        return entity_props, columns

    def _query_upstream_lineage(
        self, entity_id: str, depth: int
    ) -> List[Dict[str, Any]]:
        """Query upstream lineage tables up to ``depth`` hops.

        Lineage is typically stored on dbt_model entities, not on the
        BigQuery table entity directly.  This query first traverses
        SAME_AS to any linked dbt_model / dbt_source, then follows
        lineage relationships (DEPENDS_ON, DERIVES_FROM, SOURCES_FROM)
        from both the original entity **and** its SAME_AS linked
        entities.
        """
        results = self.storage.query(
            f"""
            MATCH (e:Entity {{id: $entity_id}})
            // Collect the entity itself + its SAME_AS linked entities
            OPTIONAL MATCH (e)-[sa]-(linked:Entity)
            WHERE type(sa) CONTAINS 'SAME_AS'
            WITH collect(DISTINCT linked) + collect(DISTINCT e) AS starts
            UNWIND starts AS start
            // Follow lineage from each starting entity
            OPTIONAL MATCH path = (start)-[r*1..{depth}]->(upstream:Entity)
            WHERE ALL(rel IN relationships(path)
                      WHERE type(rel) CONTAINS 'DERIVES_FROM'
                         OR type(rel) CONTAINS 'DEPENDS_ON'
                         OR type(rel) CONTAINS 'SOURCES_FROM')
              AND upstream.entity_type IN ['table', 'view', 'dbt_model', 'dbt_source']
            RETURN DISTINCT upstream.id AS entity_id,
                   upstream.name AS name,
                   upstream.entity_type AS entity_type,
                   [rel IN relationships(path) | type(rel)] AS relationship_types
            """,
            {"entity_id": entity_id},
        )

        upstream = []
        for r in results:
            if r.get("entity_id") is None:
                continue  # OPTIONAL MATCH returned null
            rel_types = r.get("relationship_types", [])
            # Clean up relationship type names (remove RelationshipType. prefix)
            rel_type_str = (
                rel_types[0].replace("RelationshipType.", "") if rel_types else "UNKNOWN"
            )
            upstream.append(
                {
                    "name": r["name"],
                    "entity_id": r["entity_id"],
                    "relationship_type": rel_type_str,
                }
            )
        return upstream

    def _query_downstream_lineage(self, entity_id: str) -> List[Dict[str, Any]]:
        """Query downstream consumer tables (depth 1).

        Traverses SAME_AS first (same as upstream) to capture lineage
        stored on dbt_model entities.
        """
        results = self.storage.query(
            """
            MATCH (e:Entity {id: $entity_id})
            OPTIONAL MATCH (e)-[sa]-(linked:Entity)
            WHERE type(sa) CONTAINS 'SAME_AS'
            WITH collect(DISTINCT linked) + collect(DISTINCT e) AS starts
            UNWIND starts AS start
            OPTIONAL MATCH (downstream:Entity)-[r]->(start)
            WHERE (type(r) CONTAINS 'DERIVES_FROM'
                   OR type(r) CONTAINS 'DEPENDS_ON'
                   OR type(r) CONTAINS 'SOURCES_FROM')
              AND downstream.entity_type IN ['table', 'view', 'dbt_model']
            RETURN DISTINCT downstream.id AS entity_id,
                   downstream.name AS name,
                   downstream.entity_type AS entity_type
            """,
            {"entity_id": entity_id},
        )

        downstream = []
        for r in results:
            if r.get("entity_id") is None:
                continue
            downstream.append(
                {
                    "name": r["name"],
                    "entity_id": r["entity_id"],
                    "relationship_type": "DOWNSTREAM",
                }
            )
        return downstream

    def _query_same_as_dbt(self, entity_id: str) -> tuple:
        """Query SAME_AS linked dbt_model for its description.

        Returns:
            Tuple of (dbt_description, dbt_model_name) or (None, None).
        """
        results = self.storage.query(
            """
            MATCH (e:Entity {id: $entity_id})-[r]-(linked:Entity)
            WHERE type(r) CONTAINS 'SAME_AS'
              AND linked.entity_type IN ['dbt_model', 'dbt_source']
            RETURN linked.description AS description,
                   linked.name AS name,
                   linked.entity_type AS entity_type
            LIMIT 1
            """,
            {"entity_id": entity_id},
        )

        if results and results[0].get("description"):
            return results[0]["description"], results[0]["name"]
        return None, None

    def _query_glossary_terms(self, entity_id: str) -> List[Dict[str, Any]]:
        """Query glossary terms linked to table or its columns."""
        results = self.storage.query(
            """
            MATCH (e:Entity {id: $entity_id})
            OPTIONAL MATCH (term:Entity)-[r]->(e)
            WHERE term.entity_type = 'glossary_term'
              AND (type(r) CONTAINS 'DEFINES' OR type(r) CONTAINS 'APPLIES_TO')
            RETURN term.id AS entity_id, term.name AS term, term.description AS definition,
                   type(r) AS match_type, e.name AS target_name
            UNION
            MATCH (e:Entity {id: $entity_id})-[r_col]->(col:Entity)
            WHERE type(r_col) CONTAINS 'HAS_COLUMN'
            OPTIONAL MATCH (term:Entity)-[r]->(col)
            WHERE term.entity_type = 'glossary_term'
              AND (type(r) CONTAINS 'DEFINES' OR type(r) CONTAINS 'APPLIES_TO')
            RETURN term.id AS entity_id, term.name AS term, term.description AS definition,
                   type(r) AS match_type, col.name AS target_name
            """,
            {"entity_id": entity_id},
        )

        terms = []
        seen = set()
        for r in results:
            term_name = r.get("term")
            if term_name is None or term_name in seen:
                continue
            seen.add(term_name)
            # Clean up match type
            match_type = r.get("match_type", "")
            match_type = match_type.replace("RelationshipType.", "") if match_type else ""
            terms.append(
                {
                    "entity_id": r.get("entity_id", ""),
                    "term": term_name,
                    "definition": r.get("definition", ""),
                    "match_type": match_type,
                }
            )
        return terms

    def _query_usage_stats(self, entity_id: str) -> Optional[Dict[str, Any]]:
        """Query usage statistics for the table."""
        results = self.storage.query(
            """
            MATCH (e:Entity {id: $entity_id})
            OPTIONAL MATCH (e)-[r]->(usage:Entity)
            WHERE type(r) CONTAINS 'HAS_USAGE_STATS'
            OPTIONAL MATCH (e)-[qt]-(co_table:Entity)
            WHERE type(qt) CONTAINS 'QUERIED_TOGETHER'
              AND co_table.entity_type IN ['table', 'view']
            RETURN usage.query_count AS query_count,
                   collect(DISTINCT co_table.name) AS co_queried_tables
            """,
            {"entity_id": entity_id},
        )

        if not results:
            return None

        r = results[0]
        query_count = r.get("query_count")
        co_queried = r.get("co_queried_tables", [])

        if query_count is None and not co_queried:
            return None

        return {
            "query_count": query_count or 0,
            "co_queried_tables": [t for t in co_queried if t],  # filter nulls
        }

    def _query_quality_info(self, entity_id: str) -> Dict[str, Any]:
        """Query quality information (tests, assertions, quality score)."""
        results = self.storage.query(
            """
            MATCH (e:Entity {id: $entity_id})
            OPTIONAL MATCH (e)-[rt]->(test:Entity)
            WHERE type(rt) CONTAINS 'HAS_TEST'
            OPTIONAL MATCH (e)-[ra]->(assertion:Entity)
            WHERE type(ra) CONTAINS 'HAS_ASSERTION'
            OPTIONAL MATCH (e)-[rq]->(qm:Entity)
            WHERE type(rq) CONTAINS 'HAS_QUALITY_METRIC'
            RETURN count(DISTINCT test) AS test_count,
                   count(DISTINCT assertion) AS assertion_count,
                   qm.quality_score AS quality_score
            """,
            {"entity_id": entity_id},
        )

        if not results:
            return {"test_count": 0, "assertion_count": 0, "quality_score": None}

        r = results[0]
        return {
            "test_count": r.get("test_count", 0),
            "assertion_count": r.get("assertion_count", 0),
            "quality_score": r.get("quality_score"),
        }

    def _query_tags(self, entity_id: str) -> List[Dict[str, str]]:
        """Query tags associated with the table."""
        results = self.storage.query(
            """
            MATCH (e:Entity {id: $entity_id})-[r]->(tag:Entity)
            WHERE type(r) CONTAINS 'HAS_TAG'
            RETURN tag.name AS key, tag.value AS value,
                   tag.category AS category
            """,
            {"entity_id": entity_id},
        )

        tags = []
        for r in results:
            key = r.get("key") or r.get("category") or ""
            value = r.get("value") or r.get("key") or ""
            if key or value:
                tags.append({"key": key, "value": value})
        return tags

    def _query_semantic_layer(self, entity_id: str) -> List[Dict[str, Any]]:
        """Query semantic layer info via SAME_AS linked dbt semantic model.

        Path: table -SAME_AS- dbt_model <-BASED_ON- semantic_model
              -HAS_MEASURE/HAS_DIMENSION-> measures/dimensions.
        """
        results = self.storage.query(
            """
            MATCH (e:Entity {id: $entity_id})-[r1]-(linked:Entity)
            WHERE type(r1) CONTAINS 'SAME_AS'
            // Direct measures/dimensions on linked entity
            OPTIONAL MATCH (linked)-[r2]->(item:Entity)
            WHERE type(r2) CONTAINS 'HAS_MEASURE'
               OR type(r2) CONTAINS 'HAS_DIMENSION'
            WITH e, collect({entity_id: item.id, metric_name: item.name, type: item.entity_type,
                             description: item.description}) AS direct_items
            // Semantic models that are BASED_ON the linked dbt_model
            OPTIONAL MATCH (e)-[sa]-(dbt:Entity)
            WHERE type(sa) CONTAINS 'SAME_AS'
            OPTIONAL MATCH (sm:Entity)-[rb]->(dbt)
            WHERE type(rb) CONTAINS 'BASED_ON'
              AND sm.entity_type = 'dbt_semantic_model'
            OPTIONAL MATCH (sm)-[r3]->(item2:Entity)
            WHERE type(r3) CONTAINS 'HAS_MEASURE'
               OR type(r3) CONTAINS 'HAS_DIMENSION'
            WITH direct_items,
                 collect({entity_id: item2.id, metric_name: item2.name, type: item2.entity_type,
                          description: item2.description}) AS sm_items
            UNWIND (direct_items + sm_items) AS item
            RETURN DISTINCT item.entity_id AS entity_id,
                   item.metric_name AS metric_name,
                   item.type AS type,
                   item.description AS description
            """,
            {"entity_id": entity_id},
        )

        metrics = []
        for r in results:
            if r.get("metric_name") is None:
                continue
            metrics.append(
                {
                    "entity_id": r.get("entity_id", ""),
                    "metric_name": r["metric_name"],
                    "type": r.get("type", ""),
                    "description": r.get("description", ""),
                }
            )
        return metrics

    def _build_sample_data(
        self, columns: List[Dict[str, Any]]
    ) -> Optional[List[Dict[str, Any]]]:
        """Build sample data from column sample_values properties.

        Transposes per-column sample values into row-oriented format.
        Returns None if no columns have sample values.
        """
        cols_with_samples = [
            c for c in columns if c.get("sample_values") and isinstance(c["sample_values"], list)
        ]

        if not cols_with_samples:
            return None

        # Build rows from column sample values (up to 5 rows)
        max_rows = 5
        rows = []
        for i in range(max_rows):
            row = {}
            for col in cols_with_samples:
                samples = col["sample_values"]
                if i < len(samples):
                    row[col["name"]] = samples[i]
            if row:
                rows.append(row)

        return rows if rows else None

    # --- Column-level queries ---

    def _query_column_properties(self, column_entity_id: str) -> Optional[Dict[str, Any]]:
        """Query column entity properties."""
        results = self.storage.query(
            """
            MATCH (c:Entity {id: $column_id})
            RETURN c.name AS name,
                   c.data_type AS data_type,
                   c.description AS description,
                   c.is_nullable AS is_nullable,
                   c.is_repeated AS is_repeated,
                   c.full_path AS full_path,
                   c.pii_detected AS pii_detected,
                   c.pii_types AS pii_types,
                   c.sample_values AS sample_values
            """,
            {"column_id": column_entity_id},
        )

        if not results:
            return None
        return results[0]

    def _query_column_same_as(self, column_entity_id: str) -> Optional[str]:
        """Query SAME_AS linked column descriptions (dbt column, catalog column)."""
        results = self.storage.query(
            """
            MATCH (c:Entity {id: $column_id})-[r]-(linked:Entity)
            WHERE type(r) CONTAINS 'SAME_AS'
              AND linked.entity_type = 'column'
              AND linked.description IS NOT NULL
              AND linked.description <> ''
            RETURN linked.description AS description
            LIMIT 1
            """,
            {"column_id": column_entity_id},
        )

        if results:
            return results[0].get("description")
        return None

    def _query_column_upstream(self, column_entity_id: str) -> List[Dict[str, Any]]:
        """Query DERIVED_FROM upstream columns."""
        results = self.storage.query(
            """
            MATCH (c:Entity {id: $column_id})-[r]->(upstream:Entity)
            WHERE type(r) CONTAINS 'DERIVED_FROM'
              AND upstream.entity_type = 'column'
            OPTIONAL MATCH (parent:Entity)-[rp]->(upstream)
            WHERE type(rp) CONTAINS 'HAS_COLUMN'
            RETURN upstream.name AS name,
                   parent.name AS table,
                   r.transformation AS transformation
            """,
            {"column_id": column_entity_id},
        )

        return [
            {
                "name": r.get("name", ""),
                "table": r.get("table", ""),
                "transformation": r.get("transformation"),
            }
            for r in results
            if r.get("name") is not None
        ]

    def _query_column_foreign_keys(self, column_entity_id: str) -> List[Dict[str, Any]]:
        """Query FOREIGN_KEY references from this column."""
        results = self.storage.query(
            """
            MATCH (c:Entity {id: $column_id})-[r]->(target:Entity)
            WHERE type(r) CONTAINS 'FOREIGN_KEY'
              AND target.entity_type = 'column'
            OPTIONAL MATCH (parent:Entity)-[rp]->(target)
            WHERE type(rp) CONTAINS 'HAS_COLUMN'
            RETURN target.name AS target_column,
                   parent.name AS target_table
            """,
            {"column_id": column_entity_id},
        )

        return [
            {
                "target_column": r.get("target_column", ""),
                "target_table": r.get("target_table", ""),
            }
            for r in results
            if r.get("target_column") is not None
        ]

    def _query_column_glossary(self, column_entity_id: str) -> List[Dict[str, Any]]:
        """Query glossary terms linked to this column."""
        results = self.storage.query(
            """
            MATCH (term:Entity)-[r]->(c:Entity {id: $column_id})
            WHERE term.entity_type = 'glossary_term'
              AND (type(r) CONTAINS 'DEFINES' OR type(r) CONTAINS 'APPLIES_TO')
            RETURN term.name AS term,
                   term.description AS definition,
                   type(r) AS match_type
            """,
            {"column_id": column_entity_id},
        )

        terms = []
        for r in results:
            match_type = r.get("match_type", "")
            match_type = match_type.replace("RelationshipType.", "") if match_type else ""
            terms.append(
                {
                    "term": r.get("term", ""),
                    "definition": r.get("definition", ""),
                    "match_type": match_type,
                }
            )
        return terms

    def _query_column_tags(self, column_entity_id: str) -> List[Dict[str, str]]:
        """Query tags for a column."""
        results = self.storage.query(
            """
            MATCH (c:Entity {id: $column_id})-[r]->(tag:Entity)
            WHERE type(r) CONTAINS 'HAS_TAG'
            RETURN tag.name AS key, tag.value AS value
            """,
            {"column_id": column_entity_id},
        )

        tags = []
        for r in results:
            key = r.get("key") or ""
            value = r.get("value") or ""
            if key or value:
                tags.append({"key": key, "value": value})
        return tags

    def _query_sibling_descriptions(
        self, table_entity_id: str, exclude_column_id: str
    ) -> List[Dict[str, str]]:
        """Query descriptions of sibling columns in the same table.

        Used by the INCREMENTAL strategy to provide already-documented
        column descriptions as context for undocumented columns.
        """
        results = self.storage.query(
            """
            MATCH (t:Entity {id: $table_id})-[r]->(sibling:Entity)
            WHERE type(r) CONTAINS 'HAS_COLUMN'
              AND sibling.entity_type = 'column'
              AND sibling.id <> $exclude_id
              AND sibling.description IS NOT NULL
              AND sibling.description <> ''
            RETURN sibling.name AS column_name,
                   sibling.description AS description
            ORDER BY sibling.ordinal_position
            """,
            {"table_id": table_entity_id, "exclude_id": exclude_column_id},
        )

        return [
            {
                "column_name": r.get("column_name", ""),
                "description": r.get("description", ""),
            }
            for r in results
        ]

    # --- Utility methods ---

    @staticmethod
    def _parse_entity_id(entity_id: str) -> tuple:
        """Parse entity_id to extract project and dataset.

        Handles formats like:
        - bigquery:project.dataset.table
        - dbt:project.model_name
        - other:id

        Returns:
            Tuple of (project, dataset). May return empty strings.
        """
        # Strip prefix (bigquery:, dbt:, etc.)
        if ":" in entity_id:
            _, remainder = entity_id.split(":", 1)
        else:
            remainder = entity_id

        parts = remainder.split(".")
        if len(parts) >= 3:
            return parts[0], parts[1]
        elif len(parts) == 2:
            return parts[0], ""
        else:
            return "", ""
