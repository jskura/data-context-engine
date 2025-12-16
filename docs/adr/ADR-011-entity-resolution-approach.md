# ADR-011: Entity Resolution Approach

**Status**: Proposed
**Date**: 2025-12-16
**Decision Makers**: Knowledge Extraction Team
**Tags**: entity-resolution, graph, phase-12

## Context

The Knowledge Extraction platform currently extracts entities from multiple sources (BigQuery, dbt, Dataform, Dataplex Catalog, Dataplex Lineage, Dataplex Glossary). Each extractor creates separate entities even when they refer to the same real-world data asset.

**Example of current state**:
```
BigQuery Extractor → bigquery:myproject.analytics.users (TABLE)
dbt Extractor      → dbt:analytics.stg_users (DBT_MODEL)
Dataplex Catalog   → dataplex:entry/myproject/analytics/users (CATALOG_ENTRY)
```

These three entities all represent or relate to the same underlying BigQuery table, but exist as disconnected nodes in the graph.

**Problems this causes**:
1. Duplicate search results
2. Incomplete lineage (can't trace dbt model → BigQuery table)
3. Missing business context (glossary term not linked to physical table)
4. Suboptimal graph density (missing SAME_AS relationships)

## Decision Drivers

1. **Accuracy**: Must minimize false positives (incorrect matches damage trust)
2. **Scalability**: Must handle 10,000+ entities efficiently
3. **Explainability**: All matches must have confidence scores and evidence
4. **Extensibility**: Easy to add new matching rules for future entity types
5. **Human-in-the-loop**: Low-confidence matches should be reviewable

## Considered Options

### Option A: Unified Canonical ID During Extraction

Modify each extractor to generate the same canonical ID for equivalent entities.

**Pros**:
- No post-processing needed
- Entities automatically unified at extraction time

**Cons**:
- Requires coordination across all extractors
- Difficult to handle name variations (stg_users vs users)
- Doesn't work for fuzzy matches
- Breaking change to existing extractors

### Option B: Post-Extraction Entity Resolution Engine (Selected)

Create a separate resolution engine that runs after extraction to identify and link equivalent entities.

**Pros**:
- Non-invasive to existing extractors
- Can use multiple matching strategies (exact, fuzzy, structural)
- Supports confidence scoring
- Can be run incrementally
- Matches are explicit relationships (SAME_AS), not merged records

**Cons**:
- Additional processing step
- Requires careful blocking to avoid O(n²) comparisons
- Potential for false positives

### Option C: Merge Entities into Single Canonical Node

When matches are found, merge all matching entities into a single canonical node.

**Pros**:
- Simpler graph structure (fewer nodes)
- Unified view without traversing relationships

**Cons**:
- Loss of source-specific metadata
- Difficult to undo incorrect merges
- Complicates provenance tracking
- Doesn't preserve multi-source perspective

## Decision

**We will implement Option B: Post-Extraction Entity Resolution Engine** with SAME_AS relationships.

### Key Design Decisions

1. **Relationships, not merges**: Create `SAME_AS` relationships between equivalent entities rather than merging them. This preserves source-specific metadata and is reversible.

2. **Blocking-first approach**: Use blocking strategies (project, dataset, name prefix) to reduce candidate pairs from O(n²) to manageable numbers.

3. **Multiple matcher types**: Implement a composable matcher system:
   - Exact ID match (highest confidence)
   - Name similarity (Jaro-Winkler, Levenshtein)
   - Column overlap (Jaccard similarity)
   - Composite matcher (weighted combination)

4. **Predefined rules**: Create source-specific rules for known relationships:
   - BigQuery TABLE ↔ dbt DBT_MODEL (via materialization target)
   - BigQuery TABLE ↔ Dataplex CATALOG_ENTRY (via linked_resource)
   - Entity ↔ GLOSSARY_TERM (via term name matching)

5. **Confidence thresholds**:
   - ≥0.9: Auto-create SAME_AS relationship
   - 0.7-0.9: Create relationship with logging
   - 0.5-0.7: Queue for human review
   - <0.5: Ignore

6. **Transitive closure**: If A=B and B=C, automatically infer A=C.

## Consequences

### Positive

- **Non-invasive**: Existing extractors unchanged
- **Reversible**: SAME_AS relationships can be deleted if incorrect
- **Transparent**: All matches have confidence scores and evidence
- **Flexible**: Easy to add new matchers for new entity types
- **Queryable**: Can traverse SAME_AS to get unified view:
  ```cypher
  MATCH (t:Entity {type: 'table'})-[:SAME_AS*0..3]-(related)
  RETURN t, related
  ```

### Negative

- **Additional complexity**: Separate resolution phase
- **Performance overhead**: Must run after extraction
- **False positive risk**: Fuzzy matching may incorrectly link entities

### Neutral

- **Graph size unchanged**: Entities not merged, relationships added
- **Incremental support**: Can resolve new entities against existing graph

## Implementation Notes

### Package Structure
```
knowledge_extraction/resolution/
├── engine.py           # Main EntityResolutionEngine
├── config.py           # ResolutionConfig
├── blocking/           # Blocking strategies
├── matching/           # Matcher implementations
├── merging/            # SAME_AS relationship creation
└── rules/              # Predefined source-specific rules
```

### Dependencies
```toml
rapidfuzz = ">=3.0.0"  # String similarity
datasketch = ">=1.6.0"  # LSH blocking (optional)
```

### Success Metrics
- False positive rate < 5%
- True positive rate > 90%
- Processing time < 30s for 1,000 entities

## References

- [Phase 12 TDD](../tdd/PHASE_12_ENTITY_RESOLUTION_TDD.md) - Full technical specification
- [Entity Resolution Overview](https://en.wikipedia.org/wiki/Record_linkage) - Background
- [SAME_AS Relationship Type](../../../knowledge_extraction/core/models.py) - Existing relationship type

## Related ADRs

- ADR-003: Canonical Identifier Format
- ADR-004: Cross-Plugin Entity Resolution (original concept)
