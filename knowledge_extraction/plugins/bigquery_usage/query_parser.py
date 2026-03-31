"""
SQL Query Parser for extracting table and column usage.

This module uses sqlglot to parse SQL queries and extract information
about which tables and columns are used in various clauses (SELECT,
WHERE, JOIN, GROUP BY, ORDER BY).
"""

from typing import Set, Dict, List, Tuple, Optional, Iterator
from dataclasses import dataclass, field
import logging

logger = logging.getLogger(__name__)


@dataclass
class JoinInfo:
    """Enriched join information from SQL parsing.

    Backward-compatible: can be unpacked as (table1, col1, table2, col2).
    """
    left_table: str
    left_column: str
    right_table: str
    right_column: str
    join_type: str = "INNER"  # INNER, LEFT, RIGHT, FULL, CROSS

    def __iter__(self) -> Iterator[str]:
        """Allow tuple unpacking: t1, c1, t2, c2 = join_info."""
        return iter((self.left_table, self.left_column,
                     self.right_table, self.right_column))


@dataclass
class ParsedQuery:
    """
    Parsed information extracted from a SQL query.

    Attributes:
        tables: Set of fully qualified table names referenced
        columns_selected: Dict mapping table/alias to columns in SELECT
        columns_filtered: Dict mapping table/alias to columns in WHERE
        columns_joined: List of (table1, col1, table2, col2) join pairs
        columns_grouped: Dict mapping table/alias to columns in GROUP BY
        columns_ordered: Dict mapping table/alias to columns in ORDER BY
        is_valid: Whether parsing succeeded
        error: Error message if parsing failed
    """
    tables: Set[str] = field(default_factory=set)
    columns_selected: Dict[str, Set[str]] = field(default_factory=dict)
    columns_filtered: Dict[str, Set[str]] = field(default_factory=dict)
    columns_joined: List[JoinInfo] = field(default_factory=list)
    columns_grouped: Dict[str, Set[str]] = field(default_factory=dict)
    columns_ordered: Dict[str, Set[str]] = field(default_factory=dict)
    is_valid: bool = True
    error: Optional[str] = None

    @property
    def all_columns(self) -> Dict[str, Set[str]]:
        """Get all columns grouped by table/alias."""
        result: Dict[str, Set[str]] = {}

        for source in [
            self.columns_selected,
            self.columns_filtered,
            self.columns_grouped,
            self.columns_ordered
        ]:
            for table, cols in source.items():
                if table not in result:
                    result[table] = set()
                result[table].update(cols)

        # Add join columns
        for t1, c1, t2, c2 in self.columns_joined:
            if t1 not in result:
                result[t1] = set()
            result[t1].add(c1)
            if t2 not in result:
                result[t2] = set()
            result[t2].add(c2)

        return result


class QueryParser:
    """
    Parse SQL queries to extract table and column usage information.

    Uses sqlglot for robust SQL parsing with BigQuery dialect support.
    """

    def __init__(self, dialect: str = "bigquery"):
        """
        Initialize the parser.

        Args:
            dialect: SQL dialect to use (default: bigquery)
        """
        self.dialect = dialect
        self._sqlglot = None

    @property
    def sqlglot(self):
        """Lazy-load sqlglot module."""
        if self._sqlglot is None:
            try:
                import sqlglot
                self._sqlglot = sqlglot
            except ImportError:
                raise ImportError(
                    "sqlglot is required for SQL parsing. "
                    "Install with: pip install sqlglot"
                )
        return self._sqlglot

    def parse(self, query_text: str) -> ParsedQuery:
        """
        Parse a SQL query and extract usage information.

        Args:
            query_text: SQL query string

        Returns:
            ParsedQuery with extracted information
        """
        if not query_text or not query_text.strip():
            return ParsedQuery(
                is_valid=False,
                error="Empty query text"
            )

        try:
            ast = self.sqlglot.parse_one(query_text, dialect=self.dialect)
        except Exception as e:
            return ParsedQuery(
                is_valid=False,
                error=str(e)
            )

        try:
            tables = self._extract_tables(ast)
            columns_selected = self._extract_select_columns(ast)
            columns_filtered = self._extract_where_columns(ast)
            columns_joined = self._extract_join_columns(ast)
            columns_grouped = self._extract_group_by_columns(ast)
            columns_ordered = self._extract_order_by_columns(ast)

            return ParsedQuery(
                tables=tables,
                columns_selected=columns_selected,
                columns_filtered=columns_filtered,
                columns_joined=columns_joined,
                columns_grouped=columns_grouped,
                columns_ordered=columns_ordered,
                is_valid=True
            )
        except Exception as e:
            logger.warning(f"Error extracting query details: {e}")
            return ParsedQuery(
                tables=self._extract_tables(ast),
                is_valid=True,
                error=f"Partial parse: {e}"
            )

    def _extract_tables(self, ast) -> Set[str]:
        """Extract all table references from the AST."""
        exp = self.sqlglot.exp
        tables = set()

        for table in ast.find_all(exp.Table):
            parts = []

            # Handle catalog (project in BigQuery)
            if table.catalog:
                parts.append(str(table.catalog))

            # Handle database/schema (dataset in BigQuery)
            if table.db:
                parts.append(str(table.db))

            # Handle table name
            if table.name:
                parts.append(str(table.name))

            if parts:
                # Join with dots to form FQN
                fqn = ".".join(parts)
                tables.add(fqn)

        return tables

    def _extract_select_columns(self, ast) -> Dict[str, Set[str]]:
        """Extract columns used in SELECT clause."""
        exp = self.sqlglot.exp
        columns: Dict[str, Set[str]] = {}

        # Find SELECT statement
        select = ast.find(exp.Select)
        if not select:
            return columns

        # Only look at direct expressions in SELECT, not subqueries
        for expression in select.expressions:
            self._add_columns_from_expression(expression, columns, exp)

        return columns

    def _extract_where_columns(self, ast) -> Dict[str, Set[str]]:
        """Extract columns used in WHERE clause."""
        exp = self.sqlglot.exp
        columns: Dict[str, Set[str]] = {}

        where = ast.find(exp.Where)
        if not where:
            return columns

        for col in where.find_all(exp.Column):
            self._add_column(col, columns)

        return columns

    def _extract_join_columns(self, ast) -> List[JoinInfo]:
        """Extract column pairs and join type from JOIN conditions."""
        exp = self.sqlglot.exp
        join_pairs: List[JoinInfo] = []

        for join in ast.find_all(exp.Join):
            on_clause = join.args.get("on")
            if not on_clause:
                continue

            # Determine join type from AST node
            join_type = self._get_join_type(join)

            # Find equality conditions in ON clause
            for eq in on_clause.find_all(exp.EQ):
                left = eq.left
                right = eq.right

                # Check if both sides are column references
                if isinstance(left, exp.Column) and isinstance(right, exp.Column):
                    join_pairs.append(JoinInfo(
                        left_table=str(left.table) if left.table else "_unknown_",
                        left_column=str(left.name),
                        right_table=str(right.table) if right.table else "_unknown_",
                        right_column=str(right.name),
                        join_type=join_type,
                    ))

        return join_pairs

    @staticmethod
    def _get_join_type(join_node) -> str:
        """Extract join type string from a sqlglot Join node."""
        # sqlglot stores join kind in args: side="LEFT"/"RIGHT"/"FULL", kind="CROSS"
        side = join_node.args.get("side")
        kind = join_node.args.get("kind")

        if side:
            return str(side).upper()
        if kind:
            return str(kind).upper()
        return "INNER"

    def _extract_group_by_columns(self, ast) -> Dict[str, Set[str]]:
        """Extract columns used in GROUP BY clause."""
        exp = self.sqlglot.exp
        columns: Dict[str, Set[str]] = {}

        group = ast.find(exp.Group)
        if not group:
            return columns

        for col in group.find_all(exp.Column):
            self._add_column(col, columns)

        return columns

    def _extract_order_by_columns(self, ast) -> Dict[str, Set[str]]:
        """Extract columns used in ORDER BY clause."""
        exp = self.sqlglot.exp
        columns: Dict[str, Set[str]] = {}

        order = ast.find(exp.Order)
        if not order:
            return columns

        for col in order.find_all(exp.Column):
            self._add_column(col, columns)

        return columns

    def _add_columns_from_expression(
        self,
        expression,
        columns: Dict[str, Set[str]],
        exp
    ) -> None:
        """Add all column references from an expression."""
        for col in expression.find_all(exp.Column):
            self._add_column(col, columns)

    def _add_column(self, col, columns: Dict[str, Set[str]]) -> None:
        """Add a column reference to the columns dict."""
        table_name = str(col.table) if col.table else "_unknown_"
        col_name = str(col.name)

        if table_name not in columns:
            columns[table_name] = set()
        columns[table_name].add(col_name)

    def parse_batch(self, queries: List[str]) -> List[ParsedQuery]:
        """
        Parse multiple queries in batch.

        Args:
            queries: List of SQL query strings

        Returns:
            List of ParsedQuery results
        """
        return [self.parse(q) for q in queries]


class TableAliasResolver:
    """
    Resolve table aliases to fully qualified table names.

    Useful for mapping column references back to actual tables
    when queries use aliases.
    """

    def __init__(self, query_parser: Optional[QueryParser] = None):
        self.parser = query_parser or QueryParser()

    def resolve_aliases(self, query_text: str) -> Dict[str, str]:
        """
        Extract table alias to FQN mapping from a query.

        Args:
            query_text: SQL query string

        Returns:
            Dict mapping alias to fully qualified table name
        """
        if not query_text:
            return {}

        try:
            sqlglot = self.parser.sqlglot
            exp = sqlglot.exp
            ast = sqlglot.parse_one(query_text, dialect=self.parser.dialect)
        except Exception:
            return {}

        aliases: Dict[str, str] = {}

        for table in ast.find_all(exp.Table):
            # Build FQN
            parts = []
            if table.catalog:
                parts.append(str(table.catalog))
            if table.db:
                parts.append(str(table.db))
            if table.name:
                parts.append(str(table.name))

            if parts:
                fqn = ".".join(parts)

                # Get alias if present
                alias = table.alias
                if alias:
                    aliases[str(alias)] = fqn
                else:
                    # Use table name as self-reference
                    aliases[str(table.name)] = fqn

        return aliases

    def resolve_column_to_table(
        self,
        column_table: str,
        aliases: Dict[str, str]
    ) -> Optional[str]:
        """
        Resolve a column's table reference to a fully qualified table name.

        Args:
            column_table: Table or alias from column reference
            aliases: Alias mapping from resolve_aliases()

        Returns:
            Fully qualified table name or None if not resolved
        """
        if column_table in aliases:
            return aliases[column_table]

        # Check if it's already a FQN
        if "." in column_table:
            return column_table

        return None
