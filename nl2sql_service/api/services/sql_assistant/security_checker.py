"""
Security Checker Service for detecting PII and sensitive data.

Identifies security concerns in SQL queries including PII columns,
sensitive data exposure, and compliance issues.
"""

from typing import List, Dict, Optional, Any

from ...models.sql_assistant.common import SecuritySeverity, SecurityWarningType
from ...models.sql_assistant.responses import (
    DetectedTable,
    SecurityWarning,
)


# PII auto-fix templates by PII type
AUTO_FIX_TEMPLATES: Dict[str, str] = {
    "PERSONAL_NAME": "SUBSTR({col}, 1, 1) || '***' AS {col}_masked",
    "EMAIL": "SHA256({col}) AS {col}_hash",
    "PHONE": "CONCAT('***-***-', RIGHT({col}, 4)) AS {col}_masked",
    "SSN": "'***-**-' || RIGHT({col}, 4) AS {col}_masked",
    "ADDRESS": "CONCAT(SPLIT({col}, ',')[SAFE_OFFSET(0)], ', ***') AS {col}_masked",
    "CREDIT_CARD": "CONCAT('****-****-****-', RIGHT({col}, 4)) AS {col}_masked",
    "DATE_OF_BIRTH": "DATE_TRUNC({col}, YEAR) AS {col}_year_only",
    "IP_ADDRESS": "CONCAT(SPLIT({col}, '.')[SAFE_OFFSET(0)], '.xxx.xxx.xxx') AS {col}_masked",
    "DEVICE_ID": "SHA256({col}) AS {col}_hash",
}

# Column name patterns that suggest PII
PII_COLUMN_PATTERNS: Dict[str, Dict[str, Any]] = {
    "email": {"type": "EMAIL", "severity": SecuritySeverity.HIGH},
    "e_mail": {"type": "EMAIL", "severity": SecuritySeverity.HIGH},
    "email_address": {"type": "EMAIL", "severity": SecuritySeverity.HIGH},
    "phone": {"type": "PHONE", "severity": SecuritySeverity.HIGH},
    "phone_number": {"type": "PHONE", "severity": SecuritySeverity.HIGH},
    "mobile": {"type": "PHONE", "severity": SecuritySeverity.HIGH},
    "telephone": {"type": "PHONE", "severity": SecuritySeverity.HIGH},
    "ssn": {"type": "SSN", "severity": SecuritySeverity.HIGH},
    "social_security": {"type": "SSN", "severity": SecuritySeverity.HIGH},
    "address": {"type": "ADDRESS", "severity": SecuritySeverity.MEDIUM},
    "street_address": {"type": "ADDRESS", "severity": SecuritySeverity.MEDIUM},
    "home_address": {"type": "ADDRESS", "severity": SecuritySeverity.MEDIUM},
    "credit_card": {"type": "CREDIT_CARD", "severity": SecuritySeverity.HIGH},
    "card_number": {"type": "CREDIT_CARD", "severity": SecuritySeverity.HIGH},
    "cc_number": {"type": "CREDIT_CARD", "severity": SecuritySeverity.HIGH},
    "dob": {"type": "DATE_OF_BIRTH", "severity": SecuritySeverity.MEDIUM},
    "date_of_birth": {"type": "DATE_OF_BIRTH", "severity": SecuritySeverity.MEDIUM},
    "birth_date": {"type": "DATE_OF_BIRTH", "severity": SecuritySeverity.MEDIUM},
    "birthdate": {"type": "DATE_OF_BIRTH", "severity": SecuritySeverity.MEDIUM},
    "first_name": {"type": "PERSONAL_NAME", "severity": SecuritySeverity.MEDIUM},
    "last_name": {"type": "PERSONAL_NAME", "severity": SecuritySeverity.MEDIUM},
    "full_name": {"type": "PERSONAL_NAME", "severity": SecuritySeverity.MEDIUM},
    "name": {"type": "PERSONAL_NAME", "severity": SecuritySeverity.MEDIUM},
    "ip_address": {"type": "IP_ADDRESS", "severity": SecuritySeverity.MEDIUM},
    "ip": {"type": "IP_ADDRESS", "severity": SecuritySeverity.MEDIUM},
    "device_id": {"type": "DEVICE_ID", "severity": SecuritySeverity.MEDIUM},
    "user_agent": {"type": "DEVICE_ID", "severity": SecuritySeverity.LOW},
}


class SecurityCheckerService:
    """Service for checking PII and security concerns in queries."""

    def __init__(self, graph_client=None, logger=None):
        """
        Initialize the security checker service.

        Args:
            graph_client: Client for Knowledge Graph API
            logger: Optional logger instance
        """
        self._graph_client = graph_client
        self._logger = logger

    async def check(
        self,
        sql: str,
        tables: List[DetectedTable],
    ) -> List[SecurityWarning]:
        """
        Check for PII and security issues in the query.

        Checks:
        1. PII columns being selected
        2. Sensitive columns without masking
        3. Compliance-restricted columns

        Args:
            sql: The SQL query to check
            tables: List of tables referenced in the query

        Returns:
            List of security warnings
        """
        warnings = []

        # Get column metadata for all referenced tables
        table_names = [t.name for t in tables]
        columns_metadata = await self._get_columns_metadata(table_names)

        # Check each table's columns
        for table in tables:
            table_columns = columns_metadata.get(table.name, [])

            for column in table_columns:
                if self._is_column_in_query(column.get("name", ""), table, sql):
                    warning = self._check_column(column, table.name, table.alias)
                    if warning:
                        warnings.append(warning)

        # Additional pattern-based checks if graph doesn't have metadata
        if not warnings:
            warnings = self._check_patterns_in_sql(sql, tables)

        return warnings

    async def _get_columns_metadata(
        self, table_names: List[str]
    ) -> Dict[str, List[Dict[str, Any]]]:
        """Get column metadata including PII tags from graph."""
        result: Dict[str, List[Dict[str, Any]]] = {}

        if not self._graph_client:
            # Return empty metadata, will fall back to pattern matching
            return result

        for table_name in table_names:
            try:
                columns = await self._graph_client.get_table_columns(
                    table_name,
                    include_tags=True,
                )
                result[table_name] = columns
            except Exception as e:
                if self._logger:
                    self._logger.warning(
                        f"Failed to get columns for {table_name}: {e}"
                    )
                result[table_name] = []

        return result

    def _is_column_in_query(
        self,
        column_name: str,
        table: DetectedTable,
        sql: str,
    ) -> bool:
        """Check if a column is referenced in the query."""
        sql_lower = sql.lower()
        col_lower = column_name.lower()

        # Check for SELECT * (all columns exposed)
        if "select *" in sql_lower or "select  *" in sql_lower:
            return True

        # Check for direct reference
        if col_lower in sql_lower:
            return True

        # Check for qualified reference (table.column or alias.column)
        table_ref = table.alias or table.name
        qualified = f"{table_ref.lower()}.{col_lower}"
        if qualified in sql_lower:
            return True

        return False

    def _check_column(
        self,
        column: Dict[str, Any],
        table_name: str,
        table_alias: Optional[str],
    ) -> Optional[SecurityWarning]:
        """Check a single column for security issues."""
        tags = column.get("tags", []) or []
        pii_type = column.get("pii_type")
        column_name = column.get("name", "")

        # Check for PII tag or type from metadata
        if pii_type or "PII" in tags:
            col_ref = (
                f"{table_alias}.{column_name}" if table_alias else column_name
            )
            auto_fix = None

            if pii_type and pii_type in AUTO_FIX_TEMPLATES:
                auto_fix = AUTO_FIX_TEMPLATES[pii_type].format(col=col_ref)

            return SecurityWarning(
                type=SecurityWarningType.PII,
                severity=SecuritySeverity.HIGH,
                table=table_name,
                column=column_name,
                message=f"Column '{column_name}' contains PII ({pii_type or 'unspecified'})",
                suggestion="Consider masking or hashing this column",
                auto_fix_sql=auto_fix,
                compliance_tags=self._get_compliance_tags(tags),
            )

        # Check for SENSITIVE tag
        if "SENSITIVE" in tags:
            return SecurityWarning(
                type=SecurityWarningType.SENSITIVE,
                severity=SecuritySeverity.MEDIUM,
                table=table_name,
                column=column_name,
                message=f"Column '{column_name}' is marked as sensitive",
                suggestion="Review access permissions before sharing query results",
            )

        # Check for RESTRICTED tag
        if "RESTRICTED" in tags:
            return SecurityWarning(
                type=SecurityWarningType.RESTRICTED,
                severity=SecuritySeverity.HIGH,
                table=table_name,
                column=column_name,
                message=f"Column '{column_name}' has restricted access",
                suggestion="Ensure you have appropriate authorization",
            )

        # Pattern-based PII detection
        return self._check_column_by_name(column_name, table_name, table_alias)

    def _check_column_by_name(
        self,
        column_name: str,
        table_name: str,
        table_alias: Optional[str],
    ) -> Optional[SecurityWarning]:
        """Check if column name matches known PII patterns."""
        col_lower = column_name.lower()

        for pattern, info in PII_COLUMN_PATTERNS.items():
            if pattern in col_lower or col_lower == pattern:
                col_ref = (
                    f"{table_alias}.{column_name}" if table_alias else column_name
                )
                pii_type = info["type"]
                auto_fix = None

                if pii_type in AUTO_FIX_TEMPLATES:
                    auto_fix = AUTO_FIX_TEMPLATES[pii_type].format(col=col_ref)

                return SecurityWarning(
                    type=SecurityWarningType.PII,
                    severity=info["severity"],
                    table=table_name,
                    column=column_name,
                    message=f"Column '{column_name}' may contain PII ({pii_type})",
                    suggestion="Consider masking or hashing this column",
                    auto_fix_sql=auto_fix,
                )

        return None

    def _check_patterns_in_sql(
        self,
        sql: str,
        tables: List[DetectedTable],
    ) -> List[SecurityWarning]:
        """Check SQL for PII patterns when metadata is unavailable."""
        warnings = []
        sql_lower = sql.lower()

        # Check for known PII column patterns in the SQL
        for pattern, info in PII_COLUMN_PATTERNS.items():
            if pattern in sql_lower:
                # Try to identify which table the column belongs to
                table_name = "unknown"
                table_alias = None

                for table in tables:
                    table_ref = table.alias or table.name
                    if f"{table_ref.lower()}.{pattern}" in sql_lower:
                        table_name = table.name
                        table_alias = table.alias
                        break

                col_ref = f"{table_alias}.{pattern}" if table_alias else pattern
                pii_type = info["type"]
                auto_fix = None

                if pii_type in AUTO_FIX_TEMPLATES:
                    auto_fix = AUTO_FIX_TEMPLATES[pii_type].format(col=col_ref)

                warnings.append(
                    SecurityWarning(
                        type=SecurityWarningType.PII,
                        severity=info["severity"],
                        table=table_name,
                        column=pattern,
                        message=f"Column '{pattern}' may contain PII ({pii_type})",
                        suggestion="Consider masking or hashing this column",
                        auto_fix_sql=auto_fix,
                    )
                )

        return warnings

    def _get_compliance_tags(self, tags: List[str]) -> Optional[List[str]]:
        """Extract compliance-related tags."""
        compliance_tags = [
            t for t in tags if t in ["GDPR", "HIPAA", "SOX", "PCI", "CCPA", "FERPA"]
        ]
        return compliance_tags if compliance_tags else None
