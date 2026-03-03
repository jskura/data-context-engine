"""
Pydantic models for component-selectable context projection.

These models define the `components` request field for `POST /deep/context/generate`,
allowing consumers to specify which information sets they want and at what layer resolution.
A `projected` section is added to the response — the original `context_package` is never modified.
"""

from typing import List, Literal, Optional

from pydantic import BaseModel, Field


class TableSelection(BaseModel):
    """Options for table projection."""

    layer: Literal["all", "physical", "logical"] = Field(
        default="all",
        description="Which layer to resolve tables to",
    )
    enrich_from: List[str] = Field(
        default_factory=list,
        description="Layers to pull descriptions/metadata from via SAME_AS",
    )
    include_columns: bool = Field(
        default=True,
        description="Include column details",
    )


class JoinSelection(BaseModel):
    """Options for join path projection."""

    physical_only: bool = Field(
        default=False,
        description="Only include physical-to-physical join paths",
    )
    max_paths: int = Field(
        default=10,
        ge=1,
        le=50,
        description="Maximum join paths returned",
    )


class MetricSelection(BaseModel):
    """Options for metric projection (Phase 2: bind_to_physical)."""

    bind_to_physical: bool = Field(
        default=False,
        description="Resolve metrics to physical table references (Phase 2)",
    )


class GlossarySelection(BaseModel):
    """Options for glossary projection."""

    grounded: bool = Field(
        default=False,
        description="Only include grounded glossary terms (those with sql_expression or column_references)",
    )


class ComponentSelection(BaseModel):
    """
    Top-level component selection for context projection.

    Each field is Optional — None means omit that component from the projection entirely.
    When a field is set, its sub-options control how the component is projected.
    """

    tables: Optional[TableSelection] = Field(
        default=None,
        description="Table projection options. None = omit tables from projection.",
    )
    joins: Optional[JoinSelection] = Field(
        default=None,
        description="Join path projection options. None = omit joins from projection.",
    )
    metrics: Optional[MetricSelection] = Field(
        default=None,
        description="Metric projection options. None = omit metrics from projection.",
    )
    glossary: Optional[GlossarySelection] = Field(
        default=None,
        description="Glossary projection options. None = omit glossary from projection.",
    )
    examples: Optional[bool] = Field(
        default=None,
        description="Include example queries. None = omit from projection.",
    )
    subgraph: Optional[bool] = Field(
        default=None,
        description="Include subgraph. None = omit from projection.",
    )
