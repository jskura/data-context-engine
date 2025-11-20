# ADR-004: Cross-Plugin Entity Resolution Strategy

**Status**: Accepted
**Date**: 2025-01-20
**Decision Makers**: Knowledge Extraction Team, Architecture Team
**Stakeholders**: Data Engineering, Platform Users, Query Developers

## Context

Our platform integrates multiple knowledge extractors (BigQuery, dbt, Dataplex, GCS, etc.) that may extract metadata for the same physical resources. This creates a critical question: **How do we represent the same resource extracted by different plugins?**

### The Duplication Scenario

**Real Example**: A BigQuery table `my-project.analytics.customers`

1. **BigQueryExtractor** scans the project:
   ```
   Entity ID: "bigquery:my-project.analytics.customers"
   Type: TABLE
   Properties:
     - row_count: 1,500,000
     - size_bytes: 450,000,000
     - schema: [customer_id, name, email, ...]
     - last_modified: 2025-01-20T08:00:00Z
   ```

2. **DataplexCatalogExtractor** finds the same table (auto-ingested into Dataplex):
   ```
   Entity ID: "dataplex:entry:my-project/global/entryGroups/bigquery/entries/analytics.customers"
   Type: ENTRY
   Properties:
     - entry_type: "bigquery.table"
     - aspects:
         - data_quality: {completeness_score: 0.98, ...}
         - data_ownership: {owner: "data-team", ...}
         - business_glossary: {terms: ["Customer", "PII"], ...}
     - tags: {pii: true, critical: true}
   ```

3. **dbtExtractor** references it as a source:
   ```
   Entity ID: "dbt_source:analytics.raw.customers"
   Type: DBT_SOURCE
   Properties:
     - source_name: "raw"
     - freshness: {warn_after: {count: 12, period: "hour"}}
     - tests: [not_null(customer_id), unique(customer_id)]
   ```

**Question**: Should we create 3 separate entities, 1 merged entity, or 3 entities with relationships?

### Requirements

1. **Preserve All Metadata**: Don't lose plugin-specific information
2. **Enable Multi-Perspective Queries**: Query from any plugin's viewpoint
3. **Support Comparison**: Compare metadata quality across plugins
4. **Enable Enrichment**: Combine metadata from multiple sources
5. **Track Provenance**: Know which plugin provided which metadata
6. **Handle Timing**: Plugins may run at different times
7. **Support Conflicts**: Handle disagreements between plugins

### Challenges

**If We Merge Entities**:
- Complex merging logic (which property wins?)
- Loses provenance (can't tell metadata source)
- Can't query plugin-specific views
- Difficult to update one plugin's data without affecting others

**If We Keep Separate Without Links**:
- Duplicate search results
- Inaccurate counts (3 entities = 3 tables?)
- No cross-plugin insights
- Poor user experience

## Decision

**We will keep separate plugin-specific entities and connect them with SAME_AS relationships, using canonical identifiers as the equivalence key.**

### Strategy: Linked Entities with SAME_AS Relationships

```
┌─────────────────────────┐
│ BigQuery Entity         │
│ ID: bigquery:p.d.t      │
│ Properties:             │
│   - row_count           │
│   - schema              │
│   - canonical_id        │
└──────────┬──────────────┘
           │
           │ SAME_AS
           │ {canonical_id: "bigquery://p/d/t"}
           │
┌──────────▼──────────────┐
│ Dataplex Entity         │
│ ID: dataplex:entry:...  │
│ Properties:             │
│   - aspects             │
│   - tags                │
│   - canonical_id        │
└──────────┬──────────────┘
           │
           │ SAME_AS
           │ {canonical_id: "bigquery://p/d/t"}
           │
┌──────────▼──────────────┐
│ dbt Source Entity       │
│ ID: dbt_source:...      │
│ Properties:             │
│   - freshness           │
│   - tests               │
│   - canonical_id        │
└─────────────────────────┘
```

### Core Components

#### 1. Relationship Type

```python
class RelationshipType(str, Enum):
    SAME_AS = "SAME_AS"  # Entity equivalence across plugins
```

**Properties**:
- `canonical_id`: The canonical identifier linking the entities
- `source_system`: Original system (if different from plugin)
- `confidence`: Confidence in equivalence (typically 1.0 for explicit)

#### 2. Creation Logic in Extractors

```python
class DataplexCatalogExtractor:
    def _create_cross_plugin_relationships(
        self,
        entry: Entry
    ) -> List[ExtractedRelationship]:
        """Create SAME_AS relationships with other plugin entities."""

        if not entry.entry_source or not entry.entry_source.resource:
            return []

        # Step 1: Convert to canonical ID
        canonical_id = CanonicalIdentifierRegistry.from_dataplex_entry_source(
            entry.entry_source.resource
        )

        if not canonical_id:
            return []

        # Step 2: Determine source plugin
        if canonical_id.startswith("bigquery://"):
            source_plugin = "bigquery"
        elif canonical_id.startswith("gcs://"):
            source_plugin = "gcs"
        else:
            return []

        # Step 3: Convert to source plugin's entity ID
        source_entity_id = CanonicalIdentifierRegistry.to_plugin_entity_id(
            canonical_id,
            source_plugin
        )

        # Step 4: Create SAME_AS relationship
        dataplex_entry_id = self._build_entity_id("entry", entry.name)

        return [
            ExtractedRelationship(
                source_id=dataplex_entry_id,
                target_id=source_entity_id,
                type=RelationshipType.SAME_AS,
                properties={
                    "canonical_id": canonical_id,
                    "source_system": entry.entry_source.system,
                },
                confidence=1.0,  # Explicit from Dataplex metadata
            )
        ]
```

#### 3. Storage Layer Support

```python
class GraphStorageAdapter:
    def find_equivalent_entities(self, canonical_id: str) -> List[str]:
        """
        Find all entities with given canonical ID.

        Args:
            canonical_id: Canonical identifier (e.g., "bigquery://p/d/t")

        Returns:
            List of entity IDs from all plugins

        Example:
            >>> adapter.find_equivalent_entities("bigquery://my-project/analytics/customers")
            ["bigquery:my-project.analytics.customers",
             "dataplex:entry:my-project/...",
             "dbt_source:analytics.raw.customers"]
        """
        query = """
        MATCH (e)
        WHERE e.canonical_id = $canonical_id
        RETURN e.id AS entity_id
        """
        results = self.execute_query(query, {"canonical_id": canonical_id})
        return [r["entity_id"] for r in results]

    def get_enriched_entity(self, entity_id: str) -> Dict[str, Any]:
        """
        Get entity with metadata from all linked entities.

        Combines metadata from entity and all SAME_AS linked entities.

        Args:
            entity_id: Primary entity ID

        Returns:
            Enriched entity with metadata from all sources
        """
        query = """
        MATCH (primary {id: $entity_id})
        OPTIONAL MATCH (primary)-[:SAME_AS]-(related)
        RETURN primary, collect(related) AS related_entities
        """
        result = self.execute_query(query, {"entity_id": entity_id})

        # Merge metadata from all sources
        enriched = result["primary"].copy()
        enriched["related_entities"] = []

        for related in result["related_entities"]:
            enriched["related_entities"].append({
                "id": related["id"],
                "type": related["type"],
                "plugin": related["source_plugin"],
                "properties": related["properties"],
            })

        return enriched
```

## Use Cases Enabled

### 1. Multi-Perspective View

**Query**: "Show me all metadata for this table from all plugins"

```cypher
MATCH (e {canonical_id: "bigquery://project/dataset/table"})
OPTIONAL MATCH (e)-[:SAME_AS]-(related)
RETURN e, collect(related) AS all_representations
```

**Result**: User sees BigQuery stats, Dataplex aspects, dbt tests - all for the same table

### 2. Metadata Comparison

**Query**: "Compare row counts from BigQuery vs Dataplex"

```cypher
MATCH (bq:Table {canonical_id: "bigquery://p/d/t"})-[:SAME_AS]-(dp:Entry)
WHERE bq.source_plugin = "BigQueryExtractor"
  AND dp.source_plugin = "DataplexCatalogExtractor"
RETURN bq.row_count AS bigquery_count,
       dp.properties.aspects.statistics.row_count AS dataplex_count
```

### 3. Cross-Plugin Search

**Query**: "Find tables with data quality aspects (Dataplex) that have recent changes (BigQuery)"

```cypher
MATCH (dp:Entry)-[:HAS_ASPECT]->(aspect {aspect_type: "data_quality"})
MATCH (dp)-[:SAME_AS]-(bq:Table)
WHERE bq.last_modified > datetime() - duration({days: 7})
RETURN bq.id, dp.aspects.data_quality AS quality_metrics
```

### 4. Metadata Enrichment

**Query**: "Enrich BigQuery table with Dataplex tags"

```cypher
MATCH (bq:Table {id: "bigquery:project.dataset.table"})
MATCH (bq)-[:SAME_AS]-(dp:Entry)-[:HAS_TAG]->(tag)
RETURN bq.*, collect(tag) AS dataplex_tags
```

### 5. Deduplication in Search Results

**Query**: "Search for 'customer' tables, show one result per physical table"

```cypher
MATCH (e)
WHERE e.name CONTAINS "customer"
WITH e.canonical_id AS canonical_id, collect(e) AS entities
RETURN entities[0] AS representative_entity,
       size(entities) AS representation_count,
       [e IN entities | e.source_plugin] AS available_plugins
```

## Consequences

### Benefits

1. **Preserves All Metadata**: No information loss from any plugin
2. **Multi-Perspective Queries**: Query from any plugin's viewpoint
3. **Metadata Comparison**: Easy to compare across plugins
4. **Flexible Enrichment**: Combine metadata as needed per query
5. **Clear Provenance**: Always know metadata source
6. **Independent Updates**: Update one plugin's data without affecting others
7. **Handles Timing**: Plugins can run at different times
8. **Conflict Visibility**: Disagreements are visible, not hidden
9. **User Choice**: Users can choose which representation to use

### Costs

1. **More Entities**: 3x entities for resources extracted by 3 plugins
2. **More Relationships**: SAME_AS relationships add edges
3. **Query Complexity**: Some queries need to traverse SAME_AS
4. **Storage**: Additional storage for duplicate metadata (mitigated: metadata is small)
5. **Search Deduplication**: Search results need deduplication logic

**Mitigation**: Benefits significantly outweigh costs. Storage is cheap, flexibility is valuable.

### Performance Considerations

**Storage Impact**:
- Entity overhead: ~5KB per entity × 3 = 15KB
- Relationship overhead: ~500 bytes × 2 = 1KB
- Total: ~16KB per physical resource (negligible)

**Query Performance**:
- SAME_AS traversal: O(1) - typically 2-3 hops
- Indexed on canonical_id: Fast lookup
- Can optimize with materialized views if needed

## Alternatives Considered

### Alternative 1: Merge Entities

**Approach**: Combine all plugin data into one canonical entity

```
Single Entity:
  ID: canonical:bigquery://project/dataset/table
  Properties:
    - bigquery.row_count: 1500000
    - dataplex.aspects: {...}
    - dbt.tests: [...]
```

**Rejected Because**:
- Complex merging logic (property conflicts)
- Loses provenance (which plugin provided what?)
- Cannot query plugin-specific views
- Difficult partial updates
- Conflicting values hidden
- No temporal tracking

### Alternative 2: Primary Entity with Attributes

**Approach**: One primary entity, others as properties

```
Primary: BigQuery Table
Properties:
  - row_count: 1500000
  - dataplex_aspects: {...}
  - dbt_tests: [...]
```

**Rejected Because**:
- Arbitrary choice of "primary"
- Loses entity-specific relationships
- Not symmetric (Dataplex aspects are first-class in Dataplex)
- Cannot traverse from aspect to table easily

### Alternative 3: No Cross-References

**Approach**: Keep entities separate, no SAME_AS relationships

**Rejected Because**:
- Duplicate search results
- No cross-plugin insights
- Manual deduplication required
- Poor user experience
- Cannot enrich data

### Alternative 4: External ID Mapping Table

**Approach**: Separate mapping table: `canonical_id → [plugin_ids]`

**Rejected Because**:
- Requires separate lookup
- Not graph-native
- Duplicates information
- Less flexible for queries

### Alternative 5: Entity Clustering

**Approach**: Group entities into clusters, represent as super-node

**Rejected Because**:
- Complex cluster management
- Not native to property graphs
- Loses granularity
- Difficult to query

## Implementation Notes

### When to Create SAME_AS Relationships

**Create when**:
- Entity has canonical ID stored in properties
- Target entity likely exists (from another plugin)
- Canonical ID format is recognized

**Don't create when**:
- Entity has no external equivalent (e.g., dbt-only models)
- Canonical ID cannot be determined
- Source system is unknown

### Bidirectional or Unidirectional?

**Decision**: Create only one direction (from Dataplex to BigQuery)

**Rationale**:
- Neo4j relationships are bidirectional for queries
- One direction is sufficient
- Reduces storage and maintenance

**Exception**: If plugins run independently, each creates its own direction

### Handling Missing Targets

**Scenario**: Dataplex creates SAME_AS to BigQuery entity that doesn't exist yet

**Solution**: Create relationship anyway (dangling reference)
- Valid in graph databases
- When BigQuery extractor runs, entity is created
- Relationship becomes valid retroactively

**Alternative**: Check existence before creating (more complex, not necessary)

### Confidence Scores

**Explicit References** (from Dataplex entry_source): `confidence=1.0`
**Inferred References** (pattern matching): `confidence<1.0`

### Testing Strategy

Tests should cover:
- Creating SAME_AS relationships
- Finding equivalent entities
- Querying across plugins
- Handling missing targets
- Deduplication logic
- Metadata enrichment

## References

- [ADR-003: Canonical Identifier Format](./ADR-003-canonical-identifier-format.md)
- [Dataplex Catalog Extractor TDD](../tdd/DATAPLEX_CATALOG_EXTRACTOR_TDD.md)
- [Dataplex Critical Analysis](../tdd/DATAPLEX_CATALOG_EXTRACTOR_CRITICAL_ANALYSIS.md)
- [Entity Resolution in Knowledge Graphs](https://arxiv.org/abs/2003.08001)

## Decision Log

- **2025-01-20**: Decision proposed based on critical analysis finding (#2)
- **2025-01-20**: Evaluated 5 alternatives
- **2025-01-20**: Approved SAME_AS relationship strategy
- **2025-01-20**: ADR documented, ready for implementation
- **Next**: Implement cross-plugin relationship creation in Dataplex extractor

## Related ADRs

- **ADR-003**: Canonical Identifier Format (foundation for this decision)
- **ADR-002**: Aspect Parser Registry (parsers may use canonical IDs)

## Future Considerations

### Conflict Resolution

If plugins disagree on metadata:
```
BigQuery: row_count = 1,500,000 (2025-01-20 08:00)
Dataplex: row_count = 1,499,850 (2025-01-20 07:55)
```

**Approaches**:
1. Show both with timestamps (current approach)
2. Prefer fresher data
3. Prefer more "authoritative" source
4. Flag conflicts for human review

### Entity Merging on Demand

Future enhancement: Virtual merged entity

```python
def get_merged_entity(canonical_id: str) -> Dict:
    """Create virtual merged entity from all sources."""
    entities = find_equivalent_entities(canonical_id)
    return merge_strategy.merge(entities)
```

### Automatic SAME_AS Detection

Future enhancement: Detect SAME_AS relationships without canonical IDs
- Use similarity metrics
- Pattern matching
- ML-based entity resolution

### Cross-Organization References

For multi-tenant deployments:
- Namespace canonical IDs by organization
- Support cross-org SAME_AS with permissions
