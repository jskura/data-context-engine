"""
Response models for the SQL Assistant API.
"""

from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field

from .common import (
    JoinSource,
    SecuritySeverity,
    SecurityWarningType,
    PerformanceWarningType,
)


# --- SQL Analysis ---

class DetectedTable(BaseModel):
    """A table detected in the SQL."""
    name: str
    alias: Optional[str] = None
    fully_qualified: Optional[str] = None
    schema_name: Optional[str] = Field(default=None, alias="schema")

    class Config:
        populate_by_name = True


class DetectedColumn(BaseModel):
    """A column detected in the SQL."""
    name: str
    table_ref: Optional[str] = None  # Alias or table name used in SQL
    resolved_table: Optional[str] = None  # Actual table name


class IncompleteClause(BaseModel):
    """An incomplete SQL clause."""
    type: str  # "SELECT", "FROM", "JOIN_ON", "WHERE", "GROUP_BY", etc.
    position: int
    context: str  # Surrounding SQL text


class SyntaxError(BaseModel):
    """A SQL syntax error."""
    message: str
    position: Optional[int] = None
    line: Optional[int] = None
    column: Optional[int] = None


class SqlAnalysisResult(BaseModel):
    """Result of SQL parsing and analysis."""
    detected_tables: List[DetectedTable]
    detected_columns: List[DetectedColumn]
    incomplete_clauses: List[IncompleteClause]
    ambiguous_terms: List[str]
    syntax_errors: List[SyntaxError]
    is_valid: bool


# --- Table Suggestions ---

class ColumnInfo(BaseModel):
    """Column information for suggestions."""
    name: str
    type: str
    is_pii: bool = False
    is_nullable: bool = True
    description: Optional[str] = None


class TableMetadata(BaseModel):
    """Metadata about a table."""
    row_count: Optional[int] = None
    size_bytes: Optional[int] = None
    last_modified: Optional[datetime] = None
    quality_score: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    query_frequency: Optional[int] = None  # Queries per month


class TableSuggestion(BaseModel):
    """A suggested table."""
    table_id: str
    table_name: str
    fully_qualified_name: str
    confidence: int = Field(ge=0, le=100)
    reasons: List[str]
    columns: Optional[List[ColumnInfo]] = None
    metadata: Optional[TableMetadata] = None


# --- Join Suggestions ---

class JoinSuggestion(BaseModel):
    """A suggested join condition."""
    from_table: str
    from_alias: Optional[str] = None
    to_table: str
    to_alias: Optional[str] = None
    join_condition: str
    confidence: int = Field(ge=0, le=100)
    source: JoinSource
    snippet: str  # Ready-to-insert SQL
    explanation: Optional[str] = None


# --- Security Warnings ---

class SecurityWarning(BaseModel):
    """A security/PII warning."""
    type: SecurityWarningType
    severity: SecuritySeverity
    table: str
    column: str
    message: str
    suggestion: str
    auto_fix_sql: Optional[str] = None
    compliance_tags: Optional[List[str]] = None  # e.g., ["GDPR", "HIPAA"]


# --- Performance Warnings ---

class PerformanceSuggestion(BaseModel):
    """A suggestion to improve query performance."""
    description: str
    example_sql: str


class EstimatedCost(BaseModel):
    """Estimated query cost."""
    bytes_processed: int
    cost_usd: float


class PerformanceWarning(BaseModel):
    """A performance warning."""
    type: PerformanceWarningType
    severity: SecuritySeverity  # Reuse severity enum
    table: Optional[str] = None
    estimated_rows: Optional[int] = None
    message: str
    suggestions: List[PerformanceSuggestion]
    estimated_cost: Optional[EstimatedCost] = None


# --- Disambiguation ---

class Interpretation(BaseModel):
    """An interpretation of an ambiguous term."""
    id: str
    label: str
    description: str
    table: str
    column: str
    sql_expression: str
    confidence: float = Field(ge=0.0, le=1.0)
    is_role_default: bool = False
    preferred_by_roles: List[str] = Field(default_factory=list)


class RoleDefault(BaseModel):
    """The role-based default interpretation."""
    interpretation_id: str
    reason: str


class Disambiguation(BaseModel):
    """Disambiguation result for an ambiguous term."""
    term: str
    requires_disambiguation: bool
    interpretations: List[Interpretation]
    role_default: Optional[RoleDefault] = None


# --- Metric Suggestions ---

class MetricMeasure(BaseModel):
    """A measure used by a metric."""
    name: str
    agg: str          # sum, count, count_distinct, average, min, max
    expr: str          # SQL expression
    description: str = ""


class MetricSuggestion(BaseModel):
    """A suggested metric from the semantic layer."""
    metric_id: str
    name: str
    label: str
    description: str
    metric_type: str   # simple, derived, cumulative, ratio
    sql_snippet: str   # Ready-to-use SQL expression (e.g. "SUM(mrr_amount)")
    confidence: int = Field(ge=0, le=100)
    reasons: List[str]
    measures: List[MetricMeasure] = Field(default_factory=list)
    dimensions: List[str] = Field(default_factory=list)
    filters: List[str] = Field(default_factory=list)
    group_name: Optional[str] = None  # finance, customers, product


# --- Unified Response ---

class SqlAssistantResponse(BaseModel):
    """Unified SQL Assistant response."""
    request_id: str
    processing_time_ms: int
    sql_analysis: SqlAnalysisResult
    table_suggestions: Optional[List[TableSuggestion]] = None
    join_suggestions: Optional[List[JoinSuggestion]] = None
    security_warnings: Optional[List[SecurityWarning]] = None
    performance_warnings: Optional[List[PerformanceWarning]] = None
    disambiguations: Optional[List[Disambiguation]] = None
    metric_suggestions: Optional[List[MetricSuggestion]] = None


# --- Session Response ---

class SessionRoleResponse(BaseModel):
    """Response after setting session role."""
    session_id: str
    role: str
    updated_at: datetime
