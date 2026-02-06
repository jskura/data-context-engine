# Phase 21: Foundation -- Confidence Scoring Infrastructure & Entity Resolution Activation

**Component**: Confidence Scoring + Cross-System Entity Linking
**Author**: Knowledge Extraction Team
**Date**: 2026-02-06
**Status**: Planning
**Version**: 1.0
**Depends on**: Phase 12 (Entity Resolution Engine), Phase 13 (Relationship Discovery)

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Phase 21.1: Confidence Scoring Infrastructure](#2-phase-211-confidence-scoring-infrastructure)
3. [Phase 21.2: Entity Resolution Activation & Cross-System Links](#3-phase-212-entity-resolution-activation--cross-system-links)
4. [Sequencing & Dependencies](#4-sequencing--dependencies)
5. [Risk Assessment](#5-risk-assessment)
6. [Success Criteria](#6-success-criteria)
7. [Estimated Effort](#7-estimated-effort)

---

## 1. Executive Summary

### 1.1 Problem Statement

The knowledge graph currently has **fragmented islands** of data. Each extractor (BigQuery, dbt, Dataplex Catalog, Dataplex Lineage, Dataplex Glossary, Dataform) creates entities in isolation. While the entity resolution engine (`EntityResolutionEngine`) and relationship discovery engine (`RelationshipDiscoveryEngine`) exist as implemented code, they have never been wired into the extraction pipeline or CLI. Additionally, relationships created by plugins use inconsistent confidence values (some hardcoded to `1.0`, some to `0.95`, some omitted entirely) with no centralized confidence policy.

### 1.2 What We Are Building

**Phase 21.1 -- Confidence Scoring Infrastructure**: A centralized confidence module that defines source-specific default confidence values, validates confidence on all relationships, and exposes confidence as a first-class filtering and sorting parameter in the API.

**Phase 21.2 -- Entity Resolution Activation**: Wire the existing `EntityResolutionEngine` and `RelationshipDiscoveryEngine` into the CLI and fix the matching logic in the `BigQueryDbtRule` and `BigQueryDataplexRule` so they actually produce `SAME_AS` edges on real extracted data. Add graph density metrics to the statistics service.

### 1.3 Design Decisions

These decisions were established through user interview and are treated as requirements:

| Decision | Detail |
|----------|--------|
| Confidence is static | No time-based decay. A `last_verified` timestamp is stored for freshness queries, but the float value does not change until re-extraction. |
| Entity resolution creates SAME_AS edges | Both nodes are preserved. No merging or deletion. The `SAME_AS` relationship connects equivalent entities from different source systems. |
| Confidence values per source | BigQuery schema introspection: **0.99**, dbt manifest lineage: **0.95**, Dataplex catalog tags: **0.90**, Dataplex lineage API: **0.85**, Discovered relationships (SIMILAR_TO etc.): **0.5--0.9** (algorithm score). |

---

## 2. Phase 21.1: Confidence Scoring Infrastructure

### 2.1 Objectives

1. Establish a single source of truth for confidence defaults per source plugin and relationship type.
2. Ensure every relationship persisted to Neo4j carries a `confidence` float (0.0--1.0) and a `last_verified` ISO 8601 timestamp.
3. Expose `min_confidence` as a query parameter on all API endpoints that return relationships.
4. Allow sorting by confidence on relationship listing endpoints.
5. Provide a migration path to backfill existing relationships that lack confidence values.

### 2.2 Architecture

```
┌──────────────────────────────────────────────────────────────────┐
│                        Confidence Flow                           │
├──────────────────────────────────────────────────────────────────┤
│                                                                  │
│  Plugin (BigQuery/dbt/Dataplex/Dataform)                        │
│    │                                                             │
│    │  ExtractedRelationship(confidence=X)                        │
│    │  X comes from confidence.py defaults if not set explicitly  │
│    ▼                                                             │
│  Neo4jAdapter.batch_create_relationships()                       │
│    │                                                             │
│    │  SET r.confidence = $confidence,                            │
│    │      r.last_verified = datetime()                           │
│    ▼                                                             │
│  Neo4j  ──[r:DERIVED_FROM {confidence: 0.95, last_verified: …}] │
│    │                                                             │
│    ▼                                                             │
│  API Router (e.g., /entities/{id}/relationships)                 │
│    │  ?min_confidence=0.8&sort_by=confidence                     │
│    ▼                                                             │
│  RelationshipResponse {confidence: 0.95, last_verified: "…"}    │
│                                                                  │
└──────────────────────────────────────────────────────────────────┘
```

The `confidence.py` module acts as a configuration lookup. Plugins import from it to get their default confidence. The Neo4j adapter already persists `confidence` as a relationship property (see `batch_create_relationships` in `neo4j_adapter.py`, line 601: `{**rel.properties, "confidence": rel.confidence}`). The work here is to standardize the values and add `last_verified`.

### 2.3 Data Model Changes

**Relationship properties added/standardized in Neo4j:**

| Property | Type | Description | Example |
|----------|------|-------------|---------|
| `confidence` | Float | 0.0--1.0, static until re-verified | `0.95` |
| `last_verified` | DateTime | ISO 8601 timestamp of when the relationship was last confirmed by an extraction or resolution run | `2026-02-06T10:00:00Z` |

Both are set on every relationship. The `confidence` property already exists on `ExtractedRelationship` (see `models.py` line 356: `confidence: float = 1.0`). The `last_verified` will be added as a property during persistence.

**No schema migration needed for Neo4j.** Neo4j is schema-flexible; adding new properties to relationships is transparent. We will add an index for performance:

```cypher
CREATE INDEX rel_confidence_idx IF NOT EXISTS
FOR ()-[r:DERIVED_FROM]-() ON (r.confidence)
```

Note: Neo4j does not support indexes across all relationship types in a single index. We will create composite indexes only on the most-queried relationship types (DERIVED_FROM, DEPENDS_ON, SAME_AS, HAS_COLUMN, SOURCES_FROM).

### 2.4 Files to Create/Modify

#### 2.4.1 NEW: `knowledge_extraction/core/confidence.py`

**Purpose**: Centralized confidence constants, default value lookups, and validation utilities.

```python
"""
Confidence scoring constants and utilities.

Provides default confidence values per source plugin and relationship type,
plus validation helpers.
"""

from enum import Enum
from typing import Optional


class SourceConfidence:
    """Default confidence values per extraction source."""

    BIGQUERY_SCHEMA = 0.99       # Direct schema introspection -- ground truth
    DBT_MANIFEST = 0.95          # Parsed from dbt manifest.json
    DATAPLEX_CATALOG = 0.90      # Dataplex Universal Catalog metadata
    DATAPLEX_LINEAGE = 0.85      # Dataplex Lineage API (inferred from jobs)
    DATAFORM_SQLX = 0.95         # Parsed from Dataform SQLX definitions
    DATAPLEX_GLOSSARY = 0.90     # Dataplex business glossary terms

    # Derived / discovered relationships
    DISCOVERED_MIN = 0.50        # Floor for discovered relationships
    DISCOVERED_MAX = 0.90        # Ceiling for discovered relationships


class RelationshipConfidence:
    """Default confidence by relationship type when source is ambiguous."""

    STRUCTURAL = 1.0             # CONTAINS, HAS_COLUMN, PART_OF
    EXPLICIT_LINEAGE = 0.95      # DERIVED_FROM, DEPENDS_ON (from manifest/SQL)
    INFERRED_LINEAGE = 0.85      # DERIVES_FROM via view SQL parsing
    CROSS_SYSTEM_LINK = 0.90     # SAME_AS from entity resolution
    SEMANTIC = 0.90              # APPLIES_TO, DEFINES, CATEGORIZED_IN
    USAGE_BASED = 0.70           # QUERIED_TOGETHER, USAGE_CORRELATION
    DISCOVERED = 0.60            # SIMILAR_TO from discovery engine


# Lookup: source_plugin name -> default confidence
SOURCE_PLUGIN_DEFAULTS = {
    "BigQueryExtractor": SourceConfidence.BIGQUERY_SCHEMA,
    "DbtExtractor": SourceConfidence.DBT_MANIFEST,
    "DataplexCatalogExtractor": SourceConfidence.DATAPLEX_CATALOG,
    "DataplexLineageExtractor": SourceConfidence.DATAPLEX_LINEAGE,
    "DataplexGlossaryExtractor": SourceConfidence.DATAPLEX_GLOSSARY,
    "DataformExtractor": SourceConfidence.DATAFORM_SQLX,
}


def get_default_confidence(source_plugin: str) -> float:
    """
    Get default confidence for a source plugin.

    Args:
        source_plugin: Name of the source plugin (e.g., "BigQueryExtractor")

    Returns:
        Default confidence float (falls back to 0.80 for unknown plugins)
    """
    return SOURCE_PLUGIN_DEFAULTS.get(source_plugin, 0.80)


def validate_confidence(value: float) -> float:
    """
    Validate and clamp a confidence value to [0.0, 1.0].

    Args:
        value: Confidence value to validate

    Returns:
        Clamped confidence value

    Raises:
        TypeError: If value is not a number
    """
    if not isinstance(value, (int, float)):
        raise TypeError(f"Confidence must be a number, got {type(value)}")
    return max(0.0, min(1.0, float(value)))
```

**Key design choices:**
- Constants, not a config file. These are code-level decisions tied to the reliability of each source. Changing them is a deliberate code change.
- The `SOURCE_PLUGIN_DEFAULTS` dict uses the actual `source_plugin` strings that appear on `ExtractedEntity.source_plugin` and are persisted to Neo4j nodes.
- `validate_confidence()` clamps rather than raising, since a slightly-out-of-range value is better handled gracefully than by crashing an extraction run.

#### 2.4.2 MODIFY: `knowledge_extraction/storage/neo4j_adapter.py`

**What changes:**

1. In `batch_create_relationships()` (line ~596--647), add `last_verified` to the relationship properties alongside `confidence`:

```python
# Current (line 596-604):
rel_data = [
    {
        "source_id": rel.source_id,
        "target_id": rel.target_id,
        "properties": self._sanitize_properties(
            {**rel.properties, "confidence": rel.confidence}
        ),
    }
    for rel in rels
]

# Changed to:
from datetime import datetime

rel_data = [
    {
        "source_id": rel.source_id,
        "target_id": rel.target_id,
        "properties": self._sanitize_properties(
            {
                **rel.properties,
                "confidence": rel.confidence,
                "last_verified": datetime.utcnow().isoformat(),
            }
        ),
    }
    for rel in rels
]
```

2. In `create_relationship()` (line ~300--396), add `last_verified` to the SET clause:

```cypher
-- Current:
SET r += $properties,
    r.last_updated = datetime()

-- Changed to:
SET r += $properties,
    r.last_updated = datetime(),
    r.last_verified = datetime()
```

3. In `_initialize_schema()` (line ~810--851), add relationship property indexes for confidence on key relationship types:

```python
# Add to indexes list:
"CREATE INDEX rel_same_as_confidence_idx IF NOT EXISTS FOR ()-[r:SAME_AS]-() ON (r.confidence)",
```

Note: Neo4j 5.x supports relationship property indexes. We add them only on `SAME_AS` initially; other types can be added as query patterns emerge.

#### 2.4.3 MODIFY: `knowledge_extraction/plugins/bigquery_extractor.py`

**What changes:** Import `SourceConfidence` from `confidence.py` and use it instead of hardcoded values.

Current confidence usage in the plugin (found via grep):
- Line 705: `confidence=1.0` (HAS_COLUMN -- structural, correct as 1.0)
- Line 801: `confidence=0.95` (view lineage from SQL parsing)
- Line 919: `confidence=1.0` (CONTAINS -- structural, correct as 1.0)

Changes:
- Import `from knowledge_extraction.core.confidence import SourceConfidence, RelationshipConfidence`
- Replace `confidence=1.0` on structural relationships with `RelationshipConfidence.STRUCTURAL` (still 1.0, but now centralized)
- Replace `confidence=0.95` on inferred view lineage with `RelationshipConfidence.INFERRED_LINEAGE` (0.85)

#### 2.4.4 MODIFY: `knowledge_extraction/plugins/dbt_extractor.py`

Current confidence usage:
- Line 1830: `confidence=1.0` (explicit from manifest)
- Line 1869, 1878: `confidence=1.0` (structural)
- Line 1911: `confidence=0.9` (macro usage)
- Line 1983: `confidence=0.95` (from dbt metadata)

Changes:
- Import `SourceConfidence, RelationshipConfidence` from `confidence.py`
- Map existing values to constants:
  - `1.0` structural -> `RelationshipConfidence.STRUCTURAL`
  - `1.0` explicit manifest lineage -> `SourceConfidence.DBT_MANIFEST` (0.95)
  - `0.9` macro usage -> keep as `0.9` (specific to macro inference)
  - `0.95` dbt metadata -> `SourceConfidence.DBT_MANIFEST`

#### 2.4.5 MODIFY: `knowledge_extraction/plugins/dataplex_catalog_extractor.py`

Current confidence usage:
- Lines 657, 737, 861, 1045: `confidence=1.0` (structural CONTAINS, HAS_ASPECT)
- Line 811: `confidence=1.0` (explicit from Dataplex metadata)
- Line 916: `confidence=0.9`

Changes:
- Import `SourceConfidence, RelationshipConfidence`
- Structural relationships keep `RelationshipConfidence.STRUCTURAL` (1.0)
- Non-structural relationships use `SourceConfidence.DATAPLEX_CATALOG` (0.90)

#### 2.4.6 MODIFY: `knowledge_extraction/plugins/dataplex_lineage_extractor.py`

Current confidence usage: None explicitly set (defaults to `ExtractedRelationship.confidence = 1.0`).

Changes:
- Import `SourceConfidence`
- Set `confidence=SourceConfidence.DATAPLEX_LINEAGE` (0.85) on lineage event relationships (READS_FROM, WRITES_TO, GENERATES, EXECUTES)
- SAME_AS relationships created in `_create_cross_plugin_relationships()` (line ~956) should use `RelationshipConfidence.CROSS_SYSTEM_LINK` (0.90)

#### 2.4.7 MODIFY: `knowledge_extraction/plugins/dataplex_glossary_extractor.py`

Changes:
- Import `SourceConfidence`
- Set `confidence=SourceConfidence.DATAPLEX_GLOSSARY` (0.90) on glossary relationships (APPLIES_TO, DEFINES, CATEGORIZED_IN, SYNONYM_OF, RELATED_TO)
- Structural relationships (CONTAINS) remain at `RelationshipConfidence.STRUCTURAL` (1.0)

#### 2.4.8 MODIFY: `knowledge_extraction/plugins/dataform_extractor.py`

Changes:
- Import `SourceConfidence`
- Set `confidence=SourceConfidence.DATAFORM_SQLX` (0.95) on lineage relationships
- Structural relationships remain at `RelationshipConfidence.STRUCTURAL` (1.0)

#### 2.4.9 MODIFY: `knowledge_extraction/api/models/responses.py`

**What changes:** Add `confidence` and `last_verified` fields to `RelationshipResponse`.

```python
# Current RelationshipResponse (line 60-92):
class RelationshipResponse(BaseModel):
    source_id: str = Field(...)
    target_id: str = Field(...)
    relationship_type: str = Field(...)
    properties: Dict[str, Any] = Field(...)

# Changed to:
class RelationshipResponse(BaseModel):
    source_id: str = Field(
        description="Canonical ID of the source entity"
    )
    target_id: str = Field(
        description="Canonical ID of the target entity"
    )
    relationship_type: str = Field(
        description="Type of relationship (HAS_COLUMN, DERIVED_FROM, etc.)"
    )
    confidence: float = Field(
        default=1.0,
        ge=0.0,
        le=1.0,
        description="Confidence score for this relationship (0.0 = lowest, 1.0 = highest)"
    )
    last_verified: Optional[str] = Field(
        default=None,
        description="ISO 8601 timestamp of when this relationship was last verified"
    )
    properties: Dict[str, Any] = Field(
        default_factory=dict,
        description="Custom properties for this relationship"
    )
```

**Backward compatibility:** The `confidence` field defaults to `1.0` and `last_verified` defaults to `None`, so existing API consumers that ignore these fields are unaffected.

#### 2.4.10 MODIFY: API Routers (relationship-returning endpoints)

The following routers need `min_confidence` and `sort_by=confidence` query parameters added:

- `knowledge_extraction/api/routers/entities.py` -- `GET /entities/{id}/relationships`
- `knowledge_extraction/api/routers/lineage.py` -- `GET /lineage/{id}/upstream`, `GET /lineage/{id}/downstream`
- `knowledge_extraction/api/routers/search.py` -- if returning relationships in results

**Example change for entities router** (`GET /entities/{id}/relationships`):

Add query parameters:

```python
min_confidence: float = Query(
    default=0.0,
    ge=0.0,
    le=1.0,
    description="Minimum confidence threshold for returned relationships"
),
sort_by: str = Query(
    default="relationship_type",
    description="Field to sort by (relationship_type, confidence)"
),
```

The service layer passes these through to the Cypher query as:

```cypher
WHERE r.confidence >= $min_confidence
ORDER BY r.confidence DESC  -- when sort_by = "confidence"
```

#### 2.4.11 NEW: `tests/unit/test_confidence.py`

**Purpose**: Unit tests for the confidence module.

Test cases:
1. `test_source_confidence_values` -- verify all constants are in [0.0, 1.0]
2. `test_get_default_confidence_known_plugin` -- BigQueryExtractor returns 0.99
3. `test_get_default_confidence_unknown_plugin` -- unknown returns 0.80
4. `test_validate_confidence_clamps_high` -- 1.5 -> 1.0
5. `test_validate_confidence_clamps_low` -- -0.1 -> 0.0
6. `test_validate_confidence_type_error` -- "abc" raises TypeError
7. `test_relationship_confidence_structural_is_one` -- STRUCTURAL == 1.0
8. `test_source_plugin_defaults_completeness` -- all 6 extractors have entries

#### 2.4.12 NEW: `tests/unit/test_confidence_integration.py`

**Purpose**: Test that confidence values flow end-to-end from plugin through adapter to API response.

Test cases:
1. `test_batch_create_relationships_sets_last_verified` -- mock Neo4j, verify property in Cypher params
2. `test_relationship_response_includes_confidence` -- construct RelationshipResponse with confidence
3. `test_min_confidence_filter_excludes_low` -- mock API query with min_confidence=0.8, verify filtered
4. `test_sort_by_confidence_ordering` -- verify descending sort

### 2.5 API Changes Summary

| Endpoint | New Parameter | Type | Default | Description |
|----------|--------------|------|---------|-------------|
| `GET /entities/{id}/relationships` | `min_confidence` | float | 0.0 | Filter relationships below threshold |
| `GET /entities/{id}/relationships` | `sort_by` | string | "relationship_type" | Add "confidence" option |
| `GET /lineage/{id}/upstream` | `min_confidence` | float | 0.0 | Filter traversal edges |
| `GET /lineage/{id}/downstream` | `min_confidence` | float | 0.0 | Filter traversal edges |

| Endpoint | New Response Field | Type | Description |
|----------|--------------------|------|-------------|
| All endpoints returning `RelationshipResponse` | `confidence` | float | 0.0--1.0 |
| All endpoints returning `RelationshipResponse` | `last_verified` | string (nullable) | ISO 8601 |

### 2.6 Migration Plan: Backfilling Existing Relationships

For graphs that already have relationships without `confidence` or `last_verified` properties:

```cypher
-- Step 1: Backfill confidence defaults based on source_plugin on adjacent nodes
-- Structural relationships (CONTAINS, HAS_COLUMN, PART_OF) get 1.0
MATCH ()-[r]->()
WHERE r.confidence IS NULL
  AND type(r) IN ['CONTAINS', 'HAS_COLUMN', 'PART_OF']
SET r.confidence = 1.0,
    r.last_verified = datetime()

-- Step 2: Lineage relationships from dbt get 0.95
MATCH (source:Entity)-[r]->()
WHERE r.confidence IS NULL
  AND source.source_plugin = 'DbtExtractor'
  AND type(r) IN ['DEPENDS_ON', 'SOURCES_FROM', 'DERIVED_FROM']
SET r.confidence = 0.95,
    r.last_verified = datetime()

-- Step 3: Everything else gets 0.80 (safe default)
MATCH ()-[r]->()
WHERE r.confidence IS NULL
SET r.confidence = 0.80,
    r.last_verified = datetime()
```

This migration will be provided as a CLI command: `knowledge-extract migrate-confidence` (see Phase 21.2 CLI additions). It is idempotent -- only touches relationships where `confidence IS NULL`.

### 2.7 Test Strategy

| Test Type | Count | Description |
|-----------|-------|-------------|
| Unit tests for `confidence.py` | ~8 | Constants, lookup, validation |
| Unit tests for adapter changes | ~4 | `last_verified` flows through |
| Unit tests for API response model | ~3 | New fields serialize correctly |
| Integration tests for filtering | ~4 | `min_confidence` Cypher filter |
| **Total** | **~19** | |

**Acceptance Criteria:**
- Every `ExtractedRelationship` created by every plugin uses a confidence value from `confidence.py` (no more magic numbers).
- Every relationship in Neo4j has `confidence` and `last_verified` properties after migration.
- API responses include `confidence` and `last_verified` on all `RelationshipResponse` objects.
- `GET /entities/{id}/relationships?min_confidence=0.9` returns only relationships with confidence >= 0.9.
- Sorting by `confidence` descending works correctly.

---

## 3. Phase 21.2: Entity Resolution Activation & Cross-System Links

### 3.1 Objectives

1. Make the existing `EntityResolutionEngine` (from `resolution/engine.py`) produce `SAME_AS` edges on real extracted data by fixing the matching logic.
2. Make the existing `RelationshipDiscoveryEngine` (from `discovery/engine.py`) produce `SIMILAR_TO` / `QUERIED_TOGETHER` edges.
3. Add CLI subcommands (`resolve` and `discover`) so these can be run independently of extraction.
4. Add graph density metrics (edges-per-node, relationship type distribution) to the statistics service.
5. Support `--dry-run` for validation before committing edges.

### 3.2 Architecture

```
┌────────────────────────────────────────────────────────────────────┐
│                     Resolution & Discovery Flow                    │
├────────────────────────────────────────────────────────────────────┤
│                                                                    │
│  CLI: knowledge-extract resolve                                    │
│    │                                                               │
│    │  1. Connect to Neo4j                                          │
│    │  2. Instantiate EntityResolutionEngine                        │
│    │  3. Load rules (BigQueryDbtRule, BigQueryDataplexRule, etc.)  │
│    │  4. Run engine.resolve(dry_run=args.dry_run)                  │
│    │  5. Display ResolutionResult                                  │
│    ▼                                                               │
│  EntityResolutionEngine.resolve()                                  │
│    │                                                               │
│    │  Blocking → Candidate Pairs → Matchers → SAME_AS edges       │
│    │                                                               │
│    │  BigQuery: project.dataset.users                              │
│    │     ──[SAME_AS {confidence: 0.99}]──►                         │
│    │  dbt: analytics.stg_users                                     │
│    ▼                                                               │
│  Neo4j Graph (both nodes preserved, SAME_AS edge added)            │
│                                                                    │
│  CLI: knowledge-extract discover                                   │
│    │                                                               │
│    │  1. Connect to Neo4j                                          │
│    │  2. Instantiate RelationshipDiscoveryEngine                   │
│    │  3. Load strategies (structural similarity, co-occurrence)    │
│    │  4. Run engine.discover(dry_run=args.dry_run)                 │
│    │  5. Display DiscoveryResult                                   │
│    ▼                                                               │
│  SIMILAR_TO edges with confidence from algorithm score             │
│                                                                    │
└────────────────────────────────────────────────────────────────────┘
```

### 3.3 Entity Resolution Rules -- Matching Logic Fixes

#### 3.3.1 BigQuery to dbt Matching

**The core problem**: The `ExactIdMatcher` in `BigQueryDbtRule` looks for matching canonical IDs, but the ID formats are different across plugins:

| Source | ID Format | Example |
|--------|-----------|---------|
| BigQuery Extractor | `bigquery:{project}.{dataset}.{table}` | `bigquery:my-project.analytics.users` |
| dbt Extractor | `dbt:{project_name}.{model_name}` | `dbt:analytics.stg_users` |

These will never match via `ExactIdMatcher` because the format is different. The `NameSimilarityMatcher` may catch some, but with prefixes like `stg_` the similarity score can be low.

**The fix**: The `ExactIdMatcher` in `BigQueryDbtRule` should compare the **materialized table FQN** from dbt against the BigQuery canonical ID.

dbt models have a `database`, `schema`, and `identifier` (or `alias`) in their manifest. The materialized FQN is `{database}.{schema}.{identifier}`. The BigQuery canonical ID is `bigquery:{project}.{dataset}.{table}`. These should be compared as:

```
dbt materialized FQN:  my-project.analytics.stg_users
BigQuery canonical:    my-project.analytics.stg_users  (after stripping "bigquery:" prefix)
```

**Implementation**: Modify `BigQueryDbtRule.get_matchers()` to configure `ExactIdMatcher` with custom ID extraction that:
1. For BigQuery entities: strips `bigquery:` prefix -> `project.dataset.table`
2. For dbt entities: constructs `{database}.{schema}.{identifier}` from properties

This requires the `ExactIdMatcher` to support a property-based comparison mode. The current `ExactIdMatcher` already accepts `id_properties` (seen in `BigQueryDataplexRule`, line 98--104). We need to ensure the dbt extractor stores `database`, `schema`, and `identifier` as node properties (it already does via the manifest).

**Concrete matching examples:**

```
BigQuery entity:
  id = "bigquery:my-project.analytics.stg_users"
  properties.project = "my-project"
  properties.dataset = "analytics"
  properties.table_id = "stg_users"

dbt entity:
  id = "dbt:analytics.stg_users"
  properties.database = "my-project"
  properties.schema = "analytics"
  properties.identifier = "stg_users"

Match on: project == database AND dataset == schema AND table_id == identifier
Result: SAME_AS edge with confidence = 0.99
```

#### 3.3.2 BigQuery to Dataplex Matching

**The core problem**: Dataplex catalog entries store a `linked_resource` property that contains the BigQuery resource path. The `PropertyMatcher` in `BigQueryDataplexRule` (line 117--122) already looks at `linked_resource`, but the format may not exactly match.

| Source | Format | Example |
|--------|--------|---------|
| BigQuery | `bigquery:{project}.{dataset}.{table}` | `bigquery:my-project.analytics.users` |
| Dataplex | `linked_resource` property | `//bigquery.googleapis.com/projects/my-project/datasets/analytics/tables/users` |

**The fix**: Modify the `BigQueryDataplexRule` to add a matcher that parses the Dataplex `linked_resource` into `project.dataset.table` format and compares against the BigQuery canonical ID.

**Concrete matching example:**

```
BigQuery entity:
  id = "bigquery:my-project.analytics.users"

Dataplex catalog_entry:
  id = "dataplex:projects/my-project/locations/us/entryGroups/default/entries/users"
  properties.linked_resource = "//bigquery.googleapis.com/projects/my-project/datasets/analytics/tables/users"

Parse linked_resource -> "my-project.analytics.users"
Compare with BigQuery id (strip "bigquery:" prefix) -> "my-project.analytics.users"
Result: SAME_AS edge with confidence = 0.99
```

### 3.4 Files to Create/Modify

#### 3.4.1 MODIFY: `knowledge_extraction/resolution/rules/bigquery_dbt.py`

**What changes:**

Add a custom property-based matcher that compares BigQuery FQN components against dbt manifest components.

```python
# Add to get_matchers():
PropertyBasedFQNMatcher(
    bigquery_properties=["project", "dataset", "table_id"],
    dbt_properties=["database", "schema", "identifier"],
    confidence_on_match=0.99,
    case_insensitive=True,
)
```

This requires creating a new matcher class (see 3.4.3).

#### 3.4.2 MODIFY: `knowledge_extraction/resolution/rules/bigquery_dataplex.py`

**What changes:**

Add a `LinkedResourceMatcher` that parses the Dataplex `linked_resource` URL and compares it to BigQuery FQN components.

```python
# Add to get_matchers() before the generic PropertyMatcher:
LinkedResourceMatcher(
    resource_property="linked_resource",
    bigquery_properties=["project", "dataset", "table_id"],
    confidence_on_match=0.99,
)
```

This requires creating a new matcher class (see 3.4.4).

#### 3.4.3 NEW: `knowledge_extraction/resolution/matching/fqn_matcher.py`

**Purpose**: Property-based FQN matcher that compares entity properties across systems.

```python
"""
Fully Qualified Name matcher for cross-system entity resolution.

Matches entities by comparing structured identifier components
(project, dataset, table) across different source systems.
"""

class FQNMatcher(Matcher):
    """
    Matches entities by comparing FQN components stored as properties.

    Designed for BigQuery <-> dbt matching where:
    - BigQuery stores: project, dataset, table_id
    - dbt stores: database, schema, identifier (or alias)

    Example:
        matcher = FQNMatcher(
            source_properties=["project", "dataset", "table_id"],
            target_properties=["database", "schema", "identifier"],
            confidence_on_match=0.99,
        )
    """

    def can_match(self, pair: EntityPair) -> bool:
        """Check if both entities have the required properties."""
        ...

    async def match(self, pair: EntityPair) -> MatchResult:
        """
        Compare FQN components.

        Returns confidence_on_match if all components match (case-insensitive),
        0.0 otherwise.
        """
        ...

    def get_matcher_name(self) -> str:
        return "FQNMatcher"
```

#### 3.4.4 NEW: `knowledge_extraction/resolution/matching/linked_resource_matcher.py`

**Purpose**: Parses Dataplex `linked_resource` URLs and matches against BigQuery entities.

```python
"""
Linked Resource matcher for Dataplex <-> BigQuery entity resolution.

Parses Dataplex linked_resource URLs like:
  //bigquery.googleapis.com/projects/{p}/datasets/{d}/tables/{t}

and compares against BigQuery entity properties.
"""

import re

class LinkedResourceMatcher(Matcher):
    """
    Matches Dataplex catalog entries to BigQuery entities via linked_resource.

    The linked_resource property on Dataplex catalog entries contains a
    fully qualified resource path that can be parsed to extract project,
    dataset, and table identifiers.
    """

    BIGQUERY_RESOURCE_PATTERN = re.compile(
        r'//bigquery\.googleapis\.com/projects/([^/]+)/datasets/([^/]+)/tables/([^/]+)'
    )

    def can_match(self, pair: EntityPair) -> bool:
        """Check if one entity has linked_resource and the other is BigQuery."""
        ...

    async def match(self, pair: EntityPair) -> MatchResult:
        """
        Parse linked_resource and compare with BigQuery FQN components.
        """
        ...

    def get_matcher_name(self) -> str:
        return "LinkedResourceMatcher"
```

#### 3.4.5 MODIFY: `knowledge_extraction/cli.py`

**What changes:** Add three new subcommands to the existing `cli` click group.

**Command 1: `knowledge-extract resolve`**

```python
@cli.command()
@click.pass_context
@click.option(
    "--rule",
    "-r",
    type=click.Choice(["bigquery-dbt", "bigquery-dataplex", "glossary", "all"]),
    default="all",
    help="Resolution rule to run"
)
@click.option(
    "--dry-run",
    is_flag=True,
    help="Find matches but do not create SAME_AS relationships"
)
@click.option(
    "--output",
    "-o",
    type=click.Path(path_type=Path),
    help="Output results to JSON file"
)
def resolve(ctx: click.Context, rule: str, dry_run: bool, output: Optional[Path]) -> None:
    """
    Run entity resolution to create SAME_AS relationships.

    Finds entities from different sources that represent the same
    real-world asset and links them with SAME_AS edges.
    """
```

**Behavior:**
1. Initialize `PluginManager` and connect to Neo4j storage.
2. Import resolution rules based on `--rule` flag:
   - `"all"` -> use `create_default_engine()` from `resolution/rules/factory.py`
   - `"bigquery-dbt"` -> use `BigQueryDbtRule().create_engine(storage)`
   - `"bigquery-dataplex"` -> use `BigQueryDataplexRule().create_engine(storage)`
   - `"glossary"` -> use `GlossaryRule().create_engine(storage)`
3. Call `asyncio.run(engine.resolve(dry_run=dry_run))`.
4. Display `ResolutionResult` using rich table:
   - Entities processed
   - Candidate pairs compared
   - Matches found (auto-merged vs. queued for review)
   - Execution time
5. If `--output`, write JSON.

**Command 2: `knowledge-extract discover`**

```python
@cli.command()
@click.pass_context
@click.option(
    "--strategy",
    "-s",
    type=click.Choice(["structural_similarity", "co_occurrence", "pattern_matching", "all"]),
    default="all",
    help="Discovery strategy to run"
)
@click.option(
    "--min-confidence",
    type=float,
    default=0.5,
    help="Minimum confidence threshold for discovered relationships"
)
@click.option(
    "--dry-run",
    is_flag=True,
    help="Discover relationships but do not persist them"
)
@click.option(
    "--output",
    "-o",
    type=click.Path(path_type=Path),
    help="Output results to JSON file"
)
def discover(
    ctx: click.Context,
    strategy: str,
    min_confidence: float,
    dry_run: bool,
    output: Optional[Path]
) -> None:
    """
    Run relationship discovery to find implicit connections.

    Analyzes entity schemas and usage patterns to discover
    SIMILAR_TO, QUERIED_TOGETHER, and other implicit relationships.
    """
```

**Command 3: `knowledge-extract migrate-confidence`**

```python
@cli.command()
@click.pass_context
@click.option(
    "--dry-run",
    is_flag=True,
    help="Show what would be updated without making changes"
)
def migrate_confidence(ctx: click.Context, dry_run: bool) -> None:
    """
    Backfill confidence and last_verified on existing relationships.

    Only updates relationships where confidence IS NULL.
    Idempotent -- safe to run multiple times.
    """
```

#### 3.4.6 MODIFY: `knowledge_extraction/api/services/statistics_service.py`

**What changes:** Add graph density metrics to the `get_statistics()` method.

New metrics to compute:

```python
# New query: edges per node
density_query = """
    MATCH (n:Entity)
    OPTIONAL MATCH (n)-[r]-()
    WITH n, count(r) as degree
    RETURN
        avg(degree) as avg_edges_per_node,
        max(degree) as max_edges_per_node,
        min(degree) as min_edges_per_node,
        percentileCont(degree, 0.5) as median_edges_per_node,
        count(CASE WHEN degree = 0 THEN 1 END) as isolated_nodes
"""

# New query: relationship type distribution (already partially done)
# Extend existing relationship_query to include avg confidence per type
relationship_confidence_query = """
    MATCH ()-[r]->()
    WITH type(r) as rel_type,
         count(r) as count,
         avg(r.confidence) as avg_confidence
    RETURN rel_type, count, avg_confidence
    ORDER BY count DESC
"""

# New query: cross-system link count (SAME_AS edges)
cross_system_query = """
    MATCH (a:Entity)-[r:SAME_AS]-(b:Entity)
    WHERE a.source_plugin <> b.source_plugin
    RETURN count(r) as cross_system_links
"""
```

**Changes to `GraphStatistics` response model** (in `responses.py`):

```python
# Add to GraphStatistics:
avg_edges_per_node: Optional[float] = Field(
    default=None,
    description="Average number of edges per node (graph density)"
)
cross_system_links: Optional[int] = Field(
    default=None,
    description="Number of SAME_AS relationships across source systems"
)
isolated_nodes: Optional[int] = Field(
    default=None,
    description="Number of nodes with zero relationships"
)
relationship_confidence: Optional[Dict[str, float]] = Field(
    default=None,
    description="Average confidence per relationship type"
)
```

#### 3.4.7 NEW: `tests/unit/test_resolution_rules.py`

**Purpose**: Test the fixed matching logic for BigQuery-dbt and BigQuery-Dataplex rules.

Test cases:

```python
class TestFQNMatcher:
    """Tests for FQN-based matching."""

    async def test_exact_fqn_match_bigquery_dbt(self):
        """BigQuery project.dataset.table matches dbt database.schema.identifier."""
        pair = EntityPair(
            entity1={
                "canonical_id": "bigquery:my-project.analytics.users",
                "entity_type": "table",
                "source_system": "bigquery",
                "properties": {"project": "my-project", "dataset": "analytics", "table_id": "users"},
            },
            entity2={
                "canonical_id": "dbt:analytics.users",
                "entity_type": "dbt_model",
                "source_system": "dbt",
                "properties": {"database": "my-project", "schema": "analytics", "identifier": "users"},
            },
        )
        matcher = FQNMatcher(...)
        result = await matcher.match(pair)
        assert result.confidence == 0.99

    async def test_fqn_mismatch_different_table(self):
        """Different table names should not match."""

    async def test_fqn_case_insensitive_match(self):
        """Matching should be case-insensitive."""

    async def test_fqn_with_dbt_alias(self):
        """When dbt model uses alias, match on alias instead of model name."""

    async def test_fqn_missing_properties_no_match(self):
        """Missing required properties returns no match."""


class TestLinkedResourceMatcher:
    """Tests for Dataplex linked_resource matching."""

    async def test_linked_resource_exact_match(self):
        """Dataplex linked_resource URL matches BigQuery entity."""
        pair = EntityPair(
            entity1={
                "canonical_id": "bigquery:my-project.analytics.users",
                "entity_type": "table",
                "source_system": "bigquery",
                "properties": {"project": "my-project", "dataset": "analytics", "table_id": "users"},
            },
            entity2={
                "canonical_id": "dataplex:entry/users",
                "entity_type": "catalog_entry",
                "source_system": "dataplex",
                "properties": {
                    "linked_resource": "//bigquery.googleapis.com/projects/my-project/datasets/analytics/tables/users"
                },
            },
        )
        matcher = LinkedResourceMatcher(...)
        result = await matcher.match(pair)
        assert result.confidence == 0.99

    async def test_linked_resource_no_match_different_table(self):
        """Different table in linked_resource should not match."""

    async def test_linked_resource_invalid_format(self):
        """Malformed linked_resource should return no match, not crash."""

    async def test_linked_resource_gcs_ignored(self):
        """GCS linked_resources should be handled gracefully."""
```

#### 3.4.8 NEW: `tests/e2e/test_resolution_activation.py`

**Purpose**: End-to-end test that verifies the full resolve pipeline creates SAME_AS edges.

**Prerequisites**: Neo4j running with test data (BigQuery and dbt entities).

```python
class TestResolutionActivation:
    """E2E tests for entity resolution pipeline."""

    @pytest.fixture
    def seed_test_graph(self, neo4j_adapter):
        """
        Seed Neo4j with known BigQuery + dbt entities.

        Creates:
        - bigquery:test-project.analytics.users (TABLE)
        - dbt:analytics.users (DBT_MODEL) with database=test-project, schema=analytics, identifier=users
        - bigquery:test-project.analytics.orders (TABLE)
        - dbt:analytics.stg_orders (DBT_MODEL) with database=test-project, schema=analytics, identifier=stg_orders
        - dataplex:entry/users (CATALOG_ENTRY) with linked_resource=...users
        """

    async def test_resolve_creates_same_as_edges(self, neo4j_adapter, seed_test_graph):
        """Resolve should create SAME_AS between matching BigQuery and dbt entities."""
        engine = create_default_engine(neo4j_adapter)
        result = await engine.resolve(dry_run=False)

        assert result.matches_found >= 1
        assert result.auto_merged >= 1

        # Verify SAME_AS edge exists
        edges = neo4j_adapter.query(
            "MATCH (a:Entity)-[r:SAME_AS]-(b:Entity) "
            "WHERE a.id = $id RETURN r.confidence as confidence",
            {"id": "bigquery:test-project.analytics.users"}
        )
        assert len(edges) >= 1
        assert edges[0]["confidence"] >= 0.9

    async def test_resolve_dry_run_no_edges(self, neo4j_adapter, seed_test_graph):
        """Dry run should find matches but not create edges."""
        engine = create_default_engine(neo4j_adapter)
        result = await engine.resolve(dry_run=True)

        assert result.matches_found >= 1
        edges = neo4j_adapter.query(
            "MATCH ()-[r:SAME_AS]-() RETURN count(r) as count",
            {}
        )
        assert edges[0]["count"] == 0

    async def test_resolve_confidence_on_same_as(self, neo4j_adapter, seed_test_graph):
        """SAME_AS edges should carry confidence from the matcher."""

    async def test_resolve_idempotent(self, neo4j_adapter, seed_test_graph):
        """Running resolve twice should not create duplicate SAME_AS edges."""

    async def test_resolve_dataplex_linked_resource(self, neo4j_adapter, seed_test_graph):
        """Dataplex catalog_entry with linked_resource should match BigQuery entity."""
```

### 3.5 CLI Commands -- Exact Interface

```
$ knowledge-extract resolve --help

Usage: knowledge-extract resolve [OPTIONS]

  Run entity resolution to create SAME_AS relationships.

Options:
  -r, --rule [bigquery-dbt|bigquery-dataplex|glossary|all]
                                  Resolution rule to run  [default: all]
  --dry-run                       Find matches but do not create SAME_AS
                                  relationships
  -o, --output PATH               Output results to JSON file
  --help                          Show this message and exit.


$ knowledge-extract discover --help

Usage: knowledge-extract discover [OPTIONS]

  Run relationship discovery to find implicit connections.

Options:
  -s, --strategy [structural_similarity|co_occurrence|pattern_matching|all]
                                  Discovery strategy to run  [default: all]
  --min-confidence FLOAT          Minimum confidence threshold  [default: 0.5]
  --dry-run                       Discover relationships but do not persist
  -o, --output PATH               Output results to JSON file
  --help                          Show this message and exit.


$ knowledge-extract migrate-confidence --help

Usage: knowledge-extract migrate-confidence [OPTIONS]

  Backfill confidence and last_verified on existing relationships.

Options:
  --dry-run                       Show counts without making changes
  --help                          Show this message and exit.
```

### 3.6 Density Metrics

The following metrics are added to the statistics service and API:

| Metric | Cypher Source | Purpose |
|--------|--------------|---------|
| `avg_edges_per_node` | `MATCH (n)-[r]-() RETURN avg(count(r))` | Core density measure; target is 15+ for mature graph |
| `max_edges_per_node` | Same query, `max()` | Identify hub nodes |
| `min_edges_per_node` | Same query, `min()` | Find disconnected entities |
| `isolated_nodes` | `count(CASE WHEN degree = 0)` | Entities with no relationships at all |
| `cross_system_links` | `MATCH ()-[r:SAME_AS]-() WHERE different source` | Number of cross-system SAME_AS edges |
| `relationship_confidence` | `avg(r.confidence) per type(r)` | Average confidence by relationship type |

### 3.7 Test Strategy

| Test Type | Count | Description |
|-----------|-------|-------------|
| Unit: FQN matcher | ~5 | Property-based FQN matching |
| Unit: LinkedResource matcher | ~4 | Dataplex URL parsing and matching |
| Unit: CLI commands | ~3 | Click command validation |
| Unit: Statistics queries | ~3 | Density metric calculations |
| E2E: Resolution pipeline | ~5 | Full resolve with test graph |
| **Total** | **~20** | |

**Acceptance Criteria:**
- `knowledge-extract resolve --dry-run` reports matches without modifying the graph.
- `knowledge-extract resolve` creates `SAME_AS` edges between BigQuery tables and their dbt model counterparts.
- `knowledge-extract resolve` creates `SAME_AS` edges between BigQuery tables and their Dataplex catalog entries.
- All `SAME_AS` edges have `confidence` and `last_verified` properties.
- `knowledge-extract discover --dry-run` discovers relationships without persisting them.
- `GET /statistics` returns `avg_edges_per_node`, `cross_system_links`, and `isolated_nodes`.
- Running `resolve` twice does not create duplicate `SAME_AS` edges (MERGE semantics).

### 3.8 Dependency on Phase 21.1

Phase 21.2 depends on Phase 21.1 because:

1. The `SAME_AS` edges created by resolution need to carry confidence values from `confidence.py`.
2. The `RelationshipDiscoveryEngine` stores confidence on discovered relationships; these should use `SourceConfidence.DISCOVERED_MIN/MAX` bounds from `confidence.py`.
3. The `migrate-confidence` CLI command (defined in 21.1 migration plan) is implemented as part of the 21.2 CLI additions.

**Implementation order:**
1. Create `confidence.py` (21.1)
2. Modify Neo4j adapter (21.1)
3. Modify plugins (21.1)
4. Modify API models and routers (21.1)
5. Create new matchers -- `FQNMatcher`, `LinkedResourceMatcher` (21.2)
6. Fix resolution rules (21.2)
7. Add CLI commands (21.2)
8. Add density metrics to statistics service (21.2)
9. Write all tests (both phases)

---

## 4. Sequencing & Dependencies

```
Phase 21.1                           Phase 21.2
─────────                            ─────────

 ┌─────────────────────┐
 │ 1. confidence.py    │
 │    (NEW)             │
 └──────────┬──────────┘
            │
 ┌──────────▼──────────┐
 │ 2. neo4j_adapter.py │
 │    (last_verified)   │
 └──────────┬──────────┘
            │
 ┌──────────▼──────────┐
 │ 3. Plugin updates   │─ ─ ─ ─ ─ ┐
 │    (6 plugins)       │           │
 └──────────┬──────────┘           │
            │                       │
 ┌──────────▼──────────┐           │
 │ 4. API models +     │           │
 │    routers           │           │
 └──────────┬──────────┘           │
            │                       │
            ├ ─ ─ ─ GATE ─ ─ ─ ─ ─┤
            │                       │
            │              ┌────────▼────────┐
            │              │ 5. FQN Matcher  │
            │              │    + LinkedRes  │
            │              │    (NEW files)  │
            │              └────────┬────────┘
            │                       │
            │              ┌────────▼────────┐
            │              │ 6. Fix rules    │
            │              │    (bq_dbt,     │
            │              │     bq_dataplex)│
            │              └────────┬────────┘
            │                       │
            │              ┌────────▼────────┐
            │              │ 7. CLI commands │
            │              │    (resolve,    │
            │              │     discover,   │
            │              │     migrate)    │
            │              └────────┬────────┘
            │                       │
            │              ┌────────▼────────┐
            │              │ 8. Statistics   │
            │              │    service      │
            │              └────────┬────────┘
            │                       │
 ┌──────────▼───────────────────────▼──────────┐
 │ 9. Tests (unit + integration + e2e)          │
 └──────────────────────────────────────────────┘
```

---

## 5. Risk Assessment

| Risk | Severity | Probability | Mitigation |
|------|----------|-------------|------------|
| **dbt models lack `database`/`schema`/`identifier` properties** -- dbt extractor may not store these fields on the Neo4j node | High | Medium | Verify dbt extractor output; add property extraction from manifest if missing |
| **Neo4j relationship property indexes slow down writes** | Medium | Low | Only add indexes on SAME_AS initially; benchmark before adding more |
| **Backfill migration on large graph is slow** | Medium | Medium | Run in batches with `CALL { ... } IN TRANSACTIONS OF 1000 ROWS`; provide progress output |
| **ExactIdMatcher interface changes break existing tests** | Low | Low | New matchers are additive; existing `ExactIdMatcher` unchanged |
| **Async/sync mismatch between CLI and resolution engine** | Medium | Medium | The `EntityResolutionEngine.resolve()` is async. CLI must use `asyncio.run()`. The storage adapter used by the engine (`execute_query`) is called with `await` but `Neo4jAdapter.execute_query` is synchronous. Need to wrap or use `AsyncNeo4jAdapter`. |
| **Dataplex `linked_resource` format varies by entry type** | Medium | Medium | Regex pattern handles BigQuery format; log and skip unrecognized formats |

### Async/Sync Architecture Note

The `EntityResolutionEngine` (from `resolution/engine.py`) uses `async def resolve()` and calls `await self.storage.execute_query()`. However, `Neo4jAdapter.execute_query()` (from `storage/neo4j_adapter.py`) is synchronous. The API layer uses `AsyncNeo4jAdapter` (from `api/storage_async.py`).

For the CLI commands, we have two options:
1. **Wrap sync adapter in async**: Use `asyncio.to_thread()` to call sync `Neo4jAdapter` methods from the async resolution engine.
2. **Use AsyncNeo4jAdapter directly**: Initialize the async adapter for CLI use.

**Decision**: Use option 2 (AsyncNeo4jAdapter) since the resolution engine is already written for async. The CLI will use `asyncio.run()` to drive the async engine.

---

## 6. Success Criteria

### Phase 21.1 Success Criteria

| Criterion | Measurable Target |
|-----------|-------------------|
| All plugins use centralized confidence | Zero hardcoded confidence floats outside of `confidence.py` |
| Relationship properties complete | 100% of relationships have `confidence` and `last_verified` (after migration) |
| API filtering works | `?min_confidence=0.8` returns only relationships with confidence >= 0.8 |
| API response model updated | All `RelationshipResponse` objects include `confidence` and `last_verified` |
| Tests pass | 19+ new tests, all green |
| Backward compatible | Existing API consumers unaffected (new fields have defaults) |

### Phase 21.2 Success Criteria

| Criterion | Measurable Target |
|-----------|-------------------|
| SAME_AS edges created | `resolve` creates >= 1 SAME_AS edge on any graph with overlapping BigQuery + dbt data |
| Dry run works | `--dry-run` reports matches without writing |
| Idempotent | Running `resolve` twice produces same edge count |
| Confidence on SAME_AS | All SAME_AS edges have `confidence` >= 0.5 |
| CLI commands work | `resolve`, `discover`, `migrate-confidence` all run without error |
| Density metrics available | `GET /statistics` returns `avg_edges_per_node` |
| Tests pass | 20+ new tests, all green |

---

## 7. Estimated Effort

### Phase 21.1: Confidence Scoring Infrastructure

| Task | Files | Estimated Hours |
|------|-------|-----------------|
| Create `confidence.py` | 1 new | 2h |
| Modify `neo4j_adapter.py` (last_verified, index) | 1 | 2h |
| Modify 6 plugin files (import constants) | 6 | 3h |
| Modify `responses.py` (add fields) | 1 | 1h |
| Modify API routers (min_confidence, sort_by) | 3 | 3h |
| Write unit tests | 2 new | 3h |
| Migration Cypher scripts | 1 | 1h |
| **Subtotal** | **15 files** | **15h** |

### Phase 21.2: Entity Resolution Activation

| Task | Files | Estimated Hours |
|------|-------|-----------------|
| Create `fqn_matcher.py` | 1 new | 3h |
| Create `linked_resource_matcher.py` | 1 new | 2h |
| Fix `bigquery_dbt.py` rule | 1 | 2h |
| Fix `bigquery_dataplex.py` rule | 1 | 1h |
| Add CLI commands to `cli.py` | 1 | 4h |
| Modify `statistics_service.py` + response model | 2 | 3h |
| Write unit tests for matchers and rules | 1 new | 4h |
| Write E2E tests | 1 new | 4h |
| **Subtotal** | **9 files** | **23h** |

### Total: ~38 hours across 24 files (7 new, 17 modified)
