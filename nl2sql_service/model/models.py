"""
Model Chat Models - Data structures for Talk to My Data Model (Phase 19)

Defines messages, intents, and graph results for metadata exploration.

Design Principles (from Requirements Interview):
- Graph is truth: All information comes from the knowledge graph
- Visual by default: AUTO render graph visualizations
- Full transparency: Always cite sources, show confidence
- Concise bullets: Minimal prose, structured lists
- Always cite: Every fact links back to source (dbt), (glossary), etc.
"""

import uuid
from datetime import datetime
from enum import Enum
from typing import Optional, List, Dict, Any, Union
from pydantic import BaseModel, Field


# =============================================================================
# Enums
# =============================================================================

class ModelMessageRole(str, Enum):
    """Who sent the message."""
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


class ModelMessageType(str, Enum):
    """Type of message content for model exploration."""
    TEXT = "text"                          # Plain text response
    GRAPH_RESULT = "graph_result"          # Graph traversal + visualization
    CLARIFICATION = "clarification"        # Asking for clarification
    ERROR = "error"                        # Error message (honest failure)
    COMPARISON = "comparison"              # Side-by-side comparison
    STATS = "stats"                        # Graph statistics
    LINEAGE = "lineage"                    # Lineage visualization
    NOT_FOUND = "not_found"                # Entity not found


class ModelIntent(str, Enum):
    """Parsed intent from user question."""
    SCHEMA_DISCOVERY = "schema_discovery"      # "What tables have X?"
    LINEAGE_QUERY = "lineage_query"            # "How does X get populated?"
    RELATIONSHIP_QUERY = "relationship_query"  # "What joins to X?"
    COMPARISON = "comparison"                  # "Difference between X and Y"
    PATH_FINDING = "path_finding"              # "How do X and Y connect?"
    IMPACT_ANALYSIS = "impact_analysis"        # "What breaks if I change X?"
    DEFINITION_LOOKUP = "definition_lookup"    # "What does X mean?"
    GRAPH_STATS = "graph_stats"                # "How many tables?"
    NEGATION = "negation"                      # "What doesn't have X?"
    COLUMN_CONTEXT = "column_context"          # "Tell me about column X"
    OWNER_LOOKUP = "owner_lookup"              # "Who owns X?"
    UNKNOWN = "unknown"                        # Could not determine intent


class ModelStreamChunkType(str, Enum):
    """Type of streaming chunk for model exploration."""
    THINKING = "thinking"              # "Searching for tables..."
    PARTIAL_RESULTS = "partial"        # Partial results found
    GRAPH_UPDATE = "graph_update"      # Graph visualization update
    TRAVERSING = "traversing"          # "Traversing lineage..."
    DONE = "done"                      # Stream complete
    ERROR = "error"                    # Error during processing


class EntityType(str, Enum):
    """Types of entities in the knowledge graph."""
    TABLE = "table"
    COLUMN = "column"
    DATABASE = "database"
    DATASET = "dataset"
    MODEL = "model"
    GLOSSARY_TERM = "glossary_term"
    TAG = "tag"
    OWNER = "owner"
    UNKNOWN = "unknown"


class RelationshipType(str, Enum):
    """Types of relationships in the knowledge graph."""
    # Lineage
    DERIVED_FROM = "DERIVED_FROM"
    TRANSFORMS_TO = "TRANSFORMS_TO"
    EXACT_COPY = "EXACT_COPY"
    AGGREGATED_FROM = "AGGREGATED_FROM"
    FILTERED_FROM = "FILTERED_FROM"
    JOINED_FROM = "JOINED_FROM"

    # Structure
    CONTAINS = "CONTAINS"
    BELONGS_TO = "BELONGS_TO"
    HAS_COLUMN = "HAS_COLUMN"

    # Semantic
    SAME_AS = "SAME_AS"
    SIMILAR_TO = "SIMILAR_TO"
    IMPLEMENTS = "IMPLEMENTS"

    # Usage
    USED_WITH = "USED_WITH"
    JOINS_TO = "JOINS_TO"
    REFERENCES = "REFERENCES"

    # Business
    OWNED_BY = "OWNED_BY"
    TAGGED_WITH = "TAGGED_WITH"
    DEFINED_BY = "DEFINED_BY"


# =============================================================================
# Graph Visualization Models
# =============================================================================

class GraphNode(BaseModel):
    """A node in the graph visualization."""
    id: str
    label: str
    type: EntityType
    properties: Dict[str, Any] = Field(default_factory=dict)

    # Visualization hints
    color: Optional[str] = None
    size: Optional[int] = None
    icon: Optional[str] = None

    # Source citation
    source: Optional[str] = Field(None, description="Source system (dbt, glossary, etc.)")
    confidence: float = Field(1.0, ge=0, le=1)

    # Freshness
    last_extracted: Optional[datetime] = None


class GraphEdge(BaseModel):
    """An edge in the graph visualization."""
    id: str = Field(default_factory=lambda: f"edge_{uuid.uuid4().hex[:8]}")
    source: str = Field(..., description="Source node ID")
    target: str = Field(..., description="Target node ID")
    type: str = Field(..., description="Relationship type")
    label: Optional[str] = None

    # Relationship metadata
    properties: Dict[str, Any] = Field(default_factory=dict)
    confidence: float = Field(1.0, ge=0, le=1)

    # Visualization hints
    color: Optional[str] = None
    style: Optional[str] = Field(None, description="solid, dashed, dotted")
    width: Optional[int] = None


class GraphVisualization(BaseModel):
    """Complete graph visualization data for vis.js."""
    nodes: List[GraphNode] = Field(default_factory=list)
    edges: List[GraphEdge] = Field(default_factory=list)

    # Layout hints
    layout: str = Field("force-directed", description="Layout algorithm")
    center_node: Optional[str] = Field(None, description="Node to center on")

    # Metadata
    node_count: int = 0
    edge_count: int = 0
    truncated: bool = Field(False, description="True if >30 nodes and simplified")
    full_count: Optional[int] = Field(None, description="Full count if truncated")

    def model_post_init(self, __context) -> None:
        """Update counts after initialization."""
        self.node_count = len(self.nodes)
        self.edge_count = len(self.edges)


# =============================================================================
# Entity & Lineage Models
# =============================================================================

class EntityReference(BaseModel):
    """Reference to an entity extracted from a question."""
    name: str
    type: EntityType = EntityType.UNKNOWN
    confidence: float = Field(1.0, ge=0, le=1)

    # Resolution
    resolved_id: Optional[str] = Field(None, description="Graph node ID if resolved")
    alternatives: List[str] = Field(default_factory=list, description="Alternative matches")


class LineageStep(BaseModel):
    """A single step in a lineage path."""
    entity_id: str
    entity_name: str
    entity_type: EntityType

    # Transformation info
    relationship_type: Optional[str] = None
    transformation_logic: Optional[str] = Field(
        None,
        description="SQL/transformation that created this step"
    )

    # Source citation
    source: str = Field(..., description="Source system (dbt, BigQuery, etc.)")


class LineageResult(BaseModel):
    """Complete lineage trace result."""
    target_entity: str
    direction: str = Field(..., description="upstream, downstream, or both")

    # Paths
    steps: List[LineageStep] = Field(default_factory=list)
    total_depth: int = 0

    # Cycle detection
    has_cycle: bool = False
    cycle_entities: List[str] = Field(default_factory=list)

    # Visualization
    visualization: Optional[GraphVisualization] = None


class CategorizedPath(BaseModel):
    """A path between entities with categorization."""
    path_type: str = Field(..., description="direct_fk, through_fact, through_lineage")
    confidence: float = Field(..., ge=0, le=1)

    steps: List[str] = Field(default_factory=list, description="Node IDs in order")
    relationships: List[str] = Field(default_factory=list, description="Relationship types")

    # Recommendation
    recommended: bool = False
    reason: Optional[str] = None


# =============================================================================
# Result Models
# =============================================================================

class Citation(BaseModel):
    """Source citation for a fact."""
    text: str
    source: str = Field(..., description="dbt, glossary, BigQuery, etc.")
    entity_id: Optional[str] = None
    url: Optional[str] = None


class EntityDetails(BaseModel):
    """Full details about an entity."""
    id: str
    name: str
    type: EntityType

    # Description
    description: Optional[str] = None

    # For tables
    database: Optional[str] = None
    dataset: Optional[str] = None
    columns: Optional[List[Dict[str, Any]]] = None
    row_count: Optional[int] = None

    # For columns
    parent_table: Optional[str] = None
    data_type: Optional[str] = None
    sample_values: Optional[List[str]] = None

    # Ownership & governance
    owner: Optional[str] = None
    tags: List[str] = Field(default_factory=list)

    # Quality
    confidence: float = Field(1.0, ge=0, le=1)
    last_extracted: Optional[datetime] = None

    # Citations
    citations: List[Citation] = Field(default_factory=list)


class ComparisonResult(BaseModel):
    """Result of comparing two entities."""
    entity_a: EntityDetails
    entity_b: EntityDetails

    # Differences
    differences: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="List of {aspect, a_value, b_value} dicts"
    )
    similarities: List[str] = Field(default_factory=list)

    # Narrative
    summary: str

    # Visualization
    visualization: Optional[GraphVisualization] = None


class GraphStatsResult(BaseModel):
    """Graph statistics result."""
    total_tables: int = 0
    total_columns: int = 0
    total_relationships: int = 0

    avg_edges_per_node: float = 0.0

    most_connected: List[Dict[str, Any]] = Field(default_factory=list)
    orphan_nodes: int = 0

    # Coverage
    with_descriptions: float = 0.0
    with_owners: float = 0.0
    with_tags: float = 0.0

    # Source breakdown (source_system -> count)
    source_breakdown: Dict[str, int] = Field(default_factory=dict)

    # Freshness
    oldest_extraction: Optional[datetime] = None
    newest_extraction: Optional[datetime] = None


class GraphResult(BaseModel):
    """
    Result of a graph exploration query.

    Embedded in ModelMessage for graph results.
    """
    intent: ModelIntent

    # Entities found
    entities: List[EntityDetails] = Field(default_factory=list)
    entity_count: int = 0

    # Pagination
    has_more: bool = False
    next_offset: Optional[int] = None
    total_count: Optional[int] = None

    # Visualization (AUTO for all graphs)
    visualization: GraphVisualization = Field(default_factory=GraphVisualization)

    # Lineage (if applicable)
    lineage: Optional[LineageResult] = None

    # Paths (if applicable)
    paths: Optional[List[CategorizedPath]] = None

    # Comparison (if applicable)
    comparison: Optional[ComparisonResult] = None

    # Stats (if applicable)
    stats: Optional[GraphStatsResult] = None

    # Freshness warning
    freshness_warning: Optional[str] = None

    # Clarification (if disambiguation needed)
    clarification: Optional["ModelClarification"] = None
    needs_clarification: bool = False

    # Popular questions about these entities
    popular_questions: List[str] = Field(default_factory=list)

    # Citations
    citations: List[Citation] = Field(default_factory=list)


# =============================================================================
# Clarification Models (reused pattern from chat)
# =============================================================================

class ModelClarificationOption(BaseModel):
    """An option for clarification."""
    id: str
    label: str
    description: Optional[str] = None
    entity_type: Optional[EntityType] = None


class ModelClarification(BaseModel):
    """Clarification request from assistant."""
    question: str = Field(..., description="Question to ask user")
    options: List[ModelClarificationOption] = Field(default_factory=list)
    reason: str = Field(..., description="Why we need clarification (transparency)")

    # What we'd do without clarification
    default_choice: Optional[str] = None
    default_reason: Optional[str] = None


# =============================================================================
# Message Models
# =============================================================================

class ModelMessage(BaseModel):
    """
    A single message in the model exploration conversation.

    Messages are immutable once created.
    """
    id: str = Field(default_factory=lambda: f"mmsg_{uuid.uuid4().hex[:12]}")
    role: ModelMessageRole
    type: ModelMessageType = ModelMessageType.TEXT
    content: str = Field(..., description="Primary text content (concise bullets)")

    # Technical details (expandable)
    technical_details: Optional[str] = Field(
        None,
        description="Expandable technical explanation"
    )

    # Optional structured content based on type
    graph_result: Optional[GraphResult] = None
    clarification: Optional[ModelClarification] = None

    # Follow-up suggestions (always 2-3)
    suggestions: List[str] = Field(default_factory=list)

    # Related insights (at end of response)
    related_insights: List[str] = Field(default_factory=list)

    # Metadata
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    processing_time_ms: Optional[int] = None

    # For user messages - clarification response
    clarification_response: Optional[str] = None

    class Config:
        json_schema_extra = {
            "example": {
                "id": "mmsg_abc123",
                "role": "assistant",
                "type": "graph_result",
                "content": "Found 12 tables with customer-related data:\n\n"
                          "Core tables:\n"
                          "- dim_customers - Primary customer dimension (dbt)\n"
                          "- fct_customer_orders - Customer order facts (dbt)",
                "suggestions": [
                    "Show lineage for dim_customers",
                    "What joins to dim_customers?",
                    "Who owns the customer data?"
                ]
            }
        }


# =============================================================================
# Request/Response Models
# =============================================================================

class ModelChatRequest(BaseModel):
    """Request to ask about the data model."""
    conversation_id: Optional[str] = Field(
        None,
        description="Existing conversation ID, or None for new"
    )
    message: str = Field(..., min_length=1, description="User's question")

    # Optional context
    user_id: Optional[str] = None
    user_role: Optional[str] = Field(
        None,
        description="User's role for response adaptation"
    )

    # Clarification response
    clarification_response: Optional[str] = Field(
        None,
        description="Selected option ID if responding to clarification"
    )

    # Detail level preference
    detail_level: str = Field(
        "summary",
        description="summary or full"
    )

    class Config:
        json_schema_extra = {
            "example": {
                "message": "What tables contain customer data?",
                "user_role": "data_engineer"
            }
        }


class ModelChatResponse(BaseModel):
    """Response from model chat endpoint."""
    conversation_id: str
    message: ModelMessage

    # State
    can_query_data: bool = Field(
        False,
        description="True if user might want to query actual data (Phase 17 handoff)"
    )
    phase17_context: Optional[Dict[str, Any]] = Field(
        None,
        description="Context to pass to Phase 17 if user wants to query data"
    )

    class Config:
        json_schema_extra = {
            "example": {
                "conversation_id": "conv_abc123",
                "message": {"id": "mmsg_xyz", "role": "assistant", "content": "..."},
                "can_query_data": True,
                "phase17_context": {
                    "relevant_tables": ["dim_customers"],
                    "suggested_question": "Show me top customers by revenue"
                }
            }
        }


# =============================================================================
# Streaming Models
# =============================================================================

class ModelStreamChunk(BaseModel):
    """
    A chunk of streamed response for model exploration.

    Sent via WebSocket or SSE for real-time updates.
    """
    type: ModelStreamChunkType
    content: str = ""

    # Partial graph updates
    nodes_found: Optional[int] = None
    edges_found: Optional[int] = None
    partial_graph: Optional[GraphVisualization] = None

    # Progress
    progress: Optional[float] = Field(None, ge=0, le=1)

    # Final message ID when done
    message_id: Optional[str] = None

    class Config:
        json_schema_extra = {
            "examples": [
                {"type": "thinking", "content": "Searching for customer tables..."},
                {"type": "traversing", "content": "Tracing lineage upstream...", "progress": 0.5},
                {"type": "partial", "nodes_found": 5, "content": "Found 5 tables..."},
                {"type": "graph_update", "partial_graph": {"nodes": [], "edges": []}},
                {"type": "done", "message_id": "mmsg_abc123"}
            ]
        }


# =============================================================================
# Parsed Intent Model
# =============================================================================

class ParsedIntent(BaseModel):
    """Result of parsing a user question."""
    intent: ModelIntent
    confidence: float = Field(..., ge=0, le=1)

    # Extracted entities
    entities: List[EntityReference] = Field(default_factory=list)

    # For comparison
    compare_entity_a: Optional[str] = None
    compare_entity_b: Optional[str] = None

    # For negation
    is_negation: bool = False
    negation_target: Optional[str] = None

    # For lineage
    lineage_direction: Optional[str] = Field(
        None,
        description="upstream, downstream, or both"
    )

    # Raw question preserved
    original_question: str

    # Alternative interpretations (best guess + alternatives)
    alternatives: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Other possible interpretations"
    )
