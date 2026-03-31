# Graph Visualization Redesign Strategy

## Status: DESIGN PHASE
**Date:** 2026-03-05
**Updated:** 2026-03-23 — Added dual-mode visualization (Full Graph / Join Paths) and on-graph pathfinding
**Scope:** `ui/src/components/graph/GraphCanvas.tsx`, `GraphLegend.tsx`, `GraphControls.tsx`, `GraphFilterOverlay.tsx`, `lib/colors.ts`
**Consumers:** Graph page, Lineage page, Governance page, ContextGraph, InlineGraph (5 consumers share GraphCanvas)

---

## 1. Problem Analysis

### What's wrong today

Screenshot evidence (`test-graph-page.png`, `test-graph-zoomed.png`) reveals:

| Problem | Details |
|---------|---------|
| **Oversized opaque blobs** | Nodes are 30-60px solid-filled shapes. At default zoom with 200 nodes, the canvas is a wall of blue-green circles. |
| **Near-zero information density** | You cannot distinguish a `column` from a `dbt_model` without opening the filter panel. Labels at 10px are unreadable at graph-level zoom. |
| **Homogeneous visual mass** | Despite 5 layer types with different shapes, the large solid fills dominate. Shapes (diamond, hexagon, octagon) are barely distinguishable at node sizes where they overlap. |
| **Rainbow edge noise** | Edges colored by confidence (red to yellow to green) create chaotic visual noise. The information (confidence) is encoded but unreadable as a gradient soup. |
| **No visual hierarchy** | Hub nodes (tables with 20+ connections) look almost identical to leaf nodes (individual columns). No sense of importance or centrality. |
| **Filter panel occludes graph** | The `GraphFilterOverlay` covers ~30% of the viewport when expanded, sitting directly on top of graph content. |
| **No hover information** | Hovering a node provides zero feedback. You must click to learn anything. Edge relationship types are invisible until hover (and even then, rotated tiny text). |
| **Click provides no spatial context** | Clicking a node opens the detail panel but doesn't visually highlight *what* that node is connected to. The graph structure around the selection is lost. |

### Root causes

1. **Cytoscape defaults left in place** — The current styling is functional but not designed. Solid fills, large sizes, and no interaction polish.
2. **Information encoded in the wrong channels** — Color carries confidence on edges (noisy) instead of structure. Size carries degree on nodes (too wide a range). Shape carries layer (not visible at the sizes used).
3. **No progressive disclosure** — All information at all zoom levels, or no information at all.

---

## 2. Design Direction: "Quiet Structure"

### Aesthetic principle

The redesign follows a **"quiet structure"** philosophy:

- **Recede the chrome, reveal the topology.** The graph's value is in its *connections* — which nodes are hubs, which clusters form, how layers interrelate. The visualization should make this structure immediately legible.
- **Information on demand, not all at once.** Default view is clean and structural. Hovering adds local detail. Clicking focuses a neighborhood. The legend explains the encoding.
- **Neutral palette, not neon.** Muted, desaturated tones that don't fight for attention. Color is used sparingly and consistently: ring color = layer, that's it.

### Color palette (neutral, muted)

```
Layer       Color       Hex        Character
---------   ---------   -------    --------------------
Physical    Steel blue  #6E8FA5    Tables, columns, datasets
Logical     Sage        #6FA585    dbt models, sources
Semantic    Warm sand   #C4A46C    Glossary terms
Business    Lavender    #8F7EB8    Metrics, dimensions
Metadata    Cool gray   #7E8A9A    Tags, aspects, other

Edges       Slate       #4B5563    Structural relationships
SAME_AS     Muted amber #B8976A    Identity links
```

These are ~40% less saturated than the current palette while remaining clearly distinguishable across all five layers on both dark and light backgrounds.

---

## 3. Node Redesign: "Rings, not blobs"

### Current → Proposed

| Property | Current | Proposed | Rationale |
|----------|---------|----------|-----------|
| **Size** | 30-60px (by degree) | 16-28px (by degree) | Smaller nodes reveal topology. Less overlap. |
| **Fill** | Solid layer color, 100% opacity | Layer color, 12% opacity | Transparent centers let the structure show through. |
| **Border** | None (3px on selected only) | 2.5px colored ring, 85% opacity | The ring IS the node. Color encodes layer clearly without solid mass. |
| **Shape** | By layer (ellipse, rect, diamond, hex, oct) | Same shapes, but visible now | At smaller sizes with ring-style, shapes are more distinguishable. |
| **Label font** | 10px, #94A3B8, no outline | 9px, theme-aware, with text-outline halo | Dark outline on light text (dark mode) or light outline on dark text (light mode). |
| **Label position** | Below, 6px margin | Below, 4px margin | Tighter coupling to node. |
| **Label truncation** | 20 chars, ellipsis | 18 chars, ellipsis, 70px max-width | Slightly shorter for denser layouts. |

### Visual encoding summary

```
Ring color  →  Data layer (physical/logical/semantic/business/metadata)
Ring shape  →  Entity category (table=circle, model=rounded-rect, term=diamond, metric=hex)
Ring size   →  Connection count (degree centrality) — 16px base, +12px proportional
Opacity     →  Constant (no per-node confidence on nodes — that's an edge property)
```

### Theme-aware label rendering

Since Cytoscape styles are static (no CSS variables), detect theme at render time:

```typescript
const isDark = document.documentElement.classList.contains('dark');
const labelColor = isDark ? '#CBD5E1' : '#334155';
const labelOutlineColor = isDark ? '#0F172A' : '#F8FAFC';
```

---

## 4. Edge Redesign: "Quiet connections"

### Current → Proposed

| Property | Current | Proposed | Rationale |
|----------|---------|----------|-----------|
| **Color** | Confidence gradient (red→yellow→green) | Uniform `#4B5563` (slate) | Removes rainbow noise. Structure > per-edge confidence. |
| **Width** | 1-4px (by confidence) | 0.75-2px (by confidence) | Thinner edges. Confidence still encoded but subtly. |
| **Opacity** | 0.3-1.0 (by confidence) | 0.35 flat (0.7 on neighborhood highlight) | Calm, uniform appearance. |
| **Arrow** | Full-size triangle | 0.6x scale triangle | Less visual clutter. |
| **SAME_AS style** | Dashed amber, diamond arrow | Dashed muted amber, diamond arrow, 0.5 opacity | Kept distinct but less aggressive. |
| **Hover label** | 9px rotated text | Same, but only on hover class (unchanged) | Works fine as-is. |

### Why not color-code edges by type?

With 40+ relationship types, color-coding edges would create a different kind of noise. The approach instead:
- **Line style** differentiates structural (solid) from identity (dashed SAME_AS)
- **Hover** reveals the specific relationship type
- **EdgeDetail panel** (on click) shows full metadata including confidence

---

## 5. Interaction: Neighborhood Focus

### The "click to focus" pattern

This is the highest-impact interaction change. When you click a node:

1. **All elements dim** to ~8% opacity (class `dimmed`)
2. **Clicked node highlights** at full opacity with a subtle glow overlay (class `highlighted`)
3. **1-hop neighbors and connecting edges** restore to full opacity (class `neighborhood`)
4. **SAME_AS siblings** get amber treatment (class `sibling`, existing behavior preserved)
5. **Clicking empty canvas** resets all dimming

This pattern is used by Neo4j Browser, Gephi, and most professional graph tools. It answers the key question: *"What is this node connected to?"* — instantly, visually.

### Cytoscape class-based styling

```
node                          →  ring style, 12% fill, 85% border
node.dimmed                   →  3% fill, 8% border, 8% text — nearly invisible
node.highlighted              →  25% fill, 100% border, glow overlay — focal point
node.neighborhood             →  18% fill, 90% border, full text — context
node.sibling                  →  amber border treatment (existing)

edge                          →  slate, 35% opacity
edge.dimmed                   →  3% opacity — nearly invisible
edge.neighborhood             →  70% opacity, slightly thicker — visible context
edge.sibling-edge             →  amber, full opacity (existing)
```

### Smooth transitions

All opacity/border properties use Cytoscape transitions for polish:

```
transition-property: background-opacity, border-opacity, opacity, text-opacity, line-opacity, width
transition-duration: 200ms
```

This creates a smooth fade when clicking nodes instead of an abrupt state change.

---

## 6. Hover Tooltip

### Design

A lightweight HTML overlay (not a Cytoscape label) positioned near the cursor.
The tooltip is designed to show the **full FQN** (fully qualified name) of every entity,
regardless of length. Long canonical IDs are formatted for readability.

#### FQN formatting rules (issue #33)

1. **Parse canonical ID** into segments: `source_system:project.dataset.table` → structured display
2. **Source system on its own line** as a styled badge (e.g., `BIGQUERY`, `DBT`, `DATAPLEX`)
3. **Full entity path** displayed below the label in monospace, word-wrapped (not truncated)
4. **Increased max-width** from 360px → 440px to accommodate long FQNs
5. **Font adjustments**: canonical ID at 11px (up from 10px), `overflow-wrap: break-word` instead of `break-all`

```
 ┌────────────────────────────────────────┐
 │  ● Physical      BIGQUERY   table     │  ← layer dot + source system badge + entity type
 │                                        │
 │  stg_billing_invoices                  │  ← display label (12px, semibold)
 │                                        │
 │  project.dataset.stg_billing_invoices  │  ← full FQN path (11px mono, wrapped)
 │  12 connections                        │  ← degree count
 └────────────────────────────────────────┘
```

When the canonical ID contains a source prefix (e.g., `bigquery:project.dataset.table`),
the prefix is extracted and shown as the source system badge in the header row. The
remaining path is displayed in the FQN section. If no prefix delimiter is found, the
full canonical ID is shown as-is.

### Implementation

- React `useState` for tooltip position + data
- Positioned absolutely within the GraphCanvas wrapper div
- `pointer-events: none` to avoid interfering with graph interaction
- Shows on `cy.on('mouseover', 'node')`, hides on `mouseout` and `viewport` (zoom/pan)
- Uses CSS variables for theme-aware styling (regular HTML, not Cytoscape)
- **FQN parsing**: `formatCanonicalId(id, sourceSystem)` helper splits on first `:` delimiter, returns `{ system, path }`
- **Source system badge**: Always shown in header row — derived from `source_system` node data or parsed from canonical ID prefix

### Data available in tooltip

| Field | Source | Always available |
|-------|--------|-----------------|
| Label | `node.data('label')` | Yes |
| Entity type | `node.data('entity_type')` | Yes |
| Layer | Computed via `entityTypeToLayer()` | Yes |
| Canonical ID | `node.id()` | Yes |
| Degree | `node.degree()` | Yes (computed by Cytoscape) |
| Source system | `node.data('source_system')` or parsed from canonical ID prefix | Yes (fallback to prefix) |

---

## 7. Legend Redesign: "Explain the picture"

### Current legend

Small 5-item horizontal strip in bottom-right corner. Shows layer shapes + two edge styles. Easy to miss, minimal information.

### Proposed legend

A comprehensive, collapsible panel that fully explains the visual encoding:

```
 ┌─────────────────────────────────────┐
 │  Graph Legend                    [-] │
 ├─────────────────────────────────────┤
 │                                     │
 │  NODE LAYERS                        │
 │  ○  Physical — tables, columns      │
 │  ▢  Logical  — dbt models, sources  │
 │  ◇  Semantic — glossary terms       │
 │  ⬡  Business — metrics, dimensions  │
 │  ⬡  Metadata — tags, aspects        │
 │                                     │
 │  Ring color matches the layer.      │
 │  Larger ring = more connections.    │
 │                                     │
 │  CONNECTIONS                        │
 │  ──→  Structural relationship       │
 │  --◇  SAME_AS identity link         │
 │                                     │
 │  INTERACTIONS                       │
 │  Click node to focus neighborhood   │
 │  Hover for entity details           │
 │  Right-click to expand              │
 │  Click background to reset          │
 └─────────────────────────────────────┘
```

### Key design choices

- **Ring-style shape icons** — SVG shapes with transparent center + colored stroke, matching actual graph rendering
- **Collapsible** — Starts collapsed (single line "Legend") to save space; click to expand
- **Bottom-right positioning** — Convention for map/graph legends
- **Backdrop blur** — Semi-transparent with blur for depth
- **Four sections** — Layers, Connections, Sizing note, Interactions

---

## 8. Layout Tuning

### Force-directed (cose-bilkent) adjustments

| Parameter | Current | Proposed | Effect |
|-----------|---------|----------|--------|
| `nodeRepulsion` | 8000 | 10000 | More spacing between clusters |
| `idealEdgeLength` | 100 | 130 | Longer edges = more readable structure |
| `padding` | (default) | 50 | Canvas margin |
| `animate` | false | false | Keep instant for responsiveness |

Smaller nodes + more spacing = dramatically more readable graph at the same node count.

---

## 9. Files to Modify

| File | Change | Scope |
|------|--------|-------|
| `ui/src/lib/colors.ts` | New neutral palette, `GRAPH_EDGE_COLOR`, `GRAPH_SAME_AS_COLOR`, `LAYER_LABELS`, `LAYER_DESCRIPTIONS` | Already done |
| `ui/src/components/graph/GraphCanvas.tsx` | Complete rewrite: ring nodes, muted edges, neighborhood highlight, hover tooltip, smooth transitions | Major |
| `ui/src/components/graph/GraphLegend.tsx` | Complete rewrite: comprehensive, collapsible, ring-style icons, four sections | Major |
| `ui/src/components/graph/GraphControls.tsx` | No changes needed | None |
| `ui/src/components/graph/GraphFilterOverlay.tsx` | Import `LAYER_LABELS` from colors (replace local constant). Colors update automatically. | Minor |

### Props interface: NO CHANGES

The `GraphCanvasProps` interface remains identical. All 5 consumers (Graph, Lineage, Governance, ContextGraph, InlineGraph) continue to work without modification.

---

## 10. What This Does NOT Change

- **Filter panel UX** — The overlay positioning is a separate concern. Could be improved later by moving filters into the controls bar or a side drawer.
- **Edge detail panel** — `EdgeDetail.tsx` is fine as-is.
- **Graph page logic** — `Graph.tsx` data fetching, expand, URL param handling all stay the same.
- **API responses** — No backend changes.
- **Other pages using GraphCanvas** — Lineage (dagre layout), Governance (impact graph), ContextGraph (context assembly), InlineGraph (chat) all inherit the visual improvements automatically.

---

## 11. Risk Assessment

| Risk | Likelihood | Mitigation |
|------|-----------|------------|
| Nodes too small at high node counts | Low | 16px minimum is still comfortable. Zoom in for detail. |
| Labels unreadable on light mode | Medium | Theme detection at render time sets appropriate colors. |
| Transition performance with 200+ nodes | Low | CSS transitions are GPU-accelerated. 200ms is short. Only opacity properties. |
| Tooltip flicker on fast mouse movement | Medium | Debounce not needed — `mouseout` clears immediately. `viewport` event also clears. |
| Breaking existing Cytoscape class usage | Low | Audit shows only `selected`, `sibling`, `sibling-edge`, `hover`, `filtered` are used. New classes (`dimmed`, `highlighted`, `neighborhood`) don't conflict. |

---

## 12. Success Criteria

After implementation, the graph should:

1. **Be immediately legible** — You can see cluster structure, hub nodes, and layer distribution at a glance without interacting
2. **Show information progressively** — Default view is structural; hover adds detail; click focuses neighborhood
3. **Feel professional** — Comparable to Neo4j Browser, Gephi, or Kumu in visual quality
4. **Explain itself** — The legend tells a new user everything they need to understand the encoding
5. **Work across all 5 consumers** — No props changes, no consumer modifications

---

## 13. Dual-Mode Visualization: Full Graph & Join Paths

### 13.1 Overview

The Graph page gains a **mode toggle** that switches between two distinct visualization styles, each answering a different question:

| Mode | Question Answered | Visual Character |
|------|-------------------|------------------|
| **Full Graph** (default) | "What does the knowledge graph look like?" | All entity types, all relationship types, current ring-node styling |
| **Join Paths** | "How are my tables physically connected for querying?" | Physical-layer focus, edge opacity driven by join frequency, query-centric view |

Both modes share the same GraphCanvas component. The mode controls which data is loaded, how edges are styled, and what pathfinding algorithm is used.

### 13.2 Mode Toggle UI

A segmented control in the `GraphControls` bar, next to the layout selector:

```
┌──────────────────────────────────────────────────────────────────────┐
│  Layout [Force-Directed ▾]    [Full Graph | Join Paths]    🔍 + − ⬜ │
└──────────────────────────────────────────────────────────────────────┘
```

**Design:**
- Two-button segmented control using the project's existing surface/border tokens
- Active segment: `bg-[var(--bg-card)]` with `text-[var(--text-primary)]`, subtle inset shadow
- Inactive segment: `text-[var(--text-muted)]`, hover shows `text-[var(--text-secondary)]`
- Smooth 150ms transition on segment change
- Keyboard accessible: Tab to focus, arrow keys to switch

### 13.3 Full Graph Mode (Default — Current Behavior)

This is the existing visualization, unchanged:

- All entity types rendered (physical, logical, semantic, business, metadata)
- All relationship types rendered (structural, identity, usage)
- Edge width encodes confidence (0.75–2px)
- Edge opacity uniform at 35% (65% on neighborhood highlight)
- Ring-node styling per the redesign spec (sections 3–6)
- Filter overlay, legend, and all existing interactions remain

### 13.4 Join Paths Mode

#### Data Source

Instead of `getCytoscapeExport()` (which returns the full graph), Join Paths mode calls a **new backend endpoint** `GET /export/cytoscape/joins` that returns only the join-relevant subgraph:

- **Nodes:** Only `table` and `view` entities (physical layer, excluding `column` — columns are intermediate join nodes, not user-facing tables; excluding `dataset` — containers that would create spurious containment-based visual grouping)
- **Edges:** Only `JOINED_ON` and `QUERIED_TOGETHER` relationships, aggregated to table-level
  - Each edge carries `frequency`, `join_types` (JSON), `confidence`, `first_seen`, `last_seen`
  - `QUERIED_TOGETHER` edges carry `co_occurrence_count`, `join_count`

#### Edge Styling: Frequency-Driven Opacity

The defining visual characteristic of Join Paths mode is that **edge opacity encodes join frequency** — heavily-used joins are bold and prominent, rarely-used joins are ghostly:

```
Opacity scale (logarithmic — handles skewed frequency distributions):
  frequency = 0    →  0.08 (barely visible)
  frequency = max  →  0.85 (near-full)

Formula: opacity = 0.08 + (log(freq + 1) / log(maxFreq + 1)) * 0.77
```

**Why logarithmic?** Query frequency distributions are heavily skewed — a few joins are used 1000x while most are used <10x. A linear scale would make the vast majority of edges near-invisible. Log compression ensures low-frequency joins remain readable while high-frequency joins still stand out.

**Additional edge properties in Join Paths mode:**

| Property | Encoding | Value |
|----------|----------|-------|
| **Opacity** | Join frequency (logarithmic scale) | 0.08–0.85 |
| **Width** | Confidence (same as Full mode) | 0.75–2px |
| **Color** | Uniform steel blue `#6E8FA5` (physical layer color) | Constant |
| **Dash pattern** | `QUERIED_TOGETHER` = dashed (6,4); `JOINED_ON` = solid | By type |
| **Arrow** | Triangle, 0.6x scale | Same as full mode |

**Why physical layer color for edges?** In Join Paths mode, everything is physical-layer. Using the layer color consistently reinforces the visual encoding and distinguishes this mode from Full Graph (where edges are neutral slate).

#### Node Styling in Join Paths Mode

- Same ring-node style as Full Graph mode
- All nodes are physical layer (steel blue `#6E8FA5`, ellipse shape)
- Size scaled by total join frequency (sum of all connected edge frequencies) instead of degree
- This means heavily-joined tables appear larger — answering "which tables are join hubs?"

#### Hover Tooltip in Join Paths Mode

Extended tooltip with join-specific data:

```
 ┌──────────────────────────────────────────┐
 │  Physical                                │
 │  dim_customers                           │
 │  bigquery:project.analytics.dim_customers│
 │  8 join connections                      │
 │  Most joined with: fct_orders (480×)     │
 │  Total join frequency: 1,240             │
 └──────────────────────────────────────────┘
```

#### Edge Hover Tooltip in Join Paths Mode

When hovering an edge in Join Paths mode, the tooltip shows richer data than the relationship type label:

```
 ┌───────────────────────────────────────┐
 │  JOINED_ON                           │
 │  Frequency: 480 queries              │
 │  Join types: INNER 83%, LEFT 17%     │
 │  Confidence: 0.92                    │
 │  Last seen: 2026-03-20              │
 └───────────────────────────────────────┘
```

This is rendered as an HTML overlay (same pattern as the node hover tooltip), not a Cytoscape label.

#### Neighborhood Highlight in Join Paths Mode

Same click-to-focus behavior as Full Graph mode:
- Click a table → dim everything → highlight 1-hop join neighbors
- Neighborhood edges are boosted to uniform 65% opacity (same as Full mode) for readability, overriding the frequency-based opacity. The frequency signal is still available via hover tooltip and edge width.
- Dimmed elements go to 3% opacity (same as full mode)
- Rationale: preserving frequency-driven opacity during focus would leave low-frequency neighbors nearly invisible, defeating the purpose of neighborhood exploration.

#### Filter Panel in Join Paths Mode

The existing `GraphFilterOverlay` adapts:
- **Entity type toggles**: Only physical-layer types shown (table, view, dataset)
- **Relationship type toggles**: Only `JOINED_ON` and `QUERIED_TOGETHER`
- **Confidence slider**: Unchanged
- **New: Frequency slider** — Minimum join frequency threshold (0 to max). Useful for hiding low-frequency noise.

#### Legend in Join Paths Mode

The legend adapts to show Join Paths-specific encoding:

```
 ┌─────────────────────────────────────────┐
 │  Graph Legend (Join Paths Mode)     [-] │
 ├─────────────────────────────────────────┤
 │                                         │
 │  TABLES                                 │
 │  ○  Table / View                        │
 │  Ring size = total join frequency        │
 │                                         │
 │  JOIN CONNECTIONS                       │
 │  ──→  JOINED_ON (column-level join)     │
 │  --→  QUERIED_TOGETHER (co-occurrence)  │
 │                                         │
 │  FREQUENCY                              │
 │  ━━━  High frequency (bold)             │
 │  ───  Medium frequency                  │
 │  ···  Low frequency (faint)             │
 │                                         │
 │  INTERACTIONS                           │
 │  Click table to focus join neighbors    │
 │  Hover edge for join statistics         │
 │  Right-click → find paths from here     │
 └─────────────────────────────────────────┘
```

### 13.5 Mode Transition

When switching modes:

1. **Both datasets cached**: On first visit to Graph page, Full Graph data is fetched. On first switch to Join Paths mode, join data is fetched. Both are cached in component state — subsequent toggles are instant (no re-fetch). The join data is a subset of what the paths/relationships system already knows; the dedicated endpoint just shapes it for visualization with frequency properties included.
2. **Full → Join Paths**: Fade out (200ms opacity transition), swap to cached join dataset, fade in (200ms)
3. **Join Paths → Full**: Fade out (200ms), swap to cached full dataset, fade in (200ms)
4. **URL state**: Mode is stored in URL search params (`?mode=joins`) so it's shareable and bookmarkable
5. **Filter state**: Persists within a mode, resets on mode switch (different entity/relationship universes)
6. **Focused node**: If a focused node exists in both modes (physical-layer entity), focus is preserved. Otherwise, focus is cleared.
7. **Cache invalidation**: Cache is cleared when the user triggers an explicit "Expand Neighborhood" action (which fetches fresh data from the API). No automatic polling or TTL.

---

## 14. On-Graph Pathfinding

### 14.1 Overview

Users can select two nodes on the graph canvas and find paths between them **directly on the graph**. The path is highlighted in place with animated edges, keeping the user in spatial context rather than switching to the Paths page.

This feature is available in **both modes** but uses different pathfinding strategies:

| Mode | Pathfinding Behavior |
|------|---------------------|
| **Full Graph** | General pathfinder (`GET /paths`) — traverses all relationship types (with standard exclusions: CONTAINS, HAS_COLUMN, etc.) |
| **Join Paths** | Join-only pathfinder — traverses only `JOINED_ON` and `QUERIED_TOGETHER` relationships, revealing physical join routes between tables |

### 14.2 Two-Node Selection Interaction

#### Selection Flow

1. **Enter path-finding mode**: Click the "Find Path" button in controls bar (or keyboard shortcut `P`), OR right-click a node → "Find paths from here"
2. **Select source**: Click a node → it gets a **pulsing ring** (distinct from neighborhood focus)
3. **Select target**: Click a second node → pathfinding triggers automatically
4. **View results**: Path highlighted on graph + score overlay appears
5. **Clear**: Click background, press Escape, or click "Clear Path" button

#### Visual States During Selection

**Source node selected (waiting for target):**
```
node.path-source     →  pulsing ring animation (2s cycle, 60%→100% border-opacity)
                         layer color ring at 3px width
                         subtle overlay glow (12% layer color)
                         text: "[Source]" subtitle in muted text
All other nodes      →  normal styling (not dimmed — user needs to find target)
```

**Both nodes selected (path computed):**
```
node.path-source     →  solid ring, 100% border, 3.5px width, layer color, overlay glow
node.path-target     →  solid ring, 100% border, 3.5px width, layer color, overlay glow
node.path-waypoint   →  enhanced ring, 90% border, 2.5px width
                         (intermediate nodes on the path)
node.path-dimmed     →  3% fill, 6% border (everything NOT on the path)
edge.path-active     →  thicker line (3px), distinct color (#C4A46C warm sand — stands out
                         against both slate and steel blue), 0.85 opacity, z-index 999
edge.path-dimmed     →  3% opacity (everything NOT on the path)
```

**Design decision:** No animation on path edges. A static highlight with distinct color and increased width is sufficient to trace the path visually, and avoids the complexity of `requestAnimationFrame` loops for Cytoscape `line-dash-offset` (which it doesn't natively support).

### 14.3 Path Results Overlay

When a path is found, a compact overlay appears anchored to the bottom-center of the canvas:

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

**Features:**
- Shows hop count, composite score, algorithm used
- Compact path breadcrumb with relationship types
- In Join Paths mode: shows frequency data inline ("480 queries")
- Multi-path navigation (Prev/Next) when algorithm returns multiple paths
- "Open in Paths" link navigates to `/paths?from=X&to=Y` (or `/paths?tab=join-paths&tables=A,B,C` in Join Paths mode) — Paths page reads URL params to pre-fill entity pickers and auto-select tab (F75)
- Keyboard: left/right arrows to navigate paths, Escape to close

### 14.4 Pathfinding in Join Paths Mode

In Join Paths mode, pathfinding is restricted to join-relevant relationships:

- **Relationship types**: `JOINED_ON`, `QUERIED_TOGETHER` only
- **Entity types**: `table`, `view` only (no columns, no models)
- **Path semantics**: Each path represents a viable chain of JOINs between two tables
- **Edge annotations**: Path edges show frequency and join type data from relationship properties
- **Scoring**: Usage score (frequency-weighted) given higher weight than in Full mode

**API call:** `findPaths({ from, to, relationship_types: ['JOINED_ON', 'QUERIED_TOGETHER'], entity_types: ['table', 'view'] })`

### 14.5 Pathfinding in Full Graph Mode

In Full Graph mode, pathfinding uses the general algorithm:

- **Relationship types**: All (with standard exclusions: CONTAINS, HAS_COLUMN, HAS_ASPECT, system internals)
- **Entity types**: All
- **Path semantics**: Semantic connection between any two entities
- **Edge annotations**: Relationship type and confidence
- **SAME_AS expansion**: Source/target automatically expanded to SAME_AS siblings (handled by backend)

**API call:** `findPaths({ from, to, algorithm: 'shortest', max_hops: 5, max_paths: 5 })`

### 14.6 Right-Click Integration

The existing `GraphContextMenu` gains a new action:

```
┌─────────────────────────────────┐
│  Generate Description           │
│  Open in Wizard                 │
│  Show Generation Context        │
│  ──────────────────────────     │
│  Find Paths From Here      NEW  │
│  Find Paths To Here        NEW  │
│  ──────────────────────────     │
│  Expand Neighborhood            │
│  View Lineage                   │
└─────────────────────────────────┘
```

- **"Find Paths From Here"**: Sets this node as source, enters path-finding mode
- **"Find Paths To Here"**: Sets this node as target. If a source is already selected, triggers pathfinding immediately. If no source, enters selection mode with this as target (user clicks source next).

---

## 15. Backend Changes Required

### 15.1 New Endpoint: `GET /export/cytoscape/joins`

Returns the join-relevant subgraph for Join Paths mode visualization.

**Cypher query:**
```cypher
MATCH (t1:Entity)-[r]->(t2:Entity)
WHERE t1.entity_type IN ['table', 'view']
  AND t2.entity_type IN ['table', 'view']
  AND type(r) CONTAINS 'JOINED_ON' OR type(r) CONTAINS 'QUERIED_TOGETHER'
RETURN t1.id AS source_id, t1.name AS source_name, t1.entity_type AS source_type,
       t1.source_system AS source_system,
       t2.id AS target_id, t2.name AS target_name, t2.entity_type AS target_type,
       t2.source_system AS target_system,
       type(r) AS rel_type,
       coalesce(r.frequency, 0) AS frequency,
       coalesce(r.co_occurrence_count, 0) AS co_occurrence_count,
       coalesce(r.join_count, 0) AS join_count,
       r.join_types AS join_types,
       coalesce(r.confidence, 1.0) AS confidence,
       r.first_seen AS first_seen,
       r.last_seen AS last_seen
```

**Response shape** (extends CytoscapeExport):
```json
{
  "elements": {
    "nodes": [{
      "data": {
        "id": "bigquery:project.analytics.dim_customers",
        "label": "dim_customers",
        "entity_type": "table",
        "source_system": "bigquery",
        "total_join_frequency": 1240
      }
    }],
    "edges": [{
      "data": {
        "source": "bigquery:..dim_customers",
        "target": "bigquery:..fct_orders",
        "relationship_type": "JOINED_ON",
        "confidence": 0.92,
        "frequency": 480,
        "join_types": "{\"INNER\": 400, \"LEFT\": 80}",
        "first_seen": "2025-02-01T...",
        "last_seen": "2026-03-20T...",
        "co_occurrence_count": 500,
        "join_count": 480
      }
    }]
  },
  "metadata": {
    "node_count": 24,
    "edge_count": 38,
    "max_frequency": 480,
    "exported_at": "...",
    "took_ms": 45
  }
}
```

The `max_frequency` field in metadata allows the frontend to normalize opacity without a second pass.

### 15.2 Extended `CytoscapeEdge` Type

Frontend TypeScript type extended:

```typescript
export interface CytoscapeEdge {
  data: {
    source: string;
    target: string;
    relationship_type: string;
    confidence: number;
    // Join Paths mode extensions (optional, only present for join edges)
    frequency?: number;
    join_types?: string;          // JSON string: {"INNER": 400, "LEFT": 80}
    first_seen?: string;          // ISO datetime
    last_seen?: string;           // ISO datetime
    co_occurrence_count?: number;
    join_count?: number;
  };
}
```

### 15.3 No Changes to Existing Endpoints

The general `GET /export/cytoscape` and `GET /paths` endpoints remain unchanged. Join Paths mode uses its own endpoint; pathfinding uses the existing paths API with filtered parameters.

---

## 16. GraphCanvas Props Extension

### 16.1 New `mode` Prop

```typescript
interface GraphCanvasProps {
  elements: cytoscape.ElementDefinition[];
  layout?: 'cose-bilkent' | 'dagre' | 'concentric' | 'breadthfirst' | 'cola';
  mode?: 'full' | 'joins';                    // NEW — visualization mode
  maxFrequency?: number;                       // NEW — for frequency normalization in joins mode
  pathHighlight?: PathHighlight | null;        // NEW — path to highlight on canvas
  onNodeClick?: (nodeId: string) => void;
  onEdgeClick?: (edgeId: string, data: Record<string, unknown>) => void;
  onNodeRightClick?: (nodeId: string, position: { x: number; y: number }) => void;
  onInit?: (cy: cytoscape.Core) => void;
  selectedNodeId?: string;
  filterConfig?: {
    entityTypes?: string[];
    relationshipTypes?: string[];
    minConfidence?: number;
    minFrequency?: number;                     // NEW — frequency threshold for joins mode
  };
  className?: string;
}

interface PathHighlight {
  sourceId: string;
  targetId: string;
  pathNodes: string[];          // ordered node IDs along the path
  pathEdgeKeys: string[];       // edge IDs (source-target-type) to highlight
  score?: number;
  hopCount?: number;
}
```

### 16.2 Conditional Styling

When `mode === 'joins'`, the Cytoscape stylesheet adds/replaces these rules:

```typescript
// Base edge in joins mode — frequency-driven opacity
{
  selector: 'edge',
  style: {
    opacity: (el) => {
      const freq = el.data('frequency') ?? el.data('co_occurrence_count') ?? 0;
      return 0.08 + (Math.log(freq + 1) / Math.log(maxFrequency + 1)) * 0.77;
    },
    'line-color': '#6E8FA5',        // physical layer steel blue
    'target-arrow-color': '#6E8FA5',
    width: (el) => {
      const c = el.data('confidence') ?? 0.5;
      return 0.75 + c * 1.25;
    },
  }
}

// QUERIED_TOGETHER: dashed to distinguish from JOINED_ON
{
  selector: 'edge[relationship_type="QUERIED_TOGETHER"]',
  style: {
    'line-style': 'dashed',
    'line-dash-pattern': [6, 4],
  }
}
```

### 16.3 Backward Compatibility

The `mode` prop defaults to `'full'`. All 5 existing consumers (Graph, Lineage, Governance, ContextGraph, InlineGraph) continue to work unchanged — they don't pass `mode`, so they get the current Full Graph behavior.

---

## 17. Files to Modify (Dual-Mode + Pathfinding)

| File | Change | Scope |
|------|--------|-------|
| `knowledge_extraction/api/routers/export.py` | New `GET /export/cytoscape/joins` endpoint | Backend |
| `ui/src/api/export.ts` | New `getCytoscapeJoinsExport()` function | Frontend API |
| `ui/src/api/types.ts` | Extend `CytoscapeEdge.data` with optional join fields | Types |
| `ui/src/components/graph/GraphCanvas.tsx` | New `mode` prop, conditional edge styling, path highlight classes, edge hover overlay for joins mode | Major |
| `ui/src/components/graph/GraphControls.tsx` | Mode toggle segmented control | Moderate |
| `ui/src/components/graph/GraphLegend.tsx` | Mode-aware legend content | Moderate |
| `ui/src/components/graph/GraphFilterOverlay.tsx` | Mode-aware filter options, frequency slider | Moderate |
| `ui/src/components/graph/GraphContextMenu.tsx` | "Find Paths From/To Here" actions | Minor |
| `ui/src/components/graph/PathResultOverlay.tsx` | **New** — bottom-center path results panel | New file |
| `ui/src/pages/Graph.tsx` | Mode state, conditional data fetching, path selection state machine, path result display | Major |

---

## 18. Risk Assessment (Dual-Mode + Pathfinding)

| Risk | Likelihood | Impact | Mitigation |
|------|-----------|--------|------------|
| No JOINED_ON data in graph (no usage extraction run) | Medium | Join Paths mode shows empty graph | Show empty state: "No join data available. Run `scripts/daily_intelligence.sh` to extract query patterns." |
| Frequency normalization skewed by one very high-frequency join | Low | Most edges near-invisible except one outlier | Resolved: logarithmic scale is the default (`opacity = 0.08 + (log(freq+1) / log(maxFreq+1)) * 0.77`). Log compression ensures low-frequency joins remain readable. |
| Mode switch feels slow (full data reload) | Medium | Jarring UX | Fade transition (200ms out → load → 200ms in). Cache both datasets after first load. |
| Two-node selection conflicts with existing click-to-focus | Medium | User confusion | Path mode uses distinct visual treatment (pulsing ring vs. static focus). Clear mode indicator in controls. Escape always exits path mode. |
| Backend `/export/cytoscape/joins` returns 0 edges if JOINED_ON not created | Medium | Confusing empty graph | Backend returns descriptive `warnings` array. UI shows guidance. |

---

## 19. Success Criteria (Dual-Mode + Pathfinding)

After implementation:

1. **Mode toggle switches instantly** — Perceived transition < 500ms (data cached after first load)
2. **Join frequency is visually scannable** — A user can identify the top 3 most-used joins at a glance without interacting
3. **Edge hover in Join Paths mode is informative** — Shows frequency, join types, confidence, last seen
4. **On-graph pathfinding works in both modes** — Source/target selection is intuitive (2 clicks to find a path)
5. **Path highlight is spatially coherent** — User understands the path without leaving the graph context
6. **Mode switch preserves spatial orientation** — Physical-layer nodes that exist in both modes stay in roughly the same position
7. **No regression in Full Graph mode** — All existing interactions, filters, and styling unchanged
