"""
Table Scorer Service for ranking table suggestions.

Provides intelligent table suggestions based on SQL context, user role,
query frequency, and co-occurrence patterns.
"""

from dataclasses import dataclass
from typing import List, Optional, Dict, Any, Tuple

from ...models.sql_assistant.requests import SqlAssistantOptions
from ...models.sql_assistant.common import UserRole
from ...models.sql_assistant.responses import (
    SqlAnalysisResult,
    TableSuggestion,
    ColumnInfo,
    TableMetadata,
)


@dataclass
class ScoringWeights:
    """Configurable weights for table scoring."""

    name_match: int = 40  # Table name appears in query
    column_match: int = 10  # Per matching column
    query_frequency: int = 15  # High usage frequency
    already_in_query: int = 30  # Already referenced
    role_preference: int = 15  # Role-based boost
    co_occurrence: int = 10  # Often queried with current tables


class TableScorerService:
    """Service for scoring and ranking table suggestions."""

    def __init__(
        self,
        graph_client=None,
        usage_client=None,
        logger=None,
    ):
        """
        Initialize the table scorer service.

        Args:
            graph_client: Client for Knowledge Graph API
            usage_client: Client for usage statistics
            logger: Optional logger instance
        """
        self._graph_client = graph_client
        self._usage_client = usage_client
        self._logger = logger
        self._weights = ScoringWeights()

    async def suggest(
        self,
        sql_analysis: SqlAnalysisResult,
        role: Optional[UserRole],
        options: SqlAssistantOptions,
    ) -> List[TableSuggestion]:
        """
        Generate ranked table suggestions based on SQL context.

        Scoring factors:
        1. Name match (40 pts) - Table name appears in query
        2. Column match (10 pts each) - Columns match query references
        3. Query frequency (15 pts) - High usage in query logs
        4. Already in query (30 pts) - Already referenced
        5. Role preference (15 pts) - Preferred by user's role
        6. Co-occurrence (10 pts) - Often queried together

        Args:
            sql_analysis: Parsed SQL analysis result
            role: User's role for role-based suggestions
            options: Configuration options

        Returns:
            List of ranked table suggestions
        """
        # Get candidate tables from graph
        candidates = await self._get_candidate_tables(
            sql_analysis=sql_analysis,
            limit=options.max_table_suggestions * 3,  # Fetch more, then rank
        )

        # Get current tables for co-occurrence scoring
        current_table_names = {t.name.lower() for t in sql_analysis.detected_tables}

        # Get role preferences if role specified
        role_preferred_tables: set = set()
        if role:
            role_preferred_tables = await self._get_role_preferred_tables(role)

        # Score each candidate
        scored_suggestions = []
        for candidate in candidates:
            score, reasons = await self._score_table(
                candidate=candidate,
                sql_analysis=sql_analysis,
                current_tables=current_table_names,
                role_preferred=candidate.get("table_name", "").lower()
                in role_preferred_tables,
            )

            scored_suggestions.append({
                "candidate": candidate,
                "score": score,
                "reasons": reasons,
            })

        # Sort by score descending
        scored_suggestions.sort(key=lambda x: x["score"], reverse=True)

        # Convert to response format
        suggestions = []
        for item in scored_suggestions[: options.max_table_suggestions]:
            suggestion = await self._build_suggestion(
                candidate=item["candidate"],
                score=item["score"],
                reasons=item["reasons"],
                include_columns=options.include_columns,
            )
            suggestions.append(suggestion)

        return suggestions

    async def _get_candidate_tables(
        self,
        sql_analysis: SqlAnalysisResult,
        limit: int,
    ) -> List[Dict[str, Any]]:
        """Get candidate tables from the knowledge graph."""
        if not self._graph_client:
            # Return empty list if no graph client configured
            return self._get_mock_candidates(sql_analysis)

        # Search by referenced table names
        table_names = [t.name for t in sql_analysis.detected_tables]

        # Search by column names for tables containing those columns
        column_names = [c.name for c in sql_analysis.detected_columns]

        try:
            # Call graph API to search for tables
            candidates = await self._graph_client.search_tables(
                table_names=table_names,
                column_names=column_names,
                limit=limit,
            )
            return candidates
        except Exception as e:
            if self._logger:
                self._logger.warning(f"Failed to get candidate tables: {e}")
            return self._get_mock_candidates(sql_analysis)

    def _get_mock_candidates(
        self, sql_analysis: SqlAnalysisResult
    ) -> List[Dict[str, Any]]:
        """Return mock candidates when graph client is unavailable."""
        candidates = []
        seen_names = set()

        # Create candidates from detected tables, deduplicated by name
        for table in sql_analysis.detected_tables:
            name_lower = table.name.lower()
            if name_lower in seen_names:
                continue
            seen_names.add(name_lower)
            candidates.append({
                "table_id": f"mock:{table.name}",
                "table_name": table.name,
                "fully_qualified_name": table.fully_qualified or table.name,
                "columns": [],
                "columns_detail": [],
                "row_count": 10000,
                "query_frequency": 100,
            })

        return candidates

    async def _score_table(
        self,
        candidate: Dict[str, Any],
        sql_analysis: SqlAnalysisResult,
        current_tables: set,
        role_preferred: bool,
    ) -> Tuple[int, List[str]]:
        """Calculate score and reasons for a table."""
        score = 50  # Base score
        reasons = []

        table_name_lower = candidate.get("table_name", "").lower()

        # Name match
        query_table_names = {t.name.lower() for t in sql_analysis.detected_tables}
        if table_name_lower in query_table_names:
            score += self._weights.name_match
            reasons.append("Exact name match in query")

        # Column match
        query_column_names = {c.name.lower() for c in sql_analysis.detected_columns}
        candidate_columns = {
            c.lower() for c in candidate.get("columns", []) if isinstance(c, str)
        }
        matching_columns = query_column_names & candidate_columns
        if matching_columns:
            score += len(matching_columns) * self._weights.column_match
            cols_display = ", ".join(list(matching_columns)[:3])
            if len(matching_columns) > 3:
                cols_display += f" (+{len(matching_columns) - 3} more)"
            reasons.append(f"Contains columns: {cols_display}")

        # Query frequency
        query_count = candidate.get("query_frequency", 0)
        if query_count > 1000:
            score += self._weights.query_frequency
            reasons.append(f"High query frequency ({query_count:,}/month)")
        elif query_count > 100:
            score += self._weights.query_frequency // 2
            reasons.append(f"Moderate query frequency ({query_count:,}/month)")

        # Already in query
        if table_name_lower in current_tables:
            score += self._weights.already_in_query
            reasons.append("Already referenced in query")

        # Role preference
        if role_preferred:
            score += self._weights.role_preference
            reasons.append("Preferred for your role")

        # Co-occurrence with current tables
        co_occurrence = await self._get_co_occurrence(table_name_lower, current_tables)
        if co_occurrence > 0.5:
            score += self._weights.co_occurrence
            reasons.append(
                f"Frequently queried together ({int(co_occurrence * 100)}%)"
            )
        elif co_occurrence > 0.2:
            score += self._weights.co_occurrence // 2
            reasons.append(
                f"Sometimes queried together ({int(co_occurrence * 100)}%)"
            )

        return min(score, 100), reasons  # Cap at 100

    async def _get_role_preferred_tables(self, role: UserRole) -> set:
        """Get tables preferred by a specific role."""
        if not self._graph_client:
            return set()

        try:
            # Query graph for role-table preferences
            preferences = await self._graph_client.get_role_preferences(role.value)
            return {p.get("table_name", "").lower() for p in preferences}
        except Exception as e:
            if self._logger:
                self._logger.warning(f"Failed to get role preferences: {e}")
            return set()

    async def _get_co_occurrence(self, table: str, current_tables: set) -> float:
        """Get co-occurrence score between table and current tables."""
        if not current_tables or not self._usage_client:
            return 0.0

        try:
            # Query usage statistics for co-occurrence
            co_occurrence = await self._usage_client.get_co_occurrence(
                table, list(current_tables)
            )
            return co_occurrence
        except Exception as e:
            if self._logger:
                self._logger.warning(f"Failed to get co-occurrence: {e}")
            return 0.0

    async def _build_suggestion(
        self,
        candidate: Dict[str, Any],
        score: int,
        reasons: List[str],
        include_columns: bool,
    ) -> TableSuggestion:
        """Build a TableSuggestion response object."""
        columns = None
        if include_columns:
            columns_detail = candidate.get("columns_detail", [])
            if columns_detail:
                columns = [
                    ColumnInfo(
                        name=c.get("name", ""),
                        type=c.get("type", "STRING"),
                        is_pii=c.get("is_pii", False),
                        description=c.get("description"),
                    )
                    for c in columns_detail
                ]

        # Parse last_modified if it's a string
        last_modified = candidate.get("last_modified")
        if isinstance(last_modified, str):
            from datetime import datetime

            try:
                last_modified = datetime.fromisoformat(
                    last_modified.replace("Z", "+00:00")
                )
            except (ValueError, AttributeError):
                last_modified = None

        return TableSuggestion(
            table_id=candidate.get("table_id", f"unknown:{candidate.get('table_name')}"),
            table_name=candidate.get("table_name", ""),
            fully_qualified_name=candidate.get(
                "fully_qualified_name", candidate.get("table_name", "")
            ),
            confidence=score,
            reasons=reasons,
            columns=columns,
            metadata=TableMetadata(
                row_count=candidate.get("row_count"),
                size_bytes=candidate.get("size_bytes"),
                last_modified=last_modified,
                quality_score=candidate.get("quality_score"),
                query_frequency=candidate.get("query_frequency"),
            ),
        )
