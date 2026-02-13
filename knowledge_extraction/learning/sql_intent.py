"""SQL Intent Reconstruction module.

Three-layer SQL→Intent reconstruction pipeline:
- Layer A: Structural parse using sqlglot
- Layer D: Graph enrichment (entity resolution, glossary matching)
- Layer E: LLM reconstruction (optional fallback)

Phase 24: Query Intent Reconstruction & Adaptive Concept Resolution.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
import logging

import sqlglot
import sqlglot.expressions as exp

from .query_record_models import IntentType

logger = logging.getLogger(__name__)


@dataclass
class StructuredQuery:
    """Layer A output: structural SQL parse from sqlglot."""

    tables: List[Dict[str, Any]] = field(default_factory=list)
    # [{name, alias, schema, fqn}]
    columns: List[Dict[str, Any]] = field(default_factory=list)
    # [{name, table_alias, positions}]
    aggregations: List[Dict[str, Any]] = field(default_factory=list)
    # [{function, column, alias}]
    filters: List[Dict[str, Any]] = field(default_factory=list)
    # [{column, operator, value, is_temporal}]
    joins: List[Dict[str, Any]] = field(default_factory=list)
    # [{left_table, right_table, join_type, condition}]
    group_by: List[str] = field(default_factory=list)
    order_by: List[Dict[str, Any]] = field(default_factory=list)
    # [{column, direction}]
    limit: Optional[int] = None
    has_subquery: bool = False
    cte_names: List[str] = field(default_factory=list)


@dataclass
class EnrichedQuery:
    """Layer D output: graph-enriched query with resolved entities."""

    structural: StructuredQuery
    resolved_tables: List[Dict[str, Any]] = field(default_factory=list)
    resolved_columns: List[Dict[str, Any]] = field(default_factory=list)
    glossary_terms: List[Dict[str, Any]] = field(default_factory=list)
    metrics: List[Dict[str, Any]] = field(default_factory=list)
    intent_type: Optional[IntentType] = None
    domain: Optional[str] = None
    reconstructed_nl: Optional[str] = None
    enrichment_confidence: float = 0.0


class SQLIntentReconstructor:
    """SQL→Intent reconstruction pipeline.

    Three-layer pipeline:
    1. Layer A: Structural parse (sqlglot)
    2. Layer D: Graph enrichment (entity lookup, glossary matching)
    3. Layer E: LLM reconstruction (optional fallback)
    """

    # Temporal column patterns for trend detection
    TEMPORAL_PATTERNS = [
        "date",
        "time",
        "timestamp",
        "month",
        "year",
        "quarter",
        "week",
        "day",
    ]

    # Window functions indicating temporal comparison
    WINDOW_FUNCTIONS = ["LAG", "LEAD", "ROW_NUMBER", "RANK", "DENSE_RANK"]

    def __init__(
        self,
        storage,  # GraphStorageAdapter
        llm_client: Optional[Any] = None,
    ):
        self._storage = storage
        self._llm_client = llm_client

    def parse_sql(self, sql: str) -> StructuredQuery:
        """Layer A: Structural parse using sqlglot.

        Parses BigQuery SQL into structured components using AST traversal.

        Args:
            sql: BigQuery SQL query string

        Returns:
            StructuredQuery with all extracted components

        Raises:
            ValueError: If sqlglot cannot parse the SQL
        """
        try:
            # Parse with BigQuery dialect
            parsed = sqlglot.parse_one(sql, dialect="bigquery")
        except Exception as e:
            raise ValueError(f"Failed to parse SQL: {e}")

        result = StructuredQuery()

        # Extract tables (FROM, JOIN)
        result.tables = self._extract_tables(parsed)

        # Extract columns (SELECT list)
        result.columns = self._extract_columns(parsed)

        # Extract aggregations
        result.aggregations = self._extract_aggregations(parsed)

        # Extract filters (WHERE)
        result.filters = self._extract_filters(parsed)

        # Extract joins
        result.joins = self._extract_joins(parsed)

        # Extract GROUP BY
        result.group_by = self._extract_group_by(parsed)

        # Extract ORDER BY
        result.order_by = self._extract_order_by(parsed)

        # Extract LIMIT
        result.limit = self._extract_limit(parsed)

        # Detect subqueries
        result.has_subquery = self._has_subquery(parsed)

        # Extract CTE names
        result.cte_names = self._extract_cte_names(parsed)

        return result

    def _extract_tables(self, parsed: exp.Expression) -> List[Dict[str, Any]]:
        """Extract table references from FROM and JOIN clauses."""
        tables = []
        for table_node in parsed.find_all(exp.Table):
            table_info = {
                "name": table_node.name,
                "alias": table_node.alias or None,
                "schema": table_node.db or None,
                "fqn": table_node.sql(dialect="bigquery"),
            }
            tables.append(table_info)
        return tables

    def _extract_columns(self, parsed: exp.Expression) -> List[Dict[str, Any]]:
        """Extract columns from SELECT list."""
        columns = []
        if isinstance(parsed, exp.Select):
            for i, projection in enumerate(parsed.expressions):
                if isinstance(projection, exp.Column):
                    columns.append(
                        {
                            "name": projection.name,
                            "table_alias": (
                                projection.table if hasattr(projection, "table") else None
                            ),
                            "positions": [i],
                        }
                    )
                elif isinstance(projection, exp.Alias):
                    # Handle aliased columns
                    if isinstance(projection.this, exp.Column):
                        columns.append(
                            {
                                "name": projection.this.name,
                                "table_alias": (
                                    projection.this.table
                                    if hasattr(projection.this, "table")
                                    else None
                                ),
                                "positions": [i],
                                "alias": projection.alias,
                            }
                        )
        return columns

    def _extract_aggregations(self, parsed: exp.Expression) -> List[Dict[str, Any]]:
        """Extract aggregation functions (SUM, COUNT, AVG, etc.)."""
        aggregations = []
        for agg_node in parsed.find_all(exp.AggFunc):
            agg_info = {
                "function": agg_node.__class__.__name__.upper(),
                "column": (
                    agg_node.this.name if isinstance(agg_node.this, exp.Column) else None
                ),
                "alias": None,
            }
            # Check if the aggregation has an alias
            parent = agg_node.parent
            if isinstance(parent, exp.Alias):
                agg_info["alias"] = parent.alias
            aggregations.append(agg_info)
        return aggregations

    def _extract_filters(self, parsed: exp.Expression) -> List[Dict[str, Any]]:
        """Extract WHERE clause filters."""
        filters = []
        for where_node in parsed.find_all(exp.Where):
            # Walk the where condition tree
            for condition in where_node.find_all(exp.Predicate):
                filter_info = self._parse_filter_condition(condition)
                if filter_info:
                    filters.append(filter_info)
        return filters

    def _parse_filter_condition(self, condition: exp.Expression) -> Optional[Dict[str, Any]]:
        """Parse a single filter condition."""
        # Handle various comparison operators
        if isinstance(condition, (exp.EQ, exp.NEQ, exp.GT, exp.GTE, exp.LT, exp.LTE)):
            left = condition.left
            right = condition.right
            column_name = None
            if isinstance(left, exp.Column):
                column_name = left.name
            elif isinstance(right, exp.Column):
                column_name = right.name

            if column_name:
                is_temporal = any(
                    pattern in column_name.lower() for pattern in self.TEMPORAL_PATTERNS
                )
                # Check if any temporal functions are used
                if not is_temporal:
                    for temporal_func in ["DATE_TRUNC", "DATE_SUB", "DATE_ADD"]:
                        if temporal_func in condition.sql(dialect="bigquery").upper():
                            is_temporal = True
                            break

                return {
                    "column": column_name,
                    "operator": condition.__class__.__name__,
                    "value": right.sql(dialect="bigquery") if isinstance(left, exp.Column) else left.sql(dialect="bigquery"),
                    "is_temporal": is_temporal,
                }
        return None

    def _extract_joins(self, parsed: exp.Expression) -> List[Dict[str, Any]]:
        """Extract JOIN clauses."""
        joins = []
        for join_node in parsed.find_all(exp.Join):
            join_info = {
                "right_table": (
                    join_node.this.name if isinstance(join_node.this, exp.Table) else None
                ),
                "join_type": join_node.args.get("kind", "JOIN"),
                "condition": (
                    join_node.args["on"].sql(dialect="bigquery")
                    if "on" in join_node.args
                    else None
                ),
            }
            joins.append(join_info)
        return joins

    def _extract_group_by(self, parsed: exp.Expression) -> List[str]:
        """Extract GROUP BY columns."""
        group_by_cols = []
        for group_node in parsed.find_all(exp.Group):
            for expr in group_node.expressions:
                if isinstance(expr, exp.Column):
                    group_by_cols.append(expr.name)
                else:
                    # Handle expressions like DATE_TRUNC(...)
                    group_by_cols.append(expr.sql(dialect="bigquery"))
        return group_by_cols

    def _extract_order_by(self, parsed: exp.Expression) -> List[Dict[str, Any]]:
        """Extract ORDER BY clause."""
        order_by = []
        for order_node in parsed.find_all(exp.Order):
            for ordered in order_node.expressions:
                if isinstance(ordered, exp.Ordered):
                    column = ordered.this
                    order_by.append(
                        {
                            "column": (
                                column.name
                                if isinstance(column, exp.Column)
                                else column.sql(dialect="bigquery")
                            ),
                            "direction": "DESC" if ordered.args.get("desc") else "ASC",
                        }
                    )
        return order_by

    def _extract_limit(self, parsed: exp.Expression) -> Optional[int]:
        """Extract LIMIT value."""
        for limit_node in parsed.find_all(exp.Limit):
            # sqlglot stores LIMIT value in .expression, not .this
            limit_expr = limit_node.expression or limit_node.this
            if isinstance(limit_expr, exp.Literal):
                try:
                    return int(limit_expr.this)
                except (ValueError, AttributeError):
                    pass
        return None

    def _has_subquery(self, parsed: exp.Expression) -> bool:
        """Check if query contains subqueries."""
        return any(parsed.find_all(exp.Subquery))

    def _extract_cte_names(self, parsed: exp.Expression) -> List[str]:
        """Extract CTE (WITH clause) names."""
        cte_names = []
        for cte_node in parsed.find_all(exp.CTE):
            if cte_node.alias:
                cte_names.append(cte_node.alias)
        return cte_names

    def infer_intent(self, structured: StructuredQuery) -> IntentType:
        """Infer query intent from structural signals.

        Intent inference rules (from TDD Section 4.2):
        - Has aggregation + GROUP BY → aggregate
        - Has ORDER BY DESC + LIMIT → rank
        - Has temporal column in GROUP BY → trend
        - Has 2+ GROUP BY dims + aggregation → compare
        - Has LAG/LEAD or self-join → compare_temporal
        - Has WHERE filters, no aggregation → filter
        - Default → lookup
        """
        # Check for window functions indicating temporal comparison
        has_window_func = any(
            agg.get("function") in self.WINDOW_FUNCTIONS
            for agg in structured.aggregations
        )

        # Check for self-join (same table appears multiple times with different aliases)
        table_names = [t["name"] for t in structured.tables]
        has_self_join = len(table_names) != len(set(table_names))

        if has_window_func or has_self_join:
            return IntentType.COMPARE_TEMPORAL

        # Check for aggregation + GROUP BY
        has_aggregation = len(structured.aggregations) > 0
        has_group_by = len(structured.group_by) > 0

        # Check for temporal GROUP BY
        has_temporal_group_by = any(
            any(pattern in gb.lower() for pattern in self.TEMPORAL_PATTERNS)
            for gb in structured.group_by
        )

        if has_temporal_group_by:
            return IntentType.TREND

        # Check for rank pattern (ORDER BY + LIMIT)
        has_order_by_desc = any(
            order.get("direction") == "DESC" for order in structured.order_by
        )
        has_limit = structured.limit is not None

        if has_order_by_desc and has_limit:
            return IntentType.RANK

        # Check for multi-dimensional comparison
        if has_group_by and len(structured.group_by) >= 2 and has_aggregation:
            return IntentType.COMPARE

        # Check for aggregation
        if has_aggregation and has_group_by:
            return IntentType.AGGREGATE

        # Check for filters without aggregation
        if len(structured.filters) > 0 and not has_aggregation:
            return IntentType.FILTER

        # Default
        return IntentType.LOOKUP

    def generate_template_nl(
        self, structured: StructuredQuery, enriched: EnrichedQuery
    ) -> Optional[str]:
        """Generate natural language from templates for common patterns.

        Template patterns (from TDD Section 4.2):
        - "SUM(col) GROUP BY dim ORDER BY DESC LIMIT N" → "Top {N} {dim}s by total {col}"
        - "COUNT(*) GROUP BY month" → "Monthly count"
        - "SUM(col) GROUP BY dim" → "Total {col} by {dim}"
        """
        intent = enriched.intent_type
        if not intent:
            return None

        # Pattern: Top N by metric
        if intent == IntentType.RANK and structured.limit:
            if structured.aggregations and structured.group_by:
                agg = structured.aggregations[0]
                dimension = structured.group_by[0]
                metric = agg.get("column") or agg.get("function").lower()
                return f"Top {structured.limit} {dimension}s by total {metric}"

        # Pattern: Temporal trend
        if intent == IntentType.TREND:
            if structured.aggregations:
                agg = structured.aggregations[0]
                if "COUNT" in agg.get("function", ""):
                    # Find the temporal dimension
                    temporal_dim = next(
                        (
                            gb
                            for gb in structured.group_by
                            if any(p in gb.lower() for p in self.TEMPORAL_PATTERNS)
                        ),
                        None,
                    )
                    if temporal_dim:
                        return f"{temporal_dim.capitalize()} count"
                else:
                    metric = agg.get("column") or agg.get("function").lower()
                    return f"{structured.group_by[0].capitalize()} {metric} trend"

        # Pattern: Aggregate by dimension
        if intent == IntentType.AGGREGATE and structured.group_by:
            if structured.aggregations:
                agg = structured.aggregations[0]
                dimension = structured.group_by[0]
                metric = agg.get("column") or agg.get("function").lower()
                agg_func = agg.get("function", "total").lower()
                return f"Total {metric} by {dimension}"

        return None

    def enrich_from_graph(self, structured: StructuredQuery) -> EnrichedQuery:
        """Layer D: Graph enrichment.

        For each table in structured.tables:
        1. Query Neo4j for Entity nodes matching by name/FQN
        2. Retrieve tags, domain, descriptions
        3. Traverse to glossary terms via DEFINES/APPLIES_TO
        4. Find metric definitions via USES_MEASURE

        For each column:
        1. Match to Column entities
        2. Find glossary term mappings

        Infer intent_type and generate template NL.
        """
        enriched = EnrichedQuery(structural=structured)

        # Resolve tables from graph
        for table in structured.tables:
            table_name = table["name"]
            # Query for matching entities
            resolved = self._resolve_table_from_graph(table_name)
            if resolved:
                enriched.resolved_tables.extend(resolved)

        # Resolve columns from graph
        for column in structured.columns:
            column_name = column["name"]
            table_alias = column.get("table_alias")
            resolved = self._resolve_column_from_graph(column_name, table_alias)
            if resolved:
                enriched.resolved_columns.extend(resolved)

        # Traverse to glossary terms
        if enriched.resolved_tables:
            glossary_terms = self._find_glossary_terms(enriched.resolved_tables)
            enriched.glossary_terms = glossary_terms

            # Extract domain from most common tag
            if glossary_terms:
                # Simple heuristic: use the first glossary term's domain
                enriched.domain = glossary_terms[0].get("domain")

        # Infer intent type
        enriched.intent_type = self.infer_intent(structured)

        # Generate template NL
        template_nl = self.generate_template_nl(structured, enriched)
        if template_nl:
            enriched.reconstructed_nl = template_nl
            enriched.enrichment_confidence = 0.7
        else:
            enriched.enrichment_confidence = 0.4

        return enriched

    def _resolve_table_from_graph(self, table_name: str) -> List[Dict[str, Any]]:
        """Query Neo4j for entities matching table name."""
        # Handle backtick-quoted names
        clean_name = table_name.replace("`", "")

        # Try exact name match or FQN suffix match
        query = """
        MATCH (e:Entity)
        WHERE e.entity_type IN ['table', 'dbt_model', 'catalog_entry']
          AND (e.name = $name OR e.id ENDS WITH $name)
        RETURN e.id AS entity_id, e.name AS name, e.entity_type AS entity_type,
               e.description AS description
        LIMIT 5
        """
        try:
            results = self._storage.query(query, {"name": clean_name})
            return results or []
        except Exception as e:
            logger.warning(f"Failed to resolve table {table_name}: {e}")
            return []

    def _resolve_column_from_graph(
        self, column_name: str, table_alias: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Query Neo4j for column entities."""
        query = """
        MATCH (e:Entity)
        WHERE e.entity_type = 'column' AND e.name = $name
        RETURN e.id AS entity_id, e.name AS name, e.data_type AS data_type
        LIMIT 5
        """
        try:
            results = self._storage.query(query, {"name": column_name})
            return results or []
        except Exception as e:
            logger.warning(f"Failed to resolve column {column_name}: {e}")
            return []

    def _find_glossary_terms(
        self, resolved_tables: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Traverse from tables to glossary terms via DEFINES/APPLIES_TO."""
        if not resolved_tables:
            return []

        entity_ids = [t["entity_id"] for t in resolved_tables]

        # Query with CONTAINS to handle RelationshipType enum backtick gotcha
        query = """
        MATCH (e:Entity)-[r]->(gt:Entity)
        WHERE e.id IN $entity_ids
          AND gt.entity_type = 'glossary_term'
          AND (type(r) CONTAINS 'DEFINES' OR type(r) CONTAINS 'APPLIES_TO')
        RETURN DISTINCT gt.id AS entity_id, gt.name AS name,
               gt.description AS description, gt.domain AS domain
        LIMIT 10
        """
        try:
            results = self._storage.query(query, {"entity_ids": entity_ids})
            return results or []
        except Exception as e:
            logger.warning(f"Failed to find glossary terms: {e}")
            return []

    async def reconstruct_intent(self, sql: str) -> EnrichedQuery:
        """Full pipeline: parse → enrich → (optional LLM).

        If enrichment_confidence < 0.6 and llm_client available:
          Call LLM to reconstruct natural language question.
        """
        # Layer A: Parse SQL
        structured = self.parse_sql(sql)

        # Layer D: Enrich from graph
        enriched = self.enrich_from_graph(structured)

        # Layer E: Optional LLM reconstruction
        if enriched.enrichment_confidence < 0.6 and self._llm_client:
            try:
                llm_nl = await self._reconstruct_with_llm(sql, enriched)
                if llm_nl:
                    enriched.reconstructed_nl = llm_nl
                    enriched.enrichment_confidence = 0.8
            except Exception as e:
                logger.warning(f"LLM reconstruction failed: {e}")

        return enriched

    async def _reconstruct_with_llm(
        self, sql: str, enriched: EnrichedQuery
    ) -> Optional[str]:
        """Use LLM to reconstruct natural language question from SQL."""
        # Placeholder for LLM integration
        # In practice, this would call the LLM client with a prompt like:
        # "Given this SQL query, what was the original question in natural language?"
        # For now, return None to indicate LLM is not implemented
        logger.info("LLM reconstruction not implemented yet")
        return None

    async def batch_reconstruct(
        self, sql_list: List[str], rate_limit: int = 100
    ) -> List[EnrichedQuery]:
        """Batch processing for audit logs. Rate-limited LLM calls.

        Args:
            sql_list: List of SQL queries to reconstruct
            rate_limit: Max LLM calls per minute

        Returns:
            List of EnrichedQuery results
        """
        results = []
        for sql in sql_list:
            try:
                enriched = await self.reconstruct_intent(sql)
                results.append(enriched)
            except Exception as e:
                logger.error(f"Failed to reconstruct SQL: {e}")
                # Create a minimal result
                results.append(
                    EnrichedQuery(
                        structural=StructuredQuery(),
                        intent_type=IntentType.LOOKUP,
                        enrichment_confidence=0.0,
                    )
                )

        return results
