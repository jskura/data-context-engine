# Layer Overview Dashboard - Technical Design Document

**Component**: Layer Overview Dashboard
**Author**: Knowledge Extraction Team
**Date**: 2026-01-10
**Status**: Design Phase
**Version**: 1.0

---

## 1. Overview

### 1.1 Purpose

The Layer Overview Dashboard provides a visual representation of the four-layer data architecture: **Business**, **Semantic**, **Logical**, and **Physical**. This feature enables governance teams, data stewards, and platform administrators to understand the health, coverage, and connectivity of their data ecosystem at a glance.

### 1.2 Value Proposition

| Stakeholder | Value |
|-------------|-------|
| **Data Governance Teams** | Visibility into business term coverage and documentation completeness |
| **Data Engineers** | Understanding of model dependencies and physical table coverage |
| **Platform Administrators** | Health monitoring and orphan entity detection |
| **Business Analysts** | View of semantic layer completeness and metric definitions |

### 1.3 Key Capabilities

1. **Layer Visualization**: Clear representation of all four architectural layers
2. **Metrics per Layer**: Entity counts, documentation coverage, test coverage, freshness
3. **Cross-Layer Connections**: Relationship counts and coverage percentages between layers
4. **Orphan Detection**: Identify entities without connections to adjacent layers
5. **Health Monitoring**: Aggregate quality scores and freshness indicators

### 1.4 Architectural Layers

```
+------------------+------------------+------------------+------------------+
|   BUSINESS       |    SEMANTIC      |    LOGICAL       |   PHYSICAL       |
|   (Why)          |    (What)        |    (How)         |    (Where)       |
+------------------+------------------+------------------+------------------+
| Business terms   | Metrics          | dbt Models       | BigQuery Tables  |
| KPIs             | Dimensions       | dbt Sources      | Columns          |
| Business rules   | Measures         | Views            | Datasets         |
| Glossary terms   | Looker Explores  | Dataform Tables  | GCS Files        |
+------------------+------------------+------------------+------------------+
         |                  |                  |                  |
         +--- APPLIES_TO -->+--- DERIVES_FROM->+--- SOURCES_FROM->+
         +<-- DEFINES ------+<-- DEPENDS_ON ---+<-- DERIVED_FROM--+
```

---

## 2. Layer Classification Logic

### 2.1 Entity Type to Layer Mapping

Each entity type in the knowledge graph is classified into exactly one layer based on its semantic meaning.

#### Business Layer
Entities representing business concepts, terminology, and rules.

```python
BUSINESS_LAYER_ENTITIES = {
    EntityType.GLOSSARY,           # Business glossary container
    EntityType.GLOSSARY_CATEGORY,  # Business domain/category
    EntityType.GLOSSARY_TERM,      # Business term with definition
    # Future: KPI, BUSINESS_RULE
}
```

#### Semantic Layer
Entities representing analytical concepts, metrics, and semantic definitions.

```python
SEMANTIC_LAYER_ENTITIES = {
    EntityType.DBT_METRIC,         # dbt metric definition (if extracted)
    EntityType.DBT_EXPOSURE,       # dbt exposure (downstream consumers)
    # Future: LOOKER_EXPLORE, DIMENSION, MEASURE, CUBE_METRIC
}
```

#### Logical Layer
Entities representing transformation logic and data models.

```python
LOGICAL_LAYER_ENTITIES = {
    EntityType.DBT_MODEL,          # dbt model
    EntityType.DBT_SOURCE,         # dbt source definition
    EntityType.DBT_SEED,           # dbt seed file
    EntityType.DBT_SNAPSHOT,       # dbt snapshot
    EntityType.DBT_TEST,           # dbt test
    EntityType.DBT_MACRO,          # dbt macro
    EntityType.VIEW,               # Database view
    EntityType.DATAFORM_TABLE,     # Dataform table
    EntityType.DATAFORM_ASSERTION, # Dataform assertion
    EntityType.DATAFORM_OPERATION, # Dataform operation
    EntityType.DATAFORM_DECLARATION, # Dataform declaration
    EntityType.DATAFORM_WORKFLOW,  # Dataform workflow
    EntityType.DATAFORM_REPOSITORY, # Dataform repository
}
```

#### Physical Layer
Entities representing physical storage and raw data assets.

```python
PHYSICAL_LAYER_ENTITIES = {
    EntityType.DATASET,            # BigQuery dataset
    EntityType.TABLE,              # BigQuery table
    EntityType.COLUMN,             # Table column
    EntityType.GCS_BUCKET,         # GCS bucket
    EntityType.GCS_FILE,           # GCS file
    EntityType.DATABASE,           # Generic database
    EntityType.SCHEMA,             # Database schema
    EntityType.FILE,               # Generic file
    # Catalog entities (link to physical)
    EntityType.ENTRY_GROUP,        # Dataplex entry group
    EntityType.CATALOG_ENTRY,      # Dataplex catalog entry
}
```

#### Metadata Layer (Cross-Cutting)
These entities are associated with entities in other layers but don't belong to a specific layer themselves.

```python
METADATA_LAYER_ENTITIES = {
    EntityType.TAG,                # Classification tag
    EntityType.TAG_TEMPLATE,       # Tag schema template
    EntityType.ASPECT,             # Custom metadata aspect
    EntityType.PROCESS,            # Lineage process
    EntityType.RUN,                # Process run
    EntityType.LINEAGE_EVENT,      # Lineage event
    EntityType.JOB,                # Job execution
    EntityType.QUERY,              # Query execution
    EntityType.PIPELINE,           # Data pipeline
    EntityType.ASSERTION,          # Data quality assertion
    EntityType.QUALITY_METRIC,     # Quality metric
    EntityType.POLICY,             # Access/governance policy
}
```

### 2.2 Layer Classifier Implementation

```python
# knowledge_extraction/layers/classifier.py

from enum import Enum
from typing import Set, Dict
from knowledge_extraction.core.models import EntityType


class Layer(str, Enum):
    """Architectural layer classification."""
    BUSINESS = "business"
    SEMANTIC = "semantic"
    LOGICAL = "logical"
    PHYSICAL = "physical"
    METADATA = "metadata"  # Cross-cutting, not displayed as main layer


# Mapping from EntityType to Layer
ENTITY_TYPE_TO_LAYER: Dict[str, Layer] = {
    # Business Layer
    EntityType.GLOSSARY.value: Layer.BUSINESS,
    EntityType.GLOSSARY_CATEGORY.value: Layer.BUSINESS,
    EntityType.GLOSSARY_TERM.value: Layer.BUSINESS,

    # Semantic Layer
    EntityType.DBT_EXPOSURE.value: Layer.SEMANTIC,

    # Logical Layer
    EntityType.DBT_MODEL.value: Layer.LOGICAL,
    EntityType.DBT_SOURCE.value: Layer.LOGICAL,
    EntityType.DBT_SEED.value: Layer.LOGICAL,
    EntityType.DBT_SNAPSHOT.value: Layer.LOGICAL,
    EntityType.DBT_TEST.value: Layer.LOGICAL,
    EntityType.DBT_MACRO.value: Layer.LOGICAL,
    EntityType.VIEW.value: Layer.LOGICAL,
    EntityType.DATAFORM_TABLE.value: Layer.LOGICAL,
    EntityType.DATAFORM_ASSERTION.value: Layer.LOGICAL,
    EntityType.DATAFORM_OPERATION.value: Layer.LOGICAL,
    EntityType.DATAFORM_DECLARATION.value: Layer.LOGICAL,
    EntityType.DATAFORM_WORKFLOW.value: Layer.LOGICAL,
    EntityType.DATAFORM_REPOSITORY.value: Layer.LOGICAL,

    # Physical Layer
    EntityType.DATASET.value: Layer.PHYSICAL,
    EntityType.TABLE.value: Layer.PHYSICAL,
    EntityType.COLUMN.value: Layer.PHYSICAL,
    EntityType.GCS_BUCKET.value: Layer.PHYSICAL,
    EntityType.GCS_FILE.value: Layer.PHYSICAL,
    EntityType.DATABASE.value: Layer.PHYSICAL,
    EntityType.SCHEMA.value: Layer.PHYSICAL,
    EntityType.FILE.value: Layer.PHYSICAL,
    EntityType.ENTRY_GROUP.value: Layer.PHYSICAL,
    EntityType.CATALOG_ENTRY.value: Layer.PHYSICAL,

    # Metadata Layer (cross-cutting)
    EntityType.TAG.value: Layer.METADATA,
    EntityType.TAG_TEMPLATE.value: Layer.METADATA,
    EntityType.ASPECT.value: Layer.METADATA,
    EntityType.PROCESS.value: Layer.METADATA,
    EntityType.RUN.value: Layer.METADATA,
    EntityType.LINEAGE_EVENT.value: Layer.METADATA,
    EntityType.JOB.value: Layer.METADATA,
    EntityType.QUERY.value: Layer.METADATA,
    EntityType.PIPELINE.value: Layer.METADATA,
    EntityType.ASSERTION.value: Layer.METADATA,
    EntityType.QUALITY_METRIC.value: Layer.METADATA,
    EntityType.POLICY.value: Layer.METADATA,
}


class LayerClassifier:
    """Classifies entities into architectural layers."""

    @staticmethod
    def get_layer(entity_type: str) -> Layer:
        """
        Get the layer for an entity type.

        Args:
            entity_type: The entity type string

        Returns:
            Layer enum value, defaults to PHYSICAL if unknown
        """
        return ENTITY_TYPE_TO_LAYER.get(entity_type, Layer.PHYSICAL)

    @staticmethod
    def get_entity_types_for_layer(layer: Layer) -> Set[str]:
        """
        Get all entity types belonging to a layer.

        Args:
            layer: The target layer

        Returns:
            Set of entity type strings
        """
        return {
            entity_type
            for entity_type, l in ENTITY_TYPE_TO_LAYER.items()
            if l == layer
        }

    @staticmethod
    def get_main_layers() -> list[Layer]:
        """Get the four main display layers (excludes metadata)."""
        return [Layer.BUSINESS, Layer.SEMANTIC, Layer.LOGICAL, Layer.PHYSICAL]
```

---

## 3. Metrics per Layer

### 3.1 Metric Definitions

Each layer displays the following metrics:

| Metric | Description | Calculation |
|--------|-------------|-------------|
| **Entity Count** | Total entities in layer | `COUNT(entities WHERE layer = X)` |
| **Entity Count by Type** | Breakdown by entity type | `COUNT GROUP BY entity_type` |
| **Documentation Coverage %** | Entities with description/documentation | `(entities WITH description) / total * 100` |
| **Test Coverage %** | Entities with associated tests | `(entities WITH test relationship) / total * 100` |
| **Freshness (Avg Age)** | Average days since last update | `AVG(NOW() - extracted_at)` |
| **Quality Score** | Aggregate quality metric | `AVG(quality_score) WHERE exists` |

### 3.2 Layer Metrics Model

```python
# knowledge_extraction/layers/models.py

from pydantic import BaseModel, Field
from typing import Dict, List, Optional
from datetime import datetime


class EntityTypeCounts(BaseModel):
    """Count of entities by type within a layer."""
    type: str
    count: int
    documented_count: int
    tested_count: int


class LayerMetrics(BaseModel):
    """Metrics for a single architectural layer."""

    layer: str = Field(description="Layer name: business, semantic, logical, physical")
    total_entities: int = Field(description="Total number of entities in this layer")

    # Breakdown by entity type
    entity_type_counts: List[EntityTypeCounts] = Field(
        default_factory=list,
        description="Entity counts broken down by type"
    )

    # Coverage metrics
    documentation_coverage_pct: float = Field(
        ge=0, le=100,
        description="Percentage of entities with documentation"
    )
    test_coverage_pct: float = Field(
        ge=0, le=100,
        description="Percentage of entities with test coverage"
    )

    # Freshness metrics
    avg_age_days: float = Field(
        ge=0,
        description="Average age of entities in days"
    )
    oldest_entity_age_days: float = Field(
        ge=0,
        description="Age of oldest entity in days"
    )
    newest_entity_age_days: float = Field(
        ge=0,
        description="Age of newest entity in days"
    )

    # Quality metrics
    avg_quality_score: Optional[float] = Field(
        default=None,
        ge=0, le=100,
        description="Average quality score (if available)"
    )
    entities_with_quality_metrics: int = Field(
        default=0,
        description="Number of entities with quality metrics"
    )

    class Config:
        json_schema_extra = {
            "example": {
                "layer": "logical",
                "total_entities": 342,
                "entity_type_counts": [
                    {"type": "dbt_model", "count": 156, "documented_count": 150, "tested_count": 140},
                    {"type": "dbt_source", "count": 45, "documented_count": 40, "tested_count": 45},
                    {"type": "view", "count": 141, "documented_count": 100, "tested_count": 0}
                ],
                "documentation_coverage_pct": 84.8,
                "test_coverage_pct": 54.1,
                "avg_age_days": 15.3,
                "oldest_entity_age_days": 180.0,
                "newest_entity_age_days": 0.5,
                "avg_quality_score": 87.5,
                "entities_with_quality_metrics": 156
            }
        }
```

### 3.3 Metrics Calculator

```python
# knowledge_extraction/layers/metrics.py

from typing import List, Dict, Any
from datetime import datetime, timedelta
from knowledge_extraction.layers.models import LayerMetrics, EntityTypeCounts
from knowledge_extraction.layers.classifier import Layer, LayerClassifier


class LayerMetricsCalculator:
    """Calculates metrics for architectural layers."""

    def __init__(self, storage_adapter):
        self.storage = storage_adapter

    async def calculate_layer_metrics(self, layer: Layer) -> LayerMetrics:
        """
        Calculate all metrics for a specific layer.

        Args:
            layer: The layer to calculate metrics for

        Returns:
            LayerMetrics with all calculated values
        """
        entity_types = LayerClassifier.get_entity_types_for_layer(layer)

        # Execute all metric queries
        type_counts = await self._get_entity_type_counts(entity_types)
        doc_coverage = await self._get_documentation_coverage(entity_types)
        test_coverage = await self._get_test_coverage(entity_types)
        freshness = await self._get_freshness_metrics(entity_types)
        quality = await self._get_quality_metrics(entity_types)

        total = sum(tc.count for tc in type_counts)

        return LayerMetrics(
            layer=layer.value,
            total_entities=total,
            entity_type_counts=type_counts,
            documentation_coverage_pct=doc_coverage,
            test_coverage_pct=test_coverage,
            avg_age_days=freshness["avg_age_days"],
            oldest_entity_age_days=freshness["oldest_age_days"],
            newest_entity_age_days=freshness["newest_age_days"],
            avg_quality_score=quality["avg_score"],
            entities_with_quality_metrics=quality["count_with_metrics"],
        )

    async def _get_entity_type_counts(
        self,
        entity_types: set
    ) -> List[EntityTypeCounts]:
        """Get entity counts by type with documentation and test coverage."""
        # Query implementation in Section 6
        pass

    async def _get_documentation_coverage(
        self,
        entity_types: set
    ) -> float:
        """Calculate documentation coverage percentage."""
        # Query implementation in Section 6
        pass

    async def _get_test_coverage(
        self,
        entity_types: set
    ) -> float:
        """Calculate test coverage percentage."""
        # Query implementation in Section 6
        pass

    async def _get_freshness_metrics(
        self,
        entity_types: set
    ) -> Dict[str, float]:
        """Calculate freshness/age metrics."""
        # Query implementation in Section 6
        pass

    async def _get_quality_metrics(
        self,
        entity_types: set
    ) -> Dict[str, Any]:
        """Calculate quality score metrics."""
        # Query implementation in Section 6
        pass
```

---

## 4. Cross-Layer Connections

### 4.1 Connection Definitions

Cross-layer connections are relationships that bridge adjacent layers. These connections indicate how well the layers are integrated.

#### Business to Semantic Connections
```
GLOSSARY_TERM --APPLIES_TO--> DBT_METRIC
GLOSSARY_TERM --DEFINES--> DBT_EXPOSURE
```

#### Semantic to Logical Connections
```
DBT_EXPOSURE --DEPENDS_ON--> DBT_MODEL
DBT_METRIC --DERIVED_FROM--> DBT_MODEL
```

#### Logical to Physical Connections
```
DBT_MODEL --SOURCES_FROM--> TABLE
DBT_SOURCE --SAME_AS--> TABLE
DATAFORM_TABLE --WRITES_TO--> TABLE
VIEW --DERIVED_FROM--> TABLE
```

### 4.2 Cross-Layer Connection Model

```python
# knowledge_extraction/layers/models.py (continued)

class LayerConnection(BaseModel):
    """Connection statistics between two layers."""

    from_layer: str = Field(description="Source layer name")
    to_layer: str = Field(description="Target layer name")

    relationship_count: int = Field(
        ge=0,
        description="Total relationships between layers"
    )

    source_entity_count: int = Field(
        ge=0,
        description="Entities in source layer with connections"
    )
    target_entity_count: int = Field(
        ge=0,
        description="Entities in target layer with connections"
    )

    source_coverage_pct: float = Field(
        ge=0, le=100,
        description="% of source layer entities with connections to target"
    )
    target_coverage_pct: float = Field(
        ge=0, le=100,
        description="% of target layer entities with connections from source"
    )

    # Relationship type breakdown
    relationship_type_counts: Dict[str, int] = Field(
        default_factory=dict,
        description="Count of relationships by type"
    )

    class Config:
        json_schema_extra = {
            "example": {
                "from_layer": "logical",
                "to_layer": "physical",
                "relationship_count": 892,
                "source_entity_count": 312,
                "target_entity_count": 89,
                "source_coverage_pct": 91.2,
                "target_coverage_pct": 100.0,
                "relationship_type_counts": {
                    "SOURCES_FROM": 156,
                    "SAME_AS": 45,
                    "WRITES_TO": 691
                }
            }
        }


class OrphanedEntity(BaseModel):
    """An entity without expected cross-layer connections."""

    entity_id: str
    entity_type: str
    entity_name: str
    layer: str
    missing_connection_to: str = Field(
        description="The adjacent layer this entity should connect to"
    )

    class Config:
        json_schema_extra = {
            "example": {
                "entity_id": "dbt:project.models.orphan_model",
                "entity_type": "dbt_model",
                "entity_name": "orphan_model",
                "layer": "logical",
                "missing_connection_to": "physical"
            }
        }


class OrphanReport(BaseModel):
    """Report of orphaned entities across layers."""

    total_orphans: int
    orphans_by_layer: Dict[str, int]
    orphaned_entities: List[OrphanedEntity]

    class Config:
        json_schema_extra = {
            "example": {
                "total_orphans": 12,
                "orphans_by_layer": {
                    "business": 5,
                    "semantic": 2,
                    "logical": 3,
                    "physical": 2
                },
                "orphaned_entities": [
                    {
                        "entity_id": "glossary:term:undefined_kpi",
                        "entity_type": "glossary_term",
                        "entity_name": "Undefined KPI",
                        "layer": "business",
                        "missing_connection_to": "semantic"
                    }
                ]
            }
        }
```

### 4.3 Connection Analyzer

```python
# knowledge_extraction/layers/connections.py

from typing import List, Dict, Tuple
from knowledge_extraction.layers.models import LayerConnection, OrphanedEntity, OrphanReport
from knowledge_extraction.layers.classifier import Layer, LayerClassifier
from knowledge_extraction.core.models import RelationshipType


# Define which relationship types connect layers
CROSS_LAYER_RELATIONSHIPS: Dict[Tuple[Layer, Layer], List[str]] = {
    (Layer.BUSINESS, Layer.SEMANTIC): [
        RelationshipType.APPLIES_TO.value,
        RelationshipType.DEFINES.value,
    ],
    (Layer.BUSINESS, Layer.LOGICAL): [
        RelationshipType.APPLIES_TO.value,
        RelationshipType.DEFINES.value,
    ],
    (Layer.BUSINESS, Layer.PHYSICAL): [
        RelationshipType.APPLIES_TO.value,
        RelationshipType.DEFINES.value,
    ],
    (Layer.SEMANTIC, Layer.LOGICAL): [
        RelationshipType.DEPENDS_ON.value,
        RelationshipType.DERIVED_FROM.value,
    ],
    (Layer.LOGICAL, Layer.PHYSICAL): [
        RelationshipType.SOURCES_FROM.value,
        RelationshipType.SAME_AS.value,
        RelationshipType.WRITES_TO.value,
        RelationshipType.READS_FROM.value,
        RelationshipType.DERIVES_FROM.value,
    ],
}


class LayerConnectionAnalyzer:
    """Analyzes connections between architectural layers."""

    def __init__(self, storage_adapter):
        self.storage = storage_adapter

    async def get_all_connections(self) -> List[LayerConnection]:
        """
        Get connection statistics for all layer pairs.

        Returns:
            List of LayerConnection for each adjacent layer pair
        """
        connections = []
        layer_pairs = [
            (Layer.BUSINESS, Layer.SEMANTIC),
            (Layer.SEMANTIC, Layer.LOGICAL),
            (Layer.LOGICAL, Layer.PHYSICAL),
        ]

        for from_layer, to_layer in layer_pairs:
            conn = await self.get_connection_stats(from_layer, to_layer)
            connections.append(conn)

        return connections

    async def get_connection_stats(
        self,
        from_layer: Layer,
        to_layer: Layer
    ) -> LayerConnection:
        """
        Get connection statistics between two layers.

        Args:
            from_layer: Source layer
            to_layer: Target layer

        Returns:
            LayerConnection with statistics
        """
        # Query implementation in Section 6
        pass

    async def find_orphaned_entities(
        self,
        layer: Layer
    ) -> List[OrphanedEntity]:
        """
        Find entities in a layer without expected connections.

        Args:
            layer: The layer to check for orphans

        Returns:
            List of orphaned entities
        """
        # Query implementation in Section 6
        pass

    async def get_orphan_report(self) -> OrphanReport:
        """
        Generate a complete orphan report across all layers.

        Returns:
            OrphanReport with all orphaned entities
        """
        all_orphans = []
        orphans_by_layer = {}

        for layer in LayerClassifier.get_main_layers():
            orphans = await self.find_orphaned_entities(layer)
            all_orphans.extend(orphans)
            orphans_by_layer[layer.value] = len(orphans)

        return OrphanReport(
            total_orphans=len(all_orphans),
            orphans_by_layer=orphans_by_layer,
            orphaned_entities=all_orphans,
        )
```

---

## 5. API Design

### 5.1 Endpoint Overview

```
/api/v1/layers/
├── GET    /overview           # Complete layer overview with metrics and connections
├── GET    /{layer}/entities   # Entities in a specific layer (paginated)
├── GET    /{layer}/metrics    # Detailed metrics for a single layer
├── GET    /connections        # Cross-layer connection statistics
├── GET    /connections/{from}/{to}  # Specific layer pair connections
├── GET    /health             # Overall layer health assessment
├── GET    /orphans            # Orphaned entities report
```

### 5.2 API Response Models

```python
# knowledge_extraction/api/models/layer_responses.py

from pydantic import BaseModel, Field
from typing import List, Dict, Optional
from datetime import datetime


class LayerSummary(BaseModel):
    """Summary of a single layer for overview."""

    layer: str
    total_entities: int
    primary_metric_label: str = Field(
        description="Human-readable label for the main metric"
    )
    primary_metric_value: str = Field(
        description="Formatted value of the main metric"
    )
    documentation_coverage_pct: float
    test_coverage_pct: float
    health_status: str = Field(
        description="healthy, warning, critical"
    )


class LayerOverviewResponse(BaseModel):
    """Complete layer overview response."""

    layers: List[LayerSummary]
    connections: List[LayerConnection]
    health: Dict[str, Any]
    generated_at: datetime

    class Config:
        json_schema_extra = {
            "example": {
                "layers": [
                    {
                        "layer": "business",
                        "total_entities": 47,
                        "primary_metric_label": "Terms",
                        "primary_metric_value": "47 Terms",
                        "documentation_coverage_pct": 94.0,
                        "test_coverage_pct": 0.0,
                        "health_status": "healthy"
                    },
                    {
                        "layer": "semantic",
                        "total_entities": 124,
                        "primary_metric_label": "Measures",
                        "primary_metric_value": "124 Measures",
                        "documentation_coverage_pct": 87.0,
                        "test_coverage_pct": 65.0,
                        "health_status": "healthy"
                    },
                    {
                        "layer": "logical",
                        "total_entities": 342,
                        "primary_metric_label": "Models",
                        "primary_metric_value": "342 Models",
                        "documentation_coverage_pct": 98.0,
                        "test_coverage_pct": 85.0,
                        "health_status": "healthy"
                    },
                    {
                        "layer": "physical",
                        "total_entities": 89,
                        "primary_metric_label": "Tables",
                        "primary_metric_value": "89 Tables",
                        "documentation_coverage_pct": 76.0,
                        "test_coverage_pct": 45.0,
                        "health_status": "warning"
                    }
                ],
                "connections": [
                    {
                        "from_layer": "business",
                        "to_layer": "semantic",
                        "relationship_count": 156,
                        "source_coverage_pct": 85.0,
                        "target_coverage_pct": 72.0
                    }
                ],
                "health": {
                    "overall_status": "healthy",
                    "issues": [],
                    "recommendations": []
                },
                "generated_at": "2026-01-10T10:00:00Z"
            }
        }


class PaginatedLayerEntitiesResponse(BaseModel):
    """Paginated list of entities in a layer."""

    layer: str
    entities: List[EntityResponse]
    total: int
    offset: int
    limit: int
    has_more: bool


class LayerHealthResponse(BaseModel):
    """Health assessment for all layers."""

    overall_status: str = Field(
        description="healthy, warning, critical"
    )
    layer_health: Dict[str, str] = Field(
        description="Health status per layer"
    )
    issues: List[Dict[str, Any]] = Field(
        description="List of detected issues"
    )
    recommendations: List[str] = Field(
        description="Recommended actions to improve health"
    )
    metrics: Dict[str, Any] = Field(
        description="Key health metrics"
    )

    class Config:
        json_schema_extra = {
            "example": {
                "overall_status": "warning",
                "layer_health": {
                    "business": "healthy",
                    "semantic": "healthy",
                    "logical": "healthy",
                    "physical": "warning"
                },
                "issues": [
                    {
                        "severity": "warning",
                        "layer": "physical",
                        "issue": "Low documentation coverage",
                        "metric": "documentation_coverage_pct",
                        "value": 76.0,
                        "threshold": 80.0
                    },
                    {
                        "severity": "info",
                        "layer": "logical",
                        "issue": "Orphaned entities detected",
                        "count": 3
                    }
                ],
                "recommendations": [
                    "Add descriptions to 24 undocumented tables in physical layer",
                    "Review 3 orphaned dbt models that don't source from physical tables"
                ],
                "metrics": {
                    "avg_documentation_coverage": 88.75,
                    "avg_test_coverage": 48.75,
                    "total_orphans": 5,
                    "total_entities": 602
                }
            }
        }
```

### 5.3 API Endpoints Implementation

#### GET /api/v1/layers/overview

```
GET /api/v1/layers/overview

Response: LayerOverviewResponse
Status: 200 OK
```

**Response Schema:**
```json
{
  "layers": [
    {
      "layer": "business",
      "total_entities": 47,
      "primary_metric_label": "Terms",
      "primary_metric_value": "47 Terms",
      "documentation_coverage_pct": 94.0,
      "test_coverage_pct": 0.0,
      "health_status": "healthy"
    },
    ...
  ],
  "connections": [
    {
      "from_layer": "business",
      "to_layer": "semantic",
      "relationship_count": 156,
      "source_coverage_pct": 85.0,
      "target_coverage_pct": 72.0
    },
    ...
  ],
  "health": {
    "overall_status": "healthy",
    "issues": [],
    "recommendations": []
  },
  "generated_at": "2026-01-10T10:00:00Z"
}
```

#### GET /api/v1/layers/{layer}/entities

```
GET /api/v1/layers/{layer}/entities?limit=50&offset=0&entity_type=dbt_model

Path Parameters:
  layer: string (required) - One of: business, semantic, logical, physical

Query Parameters:
  limit: int (default: 50, max: 100)
  offset: int (default: 0)
  entity_type: string (optional) - Filter by specific entity type
  sort_by: string (default: "name") - Sort field
  sort_order: string (default: "asc") - asc or desc

Response: PaginatedLayerEntitiesResponse
Status: 200 OK, 400 Bad Request (invalid layer)
```

**Response Schema:**
```json
{
  "layer": "logical",
  "entities": [
    {
      "canonical_id": "dbt:project.models.customers",
      "entity_type": "dbt_model",
      "name": "customers",
      "source_system": "dbt",
      "extracted_at": "2026-01-10T09:00:00Z",
      "properties": {
        "materialization": "table",
        "description": "Customer dimension table"
      }
    }
  ],
  "total": 342,
  "offset": 0,
  "limit": 50,
  "has_more": true
}
```

#### GET /api/v1/layers/{layer}/metrics

```
GET /api/v1/layers/{layer}/metrics

Path Parameters:
  layer: string (required) - One of: business, semantic, logical, physical

Response: LayerMetrics
Status: 200 OK, 400 Bad Request (invalid layer)
```

**Response Schema:**
```json
{
  "layer": "logical",
  "total_entities": 342,
  "entity_type_counts": [
    {
      "type": "dbt_model",
      "count": 156,
      "documented_count": 150,
      "tested_count": 140
    },
    {
      "type": "dbt_source",
      "count": 45,
      "documented_count": 40,
      "tested_count": 45
    }
  ],
  "documentation_coverage_pct": 84.8,
  "test_coverage_pct": 54.1,
  "avg_age_days": 15.3,
  "oldest_entity_age_days": 180.0,
  "newest_entity_age_days": 0.5,
  "avg_quality_score": 87.5,
  "entities_with_quality_metrics": 156
}
```

#### GET /api/v1/layers/connections

```
GET /api/v1/layers/connections

Response: List[LayerConnection]
Status: 200 OK
```

**Response Schema:**
```json
[
  {
    "from_layer": "business",
    "to_layer": "semantic",
    "relationship_count": 156,
    "source_entity_count": 40,
    "target_entity_count": 89,
    "source_coverage_pct": 85.1,
    "target_coverage_pct": 71.8,
    "relationship_type_counts": {
      "APPLIES_TO": 120,
      "DEFINES": 36
    }
  },
  {
    "from_layer": "semantic",
    "to_layer": "logical",
    "relationship_count": 487,
    "source_entity_count": 118,
    "target_entity_count": 245,
    "source_coverage_pct": 95.2,
    "target_coverage_pct": 71.6,
    "relationship_type_counts": {
      "DEPENDS_ON": 350,
      "DERIVED_FROM": 137
    }
  },
  {
    "from_layer": "logical",
    "to_layer": "physical",
    "relationship_count": 892,
    "source_entity_count": 312,
    "target_entity_count": 89,
    "source_coverage_pct": 91.2,
    "target_coverage_pct": 100.0,
    "relationship_type_counts": {
      "SOURCES_FROM": 156,
      "SAME_AS": 45,
      "WRITES_TO": 691
    }
  }
]
```

#### GET /api/v1/layers/health

```
GET /api/v1/layers/health

Response: LayerHealthResponse
Status: 200 OK
```

**Response Schema:**
```json
{
  "overall_status": "warning",
  "layer_health": {
    "business": "healthy",
    "semantic": "healthy",
    "logical": "healthy",
    "physical": "warning"
  },
  "issues": [
    {
      "severity": "warning",
      "layer": "physical",
      "issue": "Low documentation coverage",
      "metric": "documentation_coverage_pct",
      "value": 76.0,
      "threshold": 80.0
    }
  ],
  "recommendations": [
    "Add descriptions to 24 undocumented tables in physical layer"
  ],
  "metrics": {
    "avg_documentation_coverage": 88.75,
    "avg_test_coverage": 48.75,
    "total_orphans": 5,
    "total_entities": 602
  }
}
```

#### GET /api/v1/layers/orphans

```
GET /api/v1/layers/orphans?layer=logical&limit=50

Query Parameters:
  layer: string (optional) - Filter by layer
  limit: int (default: 50, max: 200)
  offset: int (default: 0)

Response: OrphanReport
Status: 200 OK
```

**Response Schema:**
```json
{
  "total_orphans": 12,
  "orphans_by_layer": {
    "business": 5,
    "semantic": 2,
    "logical": 3,
    "physical": 2
  },
  "orphaned_entities": [
    {
      "entity_id": "glossary:term:undefined_kpi",
      "entity_type": "glossary_term",
      "entity_name": "Undefined KPI",
      "layer": "business",
      "missing_connection_to": "logical"
    }
  ]
}
```

---

## 6. Neo4j Queries

### 6.1 Count Entities per Layer

```cypher
// Count entities by layer and entity type
MATCH (n:Entity)
WHERE n.entity_type IN $entity_types
RETURN
    n.entity_type AS entity_type,
    count(n) AS total_count,
    count(CASE WHEN n.description IS NOT NULL AND n.description <> '' THEN 1 END) AS documented_count,
    count(CASE WHEN EXISTS((n)-[:HAS_TEST|:TESTS]->()) THEN 1 END) AS tested_count
ORDER BY total_count DESC
```

**Parameters:**
```json
{
  "entity_types": ["dbt_model", "dbt_source", "view", "dataform_table"]
}
```

### 6.2 Count Cross-Layer Relationships

```cypher
// Count relationships between two layers
MATCH (source:Entity)-[r]->(target:Entity)
WHERE source.entity_type IN $source_entity_types
  AND target.entity_type IN $target_entity_types
  AND type(r) IN $relationship_types
RETURN
    type(r) AS relationship_type,
    count(r) AS relationship_count,
    count(DISTINCT source) AS unique_sources,
    count(DISTINCT target) AS unique_targets
```

**Parameters:**
```json
{
  "source_entity_types": ["dbt_model", "dbt_source", "view"],
  "target_entity_types": ["table", "column", "dataset"],
  "relationship_types": ["SOURCES_FROM", "SAME_AS", "WRITES_TO", "READS_FROM"]
}
```

### 6.3 Find Orphaned Entities

#### Orphaned Logical Layer Entities (no physical connections)
```cypher
// Find dbt models without physical table connections
MATCH (n:Entity)
WHERE n.entity_type IN ['dbt_model', 'dbt_source', 'view', 'dataform_table']
AND NOT EXISTS {
    MATCH (n)-[:SOURCES_FROM|:SAME_AS|:WRITES_TO|:READS_FROM|:DERIVES_FROM]->(:Entity)
    WHERE (n)-[]->(:Entity {entity_type: 'table'})
       OR (n)-[]->(:Entity {entity_type: 'column'})
       OR (n)-[]->(:Entity {entity_type: 'dataset'})
}
RETURN
    n.canonical_id AS entity_id,
    n.entity_type AS entity_type,
    n.name AS entity_name,
    'logical' AS layer,
    'physical' AS missing_connection_to
LIMIT $limit
```

#### Orphaned Business Layer Entities (no semantic/logical connections)
```cypher
// Find glossary terms not applied to any assets
MATCH (n:Entity)
WHERE n.entity_type IN ['glossary_term', 'glossary_category']
AND NOT EXISTS {
    MATCH (n)-[:APPLIES_TO|:DEFINES]->(:Entity)
}
RETURN
    n.canonical_id AS entity_id,
    n.entity_type AS entity_type,
    n.name AS entity_name,
    'business' AS layer,
    'logical' AS missing_connection_to
LIMIT $limit
```

### 6.4 Calculate Documentation Coverage

```cypher
// Calculate documentation coverage for a layer
MATCH (n:Entity)
WHERE n.entity_type IN $entity_types
WITH
    count(n) AS total,
    count(CASE
        WHEN n.description IS NOT NULL AND n.description <> '' THEN 1
        WHEN n.properties.description IS NOT NULL AND n.properties.description <> '' THEN 1
    END) AS documented
RETURN
    total,
    documented,
    CASE WHEN total > 0 THEN (documented * 100.0 / total) ELSE 0 END AS coverage_pct
```

### 6.5 Calculate Test Coverage

```cypher
// Calculate test coverage for a layer
MATCH (n:Entity)
WHERE n.entity_type IN $entity_types
WITH
    count(n) AS total,
    count(CASE WHEN EXISTS((n)-[:HAS_TEST|:TESTS]->()) THEN 1 END) AS tested
RETURN
    total,
    tested,
    CASE WHEN total > 0 THEN (tested * 100.0 / total) ELSE 0 END AS coverage_pct
```

### 6.6 Calculate Freshness Metrics

```cypher
// Calculate freshness/age metrics for a layer
MATCH (n:Entity)
WHERE n.entity_type IN $entity_types
  AND n.extracted_at IS NOT NULL
WITH
    n,
    duration.between(datetime(n.extracted_at), datetime()).days AS age_days
RETURN
    avg(age_days) AS avg_age_days,
    max(age_days) AS oldest_age_days,
    min(age_days) AS newest_age_days,
    count(n) AS total_entities
```

### 6.7 Calculate Layer Connection Coverage

```cypher
// Calculate source layer coverage (what % of source entities connect to target layer)
MATCH (source:Entity)
WHERE source.entity_type IN $source_entity_types
WITH count(source) AS total_sources
MATCH (connected:Entity)-[r]->(target:Entity)
WHERE connected.entity_type IN $source_entity_types
  AND target.entity_type IN $target_entity_types
  AND type(r) IN $relationship_types
WITH total_sources, count(DISTINCT connected) AS connected_sources
RETURN
    total_sources,
    connected_sources,
    CASE WHEN total_sources > 0
         THEN (connected_sources * 100.0 / total_sources)
         ELSE 0 END AS source_coverage_pct
```

### 6.8 Get Layer Health Metrics

```cypher
// Aggregate health metrics across all layers
MATCH (n:Entity)
WHERE n.entity_type IN $all_entity_types
WITH
    CASE
        WHEN n.entity_type IN $business_types THEN 'business'
        WHEN n.entity_type IN $semantic_types THEN 'semantic'
        WHEN n.entity_type IN $logical_types THEN 'logical'
        WHEN n.entity_type IN $physical_types THEN 'physical'
    END AS layer,
    n
WITH
    layer,
    count(n) AS total,
    count(CASE WHEN n.description IS NOT NULL AND n.description <> '' THEN 1 END) AS documented,
    count(CASE WHEN EXISTS((n)-[:HAS_TEST|:TESTS]->()) THEN 1 END) AS tested
RETURN
    layer,
    total,
    CASE WHEN total > 0 THEN (documented * 100.0 / total) ELSE 0 END AS doc_coverage,
    CASE WHEN total > 0 THEN (tested * 100.0 / total) ELSE 0 END AS test_coverage
ORDER BY
    CASE layer
        WHEN 'business' THEN 1
        WHEN 'semantic' THEN 2
        WHEN 'logical' THEN 3
        WHEN 'physical' THEN 4
    END
```

### 6.9 Create Indexes for Performance

```cypher
// Index on entity_type for layer queries
CREATE INDEX entity_type_idx IF NOT EXISTS
FOR (n:Entity) ON (n.entity_type);

// Index on extracted_at for freshness queries
CREATE INDEX entity_extracted_at_idx IF NOT EXISTS
FOR (n:Entity) ON (n.extracted_at);

// Composite index for layer + documented queries
CREATE INDEX entity_type_description_idx IF NOT EXISTS
FOR (n:Entity) ON (n.entity_type, n.description);
```

---

## 7. Dashboard Wireframe (ASCII)

### 7.1 Main Overview Dashboard

```
+==============================================================================+
|                         LAYER OVERVIEW DASHBOARD                              |
+==============================================================================+

+-------------------+-------------------+-------------------+-------------------+
|     BUSINESS      |     SEMANTIC      |      LOGICAL      |     PHYSICAL      |
|      Layer        |       Layer       |       Layer       |       Layer       |
+-------------------+-------------------+-------------------+-------------------+
|                   |                   |                   |                   |
|     47 Terms      |    124 Measures   |    342 Models     |     89 Tables     |
|                   |                   |                   |                   |
|   [=========] 94% |   [========-] 87% |   [=========] 98% |   [======--] 76%  |
|   Documented      |   Documented      |   Documented      |   Documented      |
|                   |                   |                   |                   |
|   [---------]  0% |   [======--] 65%  |   [========-] 85% |   [====----] 45%  |
|   Tested          |   Tested          |   Tested          |   Tested          |
|                   |                   |                   |                   |
|   [HEALTHY]       |   [HEALTHY]       |   [HEALTHY]       |   [WARNING]       |
+-------------------+-------------------+-------------------+-------------------+
         |                   |                   |                   |
         |    156 links      |    487 links      |    892 links      |
         |    85% coverage   |    95% coverage   |    91% coverage   |
         +--------->---------+--------->---------+--------->---------+

+==============================================================================+
|                           CROSS-LAYER CONNECTIONS                             |
+==============================================================================+
| Business -> Semantic  |  156 relationships  |  85.1% -> 71.8%  | [View]      |
| Semantic -> Logical   |  487 relationships  |  95.2% -> 71.6%  | [View]      |
| Logical  -> Physical  |  892 relationships  |  91.2% -> 100%   | [View]      |
+----------------------+--------------------+------------------+--------------+

+==============================================================================+
|                              HEALTH SUMMARY                                   |
+==============================================================================+
| [!] WARNING: Physical layer documentation coverage below 80% (76%)            |
| [i] INFO: 5 orphaned entities detected across layers                          |
+------------------------------------------------------------------------------+
| Recommendations:                                                              |
|   - Add descriptions to 24 undocumented tables in physical layer             |
|   - Review 3 orphaned dbt models without physical table sources              |
+==============================================================================+
```

### 7.2 Layer Detail View

```
+==============================================================================+
|                         LOGICAL LAYER DETAILS                                 |
+==============================================================================+

+-------------------------+---------------------------------------------------+
| Total Entities          | 342                                               |
| Documentation Coverage  | 98.0%  [===================-]                     |
| Test Coverage           | 85.0%  [================---]                      |
| Average Age             | 15.3 days                                         |
| Quality Score           | 87.5 / 100                                        |
+-------------------------+---------------------------------------------------+

ENTITY TYPE BREAKDOWN
+--------------------+-------+------------+--------+
| Entity Type        | Count | Documented | Tested |
+--------------------+-------+------------+--------+
| dbt_model          |   156 |    150 96% |  140 90% |
| dbt_source         |    45 |     40 89% |   45 100% |
| view               |   141 |    100 71% |    0  0% |
+--------------------+-------+------------+--------+

CONNECTIONS
+----------------------+-------+-------------------+
| Direction            | Count | Coverage          |
+----------------------+-------+-------------------+
| <- From Semantic     |   487 | 71.6% of Logical  |
| -> To Physical       |   892 | 91.2% of Logical  |
+----------------------+-------+-------------------+

ORPHANED ENTITIES (3)
+--------------------------------+-------------+----------------------------+
| Entity                         | Type        | Missing Connection         |
+--------------------------------+-------------+----------------------------+
| dbt:project.models.orphan_a    | dbt_model   | No physical table source   |
| dbt:project.models.orphan_b    | dbt_model   | No physical table source   |
| view:analytics.unused_view     | view        | No physical table source   |
+--------------------------------+-------------+----------------------------+
```

### 7.3 Connection Flow Diagram

```
                    BUSINESS LAYER
                         |
    +--------------------+--------------------+
    |     47 Terms       |     5 orphans     |
    +--------------------+--------------------+
                         |
                     APPLIES_TO (120)
                     DEFINES (36)
                         |
                         v
                    SEMANTIC LAYER
                         |
    +--------------------+--------------------+
    |    124 Measures    |     2 orphans     |
    +--------------------+--------------------+
                         |
                     DEPENDS_ON (350)
                     DERIVED_FROM (137)
                         |
                         v
                     LOGICAL LAYER
                         |
    +--------------------+--------------------+
    |    342 Models      |     3 orphans     |
    +--------------------+--------------------+
                         |
                     SOURCES_FROM (156)
                     SAME_AS (45)
                     WRITES_TO (691)
                         |
                         v
                    PHYSICAL LAYER
                         |
    +--------------------+--------------------+
    |     89 Tables      |     2 orphans     |
    +--------------------+--------------------+
```

---

## 8. Implementation

### 8.1 Project Structure

```
knowledge_extraction/
├── layers/                         # NEW: Layer classification module
│   ├── __init__.py
│   ├── classifier.py              # Layer classification logic
│   ├── metrics.py                 # Layer metrics calculator
│   ├── connections.py             # Cross-layer connection analyzer
│   └── models.py                  # Pydantic models for layers
│
├── api/
│   ├── models/
│   │   └── layer_responses.py     # NEW: Layer API response models
│   │
│   ├── routers/
│   │   └── layers.py              # NEW: Layer API endpoints
│   │
│   ├── services/
│   │   └── layer_service.py       # NEW: Layer business logic
│   │
│   └── repositories/
│       └── layer_repository.py    # NEW: Layer data access
│
tests/
└── api/
    ├── unit/
    │   ├── test_layer_classifier.py
    │   ├── test_layer_metrics.py
    │   └── test_layer_service.py
    │
    └── integration/
        └── test_layer_endpoints.py
```

### 8.2 File Descriptions

| File | Purpose | Lines (Est.) |
|------|---------|-------------|
| `layers/classifier.py` | Layer classification logic and entity type mapping | 80 |
| `layers/metrics.py` | Metrics calculation for each layer | 150 |
| `layers/connections.py` | Cross-layer connection analysis | 120 |
| `layers/models.py` | Pydantic models for layer data | 200 |
| `api/models/layer_responses.py` | API response models | 150 |
| `api/routers/layers.py` | FastAPI route handlers | 180 |
| `api/services/layer_service.py` | Business logic orchestration | 200 |
| `api/repositories/layer_repository.py` | Neo4j query execution | 250 |

### 8.3 Implementation Order

1. **Phase 1: Core Models and Classification**
   - `layers/models.py` - Define all data models
   - `layers/classifier.py` - Implement layer classification
   - Tests for classifier

2. **Phase 2: Repository and Queries**
   - `api/repositories/layer_repository.py` - Neo4j queries
   - Integration tests with test data

3. **Phase 3: Metrics and Connections**
   - `layers/metrics.py` - Metrics calculation
   - `layers/connections.py` - Connection analysis
   - Unit tests

4. **Phase 4: API Layer**
   - `api/models/layer_responses.py` - Response models
   - `api/services/layer_service.py` - Service layer
   - `api/routers/layers.py` - Route handlers
   - Integration tests

### 8.4 Router Implementation

```python
# knowledge_extraction/api/routers/layers.py

from fastapi import APIRouter, HTTPException, Query, Path
from typing import Optional
from knowledge_extraction.api.services.layer_service import LayerService
from knowledge_extraction.api.models.layer_responses import (
    LayerOverviewResponse,
    PaginatedLayerEntitiesResponse,
    LayerHealthResponse,
)
from knowledge_extraction.layers.models import LayerMetrics, LayerConnection, OrphanReport
from knowledge_extraction.layers.classifier import Layer
from knowledge_extraction.api.dependencies import StorageDep

router = APIRouter()


@router.get("/overview", response_model=LayerOverviewResponse)
async def get_layer_overview(
    storage: StorageDep,
) -> LayerOverviewResponse:
    """
    Get complete layer overview with metrics and connections.

    Returns a summary of all four architectural layers including:
    - Entity counts and metrics per layer
    - Cross-layer connection statistics
    - Overall health assessment
    """
    service = LayerService(storage)
    return await service.get_overview()


@router.get("/{layer}/entities", response_model=PaginatedLayerEntitiesResponse)
async def get_layer_entities(
    layer: str = Path(..., description="Layer name: business, semantic, logical, physical"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    entity_type: Optional[str] = Query(None, description="Filter by entity type"),
    sort_by: str = Query("name", description="Sort field"),
    sort_order: str = Query("asc", regex="^(asc|desc)$"),
    storage: StorageDep = None,
) -> PaginatedLayerEntitiesResponse:
    """
    Get paginated list of entities in a specific layer.

    - **layer**: One of: business, semantic, logical, physical
    - **limit**: Max items per page (1-100)
    - **offset**: Number of items to skip
    - **entity_type**: Filter by specific entity type
    """
    try:
        layer_enum = Layer(layer.lower())
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid layer: {layer}. Must be one of: business, semantic, logical, physical"
        )

    service = LayerService(storage)
    return await service.get_layer_entities(
        layer=layer_enum,
        limit=limit,
        offset=offset,
        entity_type=entity_type,
        sort_by=sort_by,
        sort_order=sort_order,
    )


@router.get("/{layer}/metrics", response_model=LayerMetrics)
async def get_layer_metrics(
    layer: str = Path(..., description="Layer name: business, semantic, logical, physical"),
    storage: StorageDep = None,
) -> LayerMetrics:
    """
    Get detailed metrics for a specific layer.

    Includes entity counts by type, documentation coverage,
    test coverage, freshness metrics, and quality scores.
    """
    try:
        layer_enum = Layer(layer.lower())
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid layer: {layer}. Must be one of: business, semantic, logical, physical"
        )

    service = LayerService(storage)
    return await service.get_layer_metrics(layer_enum)


@router.get("/connections", response_model=list[LayerConnection])
async def get_layer_connections(
    storage: StorageDep,
) -> list[LayerConnection]:
    """
    Get cross-layer connection statistics.

    Returns relationship counts and coverage percentages
    between adjacent layers.
    """
    service = LayerService(storage)
    return await service.get_all_connections()


@router.get("/health", response_model=LayerHealthResponse)
async def get_layer_health(
    storage: StorageDep,
) -> LayerHealthResponse:
    """
    Get overall layer health assessment.

    Evaluates documentation coverage, test coverage,
    orphaned entities, and other health indicators.
    """
    service = LayerService(storage)
    return await service.get_health()


@router.get("/orphans", response_model=OrphanReport)
async def get_orphaned_entities(
    layer: Optional[str] = Query(None, description="Filter by layer"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    storage: StorageDep = None,
) -> OrphanReport:
    """
    Get report of orphaned entities without expected connections.

    Orphaned entities are those missing connections to adjacent layers,
    indicating incomplete integration in the data architecture.
    """
    layer_enum = None
    if layer:
        try:
            layer_enum = Layer(layer.lower())
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid layer: {layer}. Must be one of: business, semantic, logical, physical"
            )

    service = LayerService(storage)
    return await service.get_orphan_report(layer=layer_enum, limit=limit, offset=offset)
```

---

## 9. Testing Strategy

### 9.1 Unit Tests

#### Test Layer Classifier
```python
# tests/api/unit/test_layer_classifier.py

import pytest
from knowledge_extraction.layers.classifier import LayerClassifier, Layer
from knowledge_extraction.core.models import EntityType


class TestLayerClassifier:

    def test_business_layer_entities(self):
        """Test that business entities are correctly classified."""
        assert LayerClassifier.get_layer(EntityType.GLOSSARY_TERM.value) == Layer.BUSINESS
        assert LayerClassifier.get_layer(EntityType.GLOSSARY_CATEGORY.value) == Layer.BUSINESS
        assert LayerClassifier.get_layer(EntityType.GLOSSARY.value) == Layer.BUSINESS

    def test_semantic_layer_entities(self):
        """Test that semantic entities are correctly classified."""
        assert LayerClassifier.get_layer(EntityType.DBT_EXPOSURE.value) == Layer.SEMANTIC

    def test_logical_layer_entities(self):
        """Test that logical entities are correctly classified."""
        assert LayerClassifier.get_layer(EntityType.DBT_MODEL.value) == Layer.LOGICAL
        assert LayerClassifier.get_layer(EntityType.DBT_SOURCE.value) == Layer.LOGICAL
        assert LayerClassifier.get_layer(EntityType.VIEW.value) == Layer.LOGICAL
        assert LayerClassifier.get_layer(EntityType.DATAFORM_TABLE.value) == Layer.LOGICAL

    def test_physical_layer_entities(self):
        """Test that physical entities are correctly classified."""
        assert LayerClassifier.get_layer(EntityType.TABLE.value) == Layer.PHYSICAL
        assert LayerClassifier.get_layer(EntityType.COLUMN.value) == Layer.PHYSICAL
        assert LayerClassifier.get_layer(EntityType.DATASET.value) == Layer.PHYSICAL

    def test_unknown_entity_defaults_to_physical(self):
        """Test that unknown entity types default to physical layer."""
        assert LayerClassifier.get_layer("unknown_type") == Layer.PHYSICAL

    def test_get_entity_types_for_layer(self):
        """Test retrieving all entity types for a layer."""
        logical_types = LayerClassifier.get_entity_types_for_layer(Layer.LOGICAL)
        assert EntityType.DBT_MODEL.value in logical_types
        assert EntityType.TABLE.value not in logical_types

    def test_get_main_layers_excludes_metadata(self):
        """Test that main layers don't include metadata layer."""
        main_layers = LayerClassifier.get_main_layers()
        assert Layer.METADATA not in main_layers
        assert len(main_layers) == 4
```

#### Test Layer Metrics
```python
# tests/api/unit/test_layer_metrics.py

import pytest
from unittest.mock import AsyncMock, Mock
from knowledge_extraction.layers.metrics import LayerMetricsCalculator
from knowledge_extraction.layers.classifier import Layer


class TestLayerMetricsCalculator:

    @pytest.fixture
    def mock_storage(self):
        storage = Mock()
        storage.execute_query = AsyncMock()
        return storage

    @pytest.fixture
    def calculator(self, mock_storage):
        return LayerMetricsCalculator(mock_storage)

    @pytest.mark.asyncio
    async def test_calculate_layer_metrics_returns_valid_structure(
        self, calculator, mock_storage
    ):
        """Test that metrics calculation returns proper structure."""
        # Mock query responses
        mock_storage.execute_query.side_effect = [
            # Entity type counts
            [{"entity_type": "dbt_model", "total_count": 100, "documented_count": 90, "tested_count": 80}],
            # Documentation coverage
            [{"total": 100, "documented": 90, "coverage_pct": 90.0}],
            # Test coverage
            [{"total": 100, "tested": 80, "coverage_pct": 80.0}],
            # Freshness
            [{"avg_age_days": 15.0, "oldest_age_days": 180.0, "newest_age_days": 0.5}],
            # Quality
            [{"avg_score": 85.0, "count_with_metrics": 50}],
        ]

        metrics = await calculator.calculate_layer_metrics(Layer.LOGICAL)

        assert metrics.layer == "logical"
        assert metrics.total_entities == 100
        assert metrics.documentation_coverage_pct == 90.0
        assert metrics.test_coverage_pct == 80.0
```

### 9.2 Integration Tests

```python
# tests/api/integration/test_layer_endpoints.py

import pytest
from httpx import AsyncClient
from knowledge_extraction.api.main import app


@pytest.mark.asyncio
@pytest.mark.integration
class TestLayerEndpoints:

    async def test_get_layer_overview(self):
        """Test GET /api/v1/layers/overview returns valid response."""
        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/api/v1/layers/overview")

        assert response.status_code == 200
        data = response.json()

        assert "layers" in data
        assert "connections" in data
        assert "health" in data
        assert len(data["layers"]) == 4

    async def test_get_layer_entities_with_valid_layer(self):
        """Test GET /api/v1/layers/{layer}/entities with valid layer."""
        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/api/v1/layers/logical/entities?limit=10")

        assert response.status_code == 200
        data = response.json()

        assert data["layer"] == "logical"
        assert "entities" in data
        assert "total" in data

    async def test_get_layer_entities_with_invalid_layer(self):
        """Test GET /api/v1/layers/{layer}/entities with invalid layer returns 400."""
        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/api/v1/layers/invalid/entities")

        assert response.status_code == 400

    async def test_get_layer_metrics(self):
        """Test GET /api/v1/layers/{layer}/metrics returns metrics."""
        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/api/v1/layers/physical/metrics")

        assert response.status_code == 200
        data = response.json()

        assert data["layer"] == "physical"
        assert "total_entities" in data
        assert "documentation_coverage_pct" in data

    async def test_get_layer_connections(self):
        """Test GET /api/v1/layers/connections returns connections."""
        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/api/v1/layers/connections")

        assert response.status_code == 200
        data = response.json()

        assert isinstance(data, list)
        # Should have 3 connections: business->semantic, semantic->logical, logical->physical
        assert len(data) == 3

    async def test_get_layer_health(self):
        """Test GET /api/v1/layers/health returns health assessment."""
        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/api/v1/layers/health")

        assert response.status_code == 200
        data = response.json()

        assert "overall_status" in data
        assert "layer_health" in data
        assert "issues" in data

    async def test_get_orphaned_entities(self):
        """Test GET /api/v1/layers/orphans returns orphan report."""
        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/api/v1/layers/orphans")

        assert response.status_code == 200
        data = response.json()

        assert "total_orphans" in data
        assert "orphans_by_layer" in data
        assert "orphaned_entities" in data
```

---

## 10. Performance Considerations

### 10.1 Performance Targets

| Operation | Target | Notes |
|-----------|--------|-------|
| Layer overview | <1s | Cached for 60 seconds |
| Layer entities (50 items) | <500ms | With pagination |
| Layer metrics | <500ms | Per layer |
| Connections | <500ms | All layer pairs |
| Health check | <1s | Aggregate calculation |
| Orphan report | <2s | Full scan |

### 10.2 Caching Strategy

```python
# Cache configuration for layer metrics
LAYER_CACHE_CONFIG = {
    "overview": {
        "ttl_seconds": 60,
        "key_prefix": "layer_overview"
    },
    "metrics": {
        "ttl_seconds": 60,
        "key_prefix": "layer_metrics"
    },
    "connections": {
        "ttl_seconds": 60,
        "key_prefix": "layer_connections"
    },
    "health": {
        "ttl_seconds": 30,
        "key_prefix": "layer_health"
    }
}
```

### 10.3 Query Optimization

1. **Use indexes**: Entity type index for layer filtering
2. **Parallel queries**: Execute layer metrics in parallel using `asyncio.gather()`
3. **Limit depth**: Orphan detection limited to direct relationships
4. **Pagination**: All entity lists paginated with reasonable defaults

---

## 11. Success Criteria

### 11.1 Functional Requirements

- [ ] Layer overview endpoint returns all four layers with metrics
- [ ] Each layer correctly classifies its entity types
- [ ] Cross-layer connections are accurately counted
- [ ] Orphaned entities are identified for each layer
- [ ] Health status reflects documentation and test coverage thresholds
- [ ] All endpoints support proper error handling

### 11.2 Performance Requirements

- [ ] Layer overview response time < 1 second
- [ ] Individual layer metrics response time < 500ms
- [ ] Supports graphs with 10,000+ entities

### 11.3 Quality Requirements

- [ ] >80% unit test coverage
- [ ] Integration tests for all endpoints
- [ ] OpenAPI documentation complete
- [ ] Pydantic validation on all inputs/outputs

---

## 12. Future Enhancements

### Phase 2 Features
- Real-time layer statistics via WebSocket
- Drill-down from layer to individual entities
- Historical trend tracking for metrics

### Phase 3 Features
- Custom layer definitions
- Layer comparison across environments
- Automated health alerts

---

## 13. Appendices

### A. Entity Type Reference

| Entity Type | Layer | Description |
|-------------|-------|-------------|
| GLOSSARY | Business | Business glossary container |
| GLOSSARY_CATEGORY | Business | Business domain category |
| GLOSSARY_TERM | Business | Business term definition |
| DBT_EXPOSURE | Semantic | dbt exposure definition |
| DBT_MODEL | Logical | dbt transformation model |
| DBT_SOURCE | Logical | dbt source definition |
| DBT_SEED | Logical | dbt seed data |
| DBT_SNAPSHOT | Logical | dbt snapshot |
| DBT_TEST | Logical | dbt test |
| DBT_MACRO | Logical | dbt macro |
| VIEW | Logical | Database view |
| DATAFORM_TABLE | Logical | Dataform table |
| DATAFORM_ASSERTION | Logical | Dataform assertion |
| DATAFORM_OPERATION | Logical | Dataform operation |
| DATAFORM_DECLARATION | Logical | Dataform declaration |
| DATAFORM_WORKFLOW | Logical | Dataform workflow |
| DATAFORM_REPOSITORY | Logical | Dataform repository |
| DATASET | Physical | BigQuery dataset |
| TABLE | Physical | Database table |
| COLUMN | Physical | Table column |
| GCS_BUCKET | Physical | Cloud storage bucket |
| GCS_FILE | Physical | Cloud storage file |
| DATABASE | Physical | Database |
| SCHEMA | Physical | Database schema |
| FILE | Physical | Generic file |
| ENTRY_GROUP | Physical | Dataplex entry group |
| CATALOG_ENTRY | Physical | Dataplex catalog entry |

### B. Relationship Type Reference

| Relationship | From Layer | To Layer | Description |
|--------------|------------|----------|-------------|
| APPLIES_TO | Business | Any | Term applies to asset |
| DEFINES | Business | Any | Term defines asset |
| DEPENDS_ON | Semantic/Logical | Logical | Model dependencies |
| DERIVED_FROM | Any | Any | Data derivation |
| SOURCES_FROM | Logical | Physical | Model sources |
| SAME_AS | Logical | Physical | Identity relationship |
| WRITES_TO | Logical | Physical | Write operation |
| READS_FROM | Logical | Physical | Read operation |

---

**Document Version**: 1.0
**Last Updated**: 2026-01-10
**Estimated Implementation Effort**: 25-30 hours
**Status**: Ready for Review
