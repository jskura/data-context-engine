# Phase 13: Relationship Discovery Engine - Technical Design Document

**Component**: Relationship Discovery Engine
**Author**: Knowledge Extraction Team
**Date**: 2025-12-16
**Status**: Planning
**Version**: 1.0

---

## 1. Executive Summary

### 1.1 What is Relationship Discovery?

Relationship Discovery is the process of finding implicit, non-explicit relationships between entities in the knowledge graph. Unlike extractors that capture declared relationships (lineage, schema), this engine discovers patterns that emerge from:

- **Usage patterns**: Tables queried together frequently
- **Structural similarity**: Schemas that look alike across datasets
- **Statistical correlation**: Columns with correlated values
- **Behavioral patterns**: User preferences, substitution patterns

### 1.2 Why This Phase?

After Phase 12 (Entity Resolution), we have connected entities across sources. Now we need to enrich the graph with relationships that aren't explicitly declared but are valuable for:

1. **Data Discovery**: "Find tables related to this one"
2. **Query Optimization**: "What tables are usually joined together?"
3. **Impact Analysis**: "What else might be affected if this changes?"
4. **Recommendations**: "Users who query X also query Y"

### 1.3 Relationship Types to Discover

| Relationship | Description | Example |
|--------------|-------------|---------|
| `QUERIED_TOGETHER` | Tables frequently appear in same queries | orders, customers (90% co-occurrence) |
| `STRUCTURALLY_SIMILAR` | Schemas have similar structure | users_v1, users_v2 |
| `STATISTICALLY_CORRELATED` | Columns have correlated values | order.amount, invoice.total |
| `PREFERRED_OVER` | Users prefer one table over another | dim_customer preferred over raw_customer |
| `SUBSTITUTABLE_FOR` | Can be used interchangeably | users, customers (same data, different names) |
| `FOLLOWS_PATTERN` | Follows naming/schema patterns | stg_*, dim_*, fct_* |
| `TEMPORALLY_RELATED` | Time-based relationships | daily_sales → monthly_sales |

### 1.4 Value Proposition

| Benefit | Description |
|---------|-------------|
| **Richer Context** | Graph density increases from ~5 to 15+ edges per node |
| **Better Recommendations** | "Related tables" based on actual usage |
| **Query Assistance** | Suggest join paths based on co-occurrence |
| **Duplicate Detection** | Find near-duplicate tables via structural similarity |
| **Usage Intelligence** | Understand how data is actually used |

---

## 2. Problem Analysis

### 2.1 Current State: Sparse Explicit Relationships

```
┌─────────────────────────────────────────────────────────────────┐
│              Current Graph: Explicit Relationships Only          │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│    orders ──DEPENDS_ON──► customers                              │
│       │                        │                                 │
│       │ HAS_COLUMN            │ HAS_COLUMN                      │
│       ▼                        ▼                                 │
│   order_id                  customer_id                         │
│                                                                  │
│    products (ISOLATED - no explicit connections to orders)       │
│       │                                                          │
│       │ HAS_COLUMN                                              │
│       ▼                                                          │
│   product_id                                                     │
│                                                                  │
│   Avg edges per node: ~3                                        │
└─────────────────────────────────────────────────────────────────┘
```

### 2.2 Target State: Rich Implicit Relationships

```
┌─────────────────────────────────────────────────────────────────┐
│              Target Graph: Explicit + Discovered Relationships   │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│    orders ──DEPENDS_ON──────► customers                          │
│       │                            │                             │
│       ├──QUERIED_TOGETHER(0.9)────►│                             │
│       │                            │                             │
│       │──QUERIED_TOGETHER(0.75)──► products                      │
│       │                            │                             │
│       │ HAS_COLUMN                │ HAS_COLUMN                  │
│       ▼                            ▼                             │
│   order_id ◄──JOINED_ON(0.95)── customer_id                     │
│       │                                                          │
│       │──STATISTICALLY_CORRELATED(0.88)──► invoice.total        │
│                                                                  │
│   users_v1 ──STRUCTURALLY_SIMILAR(0.95)──► users_v2             │
│       │                                        │                 │
│       └──────PREFERRED_OVER(0.7)───────────────┘                │
│                                                                  │
│   Avg edges per node: ~12                                       │
└─────────────────────────────────────────────────────────────────┘
```

### 2.3 Data Sources for Discovery

| Source | Data Available | Relationships to Discover |
|--------|----------------|---------------------------|
| **Query Logs** | SQL statements, execution times | QUERIED_TOGETHER, JOINED_ON |
| **Graph Structure** | Entity properties, columns | STRUCTURALLY_SIMILAR, FOLLOWS_PATTERN |
| **Usage Metrics** | Access counts, user preferences | PREFERRED_OVER, SUBSTITUTABLE_FOR |
| **Data Profiling** | Column statistics (if available) | STATISTICALLY_CORRELATED |
| **Time Series** | Historical patterns | TEMPORALLY_RELATED |

### 2.4 Discovery Challenges

| Challenge | Description | Mitigation |
|-----------|-------------|------------|
| **Scale** | O(n²) pairwise comparisons | Blocking, sampling, incremental |
| **Noise** | Many weak correlations | Confidence thresholds, minimum support |
| **Drift** | Patterns change over time | Time decay, sliding windows |
| **Context** | Patterns vary by team/use case | Segmentation, contextual filtering |
| **Cold Start** | New entities have no usage history | Structural analysis, propagation |

---

## 3. Architecture Design

### 3.1 Relationship Discovery Pipeline

```
┌─────────────────────────────────────────────────────────────────┐
│              Relationship Discovery Pipeline                     │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  1. DATA COLLECTION    2. PATTERN MINING     3. RELATIONSHIP    │
│  ┌────────────────┐   ┌────────────────┐   ┌────────────────┐  │
│  │ Gather usage   │   │ Apply discovery│   │ Create graph   │  │
│  │ data, metrics, │──►│ strategies to  │──►│ relationships  │  │
│  │ structure info │   │ find patterns  │   │ with evidence  │  │
│  └────────────────┘   └────────────────┘   └────────────────┘  │
│                                                                  │
│  Sources:              Strategies:           Outputs:           │
│  • Query logs          • Co-occurrence       • QUERIED_TOGETHER │
│  • Access metrics      • Structural sim      • SIMILAR_TO       │
│  • Schema info         • Usage analysis      • PREFERRED_OVER   │
│  • Time series         • Statistical corr    • CORRELATED_WITH  │
└─────────────────────────────────────────────────────────────────┘
```

### 3.2 Component Architecture

```
knowledge_extraction/
└── discovery/                           # NEW: Phase 13
    ├── __init__.py                      # Package exports
    ├── engine.py                        # Main DiscoveryEngine
    ├── config.py                        # Discovery configuration
    │
    ├── collectors/                      # Data collectors
    │   ├── __init__.py
    │   ├── base.py                      # DataCollector interface
    │   ├── query_log_collector.py       # Collect query patterns
    │   ├── usage_metrics_collector.py   # Collect usage stats
    │   └── schema_collector.py          # Collect schema info from graph
    │
    ├── strategies/                      # Discovery strategies
    │   ├── __init__.py
    │   ├── base.py                      # DiscoveryStrategy interface
    │   ├── co_occurrence.py             # Tables queried together
    │   ├── structural_similarity.py     # Schema similarity
    │   ├── join_analysis.py             # Join pattern analysis
    │   ├── usage_preference.py          # User preference patterns
    │   └── pattern_matching.py          # Naming/schema patterns
    │
    ├── scoring/                         # Confidence scoring
    │   ├── __init__.py
    │   ├── base.py                      # Scorer interface
    │   ├── frequency_scorer.py          # Based on occurrence counts
    │   ├── recency_scorer.py            # Time-weighted scoring
    │   └── composite_scorer.py          # Combine multiple signals
    │
    └── models/                          # Data models
        ├── __init__.py
        ├── patterns.py                  # Pattern representations
        └── evidence.py                  # Evidence structures
```

### 3.3 Core Interfaces

```python
# discovery/collectors/base.py
from abc import ABC, abstractmethod
from typing import Iterator, Dict, Any, Optional
from dataclasses import dataclass
from datetime import datetime

@dataclass
class UsageEvent:
    """Represents a usage event (query, access, etc.)."""
    event_id: str
    event_type: str  # "query", "access", "view", etc.
    timestamp: datetime
    entity_ids: List[str]  # Entities involved
    user_id: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

class DataCollector(ABC):
    """
    Base class for data collectors.

    Collectors gather usage data, metrics, and other information
    needed for relationship discovery.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Unique name for this collector."""
        pass

    @abstractmethod
    async def collect(
        self,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        entity_filter: Optional[List[str]] = None,
    ) -> Iterator[UsageEvent]:
        """
        Collect usage events.

        Args:
            start_time: Collect events after this time
            end_time: Collect events before this time
            entity_filter: Only collect for these entities

        Yields:
            UsageEvent instances
        """
        pass


# discovery/strategies/base.py
from abc import ABC, abstractmethod
from typing import List, Iterator, Optional
from dataclasses import dataclass
from enum import Enum

class DiscoveredRelationshipType(Enum):
    """Types of relationships that can be discovered."""
    QUERIED_TOGETHER = "queried_together"
    STRUCTURALLY_SIMILAR = "structurally_similar"
    STATISTICALLY_CORRELATED = "statistically_correlated"
    PREFERRED_OVER = "preferred_over"
    SUBSTITUTABLE_FOR = "substitutable_for"
    FOLLOWS_PATTERN = "follows_pattern"
    JOINED_ON = "joined_on"
    TEMPORALLY_RELATED = "temporally_related"

@dataclass
class DiscoveryEvidence:
    """Evidence supporting a discovered relationship."""
    evidence_type: str
    score: float
    details: str
    raw_data: Dict[str, Any]

@dataclass
class DiscoveredRelationship:
    """A relationship discovered by a strategy."""
    source_entity_id: str
    target_entity_id: str
    relationship_type: DiscoveredRelationshipType
    confidence: float  # 0.0 to 1.0
    evidence: List[DiscoveryEvidence]
    metadata: Dict[str, Any]

    # For asymmetric relationships (PREFERRED_OVER)
    is_directed: bool = True

class DiscoveryStrategy(ABC):
    """
    Base class for relationship discovery strategies.

    Strategies analyze data from collectors to discover
    implicit relationships between entities.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Unique name for this strategy."""
        pass

    @property
    @abstractmethod
    def relationship_types(self) -> List[DiscoveredRelationshipType]:
        """Relationship types this strategy can discover."""
        pass

    @abstractmethod
    async def discover(
        self,
        usage_events: List[UsageEvent],
        entity_data: Dict[str, Dict],  # entity_id -> properties
        config: 'DiscoveryConfig',
    ) -> Iterator[DiscoveredRelationship]:
        """
        Discover relationships from usage events.

        Args:
            usage_events: Events collected by DataCollectors
            entity_data: Entity properties from the graph
            config: Discovery configuration

        Yields:
            DiscoveredRelationship instances
        """
        pass


# discovery/engine.py
from typing import List, Optional, Dict, Any
from dataclasses import dataclass, field
from datetime import datetime

@dataclass
class DiscoveryResult:
    """Result of relationship discovery."""
    relationships_discovered: int
    relationships_created: int
    relationships_updated: int
    entities_analyzed: int
    events_processed: int
    execution_time_ms: float
    discoveries_by_type: Dict[str, int]
    errors: List[str]

class RelationshipDiscoveryEngine:
    """
    Main engine for relationship discovery.

    Orchestrates data collection, strategy execution, and
    relationship creation in the graph.
    """

    def __init__(
        self,
        storage: GraphStorageAdapter,
        config: DiscoveryConfig
    ):
        self.storage = storage
        self.config = config
        self.collectors: List[DataCollector] = []
        self.strategies: List[DiscoveryStrategy] = []

    def add_collector(self, collector: DataCollector) -> None:
        """Add a data collector."""
        self.collectors.append(collector)

    def add_strategy(self, strategy: DiscoveryStrategy) -> None:
        """Add a discovery strategy."""
        self.strategies.append(strategy)

    async def discover(
        self,
        entity_types: Optional[List[str]] = None,
        time_window_days: int = 30,
        dry_run: bool = False,
    ) -> DiscoveryResult:
        """
        Run relationship discovery.

        Args:
            entity_types: Limit to these entity types
            time_window_days: Look back this many days
            dry_run: If True, don't create relationships

        Returns:
            DiscoveryResult with statistics
        """
        pass

    async def discover_incremental(
        self,
        since: datetime,
    ) -> DiscoveryResult:
        """
        Incremental discovery for new events since last run.
        """
        pass
```

---

## 4. Discovery Strategies

### 4.1 Co-Occurrence Strategy

**Purpose**: Find tables that are frequently queried together

```python
# discovery/strategies/co_occurrence.py
from collections import defaultdict
from itertools import combinations

class CoOccurrenceStrategy(DiscoveryStrategy):
    """
    Discover QUERIED_TOGETHER relationships based on
    co-occurrence in queries.

    Algorithm:
    1. Parse queries to extract referenced tables
    2. Count co-occurrences (table pairs in same query)
    3. Calculate co-occurrence score: count / max(count_a, count_b)
    4. Filter by minimum support and confidence thresholds
    """

    def __init__(
        self,
        min_support: int = 5,           # Minimum co-occurrences
        min_confidence: float = 0.3,    # Minimum co-occurrence ratio
        time_decay_days: int = 30,      # Weight recent queries higher
    ):
        self.min_support = min_support
        self.min_confidence = min_confidence
        self.time_decay_days = time_decay_days

    async def discover(
        self,
        usage_events: List[UsageEvent],
        entity_data: Dict[str, Dict],
        config: DiscoveryConfig,
    ) -> Iterator[DiscoveredRelationship]:
        # Count individual table occurrences
        table_counts: Dict[str, float] = defaultdict(float)
        # Count pair co-occurrences
        pair_counts: Dict[Tuple[str, str], float] = defaultdict(float)

        for event in usage_events:
            if event.event_type != "query":
                continue

            # Apply time decay
            weight = self._calculate_time_weight(event.timestamp)

            # Get tables from event
            tables = [eid for eid in event.entity_ids
                     if entity_data.get(eid, {}).get("entity_type") in ("table", "view")]

            # Count occurrences
            for table in tables:
                table_counts[table] += weight

            # Count co-occurrences
            for t1, t2 in combinations(sorted(tables), 2):
                pair_counts[(t1, t2)] += weight

        # Generate relationships
        for (t1, t2), count in pair_counts.items():
            if count < self.min_support:
                continue

            # Calculate confidence (Jaccard-like)
            max_individual = max(table_counts[t1], table_counts[t2])
            confidence = count / max_individual

            if confidence < self.min_confidence:
                continue

            yield DiscoveredRelationship(
                source_entity_id=t1,
                target_entity_id=t2,
                relationship_type=DiscoveredRelationshipType.QUERIED_TOGETHER,
                confidence=confidence,
                evidence=[DiscoveryEvidence(
                    evidence_type="co_occurrence",
                    score=confidence,
                    details=f"Co-occurred {count:.0f} times",
                    raw_data={
                        "co_occurrence_count": count,
                        "table1_count": table_counts[t1],
                        "table2_count": table_counts[t2],
                    }
                )],
                metadata={"discovery_strategy": "co_occurrence"},
                is_directed=False,  # Symmetric relationship
            )

    def _calculate_time_weight(self, timestamp: datetime) -> float:
        """Apply exponential time decay."""
        days_ago = (datetime.utcnow() - timestamp).days
        if days_ago > self.time_decay_days:
            return 0.5 ** (days_ago / self.time_decay_days)
        return 1.0
```

**Example Output**:
```
orders ──QUERIED_TOGETHER(0.85)──► customers
    evidence: "Co-occurred 150 times, orders queried 180 times"

orders ──QUERIED_TOGETHER(0.45)──► products
    evidence: "Co-occurred 90 times, orders queried 180 times"
```

### 4.2 Structural Similarity Strategy

**Purpose**: Find tables with similar schema structure

```python
# discovery/strategies/structural_similarity.py
from typing import Set

class StructuralSimilarityStrategy(DiscoveryStrategy):
    """
    Discover STRUCTURALLY_SIMILAR relationships based on
    schema structure comparison.

    Algorithm:
    1. Extract column signatures (name, type, nullable)
    2. Calculate Jaccard similarity on column sets
    3. Optionally compare column types and order
    4. Filter by minimum similarity threshold
    """

    def __init__(
        self,
        min_similarity: float = 0.7,
        consider_types: bool = True,
        consider_order: bool = False,
        ignore_columns: Set[str] = None,
    ):
        self.min_similarity = min_similarity
        self.consider_types = consider_types
        self.consider_order = consider_order
        self.ignore_columns = ignore_columns or {
            "_metadata", "_ingested_at", "_updated_at",
            "created_at", "updated_at", "etl_timestamp"
        }

    async def discover(
        self,
        usage_events: List[UsageEvent],  # Not used for structural
        entity_data: Dict[str, Dict],
        config: DiscoveryConfig,
    ) -> Iterator[DiscoveredRelationship]:
        # Get entities with columns
        entities_with_columns = {
            eid: data for eid, data in entity_data.items()
            if "columns" in data and data.get("entity_type") in ("table", "view", "dbt_model")
        }

        # Compare all pairs (use blocking for scale)
        entity_ids = list(entities_with_columns.keys())

        for i, eid1 in enumerate(entity_ids):
            for eid2 in entity_ids[i+1:]:
                # Skip same-source comparisons (already handled by entity resolution)
                if self._same_source(eid1, eid2, entity_data):
                    continue

                similarity = self._calculate_similarity(
                    entities_with_columns[eid1],
                    entities_with_columns[eid2],
                )

                if similarity >= self.min_similarity:
                    yield DiscoveredRelationship(
                        source_entity_id=eid1,
                        target_entity_id=eid2,
                        relationship_type=DiscoveredRelationshipType.STRUCTURALLY_SIMILAR,
                        confidence=similarity,
                        evidence=[DiscoveryEvidence(
                            evidence_type="structural",
                            score=similarity,
                            details=f"Schema similarity: {similarity:.1%}",
                            raw_data={
                                "columns1": entities_with_columns[eid1].get("columns", []),
                                "columns2": entities_with_columns[eid2].get("columns", []),
                                "common_columns": self._get_common_columns(
                                    entities_with_columns[eid1],
                                    entities_with_columns[eid2],
                                )
                            }
                        )],
                        metadata={"discovery_strategy": "structural_similarity"},
                        is_directed=False,
                    )

    def _calculate_similarity(self, data1: Dict, data2: Dict) -> float:
        """Calculate Jaccard similarity on normalized column names."""
        cols1 = self._normalize_columns(data1.get("columns", []))
        cols2 = self._normalize_columns(data2.get("columns", []))

        if not cols1 or not cols2:
            return 0.0

        intersection = cols1 & cols2
        union = cols1 | cols2

        return len(intersection) / len(union)

    def _normalize_columns(self, columns: List) -> Set[str]:
        """Normalize column names for comparison."""
        normalized = set()
        for col in columns:
            if isinstance(col, dict):
                name = col.get("name", "").lower()
            else:
                name = str(col).lower()

            if name not in self.ignore_columns:
                normalized.add(name)

        return normalized
```

### 4.3 Join Analysis Strategy

**Purpose**: Find columns that are frequently joined together

```python
# discovery/strategies/join_analysis.py
import re

class JoinAnalysisStrategy(DiscoveryStrategy):
    """
    Discover JOINED_ON relationships by analyzing join patterns in queries.

    Algorithm:
    1. Parse SQL queries to extract JOIN clauses
    2. Identify joined columns
    3. Count join occurrences between column pairs
    4. Create relationships with frequency-based confidence
    """

    # Regex patterns for common join syntaxes
    JOIN_PATTERN = re.compile(
        r'JOIN\s+(\S+)\s+(?:AS\s+)?(\w+)?\s+ON\s+(.+?)(?=\s+(?:LEFT|RIGHT|INNER|OUTER|CROSS|JOIN|WHERE|GROUP|ORDER|LIMIT|$))',
        re.IGNORECASE | re.DOTALL
    )

    ON_CONDITION_PATTERN = re.compile(
        r'(\w+)\.(\w+)\s*=\s*(\w+)\.(\w+)',
        re.IGNORECASE
    )

    def __init__(
        self,
        min_occurrences: int = 3,
        min_confidence: float = 0.5,
    ):
        self.min_occurrences = min_occurrences
        self.min_confidence = min_confidence

    async def discover(
        self,
        usage_events: List[UsageEvent],
        entity_data: Dict[str, Dict],
        config: DiscoveryConfig,
    ) -> Iterator[DiscoveredRelationship]:
        # Count join occurrences between columns
        join_counts: Dict[Tuple[str, str], int] = defaultdict(int)
        column_counts: Dict[str, int] = defaultdict(int)

        for event in usage_events:
            if event.event_type != "query":
                continue

            query = event.metadata.get("query_text", "")
            if not query:
                continue

            # Extract join conditions
            for match in self.ON_CONDITION_PATTERN.finditer(query):
                alias1, col1, alias2, col2 = match.groups()

                # Resolve aliases to entity IDs (simplified)
                # In practice, would need full query parsing
                col1_key = f"{alias1}.{col1}".lower()
                col2_key = f"{alias2}.{col2}".lower()

                # Create canonical pair (sorted for consistency)
                pair = tuple(sorted([col1_key, col2_key]))
                join_counts[pair] += 1
                column_counts[col1_key] += 1
                column_counts[col2_key] += 1

        # Generate relationships for frequent joins
        for (col1, col2), count in join_counts.items():
            if count < self.min_occurrences:
                continue

            max_count = max(column_counts[col1], column_counts[col2])
            confidence = count / max_count

            if confidence < self.min_confidence:
                continue

            yield DiscoveredRelationship(
                source_entity_id=col1,  # Would need to resolve to column entity ID
                target_entity_id=col2,
                relationship_type=DiscoveredRelationshipType.JOINED_ON,
                confidence=confidence,
                evidence=[DiscoveryEvidence(
                    evidence_type="join_analysis",
                    score=confidence,
                    details=f"Joined {count} times",
                    raw_data={
                        "join_count": count,
                        "col1_total": column_counts[col1],
                        "col2_total": column_counts[col2],
                    }
                )],
                metadata={"discovery_strategy": "join_analysis"},
                is_directed=False,
            )
```

### 4.4 Usage Preference Strategy

**Purpose**: Find tables that users prefer over alternatives

```python
# discovery/strategies/usage_preference.py

class UsagePreferenceStrategy(DiscoveryStrategy):
    """
    Discover PREFERRED_OVER relationships based on user behavior.

    Algorithm:
    1. Identify entity clusters (same name/similar structure)
    2. Analyze usage patterns within clusters
    3. Calculate preference scores based on:
       - Access frequency
       - User diversity (many users vs few)
       - Recency (recent usage weighted higher)
    4. Create directed PREFERRED_OVER relationships
    """

    def __init__(
        self,
        preference_threshold: float = 1.5,  # 50% more usage
        min_cluster_size: int = 2,
        min_total_accesses: int = 10,
    ):
        self.preference_threshold = preference_threshold
        self.min_cluster_size = min_cluster_size
        self.min_total_accesses = min_total_accesses

    async def discover(
        self,
        usage_events: List[UsageEvent],
        entity_data: Dict[str, Dict],
        config: DiscoveryConfig,
    ) -> Iterator[DiscoveredRelationship]:
        # Group entities by normalized name (potential alternatives)
        name_clusters = self._cluster_by_name(entity_data)

        # Calculate usage stats per entity
        usage_stats = self._calculate_usage_stats(usage_events)

        # Analyze each cluster
        for cluster_name, entity_ids in name_clusters.items():
            if len(entity_ids) < self.min_cluster_size:
                continue

            # Get usage for entities in cluster
            cluster_usage = {
                eid: usage_stats.get(eid, {"count": 0, "users": set()})
                for eid in entity_ids
            }

            # Skip if no usage data
            total_usage = sum(u["count"] for u in cluster_usage.values())
            if total_usage < self.min_total_accesses:
                continue

            # Find preferred entities
            max_usage = max(u["count"] for u in cluster_usage.values())

            for eid, stats in cluster_usage.items():
                if stats["count"] == max_usage:
                    # This entity is preferred
                    for other_eid, other_stats in cluster_usage.items():
                        if other_eid == eid:
                            continue

                        # Calculate preference ratio
                        if other_stats["count"] > 0:
                            ratio = stats["count"] / other_stats["count"]
                            if ratio >= self.preference_threshold:
                                yield DiscoveredRelationship(
                                    source_entity_id=eid,
                                    target_entity_id=other_eid,
                                    relationship_type=DiscoveredRelationshipType.PREFERRED_OVER,
                                    confidence=min(ratio / 2, 1.0),  # Normalize
                                    evidence=[DiscoveryEvidence(
                                        evidence_type="usage_preference",
                                        score=ratio,
                                        details=f"Used {ratio:.1f}x more often",
                                        raw_data={
                                            "preferred_count": stats["count"],
                                            "alternative_count": other_stats["count"],
                                            "preferred_users": len(stats["users"]),
                                            "alternative_users": len(other_stats["users"]),
                                        }
                                    )],
                                    metadata={
                                        "discovery_strategy": "usage_preference",
                                        "cluster_name": cluster_name,
                                    },
                                    is_directed=True,  # Directed relationship
                                )

    def _cluster_by_name(
        self,
        entity_data: Dict[str, Dict]
    ) -> Dict[str, List[str]]:
        """Group entities by normalized name."""
        clusters = defaultdict(list)

        for eid, data in entity_data.items():
            name = data.get("name", "").lower()
            # Strip common prefixes
            normalized = self._normalize_name(name)
            clusters[normalized].append(eid)

        return clusters

    def _normalize_name(self, name: str) -> str:
        """Normalize table name for clustering."""
        prefixes = ["stg_", "dim_", "fct_", "raw_", "src_", "v_", "vw_"]
        suffixes = ["_v1", "_v2", "_v3", "_old", "_new", "_backup"]

        normalized = name.lower()
        for prefix in prefixes:
            if normalized.startswith(prefix):
                normalized = normalized[len(prefix):]
                break
        for suffix in suffixes:
            if normalized.endswith(suffix):
                normalized = normalized[:-len(suffix)]
                break

        return normalized
```

### 4.5 Pattern Matching Strategy

**Purpose**: Discover entities following naming/schema patterns

```python
# discovery/strategies/pattern_matching.py
import re
from dataclasses import dataclass

@dataclass
class DiscoveredPattern:
    """A discovered naming or schema pattern."""
    pattern_name: str
    pattern_regex: str
    entity_ids: List[str]
    confidence: float

class PatternMatchingStrategy(DiscoveryStrategy):
    """
    Discover FOLLOWS_PATTERN relationships.

    Algorithm:
    1. Define known patterns (dbt staging, dimensions, facts, etc.)
    2. Match entities against patterns
    3. Create pattern groups
    4. Generate relationships between pattern members
    """

    # Predefined patterns
    KNOWN_PATTERNS = [
        ("dbt_staging", r"^stg_(\w+)$"),
        ("dbt_intermediate", r"^int_(\w+)$"),
        ("dbt_dimension", r"^dim_(\w+)$"),
        ("dbt_fact", r"^fct_(\w+)$"),
        ("raw_layer", r"^raw_(\w+)$"),
        ("mart_layer", r"^mart_(\w+)$"),
        ("versioned", r"^(\w+)_v(\d+)$"),
        ("backup", r"^(\w+)_(backup|bak|old)$"),
    ]

    def __init__(
        self,
        custom_patterns: List[Tuple[str, str]] = None,
        min_pattern_members: int = 2,
    ):
        self.patterns = self.KNOWN_PATTERNS + (custom_patterns or [])
        self.min_pattern_members = min_pattern_members

    async def discover(
        self,
        usage_events: List[UsageEvent],
        entity_data: Dict[str, Dict],
        config: DiscoveryConfig,
    ) -> Iterator[DiscoveredRelationship]:
        # Match entities to patterns
        pattern_groups: Dict[str, List[str]] = defaultdict(list)

        for eid, data in entity_data.items():
            name = data.get("name", "")

            for pattern_name, pattern_regex in self.patterns:
                if re.match(pattern_regex, name, re.IGNORECASE):
                    pattern_groups[pattern_name].append(eid)

        # Generate relationships within pattern groups
        for pattern_name, entity_ids in pattern_groups.items():
            if len(entity_ids) < self.min_pattern_members:
                continue

            # All members are related via the pattern
            for i, eid1 in enumerate(entity_ids):
                for eid2 in entity_ids[i+1:]:
                    yield DiscoveredRelationship(
                        source_entity_id=eid1,
                        target_entity_id=eid2,
                        relationship_type=DiscoveredRelationshipType.FOLLOWS_PATTERN,
                        confidence=0.9,  # High confidence for pattern match
                        evidence=[DiscoveryEvidence(
                            evidence_type="pattern_match",
                            score=0.9,
                            details=f"Both follow '{pattern_name}' pattern",
                            raw_data={
                                "pattern_name": pattern_name,
                                "pattern_members": len(entity_ids),
                            }
                        )],
                        metadata={
                            "discovery_strategy": "pattern_matching",
                            "pattern_name": pattern_name,
                        },
                        is_directed=False,
                    )
```

---

## 5. Data Collectors

### 5.1 Query Log Collector

```python
# discovery/collectors/query_log_collector.py

class QueryLogCollector(DataCollector):
    """
    Collect query events from query logs.

    Sources:
    - BigQuery INFORMATION_SCHEMA.JOBS
    - Neo4j stored query history
    - External query log files
    """

    def __init__(
        self,
        storage: GraphStorageAdapter,
        bigquery_client: Optional[Any] = None,
    ):
        self.storage = storage
        self.bigquery_client = bigquery_client

    async def collect(
        self,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        entity_filter: Optional[List[str]] = None,
    ) -> Iterator[UsageEvent]:
        """
        Collect query events.

        Strategy:
        1. Query BigQuery INFORMATION_SCHEMA.JOBS if available
        2. Parse SQL to extract referenced tables
        3. Map to entity IDs in our graph
        """
        # Option 1: From BigQuery INFORMATION_SCHEMA
        if self.bigquery_client:
            async for event in self._collect_from_bigquery(start_time, end_time):
                yield event

        # Option 2: From stored query history in our graph
        async for event in self._collect_from_graph(start_time, end_time, entity_filter):
            yield event

    async def _collect_from_bigquery(
        self,
        start_time: Optional[datetime],
        end_time: Optional[datetime],
    ) -> Iterator[UsageEvent]:
        """Collect from BigQuery INFORMATION_SCHEMA.JOBS."""
        query = """
        SELECT
            job_id,
            creation_time,
            user_email,
            query,
            referenced_tables
        FROM `region-us`.INFORMATION_SCHEMA.JOBS
        WHERE job_type = 'QUERY'
          AND state = 'DONE'
          AND creation_time >= @start_time
          AND creation_time < @end_time
        ORDER BY creation_time DESC
        LIMIT 10000
        """
        # Execute and parse results...
        pass

    async def _collect_from_graph(
        self,
        start_time: Optional[datetime],
        end_time: Optional[datetime],
        entity_filter: Optional[List[str]],
    ) -> Iterator[UsageEvent]:
        """Collect from query history stored in graph."""
        cypher = """
        MATCH (q:QueryLog)
        WHERE q.timestamp >= $start_time
          AND q.timestamp < $end_time
        RETURN q
        ORDER BY q.timestamp DESC
        """
        # Execute and parse results...
        pass
```

### 5.2 Schema Collector

```python
# discovery/collectors/schema_collector.py

class SchemaCollector(DataCollector):
    """
    Collect schema information from existing graph entities.

    This collector doesn't create UsageEvents but provides
    entity_data dict for structural analysis strategies.
    """

    def __init__(self, storage: GraphStorageAdapter):
        self.storage = storage

    async def collect_entity_data(
        self,
        entity_types: Optional[List[str]] = None,
    ) -> Dict[str, Dict]:
        """
        Collect entity data with schema information.

        Returns:
            Dict mapping entity_id to properties including columns
        """
        cypher = """
        MATCH (e:Entity)
        WHERE e.entity_type IN $entity_types OR $entity_types IS NULL
        OPTIONAL MATCH (e)-[:HAS_COLUMN]->(c:Entity)
        WITH e, collect(c.name) as columns
        RETURN e.canonical_id as id,
               e.name as name,
               e.entity_type as entity_type,
               e.source_system as source_system,
               columns,
               e.properties as properties
        """

        results = await self.storage.execute_query(
            cypher,
            {"entity_types": entity_types}
        )

        return {
            r["id"]: {
                "name": r["name"],
                "entity_type": r["entity_type"],
                "source_system": r["source_system"],
                "columns": r["columns"] or r.get("properties", {}).get("columns", []),
                "properties": r.get("properties", {}),
            }
            for r in results
        }
```

---

## 6. Configuration

```python
# discovery/config.py
from dataclasses import dataclass, field
from typing import List, Dict, Optional
from enum import Enum

class DiscoveryScope(Enum):
    """Scope of discovery."""
    FULL = "full"           # All entities
    INCREMENTAL = "incremental"  # New events only
    TARGETED = "targeted"    # Specific entity types

@dataclass
class DiscoveryConfig:
    """Configuration for relationship discovery."""

    # General settings
    scope: DiscoveryScope = DiscoveryScope.FULL
    time_window_days: int = 30
    min_confidence: float = 0.5

    # Strategy-specific thresholds
    co_occurrence_min_support: int = 5
    co_occurrence_min_confidence: float = 0.3
    structural_similarity_threshold: float = 0.7
    usage_preference_ratio: float = 1.5

    # Entity filtering
    entity_types: List[str] = field(default_factory=lambda: [
        "table", "view", "dbt_model", "column"
    ])

    # Relationship types to discover
    enabled_relationships: List[str] = field(default_factory=lambda: [
        "queried_together",
        "structurally_similar",
        "joined_on",
        "preferred_over",
        "follows_pattern",
    ])

    # Performance settings
    max_entities_per_batch: int = 1000
    parallel_workers: int = 4

    # Output settings
    create_relationships: bool = True  # If False, dry run
    update_existing: bool = True       # Update existing relationships

    # Scoring adjustments
    time_decay_enabled: bool = True
    time_decay_half_life_days: int = 30
```

---

## 7. Storage Integration

### 7.1 Graph Queries for Discovery

```cypher
// Get all entities for structural analysis
MATCH (e:Entity)
WHERE e.entity_type IN $entity_types
OPTIONAL MATCH (e)-[:HAS_COLUMN]->(c:Entity)
WITH e, collect({name: c.name, type: c.data_type}) as columns
RETURN e.canonical_id as id,
       e.name as name,
       e.entity_type as entity_type,
       e.source_system as source_system,
       columns

// Create discovered relationship
MATCH (a:Entity {canonical_id: $source_id})
MATCH (b:Entity {canonical_id: $target_id})
MERGE (a)-[r:QUERIED_TOGETHER]-(b)
SET r.confidence = $confidence,
    r.discovery_strategy = $strategy,
    r.discovered_at = datetime(),
    r.evidence = $evidence,
    r.support = $support

// Get existing discovered relationships (for update/deduplication)
MATCH (a:Entity {canonical_id: $entity_id})-[r]->(b:Entity)
WHERE r.discovery_strategy IS NOT NULL
RETURN type(r) as rel_type,
       b.canonical_id as target_id,
       r.confidence as confidence

// Get co-occurrence candidates (tables in same project/dataset)
MATCH (t1:Entity {entity_type: 'table'})
MATCH (t2:Entity {entity_type: 'table'})
WHERE t1.project_id = t2.project_id
  AND t1.dataset_id = t2.dataset_id
  AND t1.canonical_id < t2.canonical_id
RETURN t1.canonical_id as id1, t2.canonical_id as id2

// Store discovery run metadata
CREATE (d:DiscoveryRun {
    run_id: $run_id,
    timestamp: datetime(),
    scope: $scope,
    relationships_discovered: $count,
    config: $config
})
```

### 7.2 Relationship Type Mapping

```python
# Mapping discovered types to Neo4j relationship types
RELATIONSHIP_TYPE_MAPPING = {
    DiscoveredRelationshipType.QUERIED_TOGETHER: "QUERIED_TOGETHER",
    DiscoveredRelationshipType.STRUCTURALLY_SIMILAR: "STRUCTURALLY_SIMILAR",
    DiscoveredRelationshipType.STATISTICALLY_CORRELATED: "STATISTICALLY_CORRELATED",
    DiscoveredRelationshipType.PREFERRED_OVER: "PREFERRED_OVER",
    DiscoveredRelationshipType.SUBSTITUTABLE_FOR: "SUBSTITUTABLE_FOR",
    DiscoveredRelationshipType.FOLLOWS_PATTERN: "FOLLOWS_PATTERN",
    DiscoveredRelationshipType.JOINED_ON: "JOINED_ON",
    DiscoveredRelationshipType.TEMPORALLY_RELATED: "TEMPORALLY_RELATED",
}
```

---

## 8. Testing Strategy

### 8.1 Unit Tests

```python
# tests/unit/discovery/test_strategies.py

class TestCoOccurrenceStrategy:
    def test_discovers_frequent_co_occurrence(self):
        """Test discovery of frequently co-occurring tables."""
        strategy = CoOccurrenceStrategy(min_support=2, min_confidence=0.3)

        events = [
            UsageEvent(
                event_id="1",
                event_type="query",
                timestamp=datetime.utcnow(),
                entity_ids=["table:orders", "table:customers"]
            ),
            UsageEvent(
                event_id="2",
                event_type="query",
                timestamp=datetime.utcnow(),
                entity_ids=["table:orders", "table:customers"]
            ),
            UsageEvent(
                event_id="3",
                event_type="query",
                timestamp=datetime.utcnow(),
                entity_ids=["table:orders", "table:products"]
            ),
        ]

        entity_data = {
            "table:orders": {"entity_type": "table", "name": "orders"},
            "table:customers": {"entity_type": "table", "name": "customers"},
            "table:products": {"entity_type": "table", "name": "products"},
        }

        config = DiscoveryConfig()

        relationships = list(await strategy.discover(events, entity_data, config))

        # Should find orders-customers relationship
        assert len(relationships) >= 1

        orders_customers = [r for r in relationships
                          if "orders" in r.source_entity_id
                          and "customers" in r.target_entity_id]
        assert len(orders_customers) == 1
        assert orders_customers[0].confidence >= 0.5

    def test_ignores_below_threshold(self):
        """Test that low co-occurrence is ignored."""
        strategy = CoOccurrenceStrategy(min_support=5, min_confidence=0.5)

        events = [
            UsageEvent(
                event_id="1",
                event_type="query",
                timestamp=datetime.utcnow(),
                entity_ids=["table:a", "table:b"]
            ),
        ]

        entity_data = {
            "table:a": {"entity_type": "table"},
            "table:b": {"entity_type": "table"},
        }

        relationships = list(await strategy.discover(events, entity_data, DiscoveryConfig()))

        assert len(relationships) == 0

    def test_time_decay_weights_recent_higher(self):
        """Test that recent events have higher weight."""
        strategy = CoOccurrenceStrategy(time_decay_days=7)

        # Old event
        old_weight = strategy._calculate_time_weight(
            datetime.utcnow() - timedelta(days=30)
        )
        # Recent event
        recent_weight = strategy._calculate_time_weight(
            datetime.utcnow() - timedelta(days=1)
        )

        assert recent_weight > old_weight


class TestStructuralSimilarityStrategy:
    def test_discovers_similar_schemas(self):
        """Test discovery of structurally similar tables."""
        strategy = StructuralSimilarityStrategy(min_similarity=0.7)

        entity_data = {
            "table:users_v1": {
                "entity_type": "table",
                "name": "users_v1",
                "columns": ["id", "email", "name", "created_at"],
            },
            "table:users_v2": {
                "entity_type": "table",
                "name": "users_v2",
                "columns": ["id", "email", "name", "created_at", "updated_at"],
            },
            "table:orders": {
                "entity_type": "table",
                "name": "orders",
                "columns": ["order_id", "customer_id", "amount"],
            },
        }

        relationships = list(await strategy.discover([], entity_data, DiscoveryConfig()))

        # Should find users_v1 - users_v2 similarity
        similar = [r for r in relationships
                  if "users_v1" in r.source_entity_id
                  and "users_v2" in r.target_entity_id]

        assert len(similar) == 1
        assert similar[0].confidence >= 0.7

    def test_ignores_metadata_columns(self):
        """Test that metadata columns are ignored in comparison."""
        strategy = StructuralSimilarityStrategy(min_similarity=0.8)

        entity_data = {
            "table:a": {
                "entity_type": "table",
                "columns": ["id", "name", "_metadata", "_ingested_at"],
            },
            "table:b": {
                "entity_type": "table",
                "columns": ["id", "name", "created_at", "updated_at"],
            },
        }

        # Similarity should be based on [id, name] only
        # Jaccard: 2/2 = 1.0 (after filtering)
        relationships = list(await strategy.discover([], entity_data, DiscoveryConfig()))

        assert len(relationships) == 1


class TestUsagePreferenceStrategy:
    def test_discovers_preference(self):
        """Test discovery of table preferences."""
        strategy = UsagePreferenceStrategy(
            preference_threshold=1.5,
            min_total_accesses=3
        )

        events = [
            # dim_customers used 10 times
            *[UsageEvent(
                event_id=f"dim_{i}",
                event_type="query",
                timestamp=datetime.utcnow(),
                entity_ids=["table:dim_customers"],
                user_id=f"user_{i % 3}"
            ) for i in range(10)],
            # raw_customers used 3 times
            *[UsageEvent(
                event_id=f"raw_{i}",
                event_type="query",
                timestamp=datetime.utcnow(),
                entity_ids=["table:raw_customers"],
                user_id="user_1"
            ) for i in range(3)],
        ]

        entity_data = {
            "table:dim_customers": {"entity_type": "table", "name": "dim_customers"},
            "table:raw_customers": {"entity_type": "table", "name": "raw_customers"},
        }

        relationships = list(await strategy.discover(events, entity_data, DiscoveryConfig()))

        # dim_customers should be preferred over raw_customers
        preferred = [r for r in relationships
                    if r.relationship_type == DiscoveredRelationshipType.PREFERRED_OVER]

        assert len(preferred) == 1
        assert "dim_customers" in preferred[0].source_entity_id
        assert "raw_customers" in preferred[0].target_entity_id
```

### 8.2 Integration Tests

```python
# tests/integration/test_discovery_integration.py

class TestRelationshipDiscoveryEngine:
    @pytest.fixture
    def discovery_engine(self, neo4j_adapter):
        """Create discovery engine with test configuration."""
        config = DiscoveryConfig(
            min_confidence=0.5,
            co_occurrence_min_support=2,
        )
        engine = RelationshipDiscoveryEngine(neo4j_adapter, config)
        engine.add_collector(SchemaCollector(neo4j_adapter))
        engine.add_strategy(CoOccurrenceStrategy())
        engine.add_strategy(StructuralSimilarityStrategy())
        return engine

    @pytest.mark.asyncio
    async def test_full_discovery_pipeline(self, discovery_engine, neo4j_adapter):
        """Test complete discovery pipeline."""
        # Create test entities
        tables = [
            create_entity(id="table:orders", name="orders", columns=["id", "customer_id"]),
            create_entity(id="table:customers", name="customers", columns=["id", "name"]),
            create_entity(id="table:users", name="users", columns=["id", "name", "email"]),
            create_entity(id="table:users_v2", name="users_v2", columns=["id", "name", "email", "phone"]),
        ]

        for table in tables:
            await neo4j_adapter.create_entity(table)

        # Run discovery
        result = await discovery_engine.discover(
            entity_types=["table"],
            dry_run=False
        )

        # Verify results
        assert result.relationships_discovered > 0
        assert "structurally_similar" in result.discoveries_by_type

        # Check relationships created in graph
        rels = await neo4j_adapter.execute_query("""
            MATCH ()-[r:STRUCTURALLY_SIMILAR]-()
            RETURN count(r) as count
        """)

        assert rels[0]["count"] > 0
```

---

## 9. Implementation Plan

### 9.1 Phase 13.1: Core Infrastructure (12 hours)

| Task | Hours | Deliverable |
|------|-------|-------------|
| Create discovery package structure | 1 | `knowledge_extraction/discovery/` |
| Implement base interfaces | 3 | `base.py` for collectors, strategies |
| Implement configuration | 2 | `config.py` with DiscoveryConfig |
| Implement RelationshipDiscoveryEngine | 4 | Main orchestration engine |
| Unit tests for core | 2 | 15+ tests |

### 9.2 Phase 13.2: Data Collectors (8 hours)

| Task | Hours | Deliverable |
|------|-------|-------------|
| Schema collector | 2 | `schema_collector.py` |
| Query log collector (mock) | 3 | `query_log_collector.py` |
| Usage metrics collector | 2 | `usage_metrics_collector.py` |
| Unit tests | 1 | 8+ tests |

### 9.3 Phase 13.3: Discovery Strategies (16 hours)

| Task | Hours | Deliverable |
|------|-------|-------------|
| Co-occurrence strategy | 4 | `co_occurrence.py` |
| Structural similarity strategy | 4 | `structural_similarity.py` |
| Join analysis strategy | 3 | `join_analysis.py` |
| Usage preference strategy | 3 | `usage_preference.py` |
| Pattern matching strategy | 2 | `pattern_matching.py` |

### 9.4 Phase 13.4: Scoring & Evidence (6 hours)

| Task | Hours | Deliverable |
|------|-------|-------------|
| Frequency scorer | 2 | `frequency_scorer.py` |
| Recency scorer | 2 | `recency_scorer.py` |
| Composite scorer | 2 | `composite_scorer.py` |

### 9.5 Phase 13.5: Integration & Testing (8 hours)

| Task | Hours | Deliverable |
|------|-------|-------------|
| Unit tests for strategies | 3 | 25+ tests |
| Integration tests | 3 | 10+ tests |
| Documentation & README | 2 | Full documentation |

### 9.6 Total Estimated Effort

| Phase | Hours |
|-------|-------|
| 13.1 Core Infrastructure | 12 |
| 13.2 Data Collectors | 8 |
| 13.3 Discovery Strategies | 16 |
| 13.4 Scoring & Evidence | 6 |
| 13.5 Integration & Testing | 8 |
| **Total** | **50 hours** |

---

## 10. Success Criteria

### 10.1 Functional Criteria

- [ ] Discovery engine can process 10,000+ entities
- [ ] All core strategies implemented (co-occurrence, structural, preference, pattern)
- [ ] Discovered relationships created with confidence scores and evidence
- [ ] Dry run mode for testing without modifications
- [ ] Incremental discovery for new events

### 10.2 Performance Criteria

| Operation | Target | Condition |
|-----------|--------|-----------|
| Full discovery (1000 entities) | <60s | With default strategies |
| Incremental discovery | <10s | New events since last run |
| Strategy execution | <100ms | Per entity pair |

### 10.3 Quality Criteria

- [ ] >80% code coverage
- [ ] All unit tests passing
- [ ] All integration tests passing
- [ ] Configurable thresholds for all strategies
- [ ] Comprehensive evidence for each discovery

---

## 11. Dependencies

### 11.1 Python Packages

```toml
# No new packages required
# Uses existing: rapidfuzz (from Phase 12), networkx (if needed)
```

### 11.2 Existing Components

| Component | Purpose | Location |
|-----------|---------|----------|
| Neo4jAdapter | Store discovered relationships | `storage/neo4j_adapter.py` |
| AsyncNeo4jAdapter | Async storage operations | `storage/neo4j_adapter.py` |
| ExtractedEntity | Entity data model | `core/models.py` |
| RelationshipType | Extend with new types | `core/models.py` |
| EntityResolutionEngine | Provides SAME_AS foundation | `resolution/engine.py` |

---

## 12. Risks and Mitigations

| Risk | Impact | Probability | Mitigation |
|------|--------|-------------|------------|
| **No query logs available** | High | Medium | Start with structural strategies, add usage later |
| **False positives** | Medium | Medium | Confidence thresholds, evidence requirements |
| **Performance issues** | Medium | Low | Blocking, sampling, incremental processing |
| **Over-connection** | Low | Medium | Max relationships per entity, priority filtering |

---

## 13. Future Enhancements

### Phase 14: Advanced Discovery

- **Statistical correlation** (requires data profiling)
- **Temporal relationship discovery**
- **ML-based pattern detection**

### Phase 15: Active Learning

- Human feedback for discovery validation
- Automated threshold tuning
- Custom strategy learning

---

**Document History**

| Version | Date | Author | Changes |
|---------|------|--------|---------|
| 1.0 | 2025-12-16 | Knowledge Extraction Team | Initial TDD |
