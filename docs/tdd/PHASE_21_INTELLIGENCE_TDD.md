# Phase 21.3/21.4/21.5: Intelligence Layer -- Tag Propagation, Dense Graph, Personalization

**Component**: Tag Propagation Engine, Dense Graph Construction, Personalization Engine
**Author**: Knowledge Extraction Team
**Date**: 2026-02-06
**Status**: Planning
**Version**: 1.0
**Depends on**: Phase 21.1 (Confidence Scoring Infrastructure), Phase 21.2 (Entity Resolution Activation)

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Phase 21.3: Tag Propagation Engine](#2-phase-213-tag-propagation-engine)
3. [Phase 21.4: Dense Graph Construction](#3-phase-214-dense-graph-construction)
4. [Phase 21.5: Personalization Engine](#4-phase-215-personalization-engine)
5. [Cross-Phase Dependencies](#5-cross-phase-dependencies)
6. [Risk Assessment](#6-risk-assessment)
7. [Success Criteria](#7-success-criteria)
8. [Estimated Effort](#8-estimated-effort)

---

## 1. Executive Summary

### 1.1 Problem Statement

The knowledge graph currently lacks three capabilities required by the intelligence layer:

1. **No tag propagation.** External systems (Google Cloud SDP, Gemini) detect PII and sensitivity tags on columns, but these tags do not flow through lineage edges. A column marked as PII in a source table is not automatically flagged when it appears in downstream views or dbt models.

2. **Sparse graph.** The current graph averages approximately 0.16 edges per node. The target for intelligent query generation is 5+ edges per node. Usage-based relationships (which tables are queried together) are not being extracted from BigQuery query logs.

3. **No personalization.** The `/fast/search` and `/deep/context/generate` endpoints accept `user_role` and `user_id` parameters but ignore them completely. The same question returns identical context regardless of whether the caller is Sales, Finance, or Engineering.

### 1.2 What We Are Building

**Phase 21.3 -- Tag Propagation Engine**: An ingestion API that accepts externally-detected tags (from SDP infotypes or Gemini), maps them to a taxonomy of categories (PII, FINANCIAL, COMPLIANCE, SENSITIVITY, DOMAIN), and propagates them along lineage edges using transformation-aware rules.

**Phase 21.4 -- Dense Graph Construction**: A usage ingestion pipeline that queries BigQuery `INFORMATION_SCHEMA.JOBS` to extract co-occurrence patterns from `referenced_tables`, then creates `USED_WITH` relationships with confidence scores based on frequency and recency. Target: increase edges-per-node from 0.16 to 5+.

**Phase 21.5 -- Personalization Engine**: A role-based scoring system that weights entities differently based on user role (Sales, Marketing, Finance, Engineering), stores user preferences as `USER` nodes with `PREFERS` relationships in Neo4j, and integrates into the existing `ContextGenerator` to produce role-aware context packages.

### 1.3 Design Decisions (from user interview)

| Decision | Detail |
|----------|--------|
| PII/tag detection is external | Done by Google Cloud SDP infotypes or Gemini. NOT our responsibility to detect. |
| We build an ingestion API | `POST /api/v1/tags/ingest` accepts tag results from external systems and stores them. |
| Tag taxonomy maps SDP infotypes to categories | Store both raw infotype AND mapped category. Propagation rules operate on categories. |
| 5 core propagation rules | EXACT_COPY, HASH/ENCRYPT, AGGREGATE, FILTER, JOIN. |
| Usage source is BigQuery INFORMATION_SCHEMA.JOBS | Use `referenced_tables` field, no SQL parsing. |
| Minimum 3 co-occurrences for edge creation | Below 3, too noisy to be meaningful. |
| Role parameter only, no auth | API accepts `user_role` and `user_id` as query params, trusts the caller. |
| 4 initial roles | Sales, Marketing, Finance, Engineering. |
| User preferences in Neo4j | USER nodes with PREFERS relationships to entities. |

---

## 2. Phase 21.3: Tag Propagation Engine

### 2.1 Objectives

1. Accept externally-detected tags via a REST API and persist them in Neo4j.
2. Map SDP infotypes (e.g., `PHONE_NUMBER`, `CREDIT_CARD_NUMBER`) to broader categories (PII, FINANCIAL, COMPLIANCE, SENSITIVITY, DOMAIN).
3. Propagate tags along lineage edges (`DERIVED_FROM`, `DEPENDS_ON`, `SOURCES_FROM`, `TRANSFORMS_TO`) using transformation-aware rules.
4. Store propagation metadata: which rule applied, propagation path, confidence degradation.
5. Support both batch propagation (full graph walk) and incremental propagation (single entity changed).

### 2.2 Architecture

```
External System (SDP / Gemini)
    |
    |  POST /api/v1/tags/ingest
    |  [{ entity_id, infotype, confidence, ... }]
    v
Tag Ingestion Router (tags.py)
    |
    |  1. Validate entity exists in graph
    |  2. Map infotype -> category via taxonomy.py
    |  3. Store TagAssignment node + HAS_TAG relationship
    v
Neo4j: (Entity)-[:HAS_TAG]->(TagAssignment {infotype, category, confidence})
    |
    |  POST /api/v1/tags/propagate  OR  automatic on ingest
    v
Propagation Engine (propagation.py)
    |
    |  1. Walk lineage edges from tagged entity
    |  2. Determine transformation type on each edge
    |  3. Apply rule from rules.py (e.g., AGGREGATE removes PII)
    |  4. Create PropagatedTag on downstream entity
    |  5. Recurse until confidence drops below threshold
    v
Neo4j: (DownstreamEntity)-[:HAS_TAG]->(PropagatedTag {
    infotype: null,
    category: "PII_ANONYMIZED",
    confidence: 0.72,
    propagation_rule: "HASH_ENCRYPT",
    propagation_path: ["source_col", "hashed_col"],
    is_propagated: true
})
```

### 2.3 Data Model

#### 2.3.1 Tag Representation in Neo4j

Tags are stored as **properties on a TagAssignment node** connected to the entity via `HAS_TAG`. This approach (node-per-tag rather than property-on-entity) allows:
- Multiple tags per entity with independent confidence values
- Propagation metadata per tag
- Tag lifecycle tracking (when detected, when propagated, when invalidated)

**TagAssignment node properties:**

| Property | Type | Description | Example |
|----------|------|-------------|---------|
| `id` | String | `tag:{entity_id}:{category}:{infotype}` | `tag:bigquery:p.d.t.email:PII:EMAIL_ADDRESS` |
| `infotype` | String (nullable) | Raw SDP infotype, null for propagated tags | `EMAIL_ADDRESS` |
| `category` | String | Mapped category from taxonomy | `PII` |
| `confidence` | Float | Detection or propagation confidence | `0.95` |
| `source` | String | `"sdp"`, `"gemini"`, `"propagation"` | `"sdp"` |
| `is_propagated` | Boolean | True if this tag came from propagation | `false` |
| `propagation_rule` | String (nullable) | Which rule created this tag | `"HASH_ENCRYPT"` |
| `propagation_path` | String (nullable) | JSON array of entity IDs in propagation chain | `["bigquery:p.d.src.email"]` |
| `detected_at` | DateTime | When the tag was detected/propagated | `2026-02-06T10:00:00Z` |

**Relationship:** `(Entity)-[:HAS_TAG]->(TagAssignment)`

The `HAS_TAG` relationship type already exists in `RelationshipType` enum (see `models.py` line 154: `HAS_TAG = "HAS_TAG"`). The `TAG` entity type also exists (see `models.py` line 42: `TAG = "tag"`).

#### 2.3.2 SDP Infotype to Category Mapping

| SDP Infotype | Category | Notes |
|--------------|----------|-------|
| `EMAIL_ADDRESS` | PII | Directly identifiable |
| `PHONE_NUMBER` | PII | Directly identifiable |
| `PERSON_NAME` | PII | Directly identifiable |
| `STREET_ADDRESS` | PII | Directly identifiable |
| `CREDIT_CARD_NUMBER` | PII, FINANCIAL | Dual category |
| `US_SOCIAL_SECURITY_NUMBER` | PII, COMPLIANCE | Dual category |
| `IP_ADDRESS` | PII | Network-identifiable |
| `DATE_OF_BIRTH` | PII | Indirectly identifiable |
| `PASSPORT` | PII, COMPLIANCE | Government ID |
| `DRIVER_LICENSE_NUMBER` | PII, COMPLIANCE | Government ID |
| `IBAN_CODE` | FINANCIAL | Banking data |
| `SWIFT_CODE` | FINANCIAL | Banking data |
| `TAX_ID` | FINANCIAL, COMPLIANCE | Tax records |
| `MEDICAL_RECORD_NUMBER` | PII, COMPLIANCE | HIPAA |
| `GENERIC_PII` | SENSITIVITY | Catch-all |

Categories:
- **PII**: Personally Identifiable Information
- **FINANCIAL**: Financial data subject to SOX, PCI-DSS
- **COMPLIANCE**: Subject to regulatory requirements (GDPR, HIPAA, SOX)
- **SENSITIVITY**: General sensitivity classification
- **DOMAIN**: Business domain tags (not from SDP, user-defined)

#### 2.3.3 Propagation Rules

Five core propagation rules determine how tags transform when crossing lineage edges:

| Rule | Transformation Type | Tag In | Tag Out | Confidence Multiplier |
|------|---------------------|--------|---------|----------------------|
| **EXACT_COPY** | Direct copy, rename | PII | PII | 1.0 |
| **HASH_ENCRYPT** | Hash, encrypt, mask | PII | PII_ANONYMIZED | 0.8 |
| **AGGREGATE** | COUNT, SUM, AVG, GROUP BY | PII | *removed* | 0.0 (PII dropped) |
| | | FINANCIAL | FINANCIAL_SUMMARY | 0.7 |
| | | SENSITIVITY | STATISTICAL | 0.5 |
| **FILTER** | WHERE clause subset | PII | PII | 0.9 |
| | | COMPLIANCE | COMPLIANCE | 0.9 |
| **JOIN** | JOIN with other table | *any security tag* | Most restrictive wins | 0.85 |
| | | *domain tags* | Union of all | 0.85 |

Confidence degrades multiplicatively along the propagation path. Propagation stops when confidence drops below `0.3` (configurable).

### 2.4 Files to Create/Modify

#### 2.4.1 NEW: `knowledge_extraction/tags/__init__.py`

**Purpose**: Package initialization for the tag propagation module.

```python
"""
Tag Propagation Engine.

Provides tag ingestion, taxonomy mapping, and lineage-aware propagation.
"""

from .models import TagCategory, TagAssignment, PropagationRule, PropagationResult
from .taxonomy import SDP_INFOTYPE_MAPPING, map_infotype_to_categories
from .rules import get_propagation_rule, PROPAGATION_RULES
from .propagation import PropagationEngine
```

#### 2.4.2 NEW: `knowledge_extraction/tags/models.py`

**Purpose**: Data models for tags, assignments, propagation rules, and results.

```python
"""
Data models for the Tag Propagation Engine.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional


class TagCategory(str, Enum):
    """Broad tag categories mapped from SDP infotypes."""
    PII = "PII"
    PII_ANONYMIZED = "PII_ANONYMIZED"
    FINANCIAL = "FINANCIAL"
    FINANCIAL_SUMMARY = "FINANCIAL_SUMMARY"
    COMPLIANCE = "COMPLIANCE"
    SENSITIVITY = "SENSITIVITY"
    STATISTICAL = "STATISTICAL"
    DOMAIN = "DOMAIN"


class TransformationType(str, Enum):
    """Types of transformations on lineage edges."""
    EXACT_COPY = "EXACT_COPY"
    HASH_ENCRYPT = "HASH_ENCRYPT"
    AGGREGATE = "AGGREGATE"
    FILTER = "FILTER"
    JOIN = "JOIN"
    UNKNOWN = "UNKNOWN"


@dataclass
class TagAssignment:
    """A tag assigned to an entity (detected or propagated)."""
    id: str  # tag:{entity_id}:{category}:{infotype}
    entity_id: str
    infotype: Optional[str]  # Raw SDP infotype, null for propagated
    category: TagCategory
    confidence: float
    source: str  # "sdp", "gemini", "propagation", "manual"
    is_propagated: bool = False
    propagation_rule: Optional[str] = None
    propagation_path: List[str] = field(default_factory=list)
    detected_at: datetime = field(default_factory=datetime.utcnow)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for Neo4j storage."""
        return {
            "id": self.id,
            "entity_id": self.entity_id,
            "infotype": self.infotype,
            "category": self.category.value,
            "confidence": self.confidence,
            "source": self.source,
            "is_propagated": self.is_propagated,
            "propagation_rule": self.propagation_rule,
            "propagation_path": self.propagation_path,
            "detected_at": self.detected_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "TagAssignment":
        """Create from Neo4j result dictionary."""
        return cls(
            id=data["id"],
            entity_id=data["entity_id"],
            infotype=data.get("infotype"),
            category=TagCategory(data["category"]),
            confidence=data.get("confidence", 1.0),
            source=data.get("source", "unknown"),
            is_propagated=data.get("is_propagated", False),
            propagation_rule=data.get("propagation_rule"),
            propagation_path=data.get("propagation_path", []),
            detected_at=datetime.fromisoformat(data["detected_at"])
                if data.get("detected_at") else datetime.utcnow(),
        )


@dataclass
class PropagationResult:
    """Result of a tag propagation run."""
    tags_ingested: int = 0
    tags_propagated: int = 0
    tags_skipped: int = 0
    entities_visited: int = 0
    lineage_edges_traversed: int = 0
    execution_time_ms: float = 0.0
    errors: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "tags_ingested": self.tags_ingested,
            "tags_propagated": self.tags_propagated,
            "tags_skipped": self.tags_skipped,
            "entities_visited": self.entities_visited,
            "lineage_edges_traversed": self.lineage_edges_traversed,
            "execution_time_ms": self.execution_time_ms,
            "error_count": len(self.errors),
        }
```

#### 2.4.3 NEW: `knowledge_extraction/tags/taxonomy.py`

**Purpose**: Mapping from SDP infotypes to tag categories. Bidirectional lookup.

```python
"""
SDP Infotype to TagCategory taxonomy mapping.

Maps Google Cloud DLP/SDP infotype identifiers to our internal
TagCategory enum values. An infotype can map to multiple categories
(e.g., CREDIT_CARD_NUMBER maps to both PII and FINANCIAL).
"""

from typing import List, Optional
from .models import TagCategory

# SDP infotype -> list of TagCategory mappings
SDP_INFOTYPE_MAPPING: dict[str, List[TagCategory]] = {
    # PII - Directly identifiable
    "EMAIL_ADDRESS": [TagCategory.PII],
    "PHONE_NUMBER": [TagCategory.PII],
    "PERSON_NAME": [TagCategory.PII],
    "FIRST_NAME": [TagCategory.PII],
    "LAST_NAME": [TagCategory.PII],
    "STREET_ADDRESS": [TagCategory.PII],
    "IP_ADDRESS": [TagCategory.PII],
    "DATE_OF_BIRTH": [TagCategory.PII],
    "AGE": [TagCategory.PII],
    "GENDER": [TagCategory.PII],
    "ETHNIC_GROUP": [TagCategory.PII, TagCategory.SENSITIVITY],

    # PII + Financial
    "CREDIT_CARD_NUMBER": [TagCategory.PII, TagCategory.FINANCIAL],
    "CREDIT_CARD_TRACK_NUMBER": [TagCategory.PII, TagCategory.FINANCIAL],

    # PII + Compliance
    "US_SOCIAL_SECURITY_NUMBER": [TagCategory.PII, TagCategory.COMPLIANCE],
    "PASSPORT": [TagCategory.PII, TagCategory.COMPLIANCE],
    "DRIVER_LICENSE_NUMBER": [TagCategory.PII, TagCategory.COMPLIANCE],
    "MEDICAL_RECORD_NUMBER": [TagCategory.PII, TagCategory.COMPLIANCE],

    # Financial
    "IBAN_CODE": [TagCategory.FINANCIAL],
    "SWIFT_CODE": [TagCategory.FINANCIAL],
    "FINANCIAL_ACCOUNT_NUMBER": [TagCategory.FINANCIAL],

    # Financial + Compliance
    "US_EMPLOYER_IDENTIFICATION_NUMBER": [TagCategory.FINANCIAL, TagCategory.COMPLIANCE],
    "US_INDIVIDUAL_TAXPAYER_IDENTIFICATION_NUMBER": [TagCategory.FINANCIAL, TagCategory.COMPLIANCE],

    # Sensitivity catch-all
    "GENERIC_PII": [TagCategory.SENSITIVITY],
    "LOCATION": [TagCategory.SENSITIVITY],
}


def map_infotype_to_categories(infotype: str) -> List[TagCategory]:
    """
    Map an SDP infotype string to tag categories.

    Args:
        infotype: SDP infotype identifier (e.g., "EMAIL_ADDRESS")

    Returns:
        List of TagCategory values. Returns [SENSITIVITY] for unknown infotypes.
    """
    return SDP_INFOTYPE_MAPPING.get(
        infotype.upper(),
        [TagCategory.SENSITIVITY],  # Default for unknown infotypes
    )
```

#### 2.4.4 NEW: `knowledge_extraction/tags/rules.py`

**Purpose**: Five propagation rules that determine how tags transform when crossing lineage edges.

```python
"""
Tag propagation rules.

Each rule defines how a tag category transforms when it crosses
a specific type of lineage edge (e.g., aggregation removes PII,
hashing converts PII to PII_ANONYMIZED).
"""

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple
from .models import TagCategory, TransformationType


@dataclass
class PropagationRuleResult:
    """Result of applying a propagation rule."""
    output_category: Optional[TagCategory]  # None means tag is removed
    confidence_multiplier: float
    rule_name: str


# Rule definitions: (transformation_type, input_category) -> result
PROPAGATION_RULES: Dict[
    Tuple[TransformationType, TagCategory],
    PropagationRuleResult
] = {
    # EXACT_COPY: All tags pass through unchanged
    (TransformationType.EXACT_COPY, TagCategory.PII):
        PropagationRuleResult(TagCategory.PII, 1.0, "EXACT_COPY"),
    (TransformationType.EXACT_COPY, TagCategory.FINANCIAL):
        PropagationRuleResult(TagCategory.FINANCIAL, 1.0, "EXACT_COPY"),
    (TransformationType.EXACT_COPY, TagCategory.COMPLIANCE):
        PropagationRuleResult(TagCategory.COMPLIANCE, 1.0, "EXACT_COPY"),
    (TransformationType.EXACT_COPY, TagCategory.SENSITIVITY):
        PropagationRuleResult(TagCategory.SENSITIVITY, 1.0, "EXACT_COPY"),
    (TransformationType.EXACT_COPY, TagCategory.DOMAIN):
        PropagationRuleResult(TagCategory.DOMAIN, 1.0, "EXACT_COPY"),

    # HASH_ENCRYPT: PII becomes PII_ANONYMIZED, others pass through
    (TransformationType.HASH_ENCRYPT, TagCategory.PII):
        PropagationRuleResult(TagCategory.PII_ANONYMIZED, 0.8, "HASH_ENCRYPT"),
    (TransformationType.HASH_ENCRYPT, TagCategory.FINANCIAL):
        PropagationRuleResult(TagCategory.FINANCIAL, 0.8, "HASH_ENCRYPT"),
    (TransformationType.HASH_ENCRYPT, TagCategory.COMPLIANCE):
        PropagationRuleResult(TagCategory.COMPLIANCE, 0.8, "HASH_ENCRYPT"),

    # AGGREGATE: PII removed, financial becomes summary, sensitivity becomes statistical
    (TransformationType.AGGREGATE, TagCategory.PII):
        PropagationRuleResult(None, 0.0, "AGGREGATE"),  # PII removed
    (TransformationType.AGGREGATE, TagCategory.PII_ANONYMIZED):
        PropagationRuleResult(None, 0.0, "AGGREGATE"),  # Anonymized PII also removed
    (TransformationType.AGGREGATE, TagCategory.FINANCIAL):
        PropagationRuleResult(TagCategory.FINANCIAL_SUMMARY, 0.7, "AGGREGATE"),
    (TransformationType.AGGREGATE, TagCategory.SENSITIVITY):
        PropagationRuleResult(TagCategory.STATISTICAL, 0.5, "AGGREGATE"),

    # FILTER: Tags pass through with slight confidence reduction
    (TransformationType.FILTER, TagCategory.PII):
        PropagationRuleResult(TagCategory.PII, 0.9, "FILTER"),
    (TransformationType.FILTER, TagCategory.FINANCIAL):
        PropagationRuleResult(TagCategory.FINANCIAL, 0.9, "FILTER"),
    (TransformationType.FILTER, TagCategory.COMPLIANCE):
        PropagationRuleResult(TagCategory.COMPLIANCE, 0.9, "FILTER"),
    (TransformationType.FILTER, TagCategory.SENSITIVITY):
        PropagationRuleResult(TagCategory.SENSITIVITY, 0.9, "FILTER"),

    # JOIN: Security tags use most-restrictive-wins, domain tags use union
    (TransformationType.JOIN, TagCategory.PII):
        PropagationRuleResult(TagCategory.PII, 0.85, "JOIN"),
    (TransformationType.JOIN, TagCategory.FINANCIAL):
        PropagationRuleResult(TagCategory.FINANCIAL, 0.85, "JOIN"),
    (TransformationType.JOIN, TagCategory.COMPLIANCE):
        PropagationRuleResult(TagCategory.COMPLIANCE, 0.85, "JOIN"),
    (TransformationType.JOIN, TagCategory.DOMAIN):
        PropagationRuleResult(TagCategory.DOMAIN, 0.85, "JOIN"),
}


def get_propagation_rule(
    transformation: TransformationType,
    category: TagCategory,
) -> PropagationRuleResult:
    """
    Look up the propagation rule for a given transformation and category.

    Args:
        transformation: Type of transformation on the lineage edge
        category: Input tag category

    Returns:
        PropagationRuleResult. If no specific rule exists, defaults to
        passing the tag through with confidence multiplier 0.7 for
        UNKNOWN transformations, or the tag is dropped (None output).
    """
    result = PROPAGATION_RULES.get((transformation, category))
    if result:
        return result

    # Default for UNKNOWN transformation: pass through with degraded confidence
    if transformation == TransformationType.UNKNOWN:
        return PropagationRuleResult(category, 0.7, "UNKNOWN_PASSTHROUGH")

    # Default: pass through with moderate confidence
    return PropagationRuleResult(category, 0.7, "DEFAULT_PASSTHROUGH")
```

#### 2.4.5 NEW: `knowledge_extraction/tags/propagation.py`

**Purpose**: The core propagation engine that walks lineage edges and applies rules.

```python
"""
Tag Propagation Engine.

Walks lineage edges from tagged entities and propagates tags
according to transformation-aware rules.
"""

import json
import time
from typing import Any, Dict, List, Optional, Set, TYPE_CHECKING

from ..utils.logging import get_logger
from .models import TagAssignment, TagCategory, TransformationType, PropagationResult
from .rules import get_propagation_rule
from .taxonomy import map_infotype_to_categories

if TYPE_CHECKING:
    from ..storage.neo4j_adapter import Neo4jAdapter

logger = get_logger(__name__)


class PropagationEngine:
    """
    Walks lineage edges and propagates tags using transformation-aware rules.

    The engine supports two modes:
    1. Batch propagation: Walk the entire graph from all tagged entities.
    2. Incremental propagation: Propagate from a single newly-tagged entity.

    Propagation stops when:
    - Confidence drops below min_confidence threshold (default 0.3)
    - Maximum propagation depth is reached (default 10)
    - A cycle is detected (entity already visited in this propagation chain)
    """

    # Lineage relationship types to traverse
    LINEAGE_TYPES = [
        "DERIVED_FROM", "DEPENDS_ON", "SOURCES_FROM",
        "TRANSFORMS_TO", "WRITES_TO",
    ]

    def __init__(
        self,
        storage: "Neo4jAdapter",
        min_confidence: float = 0.3,
        max_depth: int = 10,
    ):
        self._storage = storage
        self._min_confidence = min_confidence
        self._max_depth = max_depth

    def ingest_tags(
        self,
        tag_assignments: List[TagAssignment],
    ) -> PropagationResult:
        """
        Ingest a batch of tag assignments and store in Neo4j.

        Creates TagAssignment nodes and HAS_TAG relationships.
        Does NOT trigger propagation automatically.

        Args:
            tag_assignments: Tags to ingest

        Returns:
            PropagationResult with ingestion statistics
        """
        ...

    def propagate_from_entity(
        self,
        entity_id: str,
    ) -> PropagationResult:
        """
        Propagate all tags from a single entity along its downstream lineage.

        Args:
            entity_id: The entity whose tags should be propagated

        Returns:
            PropagationResult with propagation statistics
        """
        ...

    def propagate_all(self) -> PropagationResult:
        """
        Batch propagation: find all entities with non-propagated tags
        and propagate each one.

        Returns:
            PropagationResult with batch statistics
        """
        ...

    def _propagate_recursive(
        self,
        entity_id: str,
        tag: TagAssignment,
        visited: Set[str],
        depth: int,
        result: PropagationResult,
    ) -> None:
        """
        Recursively propagate a tag along downstream lineage.

        Algorithm:
        1. Find all downstream entities connected via lineage edges
        2. For each edge, determine the TransformationType from edge properties
        3. Apply the propagation rule for (transformation, tag.category)
        4. If rule output is not None and confidence >= threshold:
           a. Create PropagatedTag on downstream entity
           b. Recurse into downstream entity
        5. Stop if depth exceeds max_depth or entity already visited
        """
        ...

    def _determine_transformation_type(
        self,
        edge_properties: Dict[str, Any],
    ) -> TransformationType:
        """
        Determine the transformation type from lineage edge properties.

        Looks at edge properties like 'derivation_type', 'transformation_logic',
        and relationship type to classify the transformation.

        Heuristics:
        - Edge has 'derivation_type' = 'view' and no aggregation -> EXACT_COPY or FILTER
        - Edge properties mention 'hash', 'encrypt', 'mask' -> HASH_ENCRYPT
        - Edge properties mention 'count', 'sum', 'avg', 'group' -> AGGREGATE
        - Edge type is 'JOINS_WITH' or properties mention 'join' -> JOIN
        - Default: UNKNOWN
        """
        ...

    def _get_downstream_entities(
        self,
        entity_id: str,
    ) -> List[Dict[str, Any]]:
        """
        Query Neo4j for entities downstream of the given entity.

        Returns list of dicts with keys:
        - target_id: downstream entity ID
        - edge_type: relationship type
        - edge_properties: relationship properties
        """
        rel_types = "|".join(self.LINEAGE_TYPES)
        query = f"""
        MATCH (source:Entity {{id: $entity_id}})
              <-[r:{rel_types}]-(target:Entity)
        RETURN target.id as target_id,
               type(r) as edge_type,
               properties(r) as edge_properties
        """
        return self._storage.execute_query(query, {"entity_id": entity_id})
```

**Key design choices:**
- Uses `Neo4jAdapter.execute_query()` (synchronous) matching the pattern in `RelationshipDiscoveryEngine._get_existing_relationship()` (see `discovery/engine.py` line 523).
- Lineage direction: walks edges where the tagged entity is the **target** of `DERIVED_FROM` / `DEPENDS_ON` (i.e., downstream entities derive FROM the tagged entity). The query pattern uses `<-[r]-` direction.
- Cycle detection via `visited` set prevents infinite loops in graphs with circular lineage.

#### 2.4.6 NEW: `knowledge_extraction/api/routers/tags.py`

**Purpose**: REST API endpoints for tag ingestion, querying, and propagation.

```python
"""
Tag Propagation API Router.

Endpoints for ingesting externally-detected tags, querying tag assignments,
and triggering tag propagation along lineage edges.
"""

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, Query, Body, HTTPException
from pydantic import BaseModel, Field

from ..dependencies import get_neo4j_adapter
from ...storage.neo4j_adapter import Neo4jAdapter
from ...tags import PropagationEngine, TagAssignment, TagCategory
from ...tags.taxonomy import map_infotype_to_categories


router = APIRouter(
    prefix="/tags",
    tags=["tags"],
    responses={
        400: {"description": "Invalid request"},
        404: {"description": "Entity not found"},
        500: {"description": "Internal server error"},
    },
)
```

**Endpoints:**

**1. `POST /api/v1/tags/ingest`**

Accepts a batch of tag detections from external systems.

Request schema:
```json
{
  "tags": [
    {
      "entity_id": "bigquery:project.dataset.table.email_column",
      "infotype": "EMAIL_ADDRESS",
      "confidence": 0.95,
      "source": "sdp"
    }
  ],
  "auto_propagate": false
}
```

Response schema:
```json
{
  "tags_ingested": 5,
  "tags_skipped": 1,
  "categories_assigned": {
    "PII": 4,
    "FINANCIAL": 1
  },
  "errors": [],
  "took_ms": 45
}
```

Behavior:
1. For each tag in the batch, validate `entity_id` exists in the graph.
2. Map `infotype` to categories via `taxonomy.py`.
3. Create one `TagAssignment` node per (entity, category) pair.
4. Create `HAS_TAG` relationship from entity to `TagAssignment`.
5. If `auto_propagate` is true, trigger `propagation_engine.propagate_from_entity()` for each ingested entity.

**2. `GET /api/v1/tags/{entity_id}`**

Get all tags assigned to an entity (both detected and propagated).

Response schema:
```json
{
  "entity_id": "bigquery:project.dataset.table.email_column",
  "tags": [
    {
      "id": "tag:...:PII:EMAIL_ADDRESS",
      "infotype": "EMAIL_ADDRESS",
      "category": "PII",
      "confidence": 0.95,
      "source": "sdp",
      "is_propagated": false,
      "detected_at": "2026-02-06T10:00:00Z"
    }
  ],
  "total_tags": 1,
  "took_ms": 12
}
```

**3. `GET /api/v1/tags/search`**

Search for entities with specific tag categories.

Query params: `category` (required), `min_confidence` (default 0.0), `include_propagated` (default true), `limit` (default 50).

Response: List of entities with their matching tags.

**4. `POST /api/v1/tags/propagate`**

Trigger batch propagation across the entire graph (or from a specific entity).

Request schema:
```json
{
  "entity_id": null,
  "dry_run": false
}
```

If `entity_id` is null, runs full batch propagation. If provided, propagates only from that entity.

Response: `PropagationResult` as JSON.

#### 2.4.7 MODIFY: `knowledge_extraction/api/routers/__init__.py`

**What changes:** Add `tags_router` to exports.

Add line:
```python
from .tags import router as tags_router
```

Add `"tags_router"` to `__all__`.

#### 2.4.8 MODIFY: `knowledge_extraction/api/main.py`

**What changes:** Import and mount the tags router.

Add to imports (after existing router imports on line 35):
```python
from .routers import tags_router
```

Add router mounting (after line 242):
```python
app.include_router(tags_router, prefix=API_V1_PREFIX)
```

Add to root endpoint `endpoints` dict:
```python
"tags": f"{API_V1_PREFIX}/tags",
```

### 2.5 Propagation Algorithm -- Step by Step

```
propagate_from_entity(entity_id):
    1. Query: MATCH (e:Entity {id: entity_id})-[:HAS_TAG]->(t:TagAssignment)
              WHERE t.is_propagated = false
              RETURN t
    2. For each tag t:
        a. visited = {entity_id}
        b. _propagate_recursive(entity_id, t, visited, depth=0, result)

_propagate_recursive(entity_id, tag, visited, depth, result):
    1. If depth >= max_depth -> return
    2. downstream = _get_downstream_entities(entity_id)
    3. For each (target_id, edge_type, edge_properties) in downstream:
        a. If target_id in visited -> skip (cycle)
        b. transformation = _determine_transformation_type(edge_properties)
        c. rule_result = get_propagation_rule(transformation, tag.category)
        d. If rule_result.output_category is None -> skip (tag removed by aggregation)
        e. new_confidence = tag.confidence * rule_result.confidence_multiplier
        f. If new_confidence < min_confidence -> skip
        g. Create PropagatedTag:
            - id: tag:{target_id}:{rule_result.output_category}:{tag.infotype or "propagated"}
            - entity_id: target_id
            - category: rule_result.output_category
            - confidence: new_confidence
            - source: "propagation"
            - is_propagated: true
            - propagation_rule: rule_result.rule_name
            - propagation_path: tag.propagation_path + [entity_id]
        h. Store in Neo4j (MERGE to avoid duplicates)
        i. result.tags_propagated += 1
        j. visited.add(target_id)
        k. _propagate_recursive(target_id, new_propagated_tag, visited, depth+1, result)
```

### 2.6 Test Strategy

| Test Type | Count | Description |
|-----------|-------|-------------|
| Unit: `taxonomy.py` | ~6 | Mapping known infotypes, unknown infotype default, dual categories |
| Unit: `rules.py` | ~10 | Each rule/category combination, default fallback |
| Unit: `models.py` | ~5 | TagAssignment serialization, from_dict, validation |
| Unit: `propagation.py` | ~8 | Cycle detection, depth limit, confidence threshold, transformation detection |
| Integration: API endpoints | ~8 | POST ingest, GET tags, GET search, POST propagate |
| E2E: Full propagation | ~4 | Ingest -> propagate -> verify downstream tags |
| **Total** | **~41** | |

**Key test cases for `propagation.py`:**
- `test_propagation_stops_at_max_depth` -- verify no tags created beyond depth 10
- `test_propagation_stops_below_confidence_threshold` -- confidence 0.3 * 0.7 = 0.21 stops
- `test_propagation_detects_cycle` -- A -> B -> C -> A does not loop
- `test_aggregate_removes_pii` -- PII tag is NOT propagated through aggregation edge
- `test_hash_converts_pii_to_anonymized` -- PII becomes PII_ANONYMIZED through hash edge
- `test_exact_copy_preserves_all_tags` -- All tag categories pass through unchanged
- `test_join_uses_most_restrictive` -- PII from either join side propagates to result
- `test_propagation_creates_has_tag_relationship` -- Verify Neo4j `HAS_TAG` edge exists

---

## 3. Phase 21.4: Dense Graph Construction

### 3.1 Objectives

1. Increase the average edges-per-node from 0.16 to 5+ by extracting usage co-occurrence data.
2. Query BigQuery `INFORMATION_SCHEMA.JOBS` to extract `referenced_tables` from query jobs.
3. Create `USED_WITH` relationships between tables that appear in the same query, weighted by frequency and recency.
4. Require a minimum of 3 co-occurrences before creating an edge.
5. Provide CLI commands for ingestion and enrichment.
6. Add density monitoring to the statistics service.

### 3.2 Architecture

```
BigQuery INFORMATION_SCHEMA.JOBS
    |
    |  SELECT job_id, creation_time, referenced_tables, user_email
    |  FROM `region-us`.INFORMATION_SCHEMA.JOBS
    |  WHERE creation_time > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 90 DAY)
    |    AND statement_type IN ('SELECT', 'INSERT', 'MERGE', 'CREATE_TABLE_AS_SELECT')
    |    AND state = 'DONE'
    v
BigQueryUsageIngester (usage/ingestion.py)
    |
    |  For each job:
    |    1. Extract referenced_tables array
    |    2. Build entity_ids from project.dataset.table
    |    3. Create UsageEvent(event_type="query", entity_ids=[...])
    v
UsageEvent objects (stored in memory, not persisted)
    |
    v
CoOccurrenceAnalyzer (usage/co_occurrence.py)
    |
    |  1. Count pair co-occurrences with time decay
    |  2. Filter pairs with count < 3
    |  3. Calculate confidence = frequency * recency_weight
    |  4. Create USED_WITH relationships via Neo4jAdapter
    v
Neo4j: (Table)-[:USED_WITH {
    frequency: 47,
    confidence: 0.82,
    last_seen: "2026-02-05T...",
    discovery_strategy: "co_occurrence"
}]-(Table)
```

### 3.3 Data Model

#### 3.3.1 Usage Events (in-memory, not persisted as nodes)

Usage events are transient data used during analysis. They use the existing `UsageEvent` dataclass from `discovery/models.py` (line 264):

```python
@dataclass
class UsageEvent:
    event_id: str
    event_type: str  # "query"
    timestamp: datetime
    entity_ids: List[str]  # ["bigquery:p.d.table1", "bigquery:p.d.table2"]
    user_id: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
```

No new model needed. The existing `UsageEvent` from `knowledge_extraction.discovery.models` is reused.

#### 3.3.2 USED_WITH Relationship Properties

The `USED_WITH` relationship type already exists in the codebase: `DiscoveredRelationshipType.USED_WITH = "used_with"` (see `discovery/models.py` line 28) and `RelationshipType.QUERIED_TOGETHER = "QUERIED_TOGETHER"` (see `core/models.py` line 187).

We will use `QUERIED_TOGETHER` (already in the `RelationshipType` enum) as the Neo4j relationship type for consistency with existing code, with properties:

| Property | Type | Description | Example |
|----------|------|-------------|---------|
| `frequency` | Integer | Raw co-occurrence count | `47` |
| `weighted_frequency` | Float | Time-decay-weighted count | `38.5` |
| `confidence` | Float | Normalized confidence (0.0-1.0) | `0.82` |
| `last_seen` | DateTime | Most recent co-occurrence | `2026-02-05T14:30:00Z` |
| `first_seen` | DateTime | Earliest co-occurrence | `2025-11-01T09:00:00Z` |
| `discovery_strategy` | String | Always `"co_occurrence"` | `"co_occurrence"` |
| `last_verified` | DateTime | When this edge was last recalculated | `2026-02-06T10:00:00Z` |

### 3.4 Files to Create/Modify

#### 3.4.1 NEW: `knowledge_extraction/usage/__init__.py`

**Purpose**: Package initialization for usage analysis.

```python
"""
Usage Analysis Module.

Ingests query usage data from BigQuery INFORMATION_SCHEMA.JOBS
and creates co-occurrence relationships.
"""

from .ingestion import BigQueryUsageIngester
from .co_occurrence import CoOccurrenceAnalyzer
```

#### 3.4.2 NEW: `knowledge_extraction/usage/ingestion.py`

**Purpose**: Query BigQuery `INFORMATION_SCHEMA.JOBS` and convert results to `UsageEvent` objects.

```python
"""
BigQuery Usage Ingester.

Queries INFORMATION_SCHEMA.JOBS to extract table co-occurrence
patterns from query execution history.
"""

from datetime import datetime, timedelta
from typing import Iterator, List, Optional, TYPE_CHECKING

from google.cloud import bigquery
from google.cloud.bigquery import Client

from ..discovery.models import UsageEvent
from ..utils.logging import get_logger

if TYPE_CHECKING:
    pass

logger = get_logger(__name__)


class BigQueryUsageIngester:
    """
    Ingests usage events from BigQuery INFORMATION_SCHEMA.JOBS.

    Extracts referenced_tables from completed query jobs and
    converts them into UsageEvent objects for co-occurrence analysis.

    Example:
        >>> ingester = BigQueryUsageIngester(
        ...     project_id="my-project",
        ...     location="us",
        ...     lookback_days=90,
        ... )
        >>> events = list(ingester.ingest())
        >>> print(f"Ingested {len(events)} usage events")
    """

    # BigQuery query for extracting usage data
    USAGE_QUERY = """
    SELECT
        job_id,
        creation_time,
        user_email,
        referenced_tables,
        total_bytes_processed,
        total_slot_ms,
        statement_type
    FROM `{region}`.INFORMATION_SCHEMA.JOBS
    WHERE creation_time > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL {lookback_days} DAY)
      AND statement_type IN ('SELECT', 'INSERT', 'MERGE', 'CREATE_TABLE_AS_SELECT')
      AND state = 'DONE'
      AND error_result IS NULL
      AND ARRAY_LENGTH(referenced_tables) >= 2
    ORDER BY creation_time DESC
    """

    def __init__(
        self,
        project_id: str,
        location: str = "us",
        lookback_days: int = 90,
        client: Optional[Client] = None,
    ):
        """
        Initialize usage ingester.

        Args:
            project_id: GCP project ID
            location: BigQuery location for INFORMATION_SCHEMA (e.g., "us", "EU")
            lookback_days: How many days of history to query
            client: Optional pre-configured BigQuery client
        """
        self._project_id = project_id
        self._location = location
        self._lookback_days = lookback_days
        self._client = client or bigquery.Client(project=project_id)

    def ingest(self) -> Iterator[UsageEvent]:
        """
        Query INFORMATION_SCHEMA.JOBS and yield UsageEvent objects.

        Each job with 2+ referenced_tables becomes one UsageEvent
        with entity_ids set to the bigquery canonical IDs of the tables.

        Yields:
            UsageEvent for each qualifying job
        """
        query = self.USAGE_QUERY.format(
            region=f"region-{self._location}",
            lookback_days=self._lookback_days,
        )

        logger.info(
            f"Querying INFORMATION_SCHEMA.JOBS for {self._lookback_days} days",
            extra={"project_id": self._project_id, "location": self._location},
        )

        query_job = self._client.query(query)
        event_count = 0

        for row in query_job:
            # Extract referenced_tables
            referenced = row.get("referenced_tables", [])
            if not referenced or len(referenced) < 2:
                continue

            # Convert to canonical entity IDs
            entity_ids = []
            for table_ref in referenced:
                # referenced_tables contains structs with project_id, dataset_id, table_id
                project = table_ref.get("project_id", self._project_id)
                dataset = table_ref.get("dataset_id", "")
                table = table_ref.get("table_id", "")
                if dataset and table:
                    entity_id = f"bigquery:{project}.{dataset}.{table}"
                    entity_ids.append(entity_id)

            if len(entity_ids) < 2:
                continue

            event_count += 1
            yield UsageEvent(
                event_id=f"bq_job:{row['job_id']}",
                event_type="query",
                timestamp=row["creation_time"],
                entity_ids=entity_ids,
                user_id=row.get("user_email"),
                metadata={
                    "statement_type": row.get("statement_type"),
                    "bytes_processed": row.get("total_bytes_processed"),
                    "slot_ms": row.get("total_slot_ms"),
                },
            )

        logger.info(f"Ingested {event_count} usage events from INFORMATION_SCHEMA.JOBS")
```

**Key design choices:**
- Uses the `referenced_tables` field from `INFORMATION_SCHEMA.JOBS` directly -- no SQL parsing required.
- Filters to `ARRAY_LENGTH(referenced_tables) >= 2` at the SQL level for efficiency.
- Filters to completed jobs without errors (`state = 'DONE'`, `error_result IS NULL`).
- Converts BigQuery struct `{project_id, dataset_id, table_id}` to canonical ID format `bigquery:{project}.{dataset}.{table}` matching the format used by `BigQueryExtractor` (see `bigquery_extractor.py` line 563: `entity_id = f"bigquery:{self.config.project_id}.{dataset.dataset_id}"`).

#### 3.4.3 NEW: `knowledge_extraction/usage/co_occurrence.py`

**Purpose**: Analyze usage events and create `QUERIED_TOGETHER` relationships.

```python
"""
Co-Occurrence Analyzer.

Analyzes UsageEvent objects to find table pairs frequently
queried together and creates QUERIED_TOGETHER relationships.
"""

from collections import defaultdict
from datetime import datetime
from itertools import combinations
from typing import Any, Dict, List, Optional, Tuple, TYPE_CHECKING

from ..discovery.models import UsageEvent
from ..core.models import ExtractedRelationship, RelationshipType
from ..utils.logging import get_logger

if TYPE_CHECKING:
    from ..storage.neo4j_adapter import Neo4jAdapter

logger = get_logger(__name__)


class CoOccurrenceAnalyzer:
    """
    Analyzes query co-occurrence patterns and creates relationships.

    Uses time-decay weighting to prefer recent usage patterns.
    Requires a minimum of co-occurrences before creating an edge.

    Confidence formula:
        weighted_frequency = SUM(0.5^(days_ago / half_life_days))
        confidence = min(1.0, weighted_frequency / normalization_factor)

    The normalization_factor is the maximum weighted_frequency across
    all pairs, so the most co-occurring pair gets confidence ~1.0.

    Example:
        >>> analyzer = CoOccurrenceAnalyzer(
        ...     storage=neo4j_adapter,
        ...     min_co_occurrences=3,
        ...     half_life_days=30,
        ... )
        >>> result = analyzer.analyze_and_create(events)
        >>> print(f"Created {result['edges_created']} QUERIED_TOGETHER edges")
    """

    def __init__(
        self,
        storage: "Neo4jAdapter",
        min_co_occurrences: int = 3,
        half_life_days: int = 30,
    ):
        """
        Initialize analyzer.

        Args:
            storage: Neo4j adapter for creating relationships
            min_co_occurrences: Minimum raw count before creating edge
            half_life_days: Half-life for time decay weighting
        """
        self._storage = storage
        self._min_co_occurrences = min_co_occurrences
        self._half_life_days = half_life_days

    def analyze_and_create(
        self,
        events: List[UsageEvent],
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """
        Analyze events and create QUERIED_TOGETHER relationships.

        Args:
            events: Usage events to analyze
            dry_run: If True, compute pairs but don't create edges

        Returns:
            Dict with statistics: edges_created, pairs_found,
            pairs_below_threshold, events_processed
        """
        ...

    def _count_co_occurrences(
        self,
        events: List[UsageEvent],
    ) -> Tuple[
        Dict[Tuple[str, str], float],  # pair -> weighted count
        Dict[Tuple[str, str], int],    # pair -> raw count
        Dict[Tuple[str, str], datetime],  # pair -> last seen
        Dict[Tuple[str, str], datetime],  # pair -> first seen
    ]:
        """
        Count co-occurrences between table pairs with time decay.

        For each event, generates all 2-combinations of entity_ids
        and increments the pair count with a time-decay weight.

        Returns four dicts keyed by canonically-ordered (min_id, max_id) pairs.
        """
        ...

    def _calculate_time_weight(self, timestamp: datetime) -> float:
        """
        Calculate time decay weight using half-life formula.

        weight = 0.5^(days_ago / half_life_days)

        Matches the pattern in CoOccurrenceStrategy._calculate_time_weight()
        (see discovery/strategies/co_occurrence.py line 184).
        """
        ...

    def _create_edges(
        self,
        pairs: Dict[Tuple[str, str], float],
        raw_counts: Dict[Tuple[str, str], int],
        last_seen: Dict[Tuple[str, str], datetime],
        first_seen: Dict[Tuple[str, str], datetime],
        max_weighted: float,
    ) -> int:
        """
        Create QUERIED_TOGETHER edges in Neo4j for qualifying pairs.

        Uses MERGE to avoid duplicates. Updates properties if edge exists.

        Args:
            pairs: Weighted co-occurrence counts
            raw_counts: Raw co-occurrence counts
            last_seen: Most recent co-occurrence per pair
            first_seen: Earliest co-occurrence per pair
            max_weighted: Maximum weighted count (for normalization)

        Returns:
            Number of edges created/updated
        """
        edges_created = 0
        batch = []

        for (t1, t2), weighted_count in pairs.items():
            raw_count = raw_counts[(t1, t2)]

            # Skip below minimum threshold
            if raw_count < self._min_co_occurrences:
                continue

            # Normalize confidence
            confidence = min(1.0, weighted_count / max_weighted) if max_weighted > 0 else 0.5

            batch.append(ExtractedRelationship(
                source_id=t1,
                target_id=t2,
                type=RelationshipType.QUERIED_TOGETHER,
                properties={
                    "frequency": raw_count,
                    "weighted_frequency": round(weighted_count, 2),
                    "last_seen": last_seen[(t1, t2)].isoformat(),
                    "first_seen": first_seen[(t1, t2)].isoformat(),
                    "discovery_strategy": "co_occurrence",
                },
                confidence=confidence,
            ))

        if batch:
            self._storage.batch_create_relationships(batch)
            edges_created = len(batch)

        return edges_created
```

**Key design choices:**
- Reuses `ExtractedRelationship` and `RelationshipType.QUERIED_TOGETHER` from `core/models.py` (line 187).
- Uses `Neo4jAdapter.batch_create_relationships()` for efficient bulk edge creation (see `neo4j_adapter.py` line 536). This method uses MERGE semantics, so running twice is safe.
- Time decay formula matches `CoOccurrenceStrategy._calculate_time_weight()` (see `discovery/strategies/co_occurrence.py` line 184): `weight = 0.5^(days_ago / half_life_days)`.
- Confidence normalization: the pair with the highest weighted frequency gets confidence approaching 1.0. All others are proportional.

#### 3.4.4 MODIFY: `knowledge_extraction/cli.py`

**What changes:** Add two new subcommands to the existing `cli` click group.

**Command 1: `knowledge-extract ingest-usage`**

```python
@cli.command()
@click.pass_context
@click.option(
    "--project-id",
    required=True,
    help="GCP project ID for BigQuery INFORMATION_SCHEMA",
)
@click.option(
    "--location",
    default="us",
    help="BigQuery location (e.g., 'us', 'EU')",
)
@click.option(
    "--lookback-days",
    type=int,
    default=90,
    help="Days of query history to analyze",
)
@click.option(
    "--min-co-occurrences",
    type=int,
    default=3,
    help="Minimum co-occurrences to create edge",
)
@click.option(
    "--dry-run",
    is_flag=True,
    help="Analyze without creating edges",
)
@click.option(
    "--output",
    "-o",
    type=click.Path(path_type=Path),
    help="Output results to JSON file",
)
def ingest_usage(ctx, project_id, location, lookback_days,
                 min_co_occurrences, dry_run, output):
    """
    Ingest BigQuery query usage and create QUERIED_TOGETHER edges.

    Queries INFORMATION_SCHEMA.JOBS for table co-occurrence patterns
    and creates usage-based relationships in the knowledge graph.
    """
```

**Behavior:**
1. Initialize `PluginManager` to get Neo4j storage connection.
2. Create `BigQueryUsageIngester(project_id, location, lookback_days)`.
3. Collect events: `events = list(ingester.ingest())`.
4. Create `CoOccurrenceAnalyzer(storage, min_co_occurrences)`.
5. Run analysis: `result = analyzer.analyze_and_create(events, dry_run=dry_run)`.
6. Display results using rich table.
7. If `--output`, write JSON.

**Command 2: `knowledge-extract enrich`**

```python
@cli.command()
@click.pass_context
@click.option(
    "--strategy",
    "-s",
    type=click.Choice(["usage", "tags", "all"]),
    default="all",
    help="Enrichment strategy to run",
)
@click.option("--dry-run", is_flag=True, help="Show what would change without modifying graph")
def enrich(ctx, strategy, dry_run):
    """
    Run graph enrichment strategies.

    Adds usage-based relationships and propagates tags to increase
    graph density and classification coverage.
    """
```

This is a convenience wrapper that can run usage ingestion + tag propagation together.

#### 3.4.5 MODIFY: `knowledge_extraction/api/services/statistics_service.py`

**What changes:** Add density monitoring to `get_statistics()`. This extends the work started in Phase 21.2 (which added `avg_edges_per_node`).

Additional query for usage-based relationship stats:

```python
# Usage relationship statistics
usage_density_query = """
    MATCH ()-[r:QUERIED_TOGETHER]-()
    RETURN count(r) as usage_edges,
           avg(r.frequency) as avg_frequency,
           avg(r.confidence) as avg_confidence,
           max(r.frequency) as max_frequency
"""
```

New fields in response:
- `usage_edges`: Total QUERIED_TOGETHER edges
- `avg_usage_frequency`: Average co-occurrence frequency
- `density_target_progress`: `avg_edges_per_node / 5.0` (progress toward 5+ target)

### 3.5 BigQuery Query -- Exact SQL

```sql
SELECT
    job_id,
    creation_time,
    user_email,
    referenced_tables,
    total_bytes_processed,
    total_slot_ms,
    statement_type
FROM `region-us`.INFORMATION_SCHEMA.JOBS
WHERE creation_time > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 90 DAY)
  AND statement_type IN ('SELECT', 'INSERT', 'MERGE', 'CREATE_TABLE_AS_SELECT')
  AND state = 'DONE'
  AND error_result IS NULL
  AND ARRAY_LENGTH(referenced_tables) >= 2
ORDER BY creation_time DESC
```

**Notes:**
- `referenced_tables` is an `ARRAY<STRUCT<project_id STRING, dataset_id STRING, table_id STRING>>`.
- The `ARRAY_LENGTH >= 2` filter is critical: single-table queries cannot produce co-occurrences.
- `region-us` is parameterized by the `--location` CLI flag (becomes `region-EU`, `region-us`, etc.).
- The query requires `bigquery.jobs.list` permission on the project.

### 3.6 Co-occurrence Algorithm

```
Input: List[UsageEvent], each with entity_ids and timestamp

Step 1: Count Pairs
    pair_weighted = {}    # (table_a, table_b) -> weighted count
    pair_raw = {}         # (table_a, table_b) -> raw count
    pair_last_seen = {}   # (table_a, table_b) -> most recent timestamp
    pair_first_seen = {}  # (table_a, table_b) -> earliest timestamp

    For each event:
        weight = 0.5^(days_since_event / 30)   # half-life = 30 days
        tables = sorted(event.entity_ids)       # canonical ordering
        For each pair (a, b) in combinations(tables, 2):
            pair_weighted[(a,b)] += weight
            pair_raw[(a,b)] += 1
            pair_last_seen[(a,b)] = max(existing, event.timestamp)
            pair_first_seen[(a,b)] = min(existing, event.timestamp)

Step 2: Filter
    Remove pairs where pair_raw < min_co_occurrences (default: 3)

Step 3: Normalize
    max_weighted = max(pair_weighted.values())
    For each pair:
        confidence = min(1.0, pair_weighted[(a,b)] / max_weighted)

Step 4: Create Edges
    For each qualifying pair (a, b):
        MERGE (a)-[:QUERIED_TOGETHER]-(b)
        SET properties = {
            frequency: pair_raw[(a,b)],
            weighted_frequency: pair_weighted[(a,b)],
            confidence: confidence,
            last_seen: pair_last_seen[(a,b)],
            first_seen: pair_first_seen[(a,b)],
            discovery_strategy: "co_occurrence",
            last_verified: now()
        }
```

### 3.7 Test Strategy

| Test Type | Count | Description |
|-----------|-------|-------------|
| Unit: `ingestion.py` | ~5 | BigQuery query construction, event parsing, entity ID conversion |
| Unit: `co_occurrence.py` | ~8 | Pair counting, time decay, threshold filtering, confidence normalization |
| Unit: CLI commands | ~3 | Click command validation, argument parsing |
| Integration: end-to-end | ~4 | Mock BigQuery -> ingest -> analyze -> verify Neo4j edges |
| **Total** | **~20** | |

**Key test cases:**
- `test_pair_below_threshold_not_created` -- 2 co-occurrences with threshold 3 creates no edge
- `test_pair_at_threshold_created` -- exactly 3 co-occurrences creates edge
- `test_time_decay_weights_recent_higher` -- event from today has weight 1.0, event from 30 days ago has weight 0.5
- `test_confidence_normalization` -- highest-frequency pair gets confidence ~1.0
- `test_single_table_query_ignored` -- events with 1 entity_id produce no pairs
- `test_entity_id_format_matches_bigquery_extractor` -- canonical IDs match `bigquery:{project}.{dataset}.{table}`
- `test_idempotent_rerun` -- running twice does not create duplicate edges (MERGE)
- `test_dry_run_no_edges` -- dry_run=True computes statistics without Neo4j writes

---

## 4. Phase 21.5: Personalization Engine

### 4.1 Objectives

1. Make the same question return different context for different user roles.
2. Wire up the existing `user_role` parameter on `/fast/search` (line 589) and `/deep/context/generate` (line 57) that are currently accepted but ignored.
3. Store user profiles and preferences as `USER` nodes in Neo4j with `PREFERS` relationships.
4. Support 4 initial roles: Sales, Marketing, Finance, Engineering.
5. Integrate role scoring into the `ContextGenerator.generate()` method (see `context/generator.py` line 138).

### 4.2 Architecture

```
API Request
    |  user_role="sales", user_id="alice@example.com"
    v
Fast Router / Deep Router
    |
    |  Passes user_role and user_id to service layer
    v
RoleScorer (personalization/role_scorer.py)
    |
    |  1. Score each candidate entity by role relevance
    |  2. Boost entities matching role patterns (name, domain, ownership)
    |  3. Boost entities the user has PREFERS relationships to
    v
ContextGenerator.generate() (context/generator.py)
    |
    |  Uses role scores to re-rank recommended_tables
    |  and adjust relevance_scores in ContextPackage
    v
ContextPackage (context/models.py)
    |
    |  recommended_tables[i].relevance_score adjusted by role weight
    |  user_context populated with role and preferences
    v
API Response (role-personalized context)
```

### 4.3 Data Model

#### 4.3.1 USER Node in Neo4j

| Property | Type | Description | Example |
|----------|------|-------------|---------|
| `id` | String | `user:{user_id}` | `user:alice@example.com` |
| `user_id` | String | Email or identifier | `alice@example.com` |
| `role` | String | Primary role | `sales` |
| `department` | String (nullable) | Department | `Sales` |
| `created_at` | DateTime | When user was first seen | `2026-01-15T...` |
| `last_active` | DateTime | Last API interaction | `2026-02-06T...` |
| `query_count` | Integer | Total queries made | `142` |

The `USER_PREFERENCE` entity type already exists in `EntityType` enum (see `models.py` line 98). The `PREFERS` relationship type already exists in `RelationshipType` enum (see `models.py` line 195).

#### 4.3.2 PREFERS Relationship (USER -> Entity)

| Property | Type | Description | Example |
|----------|------|-------------|---------|
| `usage_count` | Integer | How many times user interacted with entity | `23` |
| `last_used` | DateTime | Last interaction | `2026-02-05T...` |
| `preference_score` | Float | Learned preference strength (0.0-1.0) | `0.85` |

#### 4.3.3 Role Relevance Scoring Model

Each entity gets a role relevance score based on three signals:

1. **Name pattern matching** (weight: 0.4) -- Does the entity name match patterns associated with the role?
2. **Domain/ownership matching** (weight: 0.3) -- Does the entity's domain, dataset, or owner match the role?
3. **User preference history** (weight: 0.3) -- Does this specific user (or users with this role) frequently access this entity?

**Role-to-pattern mappings:**

| Role | Name Patterns | Domain Patterns | Dataset Patterns |
|------|---------------|-----------------|------------------|
| Sales | `revenue`, `sales`, `orders`, `customers`, `deals`, `pipeline`, `quota` | `sales`, `revenue`, `crm` | `sales_*`, `crm_*` |
| Marketing | `campaign`, `leads`, `attribution`, `engagement`, `channel`, `conversion` | `marketing`, `campaigns`, `growth` | `marketing_*`, `growth_*` |
| Finance | `revenue`, `cost`, `budget`, `forecast`, `pl`, `balance`, `journal`, `invoice` | `finance`, `accounting`, `treasury` | `finance_*`, `accounting_*` |
| Engineering | `logs`, `events`, `metrics`, `errors`, `deployments`, `builds`, `pipelines` | `engineering`, `platform`, `infrastructure` | `eng_*`, `platform_*`, `logs_*` |

The final relevance score is:

```
role_score = (
    0.4 * name_pattern_score +
    0.3 * domain_match_score +
    0.3 * user_preference_score
)

adjusted_relevance = original_relevance * (1.0 + 0.5 * role_score)
```

The `0.5` factor means role scoring can boost relevance by up to 50%, but never reduces it below the original score.

### 4.4 Files to Create/Modify

#### 4.4.1 NEW: `knowledge_extraction/personalization/__init__.py`

**Purpose**: Package initialization.

```python
"""
Personalization Engine.

Provides role-based entity scoring, user preference storage,
and context personalization.
"""

from .models import UserProfile, RoleType, RoleRelevanceScore
from .role_scorer import RoleScorer
from .preferences import UserPreferenceStore
```

#### 4.4.2 NEW: `knowledge_extraction/personalization/models.py`

**Purpose**: Data models for user profiles, roles, and role relevance scores.

```python
"""
Data models for the Personalization Engine.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional


class RoleType(str, Enum):
    """Supported user roles for personalization."""
    SALES = "sales"
    MARKETING = "marketing"
    FINANCE = "finance"
    ENGINEERING = "engineering"

    @classmethod
    def from_string(cls, value: str) -> Optional["RoleType"]:
        """
        Parse a role string case-insensitively.

        Returns None for unrecognized roles (graceful degradation).
        """
        try:
            return cls(value.lower())
        except ValueError:
            return None


@dataclass
class UserProfile:
    """A user profile stored in Neo4j."""
    user_id: str
    role: Optional[RoleType] = None
    department: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.utcnow)
    last_active: datetime = field(default_factory=datetime.utcnow)
    query_count: int = 0
    preferred_entity_ids: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": f"user:{self.user_id}",
            "user_id": self.user_id,
            "role": self.role.value if self.role else None,
            "department": self.department,
            "created_at": self.created_at.isoformat(),
            "last_active": self.last_active.isoformat(),
            "query_count": self.query_count,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "UserProfile":
        return cls(
            user_id=data["user_id"],
            role=RoleType.from_string(data["role"]) if data.get("role") else None,
            department=data.get("department"),
            created_at=datetime.fromisoformat(data["created_at"])
                if data.get("created_at") else datetime.utcnow(),
            last_active=datetime.fromisoformat(data["last_active"])
                if data.get("last_active") else datetime.utcnow(),
            query_count=data.get("query_count", 0),
        )


@dataclass
class RoleRelevanceScore:
    """Score indicating how relevant an entity is to a specific role."""
    entity_id: str
    role: RoleType
    name_pattern_score: float = 0.0
    domain_match_score: float = 0.0
    user_preference_score: float = 0.0
    total_score: float = 0.0

    def calculate_total(self) -> float:
        """Calculate weighted total score."""
        self.total_score = (
            0.4 * self.name_pattern_score +
            0.3 * self.domain_match_score +
            0.3 * self.user_preference_score
        )
        return self.total_score
```

#### 4.4.3 NEW: `knowledge_extraction/personalization/role_scorer.py`

**Purpose**: Scores entities by relevance to a user role.

```python
"""
Role-Based Entity Scorer.

Scores entities based on their relevance to a specific user role
using name patterns, domain matching, and user preference history.
"""

import re
from typing import Any, Dict, List, Optional, TYPE_CHECKING

from .models import RoleType, RoleRelevanceScore, UserProfile
from ..utils.logging import get_logger

if TYPE_CHECKING:
    from ..storage.neo4j_adapter import Neo4jAdapter

logger = get_logger(__name__)


# Role -> name patterns (compiled regex for performance)
ROLE_NAME_PATTERNS: Dict[RoleType, List[re.Pattern]] = {
    RoleType.SALES: [
        re.compile(r"(?i)(revenue|sales|orders|customer|deal|pipeline|quota|booking|arr|mrr)"),
    ],
    RoleType.MARKETING: [
        re.compile(r"(?i)(campaign|lead|attribution|engagement|channel|conversion|funnel|cac|ltv)"),
    ],
    RoleType.FINANCE: [
        re.compile(r"(?i)(revenue|cost|budget|forecast|p[&_]?l|balance|journal|invoice|expense|margin)"),
    ],
    RoleType.ENGINEERING: [
        re.compile(r"(?i)(log|event|metric|error|deploy|build|pipeline|service|latency|uptime)"),
    ],
}

ROLE_DOMAIN_PATTERNS: Dict[RoleType, List[str]] = {
    RoleType.SALES: ["sales", "revenue", "crm", "customer"],
    RoleType.MARKETING: ["marketing", "campaigns", "growth", "acquisition"],
    RoleType.FINANCE: ["finance", "accounting", "treasury", "billing"],
    RoleType.ENGINEERING: ["engineering", "platform", "infrastructure", "observability"],
}


class RoleScorer:
    """
    Scores entities by role relevance.

    Uses three signals:
    1. Name pattern matching (weight: 0.4)
    2. Domain/ownership matching (weight: 0.3)
    3. User preference history (weight: 0.3)

    Example:
        >>> scorer = RoleScorer(storage)
        >>> scores = scorer.score_entities(
        ...     entity_ids=["bigquery:p.d.orders", "bigquery:p.d.logs"],
        ...     role=RoleType.SALES,
        ...     user_id="alice@example.com",
        ... )
        >>> for score in scores:
        ...     print(f"{score.entity_id}: {score.total_score:.2f}")
    """

    def __init__(self, storage: "Neo4jAdapter"):
        self._storage = storage

    def score_entities(
        self,
        entity_ids: List[str],
        role: RoleType,
        user_id: Optional[str] = None,
    ) -> List[RoleRelevanceScore]:
        """
        Score a list of entities by role relevance.

        Args:
            entity_ids: Entity IDs to score
            role: User role to score against
            user_id: Optional user ID for preference lookup

        Returns:
            List of RoleRelevanceScore, one per entity
        """
        scores = []
        # Batch-fetch entity properties from Neo4j
        entity_data = self._fetch_entity_data(entity_ids)
        # Batch-fetch user preferences if user_id provided
        preferences = self._fetch_user_preferences(user_id) if user_id else {}

        for entity_id in entity_ids:
            data = entity_data.get(entity_id, {})
            score = RoleRelevanceScore(entity_id=entity_id, role=role)

            # Signal 1: Name pattern matching
            score.name_pattern_score = self._score_name_patterns(
                data.get("name", ""), role
            )

            # Signal 2: Domain/ownership matching
            score.domain_match_score = self._score_domain_match(data, role)

            # Signal 3: User preference
            score.user_preference_score = preferences.get(entity_id, 0.0)

            score.calculate_total()
            scores.append(score)

        return scores

    def _score_name_patterns(self, name: str, role: RoleType) -> float:
        """
        Score entity name against role-specific patterns.

        Returns 1.0 if any pattern matches, 0.0 otherwise.
        """
        patterns = ROLE_NAME_PATTERNS.get(role, [])
        for pattern in patterns:
            if pattern.search(name):
                return 1.0
        return 0.0

    def _score_domain_match(
        self, entity_data: Dict[str, Any], role: RoleType
    ) -> float:
        """
        Score entity domain/dataset against role-specific domains.

        Checks entity properties: dataset, domain, schema, description.
        """
        domains = ROLE_DOMAIN_PATTERNS.get(role, [])
        searchable = " ".join([
            str(entity_data.get("dataset_id", "")),
            str(entity_data.get("domain", "")),
            str(entity_data.get("schema", "")),
            str(entity_data.get("description", "")),
        ]).lower()

        for domain in domains:
            if domain in searchable:
                return 1.0
        return 0.0

    def _fetch_entity_data(
        self, entity_ids: List[str]
    ) -> Dict[str, Dict[str, Any]]:
        """Fetch entity properties from Neo4j in a single query."""
        query = """
        MATCH (e:Entity)
        WHERE e.id IN $entity_ids
        RETURN e.id as id,
               e.name as name,
               e.dataset_id as dataset_id,
               e.domain as domain,
               e.schema as schema,
               e.description as description
        """
        results = self._storage.execute_query(query, {"entity_ids": entity_ids})
        return {r["id"]: r for r in results}

    def _fetch_user_preferences(
        self, user_id: str
    ) -> Dict[str, float]:
        """
        Fetch user preference scores from Neo4j.

        Returns dict mapping entity_id -> preference_score.
        """
        query = """
        MATCH (u:Entity {id: $user_id})-[r:PREFERS]->(e:Entity)
        RETURN e.id as entity_id,
               r.preference_score as score
        """
        results = self._storage.execute_query(
            query, {"user_id": f"user:{user_id}"}
        )
        return {r["entity_id"]: r.get("score", 0.5) for r in results}
```

#### 4.4.4 NEW: `knowledge_extraction/personalization/preferences.py`

**Purpose**: CRUD operations for USER nodes and PREFERS relationships in Neo4j.

```python
"""
User Preference Store.

Manages USER nodes and PREFERS relationships in Neo4j.
Tracks user interactions to build preference profiles.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional, TYPE_CHECKING

from .models import UserProfile, RoleType
from ..utils.logging import get_logger

if TYPE_CHECKING:
    from ..storage.neo4j_adapter import Neo4jAdapter

logger = get_logger(__name__)


class UserPreferenceStore:
    """
    CRUD operations for user preferences in Neo4j.

    Manages:
    - USER nodes (user profiles)
    - PREFERS relationships (user -> entity preferences)
    - Interaction tracking (query count, last active)
    """

    def __init__(self, storage: "Neo4jAdapter"):
        self._storage = storage

    def get_or_create_user(
        self,
        user_id: str,
        role: Optional[str] = None,
        department: Optional[str] = None,
    ) -> UserProfile:
        """
        Get or create a USER node in Neo4j.

        Uses MERGE to upsert. Updates last_active and role on each call.
        """
        query = """
        MERGE (u:Entity:User {id: $id})
        ON CREATE SET
            u.user_id = $user_id,
            u.role = $role,
            u.department = $department,
            u.entity_type = 'user',
            u.source_plugin = 'PersonalizationEngine',
            u.created_at = datetime(),
            u.last_active = datetime(),
            u.query_count = 0
        ON MATCH SET
            u.last_active = datetime(),
            u.query_count = coalesce(u.query_count, 0) + 1,
            u.role = CASE WHEN $role IS NOT NULL THEN $role ELSE u.role END
        RETURN u.user_id as user_id,
               u.role as role,
               u.department as department,
               u.created_at as created_at,
               u.last_active as last_active,
               u.query_count as query_count
        """
        results = self._storage.execute_query(query, {
            "id": f"user:{user_id}",
            "user_id": user_id,
            "role": role,
            "department": department,
        })

        if results:
            return UserProfile.from_dict(results[0])
        return UserProfile(user_id=user_id, role=RoleType.from_string(role) if role else None)

    def record_interaction(
        self,
        user_id: str,
        entity_ids: List[str],
    ) -> None:
        """
        Record that a user interacted with entities.

        Creates/updates PREFERS relationships with usage_count and last_used.
        """
        query = """
        MATCH (u:Entity {id: $user_id})
        MATCH (e:Entity)
        WHERE e.id IN $entity_ids
        MERGE (u)-[r:PREFERS]->(e)
        ON CREATE SET
            r.usage_count = 1,
            r.last_used = datetime(),
            r.preference_score = 0.5
        ON MATCH SET
            r.usage_count = coalesce(r.usage_count, 0) + 1,
            r.last_used = datetime(),
            r.preference_score = CASE
                WHEN r.usage_count > 20 THEN 0.95
                WHEN r.usage_count > 10 THEN 0.85
                WHEN r.usage_count > 5 THEN 0.75
                ELSE 0.5 + (r.usage_count * 0.05)
            END
        """
        self._storage.execute_query(query, {
            "user_id": f"user:{user_id}",
            "entity_ids": entity_ids,
        })

    def get_user_preferences(
        self,
        user_id: str,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        """
        Get a user's preferred entities, ordered by preference score.
        """
        query = """
        MATCH (u:Entity {id: $user_id})-[r:PREFERS]->(e:Entity)
        RETURN e.id as entity_id,
               e.name as name,
               e.entity_type as entity_type,
               r.usage_count as usage_count,
               r.preference_score as preference_score,
               r.last_used as last_used
        ORDER BY r.preference_score DESC
        LIMIT $limit
        """
        return self._storage.execute_query(query, {
            "user_id": f"user:{user_id}",
            "limit": limit,
        })
```

#### 4.4.5 MODIFY: `knowledge_extraction/context/generator.py`

**What changes:** Integrate role scoring into the context generation pipeline. The `generate()` method (line 138) currently accepts `user_context` but does not use the `role` field for scoring.

**Location of change:** Inside `ContextGenerator.generate()` (line 138-213), after Step 6 (traversal) and before Step 7 (packaging).

**New step inserted between Steps 6 and 7:**

```python
# Step 6.5: Apply role-based personalization
if parsed_user_context and parsed_user_context.role:
    from ..personalization import RoleScorer
    from ..personalization.models import RoleType

    role = RoleType.from_string(parsed_user_context.role)
    if role:
        scorer = RoleScorer(self._storage)
        table_ids = [t.canonical_id for t in traversal_result.recommended_tables]
        role_scores = scorer.score_entities(
            entity_ids=table_ids,
            role=role,
            user_id=parsed_user_context.user_id,
        )

        # Build lookup
        score_lookup = {s.entity_id: s.total_score for s in role_scores}

        # Adjust relevance scores
        for table in traversal_result.recommended_tables:
            role_boost = score_lookup.get(table.canonical_id, 0.0)
            table.relevance_score *= (1.0 + 0.5 * role_boost)

        # Re-sort by adjusted relevance
        traversal_result.recommended_tables.sort(
            key=lambda t: t.relevance_score, reverse=True
        )
```

**Also:** After context is generated, record the interaction for preference learning:

```python
# After packaging, record user interaction (non-blocking)
if parsed_user_context and parsed_user_context.user_id:
    try:
        from ..personalization.preferences import UserPreferenceStore
        store = UserPreferenceStore(self._storage)
        store.get_or_create_user(
            user_id=parsed_user_context.user_id,
            role=parsed_user_context.role,
        )
        table_ids = [t.canonical_id for t in traversal_result.recommended_tables[:5]]
        if table_ids:
            store.record_interaction(parsed_user_context.user_id, table_ids)
    except Exception as e:
        # Non-critical: don't fail context generation if preference tracking fails
        import logging
        logging.getLogger(__name__).warning(f"Failed to record user interaction: {e}")
```

**Key design choice:** The preference recording is wrapped in try/except so it never fails the primary context generation. Preference learning is opportunistic.

#### 4.4.6 MODIFY: `knowledge_extraction/api/routers/fast.py`

**What changes:** Wire up the existing `user_role` and `user_id` parameters in the `unified_search` endpoint (line 575).

Currently, `user_role` and `user_id` are passed to `HybridSearchRequest` (line 603-604) but the search implementation does not use them. The change is to add role-based re-ranking after search results are returned.

```python
# In unified_search(), after line 612 (response = await search.search(request)):

# Apply role-based personalization if role provided
if user_role and response.results:
    from ...personalization.role_scorer import RoleScorer
    from ...personalization.models import RoleType

    role = RoleType.from_string(user_role)
    if role:
        scorer = RoleScorer(search._storage)
        entity_ids = [r.get("entity_id", r.get("id", "")) for r in response.results]
        role_scores = scorer.score_entities(
            entity_ids=entity_ids,
            role=role,
            user_id=user_id,
        )
        score_lookup = {s.entity_id: s.total_score for s in role_scores}

        # Boost relevance scores
        for result in response.results:
            eid = result.get("entity_id", result.get("id", ""))
            role_boost = score_lookup.get(eid, 0.0)
            if "confidence" in result:
                result["confidence"] *= (1.0 + 0.5 * role_boost)
            result["role_relevance"] = role_boost

        # Re-sort by adjusted confidence
        response.results.sort(
            key=lambda r: r.get("confidence", 0), reverse=True
        )
```

#### 4.4.7 MODIFY: `knowledge_extraction/api/routers/deep.py`

**What changes:** The `generate_context` endpoint (line 268) already passes `user_role` through `user_context` dict (line 282: `user_context["role"] = request.user_role`). This is then passed to `generator.generate()` which now uses it via the Step 6.5 change in `context/generator.py`.

No code change needed in `deep.py` -- the wiring already exists. The change in `context/generator.py` (section 4.4.5) activates it.

#### 4.4.8 MODIFY: `knowledge_extraction/api/routers/search.py`

**What changes:** Add `user_role` and `user_id` query parameters to the `search_entities` endpoint (line 45).

```python
# Add to search_entities() parameters:
user_role: Optional[str] = Query(
    default=None,
    description="User role for personalized result ranking (sales, marketing, finance, engineering)"
),
user_id: Optional[str] = Query(
    default=None,
    description="User ID for preference-based personalization"
),
```

After search results are returned, apply role-based re-ranking (same pattern as `fast.py`).

### 4.5 Role Scoring Logic -- Detailed

The `RoleScorer.score_entities()` method combines three signals:

**Signal 1: Name Pattern Matching (weight: 0.4)**
- Checks entity `name` property against role-specific regex patterns.
- Returns 1.0 if any pattern matches, 0.0 otherwise.
- Example: For `RoleType.SALES`, the pattern `revenue|sales|orders|customer|deal` matches entity name `fct_sales_orders` -> score 1.0.

**Signal 2: Domain/Ownership Matching (weight: 0.3)**
- Checks entity properties: `dataset_id`, `domain`, `schema`, `description`.
- Concatenates all into a single lowercase string and checks for role domain keywords.
- Example: For `RoleType.FINANCE`, entity in dataset `finance_reporting` -> score 1.0.

**Signal 3: User Preference History (weight: 0.3)**
- Queries Neo4j for `PREFERS` relationships from the user to the entity.
- Returns the `preference_score` property if relationship exists, 0.0 otherwise.
- Score grows with usage: 5+ uses = 0.75, 10+ uses = 0.85, 20+ uses = 0.95.

**Final score calculation:**
```
role_score = 0.4 * name_pattern + 0.3 * domain_match + 0.3 * user_preference
adjusted_relevance = original_relevance * (1.0 + 0.5 * role_score)
```

This means:
- No role match (role_score=0): relevance unchanged (multiplied by 1.0)
- Full role match (role_score=1.0): relevance boosted by 50% (multiplied by 1.5)
- Partial match (role_score=0.6): relevance boosted by 30% (multiplied by 1.3)

### 4.6 Integration Points

1. **`ContextGenerator.generate()`** (context/generator.py line 138): New Step 6.5 applies role scoring after traversal, before packaging. The `UserContext.role` field (context/models.py line 296) is already parsed from `user_context["role"]`.

2. **`fast.py` unified_search** (line 575): `user_role` parameter (line 589) is already accepted. Now used to re-rank results via `RoleScorer`.

3. **`deep.py` generate_context** (line 268): `user_role` from `ContextGenerationRequest` (line 57) already flows into `user_context["role"]` (line 282). The `ContextGenerator` change activates it.

4. **`search.py` search_entities** (line 45): New `user_role` parameter added. Applied after search for re-ranking.

5. **Preference learning**: `UserPreferenceStore.record_interaction()` is called after each context generation, building the preference graph over time.

### 4.7 Test Strategy

| Test Type | Count | Description |
|-----------|-------|-------------|
| Unit: `models.py` | ~5 | RoleType parsing, UserProfile serialization, score calculation |
| Unit: `role_scorer.py` | ~10 | Name pattern scoring per role, domain matching, preference lookup, combined scoring |
| Unit: `preferences.py` | ~6 | User CRUD, interaction recording, preference score growth |
| Integration: API endpoints | ~8 | Fast search with role, deep context with role, search with role |
| Integration: context generator | ~4 | Role scoring integration, preference recording, no-role passthrough |
| E2E: personalization flow | ~3 | Create user -> query -> verify boosted results -> verify preferences recorded |
| **Total** | **~36** | |

**Key test cases:**
- `test_sales_role_boosts_revenue_tables` -- entity named `fct_revenue` gets higher relevance for Sales role
- `test_engineering_role_boosts_log_tables` -- entity named `service_logs` gets higher relevance for Engineering role
- `test_unknown_role_no_boost` -- unrecognized role returns original relevance unchanged
- `test_no_role_returns_original_ranking` -- when user_role is None, ranking is unchanged
- `test_preference_score_grows_with_usage` -- after 10 interactions, preference_score > 0.8
- `test_user_node_created_on_first_interaction` -- MERGE creates USER node
- `test_fast_search_with_role_reranks` -- `/fast/search?user_role=sales` returns sales-relevant results first
- `test_context_generator_respects_role` -- `ContextGenerator.generate(user_context={"role": "finance"})` boosts finance entities

---

## 5. Cross-Phase Dependencies

```
Phase 21.1 (Confidence)
    |
    v
Phase 21.2 (Entity Resolution)
    |
    +-------+-------+
    |       |       |
    v       v       v
  21.3    21.4    21.5
  Tags    Dense   Personal.
    |       |       |
    +-------+-------+
    |
    v
  All three can run in parallel after 21.2
  (no dependencies between 21.3, 21.4, 21.5)
```

### Dependencies on 21.1 / 21.2

| Phase | Depends On | Why |
|-------|-----------|-----|
| 21.3 | 21.1 | Tag propagation creates `HAS_TAG` relationships that need `confidence` from the confidence module |
| 21.3 | 21.2 | Tag propagation walks lineage edges; `SAME_AS` edges from entity resolution enable cross-system propagation |
| 21.4 | 21.1 | `QUERIED_TOGETHER` edges need confidence values from `confidence.py` |
| 21.4 | 21.2 | Density metrics from 21.2 statistics service provide the baseline measurement |
| 21.5 | 21.2 | User preference store creates `PREFERS` relationships that need confidence infrastructure |
| 21.5 | 21.2 | `SAME_AS` edges allow personalization to see entities across systems as one concept |

### Inter-Phase Dependencies (21.3 / 21.4 / 21.5)

**None.** Phases 21.3, 21.4, and 21.5 are independent and can be implemented in parallel. They do not depend on each other.

However, there are synergies:
- 21.4 (dense graph) improves 21.5 (personalization) by providing `QUERIED_TOGETHER` edges that inform user preference patterns.
- 21.3 (tags) improves 21.5 (personalization) by allowing role-specific tag awareness (e.g., Finance users see FINANCIAL-tagged entities first).

These synergies are **not** blocking dependencies -- they are future enhancements.

---

## 6. Risk Assessment

| Risk | Phase | Severity | Probability | Mitigation |
|------|-------|----------|-------------|------------|
| **BigQuery INFORMATION_SCHEMA.JOBS permission denied** | 21.4 | High | Medium | Requires `bigquery.jobs.list` at project level. Document permission requirements. Fail gracefully with helpful error. |
| **INFORMATION_SCHEMA.JOBS returns no results** | 21.4 | Medium | Medium | May happen in new projects with little query history. Detect empty results early and log warning. |
| **Tag propagation creates explosion of propagated tags** | 21.3 | Medium | Medium | Confidence threshold (0.3) and max depth (10) limit propagation. Monitor tag count in statistics. |
| **Role scoring too aggressive -- over-filters results** | 21.5 | Medium | Low | Role scoring only boosts (up to 50%), never penalizes. Original relevance is preserved as the floor. |
| **Circular lineage causes infinite propagation loop** | 21.3 | High | Low | Cycle detection via `visited` set. Hard limit on depth. |
| **Large number of co-occurrence pairs overwhelms Neo4j** | 21.4 | Medium | Medium | The minimum threshold (3) and batch creation via `batch_create_relationships()` limit impact. Monitor edge count. |
| **User preference recording slows down context generation** | 21.5 | Low | Low | Wrapped in try/except, non-blocking. Preference tracking is fire-and-forget. |
| **Transformation type detection is inaccurate** | 21.3 | Medium | High | Start with UNKNOWN for unrecognized transformations (0.7 confidence multiplier). Improve heuristics over time. |
| **SDP infotype format changes** | 21.3 | Low | Low | Taxonomy mapping defaults to SENSITIVITY for unknown infotypes. Easy to extend mapping. |

---

## 7. Success Criteria

### Phase 21.3 Success Criteria

| Criterion | Measurable Target |
|-----------|-------------------|
| Tag ingestion API works | `POST /tags/ingest` accepts and stores tags |
| SDP infotypes mapped | All 20+ SDP infotypes map to categories |
| Propagation walks lineage | Tags propagate at least 2 hops along DERIVED_FROM edges |
| Aggregation removes PII | PII tag does NOT appear on downstream entity after aggregation |
| Hash converts PII | PII becomes PII_ANONYMIZED after hash transformation |
| Confidence degrades | Propagated tags have lower confidence than source tags |
| Cycle detection works | Circular lineage does not cause infinite loop |
| Tests pass | 41+ new tests, all green |

### Phase 21.4 Success Criteria

| Criterion | Measurable Target |
|-----------|-------------------|
| Usage ingestion works | `ingest-usage` CLI reads from INFORMATION_SCHEMA.JOBS |
| Co-occurrence edges created | At least 1 QUERIED_TOGETHER edge on any project with query history |
| Minimum threshold respected | Pairs with < 3 co-occurrences do NOT get edges |
| Density increases | `avg_edges_per_node` increases after ingestion |
| Confidence normalized | No QUERIED_TOGETHER edge has confidence > 1.0 |
| Idempotent | Running twice does not create duplicate edges |
| Density monitoring | `GET /statistics` shows `usage_edges` and `density_target_progress` |
| Tests pass | 20+ new tests, all green |

### Phase 21.5 Success Criteria

| Criterion | Measurable Target |
|-----------|-------------------|
| Role scoring works | Sales role boosts revenue-related entities |
| Different roles get different results | Same query with role=sales vs role=engineering returns different top-5 |
| User preferences recorded | USER node and PREFERS edges created after context generation |
| Preference score grows | After 10+ interactions, preference_score > 0.8 |
| No-role passthrough | When user_role is None, results are unchanged |
| Fast search personalized | `/fast/search?user_role=sales` re-ranks results |
| Deep context personalized | `/deep/context/generate` with user_role uses role scoring |
| Search router updated | `/search?user_role=sales` re-ranks results |
| Tests pass | 36+ new tests, all green |

---

## 8. Estimated Effort

### Phase 21.3: Tag Propagation Engine

| Task | Files | Estimated Hours |
|------|-------|-----------------|
| Create `tags/__init__.py` | 1 new | 0.5h |
| Create `tags/models.py` | 1 new | 2h |
| Create `tags/taxonomy.py` | 1 new | 1.5h |
| Create `tags/rules.py` | 1 new | 3h |
| Create `tags/propagation.py` | 1 new | 6h |
| Create `api/routers/tags.py` | 1 new | 4h |
| Modify `api/routers/__init__.py` | 1 | 0.5h |
| Modify `api/main.py` | 1 | 0.5h |
| Write unit tests (taxonomy, rules, models) | 1 new | 3h |
| Write unit tests (propagation) | 1 new | 4h |
| Write integration tests (API endpoints) | 1 new | 3h |
| Write E2E tests (full propagation) | 1 new | 3h |
| **Subtotal** | **12 files (8 new, 2 modified, 4 test)** | **31h** |

### Phase 21.4: Dense Graph Construction

| Task | Files | Estimated Hours |
|------|-------|-----------------|
| Create `usage/__init__.py` | 1 new | 0.5h |
| Create `usage/ingestion.py` | 1 new | 4h |
| Create `usage/co_occurrence.py` | 1 new | 5h |
| Modify `cli.py` (ingest-usage, enrich) | 1 | 3h |
| Modify `statistics_service.py` (density) | 1 | 2h |
| Write unit tests (ingestion) | 1 new | 2h |
| Write unit tests (co_occurrence) | 1 new | 3h |
| Write integration tests (CLI, end-to-end) | 1 new | 3h |
| **Subtotal** | **8 files (5 new, 2 modified, 3 test)** | **22.5h** |

### Phase 21.5: Personalization Engine

| Task | Files | Estimated Hours |
|------|-------|-----------------|
| Create `personalization/__init__.py` | 1 new | 0.5h |
| Create `personalization/models.py` | 1 new | 2h |
| Create `personalization/role_scorer.py` | 1 new | 4h |
| Create `personalization/preferences.py` | 1 new | 3h |
| Modify `context/generator.py` (role integration) | 1 | 3h |
| Modify `api/routers/fast.py` (wire up user_role) | 1 | 2h |
| Modify `api/routers/search.py` (add user_role) | 1 | 1.5h |
| Write unit tests (models, scorer, preferences) | 2 new | 5h |
| Write integration tests (API, context gen) | 1 new | 4h |
| Write E2E tests (full personalization) | 1 new | 3h |
| **Subtotal** | **11 files (7 new, 3 modified, 4 test)** | **28h** |

### Total Across All Three Phases

| Phase | Files | Hours |
|-------|-------|-------|
| 21.3 Tag Propagation | 12 (8 new, 2 modified, 4 test) | 31h |
| 21.4 Dense Graph | 8 (5 new, 2 modified, 3 test) | 22.5h |
| 21.5 Personalization | 11 (7 new, 3 modified, 4 test) | 28h |
| **Total** | **31 files (20 new, 7 modified, 11 test)** | **81.5h** |

**Note:** `deep.py` requires no code changes -- the existing wiring activates automatically when `context/generator.py` is modified. The `api/routers/__init__.py` and `api/main.py` modifications are shared across phases but counted once.
