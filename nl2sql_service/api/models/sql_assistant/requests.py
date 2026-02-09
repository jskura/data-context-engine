"""
Request models for the SQL Assistant API.
"""

from typing import List, Optional
from pydantic import BaseModel, Field

from .common import SqlDialect, UserRole, AnalysisComponent


class SqlAssistantOptions(BaseModel):
    """Options for SQL Assistant analysis."""
    max_table_suggestions: int = Field(default=10, ge=1, le=50)
    max_join_suggestions: int = Field(default=5, ge=1, le=20)
    max_metric_suggestions: int = Field(default=5, ge=1, le=20)
    include_columns: bool = Field(default=True)
    use_llm_disambiguation: bool = Field(default=False)
    perf_warning_row_threshold: int = Field(default=100000)


class SqlAssistantRequest(BaseModel):
    """Unified SQL Assistant analysis request."""
    sql: str = Field(
        ...,
        min_length=1,
        max_length=100000,
        description="SQL query to analyze"
    )
    role: Optional[UserRole] = Field(
        default=None,
        description="User role for context"
    )
    cursor_position: Optional[int] = Field(
        default=None,
        ge=0,
        description="Cursor position in SQL"
    )
    include: List[AnalysisComponent] = Field(
        default_factory=lambda: list(AnalysisComponent),
        description="Analysis components to include"
    )
    dialect: SqlDialect = Field(default=SqlDialect.BIGQUERY)
    options: SqlAssistantOptions = Field(default_factory=SqlAssistantOptions)

    class Config:
        json_schema_extra = {
            "example": {
                "sql": "SELECT c.name, SUM(revenue) FROM orders o JOIN customers c ON",
                "role": "SALES",
                "cursor_position": 58,
                "include": ["tables", "joins", "security", "performance", "disambiguation"],
                "dialect": "bigquery",
                "options": {
                    "max_table_suggestions": 10,
                    "use_llm_disambiguation": False
                }
            }
        }


class SqlAnalysisRequest(BaseModel):
    """Request for SQL parsing only."""
    sql: str = Field(..., min_length=1, max_length=100000)
    dialect: SqlDialect = Field(default=SqlDialect.BIGQUERY)
    cursor_position: Optional[int] = Field(default=None, ge=0)


class TableSuggestionRequest(BaseModel):
    """Request for table suggestions."""
    sql_fragment: str = Field(..., min_length=1, max_length=100000)
    role: Optional[UserRole] = Field(default=None)
    limit: int = Field(default=10, ge=1, le=50)


class JoinSuggestionRequest(BaseModel):
    """Request for join suggestions."""
    tables: List[str] = Field(..., min_length=2, max_length=10)
    sql_context: Optional[str] = Field(default=None)
    role: Optional[UserRole] = Field(default=None)


class SecurityAnalysisRequest(BaseModel):
    """Request for security/PII analysis."""
    sql: str = Field(..., min_length=1, max_length=100000)
    tables: Optional[List[str]] = Field(default=None)


class PerformanceAnalysisRequest(BaseModel):
    """Request for performance analysis."""
    sql: str = Field(..., min_length=1, max_length=100000)
    tables: Optional[List[str]] = Field(default=None)


class DisambiguationRequest(BaseModel):
    """Request for term disambiguation."""
    term: str = Field(..., min_length=1, max_length=200)
    role: Optional[UserRole] = Field(default=None)
    sql_context: Optional[str] = Field(default=None)
    use_llm: bool = Field(default=False)


class SessionRoleRequest(BaseModel):
    """Request to set session role."""
    role: UserRole
