"""
Layer Classifier for Entity Classification.

This module provides the LayerClassifier class that determines which layer
an entity belongs to based on its type.

The classification follows a deterministic mapping from entity types to layers:
- Business Layer: glossary, glossary_term, glossary_category
- Semantic Layer: dbt_exposure, dbt_metric
- Logical Layer: dbt_model, dbt_source, dataform_table, view, etc.
- Physical Layer: table, column, dataset, gcs_bucket, etc.
- Metadata Layer: tag, policy, assertion, process, etc.
"""

from typing import Dict, List, Optional, Set, Tuple
from collections import defaultdict

from .models import Layer, ENTITY_TYPE_TO_LAYER
from ..utils.logging import get_logger


class LayerClassifier:
    """
    Classifies entities into architectural layers.

    The classifier provides:
    - Entity type to layer classification
    - Batch classification of multiple entities
    - Statistics about unknown/unclassified entity types
    - Custom mapping overrides

    Example:
        >>> classifier = LayerClassifier()
        >>> layer = classifier.classify_entity_type("glossary_term")
        >>> print(layer)
        Layer.BUSINESS

        >>> entities = [{"type": "table"}, {"type": "dbt_model"}]
        >>> results = classifier.classify_entities(entities)
        >>> print(results)
        {"table": Layer.PHYSICAL, "dbt_model": Layer.LOGICAL}
    """

    def __init__(self, custom_mappings: Optional[Dict[str, Layer]] = None):
        """
        Initialize the layer classifier.

        Args:
            custom_mappings: Optional dict of custom entity_type -> Layer mappings
                            These override the default mappings.
        """
        self._logger = get_logger(__name__)
        self._mappings = dict(ENTITY_TYPE_TO_LAYER)

        # Apply custom mappings
        if custom_mappings:
            self._mappings.update(custom_mappings)
            self._logger.info(f"Applied {len(custom_mappings)} custom layer mappings")

        # Track unknown types encountered
        self._unknown_types: Set[str] = set()

    def classify_entity_type(self, entity_type: str) -> Optional[Layer]:
        """
        Classify an entity type to its corresponding layer.

        Args:
            entity_type: The entity type string (e.g., "table", "dbt_model")

        Returns:
            The Layer enum value, or None if type is unknown
        """
        # Normalize the type (lowercase, strip whitespace)
        normalized_type = entity_type.lower().strip()

        layer = self._mappings.get(normalized_type)

        if layer is None:
            self._unknown_types.add(entity_type)
            self._logger.debug(f"Unknown entity type: {entity_type}")

        return layer

    def classify_entity(self, entity: Dict) -> Optional[Layer]:
        """
        Classify an entity dict to its corresponding layer.

        Args:
            entity: Entity dict with at least a 'type' or 'entity_type' key

        Returns:
            The Layer enum value, or None if type is unknown
        """
        entity_type = entity.get("type") or entity.get("entity_type")
        if not entity_type:
            self._logger.warning("Entity missing type field")
            return None

        return self.classify_entity_type(entity_type)

    def classify_entities(
        self,
        entities: List[Dict],
        include_unknown: bool = False
    ) -> Dict[str, List[Dict]]:
        """
        Classify multiple entities and group by layer.

        Args:
            entities: List of entity dicts with 'type' or 'entity_type' keys
            include_unknown: If True, includes an "unknown" key for unclassified entities

        Returns:
            Dict mapping layer name to list of entities in that layer
        """
        result: Dict[str, List[Dict]] = defaultdict(list)

        for entity in entities:
            layer = self.classify_entity(entity)

            if layer:
                result[layer.value].append(entity)
            elif include_unknown:
                result["unknown"].append(entity)

        return dict(result)

    def get_layer_entity_types(self, layer: Layer) -> List[str]:
        """
        Get all entity types that belong to a specific layer.

        Args:
            layer: The Layer to get entity types for

        Returns:
            List of entity type strings that belong to this layer
        """
        return [
            entity_type
            for entity_type, entity_layer in self._mappings.items()
            if entity_layer == layer
        ]

    def get_all_layers(self) -> List[Layer]:
        """
        Get all available layers.

        Returns:
            List of all Layer enum values
        """
        return list(Layer)

    def get_layer_for_relationship(
        self,
        source_type: str,
        target_type: str,
        relationship_type: str
    ) -> Tuple[Optional[Layer], Optional[Layer]]:
        """
        Get source and target layers for a relationship.

        Args:
            source_type: Source entity type
            target_type: Target entity type
            relationship_type: The relationship type

        Returns:
            Tuple of (source_layer, target_layer), either may be None
        """
        source_layer = self.classify_entity_type(source_type)
        target_layer = self.classify_entity_type(target_type)

        return source_layer, target_layer

    def is_cross_layer_relationship(
        self,
        source_type: str,
        target_type: str
    ) -> bool:
        """
        Check if a relationship crosses layer boundaries.

        Args:
            source_type: Source entity type
            target_type: Target entity type

        Returns:
            True if the relationship spans different layers
        """
        source_layer = self.classify_entity_type(source_type)
        target_layer = self.classify_entity_type(target_type)

        if source_layer is None or target_layer is None:
            return False

        return source_layer != target_layer

    def is_intra_layer_relationship(
        self,
        source_type: str,
        target_type: str
    ) -> bool:
        """
        Check if a relationship is within the same layer.

        Args:
            source_type: Source entity type
            target_type: Target entity type

        Returns:
            True if both entities are in the same layer
        """
        source_layer = self.classify_entity_type(source_type)
        target_layer = self.classify_entity_type(target_type)

        if source_layer is None or target_layer is None:
            return False

        return source_layer == target_layer

    def get_unknown_types(self) -> Set[str]:
        """
        Get entity types that couldn't be classified.

        Returns:
            Set of unknown entity type strings
        """
        return self._unknown_types.copy()

    def add_custom_mapping(self, entity_type: str, layer: Layer) -> None:
        """
        Add a custom entity type to layer mapping.

        Args:
            entity_type: The entity type to map
            layer: The layer to map it to
        """
        normalized_type = entity_type.lower().strip()
        self._mappings[normalized_type] = layer
        self._logger.info(f"Added mapping: {entity_type} -> {layer.value}")

        # Remove from unknown if it was there
        self._unknown_types.discard(entity_type)

    def get_mapping_summary(self) -> Dict[str, List[str]]:
        """
        Get a summary of all entity type to layer mappings.

        Returns:
            Dict mapping layer name to list of entity types
        """
        summary: Dict[str, List[str]] = defaultdict(list)

        for entity_type, layer in self._mappings.items():
            summary[layer.value].append(entity_type)

        # Sort entity types within each layer
        return {layer: sorted(types) for layer, types in summary.items()}

    def validate_mapping_coverage(self, entity_types: List[str]) -> Dict[str, List[str]]:
        """
        Validate that all provided entity types have mappings.

        Args:
            entity_types: List of entity types to check

        Returns:
            Dict with 'mapped' and 'unmapped' lists
        """
        mapped = []
        unmapped = []

        for entity_type in entity_types:
            if self.classify_entity_type(entity_type):
                mapped.append(entity_type)
            else:
                unmapped.append(entity_type)

        return {
            "mapped": mapped,
            "unmapped": unmapped
        }
