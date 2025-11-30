# Dataplex Business Glossary Extractor Plugin - Technical Design Document

**Component**: Dataplex Business Glossary Knowledge Extraction Plugin
**Author**: Knowledge Extraction Team
**Date**: 2025-11-30
**Status**: Design Phase
**Version**: 1.0
**Phase**: 8

---

## 1. Executive Summary

This document provides the complete technical specification for the Google Cloud Dataplex Business Glossary extractor plugin implementation. This extractor is identified as **Phase 8: Business Metadata Layer** in the implementation plan due to its ability to extract business terminology, definitions, and semantic relationships that enrich the knowledge graph with business context.

### Key Requirements

1. **Business Glossary API Access**: Extract metadata from Dataplex Business Glossary Service API
2. **Comprehensive Extraction**: Extract Glossaries, GlossaryCategories, and GlossaryTerms
3. **Relationship Extraction**: Capture synonym links, related term links, and term-to-asset definition links
4. **Hierarchical Structure**: Preserve category hierarchies (up to 3 levels of nesting)
5. **Business Context**: Extract descriptions, overviews, and contacts for governance
6. **Cross-Reference**: Link glossary terms to data assets extracted by other plugins
7. **Performance**: Extract 1000+ terms in <5 minutes with pagination
8. **Incremental Updates**: Support filtering by modification timestamps
9. **Testing**: >80% code coverage with both unit and integration tests

### Dataplex Business Glossary Context

**Dataplex Business Glossary** is Google Cloud's central business terminology management platform that provides:
- **Centralized vocabulary** for standardizing business terminology across the organization
- **Hierarchical organization** with glossaries, categories, and terms
- **Semantic relationships** including synonyms and related terms
- **Data asset linking** connecting terms to physical data assets and columns
- **Rich metadata** with descriptions, overviews (up to 120KB), and contact information
- **Governance support** with IAM-based access control

**Key Concepts:**
- **Glossary**: Top-level container for business terminology (per region)
- **GlossaryCategory**: Grouping mechanism for related terms (up to 3 levels of nesting)
- **GlossaryTerm**: Individual business definition with metadata
- **Synonym**: Bidirectional equivalence link between terms
- **Related Term**: Bidirectional conceptual association between terms
- **Definition Link**: Connection between a term and a data asset or column

### Value Proposition

The Dataplex Glossary extractor is **valuable for business metadata** because:
1. **Business context**: Adds semantic meaning to technical metadata
2. **Data governance**: Supports data stewardship and ownership tracking
3. **Discoverability**: Enables search by business concepts, not just technical names
4. **Cross-domain understanding**: Bridges technical and business vocabularies
5. **Compliance**: Supports data lineage with business meaning
6. **Consistency**: Standardizes terminology across data assets

---

## 2. Architecture Overview

### 2.1 Class Hierarchy

```
KnowledgeExtractorPlugin (ABC)
    ↓
DataplexGlossaryExtractor
    ├── Authentication & Connection
    ├── Glossary Discovery
    ├── Category Extraction (hierarchical)
    ├── Term Extraction
    ├── Synonym Link Extraction
    ├── Related Term Link Extraction
    ├── Definition Link Extraction (term-to-asset)
    └── Incremental Updates
```

### 2.2 Dependencies

```python
# External dependencies
from google.cloud import dataplex_v1
from google.cloud.dataplex_v1 import BusinessGlossaryServiceClient
from google.cloud.dataplex_v1.types import (
    Glossary,
    GlossaryCategory,
    GlossaryTerm,
    ListGlossariesRequest,
    ListGlossaryCategoriesRequest,
    ListGlossaryTermsRequest,
    GetGlossaryRequest,
    GetGlossaryCategoryRequest,
    GetGlossaryTermRequest,
)
from google.cloud.dataplex_v1 import CatalogServiceClient
from google.cloud.dataplex_v1.types import (
    SearchEntriesRequest,
    LookupEntryRequest,
    Entry,
    EntryLink,
)
from google.auth import default
from google.auth.credentials import Credentials
from google.oauth2 import service_account
from google.api_core.exceptions import (
    GoogleAPIError,
    NotFound,
    PermissionDenied,
    RetryError,
    TooManyRequests,
)
from google.protobuf.json_format import MessageToDict

# Internal dependencies
from knowledge_extraction.core.plugin_base import (
    KnowledgeExtractorPlugin,
    PluginConfig,
    PluginMetadata,
    BatchExtractorMixin,
)
from knowledge_extraction.core.models import (
    ExtractedEntity,
    ExtractedRelationship,
    ExtractionResult,
    EntityType,
    RelationshipType,
)
from knowledge_extraction.core.exceptions import (
    PluginException,
    ConfigurationException,
    ConnectionException,
    ExtractionException,
)
from knowledge_extraction.core.canonical_identifiers import (
    CanonicalIdentifierRegistry,
)
from knowledge_extraction.utils.logging import get_logger
from knowledge_extraction.utils.retry import with_retry
```

### 2.3 Component Diagram

```
┌──────────────────────────────────────────────────┐
│       DataplexGlossaryExtractor                   │
├──────────────────────────────────────────────────┤
│ Authentication                                    │
│  ├── Service account key file                    │
│  ├── Application Default Credentials             │
│  └── Workload Identity (GKE)                     │
├──────────────────────────────────────────────────┤
│ Discovery & Extraction                            │
│  ├── list_glossaries()                           │
│  ├── list_glossary_categories()                  │
│  ├── list_glossary_terms()                       │
│  ├── get_glossary()                              │
│  ├── get_glossary_category()                     │
│  └── get_glossary_term()                         │
├──────────────────────────────────────────────────┤
│ Relationship Discovery                            │
│  ├── extract_synonym_links()                     │
│  ├── extract_related_term_links()                │
│  ├── extract_definition_links()                  │
│  └── resolve_cross_plugin_references()           │
├──────────────────────────────────────────────────┤
│ Incremental Updates                               │
│  ├── filter_by_update_time()                     │
│  ├── get_last_extraction_time()                  │
│  └── detect_modified_terms()                     │
└──────────────────────────────────────────────────┘
```

### 2.4 Data Flow

```
┌────────────────────────────┐
│ Dataplex Business Glossary │
│ Service API                │
└─────┬──────────────────────┘
      │
      ▼
┌────────────────────────────────┐
│ DataplexGlossaryExtractor       │
│ ────────────────────────────── │
│ 1. Authenticate                │
│ 2. List Glossaries             │
│ 3. Extract Categories (nested) │
│ 4. Extract Terms               │
│ 5. Extract Synonym Links       │
│ 6. Extract Related Term Links  │
│ 7. Extract Definition Links    │
│ 8. Build Relationships         │
└─────┬──────────────────────────┘
      │
      ▼
┌────────────────────────────────┐
│ ExtractionResult               │
│ ────────────────────────────── │
│ • Glossary Entities            │
│ • Category Entities            │
│ • Term Entities                │
│ • CONTAINS Relationships       │
│ • SYNONYM_OF Relationships     │
│ • RELATED_TO Relationships     │
│ • DEFINES Relationships        │
└────────────────────────────────┘
```

---

## 3. Data Model

### 3.1 Entity Types

The following entity types will be added to `knowledge_extraction/core/models.py`:

```python
class EntityType(str, Enum):
    # ... existing types ...

    # Glossary Layer: Business terminology
    GLOSSARY = "glossary"                    # Business glossary container
    GLOSSARY_CATEGORY = "glossary_category"  # Category for grouping terms
    GLOSSARY_TERM = "glossary_term"          # Business term definition
```

### 3.2 Relationship Types

```python
class RelationshipType(str, Enum):
    # ... existing types ...

    # Glossary relationships
    SYNONYM_OF = "SYNONYM_OF"        # Term ↔ Term (bidirectional equivalence)
    RELATED_TO = "RELATED_TO"        # Term ↔ Term (conceptual relationship)
    DEFINES = "DEFINES"              # Term → Asset/Column (business meaning)
    CATEGORIZED_IN = "CATEGORIZED_IN"  # Term → Category (membership)
```

### 3.3 Entity Schemas

#### Glossary Entity
```python
{
    "id": "dataplex:glossary:project/location/glossary_id",
    "type": EntityType.GLOSSARY,
    "source_plugin": "dataplex_glossary",
    "properties": {
        "name": "projects/PROJECT/locations/LOCATION/glossaries/GLOSSARY_ID",
        "display_name": "Business Glossary",
        "description": "Company-wide business terminology",
        "overview": "Rich text overview (up to 120KB)...",
        "project_id": "my-project",
        "location": "us-central1",
        "glossary_id": "business-glossary",
        "create_time": "2024-01-15T10:30:00Z",
        "update_time": "2024-06-20T14:45:00Z",
        "term_count": 150,
        "category_count": 12,
    },
    "metadata": {
        "extraction_timestamp": "2025-11-30T12:00:00Z",
        "source_api": "BusinessGlossaryServiceClient",
    }
}
```

#### GlossaryCategory Entity
```python
{
    "id": "dataplex:category:project/location/glossary_id/category_id",
    "type": EntityType.GLOSSARY_CATEGORY,
    "source_plugin": "dataplex_glossary",
    "properties": {
        "name": "projects/PROJECT/locations/LOCATION/glossaries/GLOSSARY_ID/categories/CATEGORY_ID",
        "display_name": "Customer Data",
        "description": "Terms related to customer information",
        "overview": "Detailed overview of customer data terms...",
        "parent_glossary": "projects/.../glossaries/GLOSSARY_ID",
        "parent_category": "projects/.../categories/PARENT_CATEGORY_ID",  # if nested
        "nesting_level": 1,  # 0-2 (max 3 levels)
        "contacts": [
            {"role": "Data Steward", "name": "Jane Doe", "email": "jane@company.com"}
        ],
        "create_time": "2024-01-16T09:00:00Z",
        "update_time": "2024-06-21T11:30:00Z",
        "term_count": 25,
    },
    "metadata": {
        "extraction_timestamp": "2025-11-30T12:00:00Z",
    }
}
```

#### GlossaryTerm Entity
```python
{
    "id": "dataplex:term:project/location/glossary_id/term_id",
    "type": EntityType.GLOSSARY_TERM,
    "source_plugin": "dataplex_glossary",
    "properties": {
        "name": "projects/PROJECT/locations/LOCATION/glossaries/GLOSSARY_ID/terms/TERM_ID",
        "display_name": "Customer Lifetime Value",
        "description": "Total revenue expected from a customer over their relationship",
        "overview": "Detailed explanation with examples and calculation methods...",
        "parent_glossary": "projects/.../glossaries/GLOSSARY_ID",
        "parent_category": "projects/.../categories/CATEGORY_ID",  # optional
        "contacts": [
            {"role": "Term Owner", "name": "John Smith", "email": "john@company.com"}
        ],
        "synonym_count": 2,
        "related_term_count": 5,
        "definition_link_count": 3,  # links to data assets
        "create_time": "2024-01-17T08:00:00Z",
        "update_time": "2024-06-22T16:00:00Z",
    },
    "metadata": {
        "extraction_timestamp": "2025-11-30T12:00:00Z",
    }
}
```

### 3.4 Relationship Schemas

#### CONTAINS (Glossary → Category, Category → Term)
```python
{
    "source_id": "dataplex:glossary:project/location/glossary_id",
    "target_id": "dataplex:category:project/location/glossary_id/category_id",
    "type": RelationshipType.CONTAINS,
    "properties": {
        "relationship_type": "glossary_category_containment",
    },
    "confidence": 1.0,
}
```

#### CATEGORIZED_IN (Term → Category)
```python
{
    "source_id": "dataplex:term:project/location/glossary_id/term_id",
    "target_id": "dataplex:category:project/location/glossary_id/category_id",
    "type": RelationshipType.CATEGORIZED_IN,
    "properties": {
        "assignment_time": "2024-01-17T08:00:00Z",
    },
    "confidence": 1.0,
}
```

#### SYNONYM_OF (Term ↔ Term, bidirectional)
```python
{
    "source_id": "dataplex:term:project/location/glossary_id/term1_id",
    "target_id": "dataplex:term:project/location/glossary_id/term2_id",
    "type": RelationshipType.SYNONYM_OF,
    "properties": {
        "link_type": "synonym",
        "bidirectional": True,
        "cross_glossary": False,  # True if terms are in different glossaries
    },
    "confidence": 1.0,
}
```

#### RELATED_TO (Term ↔ Term, bidirectional)
```python
{
    "source_id": "dataplex:term:project/location/glossary_id/term1_id",
    "target_id": "dataplex:term:project/location/glossary_id/term2_id",
    "type": RelationshipType.RELATED_TO,
    "properties": {
        "link_type": "related",
        "bidirectional": True,
    },
    "confidence": 1.0,
}
```

#### DEFINES (Term → Data Asset/Column)
```python
{
    "source_id": "dataplex:term:project/location/glossary_id/term_id",
    "target_id": "bigquery:project.dataset.table.column_name",
    "type": RelationshipType.DEFINES,
    "properties": {
        "link_type": "definition",
        "target_type": "column",  # or "table", "dataset"
        "canonical_id": "bigquery://project/dataset/table",
    },
    "confidence": 1.0,
}
```

---

## 4. Configuration

### 4.1 Configuration Class

```python
@dataclass
class DataplexGlossaryExtractorConfig(PluginConfig):
    """Configuration for Dataplex Business Glossary extraction."""

    # Required: GCP project ID
    project_id: str

    # Required: GCP location (e.g., "us-central1", "global")
    location: str

    # Authentication method
    auth_method: AuthenticationMethod = AuthenticationMethod.APPLICATION_DEFAULT_CREDENTIALS

    # Optional: Path to service account key file
    credentials_path: Optional[str] = None

    # Filtering
    glossary_filter: Optional[List[str]] = None  # List of glossary IDs to include
    exclude_glossary_patterns: List[str] = field(default_factory=list)  # Regex patterns to exclude

    # Extraction options
    extract_synonyms: bool = True
    extract_related_terms: bool = True
    extract_definition_links: bool = True
    extract_contacts: bool = True
    extract_overviews: bool = True  # Can be large (up to 120KB per entity)

    # Cross-plugin linking
    resolve_asset_references: bool = True  # Resolve definition links to canonical IDs

    # Performance
    batch_size: int = 100
    max_retries: int = 3
    timeout_seconds: int = 300

    # Rate limiting (Dataplex API quota)
    requests_per_minute: int = 120

    # Incremental extraction
    incremental: bool = False
    since_timestamp: Optional[datetime] = None
```

### 4.2 YAML Configuration Example

```yaml
plugins:
  - name: DataplexGlossaryExtractor
    enabled: true
    plugin_class: DataplexGlossaryExtractor
    config:
      project_id: ${GCP_PROJECT_ID}
      location: "us-central1"
      auth_method: APPLICATION_DEFAULT_CREDENTIALS

      # Filter to specific glossaries
      glossary_filter:
        - "business-glossary"
        - "technical-glossary"

      # Exclude test glossaries
      exclude_glossary_patterns:
        - ".*test.*"
        - ".*staging.*"

      # Extraction options
      extract_synonyms: true
      extract_related_terms: true
      extract_definition_links: true
      extract_contacts: true
      extract_overviews: true

      # Cross-plugin linking
      resolve_asset_references: true

      # Performance
      batch_size: 100
      requests_per_minute: 120
```

---

## 5. Implementation

### 5.1 Main Extractor Class

```python
class DataplexGlossaryExtractor(KnowledgeExtractorPlugin, BatchExtractorMixin):
    """
    Extracts business glossary metadata from Google Cloud Dataplex.

    This extractor retrieves:
    - Glossaries (top-level containers)
    - GlossaryCategories (hierarchical groupings)
    - GlossaryTerms (business definitions)
    - Synonym relationships (term equivalence)
    - Related term relationships (conceptual associations)
    - Definition links (term-to-asset connections)

    Example:
        >>> config = DataplexGlossaryExtractorConfig(
        ...     project_id="my-project",
        ...     location="us-central1"
        ... )
        >>> extractor = DataplexGlossaryExtractor(config)
        >>> for result in extractor.extract():
        ...     print(f"Extracted {result.entity_count} entities")
    """

    def __init__(self, config: DataplexGlossaryExtractorConfig):
        super().__init__(config)
        self.config = config
        self._client: Optional[BusinessGlossaryServiceClient] = None
        self._catalog_client: Optional[CatalogServiceClient] = None
        self._credentials: Optional[Credentials] = None
        self._canonical_registry = CanonicalIdentifierRegistry()
        self.logger = get_logger(__name__)

        # Statistics tracking
        self._stats = {
            "glossaries_extracted": 0,
            "categories_extracted": 0,
            "terms_extracted": 0,
            "synonym_links_extracted": 0,
            "related_term_links_extracted": 0,
            "definition_links_extracted": 0,
            "errors": 0,
        }

    def get_metadata(self) -> PluginMetadata:
        return PluginMetadata(
            name="DataplexGlossaryExtractor",
            version="1.0.0",
            description="Extracts business glossary metadata from Google Cloud Dataplex",
            author="Knowledge Extraction Team",
            supported_sources=["dataplex_business_glossary"],
            requires_credentials=True,
            entity_types=[
                EntityType.GLOSSARY,
                EntityType.GLOSSARY_CATEGORY,
                EntityType.GLOSSARY_TERM,
            ],
            relationship_types=[
                RelationshipType.CONTAINS,
                RelationshipType.CATEGORIZED_IN,
                RelationshipType.SYNONYM_OF,
                RelationshipType.RELATED_TO,
                RelationshipType.DEFINES,
            ],
            supports_incremental=True,
            supports_batch=True,
        )

    def validate_config(self) -> bool:
        """Validate configuration and test connection."""
        if not self.config.project_id:
            raise ConfigurationException("project_id is required")

        if not self.config.location:
            raise ConfigurationException("location is required")

        # Test connection
        try:
            self._get_client()
            # List glossaries to verify access
            parent = f"projects/{self.config.project_id}/locations/{self.config.location}"
            request = ListGlossariesRequest(parent=parent, page_size=1)
            list(self._client.list_glossaries(request=request))
            return True
        except PermissionDenied as e:
            raise ConnectionException(
                f"Permission denied accessing Dataplex Glossary API: {e}",
                details={"project_id": self.config.project_id}
            )
        except GoogleAPIError as e:
            raise ConnectionException(
                f"Failed to connect to Dataplex Glossary API: {e}",
                details={"project_id": self.config.project_id}
            )

    def _get_source_identifier(self) -> str:
        return f"projects/{self.config.project_id}/locations/{self.config.location}"

    def extract(self) -> Iterator[ExtractionResult]:
        """
        Extract all glossary metadata.

        Yields ExtractionResult batches containing:
        - Glossary entities
        - Category entities (with hierarchy)
        - Term entities
        - All relationship types
        """
        self.logger.info(
            "Starting Dataplex Glossary extraction",
            extra={"project_id": self.config.project_id, "location": self.config.location}
        )

        try:
            # Phase 1: Extract glossaries
            for result in self._extract_glossaries():
                yield result

            # Phase 2: Extract categories (for all glossaries)
            for result in self._extract_categories():
                yield result

            # Phase 3: Extract terms (for all glossaries)
            for result in self._extract_terms():
                yield result

            # Phase 4: Extract relationship links
            if self.config.extract_synonyms:
                for result in self._extract_synonym_links():
                    yield result

            if self.config.extract_related_terms:
                for result in self._extract_related_term_links():
                    yield result

            if self.config.extract_definition_links:
                for result in self._extract_definition_links():
                    yield result

            self.logger.info(
                "Completed Dataplex Glossary extraction",
                extra={"stats": self._stats}
            )

        except GoogleAPIError as e:
            self.add_error(f"Extraction failed: {e}")
            raise ExtractionException(f"Failed to extract glossary data: {e}")
```

### 5.2 Glossary Extraction

```python
def _extract_glossaries(self) -> Iterator[ExtractionResult]:
    """Extract all glossaries."""
    parent = f"projects/{self.config.project_id}/locations/{self.config.location}"

    request = ListGlossariesRequest(
        parent=parent,
        page_size=self.config.batch_size,
    )

    entities = []
    relationships = []

    for glossary in self._list_glossaries_with_retry(request):
        if not self._should_include_glossary(glossary):
            continue

        entity = self._create_glossary_entity(glossary)
        entities.append(entity)
        self._stats["glossaries_extracted"] += 1

        # Yield batch if full
        if len(entities) >= self.config.batch_size:
            yield self.create_batch_result(entities, relationships)
            entities = []
            relationships = []

    # Yield remaining
    if entities:
        yield self.create_batch_result(entities, relationships)

def _create_glossary_entity(self, glossary: Glossary) -> ExtractedEntity:
    """Create entity from Glossary resource."""
    glossary_dict = MessageToDict(glossary._pb) if hasattr(glossary, '_pb') else {}

    # Parse name to extract components
    # Format: projects/{project}/locations/{location}/glossaries/{glossary_id}
    name_parts = glossary.name.split('/')
    glossary_id = name_parts[-1] if len(name_parts) >= 6 else glossary.name

    return ExtractedEntity(
        id=f"dataplex:glossary:{self.config.project_id}/{self.config.location}/{glossary_id}",
        type=EntityType.GLOSSARY,
        source_plugin="dataplex_glossary",
        properties={
            "name": glossary.name,
            "display_name": glossary.display_name,
            "description": glossary.description,
            "overview": glossary.overview if self.config.extract_overviews else None,
            "project_id": self.config.project_id,
            "location": self.config.location,
            "glossary_id": glossary_id,
            "create_time": glossary_dict.get("createTime"),
            "update_time": glossary_dict.get("updateTime"),
        },
        metadata={
            "extraction_timestamp": datetime.utcnow().isoformat(),
            "source_api": "BusinessGlossaryServiceClient",
        }
    )
```

### 5.3 Category Extraction (Hierarchical)

```python
def _extract_categories(self) -> Iterator[ExtractionResult]:
    """Extract all categories for all glossaries."""
    for glossary_name in self._extracted_glossaries:
        request = ListGlossaryCategoriesRequest(
            parent=glossary_name,
            page_size=self.config.batch_size,
        )

        entities = []
        relationships = []

        for category in self._list_categories_with_retry(request):
            entity = self._create_category_entity(category)
            entities.append(entity)
            self._stats["categories_extracted"] += 1

            # Create CONTAINS relationship (Glossary → Category)
            glossary_id = self._extract_glossary_id(category.name)
            relationships.append(ExtractedRelationship(
                source_id=f"dataplex:glossary:{self.config.project_id}/{self.config.location}/{glossary_id}",
                target_id=entity.id,
                type=RelationshipType.CONTAINS,
                properties={"relationship_type": "glossary_category_containment"},
                confidence=1.0,
            ))

            # Handle nested categories
            if hasattr(category, 'parent_category') and category.parent_category:
                parent_cat_id = self._extract_category_id(category.parent_category)
                relationships.append(ExtractedRelationship(
                    source_id=f"dataplex:category:{self.config.project_id}/{self.config.location}/{glossary_id}/{parent_cat_id}",
                    target_id=entity.id,
                    type=RelationshipType.CONTAINS,
                    properties={"relationship_type": "category_subcategory_containment"},
                    confidence=1.0,
                ))

            if len(entities) >= self.config.batch_size:
                yield self.create_batch_result(entities, relationships)
                entities = []
                relationships = []

        if entities:
            yield self.create_batch_result(entities, relationships)
```

### 5.4 Term Extraction

```python
def _extract_terms(self) -> Iterator[ExtractionResult]:
    """Extract all terms for all glossaries."""
    for glossary_name in self._extracted_glossaries:
        request = ListGlossaryTermsRequest(
            parent=glossary_name,
            page_size=self.config.batch_size,
        )

        entities = []
        relationships = []

        for term in self._list_terms_with_retry(request):
            entity = self._create_term_entity(term)
            entities.append(entity)
            self._stats["terms_extracted"] += 1

            # Store term for link extraction
            self._extracted_terms[term.name] = entity

            # Create CATEGORIZED_IN relationship if term has a parent category
            if hasattr(term, 'parent_category') and term.parent_category:
                category_id = self._extract_category_id(term.parent_category)
                glossary_id = self._extract_glossary_id(term.name)
                relationships.append(ExtractedRelationship(
                    source_id=entity.id,
                    target_id=f"dataplex:category:{self.config.project_id}/{self.config.location}/{glossary_id}/{category_id}",
                    type=RelationshipType.CATEGORIZED_IN,
                    properties={},
                    confidence=1.0,
                ))

            if len(entities) >= self.config.batch_size:
                yield self.create_batch_result(entities, relationships)
                entities = []
                relationships = []

        if entities:
            yield self.create_batch_result(entities, relationships)
```

### 5.5 Link Extraction

```python
def _extract_synonym_links(self) -> Iterator[ExtractionResult]:
    """Extract synonym relationships between terms."""
    relationships = []
    processed_pairs = set()  # Avoid duplicate bidirectional links

    for term_name, term_entity in self._extracted_terms.items():
        # Fetch full term to get synonym links
        term = self._get_term_with_retry(term_name)

        if hasattr(term, 'synonyms') and term.synonyms:
            for synonym_ref in term.synonyms:
                # Create unique pair key
                pair_key = tuple(sorted([term_name, synonym_ref]))
                if pair_key in processed_pairs:
                    continue
                processed_pairs.add(pair_key)

                synonym_entity_id = self._term_name_to_entity_id(synonym_ref)
                relationships.append(ExtractedRelationship(
                    source_id=term_entity.id,
                    target_id=synonym_entity_id,
                    type=RelationshipType.SYNONYM_OF,
                    properties={
                        "link_type": "synonym",
                        "bidirectional": True,
                    },
                    confidence=1.0,
                ))
                self._stats["synonym_links_extracted"] += 1

        if len(relationships) >= self.config.batch_size:
            yield self.create_batch_result([], relationships)
            relationships = []

    if relationships:
        yield self.create_batch_result([], relationships)

def _extract_definition_links(self) -> Iterator[ExtractionResult]:
    """Extract definition links (term → data asset/column)."""
    relationships = []

    for term_name, term_entity in self._extracted_terms.items():
        term = self._get_term_with_retry(term_name)

        if hasattr(term, 'related_entries') and term.related_entries:
            for entry_ref in term.related_entries:
                # Resolve entry reference to canonical ID
                if self.config.resolve_asset_references:
                    canonical_id = self._resolve_entry_to_canonical_id(entry_ref)
                else:
                    canonical_id = entry_ref

                if canonical_id:
                    relationships.append(ExtractedRelationship(
                        source_id=term_entity.id,
                        target_id=canonical_id,
                        type=RelationshipType.DEFINES,
                        properties={
                            "link_type": "definition",
                            "original_reference": entry_ref,
                        },
                        confidence=1.0,
                    ))
                    self._stats["definition_links_extracted"] += 1

        if len(relationships) >= self.config.batch_size:
            yield self.create_batch_result([], relationships)
            relationships = []

    if relationships:
        yield self.create_batch_result([], relationships)
```

### 5.6 Cross-Plugin Reference Resolution

```python
def _resolve_entry_to_canonical_id(self, entry_ref: str) -> Optional[str]:
    """
    Resolve a Dataplex entry reference to a canonical ID.

    This enables linking glossary terms to entities extracted by other plugins
    (e.g., BigQuery tables extracted by BigQueryExtractor).

    Args:
        entry_ref: Entry reference (e.g., "projects/.../entries/...")

    Returns:
        Canonical ID (e.g., "bigquery://project/dataset/table") or None
    """
    try:
        # Look up entry to get entry_source
        if not self._catalog_client:
            self._catalog_client = CatalogServiceClient(credentials=self._credentials)

        request = LookupEntryRequest(name=entry_ref)
        entry = self._catalog_client.lookup_entry(request=request)

        # Extract entry_source.resource
        if hasattr(entry, 'entry_source') and entry.entry_source:
            resource = entry.entry_source.resource
            return self._canonical_registry.from_dataplex_entry_source(resource)

        return None

    except (NotFound, GoogleAPIError) as e:
        self.logger.warning(f"Could not resolve entry reference: {entry_ref}", exc_info=e)
        return None
```

---

## 6. Testing Strategy

### 6.1 Unit Tests

**File**: `tests/unit/test_dataplex_glossary_extractor.py`

```python
class TestDataplexGlossaryExtractorConfig:
    """Test configuration validation."""

    def test_valid_config(self):
        """Test valid configuration."""
        config = DataplexGlossaryExtractorConfig(
            project_id="test-project",
            location="us-central1"
        )
        assert config.project_id == "test-project"
        assert config.batch_size == 100

    def test_missing_project_id_raises(self):
        """Test that missing project_id raises ConfigurationException."""
        with pytest.raises(ConfigurationException):
            config = DataplexGlossaryExtractorConfig(
                project_id="",
                location="us-central1"
            )
            extractor = DataplexGlossaryExtractor(config)
            extractor.validate_config()

class TestGlossaryExtraction:
    """Test glossary entity extraction."""

    @pytest.fixture
    def mock_client(self):
        """Create mock BusinessGlossaryServiceClient."""
        with patch('knowledge_extraction.plugins.dataplex_glossary_extractor.BusinessGlossaryServiceClient') as mock:
            yield mock

    def test_extract_glossary_entity(self, mock_client, glossary_fixture):
        """Test creating entity from Glossary resource."""
        config = DataplexGlossaryExtractorConfig(
            project_id="test-project",
            location="us-central1"
        )
        extractor = DataplexGlossaryExtractor(config)

        entity = extractor._create_glossary_entity(glossary_fixture)

        assert entity.type == EntityType.GLOSSARY
        assert "test-project" in entity.id
        assert entity.properties["display_name"] == "Test Glossary"

class TestCategoryExtraction:
    """Test category entity extraction with hierarchy."""

    def test_nested_category_relationships(self, mock_client):
        """Test that nested categories create proper CONTAINS relationships."""
        # ... test implementation

    def test_category_nesting_level(self, mock_client):
        """Test that nesting level is correctly determined."""
        # ... test implementation

class TestTermExtraction:
    """Test term entity extraction."""

    def test_extract_term_with_category(self, mock_client, term_fixture):
        """Test term extraction with CATEGORIZED_IN relationship."""
        # ... test implementation

    def test_extract_term_contacts(self, mock_client, term_with_contacts):
        """Test that contacts are correctly extracted."""
        # ... test implementation

class TestSynonymLinkExtraction:
    """Test synonym relationship extraction."""

    def test_synonym_bidirectional(self, mock_client):
        """Test that synonym links are bidirectional (only one link created)."""
        # ... test implementation

    def test_cross_glossary_synonyms(self, mock_client):
        """Test synonyms between terms in different glossaries."""
        # ... test implementation

class TestDefinitionLinkExtraction:
    """Test definition link extraction (term → data asset)."""

    def test_definition_link_to_bigquery_table(self, mock_client, mock_catalog_client):
        """Test definition link resolves to BigQuery canonical ID."""
        # ... test implementation

    def test_definition_link_to_column(self, mock_client, mock_catalog_client):
        """Test definition link to specific column."""
        # ... test implementation

class TestFiltering:
    """Test glossary filtering."""

    def test_include_filter(self, mock_client):
        """Test glossary_filter includes only specified glossaries."""
        # ... test implementation

    def test_exclude_pattern(self, mock_client):
        """Test exclude_glossary_patterns filters out matching glossaries."""
        # ... test implementation
```

### 6.2 Test Fixtures

**File**: `tests/fixtures/glossary_fixtures.py`

```python
def create_mock_glossary(
    glossary_id: str = "test-glossary",
    display_name: str = "Test Glossary",
    description: str = "A test glossary",
    project_id: str = "test-project",
    location: str = "us-central1",
) -> Mock:
    """Create a mock Glossary object."""
    glossary = Mock()
    glossary.name = f"projects/{project_id}/locations/{location}/glossaries/{glossary_id}"
    glossary.display_name = display_name
    glossary.description = description
    glossary.overview = "Detailed overview..."
    glossary._pb = Mock()
    return glossary

def create_mock_category(
    category_id: str = "test-category",
    glossary_id: str = "test-glossary",
    parent_category_id: Optional[str] = None,
    nesting_level: int = 0,
) -> Mock:
    """Create a mock GlossaryCategory object."""
    category = Mock()
    category.name = f"projects/test-project/locations/us-central1/glossaries/{glossary_id}/categories/{category_id}"
    category.display_name = f"Category {category_id}"
    category.description = "Test category description"
    if parent_category_id:
        category.parent_category = f"projects/test-project/locations/us-central1/glossaries/{glossary_id}/categories/{parent_category_id}"
    else:
        category.parent_category = None
    return category

def create_mock_term(
    term_id: str = "test-term",
    glossary_id: str = "test-glossary",
    category_id: Optional[str] = None,
    synonyms: List[str] = None,
    related_terms: List[str] = None,
    related_entries: List[str] = None,
) -> Mock:
    """Create a mock GlossaryTerm object."""
    term = Mock()
    term.name = f"projects/test-project/locations/us-central1/glossaries/{glossary_id}/terms/{term_id}"
    term.display_name = f"Term {term_id}"
    term.description = "Test term description"
    if category_id:
        term.parent_category = f"projects/test-project/locations/us-central1/glossaries/{glossary_id}/categories/{category_id}"
    else:
        term.parent_category = None
    term.synonyms = synonyms or []
    term.related_terms = related_terms or []
    term.related_entries = related_entries or []
    return term
```

### 6.3 Integration Tests

**File**: `tests/e2e/test_dataplex_glossary_extraction.py`

```python
@pytest.mark.e2e
@pytest.mark.skipif(
    not os.getenv("GCP_PROJECT_ID"),
    reason="GCP_PROJECT_ID not set"
)
class TestDataplexGlossaryE2E:
    """End-to-end tests for Dataplex Glossary extraction."""

    def test_full_extraction_workflow(self, gcp_project_id, test_glossary):
        """Test complete extraction workflow."""
        config = DataplexGlossaryExtractorConfig(
            project_id=gcp_project_id,
            location="us-central1",
            glossary_filter=[test_glossary],
        )
        extractor = DataplexGlossaryExtractor(config)

        results = list(extractor.extract())

        # Verify entities extracted
        all_entities = [e for r in results for e in r.entities]
        all_relationships = [r for result in results for r in result.relationships]

        assert len(all_entities) > 0
        assert any(e.type == EntityType.GLOSSARY for e in all_entities)
        assert any(e.type == EntityType.GLOSSARY_TERM for e in all_entities)

    def test_synonym_extraction(self, gcp_project_id, test_glossary_with_synonyms):
        """Test that synonym relationships are correctly extracted."""
        # ... test implementation

    def test_definition_link_extraction(self, gcp_project_id, test_glossary_with_links):
        """Test that definition links resolve to correct assets."""
        # ... test implementation
```

---

## 7. Success Criteria

### 7.1 Functional Requirements

| Requirement | Target | Validation Method |
|-------------|--------|-------------------|
| Extract glossaries | 100% | Unit test + E2E test |
| Extract categories (nested) | 100% | Unit test + E2E test |
| Extract terms | 100% | Unit test + E2E test |
| Extract synonyms | 100% | Unit test + E2E test |
| Extract related terms | 100% | Unit test + E2E test |
| Extract definition links | 100% | Unit test + E2E test |
| Resolve cross-plugin references | >90% | E2E test |
| Handle API errors gracefully | 100% | Unit test |

### 7.2 Performance Requirements

| Metric | Target | Validation Method |
|--------|--------|-------------------|
| 1000 terms extraction | <5 minutes | Performance test |
| Memory usage | <500MB | Profiling |
| API rate limit handling | No 429 errors | Integration test |

### 7.3 Quality Requirements

| Metric | Target | Validation Method |
|--------|--------|-------------------|
| Code coverage | >80% | pytest-cov |
| No critical bugs | 0 | Testing + code review |
| Documentation | Complete | Manual review |

---

## 8. Implementation Plan

### 8.1 Phase Breakdown

| Phase | Task | Hours | Dependencies |
|-------|------|-------|--------------|
| 1 | Configuration class | 4 | None |
| 2 | Main extractor scaffold | 4 | Phase 1 |
| 3 | Glossary extraction | 4 | Phase 2 |
| 4 | Category extraction (hierarchical) | 6 | Phase 3 |
| 5 | Term extraction | 4 | Phase 4 |
| 6 | Synonym/Related link extraction | 4 | Phase 5 |
| 7 | Definition link extraction | 6 | Phase 5 |
| 8 | Cross-plugin resolution | 4 | Phase 7 |
| 9 | Unit tests | 8 | All phases |
| 10 | Integration tests | 6 | Phase 9 |
| 11 | Documentation | 4 | All phases |

**Total: 54 hours**

### 8.2 Deliverables

**Source Files**:
- `knowledge_extraction/plugins/dataplex_glossary_extractor.py` (~800 lines)

**Test Files**:
- `tests/unit/test_dataplex_glossary_extractor.py` (~600 lines)
- `tests/fixtures/glossary_fixtures.py` (~200 lines)
- `tests/e2e/test_dataplex_glossary_extraction.py` (~300 lines)

**Documentation**:
- This TDD document
- Inline code documentation
- Updated README with usage examples

---

## 9. Risks and Mitigations

### 9.1 Technical Risks

| Risk | Probability | Impact | Mitigation |
|------|-------------|--------|------------|
| API rate limiting | Medium | Medium | Implement rate limiter with backoff |
| Large overview fields | Medium | Low | Make overview extraction configurable |
| Cross-glossary synonyms | Low | Medium | Handle gracefully with logging |
| Missing entry references | Medium | Low | Log warnings, continue extraction |

### 9.2 Dependencies

| Dependency | Risk | Mitigation |
|------------|------|------------|
| google-cloud-dataplex | Low | Pin version, test upgrades |
| BusinessGlossaryServiceClient | Low | API is GA, stable |
| CatalogServiceClient (for resolution) | Low | Already used by Catalog extractor |

---

## 10. Appendices

### 10.1 API Reference

- [BusinessGlossaryServiceClient](https://docs.cloud.google.com/python/docs/reference/dataplex/latest/google.cloud.dataplex_v1.services.business_glossary_service.BusinessGlossaryServiceClient)
- [Manage Business Glossary](https://docs.cloud.google.com/dataplex/docs/manage-glossaries)
- [Dataplex Universal Catalog Overview](https://cloud.google.com/dataplex/docs/dataplex-glossary)

### 10.2 Example Neo4j Queries

```cypher
// Find all terms in a glossary
MATCH (g:GLOSSARY)-[:CONTAINS*]->(t:GLOSSARY_TERM)
WHERE g.display_name = "Business Glossary"
RETURN t.display_name, t.description

// Find synonymous terms
MATCH (t1:GLOSSARY_TERM)-[:SYNONYM_OF]-(t2:GLOSSARY_TERM)
RETURN t1.display_name, t2.display_name

// Find terms that define a specific table
MATCH (t:GLOSSARY_TERM)-[:DEFINES]->(table:BIGQUERY_TABLE)
WHERE table.table_id = "customers"
RETURN t.display_name, t.description

// Find term hierarchy
MATCH path = (g:GLOSSARY)-[:CONTAINS]->(c:GLOSSARY_CATEGORY)-[:CONTAINS*0..2]->(t:GLOSSARY_TERM)
RETURN path
```

### 10.3 Related Documents

- ADR-003: Dataplex Asset Organization Strategy
- ADR-004: Dataplex to BigQuery Entity Mapping
- DATAPLEX_CATALOG_EXTRACTOR_TDD.md
- DATAPLEX_LINEAGE_EXTRACTOR_TDD.md

---

**Document History**

| Version | Date | Author | Changes |
|---------|------|--------|---------|
| 1.0 | 2025-11-30 | Knowledge Extraction Team | Initial version |
