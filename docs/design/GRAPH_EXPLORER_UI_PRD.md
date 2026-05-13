# Graph Explorer UI — Product Requirements Document

**Version**: 1.1
**Date**: 2026-02-07
**Updated**: 2026-03-24 — Added Context Pipeline Debugger / Package Builder (F76–F85), dual-mode visualization (F64–F75)
**Status:** Implemented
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
| Data Engineer | Impact analysis, lineage, join discovery, join frequency analysis | Graph (Full + Join Paths modes), Lineage, Paths |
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

### Journey 7: "Which tables are commonly joined together?" (Data Engineer)

```
Graph page → toggle to "Join Paths" mode
  → Canvas shows only tables with join connections
    → Thick bold edges between dim_customers ↔ fct_orders (480 queries)
      → Faint ghostly edges between dim_products ↔ stg_inventory (3 queries)
        → Hover fct_orders edge: "JOINED_ON, 480 queries, INNER 83% / LEFT 17%"
          → Click dim_customers → neighborhood focus → see all its join partners
            → Right-click fct_revenue → "Find Paths From Here"
              → Click dim_regions → path highlighted: fct_revenue → dim_customers → dim_regions (2 hops, score 0.87)
```

**Pages touched**: Graph (Join Paths mode only)
**Time to insight**: < 1 minute (join structure visible at a glance)

### Journey 8: "How are these two tables connected?" (Data Analyst)

```
Graph page (Full Graph mode) → Cmd+K: "dim_customers"
  → Graph centers on dim_customers, neighborhood focused
    → Right-click dim_customers → "Find Paths From Here"
      → Source node gets pulsing ring indicator
        → Click fct_revenue_daily (target node)
          → Path highlighted on canvas with marching-ant animation:
            dim_customers → DEFINES ← glossary:customer → RELATED_TO → glossary:revenue → DEFINES → fct_revenue_daily
          → Path overlay: "4 hops, Score: 0.78, Algorithm: shortest"
          → [Next ▶] → Alternative path: dim_customers → SAME_AS → dbt:dim_customers → DEPENDS_ON → ...
          → [Open in Paths ↗] → navigates to Paths page for full analysis
```

**Pages touched**: Graph (Full Graph mode)
**Time to insight**: < 30 seconds (path found without leaving graph)

### Journey 9: "Plan a query joining 3 tables I see on the graph" (Data Engineer)

```
Graph page → toggle to "Join Paths" mode
  → Scan the frequency-weighted edges → identify high-frequency cluster
    → Right-click fct_orders → "Find Paths From Here"
      → Click dim_customers → path highlighted (1 hop, JOINED_ON via customer_id, frequency 480)
        → Clear path → Right-click dim_customers → "Find Paths From Here"
          → Click dim_regions → path highlighted (2 hops via dim_addresses, JOINED_ON via region_id)
            → Path overlay: "2 hops, Score: 0.87"
              → [Open in Paths ↗] → switch to Paths page > Join Paths tab
                → Pre-filled with fct_orders + dim_customers + dim_regions
```

**Pages touched**: Graph (Join Paths mode) → Paths
**Time to insight**: < 2 minutes

### Journey 10: "Why is my context package so huge?" (AI/ML Engineer)

```
Context page → type "What is our total revenue by region?" → Generate
  → Switch to "Package Builder" tab
    → Step through stages manually with Next button
      → Concepts (2 nodes), Terms (4 nodes), Semantic Discovery (3 more — "Territory" looks noisy)
        → Physical Layer step: TOKEN BAR JUMPS from 3K to 31K
          → Stage detail: dim_regions=47 columns, fct_orders=62 columns
            → "That's 109 columns for a 2-concept question. Columns are the bloat."
              → Step to Joins: 5 join paths, 3 are between irrelevant tables
                → Insight: reduce max_tables, tighten column relevance
```

**Pages touched**: Context (Package Builder tab)
**Time to insight**: < 2 minutes (bloat source identified visually)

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

#### 5.4a Graph Visualization Modes (v1.1 — 2026-03-23)

Two-mode visualization system with on-graph pathfinding. See `docs/design/GRAPH_VISUALIZATION_REDESIGN.md` sections 13–19 for full visual specification.

| ID | Requirement | Priority | Status |
|----|------------|----------|--------|
| F64 | **Mode toggle**: Segmented control in controls bar with two modes — "Full Graph" (default, current behavior) and "Join Paths" (physical-layer focus with frequency-driven edge opacity) | Must | |
| F65 | **Join Paths data source**: New `GET /export/cytoscape/joins` backend endpoint returning only table/view nodes with `JOINED_ON` + `QUERIED_TOGETHER` edges, including `frequency`, `join_types`, `confidence`, `first_seen`, `last_seen`, `co_occurrence_count` properties | Must | |
| F66 | **Frequency-driven edge opacity**: In Join Paths mode, edge opacity scales logarithmically with join frequency (0.08 for unused → 0.85 for max frequency; formula: `0.08 + (log(freq+1) / log(maxFreq+1)) * 0.77`). Log scale handles skewed distributions where a few joins dominate. Width still encodes confidence. All edges use physical-layer steel blue color. `QUERIED_TOGETHER` edges rendered dashed to distinguish from `JOINED_ON` (solid). | Must | |
| F67 | **Join-aware node sizing**: In Join Paths mode, node ring size scales by total join frequency (sum of connected edge frequencies) instead of degree count | Should | |
| F68 | **Join edge hover tooltip**: HTML overlay showing frequency count, join type breakdown (e.g., "INNER 83%, LEFT 17%"), confidence, and last seen date | Must | |
| F69 | **Mode-aware legend**: Legend adapts content based on active mode — Full Graph shows current layer/connection legend; Join Paths shows frequency scale, join connection types, table-only node encoding | Must | |
| F70 | **On-graph pathfinding**: Two-node selection via "Find Path" button or right-click → "Find Paths From/To Here". Path highlighted on canvas with distinct color (warm sand `#C4A46C`) and increased width (3px). Available in both modes. | Must | |
| F71 | **Path results overlay**: Bottom-center overlay showing hop count, composite score, path breadcrumb with relationship types. Multi-path navigation (Prev/Next). "Open in Paths" link for full analysis. In Join Paths mode, shows frequency data inline. | Must | |
| F72 | **Mode-specific pathfinding**: In Full Graph mode, pathfinding uses general algorithm (all relationship types, standard exclusions). In Join Paths mode, restricted to `JOINED_ON` + `QUERIED_TOGETHER` relationships only, returning physical join routes. | Must | |
| F73 | **Frequency filter**: In Join Paths mode, minimum frequency slider in filter panel to hide low-frequency join noise | Should | |
| F74 | **Mode URL persistence**: Active mode stored in URL search params (`?mode=joins`) for shareable/bookmarkable state | Should | |
| F75 | **Paths page URL pre-fill**: Paths page accepts URL params (`?from=X&to=Y&tab=join-paths&tables=A,B,C`) to pre-fill entity pickers and auto-select tab. Used by "Open in Paths" link from on-graph pathfinding. | Must | |

#### F70: On-Graph Pathfinding — Detailed Specification

**Purpose:** Find and visualize paths between two entities directly on the graph canvas without navigating to the Paths page. Keeps the user in spatial context.

**Selection interaction:**
1. Enter path mode: Click "Find Path" button in controls bar, press `P`, or right-click → "Find Paths From Here"
2. Select source: Click a node → pulsing ring animation (2s cycle), "[Source]" subtitle
3. Select target: Click a second node → pathfinding triggers automatically
4. View results: Path highlighted with marching-ant animation + score overlay at bottom
5. Clear: Click background, press Escape, or click "Clear Path"

**Visual encoding of found path:**
- Source/target nodes: solid ring, 100% border opacity, 3.5px width, layer color, overlay glow
- Waypoint nodes (intermediate): enhanced ring, 90% border, 2.5px width
- Path edges: distinct warm sand color (`#C4A46C`), 3px width, 0.85 opacity, z-index 999 (no animation — static highlight is sufficient and avoids Cytoscape animation complexity)
- All non-path elements dimmed to 3% opacity

**API integration:**
- Full Graph mode: `GET /paths?from={source}&to={target}&algorithm=shortest&max_hops=5&max_paths=5`
- Join Paths mode: `GET /paths?from={source}&to={target}&algorithm=shortest&max_hops=5&max_paths=5&relationship_types=JOINED_ON,QUERIED_TOGETHER&entity_types=table,view`

**Path results overlay (bottom-center anchored):**
```
 ┌──────────────────────────────────────────────────────┐
 │  Path: dim_customers → fct_orders          ✕ Clear  │
 │  ──────────────────────────────────────────────────  │
 │  3 hops  •  Score: 0.91  •  Algorithm: shortest     │
 │                                                      │
 │  ○ dim_customers → JOINED_ON → ○ fct_orders         │
 │    (via customer_id, 480 queries)                    │
 │                                                      │
 │  [◀ Prev]  Path 1 of 3  [Next ▶]  [Open in Paths ↗]│
 └──────────────────────────────────────────────────────┘
```

**Edge cases:**
- No path found → overlay shows "No path found between X and Y within 5 hops"
- Same node selected twice → ignored (no self-path)
- Source node not in target mode's entity set → gracefully disabled in right-click menu
- Path edge not currently visible on canvas (collapsed/filtered) → auto-expand to include path nodes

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

#### F36a-pipeline: Query History → JOINED_ON → Context Package Pipeline

**Data flow:** Real BigQuery query history feeds column-level join paths into context packages.

```
BigQuery INFORMATION_SCHEMA.JOBS (real query history)
  ↓ QueryLogReader (auto-detects permission tier: ADVANCED/STANDARD/BASIC)
  ↓ StatsAggregator + QueryParser (sqlglot SQL parsing)
  ↓ Column-level JOIN extraction with alias resolution
  ↓ BigQueryUsageExtractor.extract() yields batches
  ↓ storage.save_extraction_result() → Neo4j
  ↓
JOINED_ON relationships: column → column
  (frequency, join_types, confidence, first_seen, last_seen, discovery_source)
  ↓
Context Assembly _discover_observed_joins() [Tier 0]
  table → HAS_COLUMN → column → JOINED_ON → column ← HAS_COLUMN ← table
  ↓
JoinPath in context_package with source="query_history"
```

**Extraction trigger:** `daily_intelligence.sh` Step 2 runs `knowledge-extract ingest-usage` which invokes `BigQueryUsageExtractor` with full SQL parsing (`parse_query_text=True`, `create_join_path_relationships=True`).

**JOINED_ON properties:**
| Property | Type | Description |
|----------|------|-------------|
| `frequency` | int | Total queries using this join |
| `join_types` | JSON string | e.g. `{"INNER": 400, "LEFT": 80}` |
| `confidence` | float | Score based on frequency relative to table query counts |
| `first_seen` | ISO datetime | First query using this join |
| `last_seen` | ISO datetime | Most recent query using this join |
| `discovery_source` | string | Always `"query_history"` |

**Context consumption:** Tier 0 in `_discover_join_paths()` (traversal.py) queries JOINED_ON relationships before falling back to heuristic column-name matching. Join paths with `source: "query_history"` are ranked highest.

**Learning loop:** As analysts run queries with JOINs, new JOINED_ON relationships are created or existing ones strengthened (frequency incremented), which improves future context package recommendations.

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

| ID | Requirement | Priority | Status |
|----|------------|----------|--------|
| F54 | NL question input + role selector | Must | ✅ |
| F55 | 7-step vertical pipeline/stepper with results at each stage | Must | ✅ |
| F56 | Mini graph showing traversed nodes at each step | Should | Superseded by F76 |
| F57 | JSON output viewer with token estimate | Must | ✅ |
| F58 | Role comparison: same question, different roles, side-by-side | Should | ✅ |

#### 5.11a Context Pipeline Debugger (v1.2 — 2026-03-27)

*Replaces the existing "Graph" tab on the Context page with a stage-by-stage interactive graph debugger. Purpose: visually verify what the context pipeline selects from the full knowledge graph and WHY, to diagnose package bloat (too many tables, irrelevant columns, noisy join paths).*

**Design Principle: "Watch the pipeline search the graph."** The full knowledge graph (200 nodes, 550+ edges) is displayed with all entities dimmed. As the user steps through pipeline stages, the entities that become relevant to the context package light up with a glowing highlight. The user sees what was SELECTED from the full topology — and more importantly, what was NOT selected. A right-side detail panel lists every highlighted entity with WHY it became relevant (discovery source, confidence, relevance reason). This is a diagnostic tool, not an editor.

**Tabs change**: The current 4 tabs (`Pipeline`, `Graph`, `Output`, `Compare`) become (`Pipeline`, `Package Builder`, `Output`, `Compare`). The `Graph` tab is replaced by `Package Builder` — the pipeline debugger graph. The static `ContextGraph` component is retired.

| ID | Requirement | Priority |
|----|------------|----------|
| F76 | **Package Builder tab**: Full-viewport GraphCanvas showing the FULL knowledge graph (fetched from `/export/cytoscape`), all entities dimmed. As the user steps through pipeline stages, entities matching context package results light up with a glowing highlight. Shows the full topology — user sees what was selected AND what was not. Replaces the static "Graph" tab. | Must |
| F77 | **Stage stepper**: Horizontal stepper bar above the graph showing all pipeline stages. User clicks Next/Prev to advance. Current stage highlighted. Completed stages show checkmarks. Each stage has a name, icon, and entity count badge. | Must |
| F78 | **Stage-by-stage highlighting on full graph**: When stepping to a new stage, entities matching that stage's results light up from their dimmed state with a glowing border (layer-colored). Previously-highlighted entities remain lit at reduced glow (settled state). Non-matching entities stay dimmed but visible for spatial context. | Must |
| F79 | **Cumulative token budget bar**: Horizontal stacked bar at the bottom showing cumulative token contribution per stage. Each stage is a colored segment. Bar grows left-to-right as stages are stepped. Shows total token estimate and per-stage contribution on hover. | Must |
| F80 | **Right detail panel (always visible)**: Permanent right-side panel listing ALL entities highlighted so far, grouped by stage. Each entity shows: name, entity type, confidence score, discovery source badge (keyword/embedding/hybrid), relevance reason, column count (for tables), and token contribution. Panel scrolls independently. Current stage's entities shown at top with accent color header. | Must |
| F81 | **Traversal layer sub-steps**: Graph Traversal (Stage 3 in the original pipeline) is exploded into 4 sub-steps: Business Layer, Semantic Layer, Logical Layer, Physical Layer. Each sub-step adds its own entity types. Total stepper has ~12 steps. | Must |
| F82 | **Node glow states**: Three visual states for nodes on the graph: (1) **Active glow** — just added by current stage, bright pulsing ring in layer color; (2) **Settled** — added by a previous stage, steady ring at 60% opacity; (3) **Not yet added** — not visible on canvas (graph starts empty). | Must |
| F83 | **Edge appearance**: Edges appear when both endpoints exist on the graph. Join paths appear at the Join Path Discovery stage. Semantic mappings (concept → table) appear when both concept and table are on the graph. Edge glow matches the stage that caused it to appear. | Must |
| F84 | **Stage-colored accumulation**: Each stage has a distinct accent color. Nodes/edges added by that stage carry the accent as a subtle border tint or badge, so the user can visually scan "which stage added this entity?" even after multiple stages. | Should |
| F85 | **Running stats counters**: Below the stepper, show running totals that update per step: Tables: N, Columns: N, Concepts: N, Joins: N, Metrics: N, Tokens: ~NK. Numbers animate on change. | Must |

#### Pipeline Stages for the Stepper (F81)

The original 8-step pipeline is reorganized into ~12 user-facing steps for maximum debuggability:

| Step | Stage Name | What Appears on Graph | Token Contribution |
|------|-----------|----------------------|-------------------|
| 1 | **Concept Extraction** | Business concept nodes (diamond shapes, semantic layer color). One node per extracted concept from the question. | Low (~200 tokens for concept list) |
| 2 | **Term Resolution** | Glossary term nodes linked to concepts via RESOLVES_TO edges. Terms carry definitions, SQL expressions. Unmatched concepts stay orphaned. | Medium (~500 tokens for term definitions) |
| 3 | **Semantic Discovery** | Additional glossary terms and tables found via embedding similarity (not graph traversal). These nodes appear with purple `embedding` discovery border. | Variable — this is where embedding search adds surprise entities |
| 4 | **Metric Resolution** | Metric definition nodes linked to concepts. Hexagon shapes (business layer). SQL snippets visible on hover. | Medium (~300 tokens for metric definitions + SQL) |
| 5 | **Business Layer** | Glossary categories, business terms connected to extracted concepts. Expands the concept → term graph. | Low |
| 6 | **Semantic Layer** | Semantic models, dimensions, measures, exposures connected to resolved terms. | Medium |
| 7 | **Logical Layer** | dbt models, Dataform tables. Rounded-rectangle shapes (logical layer). Connected via MATERIALIZES, DEPENDS_ON. | Medium |
| 8 | **Physical Layer** | BigQuery tables and columns. Ellipse shapes (physical layer). This is typically the **largest token contribution** — tables bring all their columns. | **High** (~60-70% of total tokens) |
| 9 | **Join Path Discovery** | Join path edges between tables. Dashed lines showing how tables connect. Each join path adds conditions and fanout estimates. | Medium (~500 tokens per join path) |
| 10 | **Example Matching** | Example query nodes (if visualized) or a badge on relevant tables showing matched examples. | Low-Medium |
| 11 | **Role Personalization** | No new nodes — but relevance scores change. Tables may be re-ranked. The token bar may shift as low-relevance tables get deprioritized. | Varies by role |
| 12 | **Package Assembly** | Final state. All elements settled. Token bar shows full breakdown. Total token estimate displayed prominently. | N/A (aggregation) |

#### F76: Package Builder — Detailed Specification

**Graph behavior per step:**

When the user clicks **Next**:
1. New entities for the current stage are computed from the `ContextPackage` response (parsed client-side from the existing response — no new API needed)
2. New Cytoscape elements are added to the graph (`cy.add(elements)`)
3. New elements get the `stage-active` class → bright glowing ring (layer color, 80% opacity, 3px border)
4. Previously active elements transition from `stage-active` to `stage-settled` → steady ring (40% opacity, 2px border)
5. Layout re-runs incrementally (nodes settle into position, new nodes find space)
6. Token budget bar gains a new colored segment
7. Stats counters update with animation

When the user clicks **Prev**:
1. Elements added by the current stage are removed from the graph (`cy.remove(elements)`)
2. The previous stage's elements transition back to `stage-active`
3. Token budget bar segment is removed
4. Stats counters decrement

**No backend changes required.** The existing `POST /deep/context/generate` response contains all the data needed. The frontend reconstructs per-stage contributions by parsing the `ContextPackage`:
- Stage 1 (Concepts): `context_package.business_concepts`
- Stage 2 (Terms): `context_package.semantic_mappings[].glossary_term`
- Stage 3 (Embeddings): `context_package.metadata.embedding_discovery.raw_matches`
- Stage 4 (Metrics): `context_package.metric_definitions`
- Stages 5-8 (Layers): `context_package.recommended_tables` filtered by entity type + `context_package.semantic_mappings[].model_references` and `column_references`
- Stage 9 (Joins): `context_package.join_paths`
- Stage 10 (Examples): `context_package.example_queries`
- Stage 11 (Personalization): Re-ranked tables (compare `relevance_score` changes)
- Stage 12 (Assembly): Final token estimate from `token_estimate`

**Token estimation per stage:** Approximate token counts by summing character lengths / 4 for each stage's contributed elements. The total should roughly match the API's `token_estimate`.

**Cumulative token bar design:**
```
┌──────────────────────────────────────────────────────────────────────┐
│ ██ Concepts  ███ Terms  ██ Embed  ████████████████████ Physical  ██ │
│ 200          500        400       28,000                         │
│                                                     Total: ~45K    │
└──────────────────────────────────────────────────────────────────────┘
```
- Each segment is colored by stage accent color
- Hover a segment → tooltip shows stage name + token count + percentage
- The Physical Layer segment will typically dominate (60-70%), making the bloat immediately visible

**Stage stepper design:**
```
○ Concepts → ○ Terms → ● Semantic → ○ Metrics → ○ Business → ○ Semantic → ○ Logical → ○ Physical → ○ Joins → ○ Examples → ○ Role → ○ Assembly
                        ▲ current
[◀ Prev]                                                                                              [Next ▶]
```
- Completed stages: filled circle with checkmark
- Current stage: pulsing filled circle with accent color
- Future stages: hollow circle
- Click any completed stage to jump back to it

#### CUJ: "Why is the context package 45K tokens for a simple revenue question?"

```
Context page → type "What is our total revenue by region?"
  → Pipeline runs → Switch to "Package Builder" tab
    → Step 1 (Concepts): 2 nodes appear — "revenue", "region"
      → Token bar: 200 tokens (tiny segment)
    → Step 2 (Terms): Glossary matches glow — "Revenue" (exact), "Region" (synonym)
      → 4 nodes now, 2 RESOLVES_TO edges
      → Token bar: +500 tokens
    → Step 3 (Semantic Discovery): 3 more glossary terms via embedding — "Sales", "Geographic Area", "Territory"
      → Purple-bordered nodes appear. "Hmm, Territory? That seems noisy."
      → Token bar: +400 tokens
    → Step 8 (Physical Layer): 8 tables appear with columns
      → Token bar JUMPS from 3K to 31K — "That's where the bloat is!"
      → Stage detail panel: dim_regions has 47 columns. fct_orders has 62 columns.
      → "Most of these columns are irrelevant — address_line_2, fax_number..."
    → Step 9 (Joins): 5 join paths materialize between tables
      → Token bar: +2.5K tokens. "3 of these join paths are between tables I don't need."
    → Insight: "I need to reduce max_tables from 10 to 4, and the column selection is pulling everything."
```

**Pages touched**: Context (Package Builder tab only)
**Time to insight**: < 2 minutes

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
| Join Paths mode shows frequency-weighted edges | Top 3 joins visually identifiable at a glance | Visual audit |
| On-graph pathfinding completes | Path highlighted in < 1s in both modes | Manual test |
| Mode toggle preserves context | Physical nodes stay positioned on switch | Visual audit |
| All 10 user journeys completable | 100% | Manual walkthrough |
| Package Builder identifies bloat stage | Physical Layer stage token jump visible | Visual audit |
| Stage stepper walks through all 12 steps | Forward/backward navigation works | Manual test |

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
