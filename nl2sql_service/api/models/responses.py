"""
NL2SQL API Response Models

Pydantic models for all pipeline endpoint responses.
Designed for full transparency - every step is visible.
"""

from typing import Optional, List, Dict, Any
from enum import Enum
from pydantic import BaseModel, Field
from datetime import datetime


class ResponseStatus(str, Enum):
    """Status of the response."""
    SUCCESS = "SUCCESS"
    CLARIFICATION_NEEDED = "CLARIFICATION_NEEDED"
    LOW_CONFIDENCE = "LOW_CONFIDENCE"
    ERROR = "ERROR"
    PARTIAL = "PARTIAL"


class ConceptType(str, Enum):
    """Types of concepts extracted from natural language."""
    ENTITY = "ENTITY"
    METRIC = "METRIC"
    DIMENSION = "DIMENSION"
    FILTER = "FILTER"
    TEMPORAL = "TEMPORAL"
    RANKING = "RANKING"
    AGGREGATION = "AGGREGATION"
    COMPARISON = "COMPARISON"


class IntentType(str, Enum):
    """Query intent types."""
    AGGREGATE = "AGGREGATE"
    AGGREGATE_RANK = "AGGREGATE_RANK"
    TREND = "TREND"
    COMPARE = "COMPARE"
    FILTER = "FILTER"
    LOOKUP = "LOOKUP"
    LIST = "LIST"


class MatchType(str, Enum):
    """How a concept was matched to graph entities."""
    EXACT = "EXACT"
    SYNONYM = "SYNONYM"
    FUZZY = "FUZZY"
    INFERRED = "INFERRED"


# =============================================================================
# Parse Response
# =============================================================================

class ExtractedConcept(BaseModel):
    """A concept extracted from the natural language query."""
    text: str = Field(..., description="Original text from query")
    type: ConceptType = Field(..., description="Type of concept")
    confidence: float = Field(..., ge=0, le=1, description="Extraction confidence")
    normalized: Optional[str] = Field(None, description="Normalized form of concept")
    source: str = Field(default="pattern", description="How it was extracted: pattern, llm, user_profile")


class DetectedIntent(BaseModel):
    """The detected intent of the query."""
    type: IntentType = Field(..., description="Primary intent type")
    confidence: float = Field(..., ge=0, le=1)
    secondary_intents: List[IntentType] = Field(default_factory=list)


class AmbiguityOption(BaseModel):
    """An option for resolving an ambiguity."""
    value: str = Field(..., description="Internal value")
    label: str = Field(..., description="Display label")
    description: str = Field(..., description="Description of this option")


class DetectedAmbiguity(BaseModel):
    """An ambiguity requiring clarification."""
    concept: str = Field(..., description="The ambiguous concept")
    options: List[AmbiguityOption] = Field(..., description="Possible interpretations")
    clarification_question: str = Field(..., description="Question to ask user")


class ClarificationNeeded(BaseModel):
    """Details when clarification is required."""
    question: str = Field(..., description="Question to present to user")
    options: List[AmbiguityOption] = Field(..., description="Options to choose from")
    round: int = Field(..., ge=1, description="Current clarification round")
    max_rounds: int = Field(default=3, description="Maximum rounds allowed")


class SessionContext(BaseModel):
    """Context from the current session."""
    previous_tables: List[str] = Field(default_factory=list)
    filters_applied: List[str] = Field(default_factory=list)
    previous_queries: int = Field(default=0)


class ParseResponse(BaseModel):
    """Response from the parse endpoint."""
    request_id: str = Field(..., description="Unique request identifier")
    status: ResponseStatus = Field(..., description="Response status")

    # Extracted information
    concepts: List[ExtractedConcept] = Field(default_factory=list)
    intent: Optional[DetectedIntent] = None

    # Clarification (if needed)
    ambiguities: List[DetectedAmbiguity] = Field(default_factory=list)
    clarification: Optional[ClarificationNeeded] = None

    # Confidence scoring (Phase 16.6 integration)
    confidence_scores: Dict[str, Any] = Field(
        default_factory=dict,
        description="Confidence scores for ambiguous terms (from Phase 1 scoring)"
    )
    resolved_terms: Dict[str, str] = Field(
        default_factory=dict,
        description="Terms resolved with high confidence (term -> interpretation)"
    )

    # Session context
    session_context: Optional[SessionContext] = None

    # Timing
    processing_time_ms: int = Field(..., description="Processing time in milliseconds")

    class Config:
        json_schema_extra = {
            "example": {
                "request_id": "req_550e8400",
                "status": "SUCCESS",
                "concepts": [
                    {"text": "customers", "type": "ENTITY", "confidence": 0.92, "source": "pattern"},
                    {"text": "revenue", "type": "METRIC", "confidence": 0.98, "source": "pattern"}
                ],
                "intent": {"type": "AGGREGATE_RANK", "confidence": 0.88, "secondary_intents": []},
                "processing_time_ms": 45
            }
        }


# =============================================================================
# Traverse Response
# =============================================================================

class GlossaryMatch(BaseModel):
    """A match to a glossary term."""
    term: str
    glossary_id: str
    confidence: float
    match_type: MatchType


class TraversalStep(BaseModel):
    """A single step in the graph traversal."""
    step: int = Field(..., description="Step number")
    action: str = Field(..., description="What was done")
    input: Optional[List[str]] = Field(None, description="Input entities/concepts")
    matches: Optional[List[GlossaryMatch]] = None
    from_entities: Optional[List[str]] = Field(None, alias="from")
    to_entities: Optional[List[str]] = Field(None, alias="to")
    relationships: Optional[List[str]] = None


class TraversalStatistics(BaseModel):
    """Statistics about the traversal."""
    nodes_visited: int
    edges_traversed: int
    max_depth: int
    time_ms: int


class TraversalPath(BaseModel):
    """The complete traversal path."""
    algorithm: str = Field(..., description="Algorithm used")
    steps: List[TraversalStep] = Field(..., description="Steps taken")
    statistics: TraversalStatistics


class FoundTable(BaseModel):
    """A table found during traversal."""
    id: str = Field(..., description="Table unique ID")
    name: str = Field(..., description="Table name")
    full_name: Optional[str] = Field(None, description="Fully qualified name")
    relevance_score: float = Field(..., ge=0, le=1)
    reason: str = Field(..., description="Why this table was selected")
    columns: List[str] = Field(..., description="Relevant columns")
    layer: str = Field(default="physical", description="Which layer: physical, logical, semantic")


class JoinPath(BaseModel):
    """A join path between tables."""
    tables: List[str]
    condition: str
    type: str = "INNER"
    confidence: float


class TraverseResponse(BaseModel):
    """Response from the traverse endpoint."""
    request_id: str
    status: ResponseStatus

    # Traversal details (full transparency)
    traversal_path: TraversalPath

    # Results
    tables_found: List[FoundTable] = Field(default_factory=list)
    join_paths: List[JoinPath] = Field(default_factory=list)

    # Phase 16.6: Confidence scoring
    refined_confidence_scores: Optional[Dict[str, Any]] = Field(None, description="Phase 2 confidence scores with table context")
    decision_changes: Optional[List[Dict[str, Any]]] = Field(None, description="Decision changes between Phase 1 and Phase 2")

    # Timing
    processing_time_ms: int


# =============================================================================
# Context Response
# =============================================================================

class ColumnInfo(BaseModel):
    """Column metadata for context package."""
    name: str
    type: str
    description: Optional[str] = None
    business_term: Optional[str] = None
    sample_values: Optional[List[Any]] = None
    is_nullable: bool = True
    is_primary_key: bool = False
    is_foreign_key: bool = False


class TableSchema(BaseModel):
    """Table schema for context package."""
    name: str
    full_name: str
    description: Optional[str] = None
    columns: List[ColumnInfo]
    row_count: Optional[int] = None
    partition_key: Optional[str] = None
    cluster_keys: Optional[List[str]] = None


class Relationship(BaseModel):
    """Table relationship for context package."""
    from_column: str = Field(..., alias="from")
    to_column: str = Field(..., alias="to")
    type: str = "MANY_TO_ONE"
    cardinality: Optional[str] = None


class SchemaContext(BaseModel):
    """Schema portion of context package."""
    tables: List[TableSchema]
    relationships: List[Relationship]


class MetricDefinition(BaseModel):
    """A metric definition."""
    name: str
    expression: str
    description: Optional[str] = None


class DimensionDefinition(BaseModel):
    """A dimension definition."""
    name: str
    table: str
    key_column: str
    display_column: Optional[str] = None


class BusinessTermDefinition(BaseModel):
    """A business term definition."""
    term: str
    definition: str
    synonyms: List[str] = Field(default_factory=list)
    related_columns: List[str] = Field(default_factory=list)


class SemanticContext(BaseModel):
    """Semantic portion of context package."""
    metrics: List[MetricDefinition] = Field(default_factory=list)
    dimensions: List[DimensionDefinition] = Field(default_factory=list)
    business_terms: List[BusinessTermDefinition] = Field(default_factory=list)


class TemporalContext(BaseModel):
    """Temporal context for date/time handling."""
    current_date: str
    current_quarter: Optional[str] = None
    quarter_start: Optional[str] = None
    quarter_end: Optional[str] = None
    fiscal_year_start_month: int = 1


class ExampleQuery(BaseModel):
    """An example query for few-shot learning."""
    question: str
    sql: str
    similarity: Optional[float] = None


class SamplesContext(BaseModel):
    """Sample data for context package."""
    queries: List[ExampleQuery] = Field(default_factory=list)
    values: Dict[str, List[Any]] = Field(default_factory=dict)


class ContextPackage(BaseModel):
    """The complete context package for LLM."""
    schema_context: SchemaContext = Field(..., alias="schema")
    semantic: SemanticContext
    temporal: TemporalContext
    samples: SamplesContext

    model_config = {"populate_by_name": True}


class ContextResponse(BaseModel):
    """Response from the context endpoint."""
    request_id: str
    status: ResponseStatus
    context_package: ContextPackage
    processing_time_ms: int


# =============================================================================
# Generate Response
# =============================================================================

class LLMTurn(BaseModel):
    """A single turn in the LLM conversation."""
    turn: int
    role: str  # "user" or "assistant"
    content: str
    tokens: int


class LLMTrace(BaseModel):
    """Full trace of LLM interaction."""
    model: str
    turns: List[LLMTurn]
    total_tokens: int
    input_tokens: int
    output_tokens: int
    time_ms: int


class SQLAlternative(BaseModel):
    """An alternative SQL query."""
    description: str
    sql: str
    trade_off: str


class GenerateResponse(BaseModel):
    """Response from the generate endpoint."""
    request_id: str
    status: ResponseStatus

    # Generated SQL
    sql: str = Field(..., description="Generated SQL query")
    explanation: str = Field(..., description="Explanation of the query")
    confidence: float = Field(..., ge=0, le=1)

    # Alternatives
    alternatives: List[SQLAlternative] = Field(default_factory=list)

    # Full LLM trace (transparency)
    llm_trace: Optional[LLMTrace] = None

    # Timing
    processing_time_ms: int


# =============================================================================
# Validate Response
# =============================================================================

class ValidationResult(BaseModel):
    """SQL validation results."""
    syntax_valid: bool
    tables_exist: bool
    columns_exist: bool
    permissions_ok: bool
    errors: List[str] = Field(default_factory=list)


class ExecutionStage(BaseModel):
    """A stage in the execution plan."""
    stage: int
    operation: str
    table: Optional[str] = None
    predicate: Optional[str] = None
    tables: Optional[List[str]] = None
    type: Optional[str] = None
    function: Optional[str] = None
    rows_estimated: Optional[int] = None
    bytes_estimated: Optional[int] = None
    rows_output: Optional[int] = None


class ExecutionPlan(BaseModel):
    """BigQuery execution plan."""
    estimated_bytes_processed: int
    estimated_bytes_billed: int
    estimated_cost_usd: float
    stages: List[ExecutionStage]


class ValidateResponse(BaseModel):
    """Response from the validate endpoint."""
    request_id: str
    status: ResponseStatus

    # Validation
    validation: ValidationResult

    # Execution plan (from dry-run)
    execution_plan: Optional[ExecutionPlan] = None

    # Suggestions
    warnings: List[str] = Field(default_factory=list)
    suggestions: List[str] = Field(default_factory=list)

    # Timing
    processing_time_ms: int


# =============================================================================
# Error Response
# =============================================================================

class ErrorResponse(BaseModel):
    """Error response for any endpoint."""
    request_id: Optional[str] = None
    status: ResponseStatus = ResponseStatus.ERROR
    error_code: str
    error_message: str
    details: Optional[Dict[str, Any]] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)


# =============================================================================
# Full Pipeline Response
# =============================================================================

class PipelineResponse(BaseModel):
    """
    Response from the full pipeline endpoint.

    Combines all stages with full transparency.
    """
    request_id: str
    status: ResponseStatus

    # Final results
    sql: Optional[str] = None
    explanation: Optional[str] = None
    confidence: Optional[float] = None

    # Stage results (full transparency)
    parse_result: Optional[ParseResponse] = None
    traverse_result: Optional[TraverseResponse] = None
    context_result: Optional[ContextResponse] = None
    generate_result: Optional[GenerateResponse] = None
    validate_result: Optional[ValidateResponse] = None

    # Context Search agent result (Super Search)
    context_search_result: Optional[Dict[str, Any]] = None

    # Clarification (if needed mid-pipeline)
    clarification: Optional[ClarificationNeeded] = None

    # Proactive suggestions
    follow_up_suggestions: List[str] = Field(default_factory=list)

    # Total timing
    total_time_ms: int
