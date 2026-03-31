"""NL2Metadata evaluation models."""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class NL2MetadataCategory(str, Enum):
    """Categories of NL2Metadata test cases (maps to ModelIntent)."""

    SCHEMA_DISCOVERY = "schema_discovery"
    LINEAGE_QUERY = "lineage_query"
    RELATIONSHIP_QUERY = "relationship_query"
    COMPARISON = "comparison"
    PATH_FINDING = "path_finding"
    IMPACT_ANALYSIS = "impact_analysis"
    DEFINITION_LOOKUP = "definition_lookup"
    GRAPH_STATS = "graph_stats"
    NEGATION = "negation"
    COLUMN_CONTEXT = "column_context"
    OWNER_LOOKUP = "owner_lookup"


class NL2MetadataQuestion(BaseModel):
    """A single NL2Metadata test case."""

    id: str = Field(description="Unique test case ID, e.g., 'NLM-01'")
    text: str = Field(description="Natural language question text")
    category: NL2MetadataCategory
    difficulty: str = Field(default="medium", description="easy, medium, hard")

    # Expected intent and response type
    expected_intent: str = Field(
        description="Expected ModelIntent value (e.g., 'schema_discovery')"
    )
    expected_response_type: str = Field(
        default="graph_result",
        description="Expected ModelMessageType (graph_result, comparison, stats, etc.)",
    )

    # Expected entities
    expected_entity_names: list[str] = Field(
        default_factory=list,
        description="Entity names that MUST appear in results",
    )
    acceptable_entity_names: list[str] = Field(
        default_factory=list,
        description="Entity names that MAY appear (count toward precision, not recall)",
    )
    unexpected_entity_names: list[str] = Field(
        default_factory=list,
        description="Entity names that should NOT appear",
    )
    expected_min_entities: int = Field(
        default=0,
        description="Minimum number of entities expected in response",
    )

    # Category-specific expectations
    expected_has_definition: bool = Field(
        default=False,
        description="Whether the response should contain a definition",
    )
    expected_definition_contains: list[str] = Field(
        default_factory=list,
        description="Words/phrases that should appear in the definition (case-insensitive)",
    )
    expected_has_lineage: bool = Field(
        default=False,
        description="Whether the response should include lineage data",
    )
    expected_has_path: bool = Field(
        default=False,
        description="Whether the response should include a path between entities",
    )
    expected_has_stats: bool = Field(
        default=False,
        description="Whether the response should include graph statistics",
    )

    # Quality thresholds
    expected_confidence_min: float = Field(default=0.4)
    expected_confidence_max: float = Field(default=1.0)
    latency_sla_ms: int = Field(default=15000)

    # Metadata
    tags: list[str] = Field(default_factory=list)


class NL2MetadataResult(BaseModel):
    """Result of executing a single NL2Metadata test case."""

    question_id: str
    description: str = Field(description="Question text")
    category: NL2MetadataCategory

    # Response data
    entity_names_found: list[str] = Field(default_factory=list)
    entity_ids_found: list[str] = Field(default_factory=list)
    intent_detected: Optional[str] = Field(
        default=None,
        description="Intent parsed by Model Chat service",
    )
    response_type: Optional[str] = Field(
        default=None,
        description="Message type returned (graph_result, comparison, stats, etc.)",
    )
    has_citations: bool = Field(default=False)
    has_visualization: bool = Field(default=False)
    has_lineage: bool = Field(default=False)
    has_path: bool = Field(default=False)
    has_stats: bool = Field(default=False)
    has_definition: bool = Field(default=False)
    response_content: Optional[str] = Field(
        default=None,
        description="Text content of the response message",
    )
    confidence: float = Field(default=0.0)

    # Evaluation scores (filled by evaluator)
    entity_recall: Optional[float] = Field(default=None)
    entity_precision: Optional[float] = Field(default=None)
    intent_correct: Optional[bool] = Field(default=None)
    response_type_correct: Optional[bool] = Field(default=None)
    confidence_calibrated: Optional[bool] = Field(default=None)
    latency_within_sla: Optional[bool] = Field(default=None)
    composite_score: Optional[float] = Field(default=None)

    # Timing
    latency_ms: int = Field(default=0)

    # Status
    status: str = Field(
        default="PENDING",
        description="SUCCESS, NOT_FOUND, ERROR, PENDING",
    )
    error_message: Optional[str] = Field(default=None)
