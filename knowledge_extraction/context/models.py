"""
Data models for the NL2SQL Context Generator.

This module defines the core data structures for context generation,
including business concepts, semantic mappings, table recommendations,
join paths, and the complete context package.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, ConfigDict


# =============================================================================
# Enums
# =============================================================================

class ConfidenceLevel(str, Enum):
    """Confidence level for recommendations."""
    HIGH = "high"           # > 0.85
    MEDIUM = "medium"       # 0.6 - 0.85
    LOW = "low"             # 0.4 - 0.6
    UNCERTAIN = "uncertain" # < 0.4

    @classmethod
    def from_score(cls, score: float) -> "ConfidenceLevel":
        """Get confidence level from numeric score."""
        if score > 0.85:
            return cls.HIGH
        elif score > 0.6:
            return cls.MEDIUM
        elif score > 0.4:
            return cls.LOW
        else:
            return cls.UNCERTAIN


class IntentType(str, Enum):
    """Types of query intent detected from natural language."""
    AGGREGATE = "aggregate"      # SUM, COUNT, AVG, etc.
    FILTER = "filter"            # WHERE conditions
    GROUP = "group"              # GROUP BY
    COMPARE = "compare"          # Year-over-year, A vs B
    TREND = "trend"              # Over time analysis
    LOOKUP = "lookup"            # Simple retrieval
    JOIN = "join"                # Multiple table combination
    RANK = "rank"                # TOP N, RANK, etc.


class ConceptType(str, Enum):
    """Types of business concepts."""
    METRIC = "metric"            # Measure, calculation
    DIMENSION = "dimension"      # Grouping attribute
    ENTITY = "entity"            # Business object
    FILTER = "filter"            # Filtering condition
    TEMPORAL = "temporal"        # Time-related


class MatchType(str, Enum):
    """How a concept was matched to a glossary term."""
    EXACT = "exact"
    SYNONYM = "synonym"
    FUZZY = "fuzzy"
    RELATED = "related"
    REVERSE = "reverse"  # discovered via reverse traversal from table


class DiscoverySource(str, Enum):
    """How an entity was discovered during context assembly."""
    KEYWORD = "keyword"
    EMBEDDING = "embedding"
    CONCEPT_EMBEDDING = "concept_embedding"
    HYBRID = "hybrid"
    REVERSE_TRAVERSAL = "reverse_traversal"
    COLUMN_SEARCH = "column_search"


class ColumnRole(str, Enum):
    """Role of a column in SQL generation."""
    DIMENSION = "dimension"
    MEASURE = "measure"
    KEY = "key"            # primary/foreign key
    ATTRIBUTE = "attribute" # default
    TEMPORAL = "temporal"  # time dimension


# =============================================================================
# Core Dataclasses
# =============================================================================

@dataclass
class BusinessConcept:
    """
    A business concept extracted from the question.

    Represents the semantic meaning that needs to be mapped
    to physical data structures.
    """
    concept: str
    original_text: str
    position: int
    type: ConceptType
    synonyms: List[str] = field(default_factory=list)
    confidence: float = 1.0
    extraction_source: str = "regex"
    matched_entity_id: Optional[str] = None
    grounding_score: Optional[float] = None
    reasoning: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        result = {
            "concept": self.concept,
            "original_text": self.original_text,
            "position": self.position,
            "type": self.type.value if isinstance(self.type, ConceptType) else self.type,
            "synonyms": self.synonyms,
            "confidence": self.confidence,
            "extraction_source": self.extraction_source,
        }
        if self.matched_entity_id:
            result["matched_entity_id"] = self.matched_entity_id
        if self.grounding_score is not None:
            result["grounding_score"] = self.grounding_score
        if self.reasoning:
            result["reasoning"] = self.reasoning
        return result


@dataclass
class GlossaryTermMatch:
    """
    A match between an extracted concept and a glossary term.
    """
    term_id: str
    term_name: str
    definition: str
    match_type: MatchType
    match_confidence: float
    sql_expression: Optional[str] = None
    related_terms: List[str] = field(default_factory=list)
    discovery_source: DiscoverySource = DiscoverySource.KEYWORD

    def to_dict(self) -> Dict[str, Any]:
        return {
            "term_id": self.term_id,
            "term_name": self.term_name,
            "definition": self.definition,
            "match_type": self.match_type.value if isinstance(self.match_type, MatchType) else self.match_type,
            "match_confidence": self.match_confidence,
            "sql_expression": self.sql_expression,
            "related_terms": self.related_terms,
            "discovery_source": self.discovery_source.value if hasattr(self.discovery_source, 'value') else str(self.discovery_source),
        }


@dataclass
class SemanticMapping:
    """
    Mapping from a business concept to its semantic/logical implementation.

    Bridges the gap between business terms and physical data.
    """
    concept: BusinessConcept
    glossary_term: Optional[GlossaryTermMatch]
    sql_expression: Optional[str]
    column_references: List[str]  # canonical_ids
    model_references: List[str]   # canonical_ids
    calculation_notes: str = ""
    confidence: float = 1.0
    disambiguation: Dict[str, float] = field(default_factory=dict)
    discovery_source: DiscoverySource = DiscoverySource.KEYWORD

    def to_dict(self) -> Dict[str, Any]:
        return {
            "concept": self.concept.to_dict(),
            "glossary_term": self.glossary_term.to_dict() if self.glossary_term else None,
            "sql_expression": self.sql_expression,
            "column_references": self.column_references,
            "model_references": self.model_references,
            "calculation_notes": self.calculation_notes,
            "confidence": self.confidence,
            "disambiguation": self.disambiguation,
            "discovery_source": self.discovery_source.value if hasattr(self.discovery_source, 'value') else str(self.discovery_source),
        }


@dataclass
class EmbeddingDiscoveryResult:
    """Results from embedding-based semantic discovery."""
    glossary_matches: List["GlossaryTermMatch"] = field(default_factory=list)
    table_matches: List["TableRecommendation"] = field(default_factory=list)
    raw_matches: List[Dict[str, Any]] = field(default_factory=list)
    search_time_ms: float = 0.0
    total_candidates: int = 0
    min_similarity_used: float = 0.4

    def to_dict(self) -> Dict[str, Any]:
        return {
            "glossary_matches_count": len(self.glossary_matches),
            "table_matches_count": len(self.table_matches),
            "raw_matches_count": len(self.raw_matches),
            "search_time_ms": self.search_time_ms,
            "total_candidates": self.total_candidates,
            "min_similarity_used": self.min_similarity_used,
            "table_matches": [t.to_dict() for t in self.table_matches],
            "glossary_matches": [g.to_dict() for g in self.glossary_matches],
            "raw_matches": self.raw_matches,
        }


@dataclass
class MeasureInfo:
    """A measure from the semantic layer with its SQL expression."""
    id: str
    name: str
    agg: str              # sum, count, count_distinct, average, min, max
    expr: str             # SQL column expression (e.g. "amount", "CASE WHEN...")
    description: str = ""
    semantic_model: str = ""
    column_id: Optional[str] = None  # linked physical column via DERIVED_FROM

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "agg": self.agg,
            "expr": self.expr,
            "description": self.description,
            "semantic_model": self.semantic_model,
            "column_id": self.column_id,
        }


@dataclass
class MetricDefinition:
    """A resolved metric with full SQL generation context."""
    id: str
    name: str
    label: str
    description: str
    metric_type: str       # simple, derived, cumulative, ratio
    measures: List[MeasureInfo] = field(default_factory=list)
    dimensions: List[str] = field(default_factory=list)  # valid GROUP BY dimensions
    filters: List[str] = field(default_factory=list)     # default filters
    expression: Optional[str] = None  # for derived metrics
    sql_snippet: Optional[str] = None # assembled SQL (e.g. "SUM(amount)")
    relevance_score: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "label": self.label,
            "description": self.description,
            "metric_type": self.metric_type,
            "measures": [m.to_dict() for m in self.measures],
            "dimensions": self.dimensions,
            "filters": self.filters,
            "expression": self.expression,
            "sql_snippet": self.sql_snippet,
            "relevance_score": self.relevance_score,
        }


@dataclass
class SavedQueryInfo:
    """A pre-built query template from the semantic layer."""
    id: str
    name: str
    description: str
    metrics: List[str] = field(default_factory=list)     # metric names
    group_by: List[str] = field(default_factory=list)    # dimension names
    where: List[str] = field(default_factory=list)       # filter conditions
    relevance_score: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "metrics": self.metrics,
            "group_by": self.group_by,
            "where": self.where,
            "relevance_score": self.relevance_score,
        }


@dataclass
class ColumnInfo:
    """Detailed information about a column."""
    canonical_id: str
    name: str
    data_type: str
    description: Optional[str] = None
    sample_values: List[str] = field(default_factory=list)
    statistics: Dict[str, Any] = field(default_factory=dict)
    business_terms: List[str] = field(default_factory=list)
    is_primary_key: bool = False
    is_foreign_key: bool = False
    foreign_key_target: Optional[str] = None
    role: "ColumnRole" = None  # type: ignore[assignment]  # set in __post_init__
    measure_agg: Optional[str] = None   # if role=MEASURE: "sum", "count", etc.
    measure_expr: Optional[str] = None  # if role=MEASURE: SQL expression
    is_relevant: bool = False           # Set during column pruning (Phase B)

    def __post_init__(self):
        if self.role is None:
            self.role = ColumnRole.ATTRIBUTE

    def to_dict(self) -> Dict[str, Any]:
        result = {
            "canonical_id": self.canonical_id,
            "name": self.name,
            "data_type": self.data_type,
            "description": self.description,
            "sample_values": self.sample_values[:5],
            "statistics": self.statistics,
            "business_terms": self.business_terms,
            "is_primary_key": self.is_primary_key,
            "is_foreign_key": self.is_foreign_key,
            "foreign_key_target": self.foreign_key_target,
            "role": self.role.value if isinstance(self.role, ColumnRole) else self.role,
        }
        if self.measure_agg:
            result["measure_agg"] = self.measure_agg
        if self.measure_expr:
            result["measure_expr"] = self.measure_expr
        if self.is_relevant:
            result["is_relevant"] = True
        return result


@dataclass
class TableRecommendation:
    """A table recommended for the query."""
    canonical_id: str
    name: str
    description: Optional[str]
    relevance_score: float
    relevance_reason: str
    columns: List[ColumnInfo]
    row_count: Optional[int] = None
    last_updated: Optional[datetime] = None
    quality_score: Optional[float] = None
    usage_frequency: int = 0
    recommended_filters: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    discovery_source: DiscoverySource = DiscoverySource.KEYWORD
    discovery_sources: List[DiscoverySource] = field(default_factory=list)
    concept_coverage: List[str] = field(default_factory=list)
    rerank_score: Optional[float] = None
    rerank_breakdown: Optional[Dict[str, float]] = None

    def to_dict(self) -> Dict[str, Any]:
        result = {
            "canonical_id": self.canonical_id,
            "name": self.name,
            "description": self.description,
            "relevance_score": self.relevance_score,
            "relevance_reason": self.relevance_reason,
            "columns": [c.to_dict() for c in self.columns],
            "row_count": self.row_count,
            "last_updated": self.last_updated.isoformat() if self.last_updated else None,
            "quality_score": self.quality_score,
            "usage_frequency": self.usage_frequency,
            "recommended_filters": self.recommended_filters,
            "warnings": self.warnings,
            "discovery_source": self.discovery_source.value if hasattr(self.discovery_source, 'value') else str(self.discovery_source),
        }
        if self.discovery_sources:
            result["discovery_sources"] = [
                ds.value if hasattr(ds, 'value') else str(ds)
                for ds in self.discovery_sources
            ]
        if self.concept_coverage:
            result["concept_coverage"] = self.concept_coverage
        if self.rerank_score is not None:
            result["rerank_score"] = self.rerank_score
        if self.rerank_breakdown:
            result["rerank_breakdown"] = self.rerank_breakdown
        return result


@dataclass
class JoinCondition:
    """A join condition between two tables."""
    left_column: str
    right_column: str
    left_column_name: str = ""
    right_column_name: str = ""
    join_type: str = "INNER"
    confidence: float = 1.0
    source: str = "foreign_key"  # "foreign_key", "naming_convention", "usage_pattern"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "left_column": self.left_column,
            "right_column": self.right_column,
            "left_column_name": self.left_column_name,
            "right_column_name": self.right_column_name,
            "join_type": self.join_type,
            "confidence": self.confidence,
            "source": self.source,
        }

    def to_sql(self) -> str:
        """Generate SQL join condition."""
        left = self.left_column_name or self.left_column.split(".")[-1]
        right = self.right_column_name or self.right_column.split(".")[-1]
        return f"{left} = {right}"


@dataclass
class JoinPath:
    """A complete join path between tables."""
    tables: List[str]
    table_names: List[str] = field(default_factory=list)
    conditions: List[JoinCondition] = field(default_factory=list)
    path_confidence: float = 1.0
    path_length: int = 0
    estimated_fanout: float = 1.0
    alternative_paths: List[Dict[str, Any]] = field(default_factory=list)
    recommended: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return {
            "tables": self.tables,
            "table_names": self.table_names,
            "conditions": [c.to_dict() for c in self.conditions],
            "path_confidence": self.path_confidence,
            "path_length": self.path_length,
            "estimated_fanout": self.estimated_fanout,
            "alternative_paths": self.alternative_paths,
            "recommended": self.recommended,
        }


@dataclass
class ExampleQuery:
    """An example SQL query for reference."""
    natural_language: str
    sql: str
    similarity_score: float
    tables_used: List[str]
    verified: bool = False
    success_rate: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "natural_language": self.natural_language,
            "sql": self.sql,
            "similarity_score": self.similarity_score,
            "tables_used": self.tables_used,
            "verified": self.verified,
            "success_rate": self.success_rate,
        }


@dataclass
class UserContext:
    """Context about the user asking the question."""
    user_id: Optional[str] = None
    role: Optional[str] = None
    department: Optional[str] = None
    region: Optional[str] = None
    permissions: List[str] = field(default_factory=list)
    query_history: List[str] = field(default_factory=list)
    preferred_tables: List[str] = field(default_factory=list)
    implicit_filters: Dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "user_id": self.user_id,
            "role": self.role,
            "department": self.department,
            "region": self.region,
            "permissions": self.permissions,
            "query_history": self.query_history[-10:],
            "preferred_tables": self.preferred_tables[:5],
            "implicit_filters": self.implicit_filters,
        }

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> Optional["UserContext"]:
        """Create UserContext from dictionary."""
        if not data:
            return None
        return cls(
            user_id=data.get("user_id"),
            role=data.get("role"),
            department=data.get("department"),
            region=data.get("region"),
            permissions=data.get("permissions", []),
            query_history=data.get("query_history", []),
            preferred_tables=data.get("preferred_tables", []),
            implicit_filters=data.get("implicit_filters", {}),
        )


@dataclass
class ContextPackage:
    """
    Complete context package for NL2SQL generation.

    This is the core output of the Context API - a comprehensive
    package of everything an LLM needs to generate accurate SQL.
    """
    question: str
    confidence: float
    confidence_level: ConfidenceLevel
    business_concepts: List[BusinessConcept]
    semantic_mappings: List[SemanticMapping]
    recommended_tables: List[TableRecommendation]
    join_paths: List[JoinPath]
    example_queries: List[ExampleQuery]
    prompt_context: str
    user_context: Optional[UserContext] = None
    intents: List[IntentType] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    alternatives: List[Dict[str, Any]] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    metric_definitions: List[MetricDefinition] = field(default_factory=list)
    saved_queries: List[SavedQueryInfo] = field(default_factory=list)
    sql_guidance: Dict[str, Any] = field(default_factory=dict)
    subgraph: Optional[Dict[str, Any]] = None  # {nodes: [...], edges: [...]}

    def to_dict(self) -> Dict[str, Any]:
        return {
            "question": self.question,
            "confidence": self.confidence,
            "confidence_level": self.confidence_level.value,
            "business_concepts": [c.to_dict() for c in self.business_concepts],
            "semantic_mappings": [m.to_dict() for m in self.semantic_mappings],
            "recommended_tables": [t.to_dict() for t in self.recommended_tables],
            "join_paths": [j.to_dict() for j in self.join_paths],
            "example_queries": [e.to_dict() for e in self.example_queries],
            "prompt_context": self.prompt_context,
            "user_context": self.user_context.to_dict() if self.user_context else None,
            "intents": [i.value for i in self.intents],
            "warnings": self.warnings,
            "alternatives": self.alternatives,
            "metadata": self.metadata,
            "metric_definitions": [m.to_dict() for m in self.metric_definitions],
            "saved_queries": [s.to_dict() for s in self.saved_queries],
            "sql_guidance": self.sql_guidance,
            "subgraph": self.subgraph,
        }

    def to_json(self) -> str:
        """Convert to JSON string."""
        import json
        return json.dumps(self.to_dict(), indent=2, default=str)


# =============================================================================
# Pydantic Request/Response Models for API
# =============================================================================

class ContextGenerateRequest(BaseModel):
    """Request to generate context for a question."""
    question: str = Field(
        ...,
        min_length=3,
        max_length=2000,
        description="Natural language question to generate context for"
    )
    user_context: Optional[Dict[str, Any]] = Field(
        default=None,
        description="User context (role, department, permissions)"
    )
    max_tables: int = Field(
        default=10,
        ge=1,
        le=50,
        description="Maximum tables to recommend"
    )
    max_examples: int = Field(
        default=5,
        ge=0,
        le=20,
        description="Maximum example queries to include"
    )
    include_sample_values: bool = Field(
        default=True,
        description="Include sample column values"
    )
    output_format: str = Field(
        default="standard",
        description="Output format: standard, google_ca, openai, anthropic"
    )
    enable_embeddings: bool = Field(
        default=True,
        description="Enable embedding-based semantic discovery"
    )
    extraction_strategy: Optional[str] = Field(
        default=None,
        pattern=r"^(regex|embedding|llm_hybrid)$",
        description="Concept extraction strategy. Default: service-level config (regex)."
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "question": "What are our top customers by revenue?",
                "user_context": {
                    "role": "Sales Analyst",
                    "department": "Sales"
                },
                "max_tables": 10,
                "output_format": "standard"
            }
        }
    )


class ContextGenerateResponse(BaseModel):
    """Response from context generation."""
    success: bool
    context: Optional[Dict[str, Any]] = None
    formatted_output: Optional[Dict[str, Any]] = None
    errors: List[str] = Field(default_factory=list)
    processing_time_ms: float

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "success": True,
                "context": {"question": "...", "confidence": 0.92},
                "processing_time_ms": 245.3
            }
        }
    )


class TermLookupRequest(BaseModel):
    """Request to look up a business term."""
    term: str = Field(..., min_length=1, description="Term to look up")
    include_related: bool = Field(default=True, description="Include related terms")
    include_mappings: bool = Field(default=True, description="Include data mappings")


class TermLookupResponse(BaseModel):
    """Response from term lookup."""
    term: str
    found: bool
    matches: List[Dict[str, Any]] = Field(default_factory=list)
    related_terms: List[Dict[str, Any]] = Field(default_factory=list)
    column_mappings: List[Dict[str, Any]] = Field(default_factory=list)


class SQLValidateRequest(BaseModel):
    """Request to validate generated SQL."""
    sql: str = Field(..., description="SQL query to validate")
    expected_tables: List[str] = Field(
        default_factory=list,
        description="Tables expected in the query"
    )
    question: Optional[str] = Field(
        default=None,
        description="Original question for semantic validation"
    )


class SQLValidateResponse(BaseModel):
    """Response from SQL validation."""
    valid: bool
    syntax_valid: bool
    tables_found: List[str] = Field(default_factory=list)
    tables_missing: List[str] = Field(default_factory=list)
    semantic_confidence: float = 0.0
    issues: List[str] = Field(default_factory=list)
    suggestions: List[str] = Field(default_factory=list)


class ExampleQueryResponse(BaseModel):
    """Response with example queries."""
    examples: List[Dict[str, Any]] = Field(default_factory=list)
    total: int = 0
    categories: Dict[str, int] = Field(default_factory=dict)
