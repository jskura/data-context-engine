"""
NL2SQL API Request Models

Pydantic models for all pipeline endpoint requests.
"""

from typing import Optional, List, Dict, Any
from enum import Enum
from pydantic import BaseModel, Field
from uuid import UUID


class TraversalStrategy(str, Enum):
    """Strategy for graph traversal."""
    SEMANTIC_FIRST = "SEMANTIC_FIRST"
    SCHEMA_FIRST = "SCHEMA_FIRST"
    HYBRID = "HYBRID"


class SQLStyle(str, Enum):
    """SQL output formatting style."""
    READABLE = "readable"
    COMPACT = "compact"
    PERFORMANT = "performant"


# =============================================================================
# Parse Endpoint
# =============================================================================

class Clarification(BaseModel):
    """A resolved clarification from a previous round."""
    concept: str = Field(..., description="The concept that was clarified")
    resolved_to: str = Field(..., description="The value user selected")


class ParseRequest(BaseModel):
    """Request for parsing natural language query."""
    question: str = Field(..., min_length=3, max_length=2000, description="Natural language question")
    session_id: Optional[str] = Field(None, description="Session ID for context continuity")
    user_id: Optional[str] = Field(None, description="User ID for personalization")
    user_role: Optional[str] = Field(None, description="User role for context (e.g., FINANCE, SALES)")
    clarifications: Optional[List[Clarification]] = Field(
        default=None,
        description="Clarifications from previous rounds"
    )

    class Config:
        json_schema_extra = {
            "example": {
                "question": "What are our top 10 customers by revenue this quarter?",
                "session_id": "550e8400-e29b-41d4-a716-446655440000",
                "user_id": "user_123"
            }
        }


class ClarificationResponse(BaseModel):
    """User's response to a clarification question."""
    original_question: str = Field(..., description="The original natural language question")
    concept: str = Field(..., description="The concept being clarified")
    selected_value: str = Field(..., description="The option value user selected")
    session_id: Optional[str] = Field(None, description="Session ID")
    user_id: Optional[str] = Field(None, description="User ID")
    user_role: Optional[str] = Field(None, description="User role for context (e.g., FINANCE, SALES)")
    previous_clarifications: Optional[List[Clarification]] = Field(
        default=None,
        description="Previous clarifications from this session"
    )

    class Config:
        json_schema_extra = {
            "example": {
                "original_question": "What are our top customers by revenue?",
                "concept": "revenue",
                "selected_value": "net_revenue",
                "session_id": "sess_123",
                "user_role": "FINANCE"
            }
        }


# =============================================================================
# Traverse Endpoint
# =============================================================================

class ConceptInput(BaseModel):
    """A concept extracted from parsing."""
    text: str = Field(..., description="Original text from query")
    type: str = Field(..., description="Type of concept")
    confidence: float = Field(..., ge=0, le=1, description="Extraction confidence")
    normalized: Optional[str] = Field(None, description="Normalized form of concept")
    source: str = Field(default="pattern", description="How it was extracted: pattern, llm, user_profile")


# Alias for compatibility with tests
ExtractedConcept = ConceptInput


class TraverseRequest(BaseModel):
    """Request for traversing the knowledge graph."""
    request_id: str = Field(..., description="Request ID from parse step")
    question: str = Field(..., description="Original natural language question")
    user_id: Optional[str] = Field(None, description="User ID for personalization")
    user_role: Optional[str] = Field(None, description="User role for context")
    session_id: Optional[str] = Field(None, description="Session ID for context continuity")
    concepts: List[ConceptInput] = Field(..., description="Concepts extracted from parsing")
    confidence_scores: Optional[Dict[str, Any]] = Field(None, description="Phase 1 confidence scores from parse")
    strategy: TraversalStrategy = Field(
        default=TraversalStrategy.SEMANTIC_FIRST,
        description="Traversal strategy"
    )
    max_depth: int = Field(default=4, ge=1, le=10, description="Maximum traversal depth")
    max_tables: int = Field(default=10, ge=1, le=50, description="Maximum tables to return")

    class Config:
        json_schema_extra = {
            "example": {
                "request_id": "req_123",
                "concepts": [
                    {"text": "customers", "type": "ENTITY", "confidence": 0.92},
                    {"text": "revenue", "type": "METRIC", "confidence": 0.98}
                ],
                "strategy": "SEMANTIC_FIRST"
            }
        }


# =============================================================================
# Context Endpoint
# =============================================================================

class TableInput(BaseModel):
    """A table found during traversal."""
    id: str
    name: str
    relevance_score: float
    columns: List[str]


class JoinPathInput(BaseModel):
    """A join path between tables."""
    tables: List[str]
    condition: str
    type: str = "INNER"
    confidence: float


class UserPreferences(BaseModel):
    """User preferences for SQL generation."""
    sql_style: SQLStyle = Field(default=SQLStyle.READABLE)
    include_comments: bool = Field(default=True)
    use_ctes: bool = Field(default=True)
    include_sample_values: bool = Field(default=True)


class ContextRequest(BaseModel):
    """Request for assembling context package."""
    request_id: str = Field(..., description="Request ID from traverse step")
    tables: List[TableInput] = Field(..., description="Tables found during traversal")
    join_paths: List[JoinPathInput] = Field(..., description="Join paths between tables")
    user_preferences: Optional[UserPreferences] = Field(
        default=None,
        description="User preferences for output"
    )

    class Config:
        json_schema_extra = {
            "example": {
                "request_id": "req_123",
                "tables": [
                    {"id": "table:fct_orders", "name": "fct_orders", "relevance_score": 0.92, "columns": ["order_id", "revenue"]}
                ],
                "join_paths": [
                    {"tables": ["fct_orders", "dim_customers"], "condition": "fct_orders.customer_id = dim_customers.customer_id", "type": "INNER", "confidence": 0.95}
                ]
            }
        }


# =============================================================================
# Generate Endpoint
# =============================================================================

class GenerateRequest(BaseModel):
    """Request for generating SQL."""
    request_id: str = Field(..., description="Request ID from context step")
    question: str = Field(..., description="Original natural language question")
    context_package: Dict[str, Any] = Field(..., description="Context package from context step")

    # Optional: Run full pipeline in one call
    full_pipeline: bool = Field(
        default=False,
        description="If true, runs entire pipeline from question"
    )

    class Config:
        json_schema_extra = {
            "example": {
                "request_id": "req_123",
                "question": "What are our top 10 customers by revenue this quarter?",
                "context_package": {"schema": {}, "semantic": {}}
            }
        }


# =============================================================================
# Validate Endpoint
# =============================================================================

class ValidateRequest(BaseModel):
    """Request for validating SQL."""
    request_id: str = Field(..., description="Request ID from generate step")
    sql: str = Field(..., min_length=1, description="SQL to validate")
    project_id: Optional[str] = Field(None, description="GCP project for dry-run")

    class Config:
        json_schema_extra = {
            "example": {
                "request_id": "req_123",
                "sql": "SELECT customer_name, SUM(revenue) FROM fct_orders GROUP BY 1",
                "project_id": "my-gcp-project"
            }
        }


# =============================================================================
# Unified Pipeline Request
# =============================================================================

class PipelineRequest(BaseModel):
    """
    Unified request for full NL2SQL pipeline.

    Runs all stages: parse -> traverse -> context -> generate -> validate
    """
    question: str = Field(..., min_length=3, max_length=2000)
    session_id: Optional[str] = Field(None)
    user_id: Optional[str] = Field(None)
    user_role: Optional[str] = Field(None, description="User role for context (e.g., FINANCE, SALES)")
    validate_sql: bool = Field(default=True, description="Run BigQuery dry-run validation")
    include_trace: bool = Field(default=True, description="Include full LLM trace in response")
    preferences: Optional[Dict[str, Any]] = Field(None, description="User preferences and context")

    class Config:
        json_schema_extra = {
            "example": {
                "question": "What are our top 10 customers by revenue this quarter?",
                "session_id": "sess_123",
                "validate_sql": True,
                "include_trace": True
            }
        }


# =============================================================================
# Feedback Request
# =============================================================================

class FeedbackRequest(BaseModel):
    """User feedback on generated SQL."""
    request_id: str = Field(..., description="Request ID of the query")
    score: int = Field(..., ge=-1, le=1, description="-1 (thumbs down), 0 (neutral), 1 (thumbs up)")
    comment: Optional[str] = Field(None, max_length=1000, description="Optional feedback comment")
    corrected_sql: Optional[str] = Field(None, description="User's corrected SQL if any")

    class Config:
        json_schema_extra = {
            "example": {
                "request_id": "req_123",
                "score": 1,
                "comment": "Perfect query!"
            }
        }
