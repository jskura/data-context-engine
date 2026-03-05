"""
Pydantic models for the Metadata Wizard.

Defines all request, response, and internal models for description
generation, draft management, publishing, and coverage tracking.
"""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class GenerationStrategy(str, Enum):
    """Controls how much context is gathered for description generation."""
    NAIVE = "naive"                    # Schema only
    GRAPH_ENRICHED = "graph_enriched"  # Full graph context (default)
    INCREMENTAL = "incremental"        # Documented columns first, then undocumented


class DraftStatus(str, Enum):
    """Lifecycle status of a draft description."""
    PENDING = "pending"       # Generated, awaiting review
    ACCEPTED = "accepted"     # Approved by reviewer as-is
    EDITED = "edited"         # Modified by reviewer and approved
    REJECTED = "rejected"     # Discarded
    PUBLISHED = "published"   # Written back to source system


class PublishTarget(str, Enum):
    """Where to write approved descriptions."""
    BIGQUERY = "bigquery"
    DATAPLEX = "dataplex"
    BOTH = "both"


class JobStatus(str, Enum):
    """Status of an async generation job."""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


# --- Request models ---

class GenerationRequest(BaseModel):
    """Request to generate draft descriptions for a table and its columns."""
    entity_id: str = Field(..., description="Entity ID of the table (e.g., bigquery:proj.ds.table)")
    strategy: GenerationStrategy = Field(
        default=GenerationStrategy.GRAPH_ENRICHED,
        description="Context assembly strategy"
    )
    context_depth: int = Field(default=2, ge=1, le=3, description="Traversal hops (1=direct, 2=neighbors, 3=deep)")
    model: Optional[str] = Field(default=None, description="LLM model override (default: gemini-2.5-flash)")
    instructions: Optional[str] = Field(default=None, max_length=2000, description="Custom generation instructions")
    include_columns: bool = Field(default=True, description="Also generate column descriptions")
    include_documented: bool = Field(default=False, description="Include entities that already have descriptions")


class EditRequest(BaseModel):
    """Request to edit a draft description."""
    description: str = Field(..., min_length=1, max_length=10000, description="Edited description text")
    notes: Optional[str] = Field(default=None, max_length=2000, description="Reviewer notes")


class RegenerateRequest(BaseModel):
    """Request to regenerate a draft with additional instructions."""
    instructions: str = Field(..., min_length=1, max_length=2000, description="Feedback for regeneration")
    model: Optional[str] = Field(default=None, description="LLM model override")


class RejectRequest(BaseModel):
    """Request to reject a draft."""
    reason: Optional[str] = Field(default=None, max_length=2000, description="Rejection reason")


class PublishRequest(BaseModel):
    """Request to publish accepted drafts to source systems."""
    entity_ids: List[str] = Field(..., min_length=1, description="Entity IDs to publish")
    targets: PublishTarget = Field(default=PublishTarget.BOTH, description="Publish targets")
    dry_run: bool = Field(default=False, description="Preview changes without writing")


# --- Response / internal models ---

class DraftVersion(BaseModel):
    """A single version of a draft description (stored as a Neo4j node)."""
    version_id: str                    # UUID
    entity_id: str                     # Parent entity's entity_id
    entity_type: str                   # table, column, dbt_model, dbt_source
    entity_name: str                   # Human-readable entity name
    version_number: int                # 1-based version counter
    current_description: Optional[str]  # Entity's existing description at generation time
    draft_description: str             # The generated text
    status: DraftStatus
    strategy: GenerationStrategy
    model_used: str
    instructions: Optional[str]        # Custom instructions used for this generation
    generated_at: datetime
    reviewed_at: Optional[datetime] = None
    reviewer_notes: Optional[str] = None
    confidence: float                  # Generation confidence (0-1)
    context_snapshot: Dict[str, Any]   # Full context used for generation (serialized)
    is_current: bool = True            # Whether this is the active version

    model_config = {"from_attributes": True}


class DraftSummary(BaseModel):
    """Lightweight draft info for list views (no context_snapshot)."""
    version_id: str
    entity_id: str
    entity_type: str
    entity_name: str
    version_number: int
    current_description: Optional[str]
    draft_description: str
    status: DraftStatus
    strategy: GenerationStrategy
    model_used: str
    generated_at: datetime
    confidence: float
    is_current: bool


class GenerationResult(BaseModel):
    """Result of a generation job."""
    table_draft: Optional[DraftSummary] = None
    column_drafts: List[DraftSummary] = Field(default_factory=list)
    skipped_count: int = 0             # Entities skipped (already documented)
    context_stats: Dict[str, int] = Field(default_factory=dict)
    generation_time_ms: int = 0


class WizardJob(BaseModel):
    """Async generation job status."""
    job_id: str
    entity_id: str
    status: JobStatus
    created_at: datetime
    completed_at: Optional[datetime] = None
    result: Optional[GenerationResult] = None
    error: Optional[str] = None
    progress: Dict[str, Any] = Field(default_factory=dict)  # { "total": 20, "completed": 5 }


class PublishResult(BaseModel):
    """Result of publishing drafts."""
    published: List[str]               # Entity IDs successfully published
    failed: List[Dict[str, str]]       # [{ entity_id, error }]
    dry_run: bool
    targets_used: List[str]


class WizardStats(BaseModel):
    """Coverage and generation statistics."""
    total_entities: int
    documented: int
    undocumented: int
    drafts_pending: int
    drafts_accepted: int
    drafts_published: int
    drafts_rejected: int
    coverage_pct: float
    acceptance_rate: float             # accepted / (accepted + edited + rejected)
    avg_confidence: float
    by_type: Dict[str, Dict[str, int]]  # { "table": { "total": 45, "documented": 12 }, ... }


class DatasetCoverage(BaseModel):
    """Documentation coverage for a specific dataset."""
    dataset_id: str
    tables: List[Dict[str, Any]]       # [{ entity_id, name, has_description, draft_status }]
    table_coverage_pct: float
    column_coverage_pct: float
    total_tables: int
    total_columns: int
    documented_tables: int
    documented_columns: int


# --- Batch generation models ---

class BatchGenerationRequest(BaseModel):
    """Request to generate draft descriptions for multiple tables at once."""
    entity_ids: List[str] = Field(..., min_length=1, description="Entity IDs to generate descriptions for")
    strategy: GenerationStrategy = Field(
        default=GenerationStrategy.GRAPH_ENRICHED,
        description="Context assembly strategy"
    )
    context_depth: int = Field(default=2, ge=1, le=3, description="Traversal hops")
    model: Optional[str] = Field(default=None, description="LLM model override")
    instructions: Optional[str] = Field(default=None, max_length=2000, description="Custom generation instructions")
    include_columns: bool = Field(default=True, description="Also generate column descriptions")
    include_documented: bool = Field(default=False, description="Include entities that already have descriptions")


class BatchGenerationResult(BaseModel):
    """Result of a batch generation job."""
    completed: List[GenerationResult] = Field(default_factory=list)
    failed: List[Dict[str, str]] = Field(default_factory=list)  # [{entity_id, error}]
    total: int = 0
    succeeded: int = 0
    generation_time_ms: int = 0


# --- Phase 22.6: Wizard ↔ Graph Integration models ---


class EntityGenerationStatus(str, Enum):
    """Fine-grained status for individual entities within a job."""
    QUEUED = "queued"
    ASSEMBLING = "assembling"
    GENERATING = "generating"
    COMPLETED = "completed"
    FAILED = "failed"


class BatchProgress(BaseModel):
    """Progress tracking for batch generation jobs."""
    total: int
    completed: int
    failed: int
    current_entity_id: Optional[str] = None
    queued_entity_ids: List[str] = Field(default_factory=list)


class ActiveJob(BaseModel):
    """A running or recently completed job in the activity feed."""
    job_id: str
    entity_id: str
    status: JobStatus
    progress: Optional[BatchProgress] = None
    started_at: str
    context_entity_ids: List[str] = Field(default_factory=list)


class WizardActivity(BaseModel):
    """Full activity snapshot for the polling endpoint."""
    active_jobs: List[ActiveJob]
    entity_statuses: Dict[str, EntityGenerationStatus]


class ContextEntity(BaseModel):
    """An entity that contributed to context assembly."""
    entity_id: str
    entity_type: str
    name: str
    contribution: str


class ConfidenceBreakdownModel(BaseModel):
    """Breakdown of confidence score by source category."""
    base: float = 0.5
    lineage: bool = False
    glossary: bool = False
    dbt_docs: bool = False
    usage: bool = False
    quality: bool = False


class ContextBreakdown(BaseModel):
    """Structured decomposition of context_snapshot by category."""
    entity_id: str
    entity_name: str
    strategy: GenerationStrategy
    confidence: float
    confidence_breakdown: ConfidenceBreakdownModel
    categories: Dict[str, Any]
    all_entity_ids: List[str]


class DraftStatusMap(BaseModel):
    """Lightweight map of all entity draft statuses."""
    statuses: Dict[str, DraftStatus]
    total: int
