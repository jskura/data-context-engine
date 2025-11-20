# ADR-003: Canonical Identifier Format

**Status**: Accepted
**Date**: 2025-01-20
**Decision Makers**: Knowledge Extraction Team, Architecture Team
**Stakeholders**: Plugin Developers, Data Engineering, Integration Teams

## Context

Our knowledge extraction platform integrates multiple extractors (BigQuery, dbt, Dataplex, GCS, etc.), each creating entities with plugin-specific ID formats. This creates challenges for cross-plugin entity resolution and relationship creation.

### The Duplication Problem

**Scenario**: A BigQuery table is automatically ingested into Dataplex Universal Catalog.

```
BigQueryExtractor creates:
  Entity ID: "bigquery:my-project.analytics.customers"
  Type: TABLE

DataplexCatalogExtractor creates:
  Entity ID: "dataplex:entry:my-project/global/entryGroups/bigquery/entries/analytics.customers"
  Type: ENTRY
```

**Result**: Two separate entities in the knowledge graph representing the **same physical table**.

### The Challenge

1. **Cross-Plugin References**: Dataplex extractor needs to create `SAME_AS` relationships to BigQuery entities, but how does it know the BigQuery plugin's ID format?

2. **Format Coupling**: Hardcoding ID conversions creates tight coupling between plugins:
   ```python
   # Fragile: Dataplex extractor knows BigQuery ID format
   bigquery_id = f"bigquery:{project}.{dataset}.{table}"
   ```

3. **Format Changes**: If BigQuery extractor changes its ID format, all dependent code breaks

4. **System Agnostic IDs**: Need a way to identify resources independent of any specific plugin

### Current Problemat Plugin-Specific ID Formats

```python
# Each plugin has its own format
"bigquery:project.dataset.table"                  # BigQuery
"dbt_model:analytics.staging.stg_customers"        # dbt
"dataplex:entry:project/global/entryGroups/..."   # Dataplex
"gcs:bucket/path/to/object"                        # GCS
```

**Issues**:
- No common structure
- Cannot identify equivalent entities
- Cannot convert between formats without hardcoding
- No system-agnostic representation

## Decision

**We will implement a CanonicalIdentifierRegistry that uses URI-style canonical identifiers as a system-agnostic representation, enabling bidirectional conversion between canonical IDs and plugin-specific IDs.**

### Canonical ID Format

**Standard URI Format**: `{system}://{hierarchical-path}`

```
bigquery://project/dataset/table
gcs://bucket/path/to/object
s3://bucket/path/to/object
dataplex://project/location/entryGroup/entry
dbt://project/model_path
```

### Architecture

```
┌─────────────────────────────────────────┐
│  CanonicalIdentifierRegistry           │
├─────────────────────────────────────────┤
│ from_dataplex_entry_source(resource)   │
│   → canonical_id                        │
│                                          │
│ to_plugin_entity_id(canonical_id, plugin)│
│   → plugin_entity_id                    │
├─────────────────────────────────────────┤
│ Parsers:                                │
│   ├── _parse_bigquery_resource()       │
│   ├── _parse_gcs_resource()            │
│   └── _parse_s3_resource()             │
├─────────────────────────────────────────┤
│ Converters:                             │
│   ├── _to_bigquery_id()                │
│   ├── _to_dataplex_id()                │
│   ├── _to_gcs_id()                     │
│   └── _to_dbt_id()                     │
└─────────────────────────────────────────┘
```

### Core Implementation

```python
class CanonicalIdentifierRegistry:
    """Registry for converting between plugin IDs and canonical identifiers."""

    @staticmethod
    def from_dataplex_entry_source(resource: str) -> Optional[str]:
        """
        Convert Dataplex entry_source.resource to canonical identifier.

        Args:
            resource: "//bigquery.googleapis.com/projects/X/datasets/Y/tables/Z"

        Returns:
            "bigquery://X/Y/Z"
        """
        if "bigquery.googleapis.com" in resource:
            return CanonicalIdentifierRegistry._parse_bigquery_resource(resource)
        elif "storage.googleapis.com" in resource:
            return CanonicalIdentifierRegistry._parse_gcs_resource(resource)
        # Add more as needed
        return None

    @staticmethod
    def to_plugin_entity_id(canonical_id: str, plugin: str) -> str:
        """
        Convert canonical ID to plugin-specific entity ID.

        Args:
            canonical_id: "bigquery://project/dataset/table"
            plugin: "bigquery" or "dataplex"

        Returns:
            Plugin-specific ID

        Examples:
            to_plugin_entity_id("bigquery://p/d/t", "bigquery")
              → "bigquery:p.d.t"

            to_plugin_entity_id("bigquery://p/d/t", "dataplex")
              → "dataplex:entry:p/global/entryGroups/bigquery/entries/d.t"
        """
        if plugin == "bigquery":
            return CanonicalIdentifierRegistry._to_bigquery_id(canonical_id)
        elif plugin == "dataplex":
            return CanonicalIdentifierRegistry._to_dataplex_id(canonical_id)
        # Add more as needed
        raise ValueError(f"Unknown plugin: {plugin}")
```

### Example Flow

```python
# In Dataplex extractor
entry_source = "//bigquery.googleapis.com/projects/my-proj/datasets/analytics/tables/customers"

# Step 1: Convert to canonical ID
canonical_id = CanonicalIdentifierRegistry.from_dataplex_entry_source(entry_source)
# Result: "bigquery://my-proj/analytics/customers"

# Step 2: Convert to BigQuery plugin ID
bigquery_entity_id = CanonicalIdentifierRegistry.to_plugin_entity_id(
    canonical_id,
    "bigquery"
)
# Result: "bigquery:my-proj.analytics.customers"

# Step 3: Create SAME_AS relationship
relationship = ExtractedRelationship(
    source_id=dataplex_entry_id,
    target_id=bigquery_entity_id,
    type=RelationshipType.SAME_AS,
    properties={"canonical_id": canonical_id},
    confidence=1.0,
)
```

## Use Cases Enabled

### 1. Cross-Plugin Entity Resolution

**Query**: "Find all entities representing the same resource across plugins"

```cypher
MATCH (e1)-[:SAME_AS]-(e2)
WHERE e1.properties.canonical_id = "bigquery://project/dataset/table"
RETURN e1, e2
```

### 2. Plugin-Independent Queries

**Query**: "Show all BigQuery tables regardless of which plugin extracted them"

```cypher
MATCH (e)
WHERE e.properties.canonical_id STARTS WITH "bigquery://"
RETURN e
```

### 3. Deduplication Strategy

**Scenario**: User runs both BigQuery and Dataplex extractors

**Solution**: Storage layer can:
- Detect duplicates using canonical IDs
- Create SAME_AS relationships automatically
- Merge metadata from both sources

### 4. Plugin Format Evolution

**Scenario**: BigQuery extractor changes ID format from `bigquery:project.dataset.table` to `bigquery:project/dataset/table`

**Impact**: Minimal - canonical IDs remain unchanged, only converter logic updates

## Consequences

### Benefits

1. **Decoupling**: Plugins don't need to know each other's ID formats
2. **Maintainability**: ID format changes isolated to registry
3. **Discoverability**: Canonical IDs are human-readable URIs
4. **Flexibility**: Easy to add new plugins and systems
5. **Deduplication**: Enables automatic duplicate detection
6. **Integration**: Standard URI format familiar to developers

### Costs

1. **Additional Layer**: Adds abstraction layer (registry)
2. **Conversion Overhead**: Small performance cost for ID conversion
3. **Registry Maintenance**: Must update registry when adding systems
4. **ID Storage**: May store both plugin ID and canonical ID

**Mitigation**: Benefits significantly outweigh costs

### Performance Considerations

**Conversion Cost**: O(1) string operations, negligible
**Storage**: Canonical IDs add ~50-100 bytes per entity
**Query Impact**: None (canonical IDs stored as properties, indexed)

## Alternatives Considered

### Alternative 1: Hardcoded Conversions

**Approach**: Each plugin hardcodes conversion logic for other plugins

```python
# In Dataplex extractor
def _to_bigquery_id(table_ref):
    parts = table_ref.split(".")
    return f"bigquery:{parts[0]}.{parts[1]}.{parts[2]}"
```

**Rejected Because**:
- Tight coupling between plugins
- Breaks when ID formats change
- Duplicated conversion logic
- Cannot add new plugins without updating all others

### Alternative 2: UUID-Based Canonical IDs

**Approach**: Generate UUIDs as canonical identifiers

```python
canonical_id = uuid.uuid5(NAMESPACE, resource_uri)
# Result: "550e8400-e29b-41d4-a716-446655440000"
```

**Rejected Because**:
- Not human-readable
- Cannot derive from ID what resource it represents
- Requires lookup table to map UUID to resource
- Debugging and logging more difficult

### Alternative 3: Single Canonical Entity

**Approach**: Merge all plugin entities into one canonical entity

```python
# Instead of:
bigquery_entity + dataplex_entry + SAME_AS_relationship

# Use:
canonical_entity (merged properties from all plugins)
```

**Rejected Because**:
- Loses plugin-specific metadata
- Cannot query from plugin perspective
- Complex merging logic
- Cannot distinguish metadata sources

### Alternative 4: No Canonical IDs (Accept Duplication)

**Approach**: Allow duplicate entities, rely on manual deduplication

**Rejected Because**:
- Poor user experience (duplicate search results)
- Inaccurate graph queries (overcounting)
- Manual deduplication doesn't scale
- Loses cross-plugin insights

### Alternative 5: Graph Database-Generated IDs

**Approach**: Let Neo4j generate internal IDs, use properties for matching

**Rejected Because**:
- Internal IDs not stable across loads
- Cannot reference entities before graph creation
- Difficult to debug and trace
- No standardization across deployments

## Implementation Notes

### Canonical ID Format Rules

1. **Scheme**: System type (bigquery, gcs, s3, dbt, dataplex)
2. **Hierarchical Path**: Resource hierarchy separated by `/`
3. **No Query String**: Avoid `?` and `&` for simplicity
4. **Lowercase**: Normalize to lowercase for consistency
5. **URL-Safe**: Use `-` instead of `_` where appropriate

### Format Examples

```
BigQuery:
  bigquery://project-id/dataset_name/table_name
  bigquery://project-id/dataset_name/table_name/column_name

GCS:
  gcs://bucket-name/path/to/object

S3:
  s3://bucket-name/path/to/object

dbt:
  dbt://project-name/model/path/model_name

Dataplex:
  dataplex://project-id/location/entry-group/entry-id
```

### Plugin Integration

Each plugin should:

```python
class PluginExtractor:
    def _extract_entity(self, resource):
        # Create canonical ID
        canonical_id = self._to_canonical_id(resource)

        # Store in properties
        properties = {
            "canonical_id": canonical_id,
            # ... other properties
        }

        # Create entity with plugin-specific ID
        entity = ExtractedEntity(
            id=self._build_plugin_id(resource),
            properties=properties,
        )
```

### Testing Strategy

Tests should cover:
- Parsing all supported resource URI formats
- Converting to all plugin ID formats
- Round-trip conversions (canonical → plugin → canonical)
- Edge cases (special characters, nested paths)
- Error handling (invalid formats)

## References

- [URI Syntax (RFC 3986)](https://www.rfc-editor.org/rfc/rfc3986)
- [Dataplex Catalog Extractor TDD](../tdd/DATAPLEX_CATALOG_EXTRACTOR_TDD.md)
- [Dataplex Critical Analysis](../tdd/DATAPLEX_CATALOG_EXTRACTOR_CRITICAL_ANALYSIS.md)
- [Registry Pattern](https://martinfowler.com/eaaCatalog/registry.html)

## Decision Log

- **2025-01-20**: Decision proposed based on critical analysis finding (#2)
- **2025-01-20**: Approved after evaluating alternatives
- **2025-01-20**: ADR documented, ready for implementation
- **Next**: Implement CanonicalIdentifierRegistry with BigQuery, GCS, and Dataplex converters

## Related ADRs

- **ADR-004**: Cross-Plugin Entity Resolution (uses canonical IDs for SAME_AS relationships)
- **ADR-002**: Aspect Parser Registry (lineage aspects use canonical IDs)

## Future Considerations

### Additional Systems

As we add more systems, extend the registry:

```python
# Future additions
@staticmethod
def _parse_snowflake_resource(resource: str) -> str:
    """Parse Snowflake resource to canonical ID."""
    # snowflake://account.region/database/schema/table
    pass

@staticmethod
def _to_looker_id(canonical_id: str) -> str:
    """Convert canonical ID to Looker explore ID."""
    # looker:model_name.explore_name.view_name
    pass
```

### Versioning

If canonical ID format needs to change:
1. Add version prefix: `v2:bigquery://...`
2. Maintain backward compatibility in converters
3. Provide migration tools

### Federation

For multi-org deployments, add org prefix:
```
canonical_id = f"{org_id}:bigquery://project/dataset/table"
```
