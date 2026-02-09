"""
SQL Assistant API Models.

This module exports all request and response models for the SQL Assistant API.
"""

from .common import (
    SqlDialect,
    UserRole,
    AnalysisComponent,
    JoinSource,
    SecuritySeverity,
    SecurityWarningType,
    PerformanceWarningType,
)

from .requests import (
    SqlAssistantOptions,
    SqlAssistantRequest,
    SqlAnalysisRequest,
    TableSuggestionRequest,
    JoinSuggestionRequest,
    SecurityAnalysisRequest,
    PerformanceAnalysisRequest,
    DisambiguationRequest,
    SessionRoleRequest,
)

from .responses import (
    DetectedTable,
    DetectedColumn,
    IncompleteClause,
    SyntaxError,
    SqlAnalysisResult,
    ColumnInfo,
    TableMetadata,
    TableSuggestion,
    JoinSuggestion,
    SecurityWarning,
    PerformanceSuggestion,
    EstimatedCost,
    PerformanceWarning,
    Interpretation,
    RoleDefault,
    Disambiguation,
    MetricMeasure,
    MetricSuggestion,
    SqlAssistantResponse,
    SessionRoleResponse,
)

__all__ = [
    # Common
    "SqlDialect",
    "UserRole",
    "AnalysisComponent",
    "JoinSource",
    "SecuritySeverity",
    "SecurityWarningType",
    "PerformanceWarningType",
    # Requests
    "SqlAssistantOptions",
    "SqlAssistantRequest",
    "SqlAnalysisRequest",
    "TableSuggestionRequest",
    "JoinSuggestionRequest",
    "SecurityAnalysisRequest",
    "PerformanceAnalysisRequest",
    "DisambiguationRequest",
    "SessionRoleRequest",
    # Responses
    "DetectedTable",
    "DetectedColumn",
    "IncompleteClause",
    "SyntaxError",
    "SqlAnalysisResult",
    "ColumnInfo",
    "TableMetadata",
    "TableSuggestion",
    "JoinSuggestion",
    "SecurityWarning",
    "PerformanceSuggestion",
    "EstimatedCost",
    "PerformanceWarning",
    "Interpretation",
    "RoleDefault",
    "Disambiguation",
    "MetricMeasure",
    "MetricSuggestion",
    "SqlAssistantResponse",
    "SessionRoleResponse",
]
