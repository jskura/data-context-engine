"""
Domain models for the Ontology Editor.

This module defines the core data structures for business glossaries,
categories, and terms managed by the Ontology Editor system.

SKOS Mapping:
- OntologyGlossary → skos:ConceptScheme
- OntologyTerm → skos:Concept
- display_name → skos:prefLabel
- synonyms → skos:altLabel / skos:exactMatch
- description → skos:definition
- CATEGORIZED_IN → skos:broader
- CONTAINS → skos:narrower
- RELATED_TO → skos:related
"""

from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any
from datetime import datetime
from enum import Enum


class OntologySourceType(str, Enum):
    """
    Indicates how an ontology entity was created.

    Attributes:
        IMPORTED: Entity was extracted from an external system (e.g., Dataplex)
        CREATED: Entity was created within the ontology editor
        MODIFIED: Entity was imported then modified locally
    """
    IMPORTED = "imported"
    CREATED = "created"
    MODIFIED = "modified"


class OntologyRelationshipType(str, Enum):
    """
    Relationship types specific to ontology entities.

    These correspond to the core RelationshipType enum values used
    in the knowledge graph.
    """
    CONTAINS = "CONTAINS"
    CATEGORIZED_IN = "CATEGORIZED_IN"
    SYNONYM_OF = "SYNONYM_OF"
    RELATED_TO = "RELATED_TO"
    DEFINES = "DEFINES"


@dataclass
class OntologyGlossary:
    """
    Business glossary container.

    A glossary is the top-level container that organizes business terms
    and categories. It maps to SKOS ConceptScheme.

    Attributes:
        id: Unique identifier (e.g., "finance-glossary"). Must be lowercase
            alphanumeric with hyphens.
        display_name: Human-readable name shown in the UI.
        description: Short description (optional, max 1000 chars).
        overview: Rich text description (optional, max 120KB for Dataplex compat).
        created_at: Timestamp when the glossary was created.
        updated_at: Timestamp when the glossary was last updated.
        created_by: User identifier who created the glossary.
        version: Version number, incremented on each update.
        source_type: How this entity was created (imported, created, modified).
        external_id: Original ID from external system (for imports).
        external_source: Source system name (e.g., "dataplex", "yaml").

    Example:
        >>> glossary = OntologyGlossary(
        ...     id="finance-glossary",
        ...     display_name="Finance Glossary",
        ...     description="Business terminology for finance domain"
        ... )
    """

    id: str
    display_name: str
    description: Optional[str] = None
    overview: Optional[str] = None

    # Metadata
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)
    created_by: Optional[str] = None
    version: int = 1
    source_type: OntologySourceType = OntologySourceType.CREATED

    # External references (for imports)
    external_id: Optional[str] = None
    external_source: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """
        Convert glossary to dictionary for storage.

        Returns:
            Dictionary representation suitable for Neo4j storage.
        """
        return {
            "id": self.id,
            "display_name": self.display_name,
            "description": self.description,
            "overview": self.overview,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "created_by": self.created_by,
            "version": self.version,
            "source_type": self.source_type.value if isinstance(self.source_type, OntologySourceType) else self.source_type,
            "external_id": self.external_id,
            "external_source": self.external_source,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "OntologyGlossary":
        """
        Create glossary from dictionary.

        Args:
            data: Dictionary containing glossary data (e.g., from Neo4j).

        Returns:
            OntologyGlossary instance.
        """
        source_type = data.get("source_type", "created")
        if isinstance(source_type, str):
            source_type = OntologySourceType(source_type)

        created_at = data.get("created_at")
        if isinstance(created_at, str):
            created_at = datetime.fromisoformat(created_at)

        updated_at = data.get("updated_at")
        if isinstance(updated_at, str):
            updated_at = datetime.fromisoformat(updated_at)

        return cls(
            id=data["id"],
            display_name=data["display_name"],
            description=data.get("description"),
            overview=data.get("overview"),
            created_at=created_at or datetime.utcnow(),
            updated_at=updated_at or datetime.utcnow(),
            created_by=data.get("created_by"),
            version=data.get("version", 1),
            source_type=source_type,
            external_id=data.get("external_id"),
            external_source=data.get("external_source"),
        )

    def __repr__(self) -> str:
        return f"OntologyGlossary(id='{self.id}', display_name='{self.display_name}')"


@dataclass
class OntologyCategory:
    """
    Category for organizing terms hierarchically.

    Categories provide hierarchical structure within a glossary.
    Supports up to 3 levels of nesting (Dataplex limitation).

    Attributes:
        id: Unique identifier for the category.
        glossary_id: ID of the parent glossary.
        display_name: Human-readable name shown in the UI.
        description: Short description (optional).
        overview: Rich text description (optional, max 120KB).
        parent_category_id: Parent category for nesting (optional).
        nesting_level: Depth in hierarchy (0, 1, or 2). Max 3 levels.
        created_at: Timestamp when created.
        updated_at: Timestamp when last updated.
        version: Version number, incremented on each update.
        contacts: List of contact information dicts.

    Example:
        >>> category = OntologyCategory(
        ...     id="finance-metrics",
        ...     glossary_id="finance-glossary",
        ...     display_name="Metrics",
        ...     description="Financial performance metrics"
        ... )
    """

    id: str
    glossary_id: str
    display_name: str
    description: Optional[str] = None
    overview: Optional[str] = None

    # Hierarchy
    parent_category_id: Optional[str] = None
    nesting_level: int = 0

    # Metadata
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)
    version: int = 1

    # Contacts (for governance)
    contacts: List[Dict[str, str]] = field(default_factory=list)

    # Sync state (populated by Dataplex sync, None if never synced)
    sync_status: Optional[str] = None
    last_synced_at: Optional[datetime] = None
    dataplex_entry_name: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert category to dictionary for storage."""
        d = {
            "id": self.id,
            "glossary_id": self.glossary_id,
            "display_name": self.display_name,
            "description": self.description,
            "overview": self.overview,
            "parent_category_id": self.parent_category_id,
            "nesting_level": self.nesting_level,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "version": self.version,
            "contacts": self.contacts,
        }
        if self.sync_status is not None:
            d["sync_status"] = self.sync_status
        if self.last_synced_at is not None:
            d["last_synced_at"] = self.last_synced_at.isoformat()
        if self.dataplex_entry_name is not None:
            d["dataplex_entry_name"] = self.dataplex_entry_name
        return d

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "OntologyCategory":
        """Create category from dictionary."""
        created_at = data.get("created_at")
        if isinstance(created_at, str):
            created_at = datetime.fromisoformat(created_at)

        updated_at = data.get("updated_at")
        if isinstance(updated_at, str):
            updated_at = datetime.fromisoformat(updated_at)

        last_synced_at = data.get("last_synced_at")
        if isinstance(last_synced_at, str):
            last_synced_at = datetime.fromisoformat(last_synced_at)

        return cls(
            id=data["id"],
            glossary_id=data["glossary_id"],
            display_name=data["display_name"],
            description=data.get("description"),
            overview=data.get("overview"),
            parent_category_id=data.get("parent_category_id"),
            nesting_level=data.get("nesting_level", 0),
            created_at=created_at or datetime.utcnow(),
            updated_at=updated_at or datetime.utcnow(),
            version=data.get("version", 1),
            contacts=data.get("contacts", []),
            sync_status=data.get("sync_status"),
            last_synced_at=last_synced_at,
            dataplex_entry_name=data.get("dataplex_entry_name"),
        )

    def __repr__(self) -> str:
        return f"OntologyCategory(id='{self.id}', display_name='{self.display_name}')"


@dataclass
class OntologyTerm:
    """
    Business term definition.

    A term represents a business concept with its definition.
    Maps to SKOS Concept.

    Attributes:
        id: Unique identifier for the term.
        glossary_id: ID of the parent glossary.
        display_name: Human-readable name (skos:prefLabel).
        description: Definition text (required, skos:definition).
        abbreviation: Short form (e.g., "CLV" for Customer Lifetime Value).
        overview: Rich text description (optional, max 120KB).
        category_id: Parent category for organization.
        created_at: Timestamp when created.
        updated_at: Timestamp when last updated.
        version: Version number, incremented on each update.
        source_type: How this entity was created.
        contacts: List of contact information dicts.

    Example:
        >>> term = OntologyTerm(
        ...     id="revenue",
        ...     glossary_id="finance-glossary",
        ...     display_name="Revenue",
        ...     description="Total income generated from normal business operations"
        ... )
    """

    id: str
    glossary_id: str
    display_name: str
    description: str

    # Optional fields
    abbreviation: Optional[str] = None
    overview: Optional[str] = None
    category_id: Optional[str] = None

    # Metadata
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)
    version: int = 1
    source_type: OntologySourceType = OntologySourceType.CREATED

    # Contacts
    contacts: List[Dict[str, str]] = field(default_factory=list)

    # Sync state (populated by Dataplex sync, None if never synced)
    sync_status: Optional[str] = None
    last_synced_at: Optional[datetime] = None
    sync_error: Optional[str] = None
    dataplex_entry_name: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert term to dictionary for storage."""
        d = {
            "id": self.id,
            "glossary_id": self.glossary_id,
            "display_name": self.display_name,
            "description": self.description,
            "abbreviation": self.abbreviation,
            "overview": self.overview,
            "category_id": self.category_id,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "version": self.version,
            "source_type": self.source_type.value if isinstance(self.source_type, OntologySourceType) else self.source_type,
            "contacts": self.contacts,
        }
        if self.sync_status is not None:
            d["sync_status"] = self.sync_status
        if self.last_synced_at is not None:
            d["last_synced_at"] = self.last_synced_at.isoformat()
        if self.sync_error is not None:
            d["sync_error"] = self.sync_error
        if self.dataplex_entry_name is not None:
            d["dataplex_entry_name"] = self.dataplex_entry_name
        return d

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "OntologyTerm":
        """Create term from dictionary."""
        source_type = data.get("source_type", "created")
        if isinstance(source_type, str):
            source_type = OntologySourceType(source_type)

        created_at = data.get("created_at")
        if isinstance(created_at, str):
            created_at = datetime.fromisoformat(created_at)

        updated_at = data.get("updated_at")
        if isinstance(updated_at, str):
            updated_at = datetime.fromisoformat(updated_at)

        last_synced_at = data.get("last_synced_at")
        if isinstance(last_synced_at, str):
            last_synced_at = datetime.fromisoformat(last_synced_at)

        return cls(
            id=data["id"],
            glossary_id=data["glossary_id"],
            display_name=data["display_name"],
            description=data["description"],
            abbreviation=data.get("abbreviation"),
            overview=data.get("overview"),
            category_id=data.get("category_id"),
            created_at=created_at or datetime.utcnow(),
            updated_at=updated_at or datetime.utcnow(),
            version=data.get("version", 1),
            source_type=source_type,
            contacts=data.get("contacts", []),
            sync_status=data.get("sync_status"),
            last_synced_at=last_synced_at,
            sync_error=data.get("sync_error"),
            dataplex_entry_name=data.get("dataplex_entry_name"),
        )

    def __repr__(self) -> str:
        return f"OntologyTerm(id='{self.id}', display_name='{self.display_name}')"


@dataclass
class OntologyRelationship:
    """
    Relationship between ontology entities.

    Represents semantic relationships like synonyms, related terms,
    and data asset definitions.

    Attributes:
        id: Unique identifier for the relationship.
        source_id: Source entity ID.
        target_id: Target entity ID.
        relationship_type: Type of relationship (SYNONYM_OF, RELATED_TO, DEFINES).
        created_at: Timestamp when created.
        properties: Additional properties for the relationship.
        bidirectional: Whether the relationship is bidirectional.

    Example:
        >>> rel = OntologyRelationship(
        ...     id="syn-revenue-income",
        ...     source_id="revenue",
        ...     target_id="income",
        ...     relationship_type="SYNONYM_OF"
        ... )
    """

    id: str
    source_id: str
    target_id: str
    relationship_type: str

    # Metadata
    created_at: datetime = field(default_factory=datetime.utcnow)
    properties: Dict[str, Any] = field(default_factory=dict)
    bidirectional: bool = True

    def to_dict(self) -> Dict[str, Any]:
        """Convert relationship to dictionary for storage."""
        return {
            "id": self.id,
            "source_id": self.source_id,
            "target_id": self.target_id,
            "relationship_type": self.relationship_type,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "properties": self.properties,
            "bidirectional": self.bidirectional,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "OntologyRelationship":
        """Create relationship from dictionary."""
        created_at = data.get("created_at")
        if isinstance(created_at, str):
            created_at = datetime.fromisoformat(created_at)

        return cls(
            id=data["id"],
            source_id=data["source_id"],
            target_id=data["target_id"],
            relationship_type=data["relationship_type"],
            created_at=created_at or datetime.utcnow(),
            properties=data.get("properties", {}),
            bidirectional=data.get("bidirectional", True),
        )

    def __repr__(self) -> str:
        return f"OntologyRelationship({self.source_id} --{self.relationship_type}--> {self.target_id})"


# Type aliases for clarity
GlossaryId = str
CategoryId = str
TermId = str
RelationshipId = str
