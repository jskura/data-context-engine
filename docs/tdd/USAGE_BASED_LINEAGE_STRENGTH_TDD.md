# Usage-Based Lineage Strength - Technical Design Document

**Status**: Ready for Implementation
**Created**: 2026-01-11
**Phase**: 2.4
**Estimated Effort**: 20-25 hours
**Dependencies**: BigQuery Usage Stats Extractor (Phase 2.3)
**Critical Analysis**: See `PHASE_2_REAL_DATA_CRITICAL_ANALYSIS.md`
**Priority**: P2 (implement after P1 items validate value)

---

## 1. Overview

### 1.1 Purpose
Weight lineage relationships based on actual usage patterns to:
- Strengthen frequently traversed paths
- Identify "implicit" lineage from query patterns
- Improve path recommendation quality
- Separate theoretical lineage from practical usage

### 1.2 Current State
- Lineage relationships exist from Dataplex, dbt, BigQuery view parsing
- All relationships have uniform strength (1.0)
- Path recommendations don't consider usage patterns
- No mechanism to discover implicit relationships

### 1.3 Target State
- Lineage relationships have usage-based strength scores
- New `USAGE_CORRELATION` relationships for implicit lineage
- Path recommendations incorporate usage patterns
- Clear explainability for strength values

### 1.4 Objectives
1. Calculate usage-based strength for existing lineage relationships
2. Discover implicit lineage from co-occurrence patterns
3. Implement strength decay over time
4. Provide explainability for all strength values
5. Enable A/B testing of different weighting formulas

---

## 2. Requirements

### 2.1 Functional Requirements

| ID | Requirement | Priority |
|----|-------------|----------|
| FR1 | Calculate usage strength for existing lineage relationships | P1 |
| FR2 | Discover new relationships from usage patterns | P1 |
| FR3 | Apply time decay to usage weights | P1 |
| FR4 | Provide explainability for strength values | P1 |
| FR5 | Support configurable weighting formulas | P2 |
| FR6 | Handle sparse usage data gracefully | P1 |
| FR7 | Distinguish relationship sources (explicit vs implicit) | P1 |
| FR8 | Update strengths incrementally | P2 |
| FR9 | Track confidence levels for all weights | P1 |
| FR10 | Support A/B testing of weighting strategies | P3 |

### 2.2 Non-Functional Requirements

| ID | Requirement | Target |
|----|-------------|--------|
| NFR1 | Strength calculation time (1000 relationships) | < 1 minute |
| NFR2 | Memory usage | < 500MB |
| NFR3 | Minimum usage threshold for adjustment | Configurable |
| NFR4 | Maximum strength change per update | ±0.5 |
| NFR5 | Decay half-life | 30 days default |

### 2.3 Strength Score Ranges

| Strength | Meaning |
|----------|---------|
| 1.0 | Explicit lineage + heavy usage |
| 0.7-0.9 | Explicit lineage + moderate usage |
| 0.5-0.7 | Explicit lineage + low/no usage |
| 0.3-0.5 | Implicit lineage (high confidence) |
| 0.1-0.3 | Implicit lineage (low confidence) |
| < 0.1 | Never reduce below this (keep visible) |

---

## 3. Architecture

### 3.1 Component Diagram

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                     Lineage Strength Calculator                              │
│                                                                              │
│  ┌──────────────────┐  ┌──────────────────┐  ┌──────────────────┐          │
│  │ Explicit Lineage │  │ Usage Stats      │  │ Co-occurrence    │          │
│  │ (existing)       │  │ (from Phase 2.3) │  │ Patterns         │          │
│  └────────┬─────────┘  └────────┬─────────┘  └────────┬─────────┘          │
│           │                     │                     │                     │
│           └─────────────────────┼─────────────────────┘                     │
│                                 ▼                                           │
│                    ┌─────────────────────────┐                              │
│                    │   Strength Calculator   │                              │
│                    │                         │                              │
│                    │  - Base strength (1.0)  │                              │
│                    │  - Usage adjustment     │                              │
│                    │  - Time decay           │                              │
│                    │  - Confidence scoring   │                              │
│                    └─────────────────────────┘                              │
│                                 │                                           │
│           ┌─────────────────────┼─────────────────────┐                     │
│           ▼                     ▼                     ▼                     │
│  ┌────────────────┐   ┌────────────────┐   ┌────────────────┐              │
│  │ Updated        │   │ New USAGE_     │   │ Strength       │              │
│  │ Relationships  │   │ CORRELATION    │   │ Explanation    │              │
│  │ (with strength)│   │ Relationships  │   │ Metadata       │              │
│  └────────────────┘   └────────────────┘   └────────────────┘              │
└─────────────────────────────────────────────────────────────────────────────┘
```

### 3.2 Strength Calculation Flow

```
Existing Lineage Relationship
         │
         ▼
    Is Usage Data Available?
         │
    ┌────┴────┐
    No        Yes
    │         │
    ▼         ▼
Use base   Calculate usage strength
strength     │
(0.5)        ├── Query count weight
             ├── User diversity weight
             ├── Recency weight
             └── Statistical significance
                      │
                      ▼
              Apply time decay
                      │
                      ▼
              Bound to [0.1, 1.0]
                      │
                      ▼
              Store with explanation
```

---

## 4. Detailed Design

### 4.1 Data Models

```python
# knowledge_extraction/lineage_strength/models.py

from pydantic import BaseModel, Field
from typing import Optional, List, Dict
from datetime import datetime
from enum import Enum

class LineageSource(str, Enum):
    DATAPLEX = "dataplex"      # Explicit from Dataplex Lineage API
    DBT = "dbt"                # Explicit from dbt refs
    VIEW_PARSING = "view"     # Explicit from view SQL parsing
    USAGE_CORRELATION = "usage"  # Implicit from usage patterns
    MANUAL = "manual"          # Manually specified

class StrengthExplanation(BaseModel):
    """Explanation for a strength value."""
    base_strength: float = Field(description="Initial strength before adjustments")
    base_source: LineageSource

    usage_adjustment: float = Field(default=0.0, description="Adjustment from usage")
    usage_queries: int = Field(default=0, description="Number of queries observed")
    usage_users: int = Field(default=0, description="Unique users observed")
    usage_window_days: int = Field(default=30)

    time_decay_factor: float = Field(default=1.0, description="Decay applied")

    confidence: float = Field(ge=0, le=1, description="Statistical confidence")

    final_strength: float = Field(ge=0.1, le=1.0)

    explanation_text: str = Field(description="Human-readable explanation")

class LineageStrengthConfig(BaseModel):
    """Configuration for strength calculation."""
    # Base strengths by source
    base_strength_explicit: float = 1.0
    base_strength_implicit: float = 0.3
    base_strength_unknown: float = 0.5

    # Usage adjustment parameters
    usage_weight: float = 0.4  # How much usage affects strength
    min_queries_for_adjustment: int = 10
    max_adjustment: float = 0.5  # Max change from base

    # Time decay
    decay_enabled: bool = True
    decay_half_life_days: int = 30

    # Implicit lineage discovery
    min_co_occurrence_for_implicit: int = 50
    min_confidence_for_implicit: float = 0.3

    # Bounds
    min_strength: float = 0.1  # Never go below
    max_strength: float = 1.0

class UsageStrengthUpdate(BaseModel):
    """Update to apply to a lineage relationship."""
    source_entity_id: str
    target_entity_id: str
    relationship_type: str

    new_strength: float
    previous_strength: Optional[float]

    explanation: StrengthExplanation

    updated_at: datetime = Field(default_factory=datetime.utcnow)

class ImplicitLineageDiscovery(BaseModel):
    """Discovered implicit lineage from usage patterns."""
    source_entity_id: str
    target_entity_id: str

    co_occurrence_count: int
    confidence: float

    # Evidence
    common_queries: int
    common_users: int
    common_join_columns: List[Dict[str, str]]

    suggested_strength: float
    explanation: str
```

### 4.2 Strength Calculator

```python
# knowledge_extraction/lineage_strength/calculator.py

import math
from typing import Optional, List, Iterator, Dict, Tuple
from datetime import datetime, timedelta
import logging

from .models import (
    LineageStrengthConfig, StrengthExplanation,
    UsageStrengthUpdate, ImplicitLineageDiscovery,
    LineageSource
)

logger = logging.getLogger(__name__)

class LineageStrengthCalculator:
    """Calculate usage-based lineage strength."""

    def __init__(self, config: LineageStrengthConfig = None):
        self.config = config or LineageStrengthConfig()

    def calculate_strength(
        self,
        base_source: LineageSource,
        usage_data: Optional[dict] = None
    ) -> StrengthExplanation:
        """
        Calculate strength for a lineage relationship.

        Args:
            base_source: Where the lineage comes from
            usage_data: Optional usage statistics dict with:
                - query_count: int
                - unique_users: int
                - last_query_date: datetime
                - co_occurrence_count: int (if comparing to another table)
        """
        # Determine base strength
        if base_source in (LineageSource.DATAPLEX, LineageSource.DBT, LineageSource.VIEW_PARSING):
            base_strength = self.config.base_strength_explicit
        elif base_source == LineageSource.USAGE_CORRELATION:
            base_strength = self.config.base_strength_implicit
        else:
            base_strength = self.config.base_strength_unknown

        # Initialize explanation
        explanation = StrengthExplanation(
            base_strength=base_strength,
            base_source=base_source,
            final_strength=base_strength,
            confidence=1.0 if usage_data is None else 0.5,
            explanation_text=""
        )

        # Apply usage adjustment if data available
        if usage_data and self._has_sufficient_usage(usage_data):
            usage_adj = self._calculate_usage_adjustment(usage_data)
            explanation.usage_adjustment = usage_adj
            explanation.usage_queries = usage_data.get("query_count", 0)
            explanation.usage_users = usage_data.get("unique_users", 0)
            explanation.usage_window_days = usage_data.get("window_days", 30)
            explanation.confidence = self._calculate_confidence(usage_data)

        # Apply time decay
        if self.config.decay_enabled and usage_data:
            last_query = usage_data.get("last_query_date")
            if last_query:
                decay = self._calculate_time_decay(last_query)
                explanation.time_decay_factor = decay

        # Calculate final strength
        final = base_strength + explanation.usage_adjustment
        final = final * explanation.time_decay_factor
        final = max(self.config.min_strength, min(self.config.max_strength, final))

        explanation.final_strength = round(final, 3)
        explanation.explanation_text = self._generate_explanation_text(explanation)

        return explanation

    def _has_sufficient_usage(self, usage_data: dict) -> bool:
        """Check if we have enough usage data to make adjustments."""
        query_count = usage_data.get("query_count", 0)
        return query_count >= self.config.min_queries_for_adjustment

    def _calculate_usage_adjustment(self, usage_data: dict) -> float:
        """
        Calculate usage-based adjustment.

        Formula:
        adjustment = weight * (log(queries) / log(max_expected)) * user_diversity_factor

        Bounded to [-max_adjustment, +max_adjustment]
        """
        query_count = usage_data.get("query_count", 0)
        unique_users = usage_data.get("unique_users", 0)

        if query_count < self.config.min_queries_for_adjustment:
            return 0.0

        # Query count factor (logarithmic scaling)
        # 10 queries = 0, 100 queries = 0.5, 1000 queries = 1.0
        query_factor = math.log10(query_count) / 3.0  # 1000 queries = 1.0
        query_factor = min(1.0, query_factor)

        # User diversity factor
        # More users = more confidence in the pattern
        if unique_users > 0:
            user_factor = min(1.0, math.log10(unique_users + 1) / math.log10(11))  # 10 users = 1.0
        else:
            user_factor = 0.5

        # Combined adjustment
        adjustment = self.config.usage_weight * query_factor * user_factor

        # Bound to max adjustment
        adjustment = max(-self.config.max_adjustment,
                        min(self.config.max_adjustment, adjustment))

        return round(adjustment, 3)

    def _calculate_time_decay(self, last_query_date: datetime) -> float:
        """
        Calculate time decay factor.

        Uses exponential decay with configurable half-life.
        """
        now = datetime.utcnow()
        days_since = (now - last_query_date).days

        if days_since <= 0:
            return 1.0

        # Exponential decay: 0.5^(days / half_life)
        half_life = self.config.decay_half_life_days
        decay = 0.5 ** (days_since / half_life)

        return round(decay, 3)

    def _calculate_confidence(self, usage_data: dict) -> float:
        """
        Calculate statistical confidence in the strength.

        Higher confidence with more data points.
        """
        query_count = usage_data.get("query_count", 0)
        unique_users = usage_data.get("unique_users", 0)

        # Need at least 10 queries for any confidence
        if query_count < 10:
            return 0.1

        # Query count contribution (0-0.5)
        query_conf = min(0.5, math.log10(query_count) / 6.0)  # 1M queries = 0.5

        # User count contribution (0-0.5)
        user_conf = min(0.5, math.log10(unique_users + 1) / 4.0)  # 10K users = 0.5

        return round(query_conf + user_conf, 2)

    def _generate_explanation_text(self, explanation: StrengthExplanation) -> str:
        """Generate human-readable explanation."""
        parts = []

        # Base
        source_names = {
            LineageSource.DATAPLEX: "Dataplex Lineage",
            LineageSource.DBT: "dbt model reference",
            LineageSource.VIEW_PARSING: "view SQL parsing",
            LineageSource.USAGE_CORRELATION: "usage pattern analysis",
            LineageSource.MANUAL: "manual specification"
        }
        source_name = source_names.get(explanation.base_source, "unknown source")
        parts.append(f"Base: {explanation.base_strength} from {source_name}")

        # Usage
        if explanation.usage_adjustment != 0:
            direction = "increased" if explanation.usage_adjustment > 0 else "decreased"
            parts.append(
                f"Usage: {direction} by {abs(explanation.usage_adjustment):.2f} "
                f"({explanation.usage_queries} queries, {explanation.usage_users} users, "
                f"last {explanation.usage_window_days} days)"
            )
        elif explanation.usage_queries == 0:
            parts.append("Usage: No usage data available")
        else:
            parts.append(f"Usage: Insufficient data ({explanation.usage_queries} queries)")

        # Decay
        if explanation.time_decay_factor < 1.0:
            parts.append(f"Decay: {explanation.time_decay_factor:.2f}x (not recently used)")

        # Final
        parts.append(f"Final: {explanation.final_strength:.3f} (confidence: {explanation.confidence:.2f})")

        return " | ".join(parts)

    def discover_implicit_lineage(
        self,
        co_occurrence_data: List[dict]
    ) -> Iterator[ImplicitLineageDiscovery]:
        """
        Discover implicit lineage from co-occurrence patterns.

        Args:
            co_occurrence_data: List of dicts with:
                - table1_fqn: str
                - table2_fqn: str
                - co_occurrence_count: int
                - join_count: int
                - common_join_columns: List[Dict]
        """
        for co_occ in co_occurrence_data:
            # Check minimum co-occurrence
            count = co_occ.get("co_occurrence_count", 0)
            if count < self.config.min_co_occurrence_for_implicit:
                continue

            # Calculate confidence
            join_count = co_occ.get("join_count", 0)
            join_ratio = join_count / count if count > 0 else 0

            # Higher confidence if they're actually joined, not just both queried
            confidence = 0.3 + (join_ratio * 0.4)  # 0.3 base + up to 0.4 for joins

            if confidence < self.config.min_confidence_for_implicit:
                continue

            # Calculate suggested strength
            suggested = self.config.base_strength_implicit * confidence
            suggested = max(self.config.min_strength, min(0.5, suggested))

            # Generate explanation
            if join_ratio > 0.5:
                explanation = f"Tables frequently joined together ({join_count} joins in {count} queries)"
            else:
                explanation = f"Tables frequently queried together ({count} co-occurrences)"

            yield ImplicitLineageDiscovery(
                source_entity_id=f"bq:{co_occ['table1_fqn']}",
                target_entity_id=f"bq:{co_occ['table2_fqn']}",
                co_occurrence_count=count,
                confidence=confidence,
                common_queries=count,
                common_users=co_occ.get("common_users", 0),
                common_join_columns=co_occ.get("common_join_columns", []),
                suggested_strength=round(suggested, 3),
                explanation=explanation
            )
```

### 4.3 Strength Updater

```python
# knowledge_extraction/lineage_strength/updater.py

from typing import Iterator, List, Dict, Optional
from datetime import datetime
import logging

from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
from .calculator import LineageStrengthCalculator
from .models import (
    LineageStrengthConfig, UsageStrengthUpdate,
    ImplicitLineageDiscovery, LineageSource
)

logger = logging.getLogger(__name__)

class LineageStrengthUpdater:
    """Update lineage strengths in the graph based on usage."""

    def __init__(
        self,
        graph_adapter: Neo4jAdapter,
        config: LineageStrengthConfig = None
    ):
        self.graph = graph_adapter
        self.config = config or LineageStrengthConfig()
        self.calculator = LineageStrengthCalculator(config)

    async def update_all_strengths(
        self,
        usage_stats: Dict[str, dict],
        co_occurrences: List[dict]
    ) -> Dict[str, int]:
        """
        Update all lineage strengths based on usage data.

        Args:
            usage_stats: Dict mapping table_fqn to usage statistics
            co_occurrences: List of co-occurrence patterns

        Returns:
            Summary of updates made
        """
        summary = {
            "relationships_updated": 0,
            "implicit_relationships_created": 0,
            "skipped_insufficient_data": 0
        }

        # Update existing relationships
        existing_lineage = await self._get_existing_lineage()

        for rel in existing_lineage:
            source_fqn = self._extract_table_fqn(rel["source_id"])
            target_fqn = self._extract_table_fqn(rel["target_id"])

            # Get usage data for source and target
            source_usage = usage_stats.get(source_fqn)
            target_usage = usage_stats.get(target_fqn)

            # Calculate combined usage for this relationship
            combined_usage = self._combine_usage(source_usage, target_usage, co_occurrences, source_fqn, target_fqn)

            # Determine base source
            base_source = self._get_lineage_source(rel.get("source_system", ""))

            # Calculate new strength
            explanation = self.calculator.calculate_strength(base_source, combined_usage)

            # Update in graph
            if explanation.final_strength != rel.get("strength", 1.0):
                await self._update_relationship_strength(
                    rel["source_id"],
                    rel["target_id"],
                    rel["type"],
                    explanation
                )
                summary["relationships_updated"] += 1
            else:
                summary["skipped_insufficient_data"] += 1

        # Discover and create implicit lineage
        for discovery in self.calculator.discover_implicit_lineage(co_occurrences):
            # Check if relationship already exists
            exists = await self._relationship_exists(
                discovery.source_entity_id,
                discovery.target_entity_id
            )

            if not exists:
                await self._create_implicit_relationship(discovery)
                summary["implicit_relationships_created"] += 1

        logger.info(f"Strength update complete: {summary}")
        return summary

    async def _get_existing_lineage(self) -> List[dict]:
        """Get all existing lineage relationships."""
        query = """
        MATCH (source)-[r:TRANSFORMS|DERIVES_FROM|AGGREGATED_FROM|FILTERED_FROM|JOINED_FROM]->(target)
        RETURN
            id(source) as source_neo_id,
            source.entity_id as source_id,
            id(target) as target_neo_id,
            target.entity_id as target_id,
            type(r) as type,
            r.source_system as source_system,
            r.strength as strength
        """

        result = await self.graph.execute_query(query)
        return result

    async def _update_relationship_strength(
        self,
        source_id: str,
        target_id: str,
        rel_type: str,
        explanation: "StrengthExplanation"
    ):
        """Update strength of an existing relationship."""
        query = f"""
        MATCH (source {{entity_id: $source_id}})-[r:{rel_type}]->(target {{entity_id: $target_id}})
        SET r.strength = $strength,
            r.strength_confidence = $confidence,
            r.strength_explanation = $explanation,
            r.strength_updated_at = datetime()
        """

        await self.graph.execute_query(query, {
            "source_id": source_id,
            "target_id": target_id,
            "strength": explanation.final_strength,
            "confidence": explanation.confidence,
            "explanation": explanation.explanation_text
        })

    async def _create_implicit_relationship(
        self,
        discovery: ImplicitLineageDiscovery
    ):
        """Create a new USAGE_CORRELATION relationship."""
        query = """
        MATCH (source {entity_id: $source_id})
        MATCH (target {entity_id: $target_id})
        MERGE (source)-[r:USAGE_CORRELATION]->(target)
        SET r.strength = $strength,
            r.confidence = $confidence,
            r.co_occurrence_count = $co_occurrence_count,
            r.explanation = $explanation,
            r.source_system = 'usage_analysis',
            r.created_at = datetime()
        """

        await self.graph.execute_query(query, {
            "source_id": discovery.source_entity_id,
            "target_id": discovery.target_entity_id,
            "strength": discovery.suggested_strength,
            "confidence": discovery.confidence,
            "co_occurrence_count": discovery.co_occurrence_count,
            "explanation": discovery.explanation
        })

    async def _relationship_exists(
        self,
        source_id: str,
        target_id: str
    ) -> bool:
        """Check if any lineage relationship exists between entities."""
        query = """
        MATCH (source {entity_id: $source_id})-[r]->(target {entity_id: $target_id})
        WHERE type(r) IN ['TRANSFORMS', 'DERIVES_FROM', 'AGGREGATED_FROM',
                         'FILTERED_FROM', 'JOINED_FROM', 'USAGE_CORRELATION']
        RETURN count(r) > 0 as exists
        """

        result = await self.graph.execute_query(query, {
            "source_id": source_id,
            "target_id": target_id
        })

        return result[0]["exists"] if result else False

    def _extract_table_fqn(self, entity_id: str) -> Optional[str]:
        """Extract table FQN from entity ID."""
        if entity_id.startswith("bq:"):
            return entity_id[3:]
        return None

    def _get_lineage_source(self, source_system: str) -> LineageSource:
        """Map source system to LineageSource."""
        mapping = {
            "dataplex_lineage": LineageSource.DATAPLEX,
            "dbt": LineageSource.DBT,
            "bigquery": LineageSource.VIEW_PARSING,
            "usage_analysis": LineageSource.USAGE_CORRELATION
        }
        return mapping.get(source_system, LineageSource.MANUAL)

    def _combine_usage(
        self,
        source_usage: Optional[dict],
        target_usage: Optional[dict],
        co_occurrences: List[dict],
        source_fqn: str,
        target_fqn: str
    ) -> Optional[dict]:
        """Combine usage data from source, target, and co-occurrence."""
        if not source_usage and not target_usage:
            return None

        combined = {
            "query_count": 0,
            "unique_users": 0,
            "last_query_date": None,
            "window_days": 30
        }

        # Find co-occurrence between source and target
        for co_occ in co_occurrences:
            if (co_occ["table1_fqn"] == source_fqn and co_occ["table2_fqn"] == target_fqn) or \
               (co_occ["table1_fqn"] == target_fqn and co_occ["table2_fqn"] == source_fqn):
                combined["query_count"] = co_occ.get("co_occurrence_count", 0)
                combined["unique_users"] = co_occ.get("common_users", 0)
                break

        # If no co-occurrence, use minimum of source/target
        if combined["query_count"] == 0:
            source_count = source_usage.get("query_count", 0) if source_usage else 0
            target_count = target_usage.get("query_count", 0) if target_usage else 0
            combined["query_count"] = min(source_count, target_count)

        return combined if combined["query_count"] > 0 else None
```

### 4.4 API Endpoints

```python
# knowledge_extraction/api/routers/lineage_strength.py

from fastapi import APIRouter, Query, HTTPException, BackgroundTasks
from typing import Optional, List
from datetime import datetime

router = APIRouter(prefix="/lineage/strength", tags=["lineage-strength"])

@router.get("/{source_id}/{target_id}")
async def get_relationship_strength(
    source_id: str,
    target_id: str
) -> dict:
    """Get strength details for a specific lineage relationship."""
    # Implementation
    pass

@router.post("/calculate")
async def trigger_strength_calculation(
    background_tasks: BackgroundTasks,
    force_recalculate: bool = Query(False)
) -> dict:
    """Trigger strength calculation for all lineage relationships."""
    # Implementation - runs in background
    pass

@router.get("/implicit")
async def get_implicit_lineage(
    min_confidence: float = Query(0.3, ge=0, le=1),
    limit: int = Query(100, ge=1, le=1000)
) -> List[dict]:
    """Get discovered implicit lineage relationships."""
    # Implementation
    pass

@router.get("/explain/{source_id}/{target_id}")
async def explain_strength(
    source_id: str,
    target_id: str
) -> dict:
    """Get detailed explanation for a relationship's strength."""
    # Implementation
    pass

@router.put("/config")
async def update_strength_config(
    config: LineageStrengthConfig
) -> dict:
    """Update strength calculation configuration."""
    # Implementation
    pass
```

---

## 5. Relationship Types

Add to `knowledge_extraction/core/models.py`:

```python
class RelationshipType(str, Enum):
    # ... existing types ...

    # Usage-based (new)
    USAGE_CORRELATION = "USAGE_CORRELATION"  # Implicit from usage patterns
```

---

## 6. Integration with Path Finder

Update the PathFinder to use strength in scoring:

```python
# knowledge_extraction/pathfinder/scoring.py

class PathScorer:
    """Score paths using multiple factors including usage strength."""

    def __init__(self, weights: dict = None):
        self.weights = weights or {
            "hops": 0.25,        # Fewer hops = better
            "strength": 0.30,    # Higher strength = better (NEW)
            "quality": 0.20,     # Data quality scores
            "freshness": 0.15,   # How recent
            "usage": 0.10        # Direct usage counts
        }

    def score_path(self, path: List[dict]) -> float:
        """
        Score a path considering all factors.
        """
        scores = {}

        # Hop score (inverse)
        scores["hops"] = 1.0 / (len(path) + 1)

        # Strength score (NEW)
        # Average strength of all relationships in path
        strengths = [
            edge.get("strength", 0.5)
            for edge in path
            if "strength" in edge
        ]
        scores["strength"] = sum(strengths) / len(strengths) if strengths else 0.5

        # ... other scores ...

        # Weighted combination
        final = sum(
            scores.get(factor, 0) * weight
            for factor, weight in self.weights.items()
        )

        return final
```

---

## 7. Testing Strategy

### 7.1 Unit Tests

```python
# tests/unit/test_lineage_strength.py

import pytest
from datetime import datetime, timedelta
from knowledge_extraction.lineage_strength.calculator import LineageStrengthCalculator
from knowledge_extraction.lineage_strength.models import LineageSource, LineageStrengthConfig

class TestStrengthCalculator:
    """Test strength calculation."""

    def test_explicit_lineage_no_usage(self):
        """Explicit lineage with no usage data should use base strength."""
        calc = LineageStrengthCalculator()
        result = calc.calculate_strength(LineageSource.DBT, None)

        assert result.final_strength == 1.0
        assert result.confidence == 1.0
        assert "dbt model reference" in result.explanation_text

    def test_usage_adjustment_positive(self):
        """High usage should increase strength."""
        calc = LineageStrengthCalculator()
        result = calc.calculate_strength(
            LineageSource.DBT,
            {"query_count": 1000, "unique_users": 50}
        )

        assert result.usage_adjustment > 0
        assert result.final_strength > 1.0 - result.usage_adjustment

    def test_time_decay(self):
        """Old usage should decay strength."""
        config = LineageStrengthConfig(decay_enabled=True, decay_half_life_days=30)
        calc = LineageStrengthCalculator(config)

        old_date = datetime.utcnow() - timedelta(days=30)
        result = calc.calculate_strength(
            LineageSource.DBT,
            {
                "query_count": 100,
                "unique_users": 10,
                "last_query_date": old_date
            }
        )

        assert result.time_decay_factor < 1.0
        assert 0.4 < result.time_decay_factor < 0.6  # Around 0.5 for half-life

    def test_minimum_strength(self):
        """Strength should never go below minimum."""
        config = LineageStrengthConfig(min_strength=0.1)
        calc = LineageStrengthCalculator(config)

        # Very old, low usage
        very_old = datetime.utcnow() - timedelta(days=365)
        result = calc.calculate_strength(
            LineageSource.USAGE_CORRELATION,
            {
                "query_count": 10,
                "unique_users": 1,
                "last_query_date": very_old
            }
        )

        assert result.final_strength >= 0.1

    def test_implicit_lineage_discovery(self):
        """Should discover implicit lineage from co-occurrence."""
        config = LineageStrengthConfig(min_co_occurrence_for_implicit=10)
        calc = LineageStrengthCalculator(config)

        co_occurrences = [{
            "table1_fqn": "proj.ds.t1",
            "table2_fqn": "proj.ds.t2",
            "co_occurrence_count": 100,
            "join_count": 80,
            "common_join_columns": []
        }]

        discoveries = list(calc.discover_implicit_lineage(co_occurrences))

        assert len(discoveries) == 1
        assert discoveries[0].confidence > 0.5  # High join ratio
```

### 7.2 Integration Tests

```python
# tests/integration/test_lineage_strength_integration.py

import pytest

@pytest.mark.integration
class TestLineageStrengthIntegration:
    """Integration tests for lineage strength updates."""

    async def test_update_existing_relationship(self, neo4j_adapter):
        """Test updating strength of existing relationship."""
        # Create test relationship
        # Update with usage data
        # Verify strength changed
        pass

    async def test_create_implicit_relationship(self, neo4j_adapter):
        """Test creating implicit lineage from usage."""
        # Provide co-occurrence data
        # Run updater
        # Verify USAGE_CORRELATION created
        pass
```

---

## 8. File Structure

```
knowledge_extraction/
├── lineage_strength/             # NEW: Lineage strength module
│   ├── __init__.py
│   ├── models.py                 # Pydantic models
│   ├── calculator.py             # Strength calculation
│   └── updater.py                # Graph updates
├── api/
│   └── routers/
│       └── lineage_strength.py   # API endpoints
└── pathfinder/
    └── scoring.py                # Updated with strength

tests/
├── unit/
│   └── test_lineage_strength.py
└── integration/
    └── test_lineage_strength_integration.py
```

---

## 9. Success Criteria

| Metric | Target |
|--------|--------|
| Strength calculation accuracy | > 95% |
| Implicit lineage precision | > 80% |
| Explanation clarity | User-understandable |
| Path ranking improvement | Measurable A/B |
| Update time (1000 rels) | < 1 minute |

---

## 10. Implementation Plan

### Phase 1: Core Calculator (8 hours)
- [ ] Implement models
- [ ] Implement strength calculator
- [ ] Add time decay
- [ ] Add confidence scoring

### Phase 2: Implicit Discovery (6 hours)
- [ ] Implement co-occurrence analysis
- [ ] Add USAGE_CORRELATION creation
- [ ] Add filtering logic

### Phase 3: Graph Integration (6 hours)
- [ ] Implement strength updater
- [ ] Update path finder scoring
- [ ] Add API endpoints

### Phase 4: Testing (4 hours)
- [ ] Unit tests
- [ ] Integration tests
- [ ] Path ranking validation

---

## 11. Risks & Mitigations

| Risk | Probability | Impact | Mitigation |
|------|-------------|--------|------------|
| Over-adjustment | Medium | Medium | Conservative defaults, bounds |
| Sparse data | High | Medium | Graceful degradation |
| Circular reinforcement | Low | Medium | Exploration factor |
| Confusing explanations | Medium | Low | Clear text generation |

---

**Document Status**: Ready for Implementation
**Author**: Claude Code
**Created**: 2026-01-11
**Note**: This should be implemented after validating Phase 2.3 (Usage Stats Extractor)
