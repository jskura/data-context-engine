# Phase 12: Entity Resolution Engine - Technical Design Document

**Component**: Entity Resolution Engine
**Author**: Knowledge Extraction Team
**Date**: 2025-12-16
**Status**: Planning
**Version**: 1.0

---

## 1. Executive Summary

### 1.1 What is Entity Resolution?

Entity Resolution (ER) is the process of identifying and merging records that refer to the same real-world entity across different data sources. In our knowledge graph context, this means:

- **Same table extracted from multiple sources**: BigQuery metadata + dbt model + Dataplex catalog entry
- **Same concept with different names**: `users` table vs `customers` table vs `dim_customer` model
- **Same entity with slight variations**: `project.dataset.table` vs `PROJECT.DATASET.TABLE`

### 1.2 Why This Phase?

Currently, our extractors create separate entities for the same real-world asset:

```
BigQuery Extractor → bigquery:project.analytics.users (TABLE)
dbt Extractor      → dbt:analytics.stg_users (DBT_MODEL)
Dataplex Catalog   → dataplex:entry/analytics/users (CATALOG_ENTRY)
Dataplex Glossary  → glossary:term/customer (GLOSSARY_TERM)
```

These all refer to or relate to the **same underlying data asset**, but currently exist as separate, unlinked nodes in the graph.

**Entity Resolution will:**
1. Identify entities that represent the same real-world asset
2. Create `SAME_AS` relationships between equivalent entities
3. Enable unified queries across all representations
4. Improve lineage accuracy by connecting transformation layers

### 1.3 Value Proposition

| Benefit | Description |
|---------|-------------|
| **Unified View** | Query "all about users table" returns BigQuery metadata + dbt docs + business glossary terms |
| **Complete Lineage** | Trace from glossary term → dbt model → BigQuery table → downstream consumers |
| **Reduced Duplication** | Avoid showing same entity multiple times in search results |
| **Cross-Source Queries** | "Find all tables that implement the Customer concept" |
| **Quality Improvement** | Combine metadata from multiple sources for richer entity profiles |

---

## 2. Problem Analysis

### 2.1 Current State: Disconnected Entities

```
┌─────────────────────────────────────────────────────────────────┐
│                    Current Graph State                          │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  BigQuery Layer          dbt Layer           Dataplex Layer    │
│  ┌─────────────┐       ┌─────────────┐     ┌─────────────┐    │
│  │   TABLE:    │       │ DBT_MODEL:  │     │CATALOG_ENTRY│    │
│  │   users     │       │ stg_users   │     │   users     │    │
│  └─────────────┘       └─────────────┘     └─────────────┘    │
│         │                    │                    │           │
│         │    (NO CONNECTION) │    (NO CONNECTION) │           │
│         ▼                    ▼                    ▼           │
│  ┌─────────────┐       ┌─────────────┐     ┌─────────────┐    │
│  │  COLUMN:    │       │ DBT_TEST:   │     │   ASPECT:   │    │
│  │  user_id    │       │ not_null    │     │  business   │    │
│  └─────────────┘       └─────────────┘     └─────────────┘    │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

### 2.2 Target State: Connected Entities

```
┌─────────────────────────────────────────────────────────────────┐
│                    Target Graph State                           │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  BigQuery Layer          dbt Layer           Dataplex Layer    │
│  ┌─────────────┐       ┌─────────────┐     ┌─────────────┐    │
│  │   TABLE:    │◄─────►│ DBT_MODEL:  │◄───►│CATALOG_ENTRY│    │
│  │   users     │SAME_AS│ stg_users   │SAME │   users     │    │
│  └─────────────┘       └─────────────┘  AS └─────────────┘    │
│         │                    │                    │           │
│         │  HAS_COLUMN        │ SOURCES_FROM       │ HAS_ASPECT│
│         ▼                    ▼                    ▼           │
│  ┌─────────────┐       ┌─────────────┐     ┌─────────────┐    │
│  │  COLUMN:    │       │ DBT_SOURCE: │     │   ASPECT:   │    │
│  │  user_id    │       │ raw.users   │     │  business   │    │
│  └─────────────┘       └─────────────┘     └─────────────┘    │
│                                                                 │
│         ▲                                                       │
│         │ DEFINES                                               │
│  ┌──────┴──────┐                                               │
│  │GLOSSARY_TERM│                                               │
│  │  customer   │                                               │
│  └─────────────┘                                               │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

### 2.3 Entity Resolution Challenges

| Challenge | Description | Mitigation |
|-----------|-------------|------------|
| **Naming Variations** | `users` vs `stg_users` vs `dim_user` | Similarity matching, pattern rules |
| **Case Sensitivity** | `PROJECT.DATASET` vs `project.dataset` | Normalize before comparison |
| **Structural Differences** | Table has columns, Model has refs | Match on common attributes |
| **False Positives** | Different entities with similar names | Confidence scoring, human review |
| **Scale** | O(n²) pairwise comparisons | Blocking strategies, LSH |
| **Cross-Source IDs** | Different ID formats per extractor | Canonical ID registry |

---

## 3. Architecture Design

### 3.1 Entity Resolution Pipeline

```
┌─────────────────────────────────────────────────────────────────┐
│                 Entity Resolution Pipeline                       │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  1. BLOCKING                2. MATCHING               3. MERGING│
│  ┌────────────┐            ┌────────────┐           ┌──────────┐│
│  │ Reduce     │            │ Compare    │           │ Create   ││
│  │ Candidate  │ ──────────►│ Pairs &    │ ─────────►│ SAME_AS  ││
│  │ Pairs      │            │ Score      │           │ Links    ││
│  └────────────┘            └────────────┘           └──────────┘│
│                                                                  │
│  Strategies:               Matchers:                Actions:     │
│  • Same project           • Exact ID match          • Create rel │
│  • Same dataset           • Name similarity         • Set conf   │
│  • Same name prefix       • Column overlap          • Log audit  │
│  • LSH fingerprint        • Description match       • Review Q   │
│                           • Structural match                     │
└─────────────────────────────────────────────────────────────────┘
```

### 3.2 Component Architecture

```
knowledge_extraction/
└── resolution/                      # NEW: Phase 12
    ├── __init__.py
    ├── engine.py                    # Main EntityResolutionEngine
    ├── config.py                    # Resolution configuration
    │
    ├── blocking/                    # Blocking strategies
    │   ├── __init__.py
    │   ├── base.py                  # BlockingStrategy interface
    │   ├── project_blocking.py      # Block by GCP project
    │   ├── dataset_blocking.py      # Block by dataset/schema
    │   ├── name_blocking.py         # Block by name prefix
    │   └── lsh_blocking.py          # Locality-Sensitive Hashing
    │
    ├── matching/                    # Matching strategies
    │   ├── __init__.py
    │   ├── base.py                  # Matcher interface
    │   ├── exact_id_matcher.py      # Canonical ID matching
    │   ├── name_similarity.py       # String similarity (Jaro-Winkler, etc.)
    │   ├── column_overlap.py        # Column name overlap
    │   ├── structural_matcher.py    # Schema structure comparison
    │   └── composite_matcher.py     # Combine multiple matchers
    │
    ├── merging/                     # Merge strategies
    │   ├── __init__.py
    │   ├── base.py                  # MergeStrategy interface
    │   ├── same_as_linker.py        # Create SAME_AS relationships
    │   └── property_merger.py       # Merge entity properties
    │
    └── rules/                       # Predefined resolution rules
        ├── __init__.py
        ├── bigquery_dbt.py          # BigQuery ↔ dbt rules
        ├── bigquery_dataplex.py     # BigQuery ↔ Dataplex rules
        ├── dbt_dataform.py          # dbt ↔ Dataform rules
        └── glossary_rules.py        # Glossary term linking rules
```

### 3.3 Core Interfaces

```python
# resolution/blocking/base.py
from abc import ABC, abstractmethod
from typing import List, Tuple, Iterator
from knowledge_extraction.core.models import ExtractedEntity

class BlockingStrategy(ABC):
    """
    Base class for blocking strategies.

    Blocking reduces the number of pairwise comparisons by grouping
    entities into blocks that are likely to match.
    """

    @abstractmethod
    def get_block_key(self, entity: ExtractedEntity) -> str:
        """
        Generate a blocking key for an entity.

        Entities with the same blocking key will be compared.
        """
        pass

    def generate_candidate_pairs(
        self,
        entities: List[ExtractedEntity]
    ) -> Iterator[Tuple[ExtractedEntity, ExtractedEntity]]:
        """Generate candidate pairs for matching."""
        # Group by block key
        blocks: Dict[str, List[ExtractedEntity]] = {}
        for entity in entities:
            key = self.get_block_key(entity)
            if key not in blocks:
                blocks[key] = []
            blocks[key].append(entity)

        # Generate pairs within blocks
        for block_entities in blocks.values():
            for i, e1 in enumerate(block_entities):
                for e2 in block_entities[i+1:]:
                    yield (e1, e2)


# resolution/matching/base.py
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional

@dataclass
class MatchResult:
    """Result of a matching comparison."""
    entity1_id: str
    entity2_id: str
    is_match: bool
    confidence: float  # 0.0 to 1.0
    match_type: str    # e.g., "exact_id", "name_similarity", "column_overlap"
    evidence: dict     # Supporting evidence for the match

class Matcher(ABC):
    """
    Base class for entity matchers.

    Matchers compare two entities and determine if they represent
    the same real-world asset.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Unique name for this matcher."""
        pass

    @abstractmethod
    def match(
        self,
        entity1: ExtractedEntity,
        entity2: ExtractedEntity
    ) -> MatchResult:
        """
        Compare two entities and return a match result.
        """
        pass

    @abstractmethod
    def applies_to(
        self,
        entity1: ExtractedEntity,
        entity2: ExtractedEntity
    ) -> bool:
        """
        Check if this matcher applies to the given entity pair.

        For example, an "exact_id" matcher only applies to entities
        from the same source system.
        """
        pass


# resolution/engine.py
from typing import List, Optional
from dataclasses import dataclass
from knowledge_extraction.core.models import ExtractedEntity, ExtractedRelationship
from knowledge_extraction.storage import GraphStorageAdapter

@dataclass
class ResolutionResult:
    """Result of entity resolution."""
    matches_found: int
    relationships_created: int
    entities_processed: int
    high_confidence_matches: int    # confidence >= 0.9
    medium_confidence_matches: int  # 0.7 <= confidence < 0.9
    low_confidence_matches: int     # confidence < 0.7
    review_queue: List[MatchResult] # Matches needing human review
    errors: List[str]

class EntityResolutionEngine:
    """
    Main engine for entity resolution.

    Orchestrates blocking, matching, and merging to resolve
    entities across different sources.
    """

    def __init__(
        self,
        storage: GraphStorageAdapter,
        config: ResolutionConfig
    ):
        self.storage = storage
        self.config = config
        self.blocking_strategies: List[BlockingStrategy] = []
        self.matchers: List[Matcher] = []

    def add_blocking_strategy(self, strategy: BlockingStrategy) -> None:
        """Add a blocking strategy."""
        self.blocking_strategies.append(strategy)

    def add_matcher(self, matcher: Matcher) -> None:
        """Add a matcher."""
        self.matchers.append(matcher)

    def resolve(
        self,
        entity_types: Optional[List[str]] = None,
        source_systems: Optional[List[str]] = None
    ) -> ResolutionResult:
        """
        Run entity resolution on the graph.

        Args:
            entity_types: Limit to these entity types (e.g., ["table", "dbt_model"])
            source_systems: Limit to these source systems (e.g., ["bigquery", "dbt"])

        Returns:
            ResolutionResult with statistics and any matches needing review
        """
        pass

    def resolve_incremental(
        self,
        new_entities: List[ExtractedEntity]
    ) -> ResolutionResult:
        """
        Resolve newly extracted entities against existing graph.

        More efficient than full resolution for incremental updates.
        """
        pass
```

---

## 4. Matching Strategies

### 4.1 Exact ID Match

**When**: Same canonical ID format (normalized)

```python
# matching/exact_id_matcher.py
class ExactIdMatcher(Matcher):
    """Match entities with equivalent canonical IDs."""

    def match(self, e1: ExtractedEntity, e2: ExtractedEntity) -> MatchResult:
        # Normalize IDs
        id1 = self._normalize_id(e1.id)
        id2 = self._normalize_id(e2.id)

        if id1 == id2:
            return MatchResult(
                entity1_id=e1.id,
                entity2_id=e2.id,
                is_match=True,
                confidence=1.0,
                match_type="exact_id",
                evidence={"normalized_id": id1}
            )

        return MatchResult(..., is_match=False, confidence=0.0)

    def _normalize_id(self, entity_id: str) -> str:
        """Normalize canonical ID for comparison."""
        # Remove source prefix
        if ":" in entity_id:
            _, path = entity_id.split(":", 1)
        else:
            path = entity_id

        # Lowercase, remove quotes, normalize separators
        return path.lower().replace('"', '').replace("'", '')
```

**Example Matches**:
```
bigquery:my-project.analytics.users  ↔  dataplex:entry/my-project/analytics/users
dbt:analytics.stg_users              ↔  dataform:analytics.stg_users
```

### 4.2 Name Similarity Match

**When**: Similar names but different IDs

```python
# matching/name_similarity.py
from rapidfuzz import fuzz

class NameSimilarityMatcher(Matcher):
    """Match entities with similar names using string similarity."""

    def __init__(self, threshold: float = 0.85):
        self.threshold = threshold

    def match(self, e1: ExtractedEntity, e2: ExtractedEntity) -> MatchResult:
        # Extract comparable names
        name1 = self._extract_table_name(e1)
        name2 = self._extract_table_name(e2)

        # Calculate similarity
        similarity = fuzz.ratio(name1, name2) / 100.0

        # Also check with common prefixes removed
        stripped1 = self._strip_prefixes(name1)
        stripped2 = self._strip_prefixes(name2)
        stripped_similarity = fuzz.ratio(stripped1, stripped2) / 100.0

        best_similarity = max(similarity, stripped_similarity)

        is_match = best_similarity >= self.threshold

        return MatchResult(
            entity1_id=e1.id,
            entity2_id=e2.id,
            is_match=is_match,
            confidence=best_similarity if is_match else 0.0,
            match_type="name_similarity",
            evidence={
                "name1": name1,
                "name2": name2,
                "similarity": similarity,
                "stripped_similarity": stripped_similarity
            }
        )

    def _strip_prefixes(self, name: str) -> str:
        """Remove common prefixes like stg_, dim_, fct_, raw_."""
        prefixes = ["stg_", "dim_", "fct_", "raw_", "v_", "vw_"]
        for prefix in prefixes:
            if name.lower().startswith(prefix):
                return name[len(prefix):]
        return name
```

**Example Matches**:
```
stg_users     ↔  users        (similarity after strip: 1.0)
dim_customer  ↔  customers    (similarity: 0.87)
```

### 4.3 Column Overlap Match

**When**: Entities have significant column name overlap

```python
# matching/column_overlap.py
class ColumnOverlapMatcher(Matcher):
    """Match entities based on column name overlap."""

    def __init__(self, min_overlap: float = 0.7):
        self.min_overlap = min_overlap

    def match(self, e1: ExtractedEntity, e2: ExtractedEntity) -> MatchResult:
        # Get column names for each entity
        columns1 = self._get_columns(e1)
        columns2 = self._get_columns(e2)

        if not columns1 or not columns2:
            return MatchResult(..., is_match=False, confidence=0.0)

        # Calculate Jaccard similarity
        intersection = columns1 & columns2
        union = columns1 | columns2
        overlap = len(intersection) / len(union)

        is_match = overlap >= self.min_overlap

        return MatchResult(
            entity1_id=e1.id,
            entity2_id=e2.id,
            is_match=is_match,
            confidence=overlap if is_match else 0.0,
            match_type="column_overlap",
            evidence={
                "columns1": list(columns1),
                "columns2": list(columns2),
                "common_columns": list(intersection),
                "overlap_ratio": overlap
            }
        )
```

**Example**:
```
Table A columns: {user_id, email, name, created_at}
Table B columns: {user_id, email, full_name, created_at, updated_at}
Overlap: 3/6 = 0.5 (below threshold)
```

### 4.4 Composite Matcher

**When**: Combine multiple signals for higher confidence

```python
# matching/composite_matcher.py
class CompositeMatcher(Matcher):
    """Combine multiple matchers with weighted scoring."""

    def __init__(self, matchers: List[Tuple[Matcher, float]]):
        """
        Args:
            matchers: List of (matcher, weight) tuples
        """
        self.matchers = matchers
        self.total_weight = sum(w for _, w in matchers)

    def match(self, e1: ExtractedEntity, e2: ExtractedEntity) -> MatchResult:
        results = []
        weighted_score = 0.0

        for matcher, weight in self.matchers:
            if matcher.applies_to(e1, e2):
                result = matcher.match(e1, e2)
                results.append(result)
                if result.is_match:
                    weighted_score += result.confidence * weight

        final_confidence = weighted_score / self.total_weight
        is_match = final_confidence >= 0.7

        return MatchResult(
            entity1_id=e1.id,
            entity2_id=e2.id,
            is_match=is_match,
            confidence=final_confidence,
            match_type="composite",
            evidence={
                "component_results": [r.evidence for r in results],
                "weighted_score": weighted_score
            }
        )
```

---

## 5. Predefined Resolution Rules

### 5.1 BigQuery ↔ dbt Rules

```python
# rules/bigquery_dbt.py
class BigQueryDbtResolver:
    """
    Resolution rules for BigQuery tables and dbt models.

    Key insight: dbt models materialize to BigQuery tables.
    The relationship is: DBT_MODEL --MATERIALIZES_TO--> BIGQUERY_TABLE
    """

    def get_matchers(self) -> List[Matcher]:
        return [
            # Match dbt model to its materialized BigQuery table
            DbtMaterializationMatcher(),
            # Match dbt source to its BigQuery source table
            DbtSourceMatcher(),
        ]

    def get_blocking_strategies(self) -> List[BlockingStrategy]:
        return [
            # Block by project + dataset
            ProjectDatasetBlocking(),
        ]

class DbtMaterializationMatcher(Matcher):
    """
    Match dbt model to its materialized BigQuery table.

    Uses:
    - dbt model's database + schema + alias/name
    - BigQuery table's project + dataset + table_id
    """

    def match(self, e1: ExtractedEntity, e2: ExtractedEntity) -> MatchResult:
        # Determine which is dbt model and which is BigQuery table
        dbt_model = e1 if e1.type.value == "dbt_model" else e2
        bq_table = e2 if e1.type.value == "dbt_model" else e1

        # Get materialization target from dbt model
        target_project = dbt_model.properties.get("database", "")
        target_dataset = dbt_model.properties.get("schema", "")
        target_table = dbt_model.properties.get("alias", dbt_model.name)

        # Construct expected BigQuery path
        expected_path = f"{target_project}.{target_dataset}.{target_table}".lower()

        # Get BigQuery table path
        bq_path = f"{bq_table.properties.get('project_id', '')}.{bq_table.properties.get('dataset_id', '')}.{bq_table.name}".lower()

        is_match = expected_path == bq_path

        return MatchResult(
            entity1_id=e1.id,
            entity2_id=e2.id,
            is_match=is_match,
            confidence=1.0 if is_match else 0.0,
            match_type="dbt_materialization",
            evidence={
                "dbt_target": expected_path,
                "bq_path": bq_path
            }
        )
```

### 5.2 BigQuery ↔ Dataplex Catalog Rules

```python
# rules/bigquery_dataplex.py
class BigQueryDataplexResolver:
    """
    Resolution rules for BigQuery tables and Dataplex catalog entries.

    Key insight: Dataplex catalog entries have a linked_resource that
    contains the BigQuery table path.
    """

    def get_matchers(self) -> List[Matcher]:
        return [
            # Match via linked_resource property
            LinkedResourceMatcher(),
            # Match via entry name pattern
            EntryNameMatcher(),
        ]

class LinkedResourceMatcher(Matcher):
    """
    Match Dataplex entry to BigQuery table via linked_resource.

    Dataplex entries store:
    linked_resource: "//bigquery.googleapis.com/projects/P/datasets/D/tables/T"
    """

    def match(self, e1: ExtractedEntity, e2: ExtractedEntity) -> MatchResult:
        dataplex_entry = e1 if e1.type.value == "catalog_entry" else e2
        bq_table = e2 if e1.type.value == "catalog_entry" else e1

        linked_resource = dataplex_entry.properties.get("linked_resource", "")

        # Parse BigQuery path from linked_resource
        # Format: //bigquery.googleapis.com/projects/P/datasets/D/tables/T
        if "bigquery.googleapis.com" in linked_resource:
            parts = linked_resource.split("/")
            if len(parts) >= 8:
                project = parts[4]
                dataset = parts[6]
                table = parts[8]

                expected_path = f"{project}.{dataset}.{table}".lower()
                bq_path = f"{bq_table.properties.get('project_id', '')}.{bq_table.properties.get('dataset_id', '')}.{bq_table.name}".lower()

                is_match = expected_path == bq_path

                return MatchResult(
                    entity1_id=e1.id,
                    entity2_id=e2.id,
                    is_match=is_match,
                    confidence=1.0 if is_match else 0.0,
                    match_type="linked_resource",
                    evidence={
                        "linked_resource": linked_resource,
                        "parsed_path": expected_path,
                        "bq_path": bq_path
                    }
                )

        return MatchResult(..., is_match=False, confidence=0.0)
```

### 5.3 Glossary Term Linking Rules

```python
# rules/glossary_rules.py
class GlossaryResolver:
    """
    Resolution rules for linking glossary terms to data assets.

    Key insight: Glossary terms define business concepts that
    are implemented by physical/logical data assets.

    Creates DEFINES relationships, not SAME_AS.
    """

    def get_matchers(self) -> List[Matcher]:
        return [
            # Match term name to table/column name
            TermNameMatcher(),
            # Match term to assets via Dataplex definition links
            DefinitionLinkMatcher(),
        ]

class TermNameMatcher(Matcher):
    """
    Match glossary term to tables/columns with matching names.

    Example: "Customer" term → "customers" table, "customer_id" column
    """

    def match(self, e1: ExtractedEntity, e2: ExtractedEntity) -> MatchResult:
        term = e1 if e1.type.value == "glossary_term" else e2
        asset = e2 if e1.type.value == "glossary_term" else e1

        term_name = term.name.lower()
        asset_name = asset.name.lower()

        # Check various matching patterns
        patterns_matched = []

        # Exact match
        if term_name == asset_name:
            patterns_matched.append("exact")

        # Plural/singular
        if term_name + "s" == asset_name or term_name == asset_name + "s":
            patterns_matched.append("plural")

        # Prefix match (customer → customer_id, customer_name)
        if asset_name.startswith(term_name + "_"):
            patterns_matched.append("prefix")

        # Suffix match (dim_customer → customer)
        if asset_name.endswith("_" + term_name):
            patterns_matched.append("suffix")

        is_match = len(patterns_matched) > 0
        confidence = 0.9 if "exact" in patterns_matched else 0.7

        return MatchResult(
            entity1_id=e1.id,
            entity2_id=e2.id,
            is_match=is_match,
            confidence=confidence if is_match else 0.0,
            match_type="term_name",
            evidence={
                "term_name": term_name,
                "asset_name": asset_name,
                "patterns_matched": patterns_matched
            }
        )
```

---

## 6. Resolution Configuration

```python
# resolution/config.py
from dataclasses import dataclass, field
from typing import List, Dict, Optional
from enum import Enum

class ConfidenceThreshold(Enum):
    """Predefined confidence thresholds."""
    HIGH = 0.9      # Auto-merge
    MEDIUM = 0.7    # Auto-merge with logging
    LOW = 0.5       # Queue for review
    MINIMUM = 0.3   # Ignore

@dataclass
class ResolutionConfig:
    """Configuration for entity resolution."""

    # Confidence thresholds
    auto_merge_threshold: float = 0.9
    review_threshold: float = 0.7
    minimum_threshold: float = 0.5

    # Blocking configuration
    max_block_size: int = 1000  # Max entities per block
    enable_cross_block_matching: bool = False  # Match across blocks

    # Matching configuration
    max_comparisons_per_entity: int = 100
    enable_transitive_closure: bool = True  # If A=B and B=C, then A=C

    # Entity type pairs to resolve
    entity_type_pairs: List[tuple] = field(default_factory=lambda: [
        ("table", "dbt_model"),
        ("table", "catalog_entry"),
        ("table", "dataform_table"),
        ("dbt_model", "dataform_table"),
        ("column", "glossary_term"),
        ("table", "glossary_term"),
    ])

    # Source system priorities (for property merging)
    source_priority: List[str] = field(default_factory=lambda: [
        "bigquery",      # Physical truth
        "dbt",           # Transformation logic
        "dataform",      # Alternative transformation
        "dataplex",      # Enriched metadata
        "glossary",      # Business context
    ])

    # Relationship type for matches
    match_relationship_type: str = "SAME_AS"

    # Performance tuning
    batch_size: int = 500
    parallel_workers: int = 4
```

---

## 7. Storage Integration

### 7.1 Queries for Entity Resolution

```cypher
// Get all entities for resolution
MATCH (n:Entity)
WHERE n.entity_type IN $entity_types
  AND n.source_system IN $source_systems
RETURN n
ORDER BY n.entity_type, n.source_system

// Create SAME_AS relationship with confidence
MATCH (a:Entity {id: $entity1_id})
MATCH (b:Entity {id: $entity2_id})
MERGE (a)-[r:SAME_AS]-(b)
SET r.confidence = $confidence,
    r.match_type = $match_type,
    r.matched_at = datetime(),
    r.evidence = $evidence

// Find existing SAME_AS relationships (avoid duplicates)
MATCH (a:Entity {id: $entity_id})-[r:SAME_AS]-(b:Entity)
RETURN b.id as matched_id, r.confidence as confidence

// Get transitive closure of SAME_AS
MATCH (start:Entity {id: $entity_id})
MATCH path = (start)-[:SAME_AS*1..5]-(connected)
RETURN DISTINCT connected

// Find entities without SAME_AS (unresolved)
MATCH (n:Entity)
WHERE n.entity_type IN $entity_types
  AND NOT (n)-[:SAME_AS]-()
RETURN n
```

### 7.2 Resolution Result Storage

```python
# Store resolution metadata as graph properties
class ResolutionResultStore:
    """Store resolution results in the graph."""

    def store_match(
        self,
        match: MatchResult,
        storage: GraphStorageAdapter
    ) -> None:
        """Store a match as a SAME_AS relationship."""
        relationship = ExtractedRelationship(
            source_id=match.entity1_id,
            target_id=match.entity2_id,
            type=RelationshipType.SAME_AS,
            properties={
                "confidence": match.confidence,
                "match_type": match.match_type,
                "evidence": json.dumps(match.evidence),
                "matched_at": datetime.utcnow().isoformat(),
            }
        )
        storage.create_relationship(relationship)

    def store_resolution_run(
        self,
        result: ResolutionResult,
        storage: GraphStorageAdapter
    ) -> None:
        """Store resolution run metadata."""
        storage.execute_query("""
            CREATE (r:ResolutionRun {
                run_id: $run_id,
                timestamp: datetime(),
                matches_found: $matches_found,
                entities_processed: $entities_processed,
                config: $config
            })
        """, {
            "run_id": str(uuid.uuid4()),
            "matches_found": result.matches_found,
            "entities_processed": result.entities_processed,
            "config": json.dumps(asdict(self.config))
        })
```

---

## 8. Testing Strategy

### 8.1 Unit Tests

```python
# tests/unit/resolution/test_matchers.py

class TestExactIdMatcher:
    def test_match_same_normalized_id(self):
        """Test matching entities with same normalized ID."""
        matcher = ExactIdMatcher()

        e1 = create_entity(id="bigquery:project.dataset.table")
        e2 = create_entity(id="dataplex:project/dataset/table")

        result = matcher.match(e1, e2)

        assert result.is_match
        assert result.confidence == 1.0
        assert result.match_type == "exact_id"

    def test_no_match_different_ids(self):
        """Test non-matching entities."""
        matcher = ExactIdMatcher()

        e1 = create_entity(id="bigquery:project.dataset.table1")
        e2 = create_entity(id="bigquery:project.dataset.table2")

        result = matcher.match(e1, e2)

        assert not result.is_match
        assert result.confidence == 0.0

class TestNameSimilarityMatcher:
    def test_match_similar_names(self):
        """Test matching entities with similar names."""
        matcher = NameSimilarityMatcher(threshold=0.85)

        e1 = create_entity(name="stg_users")
        e2 = create_entity(name="users")

        result = matcher.match(e1, e2)

        assert result.is_match
        assert result.confidence >= 0.85

    def test_strip_common_prefixes(self):
        """Test stripping stg_, dim_, fct_ prefixes."""
        matcher = NameSimilarityMatcher(threshold=0.85)

        e1 = create_entity(name="dim_customer")
        e2 = create_entity(name="customer")

        result = matcher.match(e1, e2)

        assert result.is_match
        assert result.evidence["stripped_similarity"] == 1.0

class TestColumnOverlapMatcher:
    def test_high_column_overlap(self):
        """Test matching entities with high column overlap."""
        matcher = ColumnOverlapMatcher(min_overlap=0.7)

        e1 = create_entity(
            name="users",
            properties={"columns": ["id", "email", "name", "created_at"]}
        )
        e2 = create_entity(
            name="stg_users",
            properties={"columns": ["id", "email", "name", "created_at", "updated_at"]}
        )

        result = matcher.match(e1, e2)

        # Overlap: 4/5 = 0.8
        assert result.is_match
        assert 0.75 <= result.confidence <= 0.85
```

### 8.2 Integration Tests

```python
# tests/integration/test_entity_resolution.py

class TestEntityResolutionEngine:
    @pytest.fixture
    def resolution_engine(self, neo4j_adapter):
        """Create resolution engine with test configuration."""
        config = ResolutionConfig(
            auto_merge_threshold=0.9,
            review_threshold=0.7,
        )
        engine = EntityResolutionEngine(neo4j_adapter, config)
        engine.add_blocking_strategy(ProjectDatasetBlocking())
        engine.add_matcher(ExactIdMatcher())
        engine.add_matcher(NameSimilarityMatcher())
        return engine

    def test_resolve_bigquery_dbt_entities(self, resolution_engine, neo4j_adapter):
        """Test resolving BigQuery tables with dbt models."""
        # Create test entities
        bq_table = create_entity(
            id="bigquery:project.analytics.users",
            type=EntityType.TABLE,
            name="users",
            source_plugin="bigquery",
            properties={
                "project_id": "project",
                "dataset_id": "analytics"
            }
        )

        dbt_model = create_entity(
            id="dbt:analytics.stg_users",
            type=EntityType.DBT_MODEL,
            name="stg_users",
            source_plugin="dbt",
            properties={
                "database": "project",
                "schema": "analytics",
                "alias": "users"
            }
        )

        # Store entities
        neo4j_adapter.create_node(bq_table)
        neo4j_adapter.create_node(dbt_model)

        # Run resolution
        result = resolution_engine.resolve(
            entity_types=["table", "dbt_model"],
            source_systems=["bigquery", "dbt"]
        )

        # Verify SAME_AS relationship created
        assert result.matches_found >= 1

        relationships = neo4j_adapter.query("""
            MATCH (a:Entity)-[r:SAME_AS]-(b:Entity)
            RETURN a.id, b.id, r.confidence
        """)

        assert len(relationships) == 1
        assert relationships[0]["r.confidence"] >= 0.9
```

### 8.3 Test Data Fixtures

```python
# tests/fixtures/resolution_fixtures.py

def create_resolution_test_data():
    """Create test data for entity resolution."""
    return {
        # BigQuery tables
        "bigquery_tables": [
            create_entity(
                id="bigquery:myproject.analytics.users",
                type=EntityType.TABLE,
                name="users",
                source_plugin="bigquery",
                properties={
                    "project_id": "myproject",
                    "dataset_id": "analytics",
                    "columns": ["user_id", "email", "name", "created_at"]
                }
            ),
            create_entity(
                id="bigquery:myproject.analytics.orders",
                type=EntityType.TABLE,
                name="orders",
                source_plugin="bigquery",
                properties={
                    "project_id": "myproject",
                    "dataset_id": "analytics",
                    "columns": ["order_id", "user_id", "amount", "created_at"]
                }
            ),
        ],

        # dbt models
        "dbt_models": [
            create_entity(
                id="dbt:analytics.stg_users",
                type=EntityType.DBT_MODEL,
                name="stg_users",
                source_plugin="dbt",
                properties={
                    "database": "myproject",
                    "schema": "analytics",
                    "alias": "users",
                    "columns": ["user_id", "email", "name", "created_at"]
                }
            ),
        ],

        # Glossary terms
        "glossary_terms": [
            create_entity(
                id="glossary:term/customer",
                type=EntityType.GLOSSARY_TERM,
                name="Customer",
                source_plugin="dataplex",
                properties={
                    "definition": "A person who has made at least one purchase",
                    "synonyms": ["user", "buyer", "client"]
                }
            ),
        ],

        # Expected matches
        "expected_matches": [
            {
                "entity1_id": "bigquery:myproject.analytics.users",
                "entity2_id": "dbt:analytics.stg_users",
                "match_type": "dbt_materialization",
                "min_confidence": 0.9
            },
            {
                "entity1_id": "glossary:term/customer",
                "entity2_id": "bigquery:myproject.analytics.users",
                "match_type": "term_name",
                "min_confidence": 0.7
            },
        ]
    }
```

---

## 9. Implementation Plan

### 9.1 Phase 12.1: Core Infrastructure (16 hours)

| Task | Hours | Deliverable |
|------|-------|-------------|
| Create resolution package structure | 2 | `knowledge_extraction/resolution/` |
| Implement base interfaces | 4 | `base.py` for blocking, matching, merging |
| Implement configuration | 2 | `config.py` with ResolutionConfig |
| Implement EntityResolutionEngine | 6 | Main orchestration engine |
| Unit tests for core | 2 | 15+ tests |

### 9.2 Phase 12.2: Blocking Strategies (8 hours)

| Task | Hours | Deliverable |
|------|-------|-------------|
| Project/Dataset blocking | 2 | `project_blocking.py` |
| Name prefix blocking | 2 | `name_blocking.py` |
| LSH blocking (optional) | 2 | `lsh_blocking.py` |
| Unit tests | 2 | 10+ tests |

### 9.3 Phase 12.3: Matchers (12 hours)

| Task | Hours | Deliverable |
|------|-------|-------------|
| Exact ID matcher | 2 | `exact_id_matcher.py` |
| Name similarity matcher | 3 | `name_similarity.py` |
| Column overlap matcher | 3 | `column_overlap.py` |
| Composite matcher | 2 | `composite_matcher.py` |
| Unit tests | 2 | 20+ tests |

### 9.4 Phase 12.4: Predefined Rules (8 hours)

| Task | Hours | Deliverable |
|------|-------|-------------|
| BigQuery ↔ dbt rules | 2 | `bigquery_dbt.py` |
| BigQuery ↔ Dataplex rules | 2 | `bigquery_dataplex.py` |
| Glossary linking rules | 2 | `glossary_rules.py` |
| Unit tests | 2 | 15+ tests |

### 9.5 Phase 12.5: Integration & Testing (6 hours)

| Task | Hours | Deliverable |
|------|-------|-------------|
| Integration tests | 3 | `test_entity_resolution.py` |
| E2E tests with real data | 2 | Test against existing graph |
| Documentation | 1 | README, docstrings |

### 9.6 Total Estimated Effort

| Phase | Hours |
|-------|-------|
| 12.1 Core Infrastructure | 16 |
| 12.2 Blocking Strategies | 8 |
| 12.3 Matchers | 12 |
| 12.4 Predefined Rules | 8 |
| 12.5 Integration & Testing | 6 |
| **Total** | **50 hours** |

---

## 10. Success Criteria

### 10.1 Functional Criteria

- [ ] EntityResolutionEngine can process 10,000+ entities
- [ ] All predefined rules (BigQuery-dbt, BigQuery-Dataplex, Glossary) working
- [ ] SAME_AS relationships created with confidence scores
- [ ] Transitive closure computed correctly
- [ ] Review queue for low-confidence matches

### 10.2 Performance Criteria

| Operation | Target | Condition |
|-----------|--------|-----------|
| Full resolution (1000 entities) | <30s | With blocking |
| Incremental resolution (100 new entities) | <5s | Against existing graph |
| Match evaluation | <10ms | Per entity pair |

### 10.3 Quality Criteria

- [ ] >80% code coverage
- [ ] All unit tests passing
- [ ] All integration tests passing
- [ ] False positive rate <5%
- [ ] True positive rate >90%

---

## 11. Dependencies

### 11.1 Python Packages

```toml
# pyproject.toml additions
[project.dependencies]
rapidfuzz = ">=3.0.0"  # String similarity
datasketch = ">=1.6.0"  # LSH for blocking (optional)
```

### 11.2 Existing Components

| Component | Purpose | Location |
|-----------|---------|----------|
| Neo4jAdapter | Store SAME_AS relationships | `storage/neo4j_adapter.py` |
| ExtractedEntity | Entity data model | `core/models.py` |
| RelationshipType | SAME_AS relationship type | `core/models.py` |
| Logger | Structured logging | `utils/logging.py` |

---

## 12. Risks and Mitigations

| Risk | Impact | Probability | Mitigation |
|------|--------|-------------|------------|
| False positives | High | Medium | Confidence thresholds, review queue |
| Performance issues | Medium | Medium | Blocking strategies, batch processing |
| Complex entity types | Medium | Low | Start with table/model, expand later |
| Missing matchers | Low | Medium | Composite matcher, extensible design |

---

## 13. Future Enhancements

### Phase 13: Relationship Discovery

After entity resolution, discover implicit relationships:
- Co-occurrence patterns (queried together)
- Statistical correlations
- Structural similarities

### Phase 14: Active Learning

- Human feedback loop for match validation
- Automated threshold tuning
- Custom rule learning

---

**Document History**

| Version | Date | Author | Changes |
|---------|------|--------|---------|
| 1.0 | 2025-12-16 | Knowledge Extraction Team | Initial TDD |
