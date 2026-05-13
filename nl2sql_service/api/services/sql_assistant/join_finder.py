"""
Join Finder Service for discovering join paths between tables.

Suggests join conditions based on foreign keys, usage patterns,
and inferred relationships.
"""

from typing import List, Optional, Dict, Any

from ...models.sql_assistant.common import UserRole, JoinSource
from ...models.sql_assistant.responses import (
    DetectedTable,
    JoinSuggestion,
)


class JoinFinderService:
    """Service for finding join paths between tables."""

    def __init__(
        self,
        graph_client=None,
        usage_client=None,
        logger=None,
    ):
        """
        Initialize the join finder service.

        Args:
            graph_client: Client for Knowledge Graph API
            usage_client: Client for usage statistics
            logger: Optional logger instance
        """
        self._graph_client = graph_client
        self._usage_client = usage_client
        self._logger = logger

    async def find_joins(
        self,
        tables: List[DetectedTable],
        sql_context: Optional[str] = None,
        role: Optional[UserRole] = None,
    ) -> List[JoinSuggestion]:
        """
        Find join conditions between detected tables.

        Checks:
        1. Foreign key relationships in graph
        2. QUERIED_TOGETHER patterns from usage
        3. Inferred joins via shared column names/types

        Args:
            tables: List of tables to find joins between
            sql_context: The SQL query for context
            role: User role for preference ordering

        Returns:
            List of join suggestions
        """
        if len(tables) < 2:
            return []

        suggestions = []
        seen_conditions = set()

        # Deduplicate tables by name (SQL parser may find the same table multiple times)
        unique_tables = []
        seen_table_names = set()
        for t in tables:
            name_lower = t.name.lower()
            if name_lower not in seen_table_names:
                seen_table_names.add(name_lower)
                unique_tables.append(t)

        # Check each pair of unique tables (skip self-joins)
        for i, table1 in enumerate(unique_tables):
            for table2 in unique_tables[i + 1 :]:
                joins = await self._find_joins_between(table1, table2)
                for j in joins:
                    # Deduplicate by normalized join condition
                    key = (
                        j.from_table.lower(),
                        j.to_table.lower(),
                        (j.join_condition or "").lower(),
                    )
                    if key not in seen_conditions:
                        seen_conditions.add(key)
                        suggestions.append(j)

        # Sort by confidence descending
        suggestions.sort(key=lambda x: x.confidence, reverse=True)

        return suggestions

    async def _find_joins_between(
        self,
        table1: DetectedTable,
        table2: DetectedTable,
    ) -> List[JoinSuggestion]:
        """Find join conditions between two specific tables."""
        suggestions = []

        # Try foreign key lookup first
        fk_joins = await self._find_foreign_key_joins(table1, table2)
        suggestions.extend(fk_joins)

        # Try usage pattern lookup
        if not fk_joins:
            usage_joins = await self._find_usage_pattern_joins(table1, table2)
            suggestions.extend(usage_joins)

        # Try inferred joins (same column name/type)
        if not suggestions:
            inferred_joins = await self._find_inferred_joins(table1, table2)
            suggestions.extend(inferred_joins)

        return suggestions

    async def _find_foreign_key_joins(
        self,
        table1: DetectedTable,
        table2: DetectedTable,
    ) -> List[JoinSuggestion]:
        """Find joins based on foreign key relationships."""
        if not self._graph_client:
            return []

        try:
            # Query graph for FK relationships
            results = await self._graph_client.find_join_paths(
                table1=table1.name,
                table2=table2.name,
            )

            suggestions = []
            for result in results:
                if result.get("join_source") == "foreign_key":
                    suggestion = self._build_suggestion(
                        from_table=table1,
                        to_table=table2,
                        from_column=result.get("from_column"),
                        to_column=result.get("to_column"),
                        source=JoinSource.FOREIGN_KEY,
                        confidence=98,
                        explanation=f"Foreign key: {table1.name}.{result.get('from_column')} -> {table2.name}.{result.get('to_column')}",
                    )
                    suggestions.append(suggestion)

            return suggestions

        except Exception as e:
            if self._logger:
                self._logger.warning(f"Failed to find FK joins: {e}")
            return []

    async def _find_usage_pattern_joins(
        self,
        table1: DetectedTable,
        table2: DetectedTable,
    ) -> List[JoinSuggestion]:
        """Find joins based on query usage patterns."""
        if not self._usage_client:
            return []

        try:
            # Query usage statistics for common join patterns
            patterns = await self._usage_client.get_join_patterns(
                table1=table1.name,
                table2=table2.name,
            )

            suggestions = []
            for pattern in patterns:
                suggestion = self._build_suggestion(
                    from_table=table1,
                    to_table=table2,
                    from_column=pattern.get("from_column"),
                    to_column=pattern.get("to_column"),
                    source=JoinSource.USAGE_PATTERN,
                    confidence=min(85, 50 + int(pattern.get("frequency", 0) / 10)),
                    explanation=f"Common pattern: used in {pattern.get('frequency', 0)} queries",
                )
                suggestions.append(suggestion)

            return suggestions

        except Exception as e:
            if self._logger:
                self._logger.warning(f"Failed to find usage pattern joins: {e}")
            return []

    async def _find_inferred_joins(
        self,
        table1: DetectedTable,
        table2: DetectedTable,
    ) -> List[JoinSuggestion]:
        """Find joins by inferring from column names and types."""
        suggestions = []

        # Get columns for both tables
        columns1 = await self._get_table_columns(table1.name)
        columns2 = await self._get_table_columns(table2.name)

        # Look for matching column names that could be join keys
        potential_keys = self._find_potential_join_keys(columns1, columns2)

        for key1, key2, confidence in potential_keys:
            suggestion = self._build_suggestion(
                from_table=table1,
                to_table=table2,
                from_column=key1,
                to_column=key2,
                source=JoinSource.INFERRED,
                confidence=confidence,
                explanation=f"Inferred from matching columns: {key1} = {key2}",
            )
            suggestions.append(suggestion)

        return suggestions

    async def _get_table_columns(self, table_name: str) -> List[Dict[str, Any]]:
        """Get column information for a table."""
        if not self._graph_client:
            # Return common column patterns for demo purposes
            return self._get_common_columns(table_name)

        try:
            columns = await self._graph_client.get_table_columns(
                table_name,
                include_tags=False,
            )
            return columns
        except Exception as e:
            if self._logger:
                self._logger.warning(f"Failed to get columns for {table_name}: {e}")
            return self._get_common_columns(table_name)

    def _get_common_columns(self, table_name: str) -> List[Dict[str, Any]]:
        """Return common column patterns for a table name."""
        common_patterns = {
            "orders": [
                {"name": "order_id", "type": "STRING"},
                {"name": "customer_id", "type": "STRING"},
                {"name": "product_id", "type": "STRING"},
                {"name": "revenue", "type": "FLOAT64"},
                {"name": "order_date", "type": "DATE"},
            ],
            "customers": [
                {"name": "customer_id", "type": "STRING"},
                {"name": "name", "type": "STRING"},
                {"name": "email", "type": "STRING"},
            ],
            "products": [
                {"name": "product_id", "type": "STRING"},
                {"name": "name", "type": "STRING"},
                {"name": "price", "type": "FLOAT64"},
            ],
            "users": [
                {"name": "user_id", "type": "STRING"},
                {"name": "name", "type": "STRING"},
                {"name": "email", "type": "STRING"},
            ],
        }

        table_lower = table_name.lower()
        if table_lower in common_patterns:
            return common_patterns[table_lower]

        # Generate generic columns based on table name
        singular = table_lower.rstrip("s")
        return [
            {"name": f"{singular}_id", "type": "STRING"},
            {"name": "id", "type": "STRING"},
            {"name": "name", "type": "STRING"},
            {"name": "created_at", "type": "TIMESTAMP"},
        ]

    def _find_potential_join_keys(
        self,
        columns1: List[Dict[str, Any]],
        columns2: List[Dict[str, Any]],
    ) -> List[tuple]:
        """
        Find potential join keys between two column sets.

        Returns list of (col1_name, col2_name, confidence) tuples.
        """
        potential_keys = []
        seen_pairs = set()

        col1_names = {c.get("name", "").lower(): c for c in columns1}
        col2_names = {c.get("name", "").lower(): c for c in columns2}

        # Pattern 1: Exact name match (e.g., customer_id = customer_id)
        for name1, col1 in col1_names.items():
            if name1 in col2_names:
                col2 = col2_names[name1]
                type_match = col1.get("type") == col2.get("type")
                is_id = "id" in name1.lower()
                confidence = 60 + (15 if type_match else 0) + (10 if is_id else 0)
                pair = (name1, name1)
                seen_pairs.add(pair)
                potential_keys.append((col1.get("name"), col2.get("name"), confidence))

        # Pattern 2: Table name prefix pattern (e.g., orders.id = order_items.order_id)
        for name1, col1 in col1_names.items():
            for name2, col2 in col2_names.items():
                pair = (name1, name2)
                if pair in seen_pairs:
                    continue
                if name1 == "id" and name2.endswith("_id"):
                    seen_pairs.add(pair)
                    potential_keys.append((col1.get("name"), col2.get("name"), 70))
                elif name2 == "id" and name1.endswith("_id"):
                    seen_pairs.add(pair)
                    potential_keys.append((col1.get("name"), col2.get("name"), 70))

        # Sort by confidence and return top matches
        potential_keys.sort(key=lambda x: x[2], reverse=True)
        return potential_keys[:3]

    def _build_suggestion(
        self,
        from_table: DetectedTable,
        to_table: DetectedTable,
        from_column: Optional[str],
        to_column: Optional[str],
        source: JoinSource,
        confidence: int,
        explanation: str,
    ) -> JoinSuggestion:
        """Build a JoinSuggestion object."""
        # Use aliases if available, fall back to fully qualified name, then bare name
        from_ref = from_table.alias or from_table.fully_qualified or from_table.name
        to_ref = to_table.alias or to_table.fully_qualified or to_table.name

        # Handle case where columns might be None
        if not from_column or not to_column:
            join_condition = f"{from_ref}.id = {to_ref}.id"
            snippet = f"{from_ref}.id = {to_ref}.id"
        else:
            join_condition = f"{from_ref}.{from_column} = {to_ref}.{to_column}"
            snippet = f"{from_ref}.{from_column} = {to_ref}.{to_column}"

        return JoinSuggestion(
            from_table=from_table.name,
            from_alias=from_table.alias,
            to_table=to_table.name,
            to_alias=to_table.alias,
            join_condition=join_condition,
            confidence=confidence,
            source=source,
            snippet=snippet,
            explanation=explanation,
        )

    async def suggest_for_tables(
        self,
        table_names: List[str],
        sql_context: Optional[str] = None,
    ) -> List[JoinSuggestion]:
        """
        Simplified method to suggest joins given just table names.

        Args:
            table_names: List of table names to find joins between
            sql_context: Optional SQL context

        Returns:
            List of join suggestions
        """
        # Convert names to DetectedTable objects
        tables = [DetectedTable(name=name) for name in table_names]
        return await self.find_joins(tables, sql_context)
