"""Graph traversal evaluation models."""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class TraversalCategory(str, Enum):
    """Categories of graph traversal test cases."""

    SEARCH = "search"
    TRAVERSAL = "traversal"
    PATH_FINDING = "path_finding"
    SAME_AS = "same_as"
    IMPACT = "impact"


class GraphTraversalQuestion(BaseModel):
    """A single graph traversal test case."""

    id: str = Field(description="Unique test case ID, e.g., 'GT-S01'")
    description: str = Field(
        description="Human-readable description of what is being tested"
    )
    category: TraversalCategory = Field(description="Test category")

    # Search parameters (used by search, impact categories)
    query: Optional[str] = Field(
        default=None,
        description="Natural language search query (for search category)",
    )
    search_limit: int = Field(
        default=20,
        description="Maximum search results to request",
    )

    # Entity parameters (used by traversal, path_finding, same_as, impact)
    source_entity_id: Optional[str] = Field(
        default=None,
        description="Source entity canonical ID (for traversal/path/same_as)",
    )
    target_entity_id: Optional[str] = Field(
        default=None,
        description="Target entity canonical ID (for path_finding/same_as)",
    )

    # Traversal parameters
    traversal_depth: int = Field(
        default=3,
        description="Maximum traversal depth (for traversal/impact)",
    )
    traversal_direction: str = Field(
        default="both",
        description="Traversal direction: outgoing, incoming, both",
    )

    # Path parameters
    path_algorithm: str = Field(
        default="shortest",
        description="Path algorithm: shortest, all, optimal",
    )

    # Expected results
    expected_entity_ids: list[str] = Field(
        default_factory=list,
        description="Entity IDs expected in results",
    )
    expected_entity_names: list[str] = Field(
        default_factory=list,
        description="Entity names expected in results (name-based matching fallback)",
    )
    unexpected_entity_ids: list[str] = Field(
        default_factory=list,
        description="Entity IDs that should NOT appear in results (for precision)",
    )
    expected_path_length: Optional[int] = Field(
        default=None,
        description="Expected number of hops in the path",
    )
    expected_path_contains: list[str] = Field(
        default_factory=list,
        description="Entity IDs or names that must appear in the path",
    )
    expected_same_as: Optional[bool] = Field(
        default=None,
        description="Whether a SAME_AS link is expected between source and target",
    )
    expected_min_neighbors: Optional[int] = Field(
        default=None,
        description="Minimum number of neighbors expected",
    )

    # Metadata
    auto_generated: bool = Field(
        default=False,
        description="Whether this test case was auto-generated",
    )
    tags: list[str] = Field(
        default_factory=list,
        description="Tags for filtering (e.g., 'revenue', 'lineage', 'cross-system')",
    )


class GraphTraversalResult(BaseModel):
    """Result of executing a single graph traversal test case."""

    question_id: str
    description: str
    category: TraversalCategory

    # Search results
    entities_found: list[dict] = Field(
        default_factory=list,
        description="Entities returned by the API call",
    )
    entity_ids_found: list[str] = Field(
        default_factory=list,
        description="Canonical IDs of entities found",
    )
    entity_names_found: list[str] = Field(
        default_factory=list,
        description="Names of entities found",
    )

    # Path results
    paths_found: list[dict] = Field(
        default_factory=list,
        description="Paths returned by the API call",
    )
    shortest_path_length: Optional[int] = Field(
        default=None,
        description="Hop count of the shortest path found",
    )
    path_node_ids: list[str] = Field(
        default_factory=list,
        description="Entity IDs of nodes in the best path",
    )
    path_node_names: list[str] = Field(
        default_factory=list,
        description="Entity names of nodes in the best path",
    )

    # SAME_AS results
    same_as_found: Optional[bool] = Field(
        default=None,
        description="Whether SAME_AS link was found between source and target",
    )

    # Neighbor results
    neighbors_found: int = Field(
        default=0,
        description="Number of neighbors/reachable entities found",
    )

    # Evaluation scores (filled by evaluator)
    entity_recall: Optional[float] = Field(
        default=None,
        description="Fraction of expected entities found (0.0-1.0)",
    )
    entity_precision: Optional[float] = Field(
        default=None,
        description="Fraction of found entities that were expected (0.0-1.0)",
    )
    path_correct: Optional[bool] = Field(
        default=None,
        description="Whether the path meets expected criteria",
    )
    same_as_correct: Optional[bool] = Field(
        default=None,
        description="Whether SAME_AS result matches expected",
    )
    depth_correct: Optional[bool] = Field(
        default=None,
        description="Whether traversal reached expected depth",
    )
    neighbors_complete: Optional[bool] = Field(
        default=None,
        description="Whether all expected neighbors were found",
    )

    # Timing
    latency_ms: int = Field(default=0, description="API call latency in milliseconds")

    # Status
    status: str = Field(
        default="PENDING",
        description="SUCCESS, NOT_FOUND, ERROR, PENDING",
    )
    error_message: Optional[str] = Field(
        default=None,
        description="Error message if status is ERROR",
    )
