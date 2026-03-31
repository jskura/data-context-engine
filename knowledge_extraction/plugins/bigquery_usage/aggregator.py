"""
Statistics Aggregator for BigQuery Usage Data.

This module aggregates usage statistics from individual query log
entries into table-level and column-level metrics, as well as
co-occurrence patterns between tables.
"""

from collections import defaultdict
from typing import Dict, Iterator, Set, Any, Optional
from datetime import datetime
import logging

from .models import (
    TableUsageStats,
    ColumnUsageStats,
    TableCoOccurrence,
    JoinPathStats,
    UsageExtractionConfig,
)
from .query_parser import QueryParser, ParsedQuery, TableAliasResolver, JoinInfo

logger = logging.getLogger(__name__)


class StatsAggregator:
    """
    Aggregate usage statistics from query logs.

    Processes individual query log entries and aggregates them into
    meaningful statistics for tables, columns, and table pairs.
    """

    def __init__(self, config: Optional[UsageExtractionConfig] = None):
        """
        Initialize the aggregator.

        Args:
            config: Extraction configuration
        """
        self.config = config or UsageExtractionConfig()
        self.parser = QueryParser() if config.parse_query_text else None
        self.alias_resolver = TableAliasResolver(self.parser) if self.parser else None

        # Internal aggregation storage
        self._table_stats: Dict[str, Dict[str, Any]] = defaultdict(self._init_table_stats)
        self._column_stats: Dict[str, Dict[str, int]] = defaultdict(self._init_column_stats)
        self._co_occurrence: Dict[tuple, Dict[str, Any]] = defaultdict(self._init_co_occurrence)
        self._join_paths: Dict[tuple, Dict[str, Any]] = defaultdict(self._init_join_path)

        # Tracking
        self._query_count = 0
        self._window_start: Optional[datetime] = None
        self._window_end: Optional[datetime] = None

    @staticmethod
    def _init_table_stats() -> Dict[str, Any]:
        """Initialize table stats structure."""
        return {
            "query_count": 0,
            "users": set(),
            "select_count": 0,
            "insert_count": 0,
            "update_count": 0,
            "delete_count": 0,
            "merge_count": 0,
            "total_bytes": 0,
            "total_slot_ms": 0,
            "total_execution_time_ms": 0.0,
            "queries_by_hour": defaultdict(int),
            "queries_by_dow": defaultdict(int),
            "interactive_count": 0,
            "scheduled_count": 0,
            "service_count": 0
        }

    @staticmethod
    def _init_column_stats() -> Dict[str, int]:
        """Initialize column stats structure."""
        return {
            "select_count": 0,
            "filter_count": 0,
            "join_count": 0,
            "group_by_count": 0,
            "order_by_count": 0
        }

    @staticmethod
    def _init_co_occurrence() -> Dict[str, Any]:
        """Initialize co-occurrence structure."""
        return {
            "count": 0,
            "join_count": 0,
            "join_columns": defaultdict(lambda: {"count": 0, "join_types": defaultdict(int)}),
        }

    @staticmethod
    def _init_join_path() -> Dict[str, Any]:
        """Initialize join path accumulator."""
        return {
            "frequency": 0,
            "join_types": defaultdict(int),
            "first_seen": None,
            "last_seen": None,
        }

    def process_query_log(self, log_entry: Dict[str, Any]) -> None:
        """
        Process a single query log entry.

        Updates all internal statistics based on the entry.

        Args:
            log_entry: Query log entry from QueryLogReader
        """
        self._query_count += 1

        # Track time window
        creation_time = log_entry.get("creation_time")
        if creation_time:
            if isinstance(creation_time, str):
                creation_time = datetime.fromisoformat(creation_time.replace("Z", "+00:00"))
            if self._window_start is None or creation_time < self._window_start:
                self._window_start = creation_time
            if self._window_end is None or creation_time > self._window_end:
                self._window_end = creation_time

        # Extract tables from referenced_tables (always available)
        tables_in_query: Set[str] = set()
        referenced_tables = log_entry.get("referenced_tables", []) or []

        for ref in referenced_tables:
            if ref:
                # Handle both dict format (from BigQuery) and object format
                if isinstance(ref, dict):
                    fqn = f"{ref.get('project_id', '')}.{ref.get('dataset_id', '')}.{ref.get('table_id', '')}"
                else:
                    fqn = f"{ref.project_id}.{ref.dataset_id}.{ref.table_id}"
                tables_in_query.add(fqn)
                self._update_table_stats(fqn, log_entry, creation_time)

        # Parse query text for column usage if available and configured
        parsed: Optional[ParsedQuery] = None
        aliases: Dict[str, str] = {}
        query_text = log_entry.get("query")

        if query_text and self.parser and self.config.parse_query_text:
            parsed = self.parser.parse(query_text)
            if parsed.is_valid:
                aliases = self.alias_resolver.resolve_aliases(query_text)
                if self.config.extract_column_usage:
                    self._update_column_stats(parsed, aliases, tables_in_query)

        # Update co-occurrence (any two tables in same query)
        if self.config.create_co_occurrence_relationships and len(tables_in_query) > 1:
            tables_list = sorted(tables_in_query)
            for i, t1 in enumerate(tables_list):
                for t2 in tables_list[i + 1:]:
                    key = (t1, t2)
                    self._co_occurrence[key]["count"] += 1

                    # Check if they're joined (from parsed query)
                    if parsed and parsed.is_valid and parsed.columns_joined:
                        self._co_occurrence[key]["join_count"] += 1

        # Accumulate resolved join paths (column-to-column)
        if parsed and parsed.is_valid and parsed.columns_joined:
            self._accumulate_join_paths(
                parsed.columns_joined, aliases, tables_in_query, creation_time
            )

    def _update_table_stats(
        self,
        table_fqn: str,
        log_entry: Dict[str, Any],
        creation_time: Optional[datetime]
    ) -> None:
        """Update statistics for a single table."""
        stats = self._table_stats[table_fqn]
        stats["query_count"] += 1

        # User tracking
        user_email = log_entry.get("user_email")
        if user_email:
            stats["users"].add(user_email)

            # Classify user type based on email patterns
            if "@developer.gserviceaccount.com" in user_email:
                stats["service_count"] += 1
            elif "-compute@" in user_email:
                stats["service_count"] += 1
            elif ".iam.gserviceaccount.com" in user_email:
                stats["service_count"] += 1
            elif "scheduled" in user_email.lower():
                stats["scheduled_count"] += 1
            else:
                stats["interactive_count"] += 1

        # Statement type breakdown
        statement_type = (log_entry.get("statement_type") or "").upper()
        if statement_type == "SELECT":
            stats["select_count"] += 1
        elif statement_type == "INSERT":
            stats["insert_count"] += 1
        elif statement_type == "UPDATE":
            stats["update_count"] += 1
        elif statement_type == "DELETE":
            stats["delete_count"] += 1
        elif statement_type in ("MERGE", "CREATE_TABLE_AS_SELECT"):
            stats["merge_count"] += 1

        # Performance metrics
        bytes_processed = log_entry.get("total_bytes_processed")
        if bytes_processed:
            stats["total_bytes"] += bytes_processed

        slot_ms = log_entry.get("total_slot_ms")
        if slot_ms:
            stats["total_slot_ms"] += slot_ms

        # Calculate execution time
        end_time = log_entry.get("end_time")
        if creation_time and end_time:
            if isinstance(end_time, str):
                end_time = datetime.fromisoformat(end_time.replace("Z", "+00:00"))
            duration_ms = (end_time - creation_time).total_seconds() * 1000
            stats["total_execution_time_ms"] += duration_ms

        # Time patterns
        if creation_time:
            stats["queries_by_hour"][creation_time.hour] += 1
            stats["queries_by_dow"][creation_time.weekday()] += 1

    @staticmethod
    def _resolve_table_ref(
        table_ref: str, aliases: Dict[str, str], known_tables: Set[str]
    ) -> Optional[str]:
        """Resolve a table reference (alias or short name) to its FQN."""
        if table_ref in aliases:
            return aliases[table_ref]
        for fqn in known_tables:
            if fqn.endswith(f".{table_ref}"):
                return fqn
        return None

    def _update_column_stats(
        self,
        parsed: ParsedQuery,
        aliases: Dict[str, str],
        known_tables: Set[str]
    ) -> None:
        """Update column statistics from parsed query."""
        resolve_table = lambda ref: self._resolve_table_ref(ref, aliases, known_tables)

        # SELECT columns
        for table_ref, columns in parsed.columns_selected.items():
            resolved = resolve_table(table_ref)
            if resolved:
                for col in columns:
                    key = f"{resolved}.{col}"
                    self._column_stats[key]["select_count"] += 1

        # WHERE columns
        for table_ref, columns in parsed.columns_filtered.items():
            resolved = resolve_table(table_ref)
            if resolved:
                for col in columns:
                    key = f"{resolved}.{col}"
                    self._column_stats[key]["filter_count"] += 1

        # JOIN columns
        for t1, c1, t2, c2 in parsed.columns_joined:
            resolved1 = resolve_table(t1)
            resolved2 = resolve_table(t2)
            if resolved1:
                self._column_stats[f"{resolved1}.{c1}"]["join_count"] += 1
            if resolved2:
                self._column_stats[f"{resolved2}.{c2}"]["join_count"] += 1

        # GROUP BY columns
        for table_ref, columns in parsed.columns_grouped.items():
            resolved = resolve_table(table_ref)
            if resolved:
                for col in columns:
                    key = f"{resolved}.{col}"
                    self._column_stats[key]["group_by_count"] += 1

        # ORDER BY columns
        for table_ref, columns in parsed.columns_ordered.items():
            resolved = resolve_table(table_ref)
            if resolved:
                for col in columns:
                    key = f"{resolved}.{col}"
                    self._column_stats[key]["order_by_count"] += 1

    def _accumulate_join_paths(
        self,
        joins: list,
        aliases: Dict[str, str],
        known_tables: Set[str],
        creation_time: Optional[datetime],
    ) -> None:
        """Accumulate resolved join column pairs into _join_paths and _co_occurrence."""

        resolve_table = lambda ref: self._resolve_table_ref(ref, aliases, known_tables)

        for join_info in joins:
            t1, c1, t2, c2 = join_info
            join_type = join_info.join_type if isinstance(join_info, JoinInfo) else "INNER"

            resolved1 = resolve_table(t1)
            resolved2 = resolve_table(t2)

            if not resolved1 or not resolved2:
                continue

            col1_fqn = f"{resolved1}.{c1}"
            col2_fqn = f"{resolved2}.{c2}"

            # Canonical ordering for deduplication
            if col1_fqn > col2_fqn:
                col1_fqn, col2_fqn = col2_fqn, col1_fqn

            # Update global join path stats
            key = (col1_fqn, col2_fqn)
            path = self._join_paths[key]
            path["frequency"] += 1
            path["join_types"][join_type] += 1
            if creation_time:
                if path["first_seen"] is None or creation_time < path["first_seen"]:
                    path["first_seen"] = creation_time
                if path["last_seen"] is None or creation_time > path["last_seen"]:
                    path["last_seen"] = creation_time

            # Also update co-occurrence join_columns for the table pair
            table1 = resolved1
            table2 = resolved2
            if table1 > table2:
                table1, table2 = table2, table1
            co_key = (table1, table2)
            if co_key in self._co_occurrence:
                col_pair_key = (col1_fqn, col2_fqn)
                self._co_occurrence[co_key]["join_columns"][col_pair_key]["count"] += 1
                self._co_occurrence[co_key]["join_columns"][col_pair_key]["join_types"][join_type] += 1

    def get_table_stats(self) -> Iterator[TableUsageStats]:
        """
        Generate TableUsageStats entities.

        Filters by minimum query count and yields stats for each table.

        Yields:
            TableUsageStats for each qualified table
        """
        now = datetime.utcnow()
        window_start = self._window_start or now
        window_end = self._window_end or now

        for table_fqn, stats in self._table_stats.items():
            # Filter by minimum query count
            if stats["query_count"] < self.config.min_query_count:
                continue

            # Parse FQN
            parts = table_fqn.split(".")
            if len(parts) != 3:
                logger.warning(f"Invalid table FQN: {table_fqn}")
                continue

            project_id, dataset_id, table_id = parts
            query_count = stats["query_count"]

            yield TableUsageStats(
                project_id=project_id,
                dataset_id=dataset_id,
                table_id=table_id,
                query_count=query_count,
                unique_users=len(stats["users"]),
                select_count=stats["select_count"],
                insert_count=stats["insert_count"],
                update_count=stats["update_count"],
                delete_count=stats["delete_count"],
                merge_count=stats["merge_count"],
                total_bytes_scanned=stats["total_bytes"],
                avg_bytes_scanned=(
                    stats["total_bytes"] / query_count if query_count > 0 else 0.0
                ),
                total_slot_ms=stats["total_slot_ms"],
                avg_execution_time_ms=(
                    stats["total_execution_time_ms"] / query_count if query_count > 0 else 0.0
                ),
                queries_by_hour=dict(stats["queries_by_hour"]),
                queries_by_day_of_week=dict(stats["queries_by_dow"]),
                interactive_query_count=stats["interactive_count"],
                scheduled_query_count=stats["scheduled_count"],
                service_query_count=stats["service_count"],
                window_start=window_start,
                window_end=window_end
            )

    def get_column_stats(self) -> Iterator[ColumnUsageStats]:
        """
        Generate ColumnUsageStats entities.

        Yields stats for each column that has been used.

        Yields:
            ColumnUsageStats for each column with usage
        """
        now = datetime.utcnow()
        window_start = self._window_start or now
        window_end = self._window_end or now

        for col_key, stats in self._column_stats.items():
            # Skip columns with no significant usage
            total_usage = sum(stats.values())
            if total_usage == 0:
                continue

            # Parse column key (table_fqn.column_name)
            parts = col_key.rsplit(".", 1)
            if len(parts) != 2:
                continue

            table_fqn, column_name = parts
            table_parts = table_fqn.split(".")

            if len(table_parts) != 3:
                continue

            project_id, dataset_id, table_id = table_parts

            yield ColumnUsageStats(
                project_id=project_id,
                dataset_id=dataset_id,
                table_id=table_id,
                column_name=column_name,
                select_count=stats["select_count"],
                filter_count=stats["filter_count"],
                join_count=stats["join_count"],
                group_by_count=stats["group_by_count"],
                order_by_count=stats["order_by_count"],
                window_start=window_start,
                window_end=window_end
            )

    def get_co_occurrences(self) -> Iterator[TableCoOccurrence]:
        """
        Generate TableCoOccurrence relationships.

        Filters by minimum co-occurrence count and calculates confidence scores.

        Yields:
            TableCoOccurrence for each qualified table pair
        """
        now = datetime.utcnow()
        window_start = self._window_start or now
        window_end = self._window_end or now

        for (t1, t2), stats in self._co_occurrence.items():
            # Filter by minimum co-occurrence
            if stats["count"] < self.config.min_co_occurrence:
                continue

            # Calculate confidence based on Jaccard-like similarity
            t1_count = self._table_stats[t1]["query_count"]
            t2_count = self._table_stats[t2]["query_count"]

            if t1_count > 0 and t2_count > 0:
                # Jaccard index: intersection / union
                union = t1_count + t2_count - stats["count"]
                confidence = stats["count"] / union if union > 0 else 0.0
            else:
                confidence = 0.0

            # Build common_join_columns from accumulated data (top by frequency)
            join_cols_data = stats.get("join_columns", {})
            common_join_cols = []
            if hasattr(join_cols_data, 'items'):
                sorted_pairs = sorted(
                    join_cols_data.items(),
                    key=lambda x: x[1]["count"],
                    reverse=True,
                )
                for (col1_fqn, col2_fqn), col_stats in sorted_pairs[:10]:
                    common_join_cols.append({
                        "source_column": col1_fqn,
                        "target_column": col2_fqn,
                        "count": str(col_stats["count"]),
                        "join_types": str(dict(col_stats["join_types"])),
                    })

            yield TableCoOccurrence(
                table1_fqn=t1,
                table2_fqn=t2,
                co_occurrence_count=stats["count"],
                join_count=stats["join_count"],
                common_join_columns=common_join_cols,
                confidence=min(confidence, 1.0),
                window_start=window_start,
                window_end=window_end
            )

    def get_join_paths(self) -> Iterator[JoinPathStats]:
        """
        Generate JoinPathStats for column-to-column join paths.

        Filters by minimum join frequency and calculates confidence scores.

        Yields:
            JoinPathStats for each qualified column pair
        """
        now = datetime.utcnow()
        min_freq = self.config.min_join_frequency

        for (col1_fqn, col2_fqn), stats in self._join_paths.items():
            if stats["frequency"] < min_freq:
                continue

            # Confidence: frequency relative to queries on the less-queried parent table
            table1_fqn = ".".join(col1_fqn.split(".")[:3])
            table2_fqn = ".".join(col2_fqn.split(".")[:3])
            t1_count = self._table_stats.get(table1_fqn, {}).get("query_count", 0)
            t2_count = self._table_stats.get(table2_fqn, {}).get("query_count", 0)
            max_queries = max(t1_count, t2_count, 1)
            confidence = min(1.0, stats["frequency"] / max_queries)

            yield JoinPathStats(
                source_column_fqn=col1_fqn,
                target_column_fqn=col2_fqn,
                frequency=stats["frequency"],
                join_types=dict(stats["join_types"]),
                first_seen=stats["first_seen"] or now,
                last_seen=stats["last_seen"] or now,
                confidence=confidence,
            )

    @property
    def join_path_count(self) -> int:
        """Number of unique join paths seen."""
        return len(self._join_paths)

    @property
    def query_count(self) -> int:
        """Total queries processed."""
        return self._query_count

    @property
    def table_count(self) -> int:
        """Number of unique tables seen."""
        return len(self._table_stats)

    @property
    def column_count(self) -> int:
        """Number of unique columns with stats."""
        return len(self._column_stats)

    @property
    def co_occurrence_count(self) -> int:
        """Number of table pair co-occurrences."""
        return len(self._co_occurrence)

    def get_summary(self) -> Dict[str, Any]:
        """Get aggregation summary statistics."""
        return {
            "queries_processed": self._query_count,
            "unique_tables": self.table_count,
            "unique_columns": self.column_count,
            "co_occurrence_pairs": self.co_occurrence_count,
            "join_paths": self.join_path_count,
            "window_start": self._window_start.isoformat() if self._window_start else None,
            "window_end": self._window_end.isoformat() if self._window_end else None
        }
