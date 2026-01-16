"""
Layer Classification Models for the Knowledge Graph.

This module defines Pydantic models and enums for the four-layer architecture:
- Business Layer: Business glossary terms and definitions
- Semantic Layer: Metrics, exposures, and semantic models
- Logical Layer: dbt models, Dataform tables, transformations
- Physical Layer: BigQuery tables, columns, datasets, GCS resources

Also includes a cross-cutting Metadata Layer for tags, policies, and quality metrics.
"""

from enum import Enum
from typing import Dict, List, Optional, Any
from datetime import datetime
from pydantic import BaseModel, Field


class Layer(str, Enum):
    """
    The four-layer architecture plus metadata cross-cutting layer.

    Layers (from top to bottom):
    - BUSINESS: Business glossary terms, categories (human-facing concepts)
    - SEMANTIC: Metrics, exposures, semantic models (business-facing analytics)
    - LOGICAL: dbt/Dataform models, sources (transformation logic)
    - PHYSICAL: BigQuery tables, columns, GCS files (raw infrastructure)
    - METADATA: Cross-cutting metadata (tags, policies, quality metrics)
    """
    BUSINESS = "business"
    SEMANTIC = "semantic"
    LOGICAL = "logical"
    PHYSICAL = "physical"
    METADATA = "metadata"


# Entity type to Layer mapping
# Based on EntityType enum in knowledge_extraction/core/models.py
ENTITY_TYPE_TO_LAYER: Dict[str, Layer] = {
    # Business Layer: Business glossary entities
    "glossary": Layer.BUSINESS,
    "glossary_category": Layer.BUSINESS,
    "glossary_term": Layer.BUSINESS,

    # Semantic Layer: Metrics, dimensions, and semantic models (business-facing analytics)
    "dbt_exposure": Layer.SEMANTIC,
    "dbt_metric": Layer.SEMANTIC,  # Business metrics (simple, derived, cumulative, ratio)
    "dbt_semantic_model": Layer.SEMANTIC,  # Container for dimensions/measures
    "dbt_dimension": Layer.SEMANTIC,  # Categorical or time dimension
    "dbt_measure": Layer.SEMANTIC,  # Aggregatable numeric value
    "dbt_saved_query": Layer.SEMANTIC,  # Pre-built metric queries

    # Logical Layer: dbt transformation entities
    "dbt_model": Layer.LOGICAL,
    "dbt_source": Layer.LOGICAL,
    "dbt_seed": Layer.LOGICAL,
    "dbt_snapshot": Layer.LOGICAL,
    "dbt_test": Layer.LOGICAL,
    "dbt_macro": Layer.LOGICAL,
    "view": Layer.LOGICAL,

    # Logical Layer: Dataform transformation entities
    "dataform_repository": Layer.LOGICAL,
    "dataform_workflow": Layer.LOGICAL,
    "dataform_table": Layer.LOGICAL,
    "dataform_assertion": Layer.LOGICAL,
    "dataform_operation": Layer.LOGICAL,
    "dataform_declaration": Layer.LOGICAL,

    # Physical Layer: BigQuery entities
    "dataset": Layer.PHYSICAL,
    "table": Layer.PHYSICAL,
    "column": Layer.PHYSICAL,

    # Physical Layer: GCS entities
    "gcs_bucket": Layer.PHYSICAL,
    "gcs_file": Layer.PHYSICAL,

    # Physical Layer: Generic physical entities
    "file": Layer.PHYSICAL,
    "schema": Layer.PHYSICAL,
    "database": Layer.PHYSICAL,

    # Physical Layer: Dataplex Catalog entries (physical catalog representation)
    "entry_group": Layer.PHYSICAL,
    "catalog_entry": Layer.PHYSICAL,

    # Metadata Layer: Cross-cutting metadata entities
    "tag": Layer.METADATA,
    "tag_template": Layer.METADATA,
    "aspect": Layer.METADATA,

    # Metadata Layer: Process/lineage entities
    "process": Layer.METADATA,
    "run": Layer.METADATA,
    "lineage_event": Layer.METADATA,
    "job": Layer.METADATA,
    "query": Layer.METADATA,
    "pipeline": Layer.METADATA,

    # Metadata Layer: Quality entities
    "assertion": Layer.METADATA,
    "quality_metric": Layer.METADATA,
    "policy": Layer.METADATA,
}


# Cross-layer relationship types that connect entities across layers
CROSS_LAYER_RELATIONSHIP_TYPES: Dict[str, Dict[str, str]] = {
    # Business -> Semantic/Logical/Physical
    "APPLIES_TO": {"from": "BUSINESS", "to": "PHYSICAL", "description": "Term applies to column/table"},
    "DEFINES": {"from": "BUSINESS", "to": "ANY", "description": "Term defines asset meaning"},

    # Logical -> Physical
    "DEPENDS_ON": {"from": "LOGICAL", "to": "LOGICAL|PHYSICAL", "description": "Model depends on source"},
    "SOURCES_FROM": {"from": "LOGICAL", "to": "PHYSICAL", "description": "Model sources from table"},
    "DERIVES_FROM": {"from": "LOGICAL", "to": "PHYSICAL", "description": "Model derives from table"},
    "DERIVED_FROM": {"from": "ANY", "to": "ANY", "description": "Column-level lineage"},

    # Physical -> Logical (reverse lineage)
    "TRANSFORMS_TO": {"from": "PHYSICAL", "to": "LOGICAL", "description": "Table transforms to model"},

    # Metadata -> Any
    "HAS_TAG": {"from": "ANY", "to": "METADATA", "description": "Entity has tag"},
    "HAS_ASPECT": {"from": "ANY", "to": "METADATA", "description": "Entry has aspect"},
    "HAS_ASSERTION": {"from": "ANY", "to": "METADATA", "description": "Entity has quality assertion"},
    "HAS_POLICY": {"from": "ANY", "to": "METADATA", "description": "Entity has policy"},

    # Physical linking
    "SAME_AS": {"from": "PHYSICAL", "to": "PHYSICAL", "description": "Catalog entry same as table"},

    # Process relationships
    "READS_FROM": {"from": "METADATA", "to": "PHYSICAL", "description": "Process reads from table"},
    "WRITES_TO": {"from": "METADATA", "to": "PHYSICAL", "description": "Process writes to table"},
}


# Intra-layer relationship types that connect entities within the same layer
INTRA_LAYER_RELATIONSHIP_TYPES: Dict[str, Dict[str, str]] = {
    # Business Layer - term relationships
    "SYNONYM_OF": {"layer": "BUSINESS", "description": "Terms with the same meaning"},
    "ANTONYM_OF": {"layer": "BUSINESS", "description": "Terms with opposite meaning"},
    "RELATED_TO": {"layer": "BUSINESS", "description": "Semantically related terms"},
    "PARENT_OF": {"layer": "BUSINESS", "description": "Hierarchical parent term"},
    "CHILD_OF": {"layer": "BUSINESS", "description": "Hierarchical child term"},
    "BROADER_THAN": {"layer": "BUSINESS", "description": "Broader concept relationship"},
    "NARROWER_THAN": {"layer": "BUSINESS", "description": "Narrower concept relationship"},

    # Semantic Layer - metric/exposure relationships
    "COMPOSED_OF": {"layer": "SEMANTIC", "description": "Metric composed of other metrics"},
    "COMPONENT_OF": {"layer": "SEMANTIC", "description": "Metric is a component of another"},
    "ALTERNATIVE_TO": {"layer": "SEMANTIC", "description": "Alternative metric calculation"},
    "SUPERSEDES": {"layer": "SEMANTIC", "description": "Metric supersedes older version"},
    "SUPERSEDED_BY": {"layer": "SEMANTIC", "description": "Metric superseded by newer version"},
    "REFERENCES": {"layer": "SEMANTIC", "description": "Exposure references metric"},
    "CONFLICTS_WITH": {"layer": "SEMANTIC", "description": "Metrics with conflicting definitions"},

    # Logical Layer - model relationships
    "MODEL_DEPENDS_ON": {"layer": "LOGICAL", "description": "Model depends on another model"},
    "MODEL_REFERENCED_BY": {"layer": "LOGICAL", "description": "Model is referenced by another"},
    "INCREMENTAL_OF": {"layer": "LOGICAL", "description": "Incremental model of base model"},
    "SNAPSHOT_OF": {"layer": "LOGICAL", "description": "Snapshot version of model"},
    "USES_MACRO": {"layer": "LOGICAL", "description": "Model uses macro"},
    "MACRO_USED_BY": {"layer": "LOGICAL", "description": "Macro used by model"},
    "TESTS": {"layer": "LOGICAL", "description": "Test tests model"},
    "TESTED_BY": {"layer": "LOGICAL", "description": "Model tested by test"},

    # Physical Layer - table/column relationships
    "FOREIGN_KEY_TO": {"layer": "PHYSICAL", "description": "Foreign key reference"},
    "REFERENCED_BY_FK": {"layer": "PHYSICAL", "description": "Referenced by foreign key"},
    "PARTITION_OF": {"layer": "PHYSICAL", "description": "Partition of parent table"},
    "CLUSTERED_WITH": {"layer": "PHYSICAL", "description": "Tables clustered together"},
    "VIEW_OF": {"layer": "PHYSICAL", "description": "View built on table"},
    "MATERIALIZED_FROM": {"layer": "PHYSICAL", "description": "Materialized from source"},
    "COLUMN_OF": {"layer": "PHYSICAL", "description": "Column belongs to table"},
    "TABLE_IN": {"layer": "PHYSICAL", "description": "Table in dataset"},
    "SHARES_SCHEMA": {"layer": "PHYSICAL", "description": "Tables sharing same schema pattern"},

    # Metadata Layer - tag/policy relationships
    "TAG_IMPLIES": {"layer": "METADATA", "description": "Tag implies another tag"},
    "POLICY_REQUIRES": {"layer": "METADATA", "description": "Policy requires another policy"},
    "ASSERTION_GROUP": {"layer": "METADATA", "description": "Assertions grouped together"},
    "QUALITY_DEPENDS_ON": {"layer": "METADATA", "description": "Quality metric depends on another"},
}


class EntityTypeCounts(BaseModel):
    """
    Entity count breakdown by type within a layer.

    Example:
        EntityTypeCounts(
            entity_type="table",
            count=150,
            percentage=45.0
        )
    """
    entity_type: str = Field(..., description="The entity type")
    count: int = Field(..., ge=0, description="Number of entities of this type")
    percentage: float = Field(..., ge=0.0, le=100.0, description="Percentage of total in layer")


class LayerMetrics(BaseModel):
    """
    Metrics for a single layer in the knowledge graph.

    Includes entity counts, relationship counts, and health indicators.
    """
    layer: Layer = Field(..., description="The layer this metric belongs to")
    entity_count: int = Field(default=0, ge=0, description="Total entities in this layer")
    relationship_count: int = Field(default=0, ge=0, description="Total relationships involving this layer")
    intra_layer_relationships: int = Field(default=0, ge=0, description="Relationships within this layer")
    cross_layer_relationships: int = Field(default=0, ge=0, description="Relationships to other layers")

    # Breakdown by entity type
    entity_type_counts: List[EntityTypeCounts] = Field(
        default_factory=list,
        description="Entity count breakdown by type"
    )

    # Health indicators
    coverage_percentage: float = Field(
        default=0.0, ge=0.0, le=100.0,
        description="Percentage of entities with cross-layer connections"
    )
    documentation_coverage: float = Field(
        default=0.0, ge=0.0, le=100.0,
        description="Percentage of entities with documentation"
    )
    health_score: float = Field(
        default=0.0, ge=0.0, le=100.0,
        description="Overall health score for this layer"
    )

    # Timestamps
    last_updated: Optional[datetime] = Field(
        default=None,
        description="When metrics were last calculated"
    )


class LayerConnection(BaseModel):
    """
    Represents connections between two layers.

    Example:
        LayerConnection(
            source_layer=Layer.LOGICAL,
            target_layer=Layer.PHYSICAL,
            relationship_count=250,
            relationship_types={"DEPENDS_ON": 100, "SOURCES_FROM": 150}
        )
    """
    source_layer: Layer = Field(..., description="Source layer")
    target_layer: Layer = Field(..., description="Target layer")
    relationship_count: int = Field(default=0, ge=0, description="Number of relationships")
    relationship_types: Dict[str, int] = Field(
        default_factory=dict,
        description="Breakdown by relationship type"
    )


class CrossLayerRelationship(BaseModel):
    """
    Details of a specific cross-layer relationship.
    """
    source_id: str = Field(..., description="Source entity ID")
    source_type: str = Field(..., description="Source entity type")
    source_layer: Layer = Field(..., description="Source layer")
    target_id: str = Field(..., description="Target entity ID")
    target_type: str = Field(..., description="Target entity type")
    target_layer: Layer = Field(..., description="Target layer")
    relationship_type: str = Field(..., description="Relationship type")
    properties: Dict[str, Any] = Field(default_factory=dict, description="Relationship properties")


class OrphanedEntity(BaseModel):
    """
    An entity without expected cross-layer connections.

    Orphaned entities may indicate:
    - Incomplete extraction
    - Missing lineage information
    - Disconnected business terms
    """
    entity_id: str = Field(..., description="Entity ID")
    entity_type: str = Field(..., description="Entity type")
    entity_name: str = Field(default="", description="Entity name")
    layer: Layer = Field(..., description="Entity's layer")
    expected_connections: List[str] = Field(
        default_factory=list,
        description="Expected connection types that are missing"
    )
    properties: Dict[str, Any] = Field(default_factory=dict, description="Entity properties")


class OrphanReport(BaseModel):
    """
    Report of orphaned entities by layer.
    """
    layer: Layer = Field(..., description="Layer being reported")
    total_orphans: int = Field(default=0, ge=0, description="Total orphaned entities")
    orphan_percentage: float = Field(
        default=0.0, ge=0.0, le=100.0,
        description="Percentage of entities that are orphaned"
    )
    orphans: List[OrphanedEntity] = Field(
        default_factory=list,
        description="List of orphaned entities (may be limited)"
    )
    orphan_types: Dict[str, int] = Field(
        default_factory=dict,
        description="Orphan count by entity type"
    )


class LayerOverview(BaseModel):
    """
    Complete overview of all layers in the knowledge graph.
    """
    layers: Dict[Layer, LayerMetrics] = Field(
        default_factory=dict,
        description="Metrics for each layer"
    )
    connections: List[LayerConnection] = Field(
        default_factory=list,
        description="Cross-layer connections"
    )
    total_entities: int = Field(default=0, ge=0, description="Total entities across all layers")
    total_relationships: int = Field(default=0, ge=0, description="Total relationships")
    overall_health_score: float = Field(
        default=0.0, ge=0.0, le=100.0,
        description="Weighted average health score"
    )
    generated_at: datetime = Field(
        default_factory=datetime.utcnow,
        description="When this overview was generated"
    )


class LayerHealth(BaseModel):
    """
    Health assessment for a layer.

    Health is determined by:
    - Cross-layer coverage (are entities connected?)
    - Documentation coverage (do entities have descriptions?)
    - Freshness (how recently were entities updated?)
    - Completeness (are required properties populated?)
    """
    layer: Layer = Field(..., description="The layer being assessed")
    health_score: float = Field(
        default=0.0, ge=0.0, le=100.0,
        description="Overall health score (0-100)"
    )
    coverage_score: float = Field(
        default=0.0, ge=0.0, le=100.0,
        description="Cross-layer connection coverage score"
    )
    documentation_score: float = Field(
        default=0.0, ge=0.0, le=100.0,
        description="Documentation coverage score"
    )
    freshness_score: float = Field(
        default=0.0, ge=0.0, le=100.0,
        description="Data freshness score"
    )
    completeness_score: float = Field(
        default=0.0, ge=0.0, le=100.0,
        description="Property completeness score"
    )
    issues: List[str] = Field(
        default_factory=list,
        description="List of identified issues"
    )
    recommendations: List[str] = Field(
        default_factory=list,
        description="Recommendations for improvement"
    )
    assessed_at: datetime = Field(
        default_factory=datetime.utcnow,
        description="When health was assessed"
    )
