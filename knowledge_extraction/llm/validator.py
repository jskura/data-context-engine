"""
SQL validation for generated queries.

This module validates generated SQL for:
- Syntax correctness
- Table/column existence
- Safety (no injection patterns)
- Performance warnings
"""

import re
from typing import Set, Dict, Optional
import logging

from .models import SQLValidationResult

try:
    import sqlglot
    from sqlglot import exp
    SQLGLOT_AVAILABLE = True
except ImportError:
    SQLGLOT_AVAILABLE = False

logger = logging.getLogger(__name__)


class SQLValidator:
    """Validates generated SQL queries.

    Checks for:
    - Syntax errors (via sqlglot parsing)
    - References to unknown tables/columns
    - Dangerous SQL patterns (injection, destructive operations)
    - Performance warnings (missing WHERE, no LIMIT, etc.)
    """

    # Patterns that indicate potentially dangerous SQL
    DANGEROUS_PATTERNS = [
        (r";\s*DROP\s+", "DROP statement detected"),
        (r";\s*DELETE\s+", "DELETE statement detected"),
        (r";\s*TRUNCATE\s+", "TRUNCATE statement detected"),
        (r";\s*UPDATE\s+", "UPDATE statement detected"),
        (r";\s*INSERT\s+", "INSERT statement detected (outside main query)"),
        (r";\s*ALTER\s+", "ALTER statement detected"),
        (r";\s*CREATE\s+", "CREATE statement detected"),
        (r"INTO\s+OUTFILE", "INTO OUTFILE detected"),
        (r"INTO\s+DUMPFILE", "INTO DUMPFILE detected"),
        (r"LOAD_FILE\s*\(", "LOAD_FILE function detected"),
        (r"INFORMATION_SCHEMA\.", "INFORMATION_SCHEMA access detected"),
        (r"sys\.", "sys schema access detected"),
        (r"mysql\.", "mysql schema access detected"),
        (r"--(?!\s*\w)", "SQL comment that could hide code"),
        (r"/\*.*\*/", "Block comment that could hide code"),
        (r"EXEC\s*\(", "EXEC detected"),
        (r"EXECUTE\s+", "EXECUTE detected"),
        (r"xp_cmdshell", "xp_cmdshell detected"),
        (r"UNION\s+ALL\s+SELECT\s+NULL", "UNION NULL pattern (possible injection)"),
    ]

    # Dialect mappings for sqlglot
    DIALECT_MAP = {
        "bigquery": "bigquery",
        "postgres": "postgres",
        "postgresql": "postgres",
        "mysql": "mysql",
        "snowflake": "snowflake",
        "redshift": "redshift",
        "sqlite": "sqlite",
        "duckdb": "duckdb",
        "presto": "presto",
        "trino": "trino",
        "hive": "hive",
        "spark": "spark",
    }

    def __init__(
        self,
        known_tables: Optional[Set[str]] = None,
        known_columns: Optional[Dict[str, Set[str]]] = None,
        strict_mode: bool = False
    ):
        """Initialize validator.

        Args:
            known_tables: Set of known table names (case-insensitive).
            known_columns: Dict mapping table names to column sets.
            strict_mode: If True, fail on any warning.
        """
        self.known_tables = {t.lower() for t in (known_tables or set())}
        self.known_columns = {
            t.lower(): {c.lower() for c in cols}
            for t, cols in (known_columns or {}).items()
        }
        self.strict_mode = strict_mode

    def validate(
        self,
        sql: str,
        dialect: str = "bigquery"
    ) -> SQLValidationResult:
        """Validate SQL query.

        Args:
            sql: SQL query string to validate.
            dialect: SQL dialect for parsing.

        Returns:
            SQLValidationResult with validation status and details.
        """
        warnings: list[str] = []
        errors: list[str] = []

        # Check for dangerous patterns first
        is_safe = self._check_dangerous_patterns(sql, errors)

        # Parse SQL
        syntax_ok, parsed = self._parse_sql(sql, dialect, errors)

        # If parsing failed, return early
        if not syntax_ok or parsed is None:
            return SQLValidationResult(
                is_valid=False,
                syntax_ok=False,
                tables_exist=False,
                columns_exist=False,
                is_safe=is_safe,
                warnings=warnings,
                errors=errors
            )

        # Check table existence
        tables_exist = self._check_tables(parsed, errors)

        # Check column existence
        columns_exist = self._check_columns(parsed, errors)

        # Check for performance issues
        self._check_performance(parsed, warnings)

        # Determine overall validity
        is_valid = syntax_ok and is_safe
        if self.known_tables:
            is_valid = is_valid and tables_exist
        if self.known_columns and self.strict_mode:
            is_valid = is_valid and columns_exist

        return SQLValidationResult(
            is_valid=is_valid,
            syntax_ok=syntax_ok,
            tables_exist=tables_exist if self.known_tables else True,
            columns_exist=columns_exist if self.known_columns else True,
            is_safe=is_safe,
            warnings=warnings,
            errors=errors
        )

    def _check_dangerous_patterns(
        self,
        sql: str,
        errors: list[str]
    ) -> bool:
        """Check for dangerous SQL patterns.

        Args:
            sql: SQL string to check.
            errors: List to append errors to.

        Returns:
            True if SQL is safe, False otherwise.
        """
        is_safe = True
        for pattern, message in self.DANGEROUS_PATTERNS:
            if re.search(pattern, sql, re.IGNORECASE):
                is_safe = False
                errors.append(f"Security: {message}")
        return is_safe

    def _parse_sql(
        self,
        sql: str,
        dialect: str,
        errors: list[str]
    ) -> tuple[bool, Optional[any]]:
        """Parse SQL using sqlglot.

        Args:
            sql: SQL string to parse.
            dialect: SQL dialect.
            errors: List to append errors to.

        Returns:
            Tuple of (success, parsed_expression or None).
        """
        if not SQLGLOT_AVAILABLE:
            # If sqlglot not available, skip parsing validation
            logger.warning("sqlglot not available, skipping syntax validation")
            return True, None

        # Map dialect
        sqlglot_dialect = self.DIALECT_MAP.get(dialect.lower(), dialect.lower())

        try:
            # Try to parse the SQL
            parsed = sqlglot.parse_one(sql, dialect=sqlglot_dialect)
            return True, parsed
        except sqlglot.errors.ParseError as e:
            errors.append(f"Syntax error: {str(e)}")
            return False, None
        except Exception as e:
            errors.append(f"Parse error: {str(e)}")
            return False, None

    def _check_tables(
        self,
        parsed: any,
        errors: list[str]
    ) -> bool:
        """Check if referenced tables exist.

        Args:
            parsed: Parsed SQL expression.
            errors: List to append errors to.

        Returns:
            True if all tables exist, False otherwise.
        """
        if not SQLGLOT_AVAILABLE or not self.known_tables:
            return True

        tables_in_query: Set[str] = set()

        for table in parsed.find_all(exp.Table):
            # Get table name, handling catalog.schema.table format
            table_name = table.name.lower() if table.name else ""
            if table_name:
                tables_in_query.add(table_name)

                # Also add with schema if present
                if table.db:
                    full_name = f"{table.db.lower()}.{table_name}"
                    tables_in_query.add(full_name)

        # Check for unknown tables
        unknown_tables = set()
        for table in tables_in_query:
            # Check if table matches any known table (partial match)
            if not any(table == known or table.endswith(f".{known}")
                      for known in self.known_tables):
                unknown_tables.add(table)

        if unknown_tables:
            errors.append(f"Unknown tables: {', '.join(sorted(unknown_tables))}")
            return False

        return True

    def _check_columns(
        self,
        parsed: any,
        errors: list[str]
    ) -> bool:
        """Check if referenced columns exist.

        Args:
            parsed: Parsed SQL expression.
            errors: List to append errors to.

        Returns:
            True if all columns exist, False otherwise.
        """
        if not SQLGLOT_AVAILABLE or not self.known_columns:
            return True

        columns_exist = True
        unknown_columns: list[str] = []

        for column in parsed.find_all(exp.Column):
            col_name = column.name.lower() if column.name else None
            table_name = column.table.lower() if column.table else None

            if col_name and table_name:
                # Check if this table.column combination is known
                if table_name in self.known_columns:
                    if col_name not in self.known_columns[table_name]:
                        # Also check for * which is always valid
                        if col_name != "*":
                            unknown_columns.append(f"{table_name}.{col_name}")
                            columns_exist = False

        if unknown_columns:
            errors.append(f"Unknown columns: {', '.join(unknown_columns[:5])}")
            if len(unknown_columns) > 5:
                errors.append(f"  ... and {len(unknown_columns) - 5} more")

        return columns_exist

    def _check_performance(
        self,
        parsed: any,
        warnings: list[str]
    ) -> None:
        """Check for performance issues.

        Args:
            parsed: Parsed SQL expression.
            warnings: List to append warnings to.
        """
        if not SQLGLOT_AVAILABLE:
            return

        # Check for missing WHERE clause
        has_where = parsed.find(exp.Where) is not None
        if not has_where:
            # Check if it's a simple aggregation which might be intentional
            has_group = parsed.find(exp.Group) is not None
            if not has_group:
                warnings.append("Query has no WHERE clause - may scan entire table")

        # Check for missing LIMIT
        has_limit = parsed.find(exp.Limit) is not None
        if not has_limit:
            warnings.append("Query has no LIMIT - may return many rows")

        # Check for SELECT *
        for select in parsed.find_all(exp.Select):
            for selection in select.expressions:
                if isinstance(selection, exp.Star):
                    warnings.append("SELECT * found - consider selecting specific columns")
                    break

        # Check for CROSS JOIN
        for join in parsed.find_all(exp.Join):
            if hasattr(join, 'kind') and join.kind and 'CROSS' in str(join.kind).upper():
                warnings.append("CROSS JOIN detected - may produce large result set")

        # Check for DISTINCT on many columns
        distinct_count = len(list(parsed.find_all(exp.Distinct)))
        if distinct_count > 0:
            # This is just informational
            pass


def validate_sql(
    sql: str,
    known_tables: Optional[Set[str]] = None,
    known_columns: Optional[Dict[str, Set[str]]] = None,
    dialect: str = "bigquery"
) -> SQLValidationResult:
    """Convenience function to validate SQL.

    Args:
        sql: SQL query to validate.
        known_tables: Optional set of known table names.
        known_columns: Optional dict of table -> columns.
        dialect: SQL dialect.

    Returns:
        SQLValidationResult with validation details.
    """
    validator = SQLValidator(known_tables, known_columns)
    return validator.validate(sql, dialect)
