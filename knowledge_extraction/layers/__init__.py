"""
Layer Classification Module for the Knowledge Extraction Platform.

This module implements a four-layer architecture for classifying entities
in the knowledge graph:

1. **Business Layer**: Business glossary terms, categories, and definitions
2. **Semantic Layer**: Metrics, exposures, and semantic models
3. **Logical Layer**: dbt models, sources, Dataform tables (transformation logic)
4. **Physical Layer**: BigQuery tables, columns, datasets, GCS buckets

Additionally, a cross-cutting **Metadata Layer** contains supporting entities
like tags, policies, and quality metrics.

The layer architecture enables:
- Organized exploration of the knowledge graph
- Clear separation of business and technical concepts
- Layer-based metrics and health scoring
- Cross-layer relationship analysis

Example:
    >>> from knowledge_extraction.layers import LayerClassifier, Layer
    >>> classifier = LayerClassifier()
    >>> layer = classifier.classify_entity_type("glossary_term")
    >>> print(layer)
    Layer.BUSINESS
"""

from .models import (
    Layer,
    EntityTypeCounts,
    LayerMetrics,
    LayerConnection,
    OrphanedEntity,
    OrphanReport,
    LayerOverview,
    LayerHealth,
    CrossLayerRelationship,
    ENTITY_TYPE_TO_LAYER,
    CROSS_LAYER_RELATIONSHIP_TYPES,
)
from .classifier import LayerClassifier
from .metrics import LayerMetricsCalculator

__all__ = [
    # Enums and constants
    "Layer",
    "ENTITY_TYPE_TO_LAYER",
    "CROSS_LAYER_RELATIONSHIP_TYPES",
    # Models
    "EntityTypeCounts",
    "LayerMetrics",
    "LayerConnection",
    "OrphanedEntity",
    "OrphanReport",
    "LayerOverview",
    "LayerHealth",
    "CrossLayerRelationship",
    # Classes
    "LayerClassifier",
    "LayerMetricsCalculator",
]
