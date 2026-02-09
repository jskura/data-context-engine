"""
Common types and enums for the SQL Assistant API.
"""

from enum import Enum


class SqlDialect(str, Enum):
    """Supported SQL dialects."""
    BIGQUERY = "bigquery"
    ANSI = "ansi"
    POSTGRES = "postgres"
    MYSQL = "mysql"


class UserRole(str, Enum):
    """User roles for personalized disambiguation."""
    SALES = "SALES"
    MARKETING = "MARKETING"
    FINANCE = "FINANCE"
    OPERATIONS = "OPERATIONS"
    PRODUCT = "PRODUCT"
    ENGINEERING = "ENGINEERING"
    EXECUTIVE = "EXECUTIVE"
    ANALYST = "ANALYST"


class AnalysisComponent(str, Enum):
    """Components that can be included in SQL analysis."""
    TABLES = "tables"
    JOINS = "joins"
    SECURITY = "security"
    PERFORMANCE = "performance"
    DISAMBIGUATION = "disambiguation"
    METRICS = "metrics"


class JoinSource(str, Enum):
    """Source of join suggestion."""
    FOREIGN_KEY = "foreign_key"
    USAGE_PATTERN = "usage_pattern"
    INFERRED = "inferred"
    EXPLICIT = "explicit"


class SecuritySeverity(str, Enum):
    """Severity level for security and performance warnings."""
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class SecurityWarningType(str, Enum):
    """Type of security warning."""
    PII = "PII"
    SENSITIVE = "SENSITIVE"
    RESTRICTED = "RESTRICTED"
    COMPLIANCE = "COMPLIANCE"


class PerformanceWarningType(str, Enum):
    """Type of performance warning."""
    FULL_SCAN = "full_scan"
    LARGE_TABLE_SCAN = "large_table_scan"
    MISSING_PARTITION_FILTER = "missing_partition_filter"
    EXPENSIVE_JOIN = "expensive_join"
    MISSING_INDEX = "missing_index"
    SELECT_STAR = "select_star"
