"""
Core data models for knowledge extraction.

This module defines the fundamental data structures used throughout the knowledge
extraction platform, including entities, relationships, and metadata.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional
from enum import Enum
import json


class EntityType(str, Enum):
    """Standard entity types across all extractors."""

    # BigQuery entities
    DATASET = "dataset"
    TABLE = "table"
    VIEW = "view"
    COLUMN = "column"

    # dbt entities
    DBT_MODEL = "dbt_model"
    DBT_SOURCE = "dbt_source"
    DBT_SEED = "dbt_seed"
    DBT_SNAPSHOT = "dbt_snapshot"
    DBT_TEST = "dbt_test"

    # Dataplex entities
    PROCESS = "process"
    JOB = "job"
    QUERY = "query"

    # Generic entities
    FILE = "file"
    SCHEMA = "schema"
    DATABASE = "database"


class RelationshipType(str, Enum):
    """Standard relationship types across all extractors."""

    # Hierarchical relationships
    CONTAINS = "CONTAINS"
    PART_OF = "PART_OF"
    HAS_COLUMN = "HAS_COLUMN"

    # Lineage relationships
    DERIVES_FROM = "DERIVES_FROM"
    DEPENDS_ON = "DEPENDS_ON"
    SOURCES_FROM = "SOURCES_FROM"
    TRANSFORMS_TO = "TRANSFORMS_TO"

    # Data flow relationships
    READS_FROM = "READS_FROM"
    WRITES_TO = "WRITES_TO"

    # Reference relationships
    REFERENCES = "REFERENCES"
    FOREIGN_KEY = "FOREIGN_KEY"

    # dbt specific
    HAS_TEST = "HAS_TEST"
    TESTS = "TESTS"

    # Process relationships
    EXECUTES = "EXECUTES"
    PRODUCED_BY = "PRODUCED_BY"


@dataclass
class ExtractedEntity:
    """
    Represents an entity extracted from a knowledge source.

    Entities are the nodes in the knowledge graph. They can represent tables,
    columns, models, processes, or any other meaningful object.

    Attributes:
        id: Unique identifier for the entity (should be globally unique)
        type: Type of the entity (from EntityType enum or custom string)
        source_plugin: Name of the plugin that extracted this entity
        properties: Dict of entity properties (flexible schema)
        metadata: Dict of metadata about the extraction process

    Example:
        >>> entity = ExtractedEntity(
        ...     id="bigquery:project.dataset.table",
        ...     type=EntityType.TABLE,
        ...     source_plugin="BigQueryExtractor",
        ...     properties={
        ...         "name": "users",
        ...         "row_count": 1000000,
        ...         "size_bytes": 50000000
        ...     },
        ...     metadata={
        ...         "extraction_timestamp": "2024-01-01T00:00:00Z",
        ...         "schema": "public"
        ...     }
        ... )
    """

    id: str
    type: str
    source_plugin: str
    properties: Dict[str, Any]
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        """Validate entity after initialization."""
        self.validate()

        # Add extraction timestamp if not present
        if "extraction_timestamp" not in self.metadata:
            self.metadata["extraction_timestamp"] = datetime.now().isoformat()

    def validate(self) -> None:
        """
        Validate entity data.

        Raises:
            ValueError: If entity data is invalid
        """
        if not self.id:
            raise ValueError("Entity id cannot be empty")

        if not self.type:
            raise ValueError("Entity type cannot be empty")

        if not self.source_plugin:
            raise ValueError("Entity source_plugin cannot be empty")

        if not isinstance(self.properties, dict):
            raise ValueError("Entity properties must be a dictionary")

        if not isinstance(self.metadata, dict):
            raise ValueError("Entity metadata must be a dictionary")

    def to_dict(self) -> Dict[str, Any]:
        """
        Convert entity to dictionary representation.

        Returns:
            Dict representation of the entity
        """
        return {
            "id": self.id,
            "type": self.type,
            "source_plugin": self.source_plugin,
            "properties": self.properties,
            "metadata": self.metadata,
        }

    def to_json(self) -> str:
        """
        Convert entity to JSON string.

        Returns:
            JSON string representation of the entity
        """
        return json.dumps(self.to_dict(), indent=2, default=str)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ExtractedEntity":
        """
        Create entity from dictionary.

        Args:
            data: Dictionary containing entity data

        Returns:
            ExtractedEntity instance
        """
        return cls(
            id=data["id"],
            type=data["type"],
            source_plugin=data["source_plugin"],
            properties=data.get("properties", {}),
            metadata=data.get("metadata", {}),
        )

    def __eq__(self, other: object) -> bool:
        """Compare entities by ID."""
        if not isinstance(other, ExtractedEntity):
            return False
        return self.id == other.id

    def __hash__(self) -> int:
        """Hash entity by ID."""
        return hash(self.id)

    def __repr__(self) -> str:
        """String representation of entity."""
        return f"ExtractedEntity(id='{self.id}', type='{self.type}')"


@dataclass
class ExtractedRelationship:
    """
    Represents a relationship between two entities.

    Relationships are the edges in the knowledge graph. They connect entities
    and describe how they relate to each other.

    Attributes:
        source_id: ID of the source entity
        target_id: ID of the target entity
        type: Type of the relationship (from RelationshipType enum or custom string)
        properties: Dict of relationship properties
        confidence: Confidence score for this relationship (0.0 to 1.0)

    Example:
        >>> rel = ExtractedRelationship(
        ...     source_id="bigquery:project.dataset.table",
        ...     target_id="bigquery:project.dataset.table.column",
        ...     type=RelationshipType.HAS_COLUMN,
        ...     properties={"ordinal_position": 1},
        ...     confidence=1.0
        ... )
    """

    source_id: str
    target_id: str
    type: str
    properties: Dict[str, Any] = field(default_factory=dict)
    confidence: float = 1.0

    def __post_init__(self) -> None:
        """Validate relationship after initialization."""
        self.validate()

    def validate(self) -> None:
        """
        Validate relationship data.

        Raises:
            ValueError: If relationship data is invalid
        """
        if not self.source_id:
            raise ValueError("Relationship source_id cannot be empty")

        if not self.target_id:
            raise ValueError("Relationship target_id cannot be empty")

        if self.source_id == self.target_id:
            raise ValueError("Relationship cannot be self-referential")

        if not self.type:
            raise ValueError("Relationship type cannot be empty")

        if not isinstance(self.properties, dict):
            raise ValueError("Relationship properties must be a dictionary")

        if not isinstance(self.confidence, (int, float)):
            raise ValueError("Relationship confidence must be a number")

        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError("Relationship confidence must be between 0.0 and 1.0")

    def to_dict(self) -> Dict[str, Any]:
        """
        Convert relationship to dictionary representation.

        Returns:
            Dict representation of the relationship
        """
        return {
            "source_id": self.source_id,
            "target_id": self.target_id,
            "type": self.type,
            "properties": self.properties,
            "confidence": self.confidence,
        }

    def to_json(self) -> str:
        """
        Convert relationship to JSON string.

        Returns:
            JSON string representation of the relationship
        """
        return json.dumps(self.to_dict(), indent=2, default=str)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ExtractedRelationship":
        """
        Create relationship from dictionary.

        Args:
            data: Dictionary containing relationship data

        Returns:
            ExtractedRelationship instance
        """
        return cls(
            source_id=data["source_id"],
            target_id=data["target_id"],
            type=data["type"],
            properties=data.get("properties", {}),
            confidence=data.get("confidence", 1.0),
        )

    def __eq__(self, other: object) -> bool:
        """Compare relationships by source, target, and type."""
        if not isinstance(other, ExtractedRelationship):
            return False
        return (
            self.source_id == other.source_id
            and self.target_id == other.target_id
            and self.type == other.type
        )

    def __hash__(self) -> int:
        """Hash relationship by source, target, and type."""
        return hash((self.source_id, self.target_id, self.type))

    def __repr__(self) -> str:
        """String representation of relationship."""
        return f"ExtractedRelationship({self.source_id} --{self.type}--> {self.target_id})"


@dataclass
class ExtractionMetadata:
    """
    Metadata about an extraction process.

    Attributes:
        plugin_name: Name of the plugin that performed extraction
        plugin_version: Version of the plugin
        extraction_timestamp: When the extraction occurred
        source: Source system or location
        statistics: Dict of extraction statistics
        errors: List of errors encountered during extraction
        warnings: List of warnings from extraction

    Example:
        >>> metadata = ExtractionMetadata(
        ...     plugin_name="BigQueryExtractor",
        ...     plugin_version="1.0.0",
        ...     extraction_timestamp=datetime.now(),
        ...     source="project-id",
        ...     statistics={
        ...         "entities_extracted": 1000,
        ...         "relationships_extracted": 500,
        ...         "duration_seconds": 45.2
        ...     }
        ... )
    """

    plugin_name: str
    plugin_version: str
    extraction_timestamp: datetime
    source: str
    statistics: Dict[str, Any] = field(default_factory=dict)
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        """Ensure timestamp is a datetime object."""
        if isinstance(self.extraction_timestamp, str):
            self.extraction_timestamp = datetime.fromisoformat(self.extraction_timestamp)

    def to_dict(self) -> Dict[str, Any]:
        """
        Convert metadata to dictionary representation.

        Returns:
            Dict representation of the metadata
        """
        return {
            "plugin_name": self.plugin_name,
            "plugin_version": self.plugin_version,
            "extraction_timestamp": self.extraction_timestamp.isoformat(),
            "source": self.source,
            "statistics": self.statistics,
            "errors": self.errors,
            "warnings": self.warnings,
        }

    def add_error(self, error: str) -> None:
        """Add an error to the metadata."""
        self.errors.append(error)

    def add_warning(self, warning: str) -> None:
        """Add a warning to the metadata."""
        self.warnings.append(warning)

    def update_statistics(self, **kwargs: Any) -> None:
        """Update statistics dict with new values."""
        self.statistics.update(kwargs)

    @property
    def has_errors(self) -> bool:
        """Check if extraction had any errors."""
        return len(self.errors) > 0

    @property
    def has_warnings(self) -> bool:
        """Check if extraction had any warnings."""
        return len(self.warnings) > 0

    def __repr__(self) -> str:
        """String representation of metadata."""
        return (
            f"ExtractionMetadata(plugin='{self.plugin_name}', "
            f"entities={self.statistics.get('entities_extracted', 0)}, "
            f"errors={len(self.errors)})"
        )


@dataclass
class ExtractionResult:
    """
    Result of an extraction operation.

    Attributes:
        entities: List of extracted entities
        relationships: List of extracted relationships
        metadata: Extraction metadata
        success: Whether extraction was successful
    """

    entities: List[ExtractedEntity] = field(default_factory=list)
    relationships: List[ExtractedRelationship] = field(default_factory=list)
    metadata: Optional[ExtractionMetadata] = None
    success: bool = True

    def add_entity(self, entity: ExtractedEntity) -> None:
        """Add an entity to the result."""
        self.entities.append(entity)

    def add_relationship(self, relationship: ExtractedRelationship) -> None:
        """Add a relationship to the result."""
        self.relationships.append(relationship)

    @property
    def entity_count(self) -> int:
        """Get count of entities."""
        return len(self.entities)

    @property
    def relationship_count(self) -> int:
        """Get count of relationships."""
        return len(self.relationships)

    def to_dict(self) -> Dict[str, Any]:
        """Convert result to dictionary."""
        return {
            "entities": [e.to_dict() for e in self.entities],
            "relationships": [r.to_dict() for r in self.relationships],
            "metadata": self.metadata.to_dict() if self.metadata else None,
            "success": self.success,
        }

    def __repr__(self) -> str:
        """String representation of result."""
        return (
            f"ExtractionResult(entities={self.entity_count}, "
            f"relationships={self.relationship_count}, success={self.success})"
        )
