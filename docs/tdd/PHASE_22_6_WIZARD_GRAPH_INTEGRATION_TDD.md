# Phase 22.6: Wizard ↔ Graph Integration — Technical Design Document

**Version**: 1.0
**Date**: 2026-03-05
**Status**: Planning
**Priority**: HIGH (bridges Wizard provenance with Graph Explorer visualization)
**Effort**: ~90 hours (5 sub-phases)
**Tech Stack**: React 19, Vite 7, TypeScript 5.9, Tailwind CSS 4, Cytoscape.js 3.33
**Depends on**: Phase 22.2 (Lineage) ✅, Phase 22.4 (Governance) ✅, Wizard backend ✅, Wizard UI ✅
**PRD**: `docs/design/WIZARD_GRAPH_INTEGRATION_PRD.md`
**Parent TDD**: `docs/tdd/PHASE_22_GRAPH_EXPLORER_UI_TDD.md`

---

## Table of Contents

1. [Context](#1-context)
2. [Sub-Phase 22.6.1: Backend — Activity & Status Endpoints](#sub-phase-2261)
3. [Sub-Phase 22.6.2: Frontend — Real-Time Activity & Badges on Graph](#sub-phase-2262)
4. [Sub-Phase 22.6.3: Frontend — Context Detail Panel & Overlay](#sub-phase-2263)
5. [Sub-Phase 22.6.4: Frontend — Bidirectional Navigation](#sub-phase-2264)
6. [Sub-Phase 22.6.5: Integration Testing](#sub-phase-2265)
7. [Cross-Cutting Concerns](#7-cross-cutting-concerns)

---

## 1. Context

### 1.1 Problem Statement

The Metadata Wizard generates descriptions by consulting ~8 categories of graph context (upstream lineage, downstream lineage, glossary terms, dbt links, usage stats, quality info, tags, semantic layer), but this rich provenance is invisible to users. The `context_snapshot` stored on every `DraftVersion` node in Neo4j is never surfaced. Conversely, users browsing the Graph Explorer, Lineage, or Governance pages have no way to see generation activity or trigger generation from their current view.

### 1.2 What We Are Building

Bidirectional integration between the Wizard and all graph visualization pages:

1. **Real-time activity** — Pulsing nodes on graph pages while the Wizard generates descriptions
2. **Historical provenance** — Persistent badges showing draft status (pending/accepted/published)
3. **Context detail panel** — Slide-out showing all context sources grouped by 8 categories
4. **Context overlay** — Dim non-contributing nodes, highlight context-contributing nodes with teal rings
5. **Bidirectional navigation** — Wizard → "View Context Graph" and Lineage → "Generate Description"

### 1.3 Dependency Chain

```
22.6.1 (Backend endpoints) ───→ 22.6.2 (Activity + Badges)
                                        │
                                        └───→ 22.6.3 (Context Panel + Overlay)
                                                      │
                                                      └───→ 22.6.4 (Navigation)
                                                                    │
                                                                    └───→ 22.6.5 (Testing)
```

### 1.4 Key Architectural Decisions

| Decision | Detail |
|----------|--------|
| Polling, not WebSocket | 3s polling via `setInterval` is sufficient; avoids WebSocket infrastructure |
| Node data attributes | Wizard state encoded as Cytoscape node `data` attributes (`wizard_status`, `draft_status`), same pattern as existing `discovery_source` attribute |
| Overlay via CSS classes | Context overlay uses `addClass`/`removeClass` on Cytoscape elements, matching existing `.selected`, `.sibling`, `.filtered` patterns |
| Panel reuses EntityDetailPanel pattern | `ContextDetailPanel` is a 400px right slide-out, same as `EntityDetailPanel` |
| Context categories from `context_snapshot` | Backend decomposes the already-stored `context_snapshot` JSON; no new data collection needed |
| `visibility-change` pause | Polling pauses when `document.hidden === true` to save bandwidth |

---

<a name="sub-phase-2261"></a>
## Sub-Phase 22.6.1: Backend — Activity & Status Endpoints

**Component**: 3 new API endpoints, 8 new Pydantic models, method additions to existing classes
**Depends on**: Wizard backend (complete)
**Effort**: 15 hours

### 2.1 Overview

Add three lightweight endpoints to expose Wizard job activity, per-entity context breakdowns, and a bulk draft-status map. All read from existing data (in-memory job state + Neo4j `DraftVersion` nodes).

### 2.2 Requirements

| ID | Requirement | Priority | PRD Ref |
|----|-------------|----------|---------|
| B1 | `GET /wizard/activity` returns all active jobs with entity statuses | Must | W1, W3, W4 |
| B2 | `GET /wizard/activity/context/{entity_id}` returns structured context breakdown | Must | W2, W5 |
| B3 | `GET /wizard/drafts/status-map` returns `{entity_id: draft_status}` for all entities with drafts | Must | W18 |
| B4 | Activity endpoint includes `context_entity_ids` flat list | Must | W3 |
| B5 | Activity endpoint includes `batch_progress` for batch jobs | Must | W4 |
| B6 | Context breakdown decomposes into 8 categories | Must | W5 |

### 2.3 New Pydantic Models

**File**: `knowledge_extraction/wizard/models.py` — append after existing models:

```python
from enum import Enum
from typing import List, Optional, Dict, Any
from pydantic import BaseModel


class EntityGenerationStatus(str, Enum):
    """Fine-grained status for individual entities within a job."""
    QUEUED = "queued"
    ASSEMBLING = "assembling"
    GENERATING = "generating"
    COMPLETED = "completed"
    FAILED = "failed"


class BatchProgress(BaseModel):
    """Progress tracking for batch generation jobs."""
    total: int
    completed: int
    failed: int
    current_entity_id: Optional[str] = None
    queued_entity_ids: List[str] = []


class ActiveJob(BaseModel):
    """A running or recently completed job in the activity feed."""
    job_id: str
    entity_id: str
    status: JobStatus  # existing enum: PENDING, RUNNING, COMPLETED, FAILED, CANCELLED
    progress: Optional[BatchProgress] = None
    started_at: str
    context_entity_ids: List[str] = []


class WizardActivity(BaseModel):
    """Full activity snapshot for the polling endpoint."""
    active_jobs: List[ActiveJob]
    entity_statuses: Dict[str, EntityGenerationStatus]
    # Maps entity_id → fine-grained status for all entities across active jobs


class ContextEntity(BaseModel):
    """An entity that contributed to context assembly."""
    entity_id: str
    entity_type: str
    name: str
    contribution: str  # Human-readable: "Upstream source (depth 2)"


class ConfidenceBreakdownModel(BaseModel):
    """Breakdown of confidence score by source category."""
    base: float = 0.5
    lineage: bool = False     # +0.1
    glossary: bool = False    # +0.1
    dbt_docs: bool = False    # +0.1
    usage: bool = False       # +0.1
    quality: bool = False     # +0.1


class ContextBreakdown(BaseModel):
    """Structured decomposition of context_snapshot by category."""
    entity_id: str
    entity_name: str
    strategy: GenerationStrategy  # existing enum
    confidence: float
    confidence_breakdown: ConfidenceBreakdownModel
    categories: Dict[str, Any]
    # Keys: upstream_lineage, downstream_lineage, glossary_terms,
    #        dbt_links, usage_stats, quality_info, tags, semantic_layer
    # Values: List[ContextEntity] for entity categories,
    #         dict for usage_stats/quality_info, List[dict] for tags
    all_entity_ids: List[str]  # Flat list for graph highlighting


class DraftStatusMap(BaseModel):
    """Lightweight map of all entity draft statuses."""
    statuses: Dict[str, DraftStatus]  # entity_id → DraftStatus
    total: int
```

### 2.4 Method Additions

#### `knowledge_extraction/wizard/job_manager.py` — Add `get_active_jobs()`

```python
def get_active_jobs(self) -> List[WizardJob]:
    """Return all jobs with status PENDING or RUNNING."""
    return [
        job for job in self._jobs.values()
        if job.status in (JobStatus.PENDING, JobStatus.RUNNING)
    ]
```

> **Note**: `_jobs` is the existing `Dict[str, WizardJob]` in-memory store. No new storage needed.

#### `knowledge_extraction/wizard/draft_store.py` — Add `get_draft_status_map()`

```python
async def get_draft_status_map(self) -> Dict[str, str]:
    """Return {entity_id: status} for all current drafts. Single indexed Cypher query."""
    query = """
        MATCH (d:DraftVersion {is_current: true})
        RETURN d.entity_id AS entity_id, d.status AS status
    """
    results = self.storage.run_query(query)
    return {r["entity_id"]: r["status"] for r in results}
```

> **Performance**: Uses the existing `draft_is_current` index. Expected < 100ms for < 1000 drafts.

#### `knowledge_extraction/wizard/service.py` — Add `get_activity()` and `get_context_breakdown()`

```python
async def get_activity(self) -> WizardActivity:
    """Build activity snapshot from in-memory job state."""
    active_jobs_raw = self.job_manager.get_active_jobs()
    active_jobs = []
    entity_statuses: Dict[str, EntityGenerationStatus] = {}

    for job in active_jobs_raw:
        # Extract context_entity_ids from job result if available
        context_ids = []
        if job.result and hasattr(job.result, 'context_stats'):
            context_ids = job.result.context_stats.get('entity_ids', [])

        active_jobs.append(ActiveJob(
            job_id=job.job_id,
            entity_id=job.entity_id,
            status=job.status,
            progress=self._extract_batch_progress(job),
            started_at=job.created_at,
            context_entity_ids=context_ids,
        ))

        # Map entity statuses from job progress
        if job.progress and 'entity_statuses' in job.progress:
            for eid, status in job.progress['entity_statuses'].items():
                entity_statuses[eid] = EntityGenerationStatus(status)
        elif job.status == JobStatus.RUNNING:
            entity_statuses[job.entity_id] = EntityGenerationStatus.GENERATING
        elif job.status == JobStatus.PENDING:
            entity_statuses[job.entity_id] = EntityGenerationStatus.QUEUED

    return WizardActivity(
        active_jobs=active_jobs,
        entity_statuses=entity_statuses,
    )


async def get_context_breakdown(self, entity_id: str) -> ContextBreakdown:
    """Decompose a draft's context_snapshot into structured categories."""
    draft = self.draft_store.get_current_draft(entity_id)
    if not draft:
        raise ValueError(f"No draft found for entity {entity_id}")

    snapshot = draft.context_snapshot or {}

    # Build category-grouped entities
    categories = {
        "upstream_lineage": self._snapshot_to_entities(
            snapshot.get("upstream_tables", []), "Upstream source"
        ),
        "downstream_lineage": self._snapshot_to_entities(
            snapshot.get("downstream_tables", []), "Downstream consumer"
        ),
        "glossary_terms": self._snapshot_to_entities(
            snapshot.get("glossary_terms", []), "Glossary term"
        ),
        "dbt_links": self._build_dbt_entities(snapshot),
        "usage_stats": snapshot.get("usage_stats"),
        "quality_info": snapshot.get("quality_info"),
        "tags": snapshot.get("tags", []),
        "semantic_layer": self._snapshot_to_entities(
            snapshot.get("semantic_layer", []), "Semantic model"
        ),
    }

    # Collect all entity IDs
    all_ids = self._collect_entity_ids(snapshot)

    # Build confidence breakdown
    cb = ConfidenceBreakdownModel(
        lineage=bool(snapshot.get("upstream_tables")),
        glossary=bool(snapshot.get("glossary_terms")),
        dbt_docs=bool(snapshot.get("dbt_description")),
        usage=bool(snapshot.get("usage_stats")),
        quality=bool(snapshot.get("quality_info", {}).get("test_count", 0)),
    )

    return ContextBreakdown(
        entity_id=entity_id,
        entity_name=snapshot.get("name", draft.entity_name),
        strategy=draft.strategy,
        confidence=draft.confidence,
        confidence_breakdown=cb,
        categories=categories,
        all_entity_ids=all_ids,
    )
```

**Private helpers** (also in `service.py`):

```python
def _snapshot_to_entities(
    self, items: List[Dict], contribution_prefix: str
) -> List[ContextEntity]:
    """Convert context_snapshot list items to ContextEntity models."""
    entities = []
    for item in items:
        eid = item.get("entity_id", "")
        if not eid:
            continue
        entities.append(ContextEntity(
            entity_id=eid,
            entity_type=item.get("entity_type", "unknown"),
            name=item.get("name") or item.get("term", ""),
            contribution=f"{contribution_prefix} — {item.get('relationship_type', '')}",
        ))
    return entities


def _build_dbt_entities(self, snapshot: Dict) -> List[ContextEntity]:
    """Extract dbt link from snapshot (dbt_model_name + dbt_description)."""
    if not snapshot.get("dbt_model_name"):
        return []
    return [ContextEntity(
        entity_id="",  # dbt model ID not stored in snapshot — lookup if needed
        entity_type="dbt_model",
        name=snapshot["dbt_model_name"],
        contribution=f"dbt model — provided description ({len(snapshot.get('dbt_description', ''))} chars)",
    )]


def _collect_entity_ids(self, snapshot: Dict) -> List[str]:
    """Flatten all entity IDs from context_snapshot."""
    ids = set()
    for key in ("upstream_tables", "downstream_tables", "glossary_terms", "semantic_layer"):
        for item in snapshot.get(key, []):
            eid = item.get("entity_id")
            if eid:
                ids.add(eid)
    return list(ids)


def _extract_batch_progress(self, job: WizardJob) -> Optional[BatchProgress]:
    """Extract BatchProgress from job.progress dict if it's a batch job."""
    prog = job.progress or {}
    if "total" not in prog:
        return None
    return BatchProgress(
        total=prog["total"],
        completed=prog.get("completed", 0),
        failed=prog.get("failed", 0),
        current_entity_id=prog.get("current_entity_id"),
        queued_entity_ids=prog.get("queued_entity_ids", []),
    )
```

### 2.5 New API Endpoints

**File**: `knowledge_extraction/api/routers/wizard.py` — append after existing endpoints:

```python
@router.get("/activity", response_model=WizardActivity)
async def get_wizard_activity(
    storage=Depends(get_storage),
):
    """Get current wizard generation activity for graph page overlays."""
    service = WizardService(storage)
    return await service.get_activity()


@router.get("/activity/context/{entity_id:path}", response_model=ContextBreakdown)
async def get_wizard_context_breakdown(
    entity_id: str,
    storage=Depends(get_storage),
):
    """Get structured context breakdown for an entity's current draft."""
    service = WizardService(storage)
    try:
        return await service.get_context_breakdown(entity_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/drafts/status-map", response_model=DraftStatusMap)
async def get_draft_status_map(
    storage=Depends(get_storage),
):
    """Lightweight map of all entity draft statuses for graph badges."""
    service = WizardService(storage)
    statuses = await service.draft_store.get_draft_status_map()
    return DraftStatusMap(statuses=statuses, total=len(statuses))
```

### 2.6 Context Assembler Enhancement

**File**: `knowledge_extraction/wizard/context_assembler.py`

The existing `_query_upstream_lineage`, `_query_downstream_lineage`, `_query_glossary_terms`, and `_query_semantic_layer` methods already return `entity_id` in their result dicts. No changes needed to the assembler itself — the `_collect_entity_ids()` method on `WizardService` reads these from the serialized `context_snapshot`.

However, for glossary terms, the current query returns `{term, definition, match_type}` without `entity_id`. This needs a small enhancement:

```python
# In _query_glossary_terms — add entity_id to RETURN clause
# Before:
#   RETURN term.name AS term, term.properties.definition AS definition,
#          type(r) AS match_type
# After:
#   RETURN term.canonical_id AS entity_id, term.name AS term,
#          term.properties.definition AS definition, type(r) AS match_type
```

Similarly for `_query_semantic_layer`:

```python
# Add entity_id to semantic layer results
# Before:
#   RETURN m.name AS metric_name, ...
# After:
#   RETURN m.canonical_id AS entity_id, m.name AS metric_name, ...
```

### 2.7 Testing Strategy

| Test | Type | What |
|------|------|------|
| Activity endpoint returns active jobs | Unit | Mock job manager with 2 active jobs |
| Activity endpoint returns empty when no jobs | Unit | Empty activity response |
| Context breakdown decomposes all 8 categories | Unit | Mock draft with full context_snapshot |
| Context breakdown handles missing categories | Unit | Partial snapshot → empty lists |
| Status map returns all current drafts | Integration | 3 drafts in Neo4j → 3 entries in map |
| Status map is empty when no drafts | Unit | Empty dict response |
| Confidence breakdown flags correct sources | Unit | Snapshot with lineage+glossary → both true |

### 2.8 Success Criteria

- [ ] `GET /wizard/activity` returns `WizardActivity` with active jobs and entity statuses
- [ ] `GET /wizard/activity/context/{entity_id}` decomposes context into 8 categories
- [ ] `GET /wizard/drafts/status-map` returns `{entity_id: status}` for all drafts
- [ ] Context breakdown includes `all_entity_ids` flat list for graph highlighting
- [ ] Batch progress populated for batch jobs
- [ ] Confidence breakdown correctly identifies which sources contributed
- [ ] All 3 endpoints respond in < 100ms

### 2.9 Implementation Sequence

| Step | Task | Hours |
|------|------|-------|
| 1 | Add 8 Pydantic models to `wizard/models.py` | 2 |
| 2 | Add `get_active_jobs()` to `job_manager.py` | 1 |
| 3 | Add `get_draft_status_map()` to `draft_store.py` | 1 |
| 4 | Add `get_activity()` + `get_context_breakdown()` to `service.py` | 4 |
| 5 | Add glossary/semantic `entity_id` to context_assembler queries | 1 |
| 6 | Add 3 endpoints to `wizard.py` router | 2 |
| 7 | Unit tests | 4 |

---

<a name="sub-phase-2262"></a>
## Sub-Phase 22.6.2: Frontend — Real-Time Activity & Draft Status Badges

**Component**: WizardActivityContext, GraphCanvas extensions, WizardActivityTicker
**Depends on**: Sub-Phase 22.6.1
**Effort**: 22 hours

### 3.1 Overview

Add a React context that polls `/wizard/activity` every 3 seconds, extend `GraphCanvas` with wizard-specific node data attributes and Cytoscape stylesheet selectors, and display generation progress via a ticker banner.

### 3.2 Requirements

| ID | Requirement | Priority | PRD Ref |
|----|-------------|----------|---------|
| F1 | `WizardActivityContext` polls every 3s when graph pages mounted | Must | W6 |
| F2 | Generating nodes pulse with teal glow | Must | W7 |
| F3 | Queued nodes show dashed teal border | Should | W8 |
| F4 | Context-read nodes pulse with amber glow | Should | W9 |
| F5 | Completed nodes show purple "draft ready" badge | Must | W10 |
| F6 | Activity ticker banner with progress | Should | W11 |
| F7 | Animations respect `prefers-reduced-motion` | Must | W12 |
| F8 | Polling pauses on hidden tab | Should | W13 |
| F9 | Pending drafts show purple dot badge | Must | W14 |
| F10 | Accepted/edited drafts show green dot badge | Must | W15 |
| F11 | Published drafts show filled green dot badge | Should | W16 |
| F12 | Undocumented entities show gray dot badge | Should | W17 |
| F13 | Status map fetched once on mount, refreshed on job completion | Must | W19 |

### 3.3 New TypeScript Types

**File**: `ui/src/api/types.ts` — append:

```typescript
// --- Wizard Activity (Phase 22.6) ---

export type EntityGenerationStatus =
  | 'queued'
  | 'assembling'
  | 'generating'
  | 'completed'
  | 'failed';

export interface BatchProgress {
  total: number;
  completed: number;
  failed: number;
  current_entity_id: string | null;
  queued_entity_ids: string[];
}

export interface ActiveJob {
  job_id: string;
  entity_id: string;
  status: JobStatus;
  progress: BatchProgress | null;
  started_at: string;
  context_entity_ids: string[];
}

export interface WizardActivity {
  active_jobs: ActiveJob[];
  entity_statuses: Record<string, EntityGenerationStatus>;
}

export interface ContextEntity {
  entity_id: string;
  entity_type: string;
  name: string;
  contribution: string;
}

export interface ConfidenceBreakdown {
  base: number;   // 0.5
  lineage: boolean;   // +0.1
  glossary: boolean;  // +0.1
  dbt_docs: boolean;  // +0.1
  usage: boolean;     // +0.1
  quality: boolean;   // +0.1
}

export interface ContextBreakdown {
  entity_id: string;
  entity_name: string;
  strategy: GenerationStrategy;
  confidence: number;
  confidence_breakdown: ConfidenceBreakdown;
  categories: {
    upstream_lineage: ContextEntity[];
    downstream_lineage: ContextEntity[];
    glossary_terms: ContextEntity[];
    dbt_links: ContextEntity[];
    usage_stats: Record<string, unknown> | null;
    quality_info: Record<string, unknown> | null;
    tags: Array<{ key: string; value: string }>;
    semantic_layer: ContextEntity[];
  };
  all_entity_ids: string[];
}

export interface DraftStatusMap {
  statuses: Record<string, DraftStatus>;
  total: number;
}
```

### 3.4 New API Module

**File**: `ui/src/api/wizard.ts` — add these functions (file may already exist with wizard API calls):

```typescript
import client from './client';
import type { WizardActivity, ContextBreakdown, DraftStatusMap } from './types';

export async function getWizardActivity(): Promise<WizardActivity> {
  const { data } = await client.get('/wizard/activity');
  return data;
}

export async function getContextBreakdown(entityId: string): Promise<ContextBreakdown> {
  const { data } = await client.get(
    `/wizard/activity/context/${encodeURIComponent(entityId)}`
  );
  return data;
}

export async function getDraftStatusMap(): Promise<DraftStatusMap> {
  const { data } = await client.get('/wizard/drafts/status-map');
  return data;
}
```

### 3.5 WizardActivityContext

**File**: `ui/src/context/WizardActivityContext.tsx`

```typescript
import { createContext, useContext, useEffect, useRef, useState, useCallback } from 'react';
import type { WizardActivity, DraftStatusMap, DraftStatus } from '../api/types';
import { getWizardActivity, getDraftStatusMap } from '../api/wizard';

interface WizardActivityState {
  activity: WizardActivity | null;
  draftStatusMap: Record<string, DraftStatus>;
  loading: boolean;
  error: string | null;
  refreshStatusMap: () => void;
}

const WizardActivityContext = createContext<WizardActivityState>({
  activity: null,
  draftStatusMap: {},
  loading: false,
  error: null,
  refreshStatusMap: () => {},
});

export function WizardActivityProvider({ children }: { children: React.ReactNode }) {
  const [activity, setActivity] = useState<WizardActivity | null>(null);
  const [draftStatusMap, setDraftStatusMap] = useState<Record<string, DraftStatus>>({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const prevJobCountRef = useRef(0);

  const fetchStatusMap = useCallback(async () => {
    try {
      const result = await getDraftStatusMap();
      setDraftStatusMap(result.statuses);
    } catch {
      // Non-critical — status badges just won't show
    }
  }, []);

  const fetchActivity = useCallback(async () => {
    try {
      const result = await getWizardActivity();
      setActivity(result);
      setError(null);

      // Refresh status map when a job completes
      const activeCount = result.active_jobs.length;
      if (activeCount < prevJobCountRef.current) {
        fetchStatusMap();
      }
      prevJobCountRef.current = activeCount;
    } catch {
      setError('Wizard activity unavailable');
    }
  }, [fetchStatusMap]);

  useEffect(() => {
    // Initial fetch
    setLoading(true);
    Promise.all([fetchActivity(), fetchStatusMap()]).finally(() => setLoading(false));

    // Poll every 3 seconds
    intervalRef.current = setInterval(fetchActivity, 3000);

    // Pause on tab hidden
    const handleVisibility = () => {
      if (document.hidden) {
        if (intervalRef.current) clearInterval(intervalRef.current);
      } else {
        fetchActivity();
        intervalRef.current = setInterval(fetchActivity, 3000);
      }
    };
    document.addEventListener('visibilitychange', handleVisibility);

    return () => {
      if (intervalRef.current) clearInterval(intervalRef.current);
      document.removeEventListener('visibilitychange', handleVisibility);
    };
  }, [fetchActivity, fetchStatusMap]);

  return (
    <WizardActivityContext.Provider
      value={{ activity, draftStatusMap, loading, error, refreshStatusMap: fetchStatusMap }}
    >
      {children}
    </WizardActivityContext.Provider>
  );
}

export function useWizardActivity() {
  return useContext(WizardActivityContext);
}
```

### 3.6 App.tsx — Add Provider

**File**: `ui/src/App.tsx` — wrap existing providers:

```
<BrowserRouter>
  <RoleProvider>
    <EntityDetailProvider>
      <WizardActivityProvider>    ← NEW (outermost data provider)
        <Routes>...</Routes>
      </WizardActivityProvider>
    </EntityDetailProvider>
  </RoleProvider>
</BrowserRouter>
```

### 3.7 GraphCanvas Extensions

**File**: `ui/src/components/graph/GraphCanvas.tsx`

#### New Props

```typescript
interface GraphCanvasProps {
  // ... existing props ...
  elements: cytoscape.ElementDefinition[];
  layout?: 'cose-bilkent' | 'dagre' | 'concentric' | 'breadthfirst' | 'cola';
  onNodeClick?: (nodeId: string) => void;
  onEdgeClick?: (edgeId: string, data: Record<string, unknown>) => void;
  onNodeRightClick?: (nodeId: string, position: { x: number; y: number }) => void;
  onInit?: (cy: cytoscape.Core) => void;
  selectedNodeId?: string;
  filterConfig?: { entityTypes?: string[]; relationshipTypes?: string[]; minConfidence?: number };
  className?: string;

  // NEW: Wizard integration props
  wizardEntityStatuses?: Record<string, string>;
  // Maps entity_id → 'queued' | 'assembling' | 'generating' | 'completed' | 'failed'
  draftStatusMap?: Record<string, string>;
  // Maps entity_id → 'pending' | 'accepted' | 'edited' | 'published'
  contextOverlayEntityIds?: string[];
  // When set, dims all nodes NOT in this list and highlights those IN the list
}
```

#### New Node Data Attributes

When `wizardEntityStatuses` or `draftStatusMap` are provided, GraphCanvas maps them to node `data` on each render cycle:

```typescript
// In useEffect that updates elements:
cy.nodes().forEach((node) => {
  const id = node.data('id');
  // Wizard status (real-time)
  const wizardStatus = wizardEntityStatuses?.[id] ?? null;
  node.data('wizard_status', wizardStatus);
  // Draft status (historical)
  const draftStatus = draftStatusMap?.[id] ?? null;
  node.data('draft_status', draftStatus);
});
```

#### New Cytoscape Stylesheet Selectors

Append to existing stylesheet array (after existing `node.filtered`, before edge selectors):

```typescript
// --- Wizard Activity Selectors ---

// 12. Generating node — teal pulsing glow
{
  selector: 'node[wizard_status="generating"], node[wizard_status="assembling"]',
  style: {
    'overlay-color': '#14B8A6',   // teal-500
    'overlay-opacity': 0.3,
    'overlay-padding': 12,
    'border-color': '#14B8A6',
    'border-width': 3,
  } as cytoscape.Css.Node,
},

// 13. Queued node — teal dashed border (no pulse)
{
  selector: 'node[wizard_status="queued"]',
  style: {
    'border-style': 'dashed',
    'border-color': '#14B8A6',   // teal-500
    'border-width': 2,
  } as cytoscape.Css.Node,
},

// 14. Context source node (being read for context) — amber glow
{
  selector: 'node[wizard_status="context_source"]',
  style: {
    'overlay-color': '#F59E0B',   // amber-500
    'overlay-opacity': 0.2,
    'overlay-padding': 8,
  } as cytoscape.Css.Node,
},

// --- Draft Status Badge Selectors ---
// Badge rendering via Cytoscape overlay + custom drawing in cy.on('render')

// 15. Pending draft — purple border accent
{
  selector: 'node[draft_status="pending"]',
  style: {
    'border-color': '#8B5CF6',   // purple-500
    'border-width': 2,
    'border-style': 'solid',
  } as cytoscape.Css.Node,
},

// 16. Accepted/edited draft — green border accent
{
  selector: 'node[draft_status="accepted"], node[draft_status="edited"]',
  style: {
    'border-color': '#22C55E',   // green-500
    'border-width': 2,
    'border-style': 'solid',
  } as cytoscape.Css.Node,
},

// 17. Published draft — green solid border (thicker)
{
  selector: 'node[draft_status="published"]',
  style: {
    'border-color': '#22C55E',   // green-500
    'border-width': 3,
    'border-style': 'solid',
  } as cytoscape.Css.Node,
},

// --- Context Overlay Selectors ---

// 18. Context-contributing node — teal ring (activated via addClass)
{
  selector: 'node.context-contributor',
  style: {
    'border-color': '#5EEAD4',   // teal-300
    'border-width': 3,
    'border-style': 'solid',
    'overlay-color': '#14B8A6',
    'overlay-opacity': 0.1,
    'overlay-padding': 6,
  } as cytoscape.Css.Node,
},

// 19. Dimmed node (not a context contributor when overlay is active)
{
  selector: 'node.context-dimmed',
  style: {
    opacity: 0.2,
  } as cytoscape.Css.Node,
},

// 20. Context-contributing edge — teal tint, increased opacity
{
  selector: 'edge.context-edge',
  style: {
    'line-color': '#5EEAD4',    // teal-300
    'target-arrow-color': '#5EEAD4',
    opacity: 0.9,
    width: 3,
  } as cytoscape.Css.Edge,
},

// 21. Dimmed edge (non-contributing when overlay active)
{
  selector: 'edge.context-dimmed',
  style: {
    opacity: 0.1,
  } as cytoscape.Css.Edge,
},
```

#### Pulse Animation via `cy.animation()`

Use Cytoscape's built-in animation API to create the pulsing effect on generating nodes. This runs at 60fps without per-frame JS:

```typescript
// In useEffect, after cy is initialized:
const pulseAnimation = (cy: cytoscape.Core) => {
  // Check prefers-reduced-motion
  const prefersReducedMotion = window.matchMedia(
    '(prefers-reduced-motion: reduce)'
  ).matches;
  if (prefersReducedMotion) return;

  const generatingNodes = cy.nodes(
    '[wizard_status="generating"], [wizard_status="assembling"]'
  );

  generatingNodes.forEach((node) => {
    // Animate overlay-padding to create "breathing" pulse
    node.animation({
      style: { 'overlay-padding': 20, 'overlay-opacity': 0.1 },
      duration: 1000,
      easing: 'ease-in-out-sine',
    }).play().promise().then(() => {
      node.animation({
        style: { 'overlay-padding': 12, 'overlay-opacity': 0.3 },
        duration: 1000,
        easing: 'ease-in-out-sine',
      }).play();
    });
  });
};

// Run pulse loop every 2 seconds
const pulseInterval = setInterval(() => pulseAnimation(cyRef.current!), 2000);
```

#### Context Overlay Logic

When `contextOverlayEntityIds` changes from `undefined` to an array:

```typescript
useEffect(() => {
  if (!cyRef.current) return;
  const cy = cyRef.current;

  if (contextOverlayEntityIds && contextOverlayEntityIds.length > 0) {
    const idSet = new Set(contextOverlayEntityIds);
    cy.nodes().forEach((node) => {
      if (idSet.has(node.data('id'))) {
        node.addClass('context-contributor');
        node.removeClass('context-dimmed');
      } else {
        node.addClass('context-dimmed');
        node.removeClass('context-contributor');
      }
    });
    cy.edges().forEach((edge) => {
      const src = edge.data('source');
      const tgt = edge.data('target');
      if (idSet.has(src) && idSet.has(tgt)) {
        edge.addClass('context-edge');
        edge.removeClass('context-dimmed');
      } else {
        edge.addClass('context-dimmed');
        edge.removeClass('context-edge');
      }
    });
  } else {
    // Clear overlay
    cy.nodes().removeClass('context-contributor context-dimmed');
    cy.edges().removeClass('context-edge context-dimmed');
  }
}, [contextOverlayEntityIds]);
```

### 3.8 Draft Status Badge Rendering

Cytoscape doesn't natively support "badge dots" on nodes. Two approaches:

**Approach A (Recommended): Overlay Canvas Drawing**

Use Cytoscape's `cy.on('render')` event to draw badge circles on the HTML canvas layer after each Cytoscape render:

```typescript
cy.on('render', () => {
  const layer = cy.container()?.querySelector('canvas[data-id="layer2-node"]');
  if (!layer) return;
  const ctx = (layer as HTMLCanvasElement).getContext('2d');
  if (!ctx) return;

  cy.nodes().forEach((node) => {
    const draftStatus = node.data('draft_status');
    if (!draftStatus) return;

    const pos = node.renderedPosition();
    const w = node.renderedWidth();
    const badgeX = pos.x + w / 2 - 4;
    const badgeY = pos.y - node.renderedHeight() / 2 + 4;

    ctx.beginPath();
    ctx.arc(badgeX, badgeY, 4, 0, 2 * Math.PI);
    ctx.fillStyle = DRAFT_BADGE_COLORS[draftStatus] || '#64748B';
    ctx.fill();
    if (draftStatus !== 'published') {
      ctx.strokeStyle = '#1E293B'; // dark outline for visibility
      ctx.lineWidth = 1;
      ctx.stroke();
    }
  });
});
```

**Approach B: Compound Nodes**

Create invisible child nodes positioned at top-right of parent. More complex, not recommended.

### 3.9 WizardActivityTicker

**File**: `ui/src/components/graph/WizardActivityTicker.tsx`

Small banner displayed above the GraphCanvas on Lineage, Graph, and Governance pages when generation is active:

```typescript
interface WizardActivityTickerProps {
  className?: string;
}

export default function WizardActivityTicker({ className }: WizardActivityTickerProps) {
  const { activity } = useWizardActivity();
  const navigate = useNavigate();

  if (!activity || activity.active_jobs.length === 0) return null;

  // Calculate aggregate progress
  const totalJobs = activity.active_jobs.length;
  const batchJob = activity.active_jobs.find((j) => j.progress);
  const progressText = batchJob?.progress
    ? `${batchJob.progress.completed}/${batchJob.progress.total} tables`
    : `${totalJobs} job${totalJobs > 1 ? 's' : ''}`;

  return (
    <div
      className={`flex items-center gap-2 px-3 py-1.5 bg-teal-500/10
        border border-teal-500/20 rounded-md text-sm cursor-pointer
        hover:bg-teal-500/20 transition-colors ${className ?? ''}`}
      onClick={() => navigate('/wizard')}
      role="button"
      tabIndex={0}
      onKeyDown={(e) => e.key === 'Enter' && navigate('/wizard')}
    >
      {/* Pulsing dot */}
      <span className="relative flex h-2 w-2">
        <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-teal-400 opacity-75" />
        <span className="relative inline-flex rounded-full h-2 w-2 bg-teal-500" />
      </span>
      <span className="text-teal-300">
        Wizard: Generating {progressText}...
      </span>
    </div>
  );
}
```

### 3.10 Color Constants

**File**: `ui/src/lib/colors.ts` — append:

```typescript
// --- Wizard Integration Colors (Phase 22.6) ---

export const WIZARD_COLORS = {
  generating: '#14B8A6',      // teal-500 — active generation pulse
  queued: '#14B8A6',          // teal-500 — dashed border (same color, different style)
  context_source: '#F59E0B',  // amber-500 — context being read
  context_ring: '#5EEAD4',    // teal-300 — context contributor border
} as const;

export const DRAFT_BADGE_COLORS: Record<string, string> = {
  pending: '#8B5CF6',     // purple-500
  accepted: '#22C55E',    // green-500
  edited: '#22C55E',      // green-500
  published: '#22C55E',   // green-500 (filled, no outline stroke)
  rejected: '#EF4444',    // red-500
} as const;

export const CONTEXT_CATEGORY_COLORS: Record<string, string> = {
  upstream_lineage: '#3B82F6',    // blue-500
  downstream_lineage: '#0EA5E9',  // sky-500
  glossary_terms: '#F59E0B',      // amber-500
  dbt_links: '#FF694B',           // dbt orange
  usage_stats: '#38BDF8',         // sky-400
  quality_info: '#22C55E',        // green-500
  tags: '#94A3B8',                // slate-400
  semantic_layer: '#A855F7',      // purple-500
} as const;
```

### 3.11 Testing Strategy

| Test | Type | What |
|------|------|------|
| WizardActivityContext polls every 3s | Hook | Mock timer, verify 3 fetch calls in 9s |
| Polling pauses on hidden tab | Hook | Set `document.hidden`, verify no fetch |
| Status map refreshed on job completion | Hook | Activity changes → fetchStatusMap called |
| GraphCanvas applies wizard_status data attr | Component | Pass wizardEntityStatuses prop, verify node data |
| Generating nodes get teal overlay | Component | Selector `[wizard_status="generating"]` matches |
| Queued nodes get dashed border | Component | Selector `[wizard_status="queued"]` matches |
| Draft status badge colors correct | Unit | DRAFT_BADGE_COLORS maps all 5 statuses |
| Ticker shows when jobs active | Component | Non-null activity → ticker visible |
| Ticker hidden when no jobs | Component | Empty active_jobs → null render |
| Reduced motion disables pulse | Component | matchMedia mock → no animation calls |

### 3.12 Success Criteria

- [ ] `WizardActivityContext` polls `/wizard/activity` every 3s with visibility-change pause
- [ ] Draft status map fetched on mount, refreshed on job completion events
- [ ] Generating nodes show teal pulsing glow on GraphCanvas
- [ ] Queued nodes show dashed teal border
- [ ] Draft badges rendered as colored dot on nodes (purple=pending, green=accepted/published)
- [ ] Activity ticker visible on graph pages during active generation
- [ ] All animations respect `prefers-reduced-motion`
- [ ] TypeScript compiles clean: `npx tsc --noEmit`

### 3.13 Implementation Sequence

| Step | Task | Hours |
|------|------|-------|
| 1 | TypeScript types in `api/types.ts` | 1 |
| 2 | API functions in `api/wizard.ts` | 1 |
| 3 | Color constants in `lib/colors.ts` | 1 |
| 4 | `WizardActivityContext` + `useWizardActivity` hook | 4 |
| 5 | GraphCanvas new props + wizard stylesheet selectors | 4 |
| 6 | Pulse animation via `cy.animation()` | 2 |
| 7 | Draft badge rendering (canvas overlay) | 3 |
| 8 | `WizardActivityTicker` component | 2 |
| 9 | Wrap App.tsx with `WizardActivityProvider` | 0.5 |
| 10 | Tests | 4 |
| 11 | Polish + reduced-motion support | 0.5 |

---

<a name="sub-phase-2263"></a>
## Sub-Phase 22.6.3: Frontend — Context Detail Panel & Context Overlay

**Component**: ContextDetailPanel, ConfidenceBreakdown, ContextCategorySection, useContextOverlay
**Depends on**: Sub-Phase 22.6.2
**Effort**: 20 hours

### 4.1 Overview

Build the context detail slide-out panel showing all 8 context categories for a draft, and the graph overlay that dims non-contributing nodes while highlighting contributors with teal rings.

### 4.2 Requirements

| ID | Requirement | Priority | PRD Ref |
|----|-------------|----------|---------|
| C1 | Right slide-out panel (400px), same pattern as EntityDetailPanel | Must | W27 |
| C2 | Panel header: entity name, draft status badge, confidence, strategy, model | Must | W28 |
| C3 | Collapsible sections for each category with entity count | Must | W29 |
| C4 | Upstream lineage section with depth and contribution info | Must | W30 |
| C5 | Downstream lineage section | Should | W31 |
| C6 | Glossary terms section with definitions | Must | W32 |
| C7 | dbt documentation section | Must | W33 |
| C8 | Usage statistics section | Should | W34 |
| C9 | Quality info section | Should | W35 |
| C10 | Tags section | Should | W36 |
| C11 | Semantic layer section | Should | W37 |
| C12 | Each entity in panel clickable → EntityDetailPanel | Must | W38 |
| C13 | "Highlight in graph" button per entity | Should | W39 |
| C14 | Confidence breakdown: base 0.5 + source contributions | Must | W40 |
| C15 | Context overlay: dim non-contributing, highlight contributing | Must | W20, W23 |
| C16 | Teal border ring on context-contributing nodes | Must | W21 |
| C17 | Teal-tinted edges between contributing nodes | Should | W22 |
| C18 | "Not in view" indicator for entities not in current graph | Must | W25 |

### 4.3 useContextOverlay Hook

**File**: `ui/src/hooks/useContextOverlay.ts`

```typescript
import { useState, useCallback } from 'react';
import type { ContextBreakdown } from '../api/types';
import { getContextBreakdown } from '../api/wizard';

interface ContextOverlayState {
  isActive: boolean;
  breakdown: ContextBreakdown | null;
  overlayEntityIds: string[];
  loading: boolean;
  error: string | null;
  activateOverlay: (entityId: string) => Promise<void>;
  deactivateOverlay: () => void;
}

export function useContextOverlay(): ContextOverlayState {
  const [isActive, setIsActive] = useState(false);
  const [breakdown, setBreakdown] = useState<ContextBreakdown | null>(null);
  const [overlayEntityIds, setOverlayEntityIds] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const activateOverlay = useCallback(async (entityId: string) => {
    setLoading(true);
    setError(null);
    try {
      const result = await getContextBreakdown(entityId);
      setBreakdown(result);
      setOverlayEntityIds(result.all_entity_ids);
      setIsActive(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load context');
    } finally {
      setLoading(false);
    }
  }, []);

  const deactivateOverlay = useCallback(() => {
    setIsActive(false);
    setBreakdown(null);
    setOverlayEntityIds([]);
    setError(null);
  }, []);

  return {
    isActive,
    breakdown,
    overlayEntityIds,
    loading,
    error,
    activateOverlay,
    deactivateOverlay,
  };
}
```

### 4.4 ContextDetailPanel

**File**: `ui/src/components/wizard/ContextDetailPanel.tsx`

#### Layout

```
+--------------------------------------------------+
| ← Close   Context Sources for "dim_customers"    |
|   ● Pending  |  Confidence: 85%  |  graph_enriched|
+--------------------------------------------------+
|                                                    |
|  [Confidence Breakdown]                           |
|  Base: 0.50 + Lineage: +0.10 + Glossary: +0.10   |
|  + dbt: +0.10 + Usage: +0.05 = 0.85              |
|                                                    |
|  ▼ Upstream Lineage (4 entities)                  |
|    ├─ raw_customers  table  "Upstream (depth 2)"  |
|    │  [Highlight] [Detail]                        |
|    ├─ raw_events     table  "Upstream (depth 1)"  |
|    │  [Highlight] [Detail]                        |
|    └─ ...                                          |
|                                                    |
|  ▶ Downstream Lineage (2 entities)    [collapsed] |
|                                                    |
|  ▼ Glossary Terms (2 entities)                    |
|    ├─ Revenue       glossary_term                  |
|    │  "Defines revenue as net_amount..."           |
|    └─ Customer Segment  glossary_term              |
|                                                    |
|  ▼ dbt Documentation (1 entity)                   |
|    └─ stg_customers  dbt_model                     |
|       "Provided description (245 chars)"           |
|                                                    |
|  ▶ Usage Statistics                    [collapsed] |
|  ▶ Quality Info                        [collapsed] |
|  ▶ Tags (3)                            [collapsed] |
|  ▶ Semantic Layer (0)                  [collapsed] |
+--------------------------------------------------+
```

#### Props

```typescript
interface ContextDetailPanelProps {
  breakdown: ContextBreakdown | null;
  isOpen: boolean;
  onClose: () => void;
  onHighlightEntity?: (entityId: string) => void;
  graphEntityIds?: Set<string>;  // IDs currently visible in graph
}
```

#### Key Behaviors

- Panel slides in from the right (400px wide), same `fixed right-0 top-0 h-full` pattern as `EntityDetailPanel`
- Semi-transparent backdrop click closes
- ESC key closes
- Each category is a collapsible `<details>` element, default-open for categories with entities
- Entity names are clickable → `useEntityDetail().open(entityId)`
- "Highlight" button calls `onHighlightEntity(entityId)` → parent scrolls GraphCanvas to that node
- Entities not in `graphEntityIds` show "(not in view)" gray label
- Category headers show colored dot from `CONTEXT_CATEGORY_COLORS`

### 4.5 ConfidenceBreakdown Component

**File**: `ui/src/components/wizard/ConfidenceBreakdown.tsx`

```typescript
interface ConfidenceBreakdownProps {
  breakdown: ConfidenceBreakdown;
  confidence: number;
}
```

Visual: horizontal stacked bar showing base (0.5, gray) + each contributing source as a colored segment (+0.1 each). Labels below with checkmarks for contributing sources.

```
┌─────────────────────────────────────────────┐
│ ████████████ ████ ████ ████ ████ ░░░░░░░░░░ │  0.85 / 1.00
│ base (0.50)  lin  glos dbt  use  quality    │
│              ✓    ✓    ✓    ✓    ✗          │
└─────────────────────────────────────────────┘
```

Source colors:
- Lineage: `#3B82F6` (blue)
- Glossary: `#F59E0B` (amber)
- dbt: `#FF694B` (orange)
- Usage: `#38BDF8` (sky)
- Quality: `#22C55E` (green)

### 4.6 ContextCategorySection Component

**File**: `ui/src/components/wizard/ContextCategorySection.tsx`

Reusable collapsible section used by `ContextDetailPanel`:

```typescript
interface ContextCategorySectionProps {
  title: string;
  color: string;  // From CONTEXT_CATEGORY_COLORS
  entities?: ContextEntity[];
  data?: Record<string, unknown> | null;  // For usage_stats, quality_info
  tags?: Array<{ key: string; value: string }>;
  defaultOpen?: boolean;
  onEntityClick?: (entityId: string) => void;
  onHighlightEntity?: (entityId: string) => void;
  graphEntityIds?: Set<string>;
}
```

Renders:
- **Entity categories** (upstream_lineage, downstream_lineage, glossary_terms, dbt_links, semantic_layer): List of `ContextEntity` items with name, type badge, contribution text, action buttons
- **Data categories** (usage_stats, quality_info): Key-value pairs from dict
- **Tags category**: List of key-value pills using existing `TagBadge` component

### 4.7 Testing Strategy

| Test | Type | What |
|------|------|------|
| useContextOverlay activates/deactivates | Hook | State transitions correct |
| ContextDetailPanel renders all 8 categories | Component | All sections present |
| Collapsed categories expand on click | Component | `<details>` open toggle |
| Entity click opens EntityDetailPanel | Component | `useEntityDetail().open()` called |
| "Not in view" shown for missing entities | Component | Entity not in graphEntityIds set |
| ConfidenceBreakdown renders correct bar widths | Component | 5 segments sum to confidence |
| Context overlay dims non-contributing nodes | Integration | Cytoscape nodes get correct classes |
| Context overlay highlights contributing edges | Integration | Edge between two contributors = teal |

### 4.8 Success Criteria

- [ ] ContextDetailPanel opens as 400px right slide-out with full context breakdown
- [ ] All 8 context categories render with correct entity counts
- [ ] Confidence breakdown shows visual bar with source contributions
- [ ] Entities clickable → opens EntityDetailPanel
- [ ] "Not in view" indicator for entities not in current graph
- [ ] Context overlay dims non-contributors to 20% opacity
- [ ] Context-contributing nodes show teal border ring
- [ ] Context-contributing edges show teal tint
- [ ] ESC key and backdrop click close panel

### 4.9 Implementation Sequence

| Step | Task | Hours |
|------|------|-------|
| 1 | `useContextOverlay` hook | 2 |
| 2 | `ContextCategorySection` component | 3 |
| 3 | `ConfidenceBreakdown` component | 2 |
| 4 | `ContextDetailPanel` component | 5 |
| 5 | Wire context overlay to GraphCanvas (pass `contextOverlayEntityIds`) | 2 |
| 6 | Wire panel open/close to Lineage + Graph pages | 2 |
| 7 | Tests | 4 |

---

<a name="sub-phase-2264"></a>
## Sub-Phase 22.6.4: Frontend — Bidirectional Navigation

**Component**: URL params, GraphContextMenu, InlineGenerationPopover, cross-page navigation
**Depends on**: Sub-Phase 22.6.3
**Effort**: 20 hours

### 5.1 Overview

Enable navigation between Wizard and graph pages in both directions: "View Context Graph" from the Wizard opens Lineage with context overlay, and right-click "Generate Description" from graph pages triggers inline generation.

### 5.2 Requirements

| ID | Requirement | Priority | PRD Ref |
|----|-------------|----------|---------|
| N1 | Wizard → Lineage: "View Context Graph" button on DraftReviewPanel | Must | W41 |
| N2 | Lineage → Wizard: right-click context menu with "Generate Description" | Must | W42 |
| N3 | Graph → Wizard: same right-click menu | Must | W43 |
| N4 | EntityDetailPanel → Wizard: "Generate Description" / "View Draft" buttons | Must | W44 |
| N5 | Wizard → Lineage preserves state via URL params | Should | W45 |
| N6 | Inline generation config popover from graph pages | Must | W46 |
| N7 | Node enters pulsing state immediately after inline generation | Must | W47 |
| N8 | Lineage documentation completeness indicator on nodes | Must | W48, W49 |
| N9 | Documentation indicator tooltip | Should | W50 |
| N10 | "Show undocumented only" filter toggle | Should | W51 |

### 5.3 URL Parameter Handling

#### Lineage Page — Read URL Params

**File**: `ui/src/pages/Lineage.tsx`

The Lineage page currently manages `selectedEntityId` via local state. Extend to read from URL query params:

```typescript
import { useSearchParams } from 'react-router-dom';

// In Lineage component:
const [searchParams, setSearchParams] = useSearchParams();

// On mount — read URL params
useEffect(() => {
  const entityParam = searchParams.get('entity_id');
  const contextOverlayParam = searchParams.get('context_overlay');

  if (entityParam) {
    setSelectedEntityId(entityParam);
    // Trigger lineage fetch
    fetchLineage(entityParam, direction, maxDepth, minConfidence);
  }

  if (entityParam && contextOverlayParam === 'true') {
    // Activate context overlay after data loads
    activateOverlay(entityParam);
  }
}, []);  // Run once on mount
```

#### Navigation URL Construction

```typescript
// Wizard → Lineage (with context overlay)
navigate(`/lineage?entity_id=${encodeURIComponent(entityId)}&context_overlay=true`);

// Graph → Wizard (open entity in wizard)
navigate(`/wizard?entity_id=${encodeURIComponent(entityId)}`);

// Entity Detail → Wizard
navigate(`/wizard?entity_id=${encodeURIComponent(entityId)}`);
```

### 5.4 DraftReviewPanel — "View Context Graph" Button

**File**: `ui/src/components/wizard/DraftReviewPanel.tsx`

Add a new button in the header section when a draft exists:

```typescript
// After the confidence/strategy/model info row, add:
{draft && (
  <button
    className="flex items-center gap-1.5 px-3 py-1.5 text-sm
      bg-teal-500/10 text-teal-300 border border-teal-500/20
      rounded-md hover:bg-teal-500/20 transition-colors"
    onClick={() => navigate(
      `/lineage?entity_id=${encodeURIComponent(draft.entity_id)}&context_overlay=true`
    )}
  >
    <NetworkIcon className="w-4 h-4" />
    View Context Graph
  </button>
)}
```

### 5.5 GraphContextMenu

**File**: `ui/src/components/graph/GraphContextMenu.tsx`

Right-click context menu that appears at cursor position on node right-click:

```typescript
interface GraphContextMenuProps {
  nodeId: string;
  nodeName: string;
  position: { x: number; y: number };
  draftStatus: string | null;
  onClose: () => void;
  onGenerateDescription: (nodeId: string) => void;
  onOpenInWizard: (nodeId: string) => void;
  onShowContext: (nodeId: string) => void;
  onExpandNeighborhood?: (nodeId: string) => void;
}
```

#### Menu Items

```
+─────────────────────────────+
│ dim_customers               │  ← Entity name (header)
│─────────────────────────────│
│ ⬡ Generate Description     │  ← Opens InlineGenerationPopover
│ 📋 Open in Wizard           │  ← navigate('/wizard?entity_id=...')
│ 🔍 Show Generation Context  │  ← Activates context overlay
│─────────────────────────────│
│ ↔ Expand Neighborhood       │  ← Existing Graph page action
│ 📊 View Lineage             │  ← navigate('/lineage?entity_id=...')
+─────────────────────────────+
```

- "Generate Description" only shown if `draftStatus` is null (undocumented)
- "Show Generation Context" only shown if `draftStatus` is not null (has a draft)
- "Open in Wizard" always shown
- Menu closes on item click, ESC, or click outside
- Positioned at `{ left: position.x, top: position.y }` with viewport boundary clamping

### 5.6 InlineGenerationPopover

**File**: `ui/src/components/wizard/InlineGenerationPopover.tsx`

Compact generation config triggered from the context menu:

```typescript
interface InlineGenerationPopoverProps {
  entityId: string;
  entityName: string;
  position: { x: number; y: number };
  onClose: () => void;
  onGenerated: (jobId: string) => void;  // Called after POST /wizard/generate succeeds
}
```

#### Layout

```
+──────────────────────────────+
│ Generate: dim_customers      │
│──────────────────────────────│
│ Strategy: [graph_enriched ▾] │
│ Depth:    [2 ▾]              │
│ Model:    [default ▾]        │
│──────────────────────────────│
│         [Cancel] [Generate]  │
+──────────────────────────────+
```

#### Behavior

1. On "Generate" click: `POST /wizard/generate` with `{ entity_id, strategy, context_depth }`
2. API returns 202 with `WizardJob`
3. Call `onGenerated(job.job_id)` → parent updates `wizardEntityStatuses[entityId] = 'generating'`
4. Node immediately starts pulsing (no page refresh needed, local state update)
5. `WizardActivityContext` picks up the new job on next 3s poll cycle

### 5.7 EntityDetailPanel — Wizard Action Buttons

**File**: `ui/src/components/shared/EntityDetailPanel.tsx`

Add wizard-related actions to the Actions section:

```typescript
// In the Actions section, replace disabled "View Lineage" etc. with:
const { draftStatusMap } = useWizardActivity();
const hasDraft = draftStatusMap[entityId];

// Actions:
{hasDraft ? (
  <button
    className="w-full px-3 py-2 text-sm text-left bg-purple-500/10
      text-purple-300 border border-purple-500/20 rounded-md
      hover:bg-purple-500/20"
    onClick={() => navigate(`/wizard?entity_id=${encodeURIComponent(entityId)}`)}
  >
    View Draft ({hasDraft})
  </button>
) : (
  <button
    className="w-full px-3 py-2 text-sm text-left bg-teal-500/10
      text-teal-300 border border-teal-500/20 rounded-md
      hover:bg-teal-500/20"
    onClick={() => navigate(`/wizard?entity_id=${encodeURIComponent(entityId)}`)}
  >
    Generate Description
  </button>
)}
```

### 5.8 Lineage Page — Documentation Completeness Indicators

**File**: `ui/src/pages/Lineage.tsx`

Use the `draftStatusMap` from `WizardActivityContext` to add documentation indicators to lineage nodes:

```typescript
// When building Cytoscape elements, add doc_status to node data:
const { draftStatusMap } = useWizardActivity();

// In element construction:
const nodeData = {
  id: n.entity.canonical_id,
  label: n.entity.name.slice(0, 20),
  entity_type: n.entity.entity_type,
  source_system: n.entity.source_system,
  depth: n.depth,
  // Documentation status
  doc_status: draftStatusMap[n.entity.canonical_id]
    ? 'documented'
    : n.entity.properties?.description
      ? 'documented'
      : 'undocumented',
};
```

New GraphCanvas stylesheet selector for documentation indicator:

```typescript
// Undocumented node — gray dashed underline
{
  selector: 'node[doc_status="undocumented"]',
  style: {
    'underlay-color': '#64748B',  // slate-500
    'underlay-opacity': 0.15,
    'underlay-padding': 4,
    'underlay-shape': 'round-rectangle',
  } as cytoscape.Css.Node,
},
```

**"Show undocumented only" toggle** on LineageControls:

```typescript
// New state in Lineage:
const [showUndocumentedOnly, setShowUndocumentedOnly] = useState(false);

// Pass to GraphCanvas filterConfig:
const filterConfig = {
  ...(minConfidence > 0 ? { minConfidence } : {}),
  ...(showUndocumentedOnly ? { undocumentedOnly: true } : {}),
};
```

GraphCanvas applies the filter by adding `.context-dimmed` class to documented nodes when `undocumentedOnly` is true.

### 5.9 Graph.tsx and Governance.tsx Integration

**File**: `ui/src/pages/Graph.tsx`

- Pass `wizardEntityStatuses` and `draftStatusMap` from `useWizardActivity()` to `GraphCanvas`
- Wire `onNodeRightClick` to open `GraphContextMenu`
- Handle context menu actions (generate, open wizard, show context)

**File**: `ui/src/pages/Governance.tsx`

- Pass `draftStatusMap` to the `GraphCanvas` used in Impact Analysis tab
- Wizard activity ticker displayed above graph

### 5.10 Testing Strategy

| Test | Type | What |
|------|------|------|
| URL params read on Lineage mount | Page | `?entity_id=X` → entity selected |
| Context overlay activates from URL | Page | `?context_overlay=true` → overlay active |
| "View Context Graph" navigates correctly | Component | Button click → correct URL |
| Context menu shows correct items | Component | Undocumented → "Generate", Documented → "Show Context" |
| Inline generation starts job | Component | POST /wizard/generate called, node pulses |
| EntityDetailPanel shows wizard buttons | Component | Draft exists → "View Draft", no draft → "Generate" |
| "Show undocumented only" filters graph | Page | Toggle → documented nodes dimmed |

### 5.11 Success Criteria

- [ ] "View Context Graph" on DraftReviewPanel navigates to `/lineage?entity_id=...&context_overlay=true`
- [ ] Lineage reads `entity_id` and `context_overlay` URL params on mount
- [ ] Right-click context menu on Graph/Lineage nodes with "Generate Description" and "Open in Wizard"
- [ ] Inline generation popover starts a job and node immediately pulses
- [ ] EntityDetailPanel shows "Generate Description" or "View Draft" based on draft status
- [ ] Documentation completeness indicators on Lineage nodes
- [ ] "Show undocumented only" toggle works
- [ ] Bidirectional navigation preserves state (Wizard → Lineage → back)

### 5.12 Implementation Sequence

| Step | Task | Hours |
|------|------|-------|
| 1 | URL param reading in Lineage.tsx | 2 |
| 2 | "View Context Graph" button on DraftReviewPanel | 1 |
| 3 | `GraphContextMenu` component | 3 |
| 4 | `InlineGenerationPopover` component | 3 |
| 5 | EntityDetailPanel wizard action buttons | 2 |
| 6 | Documentation completeness indicators + filter | 3 |
| 7 | Graph.tsx + Governance.tsx integration | 2 |
| 8 | Tests | 4 |

---

<a name="sub-phase-2265"></a>
## Sub-Phase 22.6.5: Integration Testing

**Component**: End-to-end and cross-page integration tests
**Depends on**: Sub-Phases 22.6.1–22.6.4
**Effort**: 13 hours

### 6.1 Overview

Verify the full bidirectional workflow across Wizard, Lineage, Graph, and Governance pages. Tests cover polling, context overlay, navigation, and inline generation.

### 6.2 Test Plan

#### Unit Tests (vitest)

| # | Test | File | What |
|---|------|------|------|
| U1 | WizardActivity type parsing | `tests/unit/test_wizard_activity.py` | Pydantic model serialization/deserialization |
| U2 | Context breakdown from snapshot | `tests/unit/test_wizard_activity.py` | `get_context_breakdown()` decomposes all 8 categories |
| U3 | Draft status map query | `tests/unit/test_wizard_activity.py` | Cypher returns correct entity→status mapping |
| U4 | Confidence breakdown calculation | `tests/unit/test_wizard_activity.py` | Sources flagged correctly, score matches |
| U5 | `_collect_entity_ids` helper | `tests/unit/test_wizard_activity.py` | Flattens all IDs from snapshot |

#### Component Tests (vitest + React Testing Library)

| # | Test | File | What |
|---|------|------|------|
| C1 | ContextDetailPanel renders | `ui/src/test/ContextDetailPanel.test.tsx` | All 8 category sections present |
| C2 | ConfidenceBreakdown bar widths | `ui/src/test/ConfidenceBreakdown.test.tsx` | Segments proportional to contributions |
| C3 | GraphContextMenu actions | `ui/src/test/GraphContextMenu.test.tsx` | Correct items shown, callbacks fire |
| C4 | InlineGenerationPopover submit | `ui/src/test/InlineGenerationPopover.test.tsx` | Form values → API call → callback |
| C5 | WizardActivityTicker rendering | `ui/src/test/WizardActivityTicker.test.tsx` | Visible when active, hidden when idle |

#### E2E Tests (pytest + live API)

| # | Test | File | What |
|---|------|------|------|
| E1 | Activity endpoint during generation | `tests/e2e/test_wizard_graph.py` | Start job → poll → entity_statuses populated |
| E2 | Context breakdown for existing draft | `tests/e2e/test_wizard_graph.py` | Generate draft → fetch breakdown → 8 categories |
| E3 | Status map after generation | `tests/e2e/test_wizard_graph.py` | Generate → status-map includes entity |
| E4 | Full Wizard → Lineage flow | `tests/e2e/test_wizard_graph.py` | Generate → context breakdown → verify entity_ids match lineage nodes |

### 6.3 Test Data Requirements

- At least 3 entities with existing drafts (varying statuses: pending, accepted, published)
- At least 1 entity with a full `context_snapshot` (all 8 categories populated)
- At least 1 batch generation job with 5+ entities
- Lineage graph with 10+ nodes (to verify overlay highlighting)

Test data can be generated using the existing dbt fixture at `tests/fixtures/dbt/modern_saas_analytics/` which produces tables with upstream/downstream lineage, glossary links, and dbt documentation.

### 6.4 Implementation Sequence

| Step | Task | Hours |
|------|------|-------|
| 1 | Backend unit tests (U1-U5) | 4 |
| 2 | Frontend component tests (C1-C5) | 5 |
| 3 | E2E integration tests (E1-E4) | 4 |

---

## 7. Cross-Cutting Concerns

### 7.1 Performance Budget

| Concern | Budget | Mitigation |
|---------|--------|------------|
| Activity polling overhead | < 50ms per poll (W: N10) | Lightweight endpoint reads in-memory state only |
| Status map latency | < 100ms (W: N11) | Single indexed Cypher query on `draft_is_current` |
| Pulse animation | 60fps (W: N12) | Cytoscape `cy.animation()` API, no per-frame JS |
| Context overlay toggle | < 200ms (W: N13) | Data already fetched; `addClass`/`removeClass` only |
| Bundle size | Minimal increase | No new dependencies; all components use existing Cytoscape + React |
| Polling on hidden tab | Zero network | `document.visibilitychange` pauses interval |

### 7.2 Accessibility

| Feature | Implementation |
|---------|---------------|
| Reduced motion | `window.matchMedia('(prefers-reduced-motion: reduce)')` → static badges instead of pulse |
| Context menu keyboard | `onKeyDown` handlers for Enter/Escape on menu items |
| Panel focus trap | ContextDetailPanel traps Tab focus same as EntityDetailPanel |
| Badge alt text | `aria-label` on badge elements: "Draft status: pending" |
| Ticker keyboard | `role="button"` + `tabIndex={0}` + Enter handler on ticker |
| Color-blind support | All status indicators use both color AND shape/style (solid vs dashed vs filled) |

### 7.3 Error Handling

| Scenario | Behavior |
|----------|----------|
| Activity endpoint unavailable | Polling continues silently; badges show last known state |
| Context breakdown 404 | ContextDetailPanel shows "No context data available" empty state |
| Status map fails | Draft badges not shown; no error banner (non-critical feature) |
| Inline generation fails | InlineGenerationPopover shows error toast; node does not pulse |
| Stale context overlay | Overlay deactivates automatically if entity's draft is deleted |

### 7.4 Styling Conventions

All new components follow existing patterns:
- Dark mode: `bg-slate-800`/`bg-slate-900` backgrounds, `text-slate-200`/`text-slate-400` text
- Borders: `border-slate-700`
- Interactive: `hover:bg-{color}/20` transitions
- Badges: 8px circles with 1px dark outline for contrast
- Slide-out panels: `fixed right-0 top-0 h-full w-[400px] bg-slate-800 border-l border-slate-700`
- Backdrop: `fixed inset-0 bg-black/20`

### 7.5 State Management

```
App
├── RoleProvider (localStorage)
│   ├── EntityDetailProvider (entity panel open/close)
│   │   ├── WizardActivityProvider (polling, status map) ← NEW
│   │   │   ├── Layout
│   │   │   │   ├── WorkspaceRail
│   │   │   │   ├── <Page>
│   │   │   │   │   ├── Lineage
│   │   │   │   │   │   └── useContextOverlay() ← LOCAL
│   │   │   │   │   │   └── GraphCanvas
│   │   │   │   │   │       ├── wizardEntityStatuses (from context)
│   │   │   │   │   │       ├── draftStatusMap (from context)
│   │   │   │   │   │       └── contextOverlayEntityIds (from hook)
│   │   │   │   │   ├── Graph
│   │   │   │   │   │   └── (same pattern as Lineage)
│   │   │   │   │   └── Governance
│   │   │   │   │       └── (draftStatusMap only)
│   │   │   │   ├── ContextDetailPanel (conditional)
│   │   │   │   ├── GraphContextMenu (conditional)
│   │   │   │   ├── InlineGenerationPopover (conditional)
│   │   │   │   ├── WizardActivityTicker (conditional)
│   │   │   │   └── EntityDetailPanel (conditional)
```

Data flows:
- **WizardActivityContext** (global): `activity`, `draftStatusMap` available to all pages via `useWizardActivity()`
- **useContextOverlay** (page-local): `breakdown`, `overlayEntityIds` managed per-page — not shared across pages
- **GraphContextMenu** and **InlineGenerationPopover**: rendered at page level, positioned absolutely

### 7.6 Complete File Inventory

#### New Files (~11)

| File | Sub-Phase | Purpose |
|------|-----------|---------|
| `ui/src/context/WizardActivityContext.tsx` | 22.6.2 | Global polling context + provider |
| `ui/src/hooks/useContextOverlay.ts` | 22.6.3 | Context overlay state management |
| `ui/src/components/graph/WizardActivityTicker.tsx` | 22.6.2 | Generation progress banner |
| `ui/src/components/graph/GraphContextMenu.tsx` | 22.6.4 | Right-click menu on graph nodes |
| `ui/src/components/wizard/ContextDetailPanel.tsx` | 22.6.3 | Context breakdown slide-out panel |
| `ui/src/components/wizard/ConfidenceBreakdown.tsx` | 22.6.3 | Visual confidence source breakdown |
| `ui/src/components/wizard/ContextCategorySection.tsx` | 22.6.3 | Collapsible category section |
| `ui/src/components/wizard/InlineGenerationPopover.tsx` | 22.6.4 | Compact generation trigger from graph |
| `tests/unit/test_wizard_activity.py` | 22.6.5 | Backend unit tests |
| `tests/e2e/test_wizard_graph.py` | 22.6.5 | E2E integration tests |

#### Modified Files (~11)

| File | Sub-Phase | Changes |
|------|-----------|---------|
| `knowledge_extraction/wizard/models.py` | 22.6.1 | 8 new Pydantic models |
| `knowledge_extraction/wizard/job_manager.py` | 22.6.1 | `get_active_jobs()` method |
| `knowledge_extraction/wizard/draft_store.py` | 22.6.1 | `get_draft_status_map()` method |
| `knowledge_extraction/wizard/service.py` | 22.6.1 | `get_activity()`, `get_context_breakdown()`, helpers |
| `knowledge_extraction/wizard/context_assembler.py` | 22.6.1 | Add `entity_id` to glossary/semantic queries |
| `knowledge_extraction/api/routers/wizard.py` | 22.6.1 | 3 new endpoints |
| `ui/src/api/types.ts` | 22.6.2 | Wizard activity TypeScript types |
| `ui/src/api/wizard.ts` | 22.6.2 | 3 new API functions |
| `ui/src/lib/colors.ts` | 22.6.2 | `WIZARD_COLORS`, `DRAFT_BADGE_COLORS`, `CONTEXT_CATEGORY_COLORS` |
| `ui/src/App.tsx` | 22.6.2 | Wrap with `WizardActivityProvider` |
| `ui/src/components/graph/GraphCanvas.tsx` | 22.6.2 | New props, 10 new stylesheet selectors, animation, overlay logic |
| `ui/src/pages/Lineage.tsx` | 22.6.4 | URL params, context overlay, ticker, doc indicators, filter |
| `ui/src/pages/Graph.tsx` | 22.6.4 | Wizard data pass-through, context menu |
| `ui/src/pages/Governance.tsx` | 22.6.4 | Draft badges on impact graph |
| `ui/src/components/wizard/DraftReviewPanel.tsx` | 22.6.4 | "View Context Graph" button |
| `ui/src/components/shared/EntityDetailPanel.tsx` | 22.6.4 | Wizard action buttons |

### 7.7 PRD Requirements Traceability

| PRD Req | TDD Section | Sub-Phase |
|---------|-------------|-----------|
| W1 | 2.5 (activity endpoint) | 22.6.1 |
| W2 | 2.5 (context breakdown endpoint) | 22.6.1 |
| W3 | 2.4 (context_entity_ids in ActiveJob) | 22.6.1 |
| W4 | 2.4 (BatchProgress model) | 22.6.1 |
| W5 | 2.4 (ContextBreakdown categories) | 22.6.1 |
| W6 | 3.5 (WizardActivityContext polling) | 22.6.2 |
| W7 | 3.7 (generating node teal pulse) | 22.6.2 |
| W8 | 3.7 (queued node dashed border) | 22.6.2 |
| W9 | 3.7 (context_source amber glow) | 22.6.2 |
| W10 | 3.7 (draft_status badge selectors) | 22.6.2 |
| W11 | 3.9 (WizardActivityTicker) | 22.6.2 |
| W12 | 3.7 (prefers-reduced-motion check) | 22.6.2 |
| W13 | 3.5 (visibilitychange listener) | 22.6.2 |
| W14 | 3.7 (pending → purple border) | 22.6.2 |
| W15 | 3.7 (accepted/edited → green border) | 22.6.2 |
| W16 | 3.7 (published → green thick border) | 22.6.2 |
| W17 | 5.8 (undocumented → gray underlay) | 22.6.4 |
| W18 | 2.5 (status-map endpoint) | 22.6.1 |
| W19 | 3.5 (fetch once + refresh on completion) | 22.6.2 |
| W20 | 4.3 (useContextOverlay activateOverlay) | 22.6.3 |
| W21 | 3.7 (context-contributor class, teal ring) | 22.6.2 |
| W22 | 3.7 (context-edge class, teal tint) | 22.6.2 |
| W23 | 3.7 (context-dimmed class, 0.2 opacity) | 22.6.2 |
| W24 | 4.6 (CONTEXT_CATEGORY_COLORS) | 22.6.3 |
| W25 | 4.4 (graphEntityIds + "not in view" label) | 22.6.3 |
| W26 | 4.6 (ContextCategorySection contribution text) | 22.6.3 |
| W27 | 4.4 (ContextDetailPanel 400px slide-out) | 22.6.3 |
| W28 | 4.4 (panel header) | 22.6.3 |
| W29 | 4.4 (collapsible sections) | 22.6.3 |
| W30 | 4.6 (upstream_lineage section) | 22.6.3 |
| W31 | 4.6 (downstream_lineage section) | 22.6.3 |
| W32 | 4.6 (glossary_terms section) | 22.6.3 |
| W33 | 4.6 (dbt_links section) | 22.6.3 |
| W34 | 4.6 (usage_stats section) | 22.6.3 |
| W35 | 4.6 (quality_info section) | 22.6.3 |
| W36 | 4.6 (tags section) | 22.6.3 |
| W37 | 4.6 (semantic_layer section) | 22.6.3 |
| W38 | 4.4 (entity click → EntityDetailPanel) | 22.6.3 |
| W39 | 4.4 (onHighlightEntity callback) | 22.6.3 |
| W40 | 4.5 (ConfidenceBreakdown component) | 22.6.3 |
| W41 | 5.4 (DraftReviewPanel "View Context Graph") | 22.6.4 |
| W42 | 5.5 (GraphContextMenu on Lineage) | 22.6.4 |
| W43 | 5.5 (GraphContextMenu on Graph) | 22.6.4 |
| W44 | 5.7 (EntityDetailPanel wizard buttons) | 22.6.4 |
| W45 | 5.3 (URL param state preservation) | 22.6.4 |
| W46 | 5.6 (InlineGenerationPopover) | 22.6.4 |
| W47 | 5.6 (immediate pulse on generation start) | 22.6.4 |
| W48 | 5.8 (doc_status on lineage nodes) | 22.6.4 |
| W49 | 5.8 (status from draftStatusMap) | 22.6.4 |
| W50 | 5.8 (documentation tooltip) | 22.6.4 |
| W51 | 5.8 (showUndocumentedOnly toggle) | 22.6.4 |

### 7.8 End-to-End Verification Checklist

```bash
# 1. Start infrastructure
./scripts/start_neo4j.sh
./scripts/start_api.sh --bg
cd ui && npm run dev &

# 2. Load demo data + generate some drafts
./scripts/load_demo_data.sh
# Via API or Wizard UI, generate 3+ drafts for entities with rich context

# 3. Verify Phase 22.6.1 (Backend)
curl -s http://localhost:8000/api/v1/wizard/activity | python3 -m json.tool
curl -s http://localhost:8000/api/v1/wizard/drafts/status-map | python3 -m json.tool
curl -s http://localhost:8000/api/v1/wizard/activity/context/bigquery:proj.ds.table | python3 -m json.tool

# 4. Verify Phase 22.6.2 (Activity + Badges)
# Open http://localhost:5173/lineage
# Start a batch generation in another tab → Wizard page
# Observe: nodes pulse teal, ticker shows progress, badges appear on completion

# 5. Verify Phase 22.6.3 (Context Panel + Overlay)
# On Lineage: select entity with draft → click "Show Generation Context"
# Observe: non-contributing nodes dim, contributing nodes get teal ring
# Observe: ContextDetailPanel slides out with 8 categories
# Click entity in panel → EntityDetailPanel opens

# 6. Verify Phase 22.6.4 (Navigation)
# On Wizard: review a draft → click "View Context Graph"
# Observe: Lineage opens with entity selected and context overlay active
# On Lineage: right-click undocumented node → "Generate Description"
# Observe: InlineGenerationPopover opens → click Generate → node pulses
# On EntityDetailPanel: verify "Generate Description" / "View Draft" buttons

# 7. Run tests
python3 -m pytest tests/unit/test_wizard_activity.py -v
python3 -m pytest tests/e2e/test_wizard_graph.py -v
cd ui && npx vitest run
```

---

*Created: 2026-03-05*
*Phase: 22.6 — Wizard ↔ Graph Integration*
*Amends: Phase 22 Graph Explorer UI TDD*
