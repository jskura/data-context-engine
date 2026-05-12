"""Pydantic output schema for the NL2Metadata agent."""

from pydantic import BaseModel, Field
from typing import List, Optional


class NL2MetadataResultSchema(BaseModel):
    """Structured output from the NL2Metadata agent."""

    entity_names: List[str] = Field(
        description="Names of entities found that answer the question"
    )
    entity_ids: List[str] = Field(
        default_factory=list,
        description="IDs of entities found",
    )
    answer_text: str = Field(
        description="Natural language answer to the question"
    )
    intent: str = Field(
        description="Detected intent category: schema_discovery, lineage_query, "
        "relationship_query, comparison, path_finding, impact_analysis, "
        "definition_lookup, graph_stats, negation, column_context, owner_lookup"
    )
    confidence: float = Field(
        ge=0.0, le=1.0,
        description="Confidence in the answer (0.0-1.0)",
    )
    has_definition: bool = Field(default=False)
    has_lineage: bool = Field(default=False)
    has_path: bool = Field(default=False)
    has_stats: bool = Field(default=False)
