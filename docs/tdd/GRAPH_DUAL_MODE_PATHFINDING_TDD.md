# Graph Dual-Mode Visualization & On-Graph Pathfinding — Technical Design Document

**Version**: 1.0
**Date**: 2026-03-23
**Status**: Planning
**Priority**: HIGH
**Effort**: ~35–45 hours
**Tech Stack**: React 19.2, TypeScript 5.9, Cytoscape.js 3.33, Vite 7.2, Tailwind CSS 4.1, FastAPI, Neo4j
**Depends on**: Phase 22.1–22.6 ✅, Graph Visualization Redesign ✅, Cross-System Pathfinding ✅
**PRD**: `docs/design/GRAPH_EXPLORER_UI_PRD.md` (v1.1, features F64–F75)
**Visual Spec**: `docs/design/GRAPH_VISUALIZATION_REDESIGN.md` (sections 13–19)

---

## Table of Contents

1. [Context](#1-context)
2. [Backend: Join Graph Export Endpoint](#2-backend-join-graph-export-endpoint)
3. [Frontend Types & API Client](#3-frontend-types--api-client)
4. [GraphCanvas: Mode-Aware Rendering](#4-graphcanvas-mode-aware-rendering)
5. [GraphControls: Mode Toggle](#5-graphcontrols-mode-toggle)
6. [Graph Page: Mode State & Pathfinding](#6-graph-page-mode-state--pathfinding)
7. [PathResultOverlay Component](#7-pathresultoverlay-component)
8. [Mode-Aware Legend & Filters](#8-mode-aware-legend--filters)
9. [Context Menu: Path Actions](#9-context-menu-path-actions)
10. [Paths Page: URL Pre-Fill](#10-paths-page-url-pre-fill)
11. [Testing Strategy](#11-testing-strategy)
12. [Design Decisions from Critical Analysis](#12-design-decisions-from-critical-analysis)
13. [Cross-Cutting Concerns](#13-cross-cutting-concerns)
14. [Implementation Sequence](#14-implementation-sequence)

---

## 1. Context

### 1.1 Problem Statement

The Graph Explorer currently has a single visualization mode that renders all entity types and relationship types with uniform edge styling. Data engineers cannot visually assess which tables are heavily joined together — the join frequency data exists in the graph (`JOINED_ON.frequency`, `QUERIED_TOGETHER.co_occurrence_count`) but is never surfaced in the UI. Additionally, finding paths between two entities requires navigating away to the Paths page, losing spatial context.

### 1.2 What We Are Building

- **Dual-mode visualization**: A toggle between "Full Graph" (current behavior) and "Join Paths" (physical-layer tables with frequency-driven edge opacity)
- **On-graph pathfinding**: Select two nodes on the canvas, find paths between them highlighted in place
- **Mode-specific pathfinding**: Full mode uses general pathfinder; Join Paths mode restricts to join relationships
- **Paths page URL pre-fill**: "Open in Paths" link from graph carries source/target/tables as URL params

### 1.3 Dependency Chain

```
Phase 22 (complete) ───→ Graph Viz Redesign (complete) ───→ This TDD
                                                              │
Cross-System Pathfinding (complete) ──────────────────────────┘
```

### 1.4 Global Design Decisions

| Decision | Detail |
|----------|--------|
| Frequency scale | **Logarithmic**: `0.08 + (log(freq+1) / log(maxFreq+1)) * 0.77`. Handles skewed distributions. |
| Data caching | Both datasets cached in Graph page state after first load. Mode toggle is instant. |
| Path highlight | **Static** — warm sand `#C4A46C`, 3px width, 0.85 opacity. No animation. |
| Neighborhood boost in Join mode | Uniform 65% opacity on focus (overrides frequency). Readability > frequency signal. |
| Entity types in Join mode | `table`, `view` only. No `dataset` (container), no `column` (intermediate). |
| Mode URL persistence | `?mode=joins` search param. Defaults to `full` when absent. |
| GraphCanvas backward compat | New props are all optional with defaults matching current behavior. Zero changes for Lineage/Governance/ContextGraph/InlineGraph consumers. |

### 1.5 API Endpoints Consumed

| Router | Endpoint | Used By |
|--------|----------|---------|
| export | `GET /export/cytoscape` | Full Graph mode (existing) |
| export | `GET /export/cytoscape/joins` | Join Paths mode (**new**) |
| paths | `GET /paths` | On-graph pathfinding (existing) |

---

## 2. Backend: Join Graph Export Endpoint

**Component**: New `GET /export/cytoscape/joins` endpoint in `knowledge_extraction/api/routers/export.py`
**Status**: Planning
**Depends on**: Existing Neo4j data with `JOINED_ON` / `QUERIED_TOGETHER` relationships
**Effort**: 4 hours
**PRD Ref**: F65

### 2.1 Overview

A dedicated endpoint that returns only the join-relevant subgraph: table/view entities connected by `JOINED_ON` and `QUERIED_TOGETHER` relationships, with frequency and join metadata included in edge properties.

### 2.2 Cypher Query

```python
JOIN_GRAPH_QUERY = """
MATCH (t1:Entity)-[r]->(t2:Entity)
WHERE t1.entity_type IN ['table', 'view']
  AND t2.entity_type IN ['table', 'view']
  AND (type(r) CONTAINS 'JOINED_ON' OR type(r) CONTAINS 'QUERIED_TOGETHER')
RETURN t1.id AS source_id, t1.name AS source_name,
       t1.entity_type AS source_type, t1.source_system AS source_system,
       t2.id AS target_id, t2.name AS target_name,
       t2.entity_type AS target_type, t2.source_system AS target_system,
       type(r) AS rel_type,
       coalesce(r.frequency, 0) AS frequency,
       coalesce(r.co_occurrence_count, 0) AS co_occurrence_count,
       coalesce(r.join_count, 0) AS join_count,
       r.join_types AS join_types,
       coalesce(r.confidence, 1.0) AS confidence,
       r.first_seen AS first_seen,
       r.last_seen AS last_seen
"""
```

### 2.3 Endpoint Implementation

```python
@router.get(
    "/cytoscape/joins",
    summary="Export join subgraph as Cytoscape.js JSON",
    description="Returns table/view nodes connected by JOINED_ON and QUERIED_TOGETHER relationships with frequency metadata.",
)
async def export_cytoscape_joins(
    max_nodes: int = Query(default=200, ge=1, le=1000, description="Maximum nodes"),
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
):
```

### 2.4 Response Shape

```python
{
    "elements": {
        "nodes": [{
            "data": {
                "id": str,                    # canonical_id
                "label": str,                 # entity name
                "entity_type": str,           # "table" | "view"
                "source_system": str,
                "total_join_frequency": int,   # sum of connected edge frequencies
            }
        }],
        "edges": [{
            "data": {
                "source": str,
                "target": str,
                "relationship_type": str,      # "JOINED_ON" | "QUERIED_TOGETHER"
                "confidence": float,
                "frequency": int,              # JOINED_ON: query count
                "co_occurrence_count": int,     # QUERIED_TOGETHER: co-query count
                "join_count": int,              # QUERIED_TOGETHER: actual join count
                "join_types": str | None,       # JSON: {"INNER": 400, "LEFT": 80}
                "first_seen": str | None,       # ISO datetime
                "last_seen": str | None,        # ISO datetime
            }
        }],
    },
    "metadata": {
        "node_count": int,
        "edge_count": int,
        "max_frequency": int,       # max(frequency, co_occurrence_count) across all edges
        "exported_at": str,
        "took_ms": int,
    },
}
```

### 2.5 Implementation Details

- Collect unique node IDs from both sides of edges (no separate node query needed — all nodes come from edge endpoints)
- Compute `total_join_frequency` per node: sum of `frequency` + `co_occurrence_count` for all connected edges
- Compute `max_frequency` across all edges for frontend normalization: `max(edge.frequency, edge.co_occurrence_count)` for each edge, then take the global max
- Use `_strip_relationship_prefix()` on `rel_type` (same as existing endpoint)
- Sanitize datetime properties via `_sanitize_properties()` pattern (convert Neo4j DateTime → ISO string)
- If no `JOINED_ON` or `QUERIED_TOGETHER` relationships exist, return empty elements with a `warnings` array: `["No join data available. Run scripts/daily_intelligence.sh to extract query patterns."]`

### 2.6 Success Criteria

- [ ] Endpoint returns valid Cytoscape JSON with frequency metadata
- [ ] `max_frequency` correctly computed
- [ ] `total_join_frequency` per node correctly aggregated
- [ ] Empty graph returns warning message
- [ ] `_strip_relationship_prefix` applied to relationship types
- [ ] DateTime fields serialized as ISO strings

---

## 3. Frontend Types & API Client

**Component**: Type extensions in `ui/src/api/types.ts` and new API function in `ui/src/api/export.ts`
**Status**: Planning
**Depends on**: Section 2 (backend endpoint)
**Effort**: 2 hours
**PRD Ref**: F65

### 3.1 Extended CytoscapeEdge Type

```typescript
// ui/src/api/types.ts — extend existing interface

export interface CytoscapeEdge {
  data: {
    source: string;
    target: string;
    relationship_type: string;
    confidence: number;
    // Join Paths mode extensions (present only on join edges)
    frequency?: number;
    co_occurrence_count?: number;
    join_count?: number;
    join_types?: string;        // JSON string: {"INNER": 400, "LEFT": 80}
    first_seen?: string;        // ISO datetime
    last_seen?: string;         // ISO datetime
  };
}
```

### 3.2 Extended CytoscapeNode Type

```typescript
// ui/src/api/types.ts — extend existing interface

export interface CytoscapeNode {
  data: {
    id: string;
    label: string;
    entity_type: string;
    source_system: string;
    total_join_frequency?: number;  // Join Paths mode: sum of edge frequencies
  };
}
```

### 3.3 Extended CytoscapeExport Metadata

```typescript
// ui/src/api/types.ts — extend existing interface

export interface CytoscapeExport {
  elements: {
    nodes: CytoscapeNode[];
    edges: CytoscapeEdge[];
  };
  metadata: {
    node_count: number;
    edge_count: number;
    exported_at: string;
    took_ms: number;
    max_frequency?: number;    // Join Paths mode: for opacity normalization
    warnings?: string[];       // Join Paths mode: e.g. "No join data available"
  };
}
```

### 3.4 New API Function

```typescript
// ui/src/api/export.ts — add alongside existing getCytoscapeExport

export async function getCytoscapeJoinsExport(params: {
  max_nodes?: number;
} = {}): Promise<CytoscapeExport> {
  const { data } = await client.get('/export/cytoscape/joins', {
    params: { max_nodes: 200, ...params },
  });
  return data;
}
```

### 3.5 Success Criteria

- [ ] `CytoscapeEdge.data` includes all optional join fields
- [ ] `CytoscapeNode.data` includes optional `total_join_frequency`
- [ ] `CytoscapeExport.metadata` includes optional `max_frequency` and `warnings`
- [ ] `getCytoscapeJoinsExport()` calls correct endpoint
- [ ] Existing code using `CytoscapeEdge`/`CytoscapeNode` compiles without changes (all new fields optional)

---

## 4. GraphCanvas: Mode-Aware Rendering

**Component**: `ui/src/components/graph/GraphCanvas.tsx`
**Status**: Planning
**Depends on**: Section 3 (types)
**Effort**: 8 hours
**PRD Ref**: F64, F66, F67, F68

### 4.1 Extended Props Interface

```typescript
interface GraphCanvasProps {
  elements: cytoscape.ElementDefinition[];
  layout?: 'cose-bilkent' | 'dagre' | 'concentric' | 'breadthfirst' | 'cola';
  mode?: 'full' | 'joins';                    // NEW — default 'full'
  maxFrequency?: number;                       // NEW — for frequency normalization
  pathHighlight?: PathHighlight | null;        // NEW — path to render on canvas
  onNodeClick?: (nodeId: string) => void;
  onEdgeClick?: (edgeId: string, data: Record<string, unknown>) => void;
  onNodeRightClick?: (nodeId: string, position: { x: number; y: number }) => void;
  onInit?: (cy: cytoscape.Core) => void;
  selectedNodeId?: string;
  filterConfig?: {
    entityTypes?: string[];
    relationshipTypes?: string[];
    minConfidence?: number;
    minFrequency?: number;                     // NEW — join mode frequency threshold
  };
  className?: string;
}

interface PathHighlight {
  sourceId: string;
  targetId: string;
  pathNodes: string[];        // ordered node IDs on the path
  pathEdgeKeys: string[];     // edge IDs (source-target-type format) to highlight
  pathRelationships?: Array<{ // raw rel data — needed for reverse-direction edge lookup
    source_id: string;        // (pathfinder may return B→A but export stored A→B)
    target_id: string;
    relationship_type: string;
  }>;
  score?: number;
  hopCount?: number;
}
```

### 4.2 Conditional Edge Styling (Join Paths Mode)

When `mode === 'joins'`, override the base edge style with frequency-driven opacity:

```typescript
// Inside the Cytoscape stylesheet array, conditionally included when mode === 'joins'

// Replace base edge rule:
{
  selector: 'edge',
  style: {
    width: (el: cytoscape.EdgeSingular) => {
      const c = (el.data('confidence') as number) ?? 0.5;
      return 0.75 + c * 1.25;
    },
    'line-color': '#6E8FA5',             // physical layer steel blue
    'target-arrow-color': '#6E8FA5',
    opacity: (el: cytoscape.EdgeSingular) => {
      const freq = (el.data('frequency') as number)
        ?? (el.data('co_occurrence_count') as number)
        ?? 0;
      const maxF = maxFrequency || 1;
      return 0.08 + (Math.log(freq + 1) / Math.log(maxF + 1)) * 0.77;
    },
    'target-arrow-shape': 'triangle',
    'arrow-scale': 0.6,
    'curve-style': 'bezier',
    label: '',
    'transition-property': 'opacity, width',
    'transition-duration': '200ms',
  } as cytoscape.Css.Edge,
},

// QUERIED_TOGETHER: dashed to distinguish from JOINED_ON
{
  selector: 'edge[relationship_type="QUERIED_TOGETHER"]',
  style: {
    'line-style': 'dashed',
    'line-dash-pattern': [6, 4],
  } as cytoscape.Css.Edge,
},
```

### 4.3 Conditional Node Sizing (Join Paths Mode)

When `mode === 'joins'`, node size scales by `total_join_frequency` instead of `relationship_count`:

```typescript
// In joins mode, replace the size computation:
const sizeField = mode === 'joins' ? 'total_join_frequency' : 'relationship_count';
const maxSizeVal = Math.max(
  1,
  ...elements
    .filter(el => el.group === 'nodes' || !el.data.source)
    .map(el => (el.data as Record<string, unknown>)[sizeField] as number || 0)
);

// Node style:
width: (el: cytoscape.NodeSingular) => {
  const val = (el.data(sizeField) as number) || 0;
  return 16 + (val / maxSizeVal) * 12;
},
```

### 4.4 Edge Hover Tooltip (Join Paths Mode)

In `mode === 'joins'`, the edge hover shows an HTML tooltip (same pattern as node hover) instead of a Cytoscape label:

```typescript
interface EdgeTooltipData {
  x: number;
  y: number;
  relationshipType: string;
  frequency: number;
  joinTypes: Record<string, number> | null;   // parsed from JSON string
  confidence: number;
  lastSeen: string | null;
}

const [edgeTooltip, setEdgeTooltip] = useState<EdgeTooltipData | null>(null);
```

**Tooltip render (JSX):**
```tsx
{edgeTooltip && (
  <div
    className="absolute z-30 pointer-events-none"
    style={{ left: edgeTooltip.x + 14, top: edgeTooltip.y - 12 }}
  >
    <div className="bg-[var(--bg-surface)] border border-[var(--border)] rounded-lg shadow-xl px-3 py-2.5 min-w-[180px] max-w-[280px] backdrop-blur-sm">
      <div className="text-[11px] font-medium text-[var(--text-primary)] mb-1">
        {edgeTooltip.relationshipType}
      </div>
      <div className="text-[10px] text-[var(--text-secondary)]">
        Frequency: {edgeTooltip.frequency.toLocaleString()} queries
      </div>
      {edgeTooltip.joinTypes && (
        <div className="text-[10px] text-[var(--text-muted)] mt-0.5">
          {Object.entries(edgeTooltip.joinTypes)
            .map(([type, count]) => {
              const pct = Math.round((count / edgeTooltip.frequency) * 100);
              return `${type} ${pct}%`;
            })
            .join(', ')}
        </div>
      )}
      <div className="text-[10px] text-[var(--text-muted)] mt-0.5">
        Confidence: {edgeTooltip.confidence.toFixed(2)}
      </div>
      {edgeTooltip.lastSeen && (
        <div className="text-[10px] text-[var(--text-muted)]">
          Last seen: {new Date(edgeTooltip.lastSeen).toLocaleDateString()}
        </div>
      )}
    </div>
  </div>
)}
```

**Event handler:**
```typescript
// In joins mode, replace edge hover handler:
if (mode === 'joins') {
  cy.on('mouseover', 'edge', (evt) => {
    const edge = evt.target;
    const midpoint = edge.renderedMidpoint();
    const joinTypesRaw = edge.data('join_types') as string | undefined;
    let joinTypes: Record<string, number> | null = null;
    if (joinTypesRaw) {
      try { joinTypes = JSON.parse(joinTypesRaw); } catch { /* ignore */ }
    }
    setEdgeTooltip({
      x: midpoint.x,
      y: midpoint.y,
      relationshipType: edge.data('relationship_type') as string,
      frequency: (edge.data('frequency') as number) ?? (edge.data('co_occurrence_count') as number) ?? 0,
      joinTypes,
      confidence: (edge.data('confidence') as number) ?? 0,
      lastSeen: (edge.data('last_seen') as string) ?? null,
    });
  });
  cy.on('mouseout', 'edge', () => setEdgeTooltip(null));
  cy.on('viewport', () => setEdgeTooltip(null));
}
```

### 4.5 Path Highlight Rendering

When `pathHighlight` prop is set, apply path-specific classes:

```typescript
// New function: applyPathHighlight
const applyPathHighlight = useCallback((cy: cytoscape.Core, path: PathHighlight) => {
  // Clear any existing neighborhood/path highlight
  cy.elements().removeClass('dimmed highlighted neighborhood sibling sibling-edge path-source path-target path-waypoint path-active path-dimmed');

  // Dim everything
  cy.elements().addClass('path-dimmed');

  // Source node
  const source = cy.$id(path.sourceId);
  source.removeClass('path-dimmed').addClass('path-source');

  // Target node
  const target = cy.$id(path.targetId);
  target.removeClass('path-dimmed').addClass('path-target');

  // Waypoint nodes (intermediate)
  for (const nodeId of path.pathNodes) {
    if (nodeId !== path.sourceId && nodeId !== path.targetId) {
      const node = cy.$id(nodeId);
      node.removeClass('path-dimmed').addClass('path-waypoint');
    }
  }

  // Path edges — try both directions since pathfinder may return
  // edges in the opposite direction from how they were stored in the export.
  // Export stores A→B as id "A-B-TYPE", but pathfinder might traverse B→A.
  for (const edgeKey of path.pathEdgeKeys) {
    let edge = cy.$id(edgeKey);
    if (edge.length === 0) {
      // Try reversed direction: "source-target-type" → "target-source-type"
      const parts = edgeKey.split('-');
      if (parts.length >= 3) {
        // Edge keys are "sourceId-targetId-relType" but IDs may contain dashes,
        // so we use the relationship list to get proper source/target/type.
        const rel = path.pathRelationships?.find(r =>
          `${r.source_id}-${r.target_id}-${r.relationship_type}` === edgeKey
        );
        if (rel) {
          const reversedKey = `${rel.target_id}-${rel.source_id}-${rel.relationship_type}`;
          edge = cy.$id(reversedKey);
        }
      }
    }
    edge.removeClass('path-dimmed').addClass('path-active');
  }
}, []);
```

### 4.6 Path Highlight Cytoscape Styles

```typescript
// --- Path source/target: solid ring with glow ---
{
  selector: 'node.path-source, node.path-target',
  style: {
    'border-width': 3.5,
    'border-opacity': 1,
    'background-opacity': 0.25,
    'text-opacity': 1,
    'overlay-color': (el: cytoscape.NodeSingular) => getLayerColor(el),
    'overlay-opacity': 0.12,
    'overlay-padding': 8,
    'z-index': 999,
  } as cytoscape.Css.Node,
},

// --- Path waypoint: enhanced ring ---
{
  selector: 'node.path-waypoint',
  style: {
    'border-opacity': 0.9,
    'border-width': 2.5,
    'background-opacity': 0.18,
    'text-opacity': 1,
    'z-index': 100,
  } as cytoscape.Css.Node,
},

// --- Path active edge: warm sand, thick ---
{
  selector: 'edge.path-active',
  style: {
    'line-color': '#C4A46C',
    'target-arrow-color': '#C4A46C',
    width: 3,
    opacity: 0.85,
    'z-index': 999,
  } as cytoscape.Css.Edge,
},

// --- Path dimmed: nearly invisible, non-interactive ---
{
  selector: 'node.path-dimmed',
  style: {
    'background-opacity': 0.03,
    'border-opacity': 0.06,
    'text-opacity': 0.06,
    'z-index': 0,
    events: 'no',
  } as cytoscape.Css.Node,
},

// --- Path waypoint nodes remain interactive (click to inspect entity) ---
// Note: path-source, path-target, and path-waypoint do NOT set events:'no'
// so they remain clickable. When clicked during 'found' state, the node
// click handler falls through to the default case: openEntity(nodeId).
// This lets users inspect path nodes without clearing the path.
{
  selector: 'edge.path-dimmed',
  style: {
    opacity: 0.03,
    'z-index': 0,
    events: 'no',
  } as cytoscape.Css.Edge,
},

// --- Path source pulsing ring (waiting for target selection) ---
{
  selector: 'node.path-source-pending',
  style: {
    'border-width': 3,
    'border-opacity': 0.8,
    'overlay-color': (el: cytoscape.NodeSingular) => getLayerColor(el),
    'overlay-opacity': 0.1,
    'overlay-padding': 6,
    'z-index': 500,
  } as cytoscape.Css.Node,
},
```

### 4.7 useEffect for Path Highlight

```typescript
// React to pathHighlight prop changes
useEffect(() => {
  const cy = cyRef.current;
  if (!cy) return;

  // Clear path classes
  cy.elements().removeClass('path-source path-target path-waypoint path-active path-dimmed path-source-pending');

  if (pathHighlight) {
    applyPathHighlight(cy, pathHighlight);
  }
}, [pathHighlight, applyPathHighlight]);
```

### 4.8 Frequency Filter Support

Extend `applyFilter` to handle `minFrequency`:

```typescript
// Inside applyFilter, after existing edge filtering:
if (mode === 'joins' && filterConfig?.minFrequency != null && filterConfig.minFrequency > 0) {
  cy.edges().forEach(edge => {
    const freq = (edge.data('frequency') as number)
      ?? (edge.data('co_occurrence_count') as number)
      ?? 0;
    if (freq < filterConfig.minFrequency!) {
      edge.addClass('filtered');
    }
  });
}
```

### 4.9 Suppress Neighborhood Focus During Path Mode

**Problem:** GraphCanvas always calls `highlightNeighborhood` on node tap *before* `onNodeClick` fires. During path selection, this causes a brief neighborhood-focus flash before the path state updates.

**Solution:** Add a `suppressNeighborhoodFocus` prop:

```typescript
// GraphCanvasProps — add:
suppressNeighborhoodFocus?: boolean;  // default false

// In cy.on('tap', 'node') handler:
cy.on('tap', 'node', (evt) => {
  const node = evt.target;
  if (!suppressNeighborhoodFocus) {
    highlightNeighborhood(cy, node.id());
  }
  onNodeClick?.(node.id());
});
```

Graph.tsx passes `suppressNeighborhoodFocus={pathMode !== 'idle'}`.

**Note:** This prop must be included in the `useEffect` dependency array since it affects event handler behavior. However, since it only controls whether `highlightNeighborhood` is called (not Cytoscape initialization), consider using a ref instead of state to avoid full rebuilds:

```typescript
const suppressNeighborhoodRef = useRef(false);
// Update ref when pathMode changes (no re-render):
useEffect(() => { suppressNeighborhoodRef.current = pathMode !== 'idle'; }, [pathMode]);
// In tap handler: if (!suppressNeighborhoodRef.current) { highlightNeighborhood(...); }
```

Using a ref avoids adding the prop to the dependency array entirely.

### 4.10 Backward Compatibility

- `mode` defaults to `'full'` — all existing behavior unchanged
- `maxFrequency` only used when `mode === 'joins'`
- `pathHighlight` defaults to `null` — no path rendering
- `minFrequency` in `filterConfig` only applied when `mode === 'joins'`
- All 5 existing consumers (Graph, Lineage, Governance, ContextGraph, InlineGraph) pass none of the new props → zero changes needed

### 4.10 Success Criteria

- [ ] `mode='full'` renders identically to current behavior (visual regression check)
- [ ] `mode='joins'` renders frequency-driven edge opacity using log scale
- [ ] `QUERIED_TOGETHER` edges are dashed, `JOINED_ON` edges are solid in joins mode
- [ ] Node size scales by `total_join_frequency` in joins mode
- [ ] Edge hover tooltip shows frequency, join types, confidence, last seen in joins mode
- [ ] `pathHighlight` renders source/target/waypoint nodes and path edges with correct classes
- [ ] `path-dimmed` elements are non-interactive (`events: 'no'`)
- [ ] Frequency filter hides edges below threshold
- [ ] Existing consumers work unchanged (no new required props)

---

## 5. GraphControls: Mode Toggle

**Component**: `ui/src/components/graph/GraphControls.tsx`
**Status**: Planning
**Depends on**: None
**Effort**: 2 hours
**PRD Ref**: F64

### 5.1 Extended Props

```typescript
interface GraphControlsProps {
  layout: string;
  onLayoutChange: (layout: string) => void;
  onZoomIn: () => void;
  onZoomOut: () => void;
  onFit: () => void;
  // NEW:
  mode?: 'full' | 'joins';
  onModeChange?: (mode: 'full' | 'joins') => void;
  pathModeActive?: boolean;              // true when pathfinding selection is in progress
  onTogglePathMode?: () => void;         // enter/exit pathfinding selection mode
  onClearPath?: () => void;              // clear current path highlight
  hasPathHighlight?: boolean;            // true when a path is currently displayed
}
```

### 5.2 Mode Toggle Component

```tsx
{onModeChange && (
  <div className="flex items-center rounded-lg border border-[var(--border)] overflow-hidden">
    <button
      onClick={() => onModeChange('full')}
      className={`px-3 py-1.5 text-xs font-medium transition-colors ${
        mode === 'full'
          ? 'bg-[var(--bg-card)] text-[var(--text-primary)] shadow-inner'
          : 'text-[var(--text-muted)] hover:text-[var(--text-secondary)]'
      }`}
    >
      Full Graph
    </button>
    <button
      onClick={() => onModeChange('joins')}
      className={`px-3 py-1.5 text-xs font-medium transition-colors ${
        mode === 'joins'
          ? 'bg-[var(--bg-card)] text-[var(--text-primary)] shadow-inner'
          : 'text-[var(--text-muted)] hover:text-[var(--text-secondary)]'
      }`}
    >
      Join Paths
    </button>
  </div>
)}
```

### 5.3 Path Mode Controls

```tsx
{onTogglePathMode && (
  <>
    <div className="w-px h-5 bg-[var(--border)]" /> {/* separator */}
    <button
      onClick={onTogglePathMode}
      className={`p-1.5 rounded text-[var(--text-secondary)] ${
        pathModeActive ? 'bg-[#C4A46C]/20 text-[#C4A46C]' : 'hover:bg-[var(--bg-card)]'
      }`}
      title={pathModeActive ? 'Exit path mode (Esc)' : 'Find path between two nodes (P)'}
    >
      <Route size={16} />
    </button>
    {hasPathHighlight && (
      <button
        onClick={onClearPath}
        className="p-1.5 rounded hover:bg-[var(--bg-card)] text-[var(--text-muted)]"
        title="Clear path"
      >
        <X size={16} />
      </button>
    )}
  </>
)}
```

Import `Route` and `X` from `lucide-react`.

### 5.4 Success Criteria

- [ ] Mode toggle renders two segments, active segment visually distinct
- [ ] Clicking a segment calls `onModeChange` with correct value
- [ ] Path mode button toggles between active (warm sand accent) and inactive
- [ ] Clear path button only visible when `hasPathHighlight` is true
- [ ] All new props are optional — existing usage unaffected

---

## 6. Graph Page: Mode State & Pathfinding

**Component**: `ui/src/pages/Graph.tsx`
**Status**: Planning
**Depends on**: Sections 2–5
**Effort**: 10 hours
**PRD Ref**: F64, F70, F72, F74

### 6.1 New State

```typescript
// Mode state
const [mode, setMode] = useState<'full' | 'joins'>(() => {
  return searchParams.get('mode') === 'joins' ? 'joins' : 'full';
});

// Cached data per mode
const [fullElements, setFullElements] = useState<cytoscape.ElementDefinition[]>([]);
const [joinsElements, setJoinsElements] = useState<cytoscape.ElementDefinition[] | null>(null); // null = not yet loaded
const [joinsMaxFrequency, setJoinsMaxFrequency] = useState(1);
const [joinsWarnings, setJoinsWarnings] = useState<string[]>([]);

// Pathfinding state machine
const [pathMode, setPathMode] = useState<'idle' | 'selecting-source' | 'selecting-target' | 'found'>('idle');
const [pathSource, setPathSource] = useState<string | null>(null);
const [pathTarget, setPathTarget] = useState<string | null>(null);
const [pathResults, setPathResults] = useState<PathResult[] | null>(null);
const [pathIndex, setPathIndex] = useState(0);
const [pathLoading, setPathLoading] = useState(false);
const [pathHighlight, setPathHighlight] = useState<PathHighlight | null>(null);
```

### 6.2 Mode Switching Logic

```typescript
const handleModeChange = useCallback((newMode: 'full' | 'joins') => {
  setMode(newMode);

  // Update URL param
  setSearchParams(prev => {
    const next = new URLSearchParams(prev);
    if (newMode === 'joins') next.set('mode', 'joins');
    else next.delete('mode');
    return next;
  }, { replace: true });

  // Clear pathfinding state on mode switch
  clearPath();

  // Reset filters (different entity/relationship universes)
  setSelectedEntityTypes([]);
  setSelectedRelationshipTypes([]);
  setMinConfidence(0);

  // Load joins data on first switch
  if (newMode === 'joins' && joinsElements === null) {
    setLoading(true);
    getCytoscapeJoinsExport({ max_nodes: 200 })
      .then(exp => {
        const nodes = exp.elements.nodes.map(n => ({
          group: 'nodes' as const,
          data: { ...n.data, label: truncateLabel(n.data.label) },
        }));
        const edges = exp.elements.edges.map(e => ({
          group: 'edges' as const,
          data: { ...e.data, id: `${e.data.source}-${e.data.target}-${e.data.relationship_type}` },
        }));
        setJoinsElements([...nodes, ...edges]);
        setJoinsMaxFrequency(exp.metadata.max_frequency ?? 1);
        setJoinsWarnings(exp.metadata.warnings ?? []);

        const eTypes = [...new Set(exp.elements.nodes.map(n => n.data.entity_type))].sort();
        const rTypes = [...new Set(exp.elements.edges.map(e => e.data.relationship_type))].sort();
        setEntityTypes(eTypes);
        setRelationshipTypes(rTypes);
      })
      .catch(err => setError(err.message))
      .finally(() => setLoading(false));
  } else if (newMode === 'joins' && joinsElements !== null) {
    // Already cached — update entity/relationship type lists for filters
    // (derived from cached data)
  } else {
    // Switching back to full — restore full entity/relationship types
  }
}, [joinsElements, searchParams, setSearchParams]);
```

### 6.3 Active Elements (Derived)

```typescript
// The active element set depends on mode
const elements = mode === 'full' ? fullElements : (joinsElements ?? []);
```

The initial `useEffect` that fetches `getCytoscapeExport` now stores into `fullElements` (renamed from `elements`).

### 6.4 Pathfinding State Machine

```
idle ──(click "Find Path" or right-click "Find Paths From Here")──→ selecting-source
selecting-source ──(click node)──→ selecting-target
selecting-target ──(click node)──→ found (API call, highlight path)
found ──(click "Clear" / Esc / background click)──→ idle
found ──(click "Next" / "Prev")──→ found (change pathIndex, update highlight)

From any state: Esc → idle
```

### 6.5 Pathfinding Trigger

Use a ref to track the current request and discard stale results (e.g., if the user switches mode while a pathfinding API call is in flight):

```typescript
const pathRequestIdRef = useRef(0);

const triggerPathfinding = useCallback(async (sourceId: string, targetId: string) => {
  const requestId = ++pathRequestIdRef.current;
  setPathLoading(true);
  try {
    const params: Parameters<typeof findPaths>[0] = {
      from: sourceId,
      to: targetId,
      algorithm: 'shortest',
      max_hops: 5,
      max_paths: 5,
    };

    // In joins mode, restrict to join relationships
    if (mode === 'joins') {
      params.relationship_types = ['JOINED_ON', 'QUERIED_TOGETHER'];
      params.entity_types = ['table', 'view'];
    }

    const response = await findPaths(params);

    // Discard if a newer request was made or path was cleared
    if (requestId !== pathRequestIdRef.current) return;

    if (response.paths.length > 0) {
      setPathResults(response.paths);
      setPathIndex(0);
      setPathMode('found');
      applyPathFromResult(response.paths[0]);
    } else {
      setPathResults([]);
      setPathMode('found');
      setPathHighlight(null);
    }
  } catch {
    if (requestId !== pathRequestIdRef.current) return;
    setPathResults([]);
    setPathMode('found');
  } finally {
    if (requestId === pathRequestIdRef.current) {
      setPathLoading(false);
    }
  }
}, [mode]);
```

### 6.6 Path Result → PathHighlight Conversion

```typescript
function applyPathFromResult(path: PathResult) {
  const pathNodes = path.nodes.map(n => n.canonical_id);
  const pathEdgeKeys = path.relationships.map(r =>
    `${r.source_id}-${r.target_id}-${r.relationship_type}`
  );

  setPathHighlight({
    sourceId: pathNodes[0],
    targetId: pathNodes[pathNodes.length - 1],
    pathNodes,
    pathEdgeKeys,
    pathRelationships: path.relationships.map(r => ({
      source_id: r.source_id,
      target_id: r.target_id,
      relationship_type: r.relationship_type,
    })),
    score: path.scores?.composite,
    hopCount: path.hop_count,
  });
}
```

### 6.7 Node Click Handler (Path Mode Aware)

```typescript
const handleNodeClick = useCallback((nodeId: string) => {
  setContextMenu(null);
  setEdgeDetail(null);

  if (pathMode === 'selecting-source') {
    if (nodeId === pathTarget) return; // Can't path to self
    setPathSource(nodeId);
    // Apply pending source class via cyRef
    const cy = cyRef.current;
    if (cy) {
      cy.elements().removeClass('path-source-pending');
      cy.$id(nodeId).addClass('path-source-pending');
    }
    // If target was already set via "Find Paths To Here", trigger immediately
    if (pathTarget) {
      triggerPathfinding(nodeId, pathTarget);
    } else {
      setPathMode('selecting-target');
    }
    return;
  }

  if (pathMode === 'selecting-target') {
    if (nodeId === pathSource) return; // Can't path to self
    setPathTarget(nodeId);
    triggerPathfinding(pathSource!, nodeId);
    return;
  }

  // Default: neighborhood focus + entity detail
  openEntity(nodeId);
}, [pathMode, pathSource, openEntity, triggerPathfinding]);
```

### 6.8 Keyboard Shortcuts

```typescript
useEffect(() => {
  const handler = (e: KeyboardEvent) => {
    if (e.key === 'Escape') {
      clearPath();
      return;
    }
    if (e.key === 'p' || e.key === 'P') {
      if (pathMode === 'idle') {
        setPathMode('selecting-source');
      }
      return;
    }
    if (pathMode === 'found' && pathResults && pathResults.length > 1) {
      if (e.key === 'ArrowRight') {
        const next = (pathIndex + 1) % pathResults.length;
        setPathIndex(next);
        applyPathFromResult(pathResults[next]);
      }
      if (e.key === 'ArrowLeft') {
        const prev = (pathIndex - 1 + pathResults.length) % pathResults.length;
        setPathIndex(prev);
        applyPathFromResult(pathResults[prev]);
      }
    }
  };
  window.addEventListener('keydown', handler);
  return () => window.removeEventListener('keydown', handler);
}, [pathMode, pathResults, pathIndex]);
```

### 6.9 Clear Path Helper

```typescript
const clearPath = useCallback(() => {
  setPathMode('idle');
  setPathSource(null);
  setPathTarget(null);
  setPathResults(null);
  setPathIndex(0);
  setPathHighlight(null);
  setPathLoading(false);
  // Clear path classes from Cytoscape
  const cy = cyRef.current;
  if (cy) {
    cy.elements().removeClass('path-source path-target path-waypoint path-active path-dimmed path-source-pending');
  }
}, []);
```

### 6.10 Background Click (Path Mode Aware)

The existing background click handler in GraphCanvas clears neighborhood highlights. The Graph page also needs to handle path clearing on background click:

```typescript
// In Graph.tsx, when pathMode !== 'idle', clicking background clears path
// This is handled by passing pathHighlight={null} which triggers the useEffect in GraphCanvas
```

However, this conflicts with GraphCanvas's own background click handler. Solution: When `pathHighlight` is active, GraphCanvas's background click should call a new `onBackgroundClick` prop:

```typescript
// GraphCanvas extended prop:
onBackgroundClick?: () => void;

// In cy.on('tap') handler:
cy.on('tap', (evt) => {
  if (evt.target === cy) {
    cy.elements().removeClass('dimmed highlighted neighborhood sibling sibling-edge');
    onBackgroundClick?.();
  }
});
```

Graph.tsx passes `onBackgroundClick={clearPath}`.

### 6.11 Warnings Banner (Join Mode)

```tsx
{mode === 'joins' && joinsWarnings.length > 0 && (
  <div className="absolute top-16 left-1/2 -translate-x-1/2 z-20 max-w-md">
    <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-4 py-2 text-sm text-amber-300">
      {joinsWarnings.join(' ')}
    </div>
  </div>
)}
```

### 6.12 Success Criteria

- [ ] Mode toggle updates URL param and switches displayed elements
- [ ] Joins data fetched only on first switch (cached for subsequent toggles)
- [ ] Filter state resets on mode switch
- [ ] Pathfinding state machine transitions correctly through all states
- [ ] `P` key enters path selection mode; `Esc` exits from any state
- [ ] Left/right arrows navigate between multiple path results
- [ ] Path highlight renders correctly (source, target, waypoints, edges)
- [ ] Background click clears path when in path mode
- [ ] Warnings banner shown when join data is empty
- [ ] Mode persisted in URL (`?mode=joins`)

---

## 7. PathResultOverlay Component

**Component**: `ui/src/components/graph/PathResultOverlay.tsx` (new file)
**Status**: Planning
**Depends on**: Section 6 (path state)
**Effort**: 4 hours
**PRD Ref**: F71

### 7.1 Props Interface

```typescript
interface PathResultOverlayProps {
  source: string;                           // source entity name (display)
  target: string;                           // target entity name (display)
  paths: PathResult[];                      // all found paths
  currentIndex: number;                     // which path is displayed
  mode: 'full' | 'joins';                   // for mode-specific display
  loading?: boolean;                        // pathfinding in progress
  onNext: () => void;
  onPrev: () => void;
  onClear: () => void;
  onOpenInPaths: () => void;                // navigate to Paths page
}
```

### 7.2 Layout

Bottom-center anchored overlay with backdrop blur:

```tsx
<div className="absolute bottom-6 left-1/2 -translate-x-1/2 z-20 w-full max-w-lg">
  <div className="mx-4 rounded-xl border border-[var(--border)] bg-[var(--bg-surface)]/95 backdrop-blur-sm shadow-xl">
    {/* ... */}
  </div>
</div>
```

### 7.3 Content Sections

**Header:**
```tsx
<div className="flex items-center justify-between px-4 pt-3 pb-2">
  <div className="flex items-center gap-2 text-sm font-medium text-[var(--text-primary)]">
    <Route size={14} className="text-[#C4A46C]" />
    <span className="truncate max-w-[140px]">{source}</span>
    <ArrowRight size={12} className="text-[var(--text-muted)]" />
    <span className="truncate max-w-[140px]">{target}</span>
  </div>
  <button onClick={onClear} className="p-1 rounded hover:bg-[var(--bg-card)] text-[var(--text-muted)]">
    <X size={14} />
  </button>
</div>
```

**Stats line:**
```tsx
<div className="px-4 pb-2 flex items-center gap-3 text-xs text-[var(--text-secondary)]">
  <span>{currentPath.hop_count} hop{currentPath.hop_count !== 1 ? 's' : ''}</span>
  <span className="text-[var(--text-muted)]">•</span>
  <span>Score: {currentPath.scores?.composite?.toFixed(2) ?? '—'}</span>
  <span className="text-[var(--text-muted)]">•</span>
  <span>Algorithm: shortest</span>
</div>
```

**Path breadcrumb:**
```tsx
<div className="px-4 pb-2 flex items-center gap-1 overflow-x-auto text-xs">
  {currentPath.nodes.map((node, i) => (
    <Fragment key={node.canonical_id}>
      <span className="shrink-0 font-mono text-[var(--text-primary)]">{node.name}</span>
      {i < currentPath.relationships.length && (
        <>
          <ArrowRight size={10} className="shrink-0 text-[var(--text-muted)]" />
          <span className="shrink-0 text-[var(--text-muted)] font-mono text-[10px]">
            {currentPath.relationships[i].relationship_type}
            {mode === 'joins' && currentPath.relationships[i].properties?.frequency && (
              <span className="ml-1 text-[#C4A46C]">
                ({(currentPath.relationships[i].properties.frequency as number).toLocaleString()})
              </span>
            )}
          </span>
        </>
      )}
    </Fragment>
  ))}
</div>
```

**Footer (navigation + link):**
```tsx
<div className="flex items-center justify-between px-4 pb-3 pt-1 border-t border-[var(--border)]">
  <div className="flex items-center gap-2">
    <button onClick={onPrev} disabled={paths.length <= 1}
      className="px-2 py-1 rounded text-xs text-[var(--text-secondary)] hover:bg-[var(--bg-card)] disabled:opacity-30">
      ◀ Prev
    </button>
    <span className="text-xs text-[var(--text-muted)]">
      Path {currentIndex + 1} of {paths.length}
    </span>
    <button onClick={onNext} disabled={paths.length <= 1}
      className="px-2 py-1 rounded text-xs text-[var(--text-secondary)] hover:bg-[var(--bg-card)] disabled:opacity-30">
      Next ▶
    </button>
  </div>
  <button onClick={onOpenInPaths}
    className="flex items-center gap-1 px-2 py-1 rounded text-xs text-[var(--text-secondary)] hover:bg-[var(--bg-card)]">
    Open in Paths <ExternalLink size={10} />
  </button>
</div>
```

**Loading state:**
```tsx
{loading && (
  <div className="px-4 py-6 text-center text-sm text-[var(--text-muted)] animate-pulse">
    Finding paths...
  </div>
)}
```

**No paths found state:**
```tsx
{!loading && paths.length === 0 && (
  <div className="px-4 py-4 text-center text-sm text-[var(--text-muted)]">
    No path found between {source} and {target} within 5 hops
  </div>
)}
```

### 7.4 Success Criteria

- [ ] Overlay anchored to bottom-center, doesn't occlude graph controls
- [ ] Source/target names displayed with truncation
- [ ] Hop count, score, algorithm shown
- [ ] Path breadcrumb scrollable horizontally for long paths
- [ ] Prev/Next navigation disabled when single path
- [ ] Frequency shown inline in joins mode
- [ ] "Open in Paths" link triggers navigation
- [ ] Loading and empty states render correctly
- [ ] Close button clears path

---

## 8. Mode-Aware Legend & Filters

**Components**: `ui/src/components/graph/GraphLegend.tsx`, `ui/src/components/graph/GraphFilterOverlay.tsx`
**Status**: Planning
**Depends on**: Section 5 (mode toggle)
**Effort**: 3 hours
**PRD Ref**: F69, F73

### 8.1 GraphLegend — New Props

```typescript
interface GraphLegendProps {
  mode?: 'full' | 'joins';   // default 'full'
}
```

### 8.2 Join Paths Legend Content

When `mode === 'joins'`, replace the Node Layers and Connections sections:

```tsx
{mode === 'joins' ? (
  <>
    {/* --- Tables --- */}
    <div>
      <div className="text-[9px] font-semibold uppercase tracking-widest text-[var(--text-muted)] mb-1.5">
        Tables
      </div>
      <div className="flex items-center gap-2">
        <RingShapeIcon shape="ellipse" color={LAYER_COLORS.physical} size={16} />
        <span className="text-[11px] font-medium" style={{ color: LAYER_COLORS.physical }}>
          Table / View
        </span>
      </div>
      <div className="text-[10px] text-[var(--text-muted)] mt-1.5 leading-tight">
        Ring size indicates total join frequency.
      </div>
    </div>

    {/* --- Join Connections --- */}
    <div>
      <div className="text-[9px] font-semibold uppercase tracking-widest text-[var(--text-muted)] mb-1.5">
        Join Connections
      </div>
      <div className="space-y-1.5">
        <div className="flex items-center gap-2">
          <svg width={28} height={8}>
            <line x1={0} y1={4} x2={22} y2={4} stroke="#6E8FA5" strokeWidth={1.5} strokeOpacity={0.7} />
            <polygon points="22,1 28,4 22,7" fill="#6E8FA5" fillOpacity={0.7} />
          </svg>
          <span className="text-[10px] text-[var(--text-secondary)]">JOINED_ON (column join)</span>
        </div>
        <div className="flex items-center gap-2">
          <svg width={28} height={8}>
            <line x1={0} y1={4} x2={22} y2={4} stroke="#6E8FA5" strokeWidth={1.5} strokeOpacity={0.5} strokeDasharray="4 3" />
            <polygon points="22,1 28,4 22,7" fill="#6E8FA5" fillOpacity={0.5} />
          </svg>
          <span className="text-[10px] text-[var(--text-secondary)]">QUERIED_TOGETHER (co-occurrence)</span>
        </div>
      </div>
    </div>

    {/* --- Frequency --- */}
    <div>
      <div className="text-[9px] font-semibold uppercase tracking-widest text-[var(--text-muted)] mb-1.5">
        Frequency
      </div>
      <div className="space-y-0.5">
        <div className="flex items-center gap-2">
          <svg width={28} height={4}>
            <line x1={0} y1={2} x2={28} y2={2} stroke="#6E8FA5" strokeWidth={2} strokeOpacity={0.85} />
          </svg>
          <span className="text-[10px] text-[var(--text-secondary)]">High frequency</span>
        </div>
        <div className="flex items-center gap-2">
          <svg width={28} height={4}>
            <line x1={0} y1={2} x2={28} y2={2} stroke="#6E8FA5" strokeWidth={1.5} strokeOpacity={0.4} />
          </svg>
          <span className="text-[10px] text-[var(--text-secondary)]">Medium frequency</span>
        </div>
        <div className="flex items-center gap-2">
          <svg width={28} height={4}>
            <line x1={0} y1={2} x2={28} y2={2} stroke="#6E8FA5" strokeWidth={1} strokeOpacity={0.12} />
          </svg>
          <span className="text-[10px] text-[var(--text-secondary)]">Low frequency</span>
        </div>
      </div>
    </div>
  </>
) : (
  // Existing full mode legend content (Node Layers + Connections sections)
)}
```

The **Interactions** section adapts one line:

```tsx
<div>
  <span className="text-[var(--text-secondary)]">
    {mode === 'joins' ? 'Hover edge' : 'Hover node'}
  </span>
  &mdash; {mode === 'joins' ? 'see join statistics' : 'see entity details'}
</div>
```

### 8.3 GraphFilterOverlay — New Props

```typescript
interface GraphFilterOverlayProps {
  entityTypes: string[];
  relationshipTypes: string[];
  selectedEntityTypes: string[];
  selectedRelationshipTypes: string[];
  minConfidence: number;
  onEntityTypesChange: (types: string[]) => void;
  onRelationshipTypesChange: (types: string[]) => void;
  onMinConfidenceChange: (value: number) => void;
  // NEW:
  mode?: 'full' | 'joins';
  minFrequency?: number;
  maxFrequency?: number;
  onMinFrequencyChange?: (value: number) => void;
}
```

### 8.4 Frequency Slider (Join Mode Only)

```tsx
{mode === 'joins' && onMinFrequencyChange && (
  <div>
    <div className="text-[9px] font-semibold uppercase tracking-widest text-[var(--text-muted)] mb-1">
      Min Frequency
    </div>
    <div className="flex items-center gap-2">
      <input
        type="range"
        min={0}
        max={maxFrequency ?? 100}
        step={1}
        value={minFrequency ?? 0}
        onChange={e => onMinFrequencyChange(Number(e.target.value))}
        className="flex-1"
      />
      <span className="text-xs text-[var(--text-secondary)] w-12 text-right font-mono">
        {(minFrequency ?? 0).toLocaleString()}
      </span>
    </div>
  </div>
)}
```

### 8.5 Success Criteria

- [ ] Legend shows join-specific content in joins mode (tables, join connections, frequency scale)
- [ ] Legend shows existing content in full mode (unchanged)
- [ ] Frequency slider appears only in joins mode
- [ ] Frequency slider range matches `maxFrequency` from API
- [ ] New props are optional — existing usage unaffected

---

## 9. Context Menu: Path Actions

**Component**: `ui/src/components/graph/GraphContextMenu.tsx`
**Status**: Planning
**Depends on**: Section 6 (pathfinding state)
**Effort**: 2 hours
**PRD Ref**: F70

### 9.1 Extended Props

```typescript
interface GraphContextMenuProps {
  nodeId: string;
  nodeName: string;
  position: { x: number; y: number };
  draftStatus: string | null;
  onClose: () => void;
  onGenerateDescription: (nodeId: string) => void;
  onShowContext: (nodeId: string) => void;
  onExpandNeighborhood?: (nodeId: string) => void;
  // NEW:
  onFindPathsFrom?: (nodeId: string) => void;
  onFindPathsTo?: (nodeId: string) => void;
  pathSourceSelected?: boolean;    // true when a source is already selected
}
```

### 9.2 New Menu Actions

Insert between the divider and "Expand Neighborhood":

```tsx
<div className="border-t border-[var(--border)] my-1" />

<button
  onClick={() => { onFindPathsFrom?.(nodeId); onClose(); }}
  className="w-full flex items-center gap-2 px-3 py-1.5 text-sm text-[var(--text-secondary)] hover:bg-[var(--bg-card)] transition-colors rounded"
>
  <Route size={14} className="text-[#C4A46C]" />
  Find Paths From Here
</button>

<button
  onClick={() => { onFindPathsTo?.(nodeId); onClose(); }}
  className="w-full flex items-center gap-2 px-3 py-1.5 text-sm text-[var(--text-secondary)] hover:bg-[var(--bg-card)] transition-colors rounded"
>
  <Route size={14} className="text-[#C4A46C]" />
  Find Paths To Here
  {pathSourceSelected && (
    <span className="ml-auto text-[10px] text-[#C4A46C]">source set</span>
  )}
</button>
```

Import `Route` from `lucide-react`.

### 9.3 Graph Page Integration

```typescript
// In Graph.tsx handleNodeRightClick:
const handleFindPathsFrom = useCallback((nodeId: string) => {
  setPathSource(nodeId);
  setPathMode('selecting-target');
  const cy = cyRef.current;
  if (cy) {
    cy.elements().removeClass('path-source-pending');
    cy.$id(nodeId).addClass('path-source-pending');
  }
}, []);

const handleFindPathsTo = useCallback((nodeId: string) => {
  if (pathSource && pathSource !== nodeId) {
    // Source already selected → trigger pathfinding immediately
    setPathTarget(nodeId);
    triggerPathfinding(pathSource, nodeId);
  } else {
    // No source yet → treat as if user clicked "Find Paths From Here" on
    // an imaginary source node. Set this as target, enter selecting-source.
    // When user clicks a source node, handleNodeClick will set pathSource
    // and transition to selecting-target. We then detect pathTarget is
    // already set and trigger pathfinding immediately.
    setPathTarget(nodeId);
    setPathSource(null);
    setPathMode('selecting-source');
  }
}, [pathSource, triggerPathfinding]);
```

### 9.4 Success Criteria

- [ ] "Find Paths From Here" and "Find Paths To Here" actions render in context menu
- [ ] "source set" indicator visible when a source is already selected
- [ ] "Find Paths From Here" sets source and transitions to selecting-target
- [ ] "Find Paths To Here" triggers pathfinding immediately when source is set
- [ ] All new props optional — existing usage unaffected

---

## 10. Paths Page: URL Pre-Fill

**Component**: `ui/src/pages/Paths.tsx`
**Status**: Planning
**Depends on**: None (independent)
**Effort**: 3 hours
**PRD Ref**: F75

### 10.1 URL Parameters

| Param | Type | Used By |
|-------|------|---------|
| `from` | string | Path Finder tab — pre-fill source entity picker |
| `to` | string | Path Finder tab — pre-fill target entity picker |
| `tab` | string | Auto-select tab: `path-finder`, `join-paths`, `similarity`, `duplicates` |
| `tables` | string (comma-separated) | Join Paths tab — pre-fill entity picker chips |

### 10.2 Implementation

**Note:** Paths.tsx does not currently use `useSearchParams`. Add the import from `react-router-dom` and the hook call at the top of the component.

```typescript
// In Paths.tsx — add import:
import { useSearchParams } from 'react-router-dom';

// At component mount:
const [searchParams, setSearchParams] = useSearchParams();

useEffect(() => {
  const tab = searchParams.get('tab');
  const from = searchParams.get('from');
  const to = searchParams.get('to');
  const tables = searchParams.get('tables');

  if (tab) {
    // Map to tab index or tab state
    const tabMap: Record<string, number> = {
      'path-finder': 0,
      'join-paths': 1,
      'similarity': 2,
      'duplicates': 3,
    };
    if (tabMap[tab] !== undefined) {
      setActiveTab(tabMap[tab]);
    }
  }

  if (from) setSourceEntity(from);
  if (to) setTargetEntity(to);
  if (tables) {
    const tableIds = tables.split(',').filter(Boolean);
    setSelectedTables(tableIds);
  }

  // Clean up URL params after consuming
  if (tab || from || to || tables) {
    setSearchParams({}, { replace: true });
  }
}, []); // Run once on mount
```

### 10.3 Graph Page "Open in Paths" Navigation

```typescript
// In Graph.tsx:
const handleOpenInPaths = useCallback(() => {
  const params = new URLSearchParams();

  if (mode === 'joins' && pathSource && pathTarget) {
    params.set('tab', 'join-paths');
    params.set('tables', [pathSource, pathTarget].join(','));
  } else if (pathSource && pathTarget) {
    params.set('tab', 'path-finder');
    params.set('from', pathSource);
    params.set('to', pathTarget);
  }

  navigate(`/paths?${params.toString()}`);
}, [mode, pathSource, pathTarget, navigate]);
```

### 10.4 Success Criteria

- [ ] `?tab=join-paths` auto-selects Join Paths tab
- [ ] `?from=X&to=Y` pre-fills Path Finder entity pickers
- [ ] `?tables=A,B,C` pre-fills Join Paths entity picker chips
- [ ] URL params consumed and cleaned up on mount
- [ ] "Open in Paths" from graph navigates with correct params per mode

---

## 11. Testing Strategy

### 11.1 Backend Tests

| Test | Type | What |
|------|------|------|
| `test_cytoscape_joins_export_returns_frequency` | Unit | Endpoint returns edges with frequency, join_types, confidence |
| `test_cytoscape_joins_export_max_frequency` | Unit | `metadata.max_frequency` correctly computed |
| `test_cytoscape_joins_export_empty_graph` | Unit | Returns empty elements + warning when no join edges exist |
| `test_cytoscape_joins_export_node_aggregation` | Unit | `total_join_frequency` per node is sum of edge frequencies |
| `test_cytoscape_joins_export_strips_rel_prefix` | Unit | `RelationshipType.JOINED_ON` → `JOINED_ON` |

### 11.2 Frontend Component Tests

| Test | Type | What |
|------|------|------|
| `GraphControls renders mode toggle` | Component | Toggle visible, correct active state |
| `GraphControls mode toggle calls onModeChange` | Component | Click triggers callback with correct value |
| `GraphControls path mode button renders` | Component | Route icon visible, toggles active state |
| `GraphLegend shows join content in joins mode` | Component | Frequency scale, join connections, table node |
| `GraphLegend shows full content in full mode` | Component | All 5 layers, structural/SAME_AS connections |
| `GraphFilterOverlay shows frequency slider in joins mode` | Component | Slider visible, range matches maxFrequency |
| `GraphContextMenu shows path actions` | Component | "Find Paths From/To Here" buttons render |
| `GraphContextMenu source indicator` | Component | "source set" badge when pathSourceSelected |
| `PathResultOverlay renders path` | Component | Source, target, hops, score, breadcrumb |
| `PathResultOverlay navigation` | Component | Prev/Next disabled when single path |
| `PathResultOverlay empty state` | Component | "No path found" message |
| `PathResultOverlay loading state` | Component | "Finding paths..." spinner |

### 11.3 Integration Tests

| Test | Type | What |
|------|------|------|
| `Graph page mode switch caches data` | Integration | Toggle → load → toggle back → no re-fetch |
| `Graph page pathfinding flow` | Integration | Enter path mode → select source → select target → path displayed |
| `Graph page Escape clears path` | Integration | Esc key resets all path state |
| `Paths page pre-fill from URL` | Integration | Navigate with params → correct tab + entities pre-filled |
| `Graph page "Find Paths To Here" inverted flow` | Integration | Right-click target first → click source → path found correctly |
| `Graph page mode switch during pathfinding` | Integration | Switch mode while API in flight → stale results discarded |
| `Graph page path edge reverse direction` | Integration | Path with B→A edge when export has A→B → edge still highlighted |
| `Graph page ?entity=X&mode=joins` | Integration | URL loads join mode and focuses entity if it exists in join graph |
| `Graph page path node click in found state` | Integration | Click path waypoint → entity detail opens, path stays visible |

### 11.4 Test Setup Notes

- Backend tests: Use existing Neo4j test fixtures with `JOINED_ON` relationships from `tests/fixtures/dbt/modern_saas_analytics/`
- Frontend tests: Use vitest + React Testing Library (existing setup in `ui/src/test/`)
- Mock `getCytoscapeJoinsExport` with MSW for frontend tests
- Path API responses mocked for pathfinding tests

---

## 12. Design Decisions from Critical Analysis

Issues identified during TDD review and their resolutions:

| Issue | Severity | Resolution |
|-------|----------|------------|
| Edge ID directionality mismatch — pathfinder may return B→A but export stores A→B | HIGH | `applyPathHighlight` tries both directions: original key, then reversed. Uses `pathRelationships` data for accurate reversal (Section 4.5). |
| "Find Paths To Here" inverted flow silently loses target | HIGH | Fixed state machine: when source is clicked and `pathTarget` is already set (from prior "To Here" action), pathfinding triggers immediately (Section 6.7). |
| Visual Spec code sample used linear formula, contradicting log decision | HIGH | Fixed: all three documents now consistently use `Math.log(freq + 1) / Math.log(maxFreq + 1)`. |
| Path nodes non-interactive — `events: 'no'` on dimmed nodes prevents inspection | MEDIUM | Only `path-dimmed` class sets `events: 'no'`. Path source/target/waypoint nodes remain interactive — clicking them in `found` state opens EntityDetailPanel (Section 4.6). |
| Neighborhood focus flash during path selection | MEDIUM | Added `suppressNeighborhoodFocus` via ref (not prop, to avoid Cytoscape rebuild). GraphCanvas checks ref before calling `highlightNeighborhood` (Section 4.9). |
| Race condition: mode switch while pathfinding API in flight | MEDIUM | Added `pathRequestIdRef` counter. Stale responses discarded when `requestId !== pathRequestIdRef.current` (Section 6.5). |
| Paths.tsx doesn't use `useSearchParams` | MEDIUM | TDD now documents that import must be added (Section 10.2). |
| Node tooltip missing join-specific fields in Join mode | LOW | Accepted as-is for v1. The existing tooltip shows degree and canonical ID. Join-specific tooltip enhancement (total join frequency, most-joined-with) deferred to follow-up. Edge hover tooltip is the primary join data surface. |
| PRD still references pulsing source ring animation | LOW | TDD uses static `path-source-pending` class (0.8 border opacity, overlay glow). Simpler, consistent with "no animation" decision. PRD note left as aspirational. |
| Graph.tsx `elements` state rename to `fullElements` | INFO | Implementer must update all references to `elements` in existing code (fetchAndMergeEntity, URL param handler). TDD does not show every reference — follow the compiler. |

---

## 13. Cross-Cutting Concerns

### 13.1 Performance

- **Data caching**: Both full and joins datasets cached in component state. Mode toggle is O(1) — no API round-trips after initial load.
- **Log scale computation**: `Math.log()` called per edge on render — negligible for <200 edges. Cached in Cytoscape style function (called once per layout).
- **Path highlight**: Only manipulates Cytoscape classes on 2–10 elements. No DOM mutations outside Cytoscape.

### 13.2 Accessibility

- Mode toggle: Keyboard-focusable (`Tab`), switch with arrow keys or Enter
- Path mode: `P` shortcut, `Escape` exit, left/right for path navigation
- PathResultOverlay: All buttons keyboard-accessible
- Screen reader: Mode toggle uses `role="radiogroup"` with `aria-label`

### 13.3 Error Handling

- Backend returns empty join graph → warnings array surfaced in UI banner
- Path API failure → PathResultOverlay shows "No path found" (not an error toast)
- Network failure during mode switch → existing error state shown, user stays in current mode

### 13.4 URL State

- `?mode=joins` — mode persistence
- `?entity=X` — existing entity focus (works in both modes)
- Both coexist: `?mode=joins&entity=X` opens Join Paths mode focused on entity X
- `?from=X&to=Y&tab=path-finder` — Paths page pre-fill

---

## 14. Implementation Sequence

| Step | Task | Hours | Depends On |
|------|------|-------|------------|
| 1 | Backend: `GET /export/cytoscape/joins` endpoint + tests | 4 | — |
| 2 | Frontend types: Extend `CytoscapeEdge`, `CytoscapeNode`, `CytoscapeExport` | 1 | — |
| 3 | Frontend API: `getCytoscapeJoinsExport()` function | 0.5 | Step 2 |
| 4 | GraphControls: Mode toggle + path mode button | 2 | — |
| 5 | GraphCanvas: `mode` prop, conditional edge/node styling (joins mode) | 4 | Steps 2–3 |
| 6 | GraphCanvas: Edge hover tooltip (joins mode) | 2 | Step 5 |
| 7 | GraphCanvas: `pathHighlight` prop, path classes + styles | 2 | Step 5 |
| 8 | Graph.tsx: Mode state, data caching, mode switch logic | 3 | Steps 1–5 |
| 9 | Graph.tsx: Pathfinding state machine, keyboard shortcuts | 3 | Step 7 |
| 10 | PathResultOverlay: New component | 3 | Step 9 |
| 11 | GraphContextMenu: "Find Paths From/To Here" actions | 1.5 | Step 9 |
| 12 | GraphLegend: Mode-aware content | 1.5 | Step 4 |
| 13 | GraphFilterOverlay: Frequency slider (joins mode) | 1.5 | Step 8 |
| 14 | Paths page: URL pre-fill (`?from`, `?to`, `?tab`, `?tables`) | 2 | — |
| 15 | Graph.tsx: "Open in Paths" navigation with params | 1 | Steps 10, 14 |
| 16 | Testing: Backend unit tests | 2 | Step 1 |
| 17 | Testing: Frontend component tests | 3 | Steps 4–13 |
| 18 | Testing: Integration tests | 2 | Steps 16–17 |
| **Total** | | **~38 hours** | |

Steps 1, 2, 4, and 14 can be parallelized (no dependencies between them).

---

*Created: 2026-03-23*
*Feature: Graph Dual-Mode Visualization & On-Graph Pathfinding*
*PRD: docs/design/GRAPH_EXPLORER_UI_PRD.md (v1.1, F64–F75)*
*Visual Spec: docs/design/GRAPH_VISUALIZATION_REDESIGN.md (sections 13–19)*
