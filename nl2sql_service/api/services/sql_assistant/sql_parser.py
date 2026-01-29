"""
SQL Parser Service for analyzing SQL queries.

Extracts structural information from SQL including tables, columns,
incomplete clauses, and ambiguous business terms.
"""

import re
from typing import Optional, List, Set

import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError

from ...models.sql_assistant.common import SqlDialect
from ...models.sql_assistant.responses import (
    SqlAnalysisResult,
    DetectedTable,
    DetectedColumn,
    IncompleteClause,
    SyntaxError as SqlSyntaxError,
)


# Map our dialect enum to sqlglot dialects
DIALECT_MAP = {
    SqlDialect.BIGQUERY: "bigquery",
    SqlDialect.ANSI: None,  # Default
    SqlDialect.POSTGRES: "postgres",
    SqlDialect.MYSQL: "mysql",
}

# Business terms that might need disambiguation
AMBIGUOUS_TERMS = {
    "revenue", "sales", "profit", "margin", "cost",
    "customer", "user", "account", "client",
    "order", "transaction", "purchase",
    "active", "churned", "new", "returning",
    "mrr", "arr", "ltv", "cac", "churn",
}


class SqlParserService:
    """Service for parsing and analyzing SQL queries."""

    def __init__(self, glossary_client=None, logger=None):
        """
        Initialize the SQL parser service.

        Args:
            glossary_client: Optional client for checking ambiguous terms
            logger: Optional logger instance
        """
        self._glossary_client = glossary_client
        self._logger = logger

    async def parse(
        self,
        sql: str,
        dialect: SqlDialect = SqlDialect.BIGQUERY,
        cursor_position: Optional[int] = None,
    ) -> SqlAnalysisResult:
        """
        Parse SQL and extract structural information.

        Extracts:
        - Tables and their aliases
        - Columns and their table references
        - Incomplete clauses (for autocomplete context)
        - Ambiguous business terms
        - Syntax errors

        Args:
            sql: The SQL query to parse
            dialect: SQL dialect to use for parsing
            cursor_position: Optional cursor position for context-aware analysis

        Returns:
            SqlAnalysisResult containing parsed information
        """
        detected_tables: List[DetectedTable] = []
        detected_columns: List[DetectedColumn] = []
        incomplete_clauses: List[IncompleteClause] = []
        syntax_errors: List[SqlSyntaxError] = []
        ambiguous_terms: Set[str] = set()

        sqlglot_dialect = DIALECT_MAP.get(dialect)

        try:
            # Attempt to parse SQL
            parsed = sqlglot.parse(sql, read=sqlglot_dialect)

            for statement in parsed:
                if statement is None:
                    continue

                # Extract tables
                for table in statement.find_all(exp.Table):
                    alias = None
                    if table.alias:
                        alias = table.alias

                    schema_name = None
                    if hasattr(table, "db") and table.db:
                        schema_name = table.db

                    detected_tables.append(DetectedTable(
                        name=table.name,
                        alias=alias,
                        schema_name=schema_name,
                    ))

                # Extract columns
                for column in statement.find_all(exp.Column):
                    table_ref = None
                    if hasattr(column, "table") and column.table:
                        table_ref = column.table

                    detected_columns.append(DetectedColumn(
                        name=column.name,
                        table_ref=table_ref,
                        resolved_table=self._resolve_table(table_ref, detected_tables),
                    ))

                    # Check for ambiguous terms
                    col_lower = column.name.lower()
                    if col_lower in AMBIGUOUS_TERMS:
                        ambiguous_terms.add(col_lower)

            is_valid = True

        except ParseError as e:
            syntax_errors.append(SqlSyntaxError(
                message=str(e),
                position=self._extract_position(e),
            ))
            is_valid = False

            # Try partial parsing for incomplete SQL
            partial_result = self._parse_partial(sql, dialect)
            detected_tables = partial_result.get("tables", [])
            detected_columns = partial_result.get("columns", [])

        except Exception as e:
            # Handle any other parsing errors gracefully
            if self._logger:
                self._logger.warning(f"Unexpected parse error: {e}")
            syntax_errors.append(SqlSyntaxError(message=str(e)))
            is_valid = False

            # Try partial parsing
            partial_result = self._parse_partial(sql, dialect)
            detected_tables = partial_result.get("tables", [])
            detected_columns = partial_result.get("columns", [])

        # Detect incomplete clauses
        incomplete_clauses = self._detect_incomplete_clauses(sql, cursor_position)

        # Check for additional ambiguous terms in the raw SQL
        ambiguous_terms.update(self._find_ambiguous_terms_in_text(sql))

        return SqlAnalysisResult(
            detected_tables=detected_tables,
            detected_columns=detected_columns,
            incomplete_clauses=incomplete_clauses,
            ambiguous_terms=list(ambiguous_terms),
            syntax_errors=syntax_errors,
            is_valid=is_valid,
        )

    def _resolve_table(
        self,
        table_ref: Optional[str],
        tables: List[DetectedTable],
    ) -> Optional[str]:
        """Resolve table reference (alias) to actual table name."""
        if not table_ref:
            return None

        for table in tables:
            if table.alias == table_ref or table.name == table_ref:
                return table.name

        return None

    def _detect_incomplete_clauses(
        self,
        sql: str,
        cursor_position: Optional[int],
    ) -> List[IncompleteClause]:
        """Detect incomplete SQL clauses."""
        incomplete = []
        sql_upper = sql.upper()
        sql_stripped = sql.rstrip()
        sql_upper_stripped = sql_stripped.upper()

        # Pattern: "JOIN ... ON" without condition
        if "JOIN" in sql_upper and sql_upper_stripped.endswith("ON"):
            incomplete.append(IncompleteClause(
                type="JOIN_ON",
                position=sql.rfind("ON") if "ON" in sql else len(sql) - 2,
                context=sql[-30:] if len(sql) > 30 else sql,
            ))

        # Pattern: "WHERE" without condition
        if sql_upper_stripped.endswith("WHERE"):
            incomplete.append(IncompleteClause(
                type="WHERE",
                position=len(sql_stripped) - 5,
                context="WHERE <incomplete>",
            ))

        # Pattern: "SELECT" without columns
        if sql_upper.strip() == "SELECT":
            incomplete.append(IncompleteClause(
                type="SELECT",
                position=0,
                context="SELECT <incomplete>",
            ))

        # Pattern: "FROM" without table
        if sql_upper_stripped.endswith("FROM"):
            incomplete.append(IncompleteClause(
                type="FROM",
                position=len(sql_stripped) - 4,
                context="FROM <incomplete>",
            ))

        # Pattern: Column reference ending with dot (e.g., "c.")
        if sql_stripped.endswith("."):
            incomplete.append(IncompleteClause(
                type="COLUMN_REF",
                position=len(sql_stripped) - 1,
                context=sql[-20:] if len(sql) > 20 else sql,
            ))

        # Pattern: "GROUP BY" without columns
        if sql_upper_stripped.endswith("GROUP BY"):
            incomplete.append(IncompleteClause(
                type="GROUP_BY",
                position=len(sql_stripped) - 8,
                context="GROUP BY <incomplete>",
            ))

        # Pattern: "ORDER BY" without columns
        if sql_upper_stripped.endswith("ORDER BY"):
            incomplete.append(IncompleteClause(
                type="ORDER_BY",
                position=len(sql_stripped) - 8,
                context="ORDER BY <incomplete>",
            ))

        return incomplete

    def _parse_partial(self, sql: str, dialect: SqlDialect) -> dict:
        """Attempt partial parsing for incomplete SQL using regex fallback."""
        result = {"tables": [], "columns": []}

        # Extract table references: FROM table, JOIN table
        table_pattern = r"(?:FROM|JOIN)\s+(\w+(?:\.\w+)*)\s*(?:AS\s+)?(\w+)?"
        for match in re.finditer(table_pattern, sql, re.IGNORECASE):
            full_name = match.group(1)
            alias = match.group(2)

            # Parse schema.table notation
            parts = full_name.split(".")
            table_name = parts[-1]
            schema_name = parts[-2] if len(parts) > 1 else None

            result["tables"].append(DetectedTable(
                name=table_name,
                alias=alias,
                fully_qualified=full_name if "." in full_name else None,
                schema_name=schema_name,
            ))

        # Extract column references: table.column or just column in SELECT
        select_match = re.search(
            r"SELECT\s+(.+?)\s+FROM",
            sql,
            re.IGNORECASE | re.DOTALL,
        )
        if select_match:
            columns_str = select_match.group(1)
            # Parse individual columns
            for col_expr in columns_str.split(","):
                col_expr = col_expr.strip()
                # Handle table.column
                col_match = re.match(r"(\w+)\.(\w+)", col_expr)
                if col_match:
                    result["columns"].append(DetectedColumn(
                        name=col_match.group(2),
                        table_ref=col_match.group(1),
                    ))
                # Handle simple column names
                elif re.match(r"^\w+$", col_expr):
                    result["columns"].append(DetectedColumn(
                        name=col_expr,
                    ))

        return result

    def _find_ambiguous_terms_in_text(self, sql: str) -> Set[str]:
        """Find ambiguous business terms in raw SQL text."""
        found = set()
        sql_lower = sql.lower()

        for term in AMBIGUOUS_TERMS:
            # Match whole words only using word boundaries
            if re.search(rf"\b{term}\b", sql_lower):
                found.add(term)

        return found

    def _extract_position(self, error: ParseError) -> Optional[int]:
        """Extract position from parse error if available."""
        # sqlglot ParseError includes position info in the message
        error_str = str(error)

        # Try to find position information in error message
        pos_match = re.search(r"at position (\d+)", error_str)
        if pos_match:
            return int(pos_match.group(1))

        col_match = re.search(r"col:? (\d+)", error_str)
        if col_match:
            return int(col_match.group(1))

        return None
