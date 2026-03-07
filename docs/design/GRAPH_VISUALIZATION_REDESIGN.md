# Graph Visualization Redesign Strategy

## Status: DESIGN PHASE
**Date:** 2026-03-05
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

A lightweight HTML overlay (not a Cytoscape label) positioned near the cursor:

```
 ┌──────────────────────────────────┐
 │  Physical                        │  ← layer badge, colored dot
 │  stg_billing_invoices            │  ← label (may be full or truncated)
 │  dbt:stg_billing_invoices        │  ← canonical ID (monospace, muted)
 │  12 connections                  │  ← degree count
 └──────────────────────────────────┘
```

### Implementation

- React `useState` for tooltip position + data
- Positioned absolutely within the GraphCanvas wrapper div
- `pointer-events: none` to avoid interfering with graph interaction
- Shows on `cy.on('mouseover', 'node')`, hides on `mouseout` and `viewport` (zoom/pan)
- Uses CSS variables for theme-aware styling (regular HTML, not Cytoscape)

### Data available in tooltip

| Field | Source | Always available |
|-------|--------|-----------------|
| Label | `node.data('label')` | Yes |
| Entity type | `node.data('entity_type')` | Yes |
| Layer | Computed via `entityTypeToLayer()` | Yes |
| Canonical ID | `node.id()` | Yes |
| Degree | `node.degree()` | Yes (computed by Cytoscape) |
| Source system | `node.data('source_system')` | Sometimes |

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
