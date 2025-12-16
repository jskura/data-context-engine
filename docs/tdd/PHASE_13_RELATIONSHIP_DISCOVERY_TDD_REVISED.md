# Phase 13: Relationship Discovery Engine - Revised TDD

**Component**: Relationship Discovery Engine
**Author**: Knowledge Extraction Team
**Date**: 2025-12-16
**Status**: Revised after Critical Analysis
**Version**: 2.0

---

## Revision Summary

This document represents the revised TDD after critical analysis. Key changes:

1. **Reduced Scope**: From 5+ strategies to 3 MVP strategies
2. **Simplified Relationship Types**: From 8 types to 4 core types
3. **Optional Query Logs**: Structural strategies work without query data
4. **Added Missing Infrastructure**: Deduplication, lifecycle, blocking
5. **Removed Infeasible Features**: Statistical correlation, temporal relationships

---

## 1. Revised Scope: MVP vs Future

### Phase 13 MVP (This Implementation)

| Component | Description | Data Required |
|-----------|-------------|---------------|
| **StructuralSimilarityStrategy** | Find tables with similar schemas | Graph only |
| **PatternMatchingStrategy** | Find tables following naming conventions | Graph only |
| **CoOccurrenceStrategy** | Find tables queried together | Query logs (optional) |

### Phase 13b (Future Enhancement)

| Component | Description | Why Deferred |
|-----------|-------------|--------------|
| JoinAnalysisStrategy | Analyze join patterns | Requires SQL parsing complexity |
| UsagePreferenceStrategy | Find preferred tables | Requires more usage infrastructure |
| StatisticalCorrelationStrategy | Find correlated columns | Requires data profiling capability |
| TemporalRelationshipStrategy | Time-based patterns | Unclear definition, overlaps with co-occurrence |

---

## 2. Revised Relationship Types

### MVP Relationship Types (4)

```python
class DiscoveredRelationshipType(Enum):
    """Relationship types discoverable in Phase 13 MVP."""

    # Structural equivalence (symmetric)
    SIMILAR_TO = "similar_to"
    # Consolidates: STRUCTURALLY_SIMILAR, SUBSTITUTABLE_FOR

    # Usage correlation (symmetric)
    USED_WITH = "used_with"
    # Consolidates: QUERIED_TOGETHER, JOINED_ON

    # Naming pattern membership (symmetric)
    FOLLOWS_PATTERN = "follows_pattern"

    # Directional preference (asymmetric)
    PREFERRED_OVER = "preferred_over"
```

### Relationship Properties

```python
@dataclass
class DiscoveredRelationshipProperties:
    """Standard properties for all discovered relationships."""

    # Core properties
    confidence: float  # 0.0 to 1.0
    discovery_strategy: str  # Strategy that created this
    evidence: List[Dict]  # Supporting evidence

    # Lifecycle properties
    created_at: datetime
    updated_at: datetime
    validated_count: int = 0  # Times pattern was confirmed
    last_validated_at: Optional[datetime] = None

    # Metadata
    is_active: bool = True  # Soft delete flag
    version: int = 1  # For tracking updates
```

---

## 3. Revised Architecture

### 3.1 Component Structure (Simplified)

```
knowledge_extraction/
└── discovery/                           # Phase 13
    ├── __init__.py                      # Package exports
    ├── engine.py                        # RelationshipDiscoveryEngine
    ├── config.py                        # DiscoveryConfig
    ├── models.py                        # DiscoveredRelationship, Evidence
    │
    ├── collectors/                      # Data collection
    │   ├── __init__.py
    │   ├── base.py                      # DataCollector interface
    │   ├── schema_collector.py          # Collect from graph (MVP)
    │   └── query_log_collector.py       # Collect query logs (optional)
    │
    ├── strategies/                      # Discovery strategies
    │   ├── __init__.py
    │   ├── base.py                      # DiscoveryStrategy interface
    │   ├── structural_similarity.py     # MVP: Schema comparison
    │   ├── pattern_matching.py          # MVP: Naming patterns
    │   └── co_occurrence.py             # MVP: Query co-occurrence (optional)
    │
    └── blocking/                        # Candidate reduction
        ├── __init__.py
        ├── base.py                      # BlockingStrategy interface
        ├── dataset_blocking.py          # Block by dataset
        └── entity_type_blocking.py      # Block by entity type
```

### 3.2 Blocking Strategies for Performance

**Critical Addition**: Blocking is essential for O(n²) reduction.

```python
# discovery/blocking/base.py
from abc import ABC, abstractmethod
from typing import Dict, List, Iterator, Tuple

class DiscoveryBlockingStrategy(ABC):
    """
    Blocking strategy for discovery.

    Reduces pairwise comparisons by grouping entities
    that are candidates for relationship discovery.
    """

    @abstractmethod
    def get_block_key(self, entity_id: str, entity_data: Dict) -> Optional[str]:
        """Generate block key for an entity."""
        pass

    def generate_candidate_pairs(
        self,
        entity_data: Dict[str, Dict]
    ) -> Iterator[Tuple[str, str]]:
        """Generate candidate pairs within blocks."""
        # Group by block key
        blocks: Dict[str, List[str]] = defaultdict(list)
        for eid, data in entity_data.items():
            key = self.get_block_key(eid, data)
            if key:
                blocks[key].append(eid)

        # Generate pairs within blocks
        for block_entities in blocks.values():
            for i, eid1 in enumerate(block_entities):
                for eid2 in block_entities[i+1:]:
                    yield (eid1, eid2)


# discovery/blocking/dataset_blocking.py
class DatasetBlockingStrategy(DiscoveryBlockingStrategy):
    """
    Block entities by project + dataset.

    Only compare entities in the same dataset,
    which dramatically reduces comparisons.
    """

    def get_block_key(self, entity_id: str, entity_data: Dict) -> Optional[str]:
        project = entity_data.get("project_id", "")
        dataset = entity_data.get("dataset_id", "")

        if project and dataset:
            return f"{project}.{dataset}"
        return None


# discovery/blocking/entity_type_blocking.py
class EntityTypeBlockingStrategy(DiscoveryBlockingStrategy):
    """
    Block entities by type.

    Only compare tables to tables, views to views, etc.
    """

    def __init__(self, allowed_pairs: List[Tuple[str, str]] = None):
        # Default: same type only
        self.allowed_pairs = allowed_pairs or [
            ("table", "table"),
            ("view", "view"),
            ("dbt_model", "dbt_model"),
            ("table", "dbt_model"),  # Cross-type allowed
            ("view", "dbt_model"),
        ]

    def get_block_key(self, entity_id: str, entity_data: Dict) -> Optional[str]:
        entity_type = entity_data.get("entity_type", "")
        # Simple blocking by type
        return entity_type
```

---

## 4. Revised Strategies

### 4.1 Structural Similarity (MVP)

**Changes from original TDD**:
- Added blocking integration
- Added configurable limits
- Added deduplication check

```python
# discovery/strategies/structural_similarity.py
from typing import Set, Dict, List, Iterator, Optional
from dataclasses import dataclass

@dataclass
class StructuralSimilarityConfig:
    """Configuration for structural similarity strategy."""
    min_similarity: float = 0.7
    max_results_per_entity: int = 10
    ignore_columns: Set[str] = field(default_factory=lambda: {
        "_metadata", "_ingested_at", "created_at", "updated_at",
        "etl_timestamp", "_loaded_at", "_row_id"
    })
    consider_column_types: bool = False  # MVP: name only
    min_columns: int = 3  # Skip entities with too few columns


class StructuralSimilarityStrategy(DiscoveryStrategy):
    """
    Discover SIMILAR_TO relationships based on schema structure.

    MVP Implementation:
    - Jaccard similarity on normalized column names
    - Dataset-based blocking for performance
    - Configurable limits per entity
    """

    def __init__(self, config: StructuralSimilarityConfig = None):
        self.config = config or StructuralSimilarityConfig()
        self.blocking = DatasetBlockingStrategy()

    @property
    def name(self) -> str:
        return "structural_similarity"

    @property
    def relationship_types(self) -> List[DiscoveredRelationshipType]:
        return [DiscoveredRelationshipType.SIMILAR_TO]

    async def discover(
        self,
        usage_events: List[UsageEvent],  # Not used
        entity_data: Dict[str, Dict],
        config: DiscoveryConfig,
    ) -> Iterator[DiscoveredRelationship]:
        # Filter to entities with sufficient columns
        eligible = {
            eid: data for eid, data in entity_data.items()
            if self._has_sufficient_columns(data)
        }

        # Track results per entity (for limiting)
        results_per_entity: Dict[str, int] = defaultdict(int)

        # Generate candidate pairs using blocking
        for eid1, eid2 in self.blocking.generate_candidate_pairs(eligible):
            # Check limits
            if (results_per_entity[eid1] >= self.config.max_results_per_entity or
                results_per_entity[eid2] >= self.config.max_results_per_entity):
                continue

            # Calculate similarity
            similarity = self._calculate_similarity(
                eligible[eid1], eligible[eid2]
            )

            if similarity >= self.config.min_similarity:
                results_per_entity[eid1] += 1
                results_per_entity[eid2] += 1

                yield DiscoveredRelationship(
                    source_entity_id=eid1,
                    target_entity_id=eid2,
                    relationship_type=DiscoveredRelationshipType.SIMILAR_TO,
                    confidence=similarity,
                    evidence=[DiscoveryEvidence(
                        evidence_type="structural_similarity",
                        score=similarity,
                        details=f"Schema similarity: {similarity:.1%}",
                        raw_data=self._get_similarity_details(
                            eligible[eid1], eligible[eid2]
                        )
                    )],
                    metadata={
                        "discovery_strategy": self.name,
                        "similarity_type": "column_jaccard",
                    },
                    is_directed=False,
                )

    def _has_sufficient_columns(self, data: Dict) -> bool:
        """Check if entity has enough columns for comparison."""
        columns = self._get_columns(data)
        return len(columns) >= self.config.min_columns

    def _get_columns(self, data: Dict) -> Set[str]:
        """Extract and normalize column names."""
        columns = data.get("columns", [])
        if not columns:
            columns = data.get("properties", {}).get("columns", [])

        normalized = set()
        for col in columns:
            name = col.get("name", col) if isinstance(col, dict) else str(col)
            name = name.lower().strip()
            if name and name not in self.config.ignore_columns:
                normalized.add(name)

        return normalized

    def _calculate_similarity(self, data1: Dict, data2: Dict) -> float:
        """Calculate Jaccard similarity on columns."""
        cols1 = self._get_columns(data1)
        cols2 = self._get_columns(data2)

        if not cols1 or not cols2:
            return 0.0

        intersection = cols1 & cols2
        union = cols1 | cols2

        return len(intersection) / len(union) if union else 0.0

    def _get_similarity_details(self, data1: Dict, data2: Dict) -> Dict:
        """Get detailed similarity information for evidence."""
        cols1 = self._get_columns(data1)
        cols2 = self._get_columns(data2)

        return {
            "columns1": list(cols1),
            "columns2": list(cols2),
            "common_columns": list(cols1 & cols2),
            "only_in_1": list(cols1 - cols2),
            "only_in_2": list(cols2 - cols1),
        }
```

### 4.2 Pattern Matching (MVP)

**Changes from original TDD**:
- Added more patterns
- Clearer pattern documentation
- Added pattern metadata to relationships

```python
# discovery/strategies/pattern_matching.py
import re
from typing import List, Dict, Iterator, Tuple
from dataclasses import dataclass, field

@dataclass
class NamingPattern:
    """A naming pattern definition."""
    name: str
    description: str
    regex: str
    layer: str  # "staging", "intermediate", "mart", etc.

# Predefined patterns
DEFAULT_PATTERNS = [
    NamingPattern("dbt_staging", "dbt staging models", r"^stg_(\w+)$", "staging"),
    NamingPattern("dbt_intermediate", "dbt intermediate models", r"^int_(\w+)$", "intermediate"),
    NamingPattern("dbt_dimension", "dbt dimension tables", r"^dim_(\w+)$", "mart"),
    NamingPattern("dbt_fact", "dbt fact tables", r"^fct_(\w+)$", "mart"),
    NamingPattern("raw_tables", "Raw/source tables", r"^(raw|src)_(\w+)$", "raw"),
    NamingPattern("mart_tables", "Mart tables", r"^mart_(\w+)$", "mart"),
    NamingPattern("snapshot_tables", "Snapshot tables", r"^snap_(\w+)$", "snapshot"),
    NamingPattern("versioned_tables", "Versioned tables", r"^(\w+)_v(\d+)$", "versioned"),
]


class PatternMatchingStrategy(DiscoveryStrategy):
    """
    Discover FOLLOWS_PATTERN relationships.

    MVP Implementation:
    - Match entities against predefined naming patterns
    - Group entities by pattern
    - Create relationships between pattern members
    """

    def __init__(
        self,
        patterns: List[NamingPattern] = None,
        min_pattern_members: int = 2,
    ):
        self.patterns = patterns or DEFAULT_PATTERNS
        self.min_pattern_members = min_pattern_members

    @property
    def name(self) -> str:
        return "pattern_matching"

    @property
    def relationship_types(self) -> List[DiscoveredRelationshipType]:
        return [DiscoveredRelationshipType.FOLLOWS_PATTERN]

    async def discover(
        self,
        usage_events: List[UsageEvent],  # Not used
        entity_data: Dict[str, Dict],
        config: DiscoveryConfig,
    ) -> Iterator[DiscoveredRelationship]:
        # Match entities to patterns
        pattern_groups: Dict[str, List[Tuple[str, NamingPattern]]] = defaultdict(list)

        for eid, data in entity_data.items():
            name = data.get("name", "")

            for pattern in self.patterns:
                if re.match(pattern.regex, name, re.IGNORECASE):
                    pattern_groups[pattern.name].append((eid, pattern))
                    break  # Only match first pattern

        # Generate relationships within groups
        for pattern_name, members in pattern_groups.items():
            if len(members) < self.min_pattern_members:
                continue

            pattern = members[0][1]  # Get pattern details
            entity_ids = [eid for eid, _ in members]

            # Create relationships between all members
            for i, eid1 in enumerate(entity_ids):
                for eid2 in entity_ids[i+1:]:
                    yield DiscoveredRelationship(
                        source_entity_id=eid1,
                        target_entity_id=eid2,
                        relationship_type=DiscoveredRelationshipType.FOLLOWS_PATTERN,
                        confidence=0.95,  # High confidence for pattern match
                        evidence=[DiscoveryEvidence(
                            evidence_type="pattern_match",
                            score=0.95,
                            details=f"Both follow '{pattern_name}' pattern ({pattern.description})",
                            raw_data={
                                "pattern_name": pattern_name,
                                "pattern_regex": pattern.regex,
                                "pattern_layer": pattern.layer,
                                "group_size": len(entity_ids),
                            }
                        )],
                        metadata={
                            "discovery_strategy": self.name,
                            "pattern_name": pattern_name,
                            "pattern_layer": pattern.layer,
                        },
                        is_directed=False,
                    )
```

### 4.3 Co-Occurrence Strategy (Optional)

**Changes from original TDD**:
- Marked as optional (graceful degradation if no query logs)
- Simplified implementation
- Added clear data requirements

```python
# discovery/strategies/co_occurrence.py
from collections import defaultdict
from itertools import combinations
from typing import List, Dict, Iterator
from datetime import datetime, timedelta

class CoOccurrenceStrategy(DiscoveryStrategy):
    """
    Discover USED_WITH relationships based on query co-occurrence.

    OPTIONAL STRATEGY: Only runs if query log data is available.

    If no query logs are provided, this strategy will yield no results
    but will not fail.
    """

    def __init__(
        self,
        min_support: int = 5,
        min_confidence: float = 0.3,
        time_decay_days: int = 30,
    ):
        self.min_support = min_support
        self.min_confidence = min_confidence
        self.time_decay_days = time_decay_days

    @property
    def name(self) -> str:
        return "co_occurrence"

    @property
    def relationship_types(self) -> List[DiscoveredRelationshipType]:
        return [DiscoveredRelationshipType.USED_WITH]

    @property
    def requires_usage_data(self) -> bool:
        """Indicates this strategy needs usage events."""
        return True

    async def discover(
        self,
        usage_events: List[UsageEvent],
        entity_data: Dict[str, Dict],
        config: DiscoveryConfig,
    ) -> Iterator[DiscoveredRelationship]:
        # Graceful degradation: no events = no results
        if not usage_events:
            return

        # Filter to query events
        query_events = [e for e in usage_events if e.event_type == "query"]
        if not query_events:
            return

        # Count occurrences
        entity_counts: Dict[str, float] = defaultdict(float)
        pair_counts: Dict[Tuple[str, str], float] = defaultdict(float)

        table_types = {"table", "view", "dbt_model"}

        for event in query_events:
            # Apply time decay
            weight = self._calculate_time_weight(event.timestamp)

            # Get table-like entities from event
            tables = [
                eid for eid in event.entity_ids
                if entity_data.get(eid, {}).get("entity_type") in table_types
            ]

            # Count individual occurrences
            for table in tables:
                entity_counts[table] += weight

            # Count pair co-occurrences
            for t1, t2 in combinations(sorted(tables), 2):
                pair_counts[(t1, t2)] += weight

        # Generate relationships
        for (t1, t2), count in pair_counts.items():
            if count < self.min_support:
                continue

            # Calculate confidence
            max_individual = max(entity_counts[t1], entity_counts[t2])
            confidence = count / max_individual if max_individual else 0

            if confidence < self.min_confidence:
                continue

            yield DiscoveredRelationship(
                source_entity_id=t1,
                target_entity_id=t2,
                relationship_type=DiscoveredRelationshipType.USED_WITH,
                confidence=min(confidence, 1.0),
                evidence=[DiscoveryEvidence(
                    evidence_type="co_occurrence",
                    score=confidence,
                    details=f"Co-occurred in {count:.0f} queries",
                    raw_data={
                        "co_occurrence_count": count,
                        "entity1_count": entity_counts[t1],
                        "entity2_count": entity_counts[t2],
                        "time_window_days": self.time_decay_days,
                    }
                )],
                metadata={
                    "discovery_strategy": self.name,
                },
                is_directed=False,
            )

    def _calculate_time_weight(self, timestamp: datetime) -> float:
        """Apply exponential time decay."""
        days_ago = (datetime.utcnow() - timestamp).days
        if days_ago <= 0:
            return 1.0
        return 0.5 ** (days_ago / self.time_decay_days)
```

---

## 5. Deduplication and Lifecycle

**Critical Addition**: Handle existing relationships and lifecycle.

```python
# discovery/engine.py (additions)

class RelationshipDiscoveryEngine:
    """Main discovery engine with deduplication and lifecycle management."""

    async def _store_relationship(
        self,
        relationship: DiscoveredRelationship,
        dry_run: bool = False,
    ) -> bool:
        """
        Store a discovered relationship with deduplication.

        Returns True if relationship was created/updated, False if skipped.
        """
        # Check for existing relationship
        existing = await self._get_existing_relationship(
            relationship.source_entity_id,
            relationship.target_entity_id,
            relationship.relationship_type,
        )

        if existing:
            # Update if new confidence is higher
            if relationship.confidence > existing.get("confidence", 0):
                if not dry_run:
                    await self._update_relationship(
                        relationship,
                        existing_version=existing.get("version", 1)
                    )
                return True
            else:
                # Just validate (increment validation count)
                if not dry_run:
                    await self._validate_relationship(existing)
                return False
        else:
            # Create new
            if not dry_run:
                await self._create_relationship(relationship)
            return True

    async def _get_existing_relationship(
        self,
        source_id: str,
        target_id: str,
        rel_type: DiscoveredRelationshipType,
    ) -> Optional[Dict]:
        """Check if relationship already exists."""
        cypher = """
        MATCH (a:Entity {canonical_id: $source_id})
              -[r]-
              (b:Entity {canonical_id: $target_id})
        WHERE type(r) = $rel_type
          AND r.discovery_strategy IS NOT NULL
        RETURN r.confidence as confidence,
               r.version as version,
               r.validated_count as validated_count,
               id(r) as rel_id
        LIMIT 1
        """
        results = await self.storage.execute_query(cypher, {
            "source_id": source_id,
            "target_id": target_id,
            "rel_type": rel_type.value.upper(),
        })
        return results[0] if results else None

    async def _create_relationship(
        self,
        relationship: DiscoveredRelationship,
    ) -> None:
        """Create new discovered relationship."""
        cypher = """
        MATCH (a:Entity {canonical_id: $source_id})
        MATCH (b:Entity {canonical_id: $target_id})
        CREATE (a)-[r:$rel_type]->(b)
        SET r.confidence = $confidence,
            r.discovery_strategy = $strategy,
            r.evidence = $evidence,
            r.created_at = datetime(),
            r.updated_at = datetime(),
            r.validated_count = 1,
            r.last_validated_at = datetime(),
            r.is_active = true,
            r.version = 1
        """
        # Note: Actual implementation would parameterize rel_type differently
        await self.storage.execute_query(cypher, {
            "source_id": relationship.source_entity_id,
            "target_id": relationship.target_entity_id,
            "rel_type": relationship.relationship_type.value.upper(),
            "confidence": relationship.confidence,
            "strategy": relationship.metadata.get("discovery_strategy", "unknown"),
            "evidence": json.dumps([asdict(e) for e in relationship.evidence]),
        })

    async def _update_relationship(
        self,
        relationship: DiscoveredRelationship,
        existing_version: int,
    ) -> None:
        """Update existing relationship with higher confidence."""
        cypher = """
        MATCH (a:Entity {canonical_id: $source_id})
              -[r]-
              (b:Entity {canonical_id: $target_id})
        WHERE type(r) = $rel_type
          AND r.discovery_strategy IS NOT NULL
        SET r.confidence = $confidence,
            r.evidence = $evidence,
            r.updated_at = datetime(),
            r.validated_count = r.validated_count + 1,
            r.last_validated_at = datetime(),
            r.version = $new_version
        """
        await self.storage.execute_query(cypher, {
            "source_id": relationship.source_entity_id,
            "target_id": relationship.target_entity_id,
            "rel_type": relationship.relationship_type.value.upper(),
            "confidence": relationship.confidence,
            "evidence": json.dumps([asdict(e) for e in relationship.evidence]),
            "new_version": existing_version + 1,
        })

    async def _validate_relationship(self, existing: Dict) -> None:
        """Increment validation count for confirmed relationship."""
        cypher = """
        MATCH ()-[r]->()
        WHERE id(r) = $rel_id
        SET r.validated_count = r.validated_count + 1,
            r.last_validated_at = datetime()
        """
        await self.storage.execute_query(cypher, {"rel_id": existing["rel_id"]})
```

---

## 6. Revised Implementation Plan

### Phase 13.1: Core Infrastructure (8 hours)

| Task | Hours | Deliverable |
|------|-------|-------------|
| Create discovery package structure | 1 | `knowledge_extraction/discovery/` |
| Implement models (DiscoveredRelationship, Evidence) | 2 | `models.py` |
| Implement DiscoveryConfig | 1 | `config.py` |
| Implement RelationshipDiscoveryEngine | 3 | `engine.py` with dedup logic |
| Create README for discovery package | 1 | `discovery/README.md` |

### Phase 13.2: Blocking Strategies (4 hours)

| Task | Hours | Deliverable |
|------|-------|-------------|
| Implement base blocking interface | 1 | `blocking/base.py` |
| Implement DatasetBlocking | 1 | `blocking/dataset_blocking.py` |
| Implement EntityTypeBlocking | 1 | `blocking/entity_type_blocking.py` |
| Unit tests for blocking | 1 | 8+ tests |

### Phase 13.3: Discovery Strategies (12 hours)

| Task | Hours | Deliverable |
|------|-------|-------------|
| Implement StructuralSimilarityStrategy | 4 | `strategies/structural_similarity.py` |
| Implement PatternMatchingStrategy | 3 | `strategies/pattern_matching.py` |
| Implement CoOccurrenceStrategy | 3 | `strategies/co_occurrence.py` |
| Unit tests for strategies | 2 | 20+ tests |

### Phase 13.4: Collectors (4 hours)

| Task | Hours | Deliverable |
|------|-------|-------------|
| Implement SchemaCollector | 2 | `collectors/schema_collector.py` |
| Implement MockQueryLogCollector (for testing) | 2 | `collectors/query_log_collector.py` |

### Phase 13.5: Integration & Testing (8 hours)

| Task | Hours | Deliverable |
|------|-------|-------------|
| Integration tests | 4 | 12+ tests |
| Documentation | 2 | README, docstrings |
| Update IMPLEMENTATION_PLAN.md | 1 | Phase 13 documented |
| Git commit and cleanup | 1 | Clean commit |

### Revised Total Estimate

| Phase | Hours |
|-------|-------|
| 13.1 Core Infrastructure | 8 |
| 13.2 Blocking Strategies | 4 |
| 13.3 Discovery Strategies | 12 |
| 13.4 Collectors | 4 |
| 13.5 Integration & Testing | 8 |
| **Total** | **36 hours** |

*Reduced from 50 hours by removing deferred features*

---

## 7. Revised Success Criteria

### Functional Criteria

- [ ] Discovery engine runs without errors on 10,000+ entities
- [ ] StructuralSimilarityStrategy finds similar tables (graph-only)
- [ ] PatternMatchingStrategy finds pattern groups (graph-only)
- [ ] CoOccurrenceStrategy works when query logs provided (optional)
- [ ] Deduplication prevents duplicate relationships
- [ ] Lifecycle management (created_at, validated_count) works

### Performance Criteria

| Operation | Target | Condition |
|-----------|--------|-----------|
| Full discovery (1000 entities) | <30s | With blocking |
| Structural similarity (1000 entities) | <20s | Dataset blocking |
| Pattern matching (1000 entities) | <5s | Linear scan |

### Quality Criteria

- [ ] >80% code coverage
- [ ] All unit tests passing (40+ tests)
- [ ] All integration tests passing (12+ tests)
- [ ] No false positive rate testing (deferred)
- [ ] Documentation complete

---

## 8. Files to Create

| File | Purpose | LOC Estimate |
|------|---------|--------------|
| `discovery/__init__.py` | Package exports | 30 |
| `discovery/engine.py` | Main engine | 250 |
| `discovery/config.py` | Configuration | 60 |
| `discovery/models.py` | Data models | 80 |
| `discovery/README.md` | Documentation | 100 |
| `discovery/blocking/__init__.py` | Exports | 10 |
| `discovery/blocking/base.py` | Interface | 50 |
| `discovery/blocking/dataset_blocking.py` | Implementation | 40 |
| `discovery/blocking/entity_type_blocking.py` | Implementation | 50 |
| `discovery/collectors/__init__.py` | Exports | 10 |
| `discovery/collectors/base.py` | Interface | 40 |
| `discovery/collectors/schema_collector.py` | Implementation | 60 |
| `discovery/collectors/query_log_collector.py` | Implementation | 80 |
| `discovery/strategies/__init__.py` | Exports | 15 |
| `discovery/strategies/base.py` | Interface | 60 |
| `discovery/strategies/structural_similarity.py` | Implementation | 150 |
| `discovery/strategies/pattern_matching.py` | Implementation | 120 |
| `discovery/strategies/co_occurrence.py` | Implementation | 100 |
| `tests/unit/discovery/test_blocking.py` | Tests | 100 |
| `tests/unit/discovery/test_strategies.py` | Tests | 250 |
| `tests/unit/discovery/test_engine.py` | Tests | 150 |
| `tests/integration/test_discovery_integration.py` | Tests | 200 |
| **Total** | | **~2000 LOC** |

---

## 9. Conclusion

This revised TDD addresses the concerns from critical analysis:

1. **Reduced scope** to 3 strategies, 4 relationship types
2. **Added blocking** for O(n²) performance
3. **Added deduplication** and lifecycle management
4. **Made query logs optional** with graceful degradation
5. **Removed infeasible features** (statistical correlation, temporal)

The implementation is now more focused, achievable, and provides clear value with graph-only strategies.

---

**Document History**

| Version | Date | Author | Changes |
|---------|------|--------|---------|
| 1.0 | 2025-12-16 | Knowledge Extraction Team | Initial TDD |
| 2.0 | 2025-12-16 | Knowledge Extraction Team | Revised after critical analysis |
