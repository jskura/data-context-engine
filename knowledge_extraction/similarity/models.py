"""
Data models for the Entity Similarity Engine.

This module defines the data structures used for similarity comparison,
including entity data representations, similarity scores, and configuration.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional, Set


@dataclass
class ColumnSchema:
    """Schema information for a column."""
    name: str
    data_type: str
    nullable: bool = True
    position: int = 0
    is_primary_key: bool = False
    is_foreign_key: bool = False
    description: Optional[str] = None


@dataclass
class StatisticalProfile:
    """Statistical profile of an entity."""
    row_count: Optional[int] = None
    size_bytes: Optional[int] = None
    last_modified: Optional[datetime] = None
    null_percentage: Optional[Dict[str, float]] = None
    distinct_counts: Optional[Dict[str, int]] = None
    value_distributions: Optional[Dict[str, Dict]] = None


@dataclass
class EntityData:
    """
    Data needed for similarity comparison of an entity.

    Attributes:
        entity_id: Canonical ID of the entity
        name: Entity name (table/model name)
        entity_type: Type of entity (table, view, dbt_model, etc.)
        source_system: Source system (bigquery, dbt, etc.)
        column_names: Set of column names
        schema: List of column schemas
        stats: Statistical profile
        properties: Additional entity properties
    """
    entity_id: str
    name: str
    entity_type: str
    source_system: str
    column_names: Set[str] = field(default_factory=set)
    schema: List[ColumnSchema] = field(default_factory=list)
    stats: Optional[StatisticalProfile] = None
    properties: Dict[str, Any] = field(default_factory=dict)
    lineage_neighbors: Set[str] = field(default_factory=set)
    graph_neighbors: Set[str] = field(default_factory=set)
    tag_categories: Set[str] = field(default_factory=set)


@dataclass
class SimilarityWeights:
    """
    Weights for combining similarity components.

    Default weights prioritize column overlap (structural similarity)
    while also considering name matching and schema structure.
    """
    column_overlap: float = 0.25
    name_similarity: float = 0.10
    schema_structure: float = 0.15
    statistical: float = 0.10
    lineage_overlap: float = 0.15
    neighbor_similarity: float = 0.10
    tag_overlap: float = 0.15

    def __post_init__(self):
        total = (self.column_overlap + self.name_similarity +
                 self.schema_structure + self.statistical +
                 self.lineage_overlap + self.neighbor_similarity +
                 self.tag_overlap)
        if abs(total - 1.0) > 0.01:
            raise ValueError(f"Weights must sum to 1.0, got {total}")

    def to_dict(self) -> Dict[str, float]:
        """Convert weights to dictionary."""
        return {
            "column_overlap": self.column_overlap,
            "name_similarity": self.name_similarity,
            "schema_structure": self.schema_structure,
            "statistical": self.statistical,
            "lineage_overlap": self.lineage_overlap,
            "neighbor_similarity": self.neighbor_similarity,
            "tag_overlap": self.tag_overlap,
        }


@dataclass
class SimilarityScore:
    """
    Represents a similarity score between two entities.

    Contains the overall composite score and breakdown by component.
    """
    entity_a_id: str
    entity_b_id: str
    overall_score: float
    column_overlap: float
    name_similarity: float
    schema_structure: float
    statistical: float
    lineage_overlap: float = 0.0
    neighbor_similarity: float = 0.0
    tag_overlap: float = 0.0
    matching_columns: List[str] = field(default_factory=list)
    calculated_at: datetime = field(default_factory=datetime.utcnow)

    def to_relationship_properties(self) -> Dict[str, Any]:
        """Convert to relationship properties for Neo4j storage."""
        return {
            "confidence": self.overall_score,
            "column_overlap_score": self.column_overlap,
            "name_similarity_score": self.name_similarity,
            "structure_score": self.schema_structure,
            "statistical_score": self.statistical,
            "lineage_overlap_score": self.lineage_overlap,
            "neighbor_similarity_score": self.neighbor_similarity,
            "tag_overlap_score": self.tag_overlap,
            "matching_columns": self.matching_columns,
        }

    @property
    def components(self) -> Dict[str, float]:
        """Get component scores as dictionary."""
        return {
            "column_overlap": self.column_overlap,
            "name_similarity": self.name_similarity,
            "schema_structure": self.schema_structure,
            "statistical": self.statistical,
            "lineage_overlap": self.lineage_overlap,
            "neighbor_similarity": self.neighbor_similarity,
            "tag_overlap": self.tag_overlap,
        }


@dataclass
class SimilarityResult:
    """
    Complete similarity result with metadata.
    """
    overall_score: float
    components: Dict[str, float]
    weights: SimilarityWeights
    matching_columns: List[str] = field(default_factory=list)


@dataclass
class ColumnOverlapConfig:
    """Configuration for column overlap similarity."""

    ignore_columns: Set[str] = field(default_factory=lambda: {
        "_metadata", "_ingested_at", "_loaded_at", "_row_id",
        "created_at", "updated_at", "etl_timestamp",
        "load_timestamp", "dw_insert_timestamp", "dw_update_timestamp",
    })

    strip_suffixes: List[str] = field(default_factory=lambda: [
        "_id", "_at", "_ts", "_date", "_timestamp"
    ])

    min_columns: int = 3
    use_weighted: bool = False


@dataclass
class CacheConfig:
    """Configuration for similarity caching."""

    entity_cache_ttl_seconds: int = 3600  # 1 hour
    entity_cache_max_size: int = 10000

    score_cache_ttl_seconds: int = 86400  # 24 hours
    score_cache_max_size: int = 50000

    similar_cache_ttl_seconds: int = 3600  # 1 hour
    similar_cache_max_size: int = 5000

    entity_prefix: str = "sim:entity:"
    score_prefix: str = "sim:score:"
    similar_prefix: str = "sim:similar:"


class EntityNotFoundError(Exception):
    """Raised when an entity is not found in the graph."""

    def __init__(self, entity_id: str):
        self.entity_id = entity_id
        super().__init__(f"Entity not found: {entity_id}")


class SimilarityCalculationError(Exception):
    """Raised when similarity calculation fails."""

    def __init__(self, message: str, entity_a_id: str = None, entity_b_id: str = None):
        self.entity_a_id = entity_a_id
        self.entity_b_id = entity_b_id
        super().__init__(message)
