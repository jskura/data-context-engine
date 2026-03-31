"""Pydantic models for evaluation framework."""

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class EvalType(str, Enum):
    """Evaluation type discriminator."""
    NL2SQL = "nl2sql"
    GRAPH_TRAVERSAL = "graph_traversal"
    CONTEXT_ASSEMBLY = "context_assembly"
    CONVERSATIONAL_ANALYTICS = "conversational_analytics"
    NL2METADATA = "nl2metadata"  # Deferred to future phase


class QuestionCategory(str, Enum):
    REVENUE_DISAMBIGUATION = "revenue_disambiguation"
    CHURN_RETENTION = "churn_retention"
    CROSS_SYSTEM_JOIN = "cross_system_join"
    ROLE_DEPENDENT = "role_dependent"
    TEMPORAL_AMBIGUITY = "temporal_ambiguity"
    AGGREGATION_AMBIGUITY = "aggregation_ambiguity"
    CUSTOMER_IDENTITY = "customer_identity"
    DEFINITION_AMBIGUITY = "definition_ambiguity"


class Complexity(str, Enum):
    MEDIUM = "medium"
    HIGH = "high"
    VERY_HIGH = "very_high"


class PersonaRole(str, Enum):
    SALES = "SALES"
    MARKETING = "MARKETING"
    FINANCE = "FINANCE"
    ENGINEERING = "ENGINEERING"
    DATA = "DATA"
    EXECUTIVE = "EXECUTIVE"


class EvalQuestion(BaseModel):
    """A business question parsed from BUSINESS_QUESTIONS.md."""

    id: str = Field(description="Question ID, e.g., 'Q1.1'")
    text: str = Field(description="Natural language question text")
    category: QuestionCategory
    section_number: int = Field(description="Section number in markdown (1-8)")
    ambiguous_term: Optional[str] = Field(
        default=None, description="Primary ambiguous term"
    )
    expected_tables: list[str] = Field(
        default_factory=list, description="dbt tables that should be selected"
    )
    interpretation_count: int = Field(
        default=1, description="Number of valid interpretations"
    )
    source_systems: list[str] = Field(
        default_factory=list, description="Source systems involved"
    )
    complexity: Complexity = Field(default=Complexity.MEDIUM)


class EvalRunResult(BaseModel):
    """Result of a single pipeline run (one question x one role)."""

    eval_type: EvalType = Field(
        default=EvalType.NL2SQL,
        description="Type of evaluation that produced this result",
    )

    question_id: str
    question_text: str
    category: QuestionCategory
    role: PersonaRole

    # Pipeline response
    pipeline_status: str  # SUCCESS, CLARIFICATION_NEEDED, LOW_CONFIDENCE, ERROR
    request_id: Optional[str] = None
    sql: Optional[str] = None
    explanation: Optional[str] = None
    confidence: Optional[float] = None
    total_time_ms: int = 0

    # Parse stage
    concepts_extracted: list[str] = Field(default_factory=list)
    ambiguities_detected: list[str] = Field(default_factory=list)
    clarification_question: Optional[str] = None

    # Traverse stage
    tables_selected: list[str] = Field(default_factory=list)
    join_paths_found: int = 0

    # Validate stage
    validation_pass: Optional[bool] = None
    validation_errors: list[str] = Field(default_factory=list)

    # Evaluation scores
    table_match: Optional[bool] = None
    disambiguation_correct: Optional[bool] = None

    # Error info
    error_message: Optional[str] = None

    # Feedback tracking
    nl2sql_feedback_submitted: bool = False
    graph_feedback_submitted: bool = False


class EvalReport(BaseModel):
    """Complete evaluation report."""

    eval_type: EvalType = Field(
        default=EvalType.NL2SQL,
        description="Type of evaluation",
    )
    eval_version: str = Field(
        default="1.0",
        description="Schema version for forward compatibility",
    )

    metadata: dict
    summary: dict
    by_category: dict
    by_role: dict
    results: list[EvalRunResult]
