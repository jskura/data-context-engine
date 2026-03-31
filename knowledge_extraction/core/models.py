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
    """
    Standard entity types across all extractors.

    Organized by graph layers:
    - Physical Layer: Raw technical metadata (DATASET, TABLE, COLUMN)
    - Catalog/Metadata Layer: Enhanced metadata (CATALOG_ENTRY, ASPECT, TAG)
    - Transformation Layer: Data transformations (DBT_MODEL, DATAFORM_TABLE)
    - System Lineage Layer: Runtime lineage (PROCESS, JOB)
    - Logical Layer: Business concepts (GLOSSARY_TERM, GLOSSARY_CATEGORY)
    - Quality Layer: Data quality metadata (ASSERTION, QUALITY_METRIC)
    """

    # Physical Layer: BigQuery entities
    DATASET = "dataset"
    TABLE = "table"
    VIEW = "view"
    COLUMN = "column"  # Columns as separate nodes for granular lineage & glossary mapping

    # Physical Layer: GCS entities
    GCS_BUCKET = "gcs_bucket"
    GCS_FILE = "gcs_file"

    # Catalog/Metadata Layer: Dataplex Universal Catalog
    ENTRY_GROUP = "entry_group"  # Logical containers for catalog entries
    CATALOG_ENTRY = "catalog_entry"  # Universal catalog entry (BigQuery, GCS, etc.)
    ASPECT = "aspect"  # Custom metadata schemas attached to entries
    TAG = "tag"  # Structured classification/metadata
    TAG_TEMPLATE = "tag_template"  # Schema definition for tags

    # Transformation Layer: dbt entities
    DBT_MODEL = "dbt_model"
    DBT_SOURCE = "dbt_source"
    DBT_SEED = "dbt_seed"
    DBT_SNAPSHOT = "dbt_snapshot"
    DBT_TEST = "dbt_test"
    DBT_MACRO = "dbt_macro"
    DBT_EXPOSURE = "dbt_exposure"

    # Semantic Layer: dbt MetricFlow entities (dbt 1.6+)
    # These form the business-facing analytics layer
    DBT_SEMANTIC_MODEL = "dbt_semantic_model"  # Container for dimensions/measures/entities
    DBT_METRIC = "dbt_metric"  # Business metric (simple, derived, cumulative, ratio)
    DBT_DIMENSION = "dbt_dimension"  # Categorical or time dimension for grouping
    DBT_MEASURE = "dbt_measure"  # Aggregatable numeric value
    DBT_SAVED_QUERY = "dbt_saved_query"  # Pre-built query combining metrics/dimensions
    DBT_ENTITY = "dbt_entity"  # Join key entity (primary/foreign key in semantic models)

    # Transformation Layer: Dataform entities
    DATAFORM_REPOSITORY = "dataform_repository"
    DATAFORM_WORKFLOW = "dataform_workflow"
    DATAFORM_TABLE = "dataform_table"
    DATAFORM_ASSERTION = "dataform_assertion"
    DATAFORM_OPERATION = "dataform_operation"
    DATAFORM_DECLARATION = "dataform_declaration"

    # System Lineage Layer: Dataplex lineage
    PROCESS = "process"  # Generic process (job, query, pipeline)
    RUN = "run"  # Process run/execution instance
    LINEAGE_EVENT = "lineage_event"  # Lineage event (data movement)
    JOB = "job"  # Specific job execution
    QUERY = "query"  # SQL query execution
    PIPELINE = "pipeline"  # Data pipeline

    # Logical Layer: Business glossary (connects business terms to physical columns)
    GLOSSARY = "glossary"  # Top-level business glossary container
    GLOSSARY_CATEGORY = "glossary_category"  # Business domain/category
    GLOSSARY_TERM = "glossary_term"  # Business term with definition

    # Quality Layer: Data quality metadata
    ASSERTION = "assertion"  # Data quality assertion/test
    QUALITY_METRIC = "quality_metric"  # Quality score/metric over time
    POLICY = "policy"  # Access control or data masking policy

    # Generic entities
    FILE = "file"
    SCHEMA = "schema"
    DATABASE = "database"

    # Usage Statistics Layer: Query usage patterns
    TABLE_USAGE_STATS = "table_usage_stats"  # Usage statistics for a table
    COLUMN_USAGE_STATS = "column_usage_stats"  # Usage statistics for a column

    # NL2SQL Layer: Query disambiguation and user preferences (Phase 16.6)
    USER_PREFERENCE = "user_preference"  # User's term disambiguation preference
    LEARNED_SYNONYM = "learned_synonym"  # Synonym learned from user corrections
    NL2SQL_QUERY = "nl2sql_query"  # Natural language query
    NL2SQL_SESSION = "nl2sql_session"  # Conversation session


class RelationshipType(str, Enum):
    """
    Standard relationship types across all extractors.

    Organized by purpose:
    - Structural: Physical containment (CONTAINS, HAS_COLUMN)
    - Lineage: Data derivation and transformation (DERIVED_FROM, DEPENDS_ON)
    - Referential: Foreign keys and references (FOREIGN_KEY, REFERENCES)
    - Semantic: Business glossary mapping (APPLIES_TO, RELATED_TO)
    - Metadata: Tags, aspects, quality (HAS_TAG, HAS_ASPECT, HAS_ASSERTION)
    - Execution: Process and runtime relationships (EXECUTES, READS_FROM, WRITES_TO)
    """

    # Structural: Hierarchical containment relationships
    CONTAINS = "CONTAINS"  # Dataset → Table, Entry Group → Entry, Category → Term
    PART_OF = "PART_OF"  # Inverse of CONTAINS
    HAS_COLUMN = "HAS_COLUMN"  # Table → Column (enables column-level lineage!)

    # Lineage: Table-level lineage
    DERIVES_FROM = "DERIVES_FROM"  # Table → Table (high-level derivation)
    DEPENDS_ON = "DEPENDS_ON"  # Model → Model/Source (dbt/Dataform dependencies)
    SOURCES_FROM = "SOURCES_FROM"  # Model → Source
    TRANSFORMS_TO = "TRANSFORMS_TO"  # Source → Target transformation

    # Lineage: Column-level lineage (critical for impact analysis!)
    DERIVED_FROM = "DERIVED_FROM"  # Column → Column (granular lineage)
    # Example: dbt_model.customer_id DERIVED_FROM bigquery.raw_customers.id

    # Data flow: Runtime execution relationships
    READS_FROM = "READS_FROM"  # Process → Table, Job → Column
    WRITES_TO = "WRITES_TO"  # Process → Table, Job → Column

    # Referential: Foreign keys and cross-references
    REFERENCES = "REFERENCES"  # Generic reference
    FOREIGN_KEY = "FOREIGN_KEY"  # Column → Column (FK relationship)
    # Example: orders.customer_id FOREIGN_KEY customers.id

    # Semantic: Business glossary mapping (Logical Layer!)
    APPLIES_TO = "APPLIES_TO"  # Term → Column/Table (business term to physical data)
    # Example: "Customer Identifier" APPLIES_TO customers.customer_id
    RELATED_TO = "RELATED_TO"  # Term → Term (conceptual relationship)
    # Example: "Revenue" RELATED_TO "Sales", "Customer" RELATED_TO "Client"
    SYNONYM_OF = "SYNONYM_OF"  # Term ↔ Term (bidirectional equivalence)
    # Example: "Customer" SYNONYM_OF "Client"
    DEFINES = "DEFINES"  # Term → Asset/Column (business meaning)
    # Example: "Customer Lifetime Value" DEFINES analytics.customers.clv
    CATEGORIZED_IN = "CATEGORIZED_IN"  # Term → Category (membership)
    # Example: "Revenue" CATEGORIZED_IN "Financial Metrics"

    # Metadata: Catalog and tagging relationships
    HAS_TAG = "HAS_TAG"  # Column/Table → Tag (PII, quality, classification)
    # Example: email_column HAS_TAG PII_High
    HAS_ASPECT = "HAS_ASPECT"  # Catalog Entry → Aspect (custom metadata schemas)
    INSTANCE_OF = "INSTANCE_OF"  # Tag → Tag Template (tag schema)
    SAME_AS = "SAME_AS"  # Catalog Entry → BigQuery Table (linking)

    # Quality: Data quality relationships
    HAS_TEST = "HAS_TEST"  # Table/Column → Test (dbt tests)
    TESTS = "TESTS"  # Inverse of HAS_TEST
    HAS_ASSERTION = "HAS_ASSERTION"  # Column → Assertion (data quality checks)
    # Example: revenue_column HAS_ASSERTION not_null_assertion
    HAS_QUALITY_METRIC = "HAS_QUALITY_METRIC"  # Column → Quality Metric
    HAS_POLICY = "HAS_POLICY"  # Column/Table → Policy (access control, masking)

    # Semantic Layer: dbt MetricFlow relationships
    HAS_DIMENSION = "HAS_DIMENSION"  # SemanticModel → Dimension
    HAS_MEASURE = "HAS_MEASURE"  # SemanticModel → Measure
    HAS_ENTITY = "HAS_ENTITY"  # SemanticModel → Entity (join key)
    USES_MEASURE = "USES_MEASURE"  # Metric → Measure (metric calculation)
    USES_METRIC = "USES_METRIC"  # Metric → Metric (derived metrics)
    BASED_ON = "BASED_ON"  # SemanticModel → dbt_model (source model)
    GROUPS_BY = "GROUPS_BY"  # Metric → Dimension (valid dimensions for metric)
    FILTERS_BY = "FILTERS_BY"  # Metric/Query → Dimension (filter dimensions)

    # Execution: Process relationships
    EXECUTES = "EXECUTES"  # Job → Query
    PRODUCED_BY = "PRODUCED_BY"  # Table → Job/Process
    GENERATES = "GENERATES"  # Run → LineageEvent (run generates event)
    EXECUTED_BY = "EXECUTED_BY"  # Run → Process (run is executed by process)

    # Usage: Query usage patterns (Phase 2.3)
    HAS_USAGE_STATS = "HAS_USAGE_STATS"  # Table/Column → UsageStats
    # Example: bigquery:project.dataset.table HAS_USAGE_STATS usage:project.dataset.table
    QUERIED_TOGETHER = "QUERIED_TOGETHER"  # Table ↔ Table (co-occurrence in queries)
    # Example: customers QUERIED_TOGETHER orders (frequently in same queries)
    JOINED_ON = "JOINED_ON"  # Column → Column (observed join condition from query history)
    # Example: customers.id JOINED_ON orders.customer_id (seen 480 times in queries)

    # Usage-based: Implicit lineage from usage patterns (Phase 2.4)
    USAGE_CORRELATION = "USAGE_CORRELATION"  # Table ↔ Table (discovered from query patterns)
    # Example: customers USAGE_CORRELATION orders (frequently queried together)

    # NL2SQL: User preferences and synonym learning (Phase 16.6)
    PREFERS = "PREFERS"  # User → UserPreference (user has preference for term)
    MAPS_TO = "MAPS_TO"  # LearnedSynonym → GlossaryTerm (synonym maps to term)
    ASKED_BY = "ASKED_BY"  # NL2SQLQuery → User
    IN_SESSION = "IN_SESSION"  # NL2SQLQuery → NL2SQLSession

    # Learning: Usage-based discovered relationships (Phase 21.6)
    FOLLOWED_BY = "FOLLOWED_BY"  # Entity → Entity (sequential access pattern)
    IMPLICIT_FILTER = "IMPLICIT_FILTER"  # Entity → FilterExpression (recurring filter)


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


# =============================================================================
# Phase 16.6: NL2SQL User Preference and Synonym Learning Models
# =============================================================================

@dataclass
class UserPreference:
    """
    User preference for term disambiguation (Phase 16.6).

    Stores which interpretation a user prefers when encountering an ambiguous
    business term. Used for intelligent disambiguation in NL2SQL.
    """

    id: str  # "pref:{user_id}:{term}"
    entity_type: str = "user_preference"
    user_id: str = ""
    term: str = ""  # Ambiguous term (e.g., "revenue")
    resolved_to: str = ""  # Resolved interpretation (e.g., "fct_revenue.gross_amount")
    usage_count: int = 1
    user_role: Optional[str] = None
    is_valid: bool = True  # False if invalidated by correction
    created_at: Optional[datetime] = None
    last_used: Optional[datetime] = None
    invalidated_at: Optional[datetime] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for Neo4j storage."""
        return {
            "id": self.id,
            "entity_type": self.entity_type,
            "user_id": self.user_id,
            "term": self.term,
            "resolved_to": self.resolved_to,
            "usage_count": self.usage_count,
            "user_role": self.user_role,
            "is_valid": self.is_valid,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "last_used": self.last_used.isoformat() if self.last_used else None,
            "invalidated_at": self.invalidated_at.isoformat() if self.invalidated_at else None,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "UserPreference":
        """Create from Neo4j result dictionary."""
        return cls(
            id=data["id"],
            entity_type=data.get("entity_type", "user_preference"),
            user_id=data["user_id"],
            term=data["term"],
            resolved_to=data["resolved_to"],
            usage_count=data.get("usage_count", 1),
            user_role=data.get("user_role"),
            is_valid=data.get("is_valid", True),
            created_at=datetime.fromisoformat(data["created_at"]) if data.get("created_at") else None,
            last_used=datetime.fromisoformat(data["last_used"]) if data.get("last_used") else None,
            invalidated_at=datetime.fromisoformat(data["invalidated_at"]) if data.get("invalidated_at") else None,
        )


@dataclass
class LearnedSynonym:
    """
    Synonym learned from user corrections (Phase 16.6).

    Democratic learning: Any user can contribute synonyms, confidence increases
    with more user confirmations.
    """

    id: str  # "synonym:{from_term}:{to_term}"
    entity_type: str = "learned_synonym"
    from_term: str = ""  # User's term (e.g., "sales")
    to_term: str = ""  # Canonical term (e.g., "revenue")
    confidence: float = 0.70  # Based on user agreement count
    user_count: int = 1  # Number of unique users who made this mapping
    created_at: Optional[datetime] = None
    last_confirmed: Optional[datetime] = None
    is_approved: bool = True  # Always true (democratic)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for Neo4j storage."""
        return {
            "id": self.id,
            "entity_type": self.entity_type,
            "from_term": self.from_term,
            "to_term": self.to_term,
            "confidence": self.confidence,
            "user_count": self.user_count,
            "is_approved": self.is_approved,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "last_confirmed": self.last_confirmed.isoformat() if self.last_confirmed else None,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "LearnedSynonym":
        """Create from Neo4j result dictionary."""
        return cls(
            id=data["id"],
            entity_type=data.get("entity_type", "learned_synonym"),
            from_term=data["from_term"],
            to_term=data["to_term"],
            confidence=data.get("confidence", 0.70),
            user_count=data.get("user_count", 1),
            is_approved=data.get("is_approved", True),
            created_at=datetime.fromisoformat(data["created_at"]) if data.get("created_at") else None,
            last_confirmed=datetime.fromisoformat(data["last_confirmed"]) if data.get("last_confirmed") else None,
        )
