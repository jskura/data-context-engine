# Entity Similarity Engine - Technical Design Document

**Component**: Entity Similarity Engine
**Author**: Knowledge Extraction Team
**Date**: 2026-01-10
**Status**: Draft
**Phase**: 14
**Version**: 1.0

---

## Table of Contents

1. [Overview](#1-overview)
2. [Similarity Algorithms](#2-similarity-algorithms)
3. [API Design](#3-api-design)
4. [Data Model](#4-data-model)
5. [Implementation](#5-implementation)
6. [Neo4j Queries](#6-neo4j-queries)
7. [UI Components](#7-ui-components)
8. [Testing Strategy](#8-testing-strategy)
9. [Implementation Plan](#9-implementation-plan)
10. [Success Criteria](#10-success-criteria)

---

## 1. Overview

### 1.1 Problem Statement

Organizations with large data estates frequently face challenges identifying structurally similar entities (tables, views, models) within their knowledge graph. This leads to:

- **Duplicate model creation**: Teams unknowingly build similar models, wasting engineering effort
- **Missed consolidation opportunities**: Similar tables exist across datasets that could be merged
- **Data discovery gaps**: Users struggle to find alternatives or related data assets
- **Governance challenges**: Similar data in different locations may have inconsistent access controls

### 1.2 Purpose

The Entity Similarity Engine provides automated detection and scoring of structurally similar entities in the knowledge graph, enabling:

1. **Proactive duplicate prevention** - Alert users before creating duplicate models
2. **Asset discovery** - Help users find related or alternative data sources
3. **Data consolidation** - Identify candidates for merging or decommissioning
4. **Impact analysis** - Understand which entities might be affected by changes to similar entities

### 1.3 Scope

**In Scope (Phase 14)**:
- Column overlap similarity (Jaccard index)
- Name similarity (fuzzy string matching)
- Schema structure comparison
- Statistical profile comparison (row counts, distributions)
- REST API for similarity queries
- SIMILAR_TO relationship creation with confidence scores
- Caching layer for performance
- Basic UI components for similarity exploration

**Out of Scope (Future Phases)**:
- Semantic similarity (requires ML embeddings)
- Business glossary-based similarity
- User feedback incorporation
- Real-time similarity detection during model creation

### 1.4 Use Cases

| Use Case | Description | Primary User |
|----------|-------------|--------------|
| **UC-1: Duplicate Prevention** | Before creating a new dbt model, check if similar models exist | Data Engineer |
| **UC-2: Asset Discovery** | Find tables similar to a known good table | Data Analyst |
| **UC-3: Data Consolidation** | Identify duplicate/near-duplicate tables for cleanup | Data Architect |
| **UC-4: Migration Planning** | Find source tables similar to target schema | Platform Engineer |
| **UC-5: Impact Analysis** | When changing a table, identify similar tables that might need changes | Data Governance |

---

## 2. Similarity Algorithms

### 2.1 Overview

The engine employs multiple similarity algorithms, each targeting different aspects of entity similarity. Results are combined using weighted scoring.

```
Overall Similarity = w1 * ColumnOverlap + w2 * NameSimilarity + w3 * SchemaStructure + w4 * Statistical
```

Default weights: `w1=0.4, w2=0.2, w3=0.25, w4=0.15`

### 2.2 Column Overlap (Jaccard Similarity)

**Algorithm**: Jaccard Index on normalized column names

```
Jaccard(A, B) = |A ∩ B| / |A ∪ B|
```

Where A and B are sets of normalized column names.

**Normalization Steps**:
1. Convert to lowercase
2. Strip whitespace
3. Remove common suffixes (`_id`, `_at`, `_ts`)
4. Filter out metadata columns (`_metadata`, `created_at`, `updated_at`, `etl_timestamp`)

**Implementation**:

```python
def jaccard_column_overlap(
    columns_a: Set[str],
    columns_b: Set[str],
    ignore_columns: Set[str] = None
) -> float:
    """
    Calculate Jaccard similarity on column names.

    Args:
        columns_a: Set of column names from entity A
        columns_b: Set of column names from entity B
        ignore_columns: Columns to exclude from comparison

    Returns:
        Jaccard similarity score (0.0 to 1.0)

    Examples:
        >>> jaccard_column_overlap(
        ...     {"user_id", "email", "name", "created_at"},
        ...     {"customer_id", "email", "name", "updated_at"}
        ... )
        0.5  # {email, name} / {user_id, email, name, customer_id}
    """
    ignore = ignore_columns or DEFAULT_IGNORE_COLUMNS

    # Normalize and filter
    set_a = {normalize_column(c) for c in columns_a if c not in ignore}
    set_b = {normalize_column(c) for c in columns_b if c not in ignore}

    if not set_a or not set_b:
        return 0.0

    intersection = set_a & set_b
    union = set_a | set_b

    return len(intersection) / len(union) if union else 0.0
```

**Configuration**:

```python
@dataclass
class ColumnOverlapConfig:
    """Configuration for column overlap similarity."""

    # Columns to always ignore
    ignore_columns: Set[str] = field(default_factory=lambda: {
        "_metadata", "_ingested_at", "_loaded_at", "_row_id",
        "created_at", "updated_at", "etl_timestamp",
        "load_timestamp", "dw_insert_timestamp", "dw_update_timestamp",
    })

    # Column name suffixes to strip for comparison
    strip_suffixes: List[str] = field(default_factory=lambda: [
        "_id", "_at", "_ts", "_date", "_timestamp"
    ])

    # Minimum columns required for meaningful comparison
    min_columns: int = 3

    # Weight for weighted Jaccard (column position matters)
    use_weighted: bool = False
```

### 2.3 Name Similarity

**Algorithms**: Multiple fuzzy string matching algorithms with ensemble scoring.

#### 2.3.1 Levenshtein Distance (Edit Distance)

Minimum number of single-character edits (insertions, deletions, substitutions) required to transform one string into another.

```python
def levenshtein_similarity(name_a: str, name_b: str) -> float:
    """
    Calculate Levenshtein-based similarity.

    Args:
        name_a: First entity name
        name_b: Second entity name

    Returns:
        Similarity score (0.0 to 1.0)

    Formula:
        1 - (edit_distance / max(len(a), len(b)))

    Examples:
        >>> levenshtein_similarity("users", "user")
        0.8  # 1 edit, max_len=5, 1 - 1/5 = 0.8
        >>> levenshtein_similarity("customers", "clients")
        0.33  # 6 edits, max_len=9
    """
    if not name_a or not name_b:
        return 0.0

    distance = levenshtein_distance(name_a.lower(), name_b.lower())
    max_len = max(len(name_a), len(name_b))

    return 1 - (distance / max_len) if max_len > 0 else 0.0
```

#### 2.3.2 Jaro-Winkler Similarity

Better for short strings; gives higher scores to strings that match from the beginning.

```python
def jaro_winkler_similarity(name_a: str, name_b: str, prefix_weight: float = 0.1) -> float:
    """
    Calculate Jaro-Winkler similarity.

    Advantages:
        - Better for short strings (table names)
        - Rewards common prefixes (stg_, dim_, fct_)

    Args:
        name_a: First entity name
        name_b: Second entity name
        prefix_weight: Weight for common prefix bonus (default 0.1)

    Returns:
        Similarity score (0.0 to 1.0)

    Examples:
        >>> jaro_winkler_similarity("stg_users", "stg_customers")
        0.72  # Common "stg_" prefix gets bonus
        >>> jaro_winkler_similarity("dim_customer", "fact_customer")
        0.68  # Different prefixes
    """
    jaro = jaro_similarity(name_a.lower(), name_b.lower())

    # Find common prefix length (max 4 chars)
    prefix_len = 0
    for i in range(min(4, len(name_a), len(name_b))):
        if name_a[i].lower() == name_b[i].lower():
            prefix_len += 1
        else:
            break

    return jaro + (prefix_len * prefix_weight * (1 - jaro))
```

#### 2.3.3 Token-Based Similarity

Handles reordering and abbreviations.

```python
def token_similarity(name_a: str, name_b: str) -> float:
    """
    Token-based similarity using set operations.

    Handles:
        - Word reordering: "user_orders" vs "orders_user"
        - Common abbreviations: "cust" vs "customer"

    Args:
        name_a: First entity name
        name_b: Second entity name

    Returns:
        Similarity score (0.0 to 1.0)

    Examples:
        >>> token_similarity("user_order_details", "order_user_details")
        1.0  # Same tokens, different order
        >>> token_similarity("customer_dim", "dim_customers")
        0.75  # "customer" vs "customers" partial match
    """
    tokens_a = set(tokenize(name_a))
    tokens_b = set(tokenize(name_b))

    # Handle empty sets
    if not tokens_a or not tokens_b:
        return 0.0

    # Exact match tokens
    exact_matches = tokens_a & tokens_b

    # Fuzzy match remaining tokens
    remaining_a = tokens_a - exact_matches
    remaining_b = tokens_b - exact_matches
    fuzzy_matches = count_fuzzy_matches(remaining_a, remaining_b, threshold=0.8)

    total_matches = len(exact_matches) + fuzzy_matches
    total_tokens = len(tokens_a | tokens_b)

    return total_matches / total_tokens if total_tokens > 0 else 0.0


def tokenize(name: str) -> List[str]:
    """Split name into tokens."""
    # Split on underscores, camelCase, numbers
    import re
    return [t.lower() for t in re.split(r'[_\s]|(?<=[a-z])(?=[A-Z])', name) if t]
```

#### 2.3.4 Ensemble Name Similarity

```python
def name_similarity(
    name_a: str,
    name_b: str,
    weights: Optional[Dict[str, float]] = None
) -> float:
    """
    Ensemble name similarity combining multiple algorithms.

    Args:
        name_a: First entity name
        name_b: Second entity name
        weights: Algorithm weights (default: levenshtein=0.3, jaro_winkler=0.4, token=0.3)

    Returns:
        Weighted similarity score (0.0 to 1.0)
    """
    weights = weights or {
        "levenshtein": 0.3,
        "jaro_winkler": 0.4,
        "token": 0.3
    }

    scores = {
        "levenshtein": levenshtein_similarity(name_a, name_b),
        "jaro_winkler": jaro_winkler_similarity(name_a, name_b),
        "token": token_similarity(name_a, name_b)
    }

    return sum(scores[k] * weights[k] for k in weights)
```

### 2.4 Schema Structure Similarity

**Approach**: Compare column types, nullable patterns, and structural characteristics.

```python
@dataclass
class ColumnSchema:
    """Schema information for a column."""
    name: str
    data_type: str
    nullable: bool
    position: int
    is_primary_key: bool = False
    is_foreign_key: bool = False


def schema_structure_similarity(
    schema_a: List[ColumnSchema],
    schema_b: List[ColumnSchema]
) -> float:
    """
    Calculate structural similarity based on schema patterns.

    Considers:
        - Column type distribution
        - Nullable patterns
        - Primary/foreign key positions
        - Column ordering similarity

    Args:
        schema_a: Schema of entity A
        schema_b: Schema of entity B

    Returns:
        Structural similarity score (0.0 to 1.0)

    Examples:
        >>> # Two tables with same column types
        >>> schema_structure_similarity(
        ...     [ColumnSchema("id", "INTEGER", False, 0, True),
        ...      ColumnSchema("name", "STRING", True, 1)],
        ...     [ColumnSchema("user_id", "INTEGER", False, 0, True),
        ...      ColumnSchema("full_name", "STRING", True, 1)]
        ... )
        0.95  # Same types, positions, nullable patterns
    """
    if not schema_a or not schema_b:
        return 0.0

    # Component scores
    type_sim = type_distribution_similarity(schema_a, schema_b)
    nullable_sim = nullable_pattern_similarity(schema_a, schema_b)
    key_sim = key_pattern_similarity(schema_a, schema_b)
    size_sim = 1 - abs(len(schema_a) - len(schema_b)) / max(len(schema_a), len(schema_b))

    # Weighted combination
    return (
        0.4 * type_sim +
        0.2 * nullable_sim +
        0.2 * key_sim +
        0.2 * size_sim
    )


def type_distribution_similarity(
    schema_a: List[ColumnSchema],
    schema_b: List[ColumnSchema]
) -> float:
    """Compare column type distributions."""
    def type_distribution(schema: List[ColumnSchema]) -> Dict[str, float]:
        types = [normalize_type(c.data_type) for c in schema]
        total = len(types)
        return {t: types.count(t) / total for t in set(types)}

    dist_a = type_distribution(schema_a)
    dist_b = type_distribution(schema_b)

    all_types = set(dist_a.keys()) | set(dist_b.keys())

    # Cosine similarity of distributions
    dot_product = sum(dist_a.get(t, 0) * dist_b.get(t, 0) for t in all_types)
    norm_a = sum(v**2 for v in dist_a.values()) ** 0.5
    norm_b = sum(v**2 for v in dist_b.values()) ** 0.5

    return dot_product / (norm_a * norm_b) if norm_a * norm_b > 0 else 0.0


def normalize_type(data_type: str) -> str:
    """Normalize data types across different systems."""
    type_mapping = {
        # String types
        "STRING": "STRING", "VARCHAR": "STRING", "TEXT": "STRING",
        "CHAR": "STRING", "NVARCHAR": "STRING",
        # Integer types
        "INTEGER": "INTEGER", "INT64": "INTEGER", "BIGINT": "INTEGER",
        "INT": "INTEGER", "SMALLINT": "INTEGER",
        # Float types
        "FLOAT": "FLOAT", "FLOAT64": "FLOAT", "DOUBLE": "FLOAT",
        "DECIMAL": "FLOAT", "NUMERIC": "FLOAT",
        # Date/time types
        "DATE": "DATE", "DATETIME": "DATETIME", "TIMESTAMP": "TIMESTAMP",
        # Boolean
        "BOOLEAN": "BOOLEAN", "BOOL": "BOOLEAN",
        # Other
        "BYTES": "BYTES", "BLOB": "BYTES",
        "ARRAY": "ARRAY", "STRUCT": "STRUCT", "RECORD": "STRUCT",
    }
    return type_mapping.get(data_type.upper(), data_type.upper())
```

### 2.5 Statistical Similarity

**Approach**: Compare statistical profiles when available.

```python
@dataclass
class StatisticalProfile:
    """Statistical profile of an entity."""
    row_count: Optional[int] = None
    size_bytes: Optional[int] = None
    last_modified: Optional[datetime] = None

    # Column statistics (optional)
    null_percentage: Optional[Dict[str, float]] = None  # column -> null %
    distinct_counts: Optional[Dict[str, int]] = None    # column -> distinct count
    value_distributions: Optional[Dict[str, Dict]] = None  # column -> distribution


def statistical_similarity(
    profile_a: StatisticalProfile,
    profile_b: StatisticalProfile
) -> float:
    """
    Calculate similarity based on statistical profiles.

    Uses log-scale for row counts and sizes to handle large differences.

    Args:
        profile_a: Statistical profile of entity A
        profile_b: Statistical profile of entity B

    Returns:
        Statistical similarity score (0.0 to 1.0)

    Examples:
        >>> statistical_similarity(
        ...     StatisticalProfile(row_count=1_000_000, size_bytes=500_000_000),
        ...     StatisticalProfile(row_count=1_200_000, size_bytes=600_000_000)
        ... )
        0.85  # Similar scale (within same order of magnitude)
    """
    scores = []

    # Row count similarity (log scale)
    if profile_a.row_count and profile_b.row_count:
        log_a = math.log10(max(profile_a.row_count, 1))
        log_b = math.log10(max(profile_b.row_count, 1))
        row_sim = 1 - abs(log_a - log_b) / max(log_a, log_b, 1)
        scores.append(("row_count", max(0, row_sim)))

    # Size similarity (log scale)
    if profile_a.size_bytes and profile_b.size_bytes:
        log_a = math.log10(max(profile_a.size_bytes, 1))
        log_b = math.log10(max(profile_b.size_bytes, 1))
        size_sim = 1 - abs(log_a - log_b) / max(log_a, log_b, 1)
        scores.append(("size", max(0, size_sim)))

    # Null percentage similarity
    if profile_a.null_percentage and profile_b.null_percentage:
        common_cols = set(profile_a.null_percentage.keys()) & set(profile_b.null_percentage.keys())
        if common_cols:
            null_diffs = [
                abs(profile_a.null_percentage[c] - profile_b.null_percentage[c])
                for c in common_cols
            ]
            null_sim = 1 - sum(null_diffs) / len(null_diffs)
            scores.append(("null_pattern", max(0, null_sim)))

    if not scores:
        return 0.5  # Neutral when no statistical data available

    return sum(s[1] for s in scores) / len(scores)
```

### 2.6 Composite Similarity Score

```python
@dataclass
class SimilarityWeights:
    """Weights for combining similarity components."""
    column_overlap: float = 0.40
    name_similarity: float = 0.20
    schema_structure: float = 0.25
    statistical: float = 0.15

    def __post_init__(self):
        total = (self.column_overlap + self.name_similarity +
                 self.schema_structure + self.statistical)
        if abs(total - 1.0) > 0.01:
            raise ValueError(f"Weights must sum to 1.0, got {total}")


def composite_similarity(
    entity_a: EntityData,
    entity_b: EntityData,
    weights: Optional[SimilarityWeights] = None
) -> SimilarityResult:
    """
    Calculate composite similarity score.

    Args:
        entity_a: Data for entity A
        entity_b: Data for entity B
        weights: Component weights (default: column_overlap=0.4, name=0.2, structure=0.25, stats=0.15)

    Returns:
        SimilarityResult with overall score and component breakdown

    Examples:
        >>> composite_similarity(entity_a, entity_b)
        SimilarityResult(
            overall_score=0.75,
            components={
                "column_overlap": 0.80,
                "name_similarity": 0.45,
                "schema_structure": 0.90,
                "statistical": 0.70
            }
        )
    """
    weights = weights or SimilarityWeights()

    components = {}

    # Calculate each component
    components["column_overlap"] = jaccard_column_overlap(
        entity_a.column_names, entity_b.column_names
    )

    components["name_similarity"] = name_similarity(
        entity_a.name, entity_b.name
    )

    components["schema_structure"] = schema_structure_similarity(
        entity_a.schema, entity_b.schema
    )

    components["statistical"] = statistical_similarity(
        entity_a.stats, entity_b.stats
    )

    # Weighted sum
    overall_score = (
        weights.column_overlap * components["column_overlap"] +
        weights.name_similarity * components["name_similarity"] +
        weights.schema_structure * components["schema_structure"] +
        weights.statistical * components["statistical"]
    )

    return SimilarityResult(
        overall_score=overall_score,
        components=components,
        weights=weights
    )
```

---

## 3. API Design

### 3.1 Endpoint Overview

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/v1/entities/{id}/similar` | GET | Find entities similar to a given entity |
| `/api/v1/similarity/compare` | POST | Compare two specific entities |
| `/api/v1/similarity/duplicates` | GET | Find potential duplicate entities |
| `/api/v1/similarity/batch` | POST | Batch comparison of multiple entity pairs |

### 3.2 Find Similar Entities

**Endpoint**: `GET /api/v1/entities/{entity_id}/similar`

Find entities that are structurally similar to the given entity.

**Path Parameters**:

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `entity_id` | string | Yes | Canonical ID of the entity (URL-encoded) |

**Query Parameters**:

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `limit` | integer | 10 | Maximum results to return (1-100) |
| `min_score` | float | 0.5 | Minimum similarity score (0.0-1.0) |
| `entity_type` | string[] | null | Filter by entity types |
| `source_system` | string[] | null | Filter by source systems |
| `include_components` | boolean | false | Include component score breakdown |
| `algorithm` | string | "composite" | Algorithm: "composite", "column_overlap", "name", "structure" |

**Request Example**:

```http
GET /api/v1/entities/bigquery%3Amy-project.analytics.users/similar?limit=10&min_score=0.7&include_components=true
Accept: application/json
```

**Response Schema**:

```python
class SimilarEntityResult(BaseModel):
    """A single similar entity result."""
    entity: EntityResponse
    similarity_score: float = Field(
        ge=0.0, le=1.0,
        description="Overall similarity score"
    )
    components: Optional[Dict[str, float]] = Field(
        default=None,
        description="Component score breakdown (if requested)"
    )
    matching_columns: Optional[List[str]] = Field(
        default=None,
        description="Columns that match between entities"
    )


class SimilarEntitiesResponse(BaseModel):
    """Response for similar entities query."""
    source_entity_id: str = Field(
        description="The entity for which similar entities were found"
    )
    similar_entities: List[SimilarEntityResult] = Field(
        description="List of similar entities, ordered by similarity score (descending)"
    )
    total_found: int = Field(
        description="Total number of similar entities found (before limit)"
    )
    algorithm: str = Field(
        description="Algorithm used for similarity calculation"
    )
    min_score_threshold: float = Field(
        description="Minimum score threshold applied"
    )
    took_ms: int = Field(
        description="Query execution time in milliseconds"
    )
```

**Response Example** (200 OK):

```json
{
  "source_entity_id": "bigquery:my-project.analytics.users",
  "similar_entities": [
    {
      "entity": {
        "canonical_id": "bigquery:my-project.raw.customers",
        "entity_type": "table",
        "name": "customers",
        "source_system": "bigquery",
        "extracted_at": "2026-01-10T10:00:00Z",
        "properties": {
          "dataset": "raw",
          "project": "my-project",
          "row_count": 1500000
        }
      },
      "similarity_score": 0.85,
      "components": {
        "column_overlap": 0.90,
        "name_similarity": 0.65,
        "schema_structure": 0.88,
        "statistical": 0.80
      },
      "matching_columns": ["user_id", "email", "name", "created_at", "status"]
    },
    {
      "entity": {
        "canonical_id": "dbt:my-project.staging.stg_users",
        "entity_type": "dbt_model",
        "name": "stg_users",
        "source_system": "dbt",
        "extracted_at": "2026-01-10T10:00:00Z",
        "properties": {}
      },
      "similarity_score": 0.78,
      "components": {
        "column_overlap": 0.82,
        "name_similarity": 0.75,
        "schema_structure": 0.80,
        "statistical": 0.65
      },
      "matching_columns": ["user_id", "email", "name", "status"]
    }
  ],
  "total_found": 5,
  "algorithm": "composite",
  "min_score_threshold": 0.7,
  "took_ms": 145
}
```

**Error Responses**:

| Status | Description |
|--------|-------------|
| 400 | Invalid parameters (min_score out of range, invalid algorithm) |
| 404 | Entity not found |
| 500 | Internal server error |

### 3.3 Compare Two Entities

**Endpoint**: `POST /api/v1/similarity/compare`

Compare two specific entities and get detailed similarity breakdown.

**Request Schema**:

```python
class CompareRequest(BaseModel):
    """Request to compare two entities."""
    entity_a: str = Field(
        description="Canonical ID of first entity"
    )
    entity_b: str = Field(
        description="Canonical ID of second entity"
    )
    include_details: bool = Field(
        default=True,
        description="Include detailed comparison information"
    )
    weights: Optional[Dict[str, float]] = Field(
        default=None,
        description="Custom weights for similarity components"
    )
```

**Request Example**:

```http
POST /api/v1/similarity/compare
Content-Type: application/json

{
  "entity_a": "bigquery:my-project.analytics.users",
  "entity_b": "bigquery:my-project.raw.customers",
  "include_details": true
}
```

**Response Schema**:

```python
class ColumnComparison(BaseModel):
    """Detailed column comparison."""
    common_columns: List[str]
    only_in_a: List[str]
    only_in_b: List[str]
    type_mismatches: List[Dict[str, str]]


class CompareResponse(BaseModel):
    """Response for entity comparison."""
    entity_a: EntityResponse
    entity_b: EntityResponse
    similarity_score: float = Field(
        ge=0.0, le=1.0,
        description="Overall similarity score"
    )
    components: Dict[str, float] = Field(
        description="Breakdown by similarity component"
    )
    column_comparison: Optional[ColumnComparison] = Field(
        default=None,
        description="Detailed column-level comparison"
    )
    recommendation: str = Field(
        description="Human-readable recommendation"
    )
```

**Response Example** (200 OK):

```json
{
  "entity_a": {
    "canonical_id": "bigquery:my-project.analytics.users",
    "entity_type": "table",
    "name": "users",
    "source_system": "bigquery",
    "extracted_at": "2026-01-10T10:00:00Z",
    "properties": {}
  },
  "entity_b": {
    "canonical_id": "bigquery:my-project.raw.customers",
    "entity_type": "table",
    "name": "customers",
    "source_system": "bigquery",
    "extracted_at": "2026-01-10T10:00:00Z",
    "properties": {}
  },
  "similarity_score": 0.85,
  "components": {
    "column_overlap": 0.90,
    "name_similarity": 0.65,
    "schema_structure": 0.88,
    "statistical": 0.80
  },
  "column_comparison": {
    "common_columns": ["user_id", "email", "name", "created_at", "status"],
    "only_in_a": ["last_login", "preferences"],
    "only_in_b": ["customer_segment", "acquisition_date"],
    "type_mismatches": [
      {"column": "status", "type_a": "STRING", "type_b": "INTEGER"}
    ]
  },
  "recommendation": "HIGH_SIMILARITY: These entities share 5 common columns (90% overlap). Consider whether they represent the same data or could be consolidated."
}
```

### 3.4 Find Potential Duplicates

**Endpoint**: `GET /api/v1/similarity/duplicates`

Find entity pairs that are likely duplicates based on high similarity.

**Query Parameters**:

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `threshold` | float | 0.9 | Minimum similarity to consider duplicate |
| `entity_type` | string[] | null | Filter by entity types |
| `source_system` | string[] | null | Filter by source systems |
| `dataset` | string | null | Filter by dataset (project.dataset) |
| `limit` | integer | 50 | Maximum duplicate pairs to return |
| `offset` | integer | 0 | Pagination offset |

**Request Example**:

```http
GET /api/v1/similarity/duplicates?threshold=0.9&entity_type=table&limit=20
Accept: application/json
```

**Response Schema**:

```python
class DuplicatePair(BaseModel):
    """A pair of potentially duplicate entities."""
    entity_a: EntityResponse
    entity_b: EntityResponse
    similarity_score: float
    components: Dict[str, float]
    reason: str = Field(
        description="Why these are flagged as duplicates"
    )


class DuplicatesResponse(BaseModel):
    """Response for duplicate detection query."""
    duplicate_pairs: List[DuplicatePair]
    total_pairs: int
    threshold: float
    scanned_entities: int
    took_ms: int
```

**Response Example** (200 OK):

```json
{
  "duplicate_pairs": [
    {
      "entity_a": {
        "canonical_id": "bigquery:project.dataset_a.users",
        "entity_type": "table",
        "name": "users",
        "source_system": "bigquery",
        "extracted_at": "2026-01-10T10:00:00Z",
        "properties": {}
      },
      "entity_b": {
        "canonical_id": "bigquery:project.dataset_b.users_copy",
        "entity_type": "table",
        "name": "users_copy",
        "source_system": "bigquery",
        "extracted_at": "2026-01-10T10:00:00Z",
        "properties": {}
      },
      "similarity_score": 0.98,
      "components": {
        "column_overlap": 1.0,
        "name_similarity": 0.85,
        "schema_structure": 1.0,
        "statistical": 0.95
      },
      "reason": "Identical schema structure with 100% column overlap. Names suggest copy relationship."
    }
  ],
  "total_pairs": 3,
  "threshold": 0.9,
  "scanned_entities": 250,
  "took_ms": 2340
}
```

### 3.5 Batch Comparison

**Endpoint**: `POST /api/v1/similarity/batch`

Compare multiple entity pairs in a single request.

**Request Schema**:

```python
class BatchCompareRequest(BaseModel):
    """Request for batch entity comparison."""
    pairs: List[Tuple[str, str]] = Field(
        description="List of entity ID pairs to compare",
        max_length=100
    )
    include_details: bool = Field(
        default=False,
        description="Include detailed comparison for each pair"
    )
```

**Request Example**:

```http
POST /api/v1/similarity/batch
Content-Type: application/json

{
  "pairs": [
    ["bigquery:project.ds1.users", "bigquery:project.ds2.users"],
    ["bigquery:project.ds1.orders", "dbt:project.stg_orders"],
    ["bigquery:project.ds1.products", "bigquery:project.ds1.items"]
  ],
  "include_details": true
}
```

**Response Schema**:

```python
class BatchCompareResponse(BaseModel):
    """Response for batch comparison."""
    results: List[CompareResponse]
    total_pairs: int
    successful: int
    failed: int
    errors: List[Dict[str, str]]
    took_ms: int
```

---

## 4. Data Model

### 4.1 SIMILAR_TO Relationship

The engine creates `SIMILAR_TO` relationships in the graph to persist discovered similarities.

**Relationship Properties**:

| Property | Type | Description |
|----------|------|-------------|
| `confidence` | float | Overall similarity score (0.0 to 1.0) |
| `column_overlap_score` | float | Jaccard similarity on columns |
| `name_similarity_score` | float | Name matching score |
| `structure_score` | float | Schema structure similarity |
| `statistical_score` | float | Statistical profile similarity |
| `discovery_strategy` | string | Algorithm that discovered this ("similarity_engine") |
| `matching_columns` | string[] | List of matching column names |
| `created_at` | datetime | When relationship was created |
| `updated_at` | datetime | Last update time |
| `validated_count` | int | Number of times confirmed |
| `is_active` | bool | Soft delete flag |

**Neo4j Schema**:

```cypher
// Create SIMILAR_TO relationship
MATCH (a:Entity {canonical_id: $entity_a})
MATCH (b:Entity {canonical_id: $entity_b})
CREATE (a)-[r:SIMILAR_TO {
  confidence: $confidence,
  column_overlap_score: $column_overlap,
  name_similarity_score: $name_sim,
  structure_score: $structure,
  statistical_score: $statistical,
  discovery_strategy: 'similarity_engine',
  matching_columns: $matching_columns,
  created_at: datetime(),
  updated_at: datetime(),
  validated_count: 1,
  is_active: true
}]->(b)
RETURN r
```

### 4.2 SimilarityScore Model

```python
@dataclass
class SimilarityScore:
    """
    Represents a similarity score between two entities.

    Attributes:
        entity_a_id: Canonical ID of first entity
        entity_b_id: Canonical ID of second entity
        overall_score: Combined similarity score (0.0 to 1.0)
        column_overlap: Jaccard similarity on columns
        name_similarity: Name matching score
        schema_structure: Schema structure similarity
        statistical: Statistical profile similarity
        matching_columns: List of columns that match
        calculated_at: When the score was calculated
    """
    entity_a_id: str
    entity_b_id: str
    overall_score: float
    column_overlap: float
    name_similarity: float
    schema_structure: float
    statistical: float
    matching_columns: List[str]
    calculated_at: datetime = field(default_factory=datetime.utcnow)

    def to_relationship_properties(self) -> Dict[str, Any]:
        """Convert to relationship properties for storage."""
        return {
            "confidence": self.overall_score,
            "column_overlap_score": self.column_overlap,
            "name_similarity_score": self.name_similarity,
            "structure_score": self.schema_structure,
            "statistical_score": self.statistical,
            "matching_columns": self.matching_columns,
        }
```

### 4.3 Caching Strategy

**Cache Layers**:

1. **Entity Data Cache**: Cache entity column/schema data to avoid repeated graph queries
2. **Similarity Score Cache**: Cache computed similarity scores for frequent pairs
3. **Similar Entities Cache**: Cache "find similar" results for popular entities

**Cache Implementation**:

```python
@dataclass
class CacheConfig:
    """Configuration for similarity caching."""

    # Entity data cache
    entity_cache_ttl_seconds: int = 3600  # 1 hour
    entity_cache_max_size: int = 10000

    # Similarity score cache
    score_cache_ttl_seconds: int = 86400  # 24 hours
    score_cache_max_size: int = 50000

    # Similar entities cache
    similar_cache_ttl_seconds: int = 3600  # 1 hour
    similar_cache_max_size: int = 5000

    # Cache key prefixes
    entity_prefix: str = "sim:entity:"
    score_prefix: str = "sim:score:"
    similar_prefix: str = "sim:similar:"


class SimilarityCache:
    """
    Cache for similarity computations.

    Uses LRU eviction with TTL expiration.
    Supports Redis backend for distributed deployments.
    """

    def __init__(self, config: CacheConfig = None, redis_client = None):
        self.config = config or CacheConfig()
        self.redis = redis_client

        # In-memory fallback caches
        self._entity_cache: OrderedDict = OrderedDict()
        self._score_cache: OrderedDict = OrderedDict()
        self._similar_cache: OrderedDict = OrderedDict()

    async def get_entity_data(self, entity_id: str) -> Optional[EntityData]:
        """Get cached entity data."""
        key = f"{self.config.entity_prefix}{entity_id}"
        return await self._get(key, self._entity_cache)

    async def set_entity_data(self, entity_id: str, data: EntityData) -> None:
        """Cache entity data."""
        key = f"{self.config.entity_prefix}{entity_id}"
        await self._set(
            key, data, self._entity_cache,
            self.config.entity_cache_ttl_seconds,
            self.config.entity_cache_max_size
        )

    async def get_similarity_score(
        self,
        entity_a_id: str,
        entity_b_id: str
    ) -> Optional[SimilarityScore]:
        """Get cached similarity score for a pair."""
        # Normalize key order for symmetric lookup
        key = self._score_key(entity_a_id, entity_b_id)
        return await self._get(key, self._score_cache)

    async def set_similarity_score(
        self,
        score: SimilarityScore
    ) -> None:
        """Cache similarity score."""
        key = self._score_key(score.entity_a_id, score.entity_b_id)
        await self._set(
            key, score, self._score_cache,
            self.config.score_cache_ttl_seconds,
            self.config.score_cache_max_size
        )

    def _score_key(self, id_a: str, id_b: str) -> str:
        """Generate normalized cache key for entity pair."""
        # Sort IDs to ensure same key regardless of order
        sorted_ids = sorted([id_a, id_b])
        return f"{self.config.score_prefix}{sorted_ids[0]}:{sorted_ids[1]}"

    async def invalidate_entity(self, entity_id: str) -> None:
        """Invalidate all caches related to an entity."""
        # Clear entity data cache
        entity_key = f"{self.config.entity_prefix}{entity_id}"
        await self._delete(entity_key)

        # Clear similar entities cache
        similar_key = f"{self.config.similar_prefix}{entity_id}"
        await self._delete(similar_key)

        # Note: Score cache entries containing this entity
        # will be handled by TTL expiration
```

**Cache Invalidation Triggers**:

1. Entity updated in graph
2. Entity deleted from graph
3. New columns added to entity
4. Manual cache clear request

---

## 5. Implementation

### 5.1 File Structure

```
knowledge_extraction/
├── similarity/                      # Similarity engine package
│   ├── __init__.py                  # Package exports
│   ├── engine.py                    # SimilarityEngine main class
│   ├── algorithms.py                # Similarity algorithms
│   ├── cache.py                     # Caching layer
│   ├── models.py                    # Data models
│   └── README.md                    # Package documentation
│
├── api/
│   ├── routers/
│   │   └── similarity.py            # Similarity API endpoints
│   ├── models/
│   │   └── similarity_models.py     # Request/response models
│   └── services/
│       └── similarity_service.py    # Business logic layer
│
└── tests/
    ├── unit/
    │   └── similarity/
    │       ├── test_algorithms.py   # Algorithm unit tests
    │       ├── test_cache.py        # Cache tests
    │       └── test_engine.py       # Engine tests
    └── integration/
        └── test_similarity_api.py   # API integration tests
```

### 5.2 Key Class Signatures

#### SimilarityEngine

```python
# knowledge_extraction/similarity/engine.py

from typing import List, Optional, Dict, Any, AsyncIterator
from dataclasses import dataclass

from .models import SimilarityScore, EntityData, SimilarityWeights
from .algorithms import (
    jaccard_column_overlap,
    name_similarity,
    schema_structure_similarity,
    statistical_similarity
)
from .cache import SimilarityCache
from ..storage.neo4j_adapter import Neo4jAdapter


class SimilarityEngine:
    """
    Main engine for computing entity similarity.

    Provides methods for:
    - Finding similar entities
    - Comparing entity pairs
    - Detecting potential duplicates
    - Managing similarity relationships in the graph

    Example:
        ```python
        engine = SimilarityEngine(storage=neo4j_adapter)

        # Find similar entities
        results = await engine.find_similar(
            entity_id="bigquery:project.dataset.table",
            min_score=0.7,
            limit=10
        )

        # Compare two entities
        score = await engine.compare(
            entity_a_id="bigquery:project.ds1.users",
            entity_b_id="bigquery:project.ds2.customers"
        )
        ```
    """

    def __init__(
        self,
        storage: Neo4jAdapter,
        cache: Optional[SimilarityCache] = None,
        weights: Optional[SimilarityWeights] = None
    ):
        """
        Initialize similarity engine.

        Args:
            storage: Neo4j adapter for graph access
            cache: Optional cache for performance
            weights: Custom weights for similarity components
        """
        self.storage = storage
        self.cache = cache or SimilarityCache()
        self.weights = weights or SimilarityWeights()

    async def find_similar(
        self,
        entity_id: str,
        min_score: float = 0.5,
        limit: int = 10,
        entity_types: Optional[List[str]] = None,
        source_systems: Optional[List[str]] = None,
        use_cached_relationships: bool = True
    ) -> List[SimilarityScore]:
        """
        Find entities similar to the given entity.

        Args:
            entity_id: Canonical ID of the source entity
            min_score: Minimum similarity score threshold
            limit: Maximum results to return
            entity_types: Filter by entity types
            source_systems: Filter by source systems
            use_cached_relationships: Check existing SIMILAR_TO relationships first

        Returns:
            List of SimilarityScore objects, sorted by score descending

        Raises:
            EntityNotFoundError: If entity_id doesn't exist
        """
        pass

    async def compare(
        self,
        entity_a_id: str,
        entity_b_id: str,
        include_details: bool = True
    ) -> SimilarityScore:
        """
        Compare two specific entities.

        Args:
            entity_a_id: Canonical ID of first entity
            entity_b_id: Canonical ID of second entity
            include_details: Include matching column details

        Returns:
            SimilarityScore with component breakdown

        Raises:
            EntityNotFoundError: If either entity doesn't exist
        """
        pass

    async def find_duplicates(
        self,
        threshold: float = 0.9,
        entity_types: Optional[List[str]] = None,
        dataset_filter: Optional[str] = None,
        limit: int = 50
    ) -> AsyncIterator[SimilarityScore]:
        """
        Find potential duplicate entity pairs.

        Uses blocking strategies to reduce comparisons.

        Args:
            threshold: Minimum similarity to consider duplicate
            entity_types: Filter by entity types
            dataset_filter: Filter by dataset (project.dataset)
            limit: Maximum pairs to return

        Yields:
            SimilarityScore for each duplicate pair found
        """
        pass

    async def create_similarity_relationship(
        self,
        score: SimilarityScore
    ) -> bool:
        """
        Create or update SIMILAR_TO relationship in graph.

        Args:
            score: Similarity score to persist

        Returns:
            True if relationship was created/updated
        """
        pass

    async def get_entity_data(self, entity_id: str) -> EntityData:
        """
        Get entity data needed for similarity comparison.

        Checks cache first, then queries graph.

        Args:
            entity_id: Canonical ID of entity

        Returns:
            EntityData with columns, schema, and statistics

        Raises:
            EntityNotFoundError: If entity doesn't exist
        """
        pass
```

#### Algorithms Module

```python
# knowledge_extraction/similarity/algorithms.py

from typing import Set, List, Dict, Optional
from dataclasses import dataclass


def jaccard_column_overlap(
    columns_a: Set[str],
    columns_b: Set[str],
    ignore_columns: Optional[Set[str]] = None,
    normalize: bool = True
) -> float:
    """
    Calculate Jaccard similarity on column names.

    Args:
        columns_a: Column names from entity A
        columns_b: Column names from entity B
        ignore_columns: Columns to exclude
        normalize: Apply column name normalization

    Returns:
        Jaccard similarity (0.0 to 1.0)
    """
    pass


def name_similarity(
    name_a: str,
    name_b: str,
    algorithm: str = "ensemble"
) -> float:
    """
    Calculate name similarity.

    Args:
        name_a: First entity name
        name_b: Second entity name
        algorithm: "levenshtein", "jaro_winkler", "token", or "ensemble"

    Returns:
        Similarity score (0.0 to 1.0)
    """
    pass


def levenshtein_similarity(name_a: str, name_b: str) -> float:
    """Calculate Levenshtein-based similarity."""
    pass


def jaro_winkler_similarity(
    name_a: str,
    name_b: str,
    prefix_weight: float = 0.1
) -> float:
    """Calculate Jaro-Winkler similarity."""
    pass


def token_similarity(name_a: str, name_b: str) -> float:
    """Calculate token-based similarity."""
    pass


def schema_structure_similarity(
    schema_a: List[ColumnSchema],
    schema_b: List[ColumnSchema]
) -> float:
    """
    Calculate schema structure similarity.

    Args:
        schema_a: Schema of entity A
        schema_b: Schema of entity B

    Returns:
        Structural similarity (0.0 to 1.0)
    """
    pass


def statistical_similarity(
    profile_a: StatisticalProfile,
    profile_b: StatisticalProfile
) -> float:
    """
    Calculate statistical profile similarity.

    Args:
        profile_a: Statistics for entity A
        profile_b: Statistics for entity B

    Returns:
        Statistical similarity (0.0 to 1.0)
    """
    pass


def composite_similarity(
    entity_a: EntityData,
    entity_b: EntityData,
    weights: Optional[SimilarityWeights] = None
) -> SimilarityScore:
    """
    Calculate composite similarity using all algorithms.

    Args:
        entity_a: Data for entity A
        entity_b: Data for entity B
        weights: Component weights

    Returns:
        SimilarityScore with overall and component scores
    """
    pass
```

#### Similarity Service

```python
# knowledge_extraction/api/services/similarity_service.py

from typing import List, Optional, Dict, Any

from ..models.similarity_models import (
    SimilarEntitiesResponse,
    CompareResponse,
    DuplicatesResponse,
    BatchCompareResponse
)
from ...similarity.engine import SimilarityEngine


class SimilarityService:
    """
    Service layer for similarity operations.

    Handles request validation, response formatting,
    and orchestration of similarity engine.
    """

    def __init__(self, engine: SimilarityEngine):
        """Initialize with similarity engine."""
        self.engine = engine

    async def find_similar(
        self,
        entity_id: str,
        limit: int = 10,
        min_score: float = 0.5,
        entity_types: Optional[List[str]] = None,
        source_systems: Optional[List[str]] = None,
        include_components: bool = False,
        algorithm: str = "composite"
    ) -> SimilarEntitiesResponse:
        """
        Find similar entities.

        Args:
            entity_id: Source entity canonical ID
            limit: Maximum results
            min_score: Minimum similarity threshold
            entity_types: Filter by entity types
            source_systems: Filter by source systems
            include_components: Include score breakdown
            algorithm: Similarity algorithm to use

        Returns:
            SimilarEntitiesResponse

        Raises:
            EntityNotFoundError: If entity doesn't exist
            ValidationError: If parameters are invalid
        """
        pass

    async def compare(
        self,
        entity_a_id: str,
        entity_b_id: str,
        include_details: bool = True,
        custom_weights: Optional[Dict[str, float]] = None
    ) -> CompareResponse:
        """
        Compare two entities.

        Args:
            entity_a_id: First entity ID
            entity_b_id: Second entity ID
            include_details: Include column comparison
            custom_weights: Custom component weights

        Returns:
            CompareResponse with detailed comparison
        """
        pass

    async def find_duplicates(
        self,
        threshold: float = 0.9,
        entity_types: Optional[List[str]] = None,
        source_systems: Optional[List[str]] = None,
        dataset: Optional[str] = None,
        limit: int = 50,
        offset: int = 0
    ) -> DuplicatesResponse:
        """
        Find potential duplicate pairs.

        Args:
            threshold: Minimum similarity for duplicates
            entity_types: Filter by entity types
            source_systems: Filter by source systems
            dataset: Filter by dataset
            limit: Maximum pairs to return
            offset: Pagination offset

        Returns:
            DuplicatesResponse with duplicate pairs
        """
        pass

    async def batch_compare(
        self,
        pairs: List[tuple],
        include_details: bool = False
    ) -> BatchCompareResponse:
        """
        Compare multiple entity pairs.

        Args:
            pairs: List of (entity_a_id, entity_b_id) tuples
            include_details: Include detailed comparison

        Returns:
            BatchCompareResponse with all comparisons
        """
        pass
```

#### Similarity Router

```python
# knowledge_extraction/api/routers/similarity.py

from typing import List, Optional
from urllib.parse import unquote
from fastapi import APIRouter, Depends, Query, Path, HTTPException

from ..models.similarity_models import (
    SimilarEntitiesResponse,
    CompareRequest,
    CompareResponse,
    DuplicatesResponse,
    BatchCompareRequest,
    BatchCompareResponse
)
from ..services.similarity_service import SimilarityService
from ..dependencies import get_similarity_service


router = APIRouter(
    prefix="/similarity",
    tags=["similarity"],
    responses={
        404: {"description": "Entity not found"},
        500: {"description": "Internal server error"}
    }
)


@router.get(
    "/entities/{entity_id}/similar",
    response_model=SimilarEntitiesResponse,
    summary="Find similar entities",
    description="""
    Find entities that are structurally similar to the given entity.

    Similarity is calculated using multiple algorithms:
    - Column overlap (Jaccard similarity)
    - Name similarity (fuzzy string matching)
    - Schema structure (type distributions, nullable patterns)
    - Statistical profile (row counts, sizes)

    Results are ordered by similarity score descending.
    """
)
async def find_similar_entities(
    entity_id: str = Path(
        ...,
        description="Canonical entity ID (URL-encoded)"
    ),
    limit: int = Query(
        default=10,
        ge=1,
        le=100,
        description="Maximum results to return"
    ),
    min_score: float = Query(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="Minimum similarity score"
    ),
    entity_type: Optional[List[str]] = Query(
        default=None,
        description="Filter by entity types"
    ),
    source_system: Optional[List[str]] = Query(
        default=None,
        description="Filter by source systems"
    ),
    include_components: bool = Query(
        default=False,
        description="Include component score breakdown"
    ),
    algorithm: str = Query(
        default="composite",
        regex="^(composite|column_overlap|name|structure)$",
        description="Similarity algorithm to use"
    ),
    service: SimilarityService = Depends(get_similarity_service)
) -> SimilarEntitiesResponse:
    """Find entities similar to the given entity."""
    decoded_id = unquote(entity_id)
    return await service.find_similar(
        entity_id=decoded_id,
        limit=limit,
        min_score=min_score,
        entity_types=entity_type,
        source_systems=source_system,
        include_components=include_components,
        algorithm=algorithm
    )


@router.post(
    "/compare",
    response_model=CompareResponse,
    summary="Compare two entities",
    description="""
    Compare two specific entities and get detailed similarity breakdown.

    Returns overall similarity score, component scores, and optional
    detailed column-level comparison.
    """
)
async def compare_entities(
    request: CompareRequest,
    service: SimilarityService = Depends(get_similarity_service)
) -> CompareResponse:
    """Compare two entities."""
    return await service.compare(
        entity_a_id=request.entity_a,
        entity_b_id=request.entity_b,
        include_details=request.include_details,
        custom_weights=request.weights
    )


@router.get(
    "/duplicates",
    response_model=DuplicatesResponse,
    summary="Find potential duplicates",
    description="""
    Find entity pairs that are likely duplicates based on high similarity.

    Uses a configurable threshold (default 0.9) to identify potential
    duplicate tables/models that may warrant investigation.
    """
)
async def find_duplicates(
    threshold: float = Query(
        default=0.9,
        ge=0.5,
        le=1.0,
        description="Minimum similarity to consider duplicate"
    ),
    entity_type: Optional[List[str]] = Query(
        default=None,
        description="Filter by entity types"
    ),
    source_system: Optional[List[str]] = Query(
        default=None,
        description="Filter by source systems"
    ),
    dataset: Optional[str] = Query(
        default=None,
        description="Filter by dataset (project.dataset)"
    ),
    limit: int = Query(
        default=50,
        ge=1,
        le=200,
        description="Maximum duplicate pairs to return"
    ),
    offset: int = Query(
        default=0,
        ge=0,
        description="Pagination offset"
    ),
    service: SimilarityService = Depends(get_similarity_service)
) -> DuplicatesResponse:
    """Find potential duplicate entities."""
    return await service.find_duplicates(
        threshold=threshold,
        entity_types=entity_type,
        source_systems=source_system,
        dataset=dataset,
        limit=limit,
        offset=offset
    )


@router.post(
    "/batch",
    response_model=BatchCompareResponse,
    summary="Batch compare entities",
    description="""
    Compare multiple entity pairs in a single request.

    Useful for comparing multiple candidates at once.
    Maximum 100 pairs per request.
    """
)
async def batch_compare(
    request: BatchCompareRequest,
    service: SimilarityService = Depends(get_similarity_service)
) -> BatchCompareResponse:
    """Batch compare multiple entity pairs."""
    return await service.batch_compare(
        pairs=request.pairs,
        include_details=request.include_details
    )
```

---

## 6. Neo4j Queries

### 6.1 Get Entity Data for Similarity

```cypher
// Get entity with columns and statistics for similarity comparison
MATCH (e:Entity {canonical_id: $entity_id})
OPTIONAL MATCH (e)-[:HAS_COLUMN]->(c:Entity)
WITH e,
     collect({
         name: c.name,
         data_type: c.properties.data_type,
         nullable: c.properties.nullable,
         position: c.properties.ordinal_position
     }) as columns
RETURN e.canonical_id as entity_id,
       e.name as name,
       e.entity_type as entity_type,
       e.source_system as source_system,
       e.properties.row_count as row_count,
       e.properties.size_bytes as size_bytes,
       columns
```

### 6.2 Find Candidate Entities for Similarity

```cypher
// Find candidate entities for similarity comparison
// Uses blocking by entity type and optionally by dataset
MATCH (source:Entity {canonical_id: $source_id})
MATCH (candidate:Entity)
WHERE candidate.canonical_id <> source.canonical_id
  AND candidate.entity_type IN $entity_types
  AND (
    $source_systems IS NULL
    OR candidate.source_system IN $source_systems
  )
  AND (
    $dataset IS NULL
    OR candidate.properties.dataset = $dataset
  )
// Exclude entities we already have SIMILAR_TO relationships with
AND NOT EXISTS((source)-[:SIMILAR_TO]-(candidate))
RETURN candidate.canonical_id as entity_id,
       candidate.name as name,
       candidate.entity_type as entity_type,
       candidate.source_system as source_system
LIMIT $limit
```

### 6.3 Get Existing Similar Entities

```cypher
// Get entities with existing SIMILAR_TO relationships
MATCH (e:Entity {canonical_id: $entity_id})
      -[r:SIMILAR_TO]-
      (similar:Entity)
WHERE r.is_active = true
  AND r.confidence >= $min_score
  AND ($entity_types IS NULL OR similar.entity_type IN $entity_types)
  AND ($source_systems IS NULL OR similar.source_system IN $source_systems)
RETURN similar.canonical_id as entity_id,
       similar.name as name,
       similar.entity_type as entity_type,
       similar.source_system as source_system,
       similar.extracted_at as extracted_at,
       similar.properties as properties,
       r.confidence as similarity_score,
       r.column_overlap_score as column_overlap,
       r.name_similarity_score as name_similarity,
       r.structure_score as structure_score,
       r.statistical_score as statistical_score,
       r.matching_columns as matching_columns
ORDER BY r.confidence DESC
LIMIT $limit
```

### 6.4 Create SIMILAR_TO Relationship

```cypher
// Create or update SIMILAR_TO relationship
MATCH (a:Entity {canonical_id: $entity_a})
MATCH (b:Entity {canonical_id: $entity_b})
MERGE (a)-[r:SIMILAR_TO]->(b)
ON CREATE SET
    r.confidence = $confidence,
    r.column_overlap_score = $column_overlap,
    r.name_similarity_score = $name_similarity,
    r.structure_score = $structure_score,
    r.statistical_score = $statistical_score,
    r.discovery_strategy = $strategy,
    r.matching_columns = $matching_columns,
    r.created_at = datetime(),
    r.updated_at = datetime(),
    r.validated_count = 1,
    r.is_active = true
ON MATCH SET
    r.confidence = CASE WHEN $confidence > r.confidence
                        THEN $confidence ELSE r.confidence END,
    r.column_overlap_score = $column_overlap,
    r.name_similarity_score = $name_similarity,
    r.structure_score = $structure_score,
    r.statistical_score = $statistical_score,
    r.matching_columns = $matching_columns,
    r.updated_at = datetime(),
    r.validated_count = r.validated_count + 1
RETURN r
```

### 6.5 Find Potential Duplicates

```cypher
// Find potential duplicate pairs within a dataset
// Uses blocking by dataset for performance
MATCH (a:Entity)
WHERE a.entity_type IN $entity_types
  AND ($dataset IS NULL OR
       a.properties.project + '.' + a.properties.dataset = $dataset)
MATCH (b:Entity)
WHERE b.entity_type IN $entity_types
  AND b.canonical_id > a.canonical_id  // Avoid duplicate pairs
  AND (
    // Same dataset blocking
    a.properties.project = b.properties.project
    AND a.properties.dataset = b.properties.dataset
  )
  AND NOT EXISTS((a)-[:SIMILAR_TO]-(b))
// Get columns for both entities
OPTIONAL MATCH (a)-[:HAS_COLUMN]->(ac:Entity)
WITH a, b, collect(DISTINCT ac.name) as a_columns
OPTIONAL MATCH (b)-[:HAS_COLUMN]->(bc:Entity)
WITH a, b, a_columns, collect(DISTINCT bc.name) as b_columns
// Quick column overlap check (at least 50% overlap)
WITH a, b, a_columns, b_columns,
     size([x IN a_columns WHERE x IN b_columns]) as common,
     size(a_columns) + size(b_columns) - size([x IN a_columns WHERE x IN b_columns]) as total
WHERE total > 0 AND toFloat(common) / toFloat(total) >= 0.5
RETURN a.canonical_id as entity_a_id,
       a.name as entity_a_name,
       b.canonical_id as entity_b_id,
       b.name as entity_b_name,
       a_columns,
       b_columns,
       common,
       total,
       toFloat(common) / toFloat(total) as quick_overlap
ORDER BY quick_overlap DESC
LIMIT $limit
```

### 6.6 Get Entity Columns

```cypher
// Get columns for an entity
MATCH (e:Entity {canonical_id: $entity_id})-[:HAS_COLUMN]->(c:Entity)
RETURN c.name as name,
       c.properties.data_type as data_type,
       c.properties.nullable as nullable,
       c.properties.ordinal_position as position,
       c.properties.is_primary_key as is_primary_key,
       c.properties.is_foreign_key as is_foreign_key,
       c.properties.description as description
ORDER BY c.properties.ordinal_position
```

---

## 7. UI Components

### 7.1 "Find Similar" Button

Located on entity detail pages, triggers similarity search.

**Placement**:
- Entity detail header (next to entity name)
- Entity context menu (right-click on entity in lineage view)
- Entity card actions

**States**:
- Default: "Find Similar"
- Loading: Spinner with "Searching..."
- Results: Badge with count "5 Similar"

```
+------------------------------------------+
|  users (table)                           |
|  bigquery:my-project.analytics.users     |
|                                          |
|  [View Lineage] [Find Similar] [Export]  |
+------------------------------------------+
```

### 7.2 Similar Entities Panel

Displays results when "Find Similar" is clicked.

```
+------------------------------------------------------------------+
|  Similar to: users                                    [X] Close   |
|  5 similar entities found (threshold: 0.5)                        |
+------------------------------------------------------------------+
|                                                                   |
|  +-------------------------------------------------------------+ |
|  | customers (table)                          Similarity: 85%  | |
|  | bigquery:my-project.raw.customers                           | |
|  | 5 matching columns: user_id, email, name, created_at, status| |
|  |                                                              | |
|  | [Compare Details] [View Entity]                              | |
|  +-------------------------------------------------------------+ |
|                                                                   |
|  +-------------------------------------------------------------+ |
|  | stg_users (dbt_model)                      Similarity: 78%  | |
|  | dbt:my-project.staging.stg_users                            | |
|  | 4 matching columns: user_id, email, name, status            | |
|  |                                                              | |
|  | [Compare Details] [View Entity]                              | |
|  +-------------------------------------------------------------+ |
|                                                                   |
|  +-------------------------------------------------------------+ |
|  | user_profiles (view)                       Similarity: 65%  | |
|  | bigquery:my-project.analytics.user_profiles                 | |
|  | 3 matching columns: user_id, email, name                    | |
|  |                                                              | |
|  | [Compare Details] [View Entity]                              | |
|  +-------------------------------------------------------------+ |
|                                                                   |
+------------------------------------------------------------------+
|  Filter: [All Types v] [All Sources v]  Threshold: [0.5____]    |
|                                                                   |
|  Showing 3 of 5 results                         [Load More...]   |
+------------------------------------------------------------------+
```

### 7.3 Comparison Panel

Detailed side-by-side comparison of two entities.

```
+------------------------------------------------------------------+
|  Entity Comparison                                    [X] Close   |
+------------------------------------------------------------------+
|                                                                   |
|  +---------------------------+   +-----------------------------+ |
|  | users                     |   | customers                   | |
|  | table                     |   | table                       | |
|  | bigquery                  |   | bigquery                    | |
|  +---------------------------+   +-----------------------------+ |
|                                                                   |
|  Overall Similarity: [=================] 85%                      |
|                                                                   |
|  Component Breakdown:                                             |
|  +-------------------------------------------------------------+ |
|  | Column Overlap    [====================] 90%                 | |
|  | Name Similarity   [============        ] 65%                 | |
|  | Schema Structure  [=================== ] 88%                 | |
|  | Statistical       [================    ] 80%                 | |
|  +-------------------------------------------------------------+ |
|                                                                   |
|  Column Comparison:                                               |
|  +-------------------------------------------------------------+ |
|  |  Common Columns (5):                                         | |
|  |    user_id (INTEGER)        customer_id (INTEGER)            | |
|  |    email (STRING)           email (STRING)                   | |
|  |    name (STRING)            name (STRING)                    | |
|  |    created_at (TIMESTAMP)   created_at (TIMESTAMP)           | |
|  |    status (STRING)          status (INTEGER) [!]             | |
|  +-------------------------------------------------------------+ |
|  |  Only in users (2):                                          | |
|  |    last_login (TIMESTAMP)                                    | |
|  |    preferences (JSON)                                        | |
|  +-------------------------------------------------------------+ |
|  |  Only in customers (2):                                      | |
|  |    customer_segment (STRING)                                 | |
|  |    acquisition_date (DATE)                                   | |
|  +-------------------------------------------------------------+ |
|                                                                   |
|  [!] Type mismatch detected: status (STRING vs INTEGER)          |
|                                                                   |
|  Recommendation: HIGH_SIMILARITY                                  |
|  These entities share 5 common columns (90% overlap).            |
|  Consider whether they represent the same data or could be       |
|  consolidated.                                                    |
|                                                                   |
+------------------------------------------------------------------+
|                                     [View users] [View customers] |
+------------------------------------------------------------------+
```

### 7.4 Duplicate Detection Dashboard

Overview of potential duplicates across the knowledge graph.

```
+------------------------------------------------------------------+
|  Potential Duplicates Dashboard                                   |
+------------------------------------------------------------------+
|                                                                   |
|  Summary:                                                         |
|  +------------------+  +------------------+  +------------------+ |
|  |    12            |  |    8             |  |    4             | |
|  | High Confidence  |  | Medium Confidence|  | Under Review     | |
|  | (>=90%)          |  | (80-90%)         |  |                  | |
|  +------------------+  +------------------+  +------------------+ |
|                                                                   |
|  Filter: [All Datasets v] [All Types v] Threshold: [0.9____]     |
|                                                                   |
|  Duplicate Pairs:                                                 |
|  +-------------------------------------------------------------+ |
|  | [!] users / users_copy                         98% Similar  | |
|  |     bigquery:project.ds_a    bigquery:project.ds_b          | |
|  |     Identical schema, names suggest copy                     | |
|  |     [Compare] [Dismiss] [Mark Reviewed]                      | |
|  +-------------------------------------------------------------+ |
|  | [!] orders / order_history                     92% Similar  | |
|  |     bigquery:project.raw     bigquery:project.staging       | |
|  |     Structural match with naming pattern difference          | |
|  |     [Compare] [Dismiss] [Mark Reviewed]                      | |
|  +-------------------------------------------------------------+ |
|  | [?] products / product_catalog                 85% Similar  | |
|  |     dbt:project.marts        bigquery:project.raw           | |
|  |     Cross-source similarity, may be derived                  | |
|  |     [Compare] [Dismiss] [Mark Reviewed]                      | |
|  +-------------------------------------------------------------+ |
|                                                                   |
|  Showing 3 of 12 pairs                          [Load More...]   |
+------------------------------------------------------------------+
```

---

## 8. Testing Strategy

### 8.1 Unit Tests

#### Algorithm Tests

```python
# tests/unit/similarity/test_algorithms.py

import pytest
from knowledge_extraction.similarity.algorithms import (
    jaccard_column_overlap,
    levenshtein_similarity,
    jaro_winkler_similarity,
    token_similarity,
    name_similarity,
    schema_structure_similarity,
    statistical_similarity,
    composite_similarity
)


class TestJaccardColumnOverlap:
    """Tests for Jaccard column overlap algorithm."""

    def test_identical_columns_returns_1(self):
        """Identical column sets should return 1.0."""
        cols = {"user_id", "email", "name"}
        assert jaccard_column_overlap(cols, cols) == 1.0

    def test_no_overlap_returns_0(self):
        """No common columns should return 0.0."""
        cols_a = {"user_id", "email"}
        cols_b = {"product_id", "price"}
        assert jaccard_column_overlap(cols_a, cols_b) == 0.0

    def test_partial_overlap(self):
        """Partial overlap calculates correctly."""
        cols_a = {"user_id", "email", "name"}  # 3 columns
        cols_b = {"user_id", "email", "age"}   # 3 columns, 2 common
        # Jaccard = 2 / 4 = 0.5
        assert jaccard_column_overlap(cols_a, cols_b) == 0.5

    def test_ignores_metadata_columns(self):
        """Metadata columns should be ignored."""
        cols_a = {"user_id", "email", "created_at", "_metadata"}
        cols_b = {"user_id", "email", "updated_at", "_loaded_at"}
        # After ignoring: {user_id, email} vs {user_id, email} = 1.0
        result = jaccard_column_overlap(
            cols_a, cols_b,
            ignore_columns={"created_at", "updated_at", "_metadata", "_loaded_at"}
        )
        assert result == 1.0

    def test_empty_sets_returns_0(self):
        """Empty column sets should return 0.0."""
        assert jaccard_column_overlap(set(), set()) == 0.0
        assert jaccard_column_overlap({"a"}, set()) == 0.0


class TestNameSimilarity:
    """Tests for name similarity algorithms."""

    def test_identical_names_returns_1(self):
        """Identical names should return 1.0."""
        assert levenshtein_similarity("users", "users") == 1.0
        assert jaro_winkler_similarity("users", "users") == 1.0
        assert token_similarity("users", "users") == 1.0

    def test_levenshtein_single_edit(self):
        """Single character difference."""
        # "users" -> "user" = 1 edit, max_len = 5
        result = levenshtein_similarity("users", "user")
        assert 0.79 < result < 0.81  # ~0.8

    def test_jaro_winkler_common_prefix(self):
        """Common prefix should boost score."""
        # Same prefix "stg_" should give bonus
        with_prefix = jaro_winkler_similarity("stg_users", "stg_customers")
        without_prefix = jaro_winkler_similarity("users", "customers")
        assert with_prefix > without_prefix

    def test_token_similarity_reordering(self):
        """Token reordering should not affect score."""
        result = token_similarity("user_order_details", "order_user_details")
        assert result == 1.0

    def test_ensemble_combines_algorithms(self):
        """Ensemble should combine multiple algorithms."""
        result = name_similarity("users", "user", algorithm="ensemble")
        assert 0.7 < result < 1.0


class TestSchemaStructureSimilarity:
    """Tests for schema structure similarity."""

    def test_identical_schemas(self):
        """Identical schemas should return 1.0."""
        schema = [
            ColumnSchema("id", "INTEGER", False, 0, True),
            ColumnSchema("name", "STRING", True, 1),
        ]
        assert schema_structure_similarity(schema, schema) == 1.0

    def test_same_types_different_names(self):
        """Same types but different names should have high similarity."""
        schema_a = [
            ColumnSchema("id", "INTEGER", False, 0, True),
            ColumnSchema("name", "STRING", True, 1),
        ]
        schema_b = [
            ColumnSchema("user_id", "INTEGER", False, 0, True),
            ColumnSchema("full_name", "STRING", True, 1),
        ]
        result = schema_structure_similarity(schema_a, schema_b)
        assert result > 0.9

    def test_different_types(self):
        """Different type distributions lower similarity."""
        schema_a = [
            ColumnSchema("id", "INTEGER", False, 0),
            ColumnSchema("name", "STRING", True, 1),
        ]
        schema_b = [
            ColumnSchema("id", "STRING", False, 0),
            ColumnSchema("count", "FLOAT", True, 1),
        ]
        result = schema_structure_similarity(schema_a, schema_b)
        assert result < 0.5


class TestStatisticalSimilarity:
    """Tests for statistical similarity."""

    def test_similar_row_counts(self):
        """Similar row counts should have high similarity."""
        profile_a = StatisticalProfile(row_count=1_000_000)
        profile_b = StatisticalProfile(row_count=1_200_000)
        result = statistical_similarity(profile_a, profile_b)
        assert result > 0.8

    def test_different_magnitudes(self):
        """Different order of magnitude should lower similarity."""
        profile_a = StatisticalProfile(row_count=100)
        profile_b = StatisticalProfile(row_count=1_000_000)
        result = statistical_similarity(profile_a, profile_b)
        assert result < 0.5

    def test_missing_stats_returns_neutral(self):
        """Missing statistics should return neutral score."""
        profile_a = StatisticalProfile()
        profile_b = StatisticalProfile()
        result = statistical_similarity(profile_a, profile_b)
        assert result == 0.5
```

### 8.2 Integration Tests

```python
# tests/integration/test_similarity_api.py

import pytest
from httpx import AsyncClient
from fastapi import status


@pytest.fixture
async def test_entities(neo4j_test_session):
    """Create test entities for similarity testing."""
    # Create similar tables
    await neo4j_test_session.run("""
        CREATE (u:Entity {
            canonical_id: 'bigquery:project.ds.users',
            name: 'users',
            entity_type: 'table',
            source_system: 'bigquery',
            extracted_at: datetime()
        })
        CREATE (c:Entity {
            canonical_id: 'bigquery:project.ds.customers',
            name: 'customers',
            entity_type: 'table',
            source_system: 'bigquery',
            extracted_at: datetime()
        })
        // Create columns for users
        CREATE (u)-[:HAS_COLUMN]->(:Entity {
            canonical_id: 'bigquery:project.ds.users.user_id',
            name: 'user_id',
            entity_type: 'column',
            properties: {data_type: 'INTEGER'}
        })
        CREATE (u)-[:HAS_COLUMN]->(:Entity {
            canonical_id: 'bigquery:project.ds.users.email',
            name: 'email',
            entity_type: 'column',
            properties: {data_type: 'STRING'}
        })
        // Create columns for customers (similar)
        CREATE (c)-[:HAS_COLUMN]->(:Entity {
            canonical_id: 'bigquery:project.ds.customers.customer_id',
            name: 'customer_id',
            entity_type: 'column',
            properties: {data_type: 'INTEGER'}
        })
        CREATE (c)-[:HAS_COLUMN]->(:Entity {
            canonical_id: 'bigquery:project.ds.customers.email',
            name: 'email',
            entity_type: 'column',
            properties: {data_type: 'STRING'}
        })
    """)
    yield
    # Cleanup
    await neo4j_test_session.run("MATCH (n) DETACH DELETE n")


class TestFindSimilarEndpoint:
    """Integration tests for find similar endpoint."""

    async def test_find_similar_returns_results(
        self, client: AsyncClient, test_entities
    ):
        """Should return similar entities."""
        response = await client.get(
            "/api/v1/similarity/entities/bigquery%3Aproject.ds.users/similar",
            params={"min_score": 0.3}
        )

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["source_entity_id"] == "bigquery:project.ds.users"
        assert len(data["similar_entities"]) > 0

    async def test_find_similar_respects_threshold(
        self, client: AsyncClient, test_entities
    ):
        """Should filter by minimum score."""
        response = await client.get(
            "/api/v1/similarity/entities/bigquery%3Aproject.ds.users/similar",
            params={"min_score": 0.99}
        )

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        # High threshold should filter out results
        assert len(data["similar_entities"]) == 0

    async def test_find_similar_entity_not_found(
        self, client: AsyncClient, test_entities
    ):
        """Should return 404 for non-existent entity."""
        response = await client.get(
            "/api/v1/similarity/entities/bigquery%3Aproject.ds.nonexistent/similar"
        )

        assert response.status_code == status.HTTP_404_NOT_FOUND


class TestCompareEndpoint:
    """Integration tests for compare endpoint."""

    async def test_compare_two_entities(
        self, client: AsyncClient, test_entities
    ):
        """Should compare two entities."""
        response = await client.post(
            "/api/v1/similarity/compare",
            json={
                "entity_a": "bigquery:project.ds.users",
                "entity_b": "bigquery:project.ds.customers"
            }
        )

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert "similarity_score" in data
        assert "components" in data
        assert 0 <= data["similarity_score"] <= 1

    async def test_compare_with_details(
        self, client: AsyncClient, test_entities
    ):
        """Should include column comparison when requested."""
        response = await client.post(
            "/api/v1/similarity/compare",
            json={
                "entity_a": "bigquery:project.ds.users",
                "entity_b": "bigquery:project.ds.customers",
                "include_details": True
            }
        )

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert "column_comparison" in data
        assert "common_columns" in data["column_comparison"]


class TestDuplicatesEndpoint:
    """Integration tests for duplicates endpoint."""

    async def test_find_duplicates(
        self, client: AsyncClient, test_entities
    ):
        """Should find potential duplicates."""
        response = await client.get(
            "/api/v1/similarity/duplicates",
            params={"threshold": 0.3}
        )

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert "duplicate_pairs" in data
        assert "total_pairs" in data
```

### 8.3 Performance Tests

```python
# tests/performance/test_similarity_performance.py

import pytest
import time
from knowledge_extraction.similarity.engine import SimilarityEngine


class TestSimilarityPerformance:
    """Performance tests for similarity engine."""

    @pytest.mark.performance
    async def test_find_similar_under_1_second(
        self, engine: SimilarityEngine, large_entity_set
    ):
        """Find similar should complete under 1 second for 1000 entities."""
        start = time.time()

        results = await engine.find_similar(
            entity_id=large_entity_set[0],
            min_score=0.5,
            limit=10
        )

        elapsed = time.time() - start
        assert elapsed < 1.0, f"find_similar took {elapsed:.2f}s, expected < 1s"

    @pytest.mark.performance
    async def test_duplicate_detection_under_30_seconds(
        self, engine: SimilarityEngine, large_entity_set
    ):
        """Duplicate detection should complete under 30 seconds for 1000 entities."""
        start = time.time()

        results = []
        async for duplicate in engine.find_duplicates(
            threshold=0.9,
            limit=100
        ):
            results.append(duplicate)

        elapsed = time.time() - start
        assert elapsed < 30.0, f"find_duplicates took {elapsed:.2f}s, expected < 30s"

    @pytest.mark.performance
    async def test_batch_compare_100_pairs_under_5_seconds(
        self, engine: SimilarityEngine, entity_pairs_100
    ):
        """Batch compare should handle 100 pairs under 5 seconds."""
        start = time.time()

        results = await engine.batch_compare(
            pairs=entity_pairs_100,
            include_details=False
        )

        elapsed = time.time() - start
        assert elapsed < 5.0, f"batch_compare took {elapsed:.2f}s, expected < 5s"
```

---

## 9. Implementation Plan

### Phase 14.1: Core Infrastructure (12 hours)

| Task | Hours | Deliverable |
|------|-------|-------------|
| Create similarity package structure | 1 | `knowledge_extraction/similarity/` |
| Implement models (SimilarityScore, EntityData, etc.) | 2 | `similarity/models.py` |
| Implement Jaccard column overlap | 2 | `similarity/algorithms.py` |
| Implement name similarity algorithms | 2 | `similarity/algorithms.py` |
| Implement schema structure similarity | 2 | `similarity/algorithms.py` |
| Implement statistical similarity | 2 | `similarity/algorithms.py` |
| Unit tests for algorithms | 1 | `tests/unit/similarity/test_algorithms.py` |

### Phase 14.2: Similarity Engine (10 hours)

| Task | Hours | Deliverable |
|------|-------|-------------|
| Implement SimilarityEngine class | 4 | `similarity/engine.py` |
| Implement composite similarity calculation | 2 | `similarity/engine.py` |
| Implement caching layer | 2 | `similarity/cache.py` |
| Unit tests for engine | 2 | `tests/unit/similarity/test_engine.py` |

### Phase 14.3: API Layer (8 hours)

| Task | Hours | Deliverable |
|------|-------|-------------|
| Create request/response models | 2 | `api/models/similarity_models.py` |
| Implement SimilarityService | 2 | `api/services/similarity_service.py` |
| Implement similarity router | 2 | `api/routers/similarity.py` |
| Add router to main app | 0.5 | `api/main.py` |
| Integration tests | 1.5 | `tests/integration/test_similarity_api.py` |

### Phase 14.4: Neo4j Integration (6 hours)

| Task | Hours | Deliverable |
|------|-------|-------------|
| Implement Neo4j queries for entity data | 2 | `similarity/engine.py` |
| Implement SIMILAR_TO relationship creation | 2 | `similarity/engine.py` |
| Implement duplicate detection query | 2 | `similarity/engine.py` |

### Phase 14.5: Documentation & Finalization (4 hours)

| Task | Hours | Deliverable |
|------|-------|-------------|
| Package README | 1 | `similarity/README.md` |
| API documentation | 1 | OpenAPI updates |
| Update IMPLEMENTATION_PLAN.md | 0.5 | Phase 14 documented |
| Performance testing | 1 | Performance test results |
| Git commit and cleanup | 0.5 | Clean commit |

### Total Estimate

| Phase | Hours |
|-------|-------|
| 14.1 Core Infrastructure | 12 |
| 14.2 Similarity Engine | 10 |
| 14.3 API Layer | 8 |
| 14.4 Neo4j Integration | 6 |
| 14.5 Documentation | 4 |
| **Total** | **40 hours** |

---

## 10. Success Criteria

### 10.1 Functional Criteria

- [ ] All similarity algorithms implemented and tested
- [ ] `GET /entities/{id}/similar` returns similar entities
- [ ] `POST /similarity/compare` compares two entities with breakdown
- [ ] `GET /similarity/duplicates` finds potential duplicates
- [ ] `POST /similarity/batch` handles batch comparisons
- [ ] SIMILAR_TO relationships created in Neo4j
- [ ] Caching reduces repeated computation

### 10.2 Performance Criteria

| Operation | Target | Condition |
|-----------|--------|-----------|
| Find similar (1000 entities) | <1s | With caching |
| Compare two entities | <200ms | Single comparison |
| Duplicate detection (1000 entities) | <30s | With blocking |
| Batch compare (100 pairs) | <5s | No caching |

### 10.3 Quality Criteria

- [ ] >80% code coverage for similarity package
- [ ] All unit tests passing (50+ tests)
- [ ] All integration tests passing (15+ tests)
- [ ] OpenAPI documentation complete
- [ ] Package README with examples

### 10.4 Accuracy Criteria

| Metric | Target |
|--------|--------|
| Column overlap accuracy | 100% (deterministic) |
| Name similarity precision | >90% (human-validated sample) |
| Duplicate detection precision | >85% (at 0.9 threshold) |
| False positive rate | <15% |

---

## Appendix A: Dependencies

**Python Packages**:
```
rapidfuzz>=3.0.0      # Fast fuzzy string matching
python-Levenshtein>=0.20.0  # Levenshtein distance (optional, for speed)
```

**Internal Dependencies**:
- `knowledge_extraction.storage.neo4j_adapter` - Graph database access
- `knowledge_extraction.api` - FastAPI application
- `knowledge_extraction.core.models` - Entity types

---

## Appendix B: Configuration

```yaml
# config/similarity.yaml
similarity:
  # Component weights (must sum to 1.0)
  weights:
    column_overlap: 0.40
    name_similarity: 0.20
    schema_structure: 0.25
    statistical: 0.15

  # Thresholds
  default_min_score: 0.5
  duplicate_threshold: 0.9

  # Performance
  max_candidates: 1000
  cache_ttl_seconds: 3600

  # Column filtering
  ignore_columns:
    - _metadata
    - _ingested_at
    - created_at
    - updated_at
    - etl_timestamp
```

---

## Appendix C: Error Codes

| Code | Description |
|------|-------------|
| `ENTITY_NOT_FOUND` | Specified entity does not exist |
| `INVALID_THRESHOLD` | Score threshold out of valid range |
| `INVALID_ALGORITHM` | Unknown similarity algorithm |
| `COMPARISON_FAILED` | Error during similarity calculation |
| `CACHE_ERROR` | Cache operation failed (non-fatal) |
| `NEO4J_ERROR` | Database query failed |

---

**Document History**

| Version | Date | Author | Changes |
|---------|------|--------|---------|
| 1.0 | 2026-01-10 | Knowledge Extraction Team | Initial TDD |
