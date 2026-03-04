# Phase 22: Graph Explorer UI — Technical Design Document

**Version**: 1.0
**Date**: 2026-02-07
**Status**: Planning
**Priority**: HIGH (showcases all Phase 21 graph intelligence features)
**Effort**: ~200-250 hours (5 sub-phases)
**Tech Stack**: React 18 + Vite, Cytoscape.js, Tailwind CSS, TypeScript
**Depends on**: Phase 21 (complete), Gap 4 fix (0 edges bug)
**PRD**: `docs/design/GRAPH_EXPLORER_UI_PRD.md`

---

## Table of Contents

1. [Context](#1-context)
2. [Sub-Phase 22.1: Core Shell, Shared Components, Overview & Explore](#sub-phase-221)
3. [Sub-Phase 22.2: Graph Explorer, Lineage, Glossary](#sub-phase-222)
4. [Sub-Phase 22.3: Paths & Similarity](#sub-phase-223)
5. [Sub-Phase 22.4: Governance, Patterns, Health](#sub-phase-224)
6. [Sub-Phase 22.5: Context Assembly Visualizer](#sub-phase-225)
7. [Cross-Cutting Concerns](#7-cross-cutting-concerns)

---

## 1. Context

### 1.1 Problem Statement

The platform has 80+ REST endpoints exposing rich graph intelligence (confidence scoring, tag propagation, personalization, usage-based learning, health metrics) but no production UI for data teams to interact with. The existing HTML demos in `demo/browser/` predate Phase 21, are frozen, and use a simple Alpine.js stack unsuitable for a multi-page application with shared state.

### 1.2 What We Are Building

A new React + Vite application in `ui/` that provides 10 pages across 5 sub-phases, consuming the Graph API at `http://localhost:8000/api/v1/`.

### 1.3 Dependency Chain

```
22.1 (Shell + Explore) ───→ 22.2 (Graph + Lineage)
                                    │
                                    └───→ 22.3 (Intelligence)
                                                │
                                                └───→ 22.4 (Governance + Health)
                                                            │
                                                            └───→ 22.5 (Context Engine)
```

### 1.4 Global Design Decisions

| Decision | Detail |
|----------|--------|
| React + Vite | Greenfield; largest ecosystem for data-heavy UIs; Vite for fast dev |
| TypeScript | Type safety; generate interfaces from Pydantic response models |
| Tailwind CSS | Matches existing demo stack; utility-first; dark mode support |
| Cytoscape.js | Already used in demos and API export format; mature graph library |
| Dark mode default | Better for graph visualization; preferred by data professionals |
| Workspace rail nav | Linear/Figma-style; spatial grouping encodes elementary→advanced |
| Command palette (Cmd+K) | Non-negotiable for data professionals who type, not click |
| Live graph via API | Connects to `http://localhost:8000/api/v1/`; no mock data layer initially |
| Recharts | Lightweight SVG-based charts; React-native |
| Axios | HTTP client with interceptors, base URL, cancellation |

### 1.5 API Endpoints Consumed (Complete Map)

| Router | Endpoints | Used by Phase |
|--------|----------|---------------|
| entities | `GET /entities`, `GET /entities/{id}`, `GET /entities/{id}/relationships` | 22.1 |
| search | `GET /search`, `POST /search/advanced` | 22.1 |
| statistics | `GET /statistics` | 22.1 |
| layers | `GET /layers/overview`, `GET /layers/entity-types`, `GET /layers/health`, `GET /layers/{layer}/orphans` | 22.1, 22.4 |
| graph_health | `GET /graph/health`, `GET /graph/health/trends` | 22.1, 22.4 |
| export | `GET /export/cytoscape`, `GET /export/graphml`, `GET /export/d3` | 22.2 |
| lineage | `GET /lineage/{id}/upstream`, `GET /lineage/{id}/downstream` | 22.2 |
| lineage_strength | `GET /lineage/strength/{src}/{tgt}`, `GET /lineage/strength/implicit` | 22.2 |
| glossary | `GET /glossary/*` (glossaries, categories, terms, synonyms, related, definitions) | 22.2 |
| fast | `GET /fast/tables/search`, `GET /fast/search`, `GET /fast/terms/resolve` | 22.1, 22.2, 22.5 |
| paths | `GET /paths`, `POST /paths/recommend`, `POST /paths/compare`, `GET /paths/exists` | 22.3 |
| similarity | `GET /similarity/entities/{id}/similar`, `POST /similarity/compare`, `GET /similarity/duplicates` | 22.3 |
| tags | `GET /tags/search`, `GET /tags/{entity_id}`, `POST /tags/propagate` | 22.4 |
| impact | `GET /impact/{entity_id}` | 22.4 |
| patterns | `GET /patterns/templates`, `POST /patterns/execute` | 22.4 |
| feedback | `GET /feedback/stats` | 22.4 |
| deep | `POST /deep/context/generate`, `POST /deep/traverse/full` | 22.5 |
| context | `POST /context/terms/lookup` | 22.5 |

---

<a name="sub-phase-221"></a>
## Sub-Phase 22.1: Core Shell, Shared Components, Overview & Explore Pages

**Component**: Application Shell, Design System, Shared Components, 2 Pages
**Status**: Planning
**Depends on**: Phase 21 (complete), Gap 4 fix (desirable)
**Effort**: 45-55 hours

### 2.1 Overview

Build the application scaffold: React + Vite + Tailwind + TypeScript, the shell (workspace rail, command palette, role selector), all shared components, TypeScript API types, and two initial pages (Overview dashboard, Entity Catalog).

### 2.2 Requirements

#### Functional Requirements

**Application Shell:**
- F1: Workspace icon rail (48px collapsed, 240px expanded on hover/click)
- F2: Three navigation groups: Explore (5 items), Intelligence (4 items), Context (1 item)
- F3: Command palette (Cmd+K / Ctrl+K) with entity search, page navigation, action execution
- F4: Role selector (bottom of rail) persisted to localStorage, applied to all role-aware API calls
- F5: Entity Detail Panel (right slide-over, 400px) accessible from any entity click anywhere in app

**Overview Page (`/`):**
- F6: Hero metrics strip — entity count, relationship count, quality score gauge, edge density, orphan count
- F7: Layer composition — stacked bar showing entities per layer (Physical, Logical, Semantic, Business)
- F8: Relationship type distribution — treemap or proportional bar
- F9: Source system breakdown — donut chart (BigQuery, dbt, Dataplex, Dataform)
- F10: Health trend sparkline — quality score over 30 days
- F11: Quick action cards linking to other pages

**Entity Catalog Page (`/explore`):**
- F12: Unified search bar with fuzzy toggle, entity type filter chips, role-aware results
- F13: Faceted filter panel — entity_type, source_system, layer, has_tag
- F14: Sortable paginated results table — name, type, source, extracted_at
- F15: Advanced search toggle with property filters and relationship filters
- F16: Click any row to open Entity Detail Panel

#### Non-Functional Requirements

- N1: Page load < 2 seconds on initial render
- N2: Search results appear < 300ms (leveraging fast API sub-150ms)
- N3: Dark mode default, light mode toggle
- N4: Minimum viewport: 1280px (desktop-first)
- N5: Accessible keyboard navigation (Tab, Esc, Cmd+K)

### 2.3 Architecture

#### 2.3.1 Project Structure

```
ui/
├── index.html
├── package.json
├── vite.config.ts
├── tsconfig.json
├── tailwind.config.ts
├── postcss.config.js
├── src/
│   ├── main.tsx                          # App entry point
│   ├── App.tsx                           # Router + shell layout
│   ├── api/
│   │   ├── client.ts                     # Axios instance, base URL, interceptors
│   │   ├── types.ts                      # TypeScript interfaces from Pydantic models
│   │   ├── entities.ts                   # GET /entities, GET /entities/{id}, etc.
│   │   ├── search.ts                     # GET /search, POST /search/advanced
│   │   ├── health.ts                     # GET /graph/health, GET /graph/health/trends
│   │   ├── statistics.ts                 # GET /statistics
│   │   └── layers.ts                     # GET /layers/overview, GET /layers/entity-types
│   ├── components/
│   │   ├── shell/
│   │   │   ├── WorkspaceRail.tsx         # Icon rail navigation
│   │   │   ├── CommandPalette.tsx         # Cmd+K modal
│   │   │   ├── RoleSelector.tsx          # Role dropdown
│   │   │   └── Layout.tsx                # Shell layout (rail + content + panels)
│   │   ├── shared/
│   │   │   ├── EntityDetailPanel.tsx     # Right slide-over entity detail
│   │   │   ├── ConfidenceIndicator.tsx   # Badge/bar for confidence values
│   │   │   ├── TagBadge.tsx              # Colored pill for tag categories
│   │   │   ├── LayerBadge.tsx            # Colored badge for architecture layers
│   │   │   ├── SearchBar.tsx             # Reusable search with debounce
│   │   │   └── DataTable.tsx             # Sortable, paginated table
│   │   └── charts/
│   │       ├── QualityGauge.tsx          # Radial gauge (0-100)
│   │       ├── StackedBar.tsx            # Layer composition
│   │       ├── Donut.tsx                 # Source breakdown
│   │       └── Sparkline.tsx             # Trend line
│   ├── pages/
│   │   ├── Overview.tsx                  # Dashboard (/)
│   │   └── Explore.tsx                   # Entity catalog (/explore)
│   ├── hooks/
│   │   ├── useApi.ts                     # Generic fetch hook with loading/error
│   │   ├── useRole.ts                    # Role state (localStorage + context)
│   │   └── useEntityDetail.ts            # Panel open/close state + entity fetching
│   ├── context/
│   │   ├── RoleContext.tsx               # Role provider
│   │   └── EntityDetailContext.tsx        # Entity panel provider
│   ├── lib/
│   │   ├── colors.ts                     # Layer, tag, source, confidence color maps
│   │   └── constants.ts                  # Entity types, relationship types, role types
│   └── styles/
│       └── globals.css                   # Tailwind base + custom CSS variables
```

#### 2.3.2 Component Hierarchy

```
App
├── RoleProvider
│   ├── EntityDetailProvider
│   │   ├── Layout
│   │   │   ├── WorkspaceRail
│   │   │   │   └── RoleSelector
│   │   │   ├── CommandPalette (modal overlay)
│   │   │   ├── <Page> (Router outlet)
│   │   │   │   ├── Overview
│   │   │   │   └── Explore
│   │   │   └── EntityDetailPanel (conditional slide-over)
```

#### 2.3.3 API Integration

The UI connects to the Graph API at `http://localhost:8000/api/v1/`. Vite dev server proxies `/api` to port 8000 to avoid CORS during development.

**Vite proxy config:**
```typescript
// vite.config.ts
export default defineConfig({
  server: {
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      }
    }
  }
});
```

#### 2.3.4 TypeScript Types (from Pydantic Response Models)

Key response models to type (from `knowledge_extraction/api/models/responses.py`):

| Python Model | TypeScript Interface | Used By |
|--------------|---------------------|---------|
| `EntityResponse` | `Entity` | EntityDetailPanel, Explore |
| `PaginatedEntitiesResponse` | `PaginatedEntities` | Explore |
| `SearchResponse` | `SearchResults` | SearchBar, CommandPalette |
| `SearchResultItem` | `SearchResult` | SearchBar, CommandPalette |
| `GraphStatistics` | `GraphStats` | Overview |
| `RelationshipResponse` | `Relationship` | EntityDetailPanel |
| `EntityWithRelationshipsResponse` | `EntityWithRelationships` | EntityDetailPanel |
| `HealthStatus` | `HealthStatus` | Overview |

**Graph Health types** (from `knowledge_extraction/api/routers/graph_health.py`):

```typescript
interface GraphHealth {
  entities: number;
  relationships: number;
  avg_edges_per_node: number;
  orphan_nodes: number;
  stale_entities: number;
  confidence_distribution: Record<string, number>;
  tag_coverage: number;
  quality_score: number;
  quality_components: Record<string, number>;
  timestamp: string;
}

interface GraphHealthTrend {
  date: string;
  quality_score: number;
  density: number;
  confidence_avg: number;
  tag_coverage: number;
  freshness: number;
}

interface GraphHealthTrends {
  trends: GraphHealthTrend[];
  period_days: number;
}
```

### 2.4 Detailed Design

#### 2.4.1 WorkspaceRail

```
Navigation items (3 groups with visual dividers):

EXPLORE:
  Overview    /            Cmd+1    GridIcon
  Explore     /explore     Cmd+2    SearchIcon
  Graph       /graph       Cmd+3    NetworkIcon        (Phase 22.2)
  Lineage     /lineage     Cmd+4    GitBranchIcon      (Phase 22.2)
  Glossary    /glossary    Cmd+5    BookIcon            (Phase 22.2)
─────────────
INTELLIGENCE:
  Paths       /paths       Cmd+6    RouteIcon           (Phase 22.3)
  Governance  /governance  Cmd+7    ShieldIcon          (Phase 22.4)
  Patterns    /patterns    Cmd+8    TemplateIcon        (Phase 22.4)
  Health      /health      Cmd+9    HeartPulseIcon      (Phase 22.4)
─────────────
CONTEXT:
  Context     /context     Cmd+0    BrainIcon           (Phase 22.5)

═════════════ (pinned bottom)
  Role        (dropdown)            UserIcon
```

Pages not yet implemented show as disabled (muted icon, no click handler, tooltip "Coming soon"). Keyboard shortcuts (`Cmd+1` through `Cmd+0`) registered globally via `useEffect`.

#### 2.4.2 CommandPalette

Triggered by `Cmd+K` / `Ctrl+K`. Modal overlay centered, max-width 640px.

**Input modes:**
- Default: searches entities via `GET /api/v1/fast/search?q=...&user_role=...`
- `>` prefix: page navigation ("Go to Health", "Go to Lineage")
- `@` prefix: role switch ("@finance", "@engineering")

**Results grouped:** Entities | Pages | Actions

**Keyboard:** Arrow keys navigate, Enter selects, Esc closes.

**Debounce:** 200ms on keystroke, cancel previous request on new input.

#### 2.4.3 EntityDetailPanel

Right slide-over (400px) with semi-transparent backdrop. Opens when `useEntityDetail().open(entityId)` is called from any component.

**Data fetching:**
1. `GET /api/v1/entities/{entityId}` — core data
2. `GET /api/v1/entities/{entityId}/relationships?direction=both&limit=20` — relationships

**Sections:**
- **Header**: name, type badge (LayerBadge), source system badge
- **Properties**: key-value table from `entity.properties`
- **Relationships**: grouped by type, each showing target entity name + confidence (ConfidenceIndicator)
- **Tags**: TagBadge pills
- **Actions**: "View Lineage", "View Impact", "Find Similar", "Open in Graph" (disabled if page not yet built)

#### 2.4.4 Overview Page

**Layout:** CSS grid — 5-column metric strip at top, 2-column below (layer composition left, relationship distribution right), full-width trend sparkline, quick action cards.

**Data fetching (parallel on mount):**
- `GET /api/v1/graph/health` → quality score, edge density, orphans, confidence avg
- `GET /api/v1/graph/health/trends?days=30` → sparkline data
- `GET /api/v1/statistics` → entity/relationship counts, type distributions
- `GET /api/v1/layers/overview` → layer metrics

**Error handling:** Each section independent — one API failure shows error badge on that section, not full-page error.

#### 2.4.5 Explore Page

**Layout:** 240px filter panel on left, remaining width for search + results table.

**Search flow:**
1. User types in SearchBar
2. After 300ms debounce: `GET /api/v1/search?q=...&entity_types=...&fuzzy=...&user_role=...&limit=25&offset=0`
3. Results populate DataTable
4. Pagination: offset-based, 25 per page

**Filter panel:**
- Entity type checkboxes (grouped by layer using `GET /api/v1/layers/entity-types`)
- Source system checkboxes (derived from statistics)
- Has tag dropdown (PII, FINANCIAL, COMPLIANCE, etc.)

**DataTable columns:** Name (monospace, clickable → EntityDetailPanel), Type (LayerBadge), Source, Extracted At (relative time)

#### 2.4.6 Color System

```typescript
// lib/colors.ts
export const LAYER_COLORS = {
  physical: '#3B82F6',   // blue-500
  logical: '#10B981',    // emerald-500
  semantic: '#F59E0B',   // amber-500
  business: '#8B5CF6',   // purple-500
  metadata: '#64748B',   // slate-500
} as const;

export const TAG_COLORS = {
  PII: '#EF4444',
  PII_ANONYMIZED: '#EF4444',
  FINANCIAL: '#F59E0B',
  FINANCIAL_SUMMARY: '#F59E0B',
  COMPLIANCE: '#8B5CF6',
  SENSITIVITY: '#F97316',
  STATISTICAL: '#0EA5E9',
  DOMAIN: '#94A3B8',
} as const;

export const SOURCE_COLORS = {
  bigquery: '#4285F4',
  dbt: '#FF694B',
  dataform: '#34A853',
  dataplex: '#FBBC04',
} as const;

// Confidence: red (#EF4444) at 0.0 → yellow (#EAB308) at 0.5 → green (#22C55E) at 1.0
export function confidenceColor(value: number): string {
  if (value < 0.5) {
    // Red to Yellow
    const t = value * 2;
    return interpolateColor('#EF4444', '#EAB308', t);
  }
  // Yellow to Green
  const t = (value - 0.5) * 2;
  return interpolateColor('#EAB308', '#22C55E', t);
}
```

### 2.5 Testing Strategy

#### 2.5.1 Test Setup
- **Vitest** for unit tests
- **React Testing Library** for component tests
- **MSW** (Mock Service Worker) for API mocking in tests

#### 2.5.2 Test Scenarios

| Test | Type | What |
|------|------|------|
| WorkspaceRail renders all nav items | Component | All 10 items rendered, correct active state |
| WorkspaceRail keyboard shortcuts | Component | Cmd+1 through Cmd+0 navigate correctly |
| CommandPalette opens on Cmd+K | Component | Modal appears, input focused |
| CommandPalette search | Component | Debounced API call, results grouped |
| EntityDetailPanel opens/closes | Component | Slide-over animation, data fetched |
| Overview loads all data | Page | 4 parallel API calls, all sections render |
| Overview handles API errors | Page | Error state shown per section, not full-page |
| Explore search with filters | Page | Search bar + facets produce correct API call |
| Explore pagination | Page | Next/prev buttons update offset |
| RoleSelector persists | Integration | Role saved to localStorage, applied to API calls |
| Color system matches spec | Unit | Layer, tag, source colors match design system |
| confidenceColor gradient | Unit | 0.0=red, 0.5=yellow, 1.0=green |

### 2.6 Success Criteria

- [ ] Application shell renders with workspace rail, command palette, role selector
- [ ] Overview page displays all 5 metric sections with live data from 4 API endpoints
- [ ] Explore page searches entities with filters, displays paginated results
- [ ] Entity Detail Panel opens from any entity click, shows properties + relationships
- [ ] Command palette searches entities, navigates pages, switches roles
- [ ] Dark mode default, light mode toggle
- [ ] All TypeScript interfaces match Pydantic response models
- [ ] 12+ component/page tests passing
- [ ] Page load < 2s, search < 300ms

### 2.7 Implementation Sequence

| Step | Task | Hours |
|------|------|-------|
| 1 | Scaffold React + Vite + Tailwind + TypeScript | 2 |
| 2 | API client + TypeScript types from Pydantic models | 4 |
| 3 | Color system + constants | 2 |
| 4 | WorkspaceRail + Layout | 6 |
| 5 | CommandPalette | 8 |
| 6 | EntityDetailPanel + context | 6 |
| 7 | RoleSelector + context | 3 |
| 8 | Shared components: ConfidenceIndicator, TagBadge, LayerBadge, SearchBar, DataTable | 6 |
| 9 | Chart components: QualityGauge, StackedBar, Donut, Sparkline | 6 |
| 10 | Overview page | 4 |
| 11 | Explore page | 4 |
| 12 | Tests | 6 |
| 13 | Polish + dark/light toggle | 3 |

---

<a name="sub-phase-222"></a>
## Sub-Phase 22.2: Graph Explorer, Lineage, Glossary Pages

**Component**: 3 Pages + GraphCanvas shared component
**Status**: Planning
**Depends on**: Phase 22.1
**Effort**: 50-60 hours

### 3.1 Overview

Three visual exploration pages that make the graph tangible. The Graph Explorer is the free-form topology view. Lineage is the directed flow view (upstream/downstream). Glossary bridges business concepts to physical assets.

### 3.2 Requirements

**Graph Explorer (`/graph`):**
- F1: Full-viewport Cytoscape.js canvas with nodes colored by entity type
- F2: Edge confidence encoding (thickness 1-4px, opacity 30-100%, color red→yellow→green)
- F3: Layout selector (cose-bilkent, dagre, concentric, breadthfirst)
- F4: Filter overlay — entity type toggles, relationship type toggles, confidence threshold slider
- F5: Right-click node → expand neighborhood (`GET /entities/{id}/relationships`)
- F6: Node click → Entity Detail Panel; edge click → confidence + strength detail
- F7: Initial load from `GET /export/cytoscape?max_nodes=200`

**Lineage (`/lineage`):**
- F8: Entity picker (search type-ahead) for root entity
- F9: Direction toggle: Upstream / Downstream / Both
- F10: Depth slider (1-10, default 5)
- F11: Confidence threshold slider (0.0-1.0) with live filtering
- F12: Dagre layout (left→right flow), nodes aligned by depth level
- F13: Table view toggle as alternative to graph
- F14: Implicit lineage section (`GET /lineage/strength/implicit`)

**Glossary (`/glossary`):**
- F15: Tree navigation (left panel, 280px) — Glossary → Category → Term
- F16: Term detail — definition, SQL expression, synonyms, related terms
- F17: Data asset links — assets this term DEFINES, clickable to Entity Detail Panel

### 3.3 Architecture

#### 3.3.1 New Files

```
ui/src/
├── components/
│   ├── graph/
│   │   ├── GraphCanvas.tsx               # Cytoscape.js wrapper (CRITICAL shared component)
│   │   ├── GraphControls.tsx             # Layout selector, zoom, fit, screenshot
│   │   ├── GraphFilterOverlay.tsx        # Entity/relationship type toggles, confidence slider
│   │   └── EdgeDetail.tsx                # Edge click detail (confidence, strength, type)
│   └── lineage/
│       ├── EntityPicker.tsx              # Search type-ahead for root entity
│       ├── LineageControls.tsx           # Direction, depth, confidence controls
│       └── LineageTable.tsx              # Tabular lineage view
├── pages/
│   ├── Graph.tsx
│   ├── Lineage.tsx
│   └── Glossary.tsx
├── api/
│   ├── export.ts                         # GET /export/cytoscape, /graphml, /d3
│   ├── lineage.ts                        # GET /lineage/{id}/upstream, /downstream
│   ├── glossary.ts                       # GET /glossary/* endpoints
│   └── fast.ts                           # GET /fast/tables/search (for entity picker)
```

#### 3.3.2 GraphCanvas Component (Critical Shared Component)

This is the most important shared component — used by Graph, Lineage, Governance (impact), and Context pages.

```typescript
interface GraphCanvasProps {
  elements: cytoscape.ElementDefinition[];  // Cytoscape format (nodes + edges)
  layout?: string;                          // 'cose-bilkent' | 'dagre' | 'concentric' | 'breadthfirst'
  onNodeClick?: (nodeId: string) => void;
  onEdgeClick?: (edgeId: string, data: EdgeData) => void;
  onNodeRightClick?: (nodeId: string, position: Position) => void;
  selectedNodeId?: string;
  filterConfig?: {
    entityTypes?: string[];
    relationshipTypes?: string[];
    minConfidence?: number;
  };
  style?: CytoscapeStylesheet;             // Override default styling
}
```

**Node styling:**
- Color by layer (from `lib/colors.ts`)
- Label = entity name (truncated to 20 chars)
- Size proportional to relationship count (min 30px, max 60px)
- Selected node: highlighted border, slight scale

**Edge styling:**
- Width = `confidence * 3 + 1` (1px at 0.0, 4px at 1.0)
- Opacity = `confidence * 0.7 + 0.3` (30% at 0.0, 100% at 1.0)
- Color = `confidenceColor(confidence)`
- Label = relationship type (small font, shown on hover)

### 3.4 Key API Integrations

| Page | API Endpoint | Purpose |
|------|-------------|---------|
| Graph | `GET /export/cytoscape?max_nodes=200` | Initial graph load (native Cytoscape format) |
| Graph | `GET /entities/{id}/relationships?direction=both` | Neighborhood expansion |
| Graph | `GET /lineage/strength/{source}/{target}` | Edge strength on click |
| Lineage | `GET /lineage/{id}/upstream?max_depth=N&min_confidence=C` | Upstream traversal |
| Lineage | `GET /lineage/{id}/downstream?max_depth=N&min_confidence=C` | Downstream traversal |
| Lineage | `GET /lineage/strength/implicit` | Discovered implicit lineage |
| Lineage | `GET /fast/tables/search?q=...` | Entity picker search |
| Glossary | `GET /glossary/glossaries` | List glossaries |
| Glossary | `GET /glossary/glossaries/{id}/categories` | Categories |
| Glossary | `GET /glossary/glossaries/{id}/terms` | Terms |
| Glossary | `GET /glossary/terms/{id}` | Term detail |
| Glossary | `GET /glossary/terms/{id}/synonyms` | Synonyms |
| Glossary | `GET /glossary/terms/{id}/related` | Related terms |
| Glossary | `GET /glossary/terms/{id}/definitions` | Asset links |

### 3.5 Testing Strategy

| Test | Type | What |
|------|------|------|
| GraphCanvas renders nodes and edges | Component | Cytoscape instance created, elements visible |
| GraphCanvas node click fires callback | Component | onNodeClick called with correct ID |
| GraphCanvas filter hides/shows elements | Component | Filter config removes low-confidence edges |
| Layout selector changes layout | Component | Layout name applied to Cytoscape |
| Lineage entity picker searches | Component | Debounced API call, results shown |
| Lineage depth slider updates graph | Page | Slider change triggers API refetch |
| Glossary tree navigation loads terms | Page | Click category, terms populate |
| Glossary term detail shows asset links | Page | Assets clickable → EntityDetailPanel |

### 3.6 Success Criteria

- [ ] GraphCanvas renders Cytoscape graph with confidence-encoded edges
- [ ] 4 layout options work (cose-bilkent, dagre, concentric, breadthfirst)
- [ ] Right-click expand adds connected nodes dynamically
- [ ] Lineage depth slider + confidence slider filter the graph in real time
- [ ] Glossary tree navigation loads terms with definitions and asset links
- [ ] All entity clicks across all 3 pages open Entity Detail Panel

### 3.7 Implementation Sequence

| Step | Task | Hours |
|------|------|-------|
| 1 | GraphCanvas wrapper + Cytoscape styling | 12 |
| 2 | Graph page + controls + filters | 10 |
| 3 | Lineage page + entity picker + controls | 12 |
| 4 | Glossary page + tree nav + term detail | 8 |
| 5 | API client extensions (export, lineage, glossary, fast) | 4 |
| 6 | Tests | 8 |
| 7 | Polish | 6 |

---

<a name="sub-phase-223"></a>
## Sub-Phase 22.3: Paths & Similarity Page

**Component**: 1 Page with 4 tabs (Path Finder | Join Paths | Similarity | Duplicates)
**Status**: Complete
**Depends on**: Phase 22.2 (reuses GraphCanvas)
**Effort**: 35-45 hours

### 4.1 Overview

Four capabilities in one page via tabs: Path Finder (point-to-point path discovery with layer/relationship filtering), Join Paths (multi-table join recommendation), Similarity (entity comparison), Duplicate Detection. This page demonstrates the graph's intelligence for practical workflows like "how do I join these tables?" and "are there duplicates?"

### 4.2 Requirements

**Path Finder tab:**
- F1: Two entity pickers (From / To)
- F2: Algorithm selector: Shortest / All / Optimal
- F3: Max hops slider (1-10)
- F4: Visual path display (mini GraphCanvas or linear flow diagram)
- F5: Multi-factor score breakdown (hop count 30%, quality 25%, freshness 20%, usage 15%, tests 10%)
- F6: Collapsible filter panel with layer chips (Physical/Logical/Semantic/Business/Metadata) and relationship type group checkboxes (Lineage/Structural/Referential/Semantic/Resolution/Quality/Metadata)
- F7: Layer chips map to `entity_types` query param; relationship groups map to `relationship_types` query param. Physical layer only includes joinable entities (table, view, column) — container entities (dataset, schema, catalog_entry, aspect) are excluded to prevent spurious paths through shared containment (e.g. two tables in the same dataset).
- F8: All filters enabled by default; when all enabled, no filter params sent (no filter = all types)

**Join Paths tab:**
- F9: Multi-table EntityPicker (add 2-10 tables, displayed as removable chips)
- F10: Optimization goal radio (shortest / quality / performance)
- F11: Max hops per pair slider (1-10)
- F12: Calls `POST /paths/recommend` with selected tables
- F13: Results rendered as recommendation cards with join sequences, scores, and notes

**Path comparison (deferred):**
- F14: Path comparison side-by-side (`POST /paths/compare`)

**Similarity tab:**
- F8: Entity picker → find similar entities (`GET /similarity/entities/{id}/similar`)
- F9: Results with score bars + component breakdown (4 algorithms)
- F10: Side-by-side comparison (`POST /similarity/compare`) showing shared/unique columns

**Duplicates tab:**
- F11: Threshold slider (0.5-1.0)
- F12: Entity type and source system filters
- F13: Duplicate pairs with scores and recommendations

### 4.3 Architecture

#### 4.3.1 New Files

```
ui/src/
├── pages/
│   └── Paths.tsx                         # Tabbed page (Path Finder | Join Paths | Similarity | Duplicates)
├── lib/
│   └── pathFilters.ts                    # Layer→entity_types, group→relationship_types mappings
├── components/
│   └── paths/
│       ├── PathVisualizer.tsx            # Linear path display with scoring
│       ├── PathScoreBreakdown.tsx        # 5-factor score radar/bar chart
│       ├── PathFilters.tsx              # Collapsible filter panel (layer chips + rel checkboxes)
│       ├── JoinPathResults.tsx          # Recommendation cards for multi-table join paths
│       ├── SimilarityResults.tsx         # Results with component bars
│       ├── EntityComparison.tsx          # Side-by-side column comparison
│       └── DuplicatesList.tsx            # Duplicate pairs with actions
├── api/
│   ├── paths.ts                          # GET /paths, POST /paths/recommend, /compare
│   └── similarity.ts                     # GET /similarity/*, POST /similarity/*
```

### 4.4 Key API Integrations

| Tab | API Endpoint | Purpose |
|-----|-------------|---------|
| Path Finder | `GET /paths?from=...&to=...&algorithm=...&max_hops=...` | Find paths |
| Path Finder | `POST /paths/recommend` | Multi-table join recommendation |
| Path Finder | `POST /paths/compare` | Compare multiple paths |
| Path Finder | `GET /paths/exists?from=...&to=...` | Quick existence check |
| Similarity | `GET /similarity/entities/{id}/similar?algorithm=composite` | Find similar |
| Similarity | `POST /similarity/compare` | Side-by-side comparison |
| Duplicates | `GET /similarity/duplicates?threshold=...&entity_type=...` | Find duplicates |

### 4.5 Detailed Design

#### 4.5.1 PathVisualizer

Linear horizontal flow diagram showing each entity as a node and each relationship as a labeled arrow between them. Below the path, a PathScoreBreakdown component shows the 5-factor score as horizontal bars:

```
[users] ──HAS_COLUMN──→ [user_id] ──SAME_AS──→ [customer_id] ──HAS_COLUMN──→ [orders]

Score: 0.87
  Hop Count (30%):  ████████░░  0.80
  Quality (25%):    █████████░  0.92
  Freshness (20%):  ████████░░  0.85
  Usage (15%):      ██████████  0.95
  Tests (10%):      ███████░░░  0.75
```

#### 4.5.2 EntityComparison

Two-column layout showing entity properties side-by-side. Shared columns highlighted in green, unique columns in blue (left entity) or orange (right entity).

### 4.6 Testing Strategy

| Test | Type | What |
|------|------|------|
| Path Finder finds paths between entities | Page | API call with correct params, path rendered |
| Algorithm selector changes results | Page | Shortest vs All vs Optimal produce different paths |
| PathScoreBreakdown renders 5 components | Component | All bars visible with correct widths |
| Filter panel expands/collapses | Component | Collapsed by default; click toggles visibility |
| Layer chips toggle entity_types param | E2E | Disabling Physical adds entity_types to API request |
| Relationship checkboxes toggle param | E2E | Unchecking Lineage adds relationship_types to API request |
| Join Paths tab shows table picker | Page | EntityPicker, goal radios, max hops slider visible |
| Join Paths button disabled < 2 tables | Page | Button disabled until 2+ tables added |
| Join Paths results render cards | E2E | Recommendation cards with join steps and scores |
| Similarity search returns results | Page | Entity picker → results with scores |
| EntityComparison shows shared/unique | Component | Columns correctly categorized |
| Duplicate detection with threshold | Page | Slider change filters results |

### 4.7 Success Criteria

- [ ] Path Finder visualizes paths with multi-factor score breakdown
- [ ] 3 algorithms (shortest, all, optimal) produce different results
- [ ] Multi-table join recommendation works for 3+ tables
- [ ] Similarity shows 4-component breakdown (column overlap, name, schema, profile)
- [ ] Side-by-side comparison shows shared/unique columns clearly
- [ ] Duplicate detection lists pairs above threshold with recommendation

### 4.8 Implementation Sequence

| Step | Task | Hours |
|------|------|-------|
| 1 | Path Finder tab + PathVisualizer + PathScoreBreakdown | 12 |
| 2 | Similarity tab + SimilarityResults + EntityComparison | 10 |
| 3 | Duplicates tab + DuplicatesList | 6 |
| 4 | API client extensions (paths, similarity) | 3 |
| 5 | Tests | 6 |
| 6 | Polish | 4 |

---

<a name="sub-phase-224"></a>
## Sub-Phase 22.4: Governance, Patterns, Health Pages

**Component**: 3 Pages
**Status**: Planning
**Depends on**: Phase 22.2 (reuses GraphCanvas for impact visualization)
**Effort**: 40-50 hours

### 5.1 Overview

Three pages for data governance, graph auditing, and health monitoring. Governance has two tabs: Tag Explorer (browse/search tags, visualize propagation) and Impact Analysis (blast radius visualization). Patterns runs predefined graph audit templates. Health shows the quality score dashboard with trends.

### 5.2 Requirements

**Governance (`/governance`):**

*Tag Explorer tab:*
- F1: Tag category browser with entity counts per category
- F2: Search entities by tag category: `GET /tags/search?category=PII`
- F3: Entity tag detail: detected vs propagated, confidence, source, propagation path
- F4: Tag propagation visualization — select entity, show tag cascade downstream via lineage

*Impact Analysis tab:*
- F5: Entity picker for root entity
- F6: Depth slider (1-10)
- F7: Visual impact tree using GraphCanvas with confidence decay (opacity fading)
- F8: PII-tagged entities highlighted with warning colors
- F9: Affected entities list with type, name, depth, path_confidence, tags

**Patterns (`/patterns`):**
- F10: Template gallery — 6 cards organized by category (Governance, Quality, Discovery)
- F11: Dynamic parameter form based on selected template
- F12: Results table with action buttons (View in Graph, View Lineage, Open Entity)

**Health (`/health`):**
- F13: Quality score radial gauge (0-100, green/yellow/red)
- F14: 5-component score breakdown with weights
- F15: 30-day trend chart (multi-series: quality, density, confidence, tags, freshness)
- F16: Layer health matrix — grid per layer with health score and issues
- F17: Feedback statistics — total, by signal, relationships adjusted
- F18: Orphan summary with link to "find-orphan-entities" pattern

### 5.3 Architecture

#### 5.3.1 New Files

```
ui/src/
├── pages/
│   ├── Governance.tsx                    # Tabbed (Tag Explorer | Impact Analysis)
│   ├── Patterns.tsx                      # Pattern template runner
│   └── Health.tsx                        # Graph health dashboard
├── components/
│   ├── governance/
│   │   ├── TagCategoryBrowser.tsx        # Category cards with counts
│   │   ├── TagEntityDetail.tsx           # Tags on an entity (detected vs propagated)
│   │   ├── ImpactTree.tsx               # GraphCanvas with confidence decay
│   │   └── AffectedEntitiesList.tsx     # Table of impacted entities
│   ├── patterns/
│   │   ├── TemplateGallery.tsx          # 6 pattern cards
│   │   ├── ParameterForm.tsx            # Dynamic form from template params
│   │   └── PatternResults.tsx           # Results table with actions
│   └── health/
│       ├── TrendChart.tsx               # Multi-series line chart (30 days)
│       ├── ComponentBreakdown.tsx       # 5 weighted component bars
│       ├── LayerHealthMatrix.tsx        # Grid of layer health scores
│       └── FeedbackStats.tsx            # Feedback statistics cards
├── api/
│   ├── tags.ts                           # GET /tags/*, POST /tags/propagate
│   ├── impact.ts                         # GET /impact/{id}
│   ├── patterns.ts                       # GET /patterns/templates, POST /patterns/execute
│   └── feedback.ts                       # GET /feedback/stats
```

### 5.4 Key API Integrations

| Page | API Endpoint | Purpose |
|------|-------------|---------|
| Governance | `GET /tags/search?category=...` | Search by tag category |
| Governance | `GET /tags/{entity_id}` | Entity tag detail |
| Governance | `POST /tags/propagate` | Trigger propagation |
| Governance | `GET /impact/{entity_id}?max_depth=...&include_tags=true` | Impact analysis |
| Governance | `GET /lineage/{id}/downstream` | For propagation visualization |
| Patterns | `GET /patterns/templates` | List 6 templates |
| Patterns | `POST /patterns/execute` | Run template |
| Health | `GET /graph/health` | Current health metrics |
| Health | `GET /graph/health/trends?days=30` | Trend data |
| Health | `GET /layers/health` | Per-layer health |
| Health | `GET /layers/{layer}/orphans` | Orphan counts |
| Health | `GET /feedback/stats?days=30` | Feedback stats |

### 5.5 Detailed Design

#### 5.5.1 ImpactTree

Uses GraphCanvas with custom styling for confidence decay:

```typescript
// Edge opacity = path_confidence (fades as confidence drops at depth)
// PII nodes: red border ring
// Root node: larger size, highlighted

const impactStyle: CytoscapeStylesheet = {
  node: {
    'background-color': (node) =>
      node.data('tags')?.includes('PII') ? '#EF4444' : LAYER_COLORS[node.data('layer')],
    'border-width': (node) => node.data('tags')?.includes('PII') ? 3 : 1,
    'border-color': (node) => node.data('tags')?.includes('PII') ? '#DC2626' : '#475569',
  },
  edge: {
    opacity: (edge) => edge.data('path_confidence') * 0.7 + 0.3,
    width: (edge) => edge.data('path_confidence') * 3 + 1,
  },
};
```

#### 5.5.2 TemplateGallery

Six cards from `GET /patterns/templates`:

| Template | Category | Description |
|----------|----------|-------------|
| find-orphan-entities | Discovery | Entities with zero relationships |
| find-pii-exposure | Governance | PII flowing to untagged destinations |
| find-low-confidence-paths | Quality | Relationships below confidence threshold |
| find-stale-entities | Quality | Entities not updated within N days |
| find-untagged-downstream | Governance | Downstream entities missing parent tags |
| find-cross-system-gaps | Discovery | Expected cross-system links not found |

Each card shows: icon, name, description, category badge, "Run" button.

#### 5.5.3 Quality Score Gauge

Radial gauge from QualityGauge component (already built in 22.1) but larger (200px) with the 5 weighted components displayed below:

```
        ┌─────────┐
        │   73    │    ← Radial gauge
        │  /100   │
        └─────────┘

  Density (25%)      ████████░░  0.65
  Confidence (25%)   █████████░  0.88
  Cross-Layer (20%)  ██████░░░░  0.55
  Tags (15%)         ████████░░  0.72
  Freshness (15%)    █████████░  0.85
```

### 5.6 Testing Strategy

| Test | Type | What |
|------|------|------|
| Tag category browser loads categories | Page | API call, cards with counts |
| Impact tree renders with confidence decay | Component | Edges fade at depth |
| PII entities highlighted in impact tree | Component | Red border on PII nodes |
| Template gallery shows 6 templates | Page | All 6 cards rendered |
| Parameter form generates from template | Component | Dynamic fields match template.parameters |
| Pattern execution shows results | Page | POST call, results in table |
| Health gauge shows quality score | Component | Correct value and color |
| Trend chart renders 30 days | Component | Multi-series line chart |
| Layer health matrix shows per-layer | Component | Grid with scores |

### 5.7 Success Criteria

- [ ] Tag Explorer shows categories with counts, entity tags with detected vs propagated distinction
- [ ] Impact Analysis renders tree with confidence decay (visually fading edges)
- [ ] PII entities highlighted in impact blast radius
- [ ] All 6 pattern templates load, execute, and display results
- [ ] Health gauge shows quality score, 5 components with correct weights
- [ ] 30-day trend chart renders with toggleable series
- [ ] Layer health matrix shows per-layer scores

### 5.8 Implementation Sequence

| Step | Task | Hours |
|------|------|-------|
| 1 | Governance page — tags tab (TagCategoryBrowser, TagEntityDetail) | 8 |
| 2 | Governance page — impact tab (ImpactTree, AffectedEntitiesList) | 8 |
| 3 | Patterns page (TemplateGallery, ParameterForm, PatternResults) | 8 |
| 4 | Health page (TrendChart, ComponentBreakdown, LayerHealthMatrix, FeedbackStats) | 10 |
| 5 | API client extensions (tags, impact, patterns, feedback) | 4 |
| 6 | Tests | 8 |
| 7 | Polish | 4 |

---

<a name="sub-phase-225"></a>
## Sub-Phase 22.5: Context Assembly Visualizer

**Component**: 1 Page (capstone)
**Status**: Planning
**Depends on**: Phase 22.4
**Effort**: 30-40 hours

### 6.1 Overview

The capstone page that demonstrates the full intelligence pipeline. Enter a natural language question, select a role, and watch the 7-step context assembly process unfold — from concept extraction through all 4 layers to the final context package. Shows how the same question produces different context for different roles.

### 6.2 Requirements

- F1: Text input for natural language question
- F2: Role selector (uses existing RoleContext) + optional department input
- F3: Execute button → `POST /deep/context/generate`
- F4: 7-step vertical pipeline/stepper showing each stage with results
- F5: At each step, show extracted data (concepts, matched terms, resolved tables, join paths)
- F6: Mini GraphCanvas showing traversed nodes at each step (highlighted subgraph)
- F7: Final context output in collapsible JSON viewer with token estimate
- F8: Role comparison — run same question with different roles, show side-by-side differences
- F9: Manual full traversal mode: `POST /deep/traverse/full` with strategy selection

### 6.3 Architecture

#### 6.3.1 New Files

```
ui/src/
├── pages/
│   └── Context.tsx                       # Context assembly visualizer
├── components/
│   └── context/
│       ├── StepPipeline.tsx              # 7-step vertical stepper
│       ├── StepDetail.tsx                # Expandable detail per step
│       ├── ContextOutput.tsx             # JSON viewer + token estimate + export
│       └── RoleComparison.tsx            # Side-by-side role comparison
├── api/
│   ├── deep.ts                           # POST /deep/context/generate, /traverse/full
│   └── context.ts                        # POST /context/terms/lookup
```

#### 6.3.2 7-Step Pipeline

The context assembly pipeline from `knowledge_extraction/context/` follows these steps:

```
1. Concept Extraction     → Extract business concepts from NL question
2. Term Resolution        → Match concepts to glossary terms
3. Entity Discovery       → Find matching entities via search
4. Relationship Traversal → Walk graph from matched entities
5. Context Pruning        → Score and prune subgraph by relevance
6. Personalization        → Apply role-based reranking
7. Package Assembly       → Build final context package
```

Each step is displayed as a card in a vertical stepper with:
- Step number + name
- Status indicator (pending → running → complete)
- Expandable detail showing the step's output
- Entity/relationship count at this step

### 6.4 Key API Integrations

| Feature | API Endpoint | Purpose |
|---------|-------------|---------|
| Context generation | `POST /deep/context/generate` | Full 7-step pipeline |
| Manual traversal | `POST /deep/traverse/full` | Layer-by-layer with strategy selection |
| Term lookup | `POST /context/terms/lookup` | Resolve individual business terms |
| Fast term resolve | `GET /fast/terms/resolve?term=...&user_role=...` | Quick role-aware resolution |

### 6.5 Detailed Design

#### 6.5.1 StepPipeline

Vertical stepper with animated transitions:

```
 ① Concept Extraction          ✓ Complete (3 concepts)
    ┌──────────────────────────────────────┐
    │ "revenue", "segment", "quarter"      │
    └──────────────────────────────────────┘
    │
 ② Term Resolution             ✓ Complete (2 matches)
    ┌──────────────────────────────────────┐
    │ "revenue" → Revenue (confidence 0.95)│
    │ "segment" → Customer Segment (0.88)  │
    └──────────────────────────────────────┘
    │
 ③ Entity Discovery            ✓ Complete (5 entities)
    ┌──────────────────────────────────────┐
    │ fct_orders, fct_revenue_daily,       │
    │ dim_customers, dim_segments, ...     │
    └──────────────────────────────────────┘
    │
 ...
    │
 ⑦ Package Assembly            ✓ Complete (token est: 2,340)
    ┌──────────────────────────────────────┐
    │ [View JSON] [Export] [Copy]          │
    └──────────────────────────────────────┘
```

#### 6.5.2 RoleComparison

Two-column layout showing the same question processed with two different roles:

```
┌─────────────────────┬─────────────────────┐
│ Sales               │ Marketing           │
├─────────────────────┼─────────────────────┤
│ fct_orders          │ fct_campaign_perf   │
│ dim_regions         │ dim_channels        │
│ dim_products        │ dim_products        │
│ 2,340 tokens        │ 2,890 tokens        │
└─────────────────────┴─────────────────────┘
```

Shared entities highlighted, unique entities marked with badges.

### 6.6 Testing Strategy

| Test | Type | What |
|------|------|------|
| Context page renders input and stepper | Page | Input, role selector, execute button visible |
| 7 steps displayed after execution | Page | All steps shown with correct data |
| Step expansion shows detail | Component | Click step → detail panel opens |
| JSON output viewer works | Component | Collapsible, syntax highlighted |
| Role comparison shows differences | Component | Two columns with highlighted differences |
| Token estimate calculated | Unit | Character count → token estimate |

### 6.7 Success Criteria

- [ ] Question input + role selector produces context via `POST /deep/context/generate`
- [ ] 7 steps displayed with expandable details at each step
- [ ] Mini graph shows traversed entities highlighted
- [ ] JSON output viewer with correct token estimate
- [ ] Same question with different roles shows different results in comparison view
- [ ] Manual traversal mode works with strategy toggles

### 6.8 Implementation Sequence

| Step | Task | Hours |
|------|------|-------|
| 1 | StepPipeline + StepDetail components | 10 |
| 2 | Context page + API integration | 8 |
| 3 | Mini graph integration (reuse GraphCanvas) | 6 |
| 4 | RoleComparison view | 4 |
| 5 | Tests | 4 |
| 6 | Polish | 4 |

---

## 7. Cross-Cutting Concerns

### 7.1 Error Handling

**Strategy:** Per-section error states, not full-page errors.

```typescript
// hooks/useApi.ts
interface ApiState<T> {
  data: T | null;
  loading: boolean;
  error: string | null;
  refetch: () => void;
}
```

Each section that fetches data independently shows its own loading/error state. This prevents one failed API call from blocking the entire page.

**API unavailable:** Show a persistent banner at the top: "Graph API unavailable at localhost:8000. Start the API to see live data."

### 7.2 Performance

| Concern | Mitigation |
|---------|------------|
| Large Cytoscape graphs | Limit initial load to 200 nodes; paginate expansion |
| Multiple parallel API calls | Use `Promise.allSettled` for independent fetches |
| Search debounce | 200-300ms debounce with request cancellation |
| Bundle size | Dynamic imports for Graph/Lineage pages (Cytoscape only loaded when needed) |
| Chart rendering | Recharts is SVG-based, lightweight |

### 7.3 Accessibility

| Feature | Implementation |
|---------|---------------|
| Keyboard navigation | Tab through interactive elements; Esc closes modals/panels |
| Focus management | Command palette auto-focuses input; Entity Detail Panel traps focus |
| Screen reader | Semantic HTML, aria labels on interactive elements |
| Color contrast | Tailwind dark mode colors meet WCAG AA contrast ratios |

### 7.4 State Management

No external state library (Redux, Zustand) needed. Two React contexts suffice:

1. **RoleContext**: Current role (string), setter, persisted to localStorage
2. **EntityDetailContext**: Selected entity ID, open/close methods

All other state is local to pages/components via `useState` + `useApi` hook.

### 7.5 API Client Architecture

```typescript
// api/client.ts
import axios from 'axios';

const client = axios.create({
  baseURL: '/api/v1',  // Proxied to localhost:8000 by Vite
  timeout: 10000,
});

// Request interceptor: add role header
client.interceptors.request.use((config) => {
  const role = localStorage.getItem('user_role');
  if (role) {
    config.params = { ...config.params, user_role: role };
  }
  return config;
});

// Response interceptor: normalize errors
client.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response) {
      return Promise.reject(new Error(error.response.data?.error || error.message));
    }
    return Promise.reject(new Error('Graph API unavailable'));
  }
);

export default client;
```

### 7.6 Complete File Inventory

| Sub-Phase | New Files | Total Across All |
|-----------|----------|-----------------|
| 22.1 | ~30 files | 30 |
| 22.2 | ~14 files | 44 |
| 22.3 | ~8 files | 52 |
| 22.4 | ~16 files | 68 |
| 22.5 | ~6 files | 74 |

### 7.7 Verification Plan

#### Per Sub-Phase

1. **22.1**: Start API, start UI, verify Overview loads metrics, Explore searches entities, Cmd+K works
2. **22.2**: Verify Graph renders with edges (requires Gap 4 fix), Lineage shows depth levels, Glossary loads terms
3. **22.3**: Verify path finding between two known entities, similarity comparison, duplicate detection
4. **22.4**: Verify tag search, impact analysis with decay, all 6 patterns execute, health gauge renders
5. **22.5**: Verify context generation for a question, 7 steps display, role comparison shows differences

#### End-to-End

```bash
# 1. Start infrastructure
./scripts/start_neo4j.sh
# 2. Densify graph (if not already done)
./scripts/daily_intelligence.sh
# 3. Start API
uvicorn knowledge_extraction.api.main:app --port 8000
# 4. Start UI
cd ui && npm run dev
# 5. Open http://localhost:5173
# 6. Walk through all 6 user journeys from PRD
```

---

*Created: 2026-02-07*
*Phase: 22 Technical Design*
