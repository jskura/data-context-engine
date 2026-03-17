# Graph Explorer UI — Product Requirements Document

**Version**: 1.0
**Date**: 2026-02-07
**Status**: Planning
**Phase**: 22
**Author**: Phase 22 Planning Session

---

## 1. Executive Summary

The Graph Context Engine has 80+ REST API endpoints, 48 entity types, 45+ relationship types, and a complete graph intelligence layer (confidence scoring, tag propagation, personalization, usage-based learning, health metrics). None of this is accessible through a production-quality UI.

The existing HTML demos in `demo/browser/` predate Phase 21, are frozen per strategic guardrail, and use a simple Alpine.js stack unsuitable for a multi-page application with shared state.

**Phase 22 builds a new standalone React application** in `ui/` that connects to the live Graph API and makes the full intelligence layer explorable.

---

## 2. Problem Statement

### For Data Engineers
- Cannot visualize impact of schema changes across the graph
- No way to browse entity relationships or lineage without raw API calls
- Cannot discover duplicate tables or find optimal join paths visually

### For Data Analysts
- No way to search the knowledge graph by business terms
- Cannot understand how tables relate to glossary concepts
- Cannot compare similar entities or evaluate data quality visually

### For Governance Leads
- No dashboard for PII flow tracking across lineage
- Cannot visualize tag propagation rules and their effects
- No audit view for graph health or pattern detection results

### For Platform Engineers
- No dashboard for graph health metrics and quality trends
- Cannot run graph audit patterns through a UI
- No way to demonstrate platform value to stakeholders

---

## 3. Target Audience

| Role | Primary Use | Pages Used Most |
|------|------------|-----------------|
| Data Engineer | Impact analysis, lineage, join discovery | Graph, Lineage, Paths |
| Data Analyst | Entity discovery, glossary, similarity | Explore, Glossary, Paths |
| Governance Lead | PII tracking, tag audit, compliance | Governance, Patterns |
| Platform Engineer | Health monitoring, quality trends | Health, Overview |
| AI/ML Engineer | Context assembly understanding | Context Engine |
| New Team Member | Data landscape orientation | Overview, Explore, Glossary |

---

## 4. User Journeys

### Journey 1: "What breaks if I change this table?" (Data Engineer)

```
Overview (glance at health)
  → Cmd+K: search "raw_events"
    → Entity Detail Panel (12 relationships, 3 tags)
      → "View Lineage" → Lineage page (downstream, depth=5)
        → 23 downstream entities, confidence fading at depth 4-5
          → "View Impact" → Governance > Impact Analysis
            → Blast radius: 8 high-confidence, 15 low-confidence
            → PII on 3 downstream entities (red badges)
```

**Pages touched**: Overview → Explore (Cmd+K) → Lineage → Governance
**Time to insight**: < 2 minutes

### Journey 2: "Find the right table for revenue analysis" (Data Analyst)

```
Cmd+K: "revenue"
  → 3 Glossary Terms, 5 Tables, 2 Metrics
  → Glossary page → "Revenue" term (synonyms: "revenue", "top line") → 4 data asset mappings
    → Entity Detail → "Find Similar" → Paths > Similarity tab
      → Compare fct_orders vs fct_revenue_daily
        → Paths > Join Paths tab → add fct_orders + dim_customers + dim_regions
          → "Find Join Paths" → 3 recommendations (best: score 0.91, 4 hops)
            → Join step 1: fct_orders → dim_customers (direct, score 0.95)
            → Join step 2: dim_customers → Customer glossary term → dim_regions (3 hops, score 0.87)
```

**Pages touched**: Glossary → Explore → Paths & Similarity
**Time to insight**: < 3 minutes

### Journey 3: "Where does PII flow?" (Governance Lead)

```
Patterns → "find-pii-exposure" → Run (max_depth=8)
  → 7 entities with PII flowing to untagged destinations
    → Governance > Tag Explorer → see propagation rules applied
      → Impact Analysis → 3 downstream consumers missing PII tags
```

**Pages touched**: Patterns → Governance
**Time to insight**: < 2 minutes

### Journey 4: "I'm new — understand the data landscape" (New Team Member)

```
Overview → 1,158 entities, quality 73/100
  → Click "Physical" layer → Explore (filtered)
    → Glossary → browse business terms by category
      → Graph → expand neighborhood around key tables
        → Switch role to "Finance" → Cmd+K "revenue" (reranked results)
```

**Pages touched**: Overview → Explore → Glossary → Graph
**Time to insight**: < 10 minutes for orientation

### Journey 5: "Audit graph quality" (Platform Engineer)

```
Health → quality 73/100, edge density dropped 5 points
  → Orphan count: 47 → Patterns → "find-orphan-entities" → 30 tables
    → "find-low-confidence-paths" (threshold=0.5) → 23 relationships
```

**Pages touched**: Health → Patterns
**Time to insight**: < 5 minutes

### Journey 6: "How does NL2SQL context get built?" (AI/ML Engineer)

```
Context Engine → "Average order value by segment this quarter?"
  → Role: Sales → 7-step pipeline unfolds
    → Switch to Marketing → re-run → different tables recommended
      → Compare side-by-side
```

**Pages touched**: Context Engine
**Time to insight**: < 3 minutes

---

## 5. Feature Requirements

### 5.1 Application Shell

| ID | Requirement | Priority |
|----|------------|----------|
| F1 | Workspace icon rail (48px collapsed, 240px expanded on hover/click) | Must |
| F2 | Three navigation groups: Explore (5), Intelligence (4), Context (1) | Must |
| F3 | Command palette (Cmd+K / Ctrl+K) with entity search, page nav, role switch | Must |
| F4 | Role selector (bottom of rail) persisted to localStorage | Must |
| F5 | Entity Detail Panel (right slide-over, 400px) from any entity click | Must |
| F6 | Dark mode default, light mode toggle | Must |
| F7 | Keyboard shortcuts (Cmd+1 through Cmd+0) for page navigation | Should |

### 5.2 Overview Page (`/`)

| ID | Requirement | Priority |
|----|------------|----------|
| F8 | Hero metrics strip: entity count, relationship count, quality score, edge density, orphans | Must |
| F9 | Layer composition (stacked bar: Physical, Logical, Semantic, Business) | Must |
| F10 | Relationship type distribution (treemap or proportional bar) | Should |
| F11 | Source system breakdown (donut: BigQuery, dbt, Dataplex, Dataform) | Must |
| F12 | Health trend sparkline (quality score over 30 days) | Should |
| F13 | Quick action cards linking to other pages | Should |

### 5.3 Entity Catalog (`/explore`)

| ID | Requirement | Priority |
|----|------------|----------|
| F14 | Unified search bar with fuzzy toggle, entity type filter chips | Must |
| F15 | Faceted filter panel: entity_type, source_system, layer, has_tag | Must |
| F16 | Sortable paginated results table: name, type, source, extracted_at | Must |
| F17 | Role-aware search results (leveraging personalization API) | Must |
| F18 | Advanced search toggle with property + relationship filters | Should |

### 5.4 Graph Explorer (`/graph`)

| ID | Requirement | Priority |
|----|------------|----------|
| F19 | Full-viewport Cytoscape.js canvas with nodes colored by entity type | Must |
| F20 | Edge confidence encoding (thickness, opacity, color) | Must |
| F21 | Layout selector (cose-bilkent, dagre, concentric, breadthfirst) | Must |
| F22 | Filter overlay: entity type toggles, relationship type toggles, confidence slider | Must |
| F23 | Right-click expand neighborhood | Must |
| F24 | Node click → Entity Detail Panel; edge click → confidence detail | Must |

### 5.5 Lineage (`/lineage`)

| ID | Requirement | Priority |
|----|------------|----------|
| F25 | Entity picker (search type-ahead) for root entity | Must |
| F26 | Direction toggle: Upstream / Downstream / Both | Must |
| F27 | Depth slider (1-10) and confidence threshold slider | Must |
| F28 | Dagre layout (left→right flow) aligned by depth | Must |
| F29 | Table view toggle as alternative to graph | Should |
| F30 | Implicit lineage section | Should |

### 5.6 Glossary (`/glossary`)

| ID | Requirement | Priority |
|----|------------|----------|
| F31 | Tree navigation: Glossary → Category → Term | Must |
| F32 | Term detail: definition, SQL expression, synonyms, related terms | Must |
| F33 | Data asset links clickable to Entity Detail Panel | Must |

### 5.7 Paths & Similarity (`/paths`)

Four tabs: **Path Finder**, **Join Paths**, **Similarity**, **Duplicates**.

| ID | Requirement | Priority | Status |
|----|------------|----------|--------|
| F34 | Path Finder: two entity pickers, algorithm selector (shortest/all/optimal), max hops slider (1-10) | Must | ✅ |
| F34a | Layer filter: Physical/Logical/Semantic/Business/Metadata toggle chips constraining `entity_types`. Physical includes only joinable entities (table, view, column) — containers like dataset/schema excluded to prevent spurious paths via shared containment. | Must | ✅ |
| F34b | Relationship type group filter: Lineage/Structural/Referential/Semantic/Resolution/Quality/Metadata checkbox groups | Must | ✅ |
| F34c | Collapsible filter panel (default collapsed, all filters enabled). Shared between Path Finder and Join Paths tabs. | Must | ✅ |
| F35 | Multi-factor score breakdown (5 components: hop 30%, quality 25%, freshness 20%, usage 15%, test 10%) | Must | ✅ |
| F36 | Multi-table join recommendation | Should | ✅ |
| F36a | Join Paths tab (see detailed spec below) | Should | ✅ |
| F37 | Similarity: entity picker → find similar with score breakdown. Modes: by-entity (composite/embedding algorithm) and by-text (semantic search). Embedding strategies: hybrid/semantic/structural. Min-score slider. | Must | ✅ |
| F38 | Side-by-side entity comparison (click a similar entity → compare panel) | Should | ✅ |
| F39 | Duplicate detection with threshold slider. Optional entity scope (scan all or scope to one entity). | Must | ✅ |

#### F36a: Join Paths — Detailed Specification

**Purpose:** Given 2–10 entities, find optimal join paths connecting them all. Answers "how do I JOIN these tables in a query?"

**UI Controls:**
- **Entity Picker** — search-as-you-type, adds entity as a removable chip/tag. Deduplicates. Max 10.
- **Optimization Goal** — radio selector:
  - `shortest` — minimize total hop count (default)
  - `quality` — maximize data quality scores along paths
  - `performance` — balanced optimization across all factors
- **Max Hops** — slider 1–10 (default 5), applied per table pair
- **Find Join Paths** button — disabled until ≥ 2 tables selected
- **Path Filters** — shared filter panel (same as Path Finder): layer chips + relationship type groups

**Backend Algorithm** (`POST /api/v1/paths/recommend`):

1. **Pairwise path discovery** — For each unique table pair, find up to 5 paths via `find_all_paths()`. Each path is scored using the 5-component scoring model (F35). Paths respect `entity_types` and `relationship_types` filters.

2. **Cross-system resolution** — Each table ID is expanded to include its SAME_AS siblings and same-name peers. E.g., `dbt_model:dim_customers` also searches from `bigquery:project.analytics.dim_customers` and any linked catalog entries. This is handled by `_cross_system_preamble()` in the Cypher queries.

3. **Minimum Spanning Tree** — Prim's greedy algorithm builds a join tree:
   - Start from one table, greedily connect the next-best remaining table
   - "Best" = highest composite path score from any already-connected table
   - Repeat until all tables connected (or report unreachable tables)
   - One recommendation generated per possible starting table (up to `max_recommendations`, default 5)
   - Recommendations sorted by composite score (descending)

4. **Scoring** — Each recommendation's `composite_score` = average of its join step scores. Each join step score comes from the underlying path's 5-component scoring.

**Response structure:**
```
RecommendPathsResponse {
  tables: string[]              — input table IDs
  optimization_goal: string     — shortest | quality | performance
  recommendations: [{
    recommendation_id: string
    join_sequence: [{           — ordered steps to connect all tables
      from_table: string        — source entity canonical ID
      to_table: string          — target entity canonical ID
      via_path: string[]        — entity names along the path
      nodes: PathNode[]         — full node objects (for visualization)
      relationships: PathRelationship[]
      join_type: string         — currently always "INNER"
      score: float              — 0.0–1.0, this step's quality
    }]
    total_hops: int             — sum of hops across all steps
    composite_score: float      — average score across steps
    notes: string[]             — e.g. "X→Y is a direct relationship"
  }]
  warnings: string[]            — e.g. "No paths found connecting all specified tables"
  took_ms: int
}
```

**Results display** (`JoinPathResults` component):
- Count + execution time header
- Amber warning banner if any warnings
- Per recommendation: header (#N), score badge, total hops, then each join step rendered via `PathVisualizer` (same component as Path Finder), followed by explanatory notes

**Edge cases:**
- Unreachable tables → warning message, partial recommendations omitted
- Same entity added twice → deduplicated in UI (EntityPicker prevents duplicates)
- No paths between any pair → "No join path recommendations found" empty state
- Cross-system IDs → resolved transparently via SAME_AS expansion

### 5.8 Governance (`/governance`)

| ID | Requirement | Priority |
|----|------------|----------|
| F40 | Tag category browser with entity counts | Must |
| F41 | Entity tag detail: detected vs propagated, confidence, propagation path | Must |
| F42 | Tag propagation visualization via lineage | Should |
| F43 | Impact analysis: entity picker, depth slider, visual impact tree | Must |
| F44 | PII-tagged entities highlighted with warning colors | Must |
| F45 | Affected entities list with type, name, depth, path_confidence, tags | Must |

### 5.9 Patterns (`/patterns`)

| ID | Requirement | Priority |
|----|------------|----------|
| F46 | Template gallery: 6 cards organized by category | Must |
| F47 | Dynamic parameter form based on selected template | Must |
| F48 | Results table with action buttons | Must |

### 5.10 Health (`/health`)

| ID | Requirement | Priority |
|----|------------|----------|
| F49 | Quality score radial gauge (0-100, green/yellow/red) | Must |
| F50 | 5-component score breakdown with weights | Must |
| F51 | 30-day trend chart (multi-series) | Must |
| F52 | Layer health matrix | Should |
| F53 | Feedback statistics | Should |

### 5.11 Context Engine (`/context`)

| ID | Requirement | Priority |
|----|------------|----------|
| F54 | NL question input + role selector | Must |
| F55 | 7-step vertical pipeline/stepper with results at each stage | Must |
| F56 | Mini graph showing traversed nodes at each step | Should |
| F57 | JSON output viewer with token estimate | Must |
| F58 | Role comparison: same question, different roles, side-by-side | Should |

### 5.11 MCP Playground Page (`/mcp`)

*Added 2026-02-20. Not in original Phase 22 scope.*

| ID | Requirement | Priority |
|----|------------|----------|
| F59 | Server catalog listing available MCP tool servers with descriptions | Must |
| F60 | Tool playground with live executor for testing MCP tools against the Graph API | Must |
| F61 | Prompt gallery showing example prompts for each tool | Should |
| F62 | Resource browser for inspecting MCP resources and their schemas | Should |
| F63 | Setup guide with configuration instructions | Must |

**Components:** `McpPlayground.tsx`, `ServerCatalog.tsx`, `ToolPlayground.tsx`, `PromptGallery.tsx`, `ResourceBrowser.tsx`, `SetupGuide.tsx`
**Data source:** Static catalog in `ui/src/lib/mcp-catalog.ts` (no backend API needed)

---

## 6. Non-Functional Requirements

| ID | Requirement | Target |
|----|------------|--------|
| N1 | Page load time | < 2 seconds on initial render |
| N2 | Search latency | < 300ms (leveraging fast API sub-150ms) |
| N3 | Graph rendering | Smooth at 200 nodes; degrades gracefully above |
| N4 | Dark mode | Default; light mode toggle available |
| N5 | Minimum viewport | 1280px (desktop-first) |
| N6 | Keyboard navigation | Tab, Esc, Cmd+K, Cmd+1-0 |
| N7 | Browser support | Chrome 90+, Firefox 90+, Edge 90+ |
| N8 | Bundle size | < 500KB gzipped (excluding Cytoscape) |
| N9 | API dependency | Graph API running on port 8000; graceful degradation if unavailable |

---

## 7. Design System

### 7.1 Color Palette

**Layer Colors** (used for entity type badges, graph nodes, chart segments):
| Layer | Color | Hex | Tailwind |
|-------|-------|-----|----------|
| Physical | Blue | `#3B82F6` | blue-500 |
| Logical | Emerald | `#10B981` | emerald-500 |
| Semantic | Amber | `#F59E0B` | amber-500 |
| Business | Purple | `#8B5CF6` | purple-500 |
| Metadata | Slate | `#64748B` | slate-500 |

**Tag Colors** (used for tag badges):
| Tag Category | Color | Hex |
|-------------|-------|-----|
| PII / PII_ANONYMIZED | Red | `#EF4444` |
| FINANCIAL / FINANCIAL_SUMMARY | Amber | `#F59E0B` |
| COMPLIANCE | Purple | `#8B5CF6` |
| SENSITIVITY | Orange | `#F97316` |
| STATISTICAL | Sky | `#0EA5E9` |
| DOMAIN | Slate | `#94A3B8` |

**Source System Colors**:
| Source | Color | Hex |
|--------|-------|-----|
| BigQuery | Google Blue | `#4285F4` |
| dbt | dbt Orange | `#FF694B` |
| Dataform | Google Green | `#34A853` |
| Dataplex | Google Yellow | `#FBBC04` |

**Confidence Gradient**:
- 0.0 → Red (`#EF4444`)
- 0.5 → Yellow (`#EAB308`)
- 1.0 → Green (`#22C55E`)

### 7.2 Typography

| Element | Font | Size | Weight |
|---------|------|------|--------|
| Page title | Inter | 24px | 600 |
| Section header | Inter | 18px | 600 |
| Body text | Inter | 14px | 400 |
| Code/IDs | JetBrains Mono | 13px | 400 |
| Badge text | Inter | 12px | 500 |
| Metric value | Inter | 32px | 700 |

### 7.3 Dark Mode (Default)

| Element | Color |
|---------|-------|
| Background | `#0F172A` (slate-900) |
| Surface | `#1E293B` (slate-800) |
| Card | `#334155` (slate-700) |
| Border | `#475569` (slate-600) |
| Text primary | `#F1F5F9` (slate-100) |
| Text secondary | `#94A3B8` (slate-400) |
| Text muted | `#64748B` (slate-500) |

### 7.4 Navigation Pattern

**Workspace Rail** (Linear/Figma-style):
- 48px collapsed (icons only), 240px expanded on hover/click
- Spatial grouping encodes elementary → advanced:
  - **Explore**: Overview, Explore, Graph, Lineage, Glossary
  - **Intelligence**: Paths, Governance, Patterns, Health
  - **Context**: Context Engine
- Role selector pinned to bottom
- Active page indicator: left accent bar + highlight background

### 7.5 Shared Components

| Component | Purpose | Used By |
|-----------|---------|---------|
| EntityDetailPanel | Right slide-over (400px) for entity inspection | All pages |
| ConfidenceIndicator | Badge/bar showing 0.0-1.0 with gradient color | All pages |
| TagBadge | Colored pill for tag categories | Governance, Entity Detail |
| LayerBadge | Colored badge for architecture layers | All pages |
| SearchBar | Debounced search with fuzzy toggle | Explore, CommandPalette |
| DataTable | Sortable, paginated table | Explore, Governance, Patterns |
| GraphCanvas | Cytoscape.js wrapper (critical shared) | Graph, Lineage, Governance, Context |

---

## 8. Technology Stack

| Technology | Purpose | Rationale |
|-----------|---------|-----------|
| React 18 | UI framework | Largest ecosystem for data-heavy UIs |
| Vite | Build tool | Fast dev server, HMR, optimized builds |
| TypeScript | Type safety | Generated interfaces from Pydantic models |
| Tailwind CSS | Styling | Utility-first, dark mode support, matches existing stack |
| Cytoscape.js | Graph visualization | Already used in API export format; mature library |
| Recharts | Charts | Lightweight, React-native, SVG-based |
| React Router | Routing | Standard SPA routing |
| Axios | HTTP client | Interceptors, base URL config, request cancellation |
| Vitest | Unit/component tests | Vite-native, fast |
| React Testing Library | Component tests | Lightweight, accessible testing |
| MSW | API mocking | Mock Service Worker for test isolation |

---

## 9. Dependency Chain

```
Phase 18 (Security) ──→ Production Deployment
                         │
Gap 4 Fix (0 edges) ──→ 22.2 (Graph + Lineage)
                         │
22.1 (Shell + Explore) ──┘
       │
       └──→ 22.2 (Graph + Lineage)
                  │
                  └──→ 22.3 (Intelligence)
                              │
                              └──→ 22.4 (Governance + Health)
                                            │
                                            └──→ 22.5 (Context Engine)
```

### Sub-Phase Summary

| Sub-Phase | Focus | Pages | Effort |
|-----------|-------|-------|--------|
| 22.1 | Core Shell + Explore | Overview, Entity Catalog | 45-55h |
| 22.2 | Graph + Lineage | Graph Explorer, Lineage, Glossary | 50-60h |
| 22.3 | Intelligence | Paths & Similarity | 35-45h |
| 22.4 | Governance + Ops | Governance, Patterns, Health | 40-50h |
| 22.5 | Context Engine | Context Assembly Visualizer | 30-40h |
| **Total** | | **10 pages** | **200-250h** |

---

## 10. Success Metrics

| Metric | Target | How to Measure |
|--------|--------|----------------|
| All 6 user journeys completable | 100% | Manual walkthrough |
| Page load time | < 2s | Chrome DevTools Lighthouse |
| Search latency | < 300ms | Network tab measurement |
| Graph renders smoothly | 200 nodes | Manual test with export data |
| Entity Detail accessible from all pages | 10/10 pages | Click-through test |
| All API endpoints consumed | 40+ endpoints | Code audit |
| Component test coverage | > 80% | Vitest coverage report |
| Dark mode consistent | All pages | Visual audit |
| Keyboard navigation functional | Cmd+K, Cmd+1-0, Tab, Esc | Manual test |

---

## 11. Out of Scope

- Authentication / authorization (local tool, trusted environment)
- Mobile responsive design (desktop-only for data professionals)
- Data editing / write operations (read-only exploration UI)
- Custom graph query language (use existing API endpoints)
- Real-time WebSocket updates (polling on page load sufficient)
- Internationalization (English only)
- Offline support (requires live API)

---

## 12. Risks and Mitigations

| Risk | Impact | Likelihood | Mitigation |
|------|--------|------------|------------|
| CORS between Vite and FastAPI | Blocks all API calls | Medium | Vite proxy config; FastAPI CORS middleware already exists |
| Cytoscape.js perf at 200+ nodes | Slow rendering | Medium | WebGL renderer; limit initial load; virtual viewport |
| API response model drift | Runtime errors | Low | Generate TS types from Pydantic; version alignment |
| Gap 4 (0 edges) unfixed | Graph Explorer useless | High | Fix Gap 4 first (~4h); handle gracefully in UI |
| Sparse graph data (191 rels) | UI looks empty | Medium | Run daily_intelligence.sh; show enrichment hints |
| Large bundle from Cytoscape | Slow initial load | Low | Dynamic import; code split graph pages |

---

*Created: 2026-02-07*
*Phase: 22 Planning*
