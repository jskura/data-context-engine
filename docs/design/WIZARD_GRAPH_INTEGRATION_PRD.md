# Wizard ↔ Graph Integration — PRD Amendment

**Version**: 1.0
**Date**: 2026-03-05
**Status:** Implemented
**Phase**: 22.6
**Amends**: `docs/design/GRAPH_EXPLORER_UI_PRD.md` (Phase 22)
**Author**: Planning Session

---

## 1. Executive Summary

The Metadata Wizard and the Graph Explorer pages currently operate in isolation. The Wizard generates descriptions by consulting ~8 categories of graph context (lineage, glossary, dbt docs, usage, quality, tags, semantic layer, downstream consumers), but this rich provenance is invisible to users — both during generation and after.

**Phase 22.6 bridges Wizard and Graph**, adding:
1. **Real-time generation activity** — pulsing nodes on all graph pages while the Wizard is actively generating
2. **Historical provenance** — persistent badges showing which entities contributed context to a generated description
3. **Context detail panel** — slide-out breakdown of all context sources grouped by category
4. **Bidirectional navigation** — Wizard → "View context graph" and Lineage → "Generate description"

This makes the Wizard's graph-powered intelligence *visible and explorable*, turning a black-box generation pipeline into a transparent, auditable process.

---

## 2. Problem Statement

### What's missing today

| Problem | Impact |
|---------|--------|
| Wizard generates descriptions in a black box | Users can't judge quality without understanding what informed the output |
| No visibility into active generation from graph pages | Data engineer browsing lineage doesn't know colleague is generating descriptions for entities in view |
| `context_snapshot` is stored per draft but never surfaced | Rich provenance data collected but wasted — no UI reads it |
| No way to trigger generation from graph exploration | User discovers undocumented entity in lineage, must manually navigate to Wizard and find it again |
| No way to see generation context spatially | Wizard shows text; graph shows topology. The connection between "these 5 upstream tables informed this description" is invisible |

### Who benefits

| Role | Benefit |
|------|---------|
| Data Engineer | Sees generation activity on entities they depend on; can trigger generation from lineage view |
| Governance Lead | Can audit what context informed each generated description (compliance) |
| Platform Engineer | Understands how graph density translates to description quality (denser graph → better descriptions) |
| Data Analyst | Can verify that the right business terms and glossary entries were considered |

---

## 3. User Journeys

### Journey 7: "What context powered this description?" (Data Engineer — Provenance Audit)

```
Wizard → select dim_customers → view generated draft
  → confidence 0.85, strategy: graph_enriched
    → click "View Context Graph" button
      → Lineage page opens with dim_customers as root
        → 4 upstream tables highlighted teal (context contributors)
        → 2 glossary terms highlighted as diamond nodes
        → 1 dbt_model highlighted as logical node
        → Context Panel slides out: 8 categories, 12 entities total
          → Click upstream "raw_customers" → Entity Detail Panel
            → See its description was also generated (purple badge)
```

**Pages touched**: Wizard → Lineage (with context overlay) → Entity Detail
**Time to insight**: < 1 minute

### Journey 8: "Generate descriptions from lineage view" (Data Engineer — Contextual Generation)

```
Lineage → root: fct_orders → downstream depth 3
  → 5 of 23 downstream nodes show gray "undocumented" badge
    → Right-click dim_dates → context menu → "Generate Description"
      → Inline generation config popover (strategy, depth, model)
        → Click "Generate" → node starts pulsing teal
          → 3 upstream nodes + 2 glossary terms pulse amber (context being read)
            → 8 seconds later → pulse stops → purple "draft ready" badge appears
              → Click node → Entity Detail Panel shows draft preview
                → "Open in Wizard" link → full review workflow
```

**Pages touched**: Lineage → (inline generation) → Entity Detail → Wizard
**Time to insight**: < 30 seconds from discovery to generation start

### Journey 9: "Monitor batch generation across the graph" (Platform Engineer)

```
Wizard → select entire analytics dataset → batch generate (45 tables)
  → Switch to Lineage page → search "analytics"
    → 12 of 45 tables visible in lineage tree
      → 3 nodes pulsing teal (currently generating)
      → 5 nodes show purple "draft ready" badge (completed)
      → 4 nodes still gray (queued)
        → Generation ticker in top-right: "Generating: 8/45 complete"
          → Each node transitions: gray → pulsing teal → purple badge
            → Click any purple node → Entity Detail shows draft + confidence
```

**Pages touched**: Wizard → Lineage (monitoring)
**Time to insight**: Real-time monitoring throughout batch

---

## 4. Feature Requirements

### 4.1 Wizard Activity Service (Backend)

| ID | Requirement | Priority |
|----|-------------|----------|
| W1 | `GET /api/v1/wizard/activity` — returns all active jobs with entity_ids being processed and their status (queued/generating/completed/failed) | Must |
| W2 | `GET /api/v1/wizard/activity/context/{entity_id}` — returns the `context_snapshot` for an entity's current/latest draft, structured by category | Must |
| W3 | Activity endpoint includes `context_entity_ids` — flat list of all entity IDs consulted during context assembly (extracted from `context_snapshot`) | Must |
| W4 | Activity response includes `batch_progress` for batch jobs: `{ total, completed, failed, current_entity_id, queued_entity_ids }` | Must |
| W5 | Context snapshot response decomposes into categories: `{ upstream_lineage: [...], downstream_lineage: [...], glossary_terms: [...], dbt_links: [...], usage_stats: {...}, quality_info: {...}, tags: [...], semantic_layer: [...] }` | Must |

### 4.2 Real-Time Generation Activity on Graph Pages

| ID | Requirement | Priority |
|----|-------------|----------|
| W6 | `WizardActivityContext` — React context that polls `GET /wizard/activity` every 3 seconds when any graph page is mounted | Must |
| W7 | Nodes currently being generated pulse with teal (`#14B8A6`, teal-500) glow animation (CSS `@keyframes` on Cytoscape overlay) | Must |
| W8 | Nodes queued for generation show a subtle teal dashed border (not pulsing) | Should |
| W9 | Nodes whose context is being actively read pulse with amber (`#F59E0B`) glow (secondary animation, lighter than teal) | Should |
| W10 | When generation completes for a node, pulse stops and a persistent purple (`#8B5CF6`) "draft ready" badge appears (small dot, top-right of node) | Must |
| W11 | Generation activity ticker — small banner at top of graph pages: "Wizard: Generating 3/45 tables..." with progress. Clickable to open Wizard page. | Should |
| W12 | All animations respect `prefers-reduced-motion` media query — fallback to static badges | Must |
| W13 | Activity polling pauses when browser tab is not visible (`document.hidden`) | Should |

### 4.3 Historical Provenance Badges on Graph Nodes

| ID | Requirement | Priority |
|----|-------------|----------|
| W14 | Nodes with a `pending` draft show a purple dot badge (top-right corner of node) | Must |
| W15 | Nodes with an `accepted`/`edited` draft show a green dot badge | Must |
| W16 | Nodes with a `published` draft show a filled green dot badge (solid, not outline) | Should |
| W17 | Nodes with no description and no draft show a gray "undocumented" dot badge | Should |
| W18 | Badge data comes from a lightweight `GET /api/v1/wizard/drafts/status-map` endpoint returning `{ [entity_id]: draft_status }` for all entities with drafts | Must |
| W19 | Status map is fetched once on page mount and cached; refreshed when `WizardActivityContext` detects a job completion | Must |

### 4.4 Context Overlay on Graph

| ID | Requirement | Priority |
|----|-------------|----------|
| W20 | "Show generation context" mode — when activated for an entity, highlights all nodes that contributed to its context assembly in the current graph view | Must |
| W21 | Context-contributing nodes get a teal border ring (distinct from selection blue and SAME_AS amber) | Must |
| W22 | Context-contributing edges get increased opacity and a teal tint | Should |
| W23 | Non-contributing nodes and edges dim to 20% opacity (focus effect) | Must |
| W24 | Category legend appears showing which context categories are represented: colored dots for lineage (blue), glossary (amber), dbt (orange), usage (sky), quality (green), tags (slate), semantic (purple) | Should |
| W25 | Nodes not in the current graph view but in the context snapshot are listed in the Context Detail Panel with "not in view" indicator | Must |
| W26 | Click the teal border ring on any context node to see its specific contribution (e.g., "Upstream source — provided column lineage for 4 columns") | Should |

### 4.5 Context Detail Panel (Side Panel)

| ID | Requirement | Priority |
|----|-------------|----------|
| W27 | Right slide-out panel (400px, same pattern as `EntityDetailPanel`) showing full context breakdown for a selected entity's draft | Must |
| W28 | Panel header: entity name, draft status badge, confidence score, generation strategy, model used | Must |
| W29 | Collapsible sections for each context category, with entity count per section | Must |
| W30 | **Upstream Lineage** section: list of upstream entities with names, types, depth, and what they contributed (column lineage, transformation type) | Must |
| W31 | **Downstream Lineage** section: list of downstream consumers | Should |
| W32 | **Glossary Terms** section: matched business terms with definitions | Must |
| W33 | **dbt Documentation** section: linked dbt_model/dbt_source descriptions that were consulted | Must |
| W34 | **Usage Statistics** section: query count, co-queried tables | Should |
| W35 | **Quality Info** section: test count, assertion count, quality score | Should |
| W36 | **Tags** section: tags that were considered (PII, domain, etc.) | Should |
| W37 | **Semantic Layer** section: related metrics/dimensions from dbt semantic models | Should |
| W38 | Each entity in the panel is clickable → opens `EntityDetailPanel` | Must |
| W39 | "Highlight in graph" button per entity — scrolls graph to node and applies selection highlight | Should |
| W40 | Panel shows confidence breakdown: base 0.5 + which sources contributed +0.1 each | Must |

### 4.6 Bidirectional Cross-Navigation

| ID | Requirement | Priority |
|----|-------------|----------|
| W41 | **Wizard → Lineage**: "View Context Graph" button on `DraftReviewPanel` navigates to `/lineage?entity_id={id}&context_overlay=true` | Must |
| W42 | **Lineage → Wizard**: Right-click context menu on any node includes "Generate Description" (opens inline config popover) and "Open in Wizard" (navigates to `/wizard?entity_id={id}`) | Must |
| W43 | **Graph Explorer → Wizard**: Same right-click menu options as Lineage | Must |
| W44 | **Entity Detail Panel → Wizard**: "Generate Description" button when entity has no draft; "View Draft" button when draft exists | Must |
| W45 | **Wizard → Lineage** preserves Wizard page state via URL (entity_id in query param) so back-navigation returns to same draft | Should |
| W46 | Inline generation config popover (triggered from graph pages) — compact version of `GenerationConfig` with strategy, depth, and "Generate" button | Must |
| W47 | After inline generation starts, node immediately enters pulsing state without requiring page refresh | Must |

### 4.7 Documentation Status on Lineage Page (Specific Enhancement)

| ID | Requirement | Priority |
|----|-------------|----------|
| W48 | Lineage nodes show documentation completeness indicator: filled circle = fully documented, half circle = partially documented (table yes, columns incomplete), empty circle = undocumented | Must |
| W49 | Documentation status sourced from `GET /wizard/coverage/{dataset}` or the status-map endpoint | Must |
| W50 | Hovering over documentation indicator shows tooltip: "12/18 columns documented" or "No description" | Should |
| W51 | Filter toggle on Lineage controls: "Show undocumented only" — dims all documented entities to focus on gaps | Should |

---

## 5. New Shared Components

| Component | Purpose | Used By |
|-----------|---------|---------|
| `WizardActivityProvider` | React context polling wizard activity | App shell (wraps all pages) |
| `WizardActivityTicker` | Top-of-page banner showing generation progress | Graph, Lineage, Governance |
| `ContextOverlay` | Highlights context-contributing nodes on GraphCanvas | Lineage, Graph, Governance |
| `ContextDetailPanel` | Right slide-out showing context breakdown by category | Lineage, Graph |
| `DraftStatusBadge` | Small dot badge overlay on Cytoscape nodes | GraphCanvas (all graph pages) |
| `DocCompleteBadge` | Documentation completeness indicator on nodes | GraphCanvas (all graph pages) |
| `InlineGenerationPopover` | Compact generation config for right-click trigger | Lineage, Graph |
| `ConfidenceBreakdown` | Visual breakdown of 0.5 base + source contributions | ContextDetailPanel, DraftReviewPanel |

---

## 6. New API Endpoints

| Endpoint | Method | Response | Purpose |
|----------|--------|----------|---------|
| `/wizard/activity` | GET | `WizardActivity` | Active jobs, entity statuses, batch progress |
| `/wizard/activity/context/{entity_id}` | GET | `ContextBreakdown` | Structured context snapshot by category |
| `/wizard/drafts/status-map` | GET | `Record<string, DraftStatus>` | Lightweight map of all entity draft statuses |

### Response Models

```typescript
interface WizardActivity {
  active_jobs: {
    job_id: string;
    entity_id: string;          // or batch label
    status: JobStatus;
    progress: BatchProgress | null;
    started_at: string;
  }[];
  entity_statuses: Record<string, EntityGenerationStatus>;
  // Maps entity_id → current state for all entities in active jobs
}

type EntityGenerationStatus =
  | 'queued'       // In a batch job, not yet started
  | 'assembling'   // Context assembly in progress
  | 'generating'   // LLM generating description
  | 'completed'    // Draft ready
  | 'failed';      // Generation failed

interface BatchProgress {
  total: number;
  completed: number;
  failed: number;
  current_entity_id: string | null;
  queued_entity_ids: string[];
}

interface ContextBreakdown {
  entity_id: string;
  entity_name: string;
  strategy: GenerationStrategy;
  confidence: number;
  confidence_breakdown: {
    base: 0.5;
    lineage: boolean;    // +0.1
    glossary: boolean;   // +0.1
    dbt_docs: boolean;   // +0.1
    usage: boolean;      // +0.1
    quality: boolean;    // +0.1
  };
  categories: {
    upstream_lineage: ContextEntity[];
    downstream_lineage: ContextEntity[];
    glossary_terms: ContextEntity[];
    dbt_links: ContextEntity[];
    usage_stats: UsageStats | null;
    quality_info: QualityInfo | null;
    tags: TagInfo[];
    semantic_layer: ContextEntity[];
  };
  all_entity_ids: string[];  // Flat list for graph highlighting
}

interface ContextEntity {
  entity_id: string;
  entity_type: string;
  name: string;
  contribution: string;  // Human-readable: "Upstream source (depth 2)"
}
```

---

## 7. Design Specifications

### 7.1 New Colors

| Purpose | Color | Hex | Tailwind | Usage |
|---------|-------|-----|----------|-------|
| Active generation | Teal | `#14B8A6` | teal-500 | Pulsing glow on generating nodes |
| Context contributor | Teal (lighter) | `#5EEAD4` | teal-300 | Border ring on context nodes |
| Context read (active) | Amber | `#F59E0B` | amber-500 | Pulse on nodes being read for context |
| Draft ready | Purple | `#8B5CF6` | purple-500 | Badge dot on nodes with pending drafts |
| Published | Green | `#22C55E` | green-500 | Badge dot on nodes with published drafts |
| Undocumented | Gray | `#64748B` | slate-500 | Badge dot on undocumented nodes |

### 7.2 Node Badge Positions

```
 ┌─────────┐
 │  Entity  │ ● ← Draft status badge (top-right, 8px circle)
 │   Name   │
 └─────────┘
  ◐ ← Documentation completeness (bottom-left, 10px)
```

### 7.3 Pulse Animation

```css
@keyframes wizard-pulse {
  0%   { box-shadow: 0 0 0 0 rgba(20, 184, 166, 0.7); }
  70%  { box-shadow: 0 0 0 12px rgba(20, 184, 166, 0); }
  100% { box-shadow: 0 0 0 0 rgba(20, 184, 166, 0); }
}

/* Cytoscape overlay equivalent */
node[wizard_status="generating"] {
  overlay-color: #14B8A6;
  overlay-opacity: 0.3;
  overlay-padding: 12px;
  /* Animated via cy.animation() loop */
}

node[wizard_status="queued"] {
  border-style: dashed;
  border-color: #14B8A6;
  border-width: 2px;
}

node[wizard_status="context_source"] {
  overlay-color: #F59E0B;
  overlay-opacity: 0.2;
  overlay-padding: 8px;
}
```

### 7.4 Context Overlay Visual

When "Show generation context" is active:

```
                    ┌─────────────┐
                    │ raw_events  │ ← teal ring (upstream context)
                    └──────┬──────┘
                           │ DERIVES_FROM (teal tint)
                    ┌──────┴──────┐
  ◇ "Revenue" ──── │ fct_orders  │ ● ← SELECTED (blue + purple badge)
  (glossary, teal)  └──────┬──────┘
                           │ (dimmed, not context)
                    ┌──────┴──────┐
                    │ rpt_summary │ ← dimmed (20% opacity)
                    └─────────────┘

  Legend: ■ Lineage  ◇ Glossary  ▣ dbt  ○ Usage  ✓ Quality
```

---

## 8. Implementation Approach

### 8.1 Backend Changes

1. **Extend `WizardJob` model** with `context_entity_ids: List[str]` — populated during context assembly
2. **Add `/wizard/activity` router** — reads from job manager's in-memory state
3. **Add `/wizard/activity/context/{entity_id}` router** — reads `context_snapshot` from DraftStore, decomposes by category
4. **Add `/wizard/drafts/status-map` router** — single Cypher query returning `{entity_id: status}` for all current drafts
5. **Enrich context assembly** — `ContextAssembler` tracks entity_ids it visits during each Cypher query and attaches them to the result

### 8.2 Frontend Changes

1. **`WizardActivityContext`** — new React context wrapping the app, polls `/wizard/activity` every 3s
2. **Extend `GraphCanvas`** — accepts `wizardActivity` and `draftStatusMap` props; applies node badges and animations
3. **`ContextDetailPanel`** — new component, parallel to `EntityDetailPanel`
4. **Extend `DraftReviewPanel`** — add "View Context Graph" button
5. **Extend Lineage/Graph/Governance pages** — consume `WizardActivityContext`, pass data to `GraphCanvas`
6. **Right-click context menu** — add "Generate Description" and "Open in Wizard" actions
7. **URL parameter handling** — Lineage reads `?entity_id=` and `?context_overlay=true` on mount

### 8.3 GraphCanvas Extension Strategy

The shared `GraphCanvas` already supports data-driven styling via node attributes (`discovery_source` for embedding badges). The same pattern applies:

- Activity data mapped to `wizard_status` node attribute: `queued | generating | context_source | null`
- Draft status mapped to `draft_status` node attribute: `pending | accepted | edited | published | null`
- Cytoscape stylesheet extended with new selectors
- Animation via `cy.animation()` loop for pulsing (Cytoscape's built-in animation API)

---

## 9. Amended Feature Table (Updates to Original PRD)

### 5.5 Lineage (`/lineage`) — Amended

| ID | Requirement | Priority | Status |
|----|-------------|----------|--------|
| F25 | Entity picker (search type-ahead) for root entity | Must | Implemented |
| F26 | Direction toggle: Upstream / Downstream / Both | Must | Implemented |
| F27 | Depth slider (1-10) and confidence threshold slider | Must | Implemented |
| F28 | Dagre layout (left→right flow) aligned by depth | Must | Implemented |
| F29 | Table view toggle as alternative to graph | Should | Implemented |
| F30 | Implicit lineage section | Should | Deferred |
| **F30a** | **Wizard generation activity on nodes (pulse, badges)** | **Must** | **New** |
| **F30b** | **Documentation completeness indicators on nodes** | **Must** | **New** |
| **F30c** | **Context overlay mode for generation provenance** | **Must** | **New** |
| **F30d** | **Context detail panel (slide-out)** | **Must** | **New** |
| **F30e** | **Right-click "Generate Description" with inline config** | **Must** | **New** |
| **F30f** | **"Show undocumented only" filter toggle** | **Should** | **New** |
| **F30g** | **Generation activity ticker banner** | **Should** | **New** |

### 5.4 Graph Explorer (`/graph`) — Amended

| ID | Requirement | Priority | Status |
|----|-------------|----------|--------|
| **F24a** | **Wizard generation activity on nodes (same as Lineage)** | **Must** | **New** |
| **F24b** | **Right-click "Generate Description" / "Open in Wizard"** | **Must** | **New** |
| **F24c** | **Draft status badges on nodes** | **Must** | **New** |

### 5.8 Governance (`/governance`) — Amended

| ID | Requirement | Priority | Status |
|----|-------------|----------|--------|
| **F44a** | **Wizard draft status badges on impact analysis graph** | **Should** | **New** |

### 5.5 Shared Components — Amended

| Component | Purpose | Used By |
|-----------|---------|---------|
| GraphCanvas | Cytoscape.js wrapper (critical shared) | Graph, Lineage, Governance, Context |
| **↳ WizardOverlay** | **Sub-system: badges + animations + context highlighting** | **GraphCanvas** |

---

## 10. Non-Functional Requirements (Amendments)

| ID | Requirement | Target |
|----|-------------|--------|
| N10 | Activity polling overhead | < 50ms per poll (lightweight endpoint) |
| N11 | Status-map endpoint latency | < 100ms (single indexed Cypher query) |
| N12 | Pulse animation frame rate | 60fps (CSS/Cytoscape animation, no JS per-frame) |
| N13 | Context overlay toggle latency | < 200ms (data already fetched, style toggle only) |
| N14 | Polling pauses on hidden tab | `document.visibilitychange` listener |

---

## 11. Out of Scope (Amended)

Original out-of-scope items remain, with these **moved IN scope**:

| Previously Out of Scope | Now In Scope | Rationale |
|------------------------|-------------|-----------|
| ~~Real-time WebSocket updates~~ | Polling-based activity (not WebSocket) | 3s polling is sufficient; no WebSocket needed |
| ~~Data editing / write operations~~ | Inline generation trigger from graph | Read-only *exploration* still holds; generation is a Wizard write-back, not a graph edit |

**Still out of scope for Phase 22.6:**
- WebSocket/SSE push for generation events (polling is sufficient)
- Wizard job cancellation from graph pages (cancel only from Wizard page)
- Bulk generation from graph selection (select multiple nodes → batch generate)
- Context diff between draft versions (v1 context vs v2 context comparison)

---

## 12. Success Metrics (Amendments)

| Metric | Target | How to Measure |
|--------|--------|----------------|
| Context overlay activatable from Lineage | Works for any entity with a draft | Manual test |
| Generation triggerable from Lineage right-click | Opens inline config, starts job, node pulses | Manual test |
| Batch generation visible across graph pages | Nodes transition through states correctly | Test with 10+ table batch |
| Context detail panel shows all 8 categories | Verified against `context_snapshot` data | Compare panel vs raw JSON |
| Bidirectional navigation preserves state | Wizard → Lineage → back returns to same draft | Manual walkthrough |
| Activity polling does not degrade graph perf | No frame drops during 3s polling | Chrome DevTools perf monitor |
| Draft status badges visible on 200-node graph | Badges render without overlap/clutter | Visual test with dense graph |

---

## 13. Dependency Chain

```
Phase 22.6 depends on:
  ├── Phase 22.2 (Lineage page) ✅ — already implemented
  ├── Phase 22.4 (Governance page) ✅ — already implemented
  ├── Wizard backend ✅ — fully implemented (14 endpoints)
  └── Wizard UI ✅ — fully implemented (7 components)

Phase 22.6 implementation order:
  1. Backend: /wizard/activity + /wizard/drafts/status-map endpoints
  2. Backend: /wizard/activity/context/{id} endpoint + context decomposition
  3. Frontend: WizardActivityContext + polling infrastructure
  4. Frontend: GraphCanvas wizard overlay (badges + animations)
  5. Frontend: ContextDetailPanel component
  6. Frontend: Context overlay mode on GraphCanvas
  7. Frontend: Bidirectional navigation (URL params, right-click menus)
  8. Frontend: InlineGenerationPopover component
  9. Integration testing across all graph pages
```

---

*Created: 2026-03-05*
*Amends: Phase 22 Graph Explorer UI PRD*
*Phase: 22.6 — Wizard ↔ Graph Integration*
