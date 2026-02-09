"""
Request and response models for the Similarity API.

This module defines Pydantic models for similarity-related API endpoints.
"""

from pydantic import BaseModel, Field, ConfigDict
from typing import List, Dict, Optional, Tuple

from .responses import EntityResponse


class SimilarEntityResult(BaseModel):
    """A single similar entity result."""
    entity: EntityResponse = Field(
        description="The similar entity"
    )
    similarity_score: float = Field(
        ge=0.0, le=1.0,
        description="Overall similarity score (0.0 = not similar, 1.0 = identical)"
    )
    components: Optional[Dict[str, float]] = Field(
        default=None,
        description="Component score breakdown (column_overlap, name_similarity, schema_structure, statistical)"
    )
    matching_columns: Optional[List[str]] = Field(
        default=None,
        description="Columns that match between entities"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "entity": {
                    "canonical_id": "bigquery:my-project.raw.customers",
                    "entity_type": "table",
                    "name": "customers",
                    "source_system": "bigquery",
                    "extracted_at": "2026-01-10T10:00:00Z",
                    "properties": {"row_count": 1500000}
                },
                "similarity_score": 0.85,
                "components": {
                    "column_overlap": 0.90,
                    "name_similarity": 0.65,
                    "schema_structure": 0.88,
                    "statistical": 0.80
                },
                "matching_columns": ["user_id", "email", "name", "created_at", "status"]
            }
        }
    )


class SimilarEntitiesResponse(BaseModel):
    """Response for similar entities query."""
    source_entity_id: str = Field(
        description="The entity for which similar entities were found"
    )
    similar_entities: List[SimilarEntityResult] = Field(
        description="List of similar entities, ordered by similarity score (descending)"
    )
    total_found: int = Field(
        description="Total number of similar entities found (before limit)"
    )
    algorithm: str = Field(
        description="Algorithm used for similarity calculation"
    )
    min_score_threshold: float = Field(
        description="Minimum score threshold applied"
    )
    took_ms: int = Field(
        description="Query execution time in milliseconds"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "source_entity_id": "bigquery:my-project.analytics.users",
                "similar_entities": [
                    {
                        "entity": {
                            "canonical_id": "bigquery:my-project.raw.customers",
                            "entity_type": "table",
                            "name": "customers",
                            "source_system": "bigquery",
                            "extracted_at": "2026-01-10T10:00:00Z",
                            "properties": {}
                        },
                        "similarity_score": 0.85,
                        "components": {
                            "column_overlap": 0.90,
                            "name_similarity": 0.65,
                            "schema_structure": 0.88,
                            "statistical": 0.80
                        },
                        "matching_columns": ["user_id", "email", "name"]
                    }
                ],
                "total_found": 5,
                "algorithm": "composite",
                "min_score_threshold": 0.5,
                "took_ms": 145
            }
        }
    )


class ColumnComparison(BaseModel):
    """Detailed column comparison between two entities."""
    common_columns: List[str] = Field(
        description="Columns present in both entities"
    )
    only_in_a: List[str] = Field(
        description="Columns only in first entity"
    )
    only_in_b: List[str] = Field(
        description="Columns only in second entity"
    )
    type_mismatches: List[Dict[str, str]] = Field(
        default_factory=list,
        description="Columns with type mismatches"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "common_columns": ["user_id", "email", "name", "created_at"],
                "only_in_a": ["last_login", "preferences"],
                "only_in_b": ["customer_segment", "acquisition_date"],
                "type_mismatches": [
                    {"column": "status", "type_a": "STRING", "type_b": "INTEGER"}
                ]
            }
        }
    )


class CompareRequest(BaseModel):
    """Request to compare two entities."""
    entity_a: str = Field(
        description="Canonical ID of first entity"
    )
    entity_b: str = Field(
        description="Canonical ID of second entity"
    )
    include_details: bool = Field(
        default=True,
        description="Include detailed column comparison information"
    )
    weights: Optional[Dict[str, float]] = Field(
        default=None,
        description="Custom weights for similarity components (must sum to 1.0)"
    )
    algorithm: str = Field(
        default="composite",
        pattern="^(composite|embedding)$",
        description="Algorithm to use: 'composite' (multi-signal weighted) or 'embedding' (cosine similarity)"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "entity_a": "bigquery:my-project.analytics.users",
                "entity_b": "bigquery:my-project.raw.customers",
                "include_details": True,
                "algorithm": "composite"
            }
        }
    )


class CompareResponse(BaseModel):
    """Response for entity comparison."""
    entity_a: EntityResponse = Field(
        description="First entity"
    )
    entity_b: EntityResponse = Field(
        description="Second entity"
    )
    similarity_score: float = Field(
        ge=0.0, le=1.0,
        description="Overall similarity score"
    )
    components: Dict[str, float] = Field(
        description="Breakdown by similarity component"
    )
    column_comparison: Optional[ColumnComparison] = Field(
        default=None,
        description="Detailed column-level comparison (if requested)"
    )
    recommendation: str = Field(
        description="Human-readable recommendation based on similarity"
    )
    algorithm: str = Field(
        default="composite",
        description="Algorithm used for this comparison"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "entity_a": {
                    "canonical_id": "bigquery:my-project.analytics.users",
                    "entity_type": "table",
                    "name": "users",
                    "source_system": "bigquery",
                    "extracted_at": "2026-01-10T10:00:00Z",
                    "properties": {}
                },
                "entity_b": {
                    "canonical_id": "bigquery:my-project.raw.customers",
                    "entity_type": "table",
                    "name": "customers",
                    "source_system": "bigquery",
                    "extracted_at": "2026-01-10T10:00:00Z",
                    "properties": {}
                },
                "similarity_score": 0.85,
                "components": {
                    "column_overlap": 0.90,
                    "name_similarity": 0.65,
                    "schema_structure": 0.88,
                    "statistical": 0.80,
                    "lineage_overlap": 0.70,
                    "neighbor_similarity": 0.55,
                    "tag_overlap": 0.60
                },
                "column_comparison": {
                    "common_columns": ["user_id", "email", "name"],
                    "only_in_a": ["last_login"],
                    "only_in_b": ["segment"],
                    "type_mismatches": []
                },
                "recommendation": "HIGH_SIMILARITY: These entities share 90% column overlap.",
                "algorithm": "composite"
            }
        }
    )


class DuplicatePair(BaseModel):
    """A pair of potentially duplicate entities."""
    entity_a: EntityResponse = Field(
        description="First entity in the duplicate pair"
    )
    entity_b: EntityResponse = Field(
        description="Second entity in the duplicate pair"
    )
    similarity_score: float = Field(
        ge=0.0, le=1.0,
        description="Overall similarity score"
    )
    components: Dict[str, float] = Field(
        description="Breakdown by similarity component"
    )
    reason: str = Field(
        description="Why these are flagged as duplicates"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "entity_a": {
                    "canonical_id": "bigquery:project.dataset_a.users",
                    "entity_type": "table",
                    "name": "users",
                    "source_system": "bigquery",
                    "extracted_at": "2026-01-10T10:00:00Z",
                    "properties": {}
                },
                "entity_b": {
                    "canonical_id": "bigquery:project.dataset_b.users_copy",
                    "entity_type": "table",
                    "name": "users_copy",
                    "source_system": "bigquery",
                    "extracted_at": "2026-01-10T10:00:00Z",
                    "properties": {}
                },
                "similarity_score": 0.98,
                "components": {
                    "column_overlap": 1.0,
                    "name_similarity": 0.85,
                    "schema_structure": 1.0,
                    "statistical": 0.95
                },
                "reason": "Identical schema with 100% column overlap. Names suggest copy relationship."
            }
        }
    )


class DuplicatesResponse(BaseModel):
    """Response for duplicate detection query."""
    duplicate_pairs: List[DuplicatePair] = Field(
        description="List of potential duplicate entity pairs"
    )
    total_pairs: int = Field(
        description="Total number of duplicate pairs found"
    )
    threshold: float = Field(
        description="Similarity threshold used"
    )
    scanned_entities: int = Field(
        description="Number of entities scanned"
    )
    took_ms: int = Field(
        description="Query execution time in milliseconds"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "duplicate_pairs": [
                    {
                        "entity_a": {
                            "canonical_id": "bigquery:project.ds_a.users",
                            "entity_type": "table",
                            "name": "users",
                            "source_system": "bigquery",
                            "extracted_at": "2026-01-10T10:00:00Z",
                            "properties": {}
                        },
                        "entity_b": {
                            "canonical_id": "bigquery:project.ds_b.users_copy",
                            "entity_type": "table",
                            "name": "users_copy",
                            "source_system": "bigquery",
                            "extracted_at": "2026-01-10T10:00:00Z",
                            "properties": {}
                        },
                        "similarity_score": 0.98,
                        "components": {},
                        "reason": "Identical schema"
                    }
                ],
                "total_pairs": 3,
                "threshold": 0.9,
                "scanned_entities": 250,
                "took_ms": 2340
            }
        }
    )


class TextSearchRequest(BaseModel):
    """Request for text-based similarity search."""
    query: str = Field(
        description="Natural language text to find similar entities for"
    )
    min_score: float = Field(
        default=0.3,
        ge=0.0,
        le=1.0,
        description="Minimum similarity score threshold"
    )
    limit: int = Field(
        default=10,
        ge=1,
        le=100,
        description="Maximum results to return"
    )
    entity_types: Optional[List[str]] = Field(
        default=None,
        description="Filter by entity types"
    )


class TextSearchMatch(BaseModel):
    """A single text search match."""
    entity_id: str = Field(description="Canonical entity ID")
    name: str = Field(description="Entity name")
    entity_type: str = Field(description="Entity type")
    similarity_score: float = Field(ge=0.0, le=1.0, description="Similarity score")
    match_reason: str = Field(description="Why this entity matched")


class TextSearchResponse(BaseModel):
    """Response for text-based similarity search."""
    results: List[TextSearchMatch] = Field(description="Matching entities")
    total_found: int = Field(description="Total matches found")
    query: str = Field(description="Original search query")
    took_ms: int = Field(description="Query execution time in milliseconds")


class BatchCompareRequest(BaseModel):
    """Request for batch entity comparison."""
    pairs: List[List[str]] = Field(
        description="List of entity ID pairs to compare [[id_a, id_b], ...]",
        max_length=100
    )
    include_details: bool = Field(
        default=False,
        description="Include detailed comparison for each pair"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "pairs": [
                    ["bigquery:project.ds1.users", "bigquery:project.ds2.users"],
                    ["bigquery:project.ds1.orders", "dbt:project.stg_orders"]
                ],
                "include_details": True
            }
        }
    )


class BatchCompareResult(BaseModel):
    """Result for a single pair in batch comparison."""
    entity_a_id: str = Field(
        description="First entity ID"
    )
    entity_b_id: str = Field(
        description="Second entity ID"
    )
    similarity_score: float = Field(
        ge=0.0, le=1.0,
        description="Overall similarity score"
    )
    components: Dict[str, float] = Field(
        description="Breakdown by similarity component"
    )
    matching_columns: List[str] = Field(
        default_factory=list,
        description="Columns that match"
    )
    error: Optional[str] = Field(
        default=None,
        description="Error message if comparison failed"
    )


class BatchCompareResponse(BaseModel):
    """Response for batch comparison."""
    results: List[BatchCompareResult] = Field(
        description="Comparison results for each pair"
    )
    total_pairs: int = Field(
        description="Total number of pairs requested"
    )
    successful: int = Field(
        description="Number of successful comparisons"
    )
    failed: int = Field(
        description="Number of failed comparisons"
    )
    took_ms: int = Field(
        description="Total execution time in milliseconds"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "results": [
                    {
                        "entity_a_id": "bigquery:project.ds1.users",
                        "entity_b_id": "bigquery:project.ds2.users",
                        "similarity_score": 0.85,
                        "components": {
                            "column_overlap": 0.90,
                            "name_similarity": 1.0,
                            "schema_structure": 0.85,
                            "statistical": 0.70
                        },
                        "matching_columns": ["user_id", "email"],
                        "error": None
                    }
                ],
                "total_pairs": 2,
                "successful": 2,
                "failed": 0,
                "took_ms": 350
            }
        }
    )
