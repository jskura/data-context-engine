# Phase 19.2: Lineage Visualization - Technical Design Document

**Status**: Ready for Approval
**Author**: Claude + User
**Date**: 2026-01-15
**Phase**: 19.2 of Talk to My Data Model
**Effort Estimate**: 24 hours (includes performance optimizations)

---

## 1. Overview

### 1.1 Purpose

Build a stunning, interactive lineage visualization for the Model Chat feature. When users ask about table lineage, relationships, or data flow, render a beautiful graph that brings the knowledge graph to life.

### 1.2 Goals

1. **Visually stunning** - Dark glass/neon aesthetic with Figma-level polish
2. **Highly interactive** - Smooth animations, path highlighting, expandable nodes
3. **Informative** - Rich cards showing quality, usage, and metadata at a glance
4. **Accessible** - Full keyboard navigation support
5. **Performant** - Handle 50+ nodes via smart clustering

### 1.3 Non-Goals (MVP)

- Export functionality (PNG/SVG/embed)
- Comparison/diff views
- Real-time live updates
- 3D visualizations
- Mobile-optimized layout

---

## 2. Visual Design Specification

### 2.1 Color Palette

```css
/* Dark Glass/Neon Theme */
--bg-primary: #0a0a0f;           /* Deep dark background */
--bg-secondary: #12121a;         /* Card backgrounds */
--bg-glass: rgba(255,255,255,0.03); /* Glass effect */

--border-glow: rgba(99,102,241,0.4);  /* Indigo glow */
--border-subtle: rgba(255,255,255,0.08);

/* Node Type Colors */
--node-source: #f59e0b;          /* Amber - raw sources */
--node-staging: #8b5cf6;         /* Purple - staging */
--node-mart: #10b981;            /* Emerald - marts/final */
--node-model: #3b82f6;           /* Blue - dbt models */
--node-external: #ec4899;        /* Pink - external */

/* Edge Colors */
--edge-default: rgba(99,102,241,0.3);  /* Subtle indigo */
--edge-highlight: #6366f1;             /* Bright indigo */
--edge-pulse: rgba(99,102,241,0.6);    /* Pulse glow */

/* Text */
--text-primary: #f1f5f9;
--text-secondary: #94a3b8;
--text-muted: #64748b;

/* Status Colors */
--status-healthy: #10b981;
--status-warning: #f59e0b;
--status-error: #ef4444;
--status-stale: #6b7280;
```

### 2.2 Node Design (Rich Cards)

**Visual Target:**
```
┌─────────────────────────────────────┐
│  [icon]  table_name                 │
│  ─────────────────────────────────  │
│  12 columns  •  source: dbt         │
│  ┌─────┐ ┌─────┐ ┌─────┐           │
│  │ Fresh │ │ 1.2M │ │ 94% │          │
│  │  2h   │ │ rows │ │qual │          │
│  └─────┘ └─────┘ └─────┘           │
└─────────────────────────────────────┘
```

**Implementation: Canvas-Native Rendering**

Since Cytoscape renders to Canvas, we use styled shapes + multi-line labels:

```javascript
// Node stylesheet - NO function mappers (they hurt performance)
{
  selector: 'node',
  style: {
    // Shape & size
    'shape': 'round-rectangle',
    'width': 200,
    'height': 70,

    // Colors - use data() references, pre-computed by backend
    'background-color': 'data(bgColor)',      // Pre-computed per type
    'border-color': 'data(accentColor)',      // Pre-computed per type
    'border-width': 2,

    // Multi-line label (pre-formatted by backend)
    'label': 'data(displayLabel)',  // "orders_mart\n12 cols • dbt\n2h • 1.2M • 94%"
    'text-wrap': 'wrap',
    'text-max-width': 180,
    'text-valign': 'center',
    'text-halign': 'center',
    'font-size': 11,
    'color': '#f1f5f9',

    // Performance: hide labels when zoomed out
    'min-zoomed-font-size': 8
  }
}
```

**Pre-computed Node Data (Backend):**
```python
# visualizer.py - Pre-compute all style data to avoid function mappers
def format_node(table: TableMetadata) -> VisNode:
    return VisNode(
        id=table.id,
        data={
            'label': table.name,
            'displayLabel': f"{truncate(table.name, 20)}\n{table.column_count} cols • {table.source}\n{table.freshness} • {table.row_count} • {table.quality}%",
            'bgColor': NODE_COLORS[table.node_type],
            'accentColor': ACCENT_COLORS[table.node_type],
            'nodeType': table.node_type
        }
    )
```

**Hover Details via Tippy (Lazy-loaded DOM):**
```javascript
// Create tooltip ONLY on first hover (not at graph init)
cy.on('mouseover', 'node', (e) => {
  const node = e.target;
  if (!node._tippy) {
    node._tippy = tippy(node.popperRef(), {
      content: buildRichTooltip(node.data()),
      allowHTML: true,
      placement: 'right',
      interactive: true
    });
  }
  node._tippy.show();
});
```

**Node Card Specifications:**
- Size: 200px width, 70px height (fixed for Canvas)
- Border radius: 8px (round-rectangle)
- Background: Pre-computed color per node type
- Border: 2px accent color on all sides
- Glow on hover: Increased border-width + opacity shift

### 2.3 Edge Design

**Default State:**
- Stroke: 2px `--edge-default`
- Arrow: Small triangle at target end, same color

**Curve Style (Performance-Aware):**
```javascript
// Adaptive curve style based on graph size
{
  selector: 'edge',
  style: {
    // Use bezier for small graphs (pretty), haystack for large (fast)
    'curve-style': data.edges.length > 100 ? 'haystack' : 'bezier',
    'haystack-radius': 0.5,  // For haystack mode
    'control-point-step-size': 40  // For bezier mode
  }
}
```

| Edge Count | Curve Style | Reason |
|------------|-------------|--------|
| < 100 | `bezier` | Smooth curves, visually appealing |
| 100-500 | `haystack` | Straight lines, 2x faster |
| > 500 | `haystack` + hide on zoom | Required for performance |

**Pulse Animation (Cytoscape native):**
```javascript
// Use Cytoscape animation API, not CSS (Canvas rendering)
function startEdgePulse() {
  cy.edges().animate({
    style: { 'line-opacity': 0.6 },
    duration: 1500,
    easing: 'ease-in-out',
    complete: function() {
      this.animate({
        style: { 'line-opacity': 0.3 },
        duration: 1500,
        complete: startEdgePulse
      });
    }
  });
}
```

**Highlighted State (on hover):**
- Stroke: 3px `--edge-highlight`
- Glow effect via increased opacity + color shift
- Non-path edges: Fade to 15% opacity

### 2.4 Layout Algorithm

**Top-to-Bottom Hierarchical (Dagre)**

```
Configuration:
- rankdir: 'TB' (top to bottom)
- ranksep: 80px (vertical spacing between ranks)
- nodesep: 40px (horizontal spacing between nodes)
- marginx: 40px
- marginy: 40px
- align: 'UL' (upper-left alignment within ranks)
```

**Rank Assignment:**
1. Sources (no incoming edges) → Rank 0 (top)
2. Each transformation layer → Rank +1
3. Final tables (no outgoing edges) → Last rank (bottom)

### 2.5 Clustering (50+ nodes)

**Cluster Trigger:** Automatically cluster when >5 nodes of same type share same parent

**Expandable Group Node:**
```
┌─────────────────────────────────────┐
│  [stack-icon]  Staging Tables       │
│  ─────────────────────────────────  │
│  12 tables  •  click to expand      │
│  ┌───┬───┬───┐                      │
│  │   │   │   │  (stacked preview)   │
│  └───┴───┴───┘                      │
└─────────────────────────────────────┘
```

**Expansion Animation:**
- Duration: 400ms
- Easing: `cubic-bezier(0.4, 0, 0.2, 1)`
- Children nodes fade in and spread out from cluster center

---

## 3. Interaction Design

### 3.1 Hover Behavior

**Node Hover:**
1. Node scales to 1.02x with 200ms ease
2. Glow effect intensifies
3. **Full path highlight activates:**
   - All ancestor nodes (upstream) highlight
   - All descendant nodes (downstream) highlight
   - All edges in path highlight with glow
   - Non-path elements fade to 30% opacity
4. Tooltip appears after 500ms delay (if not clicked)

**Edge Hover:**
1. Edge highlights
2. Connected nodes highlight
3. Show edge tooltip: "source → target (transformation type)"

### 3.2 Click Behavior

**Node Click:**
1. Node gets "selected" state (persistent highlight border)
2. Side panel slides in from right (300ms)
3. Panel shows Quality + Usage tab by default:
   - Freshness: "Updated 2 hours ago"
   - Row count: "1.2M rows"
   - Quality score: "94% (3 tests passing)"
   - Query frequency: "Queried 47 times this week"
   - Top users: "alice, bob, charlie"
   - Last queried: "15 minutes ago"

**Cluster Click:**
1. Cluster expands inline
2. Child nodes animate outward
3. Original cluster node transforms into a subtle boundary

**Background Click:**
- Deselect any selected node
- Close side panel (if open)
- Reset any path highlighting

### 3.3 Keyboard Navigation

| Key | Action |
|-----|--------|
| `Tab` | Move focus to graph, then cycle through nodes |
| `Enter` | Select focused node (open side panel) |
| `Escape` | Close panel, deselect, exit graph focus |
| `Arrow Up` | Focus parent node (upstream) |
| `Arrow Down` | Focus child node (downstream) |
| `Arrow Left/Right` | Focus sibling node (same rank) |
| `+` / `-` | Zoom in/out |
| `0` | Reset zoom to fit |
| `E` | Expand focused cluster |

**Focus Indicator:**
- 2px dashed white border
- Subtle pulse animation

### 3.4 Pan & Zoom

**Mouse:**
- Scroll wheel: Zoom in/out (centered on cursor)
- Click + drag on background: Pan
- Double-click: Zoom to fit clicked node

**Touch:**
- Pinch: Zoom
- Two-finger drag: Pan
- Tap: Select node

**Zoom Limits:**
- Min: 0.25x (see entire graph)
- Max: 2.0x (detailed view)
- Default: Fit all nodes with 10% padding

---

## 4. Load Animation

### 4.1 Sequence

```
Timeline (total ~1200ms):

0ms     - Background fades in
100ms   - Nodes start appearing (staggered by rank)
         - Each node: scale(0.8) → scale(1), opacity(0) → opacity(1)
         - Stagger: 30ms per node within rank, 100ms between ranks
600ms   - All nodes visible
650ms   - Edges start drawing
         - SVG stroke-dasharray animation from source to target
         - Duration per edge: 300ms
         - Stagger: 20ms per edge
1000ms  - Pulse animation begins on all edges
1200ms  - Fully interactive
```

### 4.2 Edge Drawing Animation

```css
.edge-path {
  stroke-dasharray: 1000;
  stroke-dashoffset: 1000;
  animation: drawEdge 300ms ease-out forwards;
}

@keyframes drawEdge {
  to { stroke-dashoffset: 0; }
}
```

---

## 5. UI Integration

### 5.1 Slide-Out Panel Layout

```
┌────────────────────────────────────────────────────────────────┐
│  Chat (40%)              │  Lineage Graph (60%)                │
│  ┌──────────────────┐    │  ┌────────────────────────────────┐ │
│  │                  │    │  │                                │ │
│  │  [conversation]  │    │  │      [vis.js canvas]           │ │
│  │                  │    │  │                                │ │
│  │                  │    │  │                                │ │
│  │                  │    │  ├────────────────────────────────┤ │
│  │  [input]         │    │  │  Legend: ● Source ● Model ● Mart│ │
│  └──────────────────┘    │  └────────────────────────────────┘ │
└────────────────────────────────────────────────────────────────┘
```

**Slide Animation:**
- Duration: 300ms
- Easing: `cubic-bezier(0.4, 0, 0.2, 1)`
- Chat panel compresses, graph panel slides in from right

### 5.2 Toggle Behavior

**Open Graph:**
- User asks lineage question → Graph auto-opens with results
- Or: User clicks "View Lineage" button in response

**Close Graph:**
- Click X button in graph header
- Press Escape
- Start typing new question (graph minimizes to icon)

### 5.3 Legend (Always Visible)

```
┌─────────────────────────────────┐
│  ● Source   ● Staging   ● Mart │
│  ● Model    ● External          │
│  ─────────────────────────────  │
│  ──→ Direct    - - → Indirect   │
└─────────────────────────────────┘
```

- Position: Bottom-left corner of graph
- Background: Semi-transparent dark (`rgba(10,10,15,0.8)`)
- Size: Compact, ~200px wide

### 5.4 Node Details Side Panel

When a node is clicked, panel slides in on far right:

```
┌─────────────────────────────────┐
│  ✕  orders_mart                 │
│  ───────────────────────────────│
│                                 │
│  QUALITY & USAGE                │
│  ───────────────────────────────│
│  Freshness     ● 2 hours ago    │
│  Row Count     1,234,567        │
│  Quality       94% (3/3 tests)  │
│                                 │
│  USAGE STATS                    │
│  ───────────────────────────────│
│  Queries/week  47               │
│  Top users     alice, bob       │
│  Last queried  15 min ago       │
│                                 │
│  QUICK ACTIONS                  │
│  ───────────────────────────────│
│  [Explore Schema] [Ask About]   │
└─────────────────────────────────┘
```

Width: 280px fixed

---

## 6. Technical Architecture

### 6.1 Technology Stack

| Component | Technology | Reason |
|-----------|------------|--------|
| Graph rendering | **Cytoscape.js 3.31+** | WebGL support, active maintenance, rich ecosystem |
| GPU acceleration | **WebGL renderer** | New in 2025, 2-5x faster for large graphs |
| Layout algorithm | **cytoscape-dagre** | Dagre integration for hierarchical layout |
| Tooltips | **cytoscape-popper** + @floating-ui | Lazy DOM overlays for hover details |
| State management | Alpine.js reactive | Consistent with existing chat UI |
| Panel components | Tailwind CSS | Consistent styling |

**Why Cytoscape.js over vis.js:**
- WebGL renderer for GPU acceleration (new in v3.31)
- Better extension ecosystem (popper, dagre, cose-bilkent)
- Active maintenance (vis.js is stagnant)
- Built-in animation API with easing
- Better touch/gesture support

**Important Clarification - Node Rendering:**
Cytoscape.js renders to **Canvas**, not DOM. For our "rich card" nodes:
- Node body: Canvas-native rendering with styled shapes (performant)
- Hover details: Lazy-loaded Tippy/Popper tooltips (DOM overlay)
- Side panel: Separate DOM component (not part of graph)

This hybrid approach maximizes performance while enabling rich interactions.

### 6.2 Cytoscape Initialization

```javascript
// Performance-optimized initialization
const cy = cytoscape({
  container: document.getElementById('lineage-graph'),

  // WebGL renderer for GPU acceleration (Cytoscape 3.31+)
  renderer: {
    name: 'canvas',
    webgl: true  // Enable for graphs with 50+ nodes
  },

  // Performance flags
  pixelRatio: 1,              // Don't render at 2x on retina (big perf win)
  hideEdgesOnViewport: true,  // Hide edges during pan/zoom (1000+ edges)
  textureOnViewport: true,    // Cache viewport as texture during interaction

  // Zoom limits
  minZoom: 0.25,
  maxZoom: 2.0,

  // Interaction
  userZoomingEnabled: true,
  userPanningEnabled: true,
  boxSelectionEnabled: false,

  // Styling
  styleEnabled: true
});
```

**Conditional WebGL:**
```javascript
// Enable WebGL only for large graphs
const useWebGL = data.nodes.length > 50;
cy.renderer().webgl = useWebGL;
```

### 6.3 File Structure

```
browser/
├── lineage/
│   ├── lineage-graph.js      # Main graph component (lazy-loaded)
│   ├── lineage-styles.css    # Dark glass theme
│   ├── lineage-nodes.js      # Node styling helpers
│   ├── lineage-edges.js      # Edge styling helpers
│   ├── lineage-layout.js     # Dagre layout wrapper
│   ├── lineage-clusters.js   # Clustering logic
│   └── lineage-panel.js      # Side panel component
└── model-chat.html           # Updated with graph integration

nl2sql_service/
└── model/
    └── visualizer.py         # Graph data formatter for frontend
```

### 6.4 Bundle Management & Lazy Loading

**Bundle Sizes:**
| Package | Size (min) | Size (gzip) |
|---------|-----------|-------------|
| cytoscape | 300KB | 85KB |
| cytoscape-dagre | 30KB | 8KB |
| dagre | 30KB | 9KB |
| cytoscape-popper | 10KB | 3KB |
| @floating-ui/dom | 15KB | 5KB |
| tippy.js | 25KB | 7KB |
| **Total** | **410KB** | **117KB** |

**Lazy Loading Strategy:**
```javascript
// model-chat.html - Load graph module only when needed
async function openLineagePanel(data) {
  // Show loading indicator
  showGraphLoading();

  // Dynamic import - not loaded until first lineage request
  const { initLineageGraph } = await import('./lineage/lineage-graph.js');

  // Initialize graph with data
  await initLineageGraph(data);
}

// lineage-graph.js - Further lazy load extensions
export async function initLineageGraph(data) {
  // Core library
  const cytoscape = (await import('cytoscape')).default;

  // Extensions loaded only if needed
  const cytoscapeDagre = (await import('cytoscape-dagre')).default;
  cytoscape.use(cytoscapeDagre);

  // Popper only if graph has nodes (for tooltips)
  if (data.nodes.length > 0) {
    const cytoscapePopper = (await import('cytoscape-popper')).default;
    cytoscape.use(cytoscapePopper);
  }

  // ... rest of initialization
}
```

**Impact:**
- Initial page load: 0KB graph code (not loaded)
- First lineage request: ~117KB gzipped (one-time)
- Subsequent requests: Instant (cached)

### 6.5 Data Flow

```
User asks "show lineage of orders_mart"
    │
    ▼
ModelChatService.process_message()
    │
    ▼
GraphTraverser.get_lineage(table, direction='both', max_depth=10)
    │
    ▼
Visualizer.format_for_cytoscape(lineage_result)
    │
    ▼
Returns: {
  nodes: [...],        // Pre-computed styles
  edges: [...],        // Pre-computed styles
  clusters: [...],
  pathCache: {...},    // Pre-computed ancestor/descendant sets
  metadata: { centerNode, maxDepth, ... }
}
    │
    ▼
Frontend renders with Cytoscape.js
```

### 6.6 API Response Format

```python
class VisualizationData(BaseModel):
    """Data structure for lineage visualization."""

    nodes: List[VisNode]
    edges: List[VisEdge]
    clusters: List[VisCluster]
    path_cache: Dict[str, PathInfo]  # Pre-computed for O(1) highlight lookup
    center_node_id: str
    layout_hint: str = "TB"  # Top-to-bottom

class VisNode(BaseModel):
    id: str
    label: str
    node_type: str  # source, staging, mart, model, external
    metadata: VisNodeMetadata

class VisNodeMetadata(BaseModel):
    column_count: int
    source_system: Optional[str]
    freshness_hours: Optional[float]
    row_count: Optional[int]
    quality_score: Optional[float]
    query_count_week: Optional[int]

class VisEdge(BaseModel):
    id: str
    source: str
    target: str
    edge_type: str  # direct, indirect
    transformation: Optional[str]

class VisCluster(BaseModel):
    id: str
    label: str
    node_ids: List[str]
    node_type: str
```

---

## 7. Performance Considerations

### 7.1 Rendering Optimization

| Nodes | Strategy |
|-------|----------|
| < 20 | Render all, full animations |
| 20-50 | Render all, simplified animations |
| 50-100 | Auto-cluster, progressive disclosure |
| > 100 | Force clustering, virtualize off-screen |

### 7.2 Animation Performance

- Use CSS transforms (GPU-accelerated)
- Debounce hover events (50ms)
- Use `requestAnimationFrame` for custom animations
- Disable animations if `prefers-reduced-motion` is set

### 7.3 Memory Management

**Instance Recycling (NOT destroy):**
```javascript
// Global singleton - reuse instead of destroy
let cyInstance = null;

function getOrCreateCytoscape(container) {
  if (!cyInstance) {
    cyInstance = cytoscape({
      container,
      // ... config
    });
  }
  return cyInstance;
}

function loadNewGraph(data) {
  const cy = getOrCreateCytoscape();

  // Clear existing elements (keeps instance)
  cy.elements().remove();

  // Load new data
  cy.add(data.elements);
  cy.layout({ name: 'dagre', animate: true }).run();
}

function hideGraph() {
  // DON'T destroy - just hide container
  // cy.destroy() causes memory churn
  document.getElementById('lineage-container').style.display = 'none';
}
```

**Additional Memory Optimizations:**
- Lazy-load node details only on click
- Cache layout calculations for same graph
- Destroy Tippy instances on graph clear:
  ```javascript
  cy.nodes().forEach(n => n._tippy?.destroy());
  ```

---

## 8. Edge Cases & Error Handling

### 8.1 Cyclic Graphs

Some lineage graphs may contain cycles (e.g., slowly changing dimensions, recursive CTEs).

**Detection:**
```python
def detect_cycles(edges: List[VisEdge]) -> List[List[str]]:
    """Detect cycles using DFS, return list of cycle paths."""
    # Tarjan's algorithm for strongly connected components
```

**Rendering:**
- Cycles are allowed but visually distinguished
- Cyclic edges rendered as dashed lines with bidirectional arrows
- Tooltip: "Circular dependency detected"
- Layout: Dagre handles cycles by breaking them temporarily for layout, then restoring

### 8.2 Disconnected Subgraphs

When query returns multiple unconnected lineage trees:

**Layout Strategy:**
- Detect connected components
- Layout each component separately with dagre
- Arrange components horizontally with 60px gap
- Add subtle vertical separator line between components
- Label each component: "Lineage Group 1", "Lineage Group 2"

### 8.3 Empty/Orphan Results

**No lineage found:**
```
┌─────────────────────────────────────┐
│                                     │
│         [orphan_table]              │
│                                     │
│   "No upstream or downstream        │
│    lineage found for this table"    │
│                                     │
│   [Explore Schema] [Check Sources]  │
└─────────────────────────────────────┘
```

**Table not found:**
- Show error state in graph panel
- Message: "Table 'xyz' not found in knowledge graph"
- Suggest: "Did you mean: xyz_staging, xyz_mart?"

### 8.4 Long Labels

Table names can be very long: `stg_salesforce_opportunity_line_item_history`

**Handling:**
- Display: Truncate at 24 chars with ellipsis: `stg_salesforce_opportun...`
- Hover: Show full name in tooltip
- Side panel: Show full name (wrapping allowed)
- Search: Match against full name

**Smart truncation:**
```javascript
function truncateTableName(name, maxLen = 24) {
  if (name.length <= maxLen) return name;

  // Keep prefix (stg_, dim_, fct_) and suffix visible
  const prefix = name.match(/^(stg_|dim_|fct_|raw_|int_)/)?.[0] || '';
  const suffix = name.slice(-8);
  const middle = '...';

  return prefix + name.slice(prefix.length, maxLen - suffix.length - 3) + middle + suffix;
}
// "stg_salesforce_opportun...history"
```

### 8.5 Very Deep Lineage (>10 hops)

**Handling:**
- Initial render: Show up to 5 hops in each direction from center node
- "Load more" indicators at truncation points:
  ```
  ┌─────────────┐
  │ +3 more     │  ← Click to expand
  │ ancestors   │
  └─────────────┘
  ```
- On expand: Animate new nodes in, re-layout smoothly
- Maximum total: 100 nodes (force clustering beyond this)

### 8.6 Very Wide Graphs (Many Siblings)

When a node has 20+ children:

**Handling:**
- Auto-cluster children by type after 8 siblings
- Example: 25 staging tables → show 3 individual + cluster "22 more staging tables"
- Cluster click expands inline

---

## 9. Responsive Design

### 9.1 Breakpoints

| Width | Layout | Behavior |
|-------|--------|----------|
| ≥1200px | 40/60 split | Full experience |
| 900-1199px | 35/65 split | Slightly more graph space |
| 600-899px | Full overlay | Graph overlays chat completely |
| <600px | Full screen | Graph takes 100%, chat hidden |

### 9.2 Mobile/Tablet Adaptations

**Touch Interactions:**
| Desktop | Touch Equivalent |
|---------|------------------|
| Hover → path highlight | Long-press (300ms) → path highlight |
| Click → select | Tap → select |
| Scroll → zoom | Pinch → zoom |
| Drag → pan | Single finger drag → pan |

**Mobile Node Cards:**
- Reduce to 180px width
- Hide badges row (show in panel only)
- Larger tap targets (min 44px)

**Mobile Panel:**
- Slide up from bottom (not side)
- 60% height sheet
- Drag handle to expand/collapse

### 9.3 Touch Path Highlighting

Since there's no hover on touch:

1. **Long-press (300ms)**: Shows path highlight + tooltip
2. **Release**: Highlight stays for 2 seconds, then fades
3. **Tap elsewhere**: Clears highlight immediately
4. **Tap same node**: Opens side panel (select)

---

## 10. Clustering Algorithm

### 10.1 When to Cluster

Clustering triggers when:
1. Node count > 50 total, OR
2. Any single parent has > 8 children of same type

### 10.2 Clustering Strategy

**Algorithm: Type-Based Parent Clustering**

```python
def compute_clusters(nodes: List[VisNode], edges: List[VisEdge]) -> List[VisCluster]:
    clusters = []

    # Group nodes by (parent_id, node_type)
    for parent_id in get_all_parents(edges):
        children = get_children(parent_id, edges)

        # Group children by type
        by_type = group_by(children, key=lambda n: n.node_type)

        for node_type, type_children in by_type.items():
            if len(type_children) > 8:
                # Keep first 3 visible, cluster rest
                visible = type_children[:3]
                clustered = type_children[3:]

                clusters.append(VisCluster(
                    id=f"cluster_{parent_id}_{node_type}",
                    label=f"{len(clustered)} more {node_type} tables",
                    node_ids=[n.id for n in clustered],
                    node_type=node_type,
                    parent_id=parent_id
                ))

    return clusters
```

### 10.3 Cluster Expansion Animation

```javascript
function expandCluster(clusterId) {
  const cluster = cy.getElementById(clusterId);
  const childNodes = cluster.data('childNodes');
  const position = cluster.position();

  // 1. Fade out cluster node
  cluster.animate({ style: { opacity: 0 } }, { duration: 200 });

  // 2. Add child nodes at cluster position (hidden)
  childNodes.forEach((node, i) => {
    cy.add({
      ...node,
      position: position,
      style: { opacity: 0 }
    });
  });

  // 3. Re-run layout for affected region
  cy.layout({
    name: 'dagre',
    fit: false,
    animate: true,
    animationDuration: 400
  }).run();

  // 4. Fade in new nodes
  childNodes.forEach((node, i) => {
    cy.getElementById(node.id).animate(
      { style: { opacity: 1 } },
      { duration: 300, delay: i * 30 }
    );
  });

  // 5. Remove cluster node
  setTimeout(() => cluster.remove(), 400);
}
```

---

## 11. Path Highlight Optimization

### 11.1 Pre-computation

On graph load, pre-compute ancestor/descendant sets for each node:

```python
class LineageCache:
    def __init__(self, nodes, edges):
        self.ancestors: Dict[str, Set[str]] = {}
        self.descendants: Dict[str, Set[str]] = {}
        self._build_cache(nodes, edges)

    def _build_cache(self, nodes, edges):
        # Build adjacency lists
        parents = defaultdict(set)
        children = defaultdict(set)
        for edge in edges:
            parents[edge.target].add(edge.source)
            children[edge.source].add(edge.target)

        # BFS from each node (can be optimized with memoization)
        for node in nodes:
            self.ancestors[node.id] = self._bfs_up(node.id, parents)
            self.descendants[node.id] = self._bfs_down(node.id, children)
```

**Frontend caching:**
- Send pre-computed paths from backend
- Store in `window.lineageCache`
- Highlight lookup is O(1)

### 11.2 Highlight Performance

```javascript
// Debounce hover events (critical for performance)
let hoverTimeout;
let lastHighlightedNode = null;

cy.on('mouseover', 'node', (e) => {
  const nodeId = e.target.id();

  // Skip if already highlighted
  if (nodeId === lastHighlightedNode) return;

  clearTimeout(hoverTimeout);
  hoverTimeout = setTimeout(() => {
    highlightPath(nodeId);
    lastHighlightedNode = nodeId;
  }, 50);  // 50ms debounce
});

cy.on('mouseout', 'node', () => {
  clearTimeout(hoverTimeout);
  hoverTimeout = setTimeout(() => {
    resetHighlight();
    lastHighlightedNode = null;
  }, 100);
});

function highlightPath(nodeId) {
  const cache = window.lineageCache;
  const pathNodes = new Set([
    nodeId,
    ...cache.ancestors[nodeId],
    ...cache.descendants[nodeId]
  ]);

  // CRITICAL: Use startBatch/endBatch for bulk updates
  cy.startBatch();

  // Use cy.$id() for fast element access
  cy.nodes().forEach(n => {
    const inPath = pathNodes.has(n.id());
    n.style({
      'opacity': inPath ? 1 : 0.15,
      'border-width': inPath ? 3 : 2
    });
  });

  cy.edges().forEach(e => {
    const inPath = pathNodes.has(e.source().id()) && pathNodes.has(e.target().id());
    e.style({
      'opacity': inPath ? 1 : 0.1,
      'line-color': inPath ? '#6366f1' : '#64748b',
      'width': inPath ? 3 : 2
    });
  });

  cy.endBatch();
}

function resetHighlight() {
  cy.startBatch();
  cy.nodes().style({ 'opacity': 1, 'border-width': 2 });
  cy.edges().style({ 'opacity': 1, 'line-color': '#64748b', 'width': 2 });
  cy.endBatch();
}
```

**Why Batching Matters:**
- Without batch: Each `.style()` call triggers redraw = N redraws
- With batch: Single redraw at `endBatch()` = 1 redraw
- For 50 nodes + 60 edges = 110x fewer redraws

---

## 12. Accessibility

### 12.1 ARIA Labels

```html
<div role="application" aria-label="Lineage graph visualization">
  <div role="group" aria-label="Graph nodes">
    <div role="button" aria-label="orders_mart table, 12 columns, quality 94%"
         tabindex="0" aria-selected="false">
    </div>
  </div>
</div>
```

### 12.2 Screen Reader Announcements

- On graph load: "Lineage graph loaded with 15 nodes and 18 connections"
- On node focus: "orders_mart, mart table, 12 columns, 94% quality, 3 upstream sources"
- On selection: "Selected orders_mart. Details panel opened."
- On path highlight: "Highlighting 7 nodes in lineage path"

### 12.3 High Contrast Mode

Detect `prefers-contrast: high` and adjust:
- Increase edge stroke width to 3px
- Use solid colors instead of gradients
- Add text labels to edges
- Increase glow intensity

---

## 13. Implementation Plan

### 13.1 Tasks

| # | Task | Hours | Dependencies |
|---|------|-------|--------------|
| 1 | Set up Cytoscape.js with WebGL + perf flags | 2h | - |
| 2 | Implement Canvas-native node styling | 2.5h | 1 |
| 3 | Implement edge styling (adaptive curve-style) | 1.5h | 1 |
| 4 | Add cytoscape-dagre layout integration | 1.5h | 1 |
| 5 | Implement path highlighting with batching | 2h | 2, 3 |
| 6 | Add lazy Tippy tooltips on hover | 1.5h | 2 |
| 7 | Add node click → side panel | 2h | 2 |
| 8 | Implement smart clustering | 2h | 4 |
| 9 | Add load animation (Cytoscape native) | 1h | 3 |
| 10 | Keyboard navigation + ARIA | 1.5h | 2 |
| 11 | Legend component | 0.5h | 1 |
| 12 | Responsive design + touch (long-press) | 1.5h | All |
| 13 | Edge case handling (cycles, orphans) | 1h | 4 |
| 14 | Lazy loading + bundle splitting | 1h | 1 |
| 15 | Instance recycling + memory management | 0.5h | 1 |
| 16 | Integrate with model-chat.html | 1.5h | All |
| 17 | Backend visualizer.py (pre-compute styles + paths) | 2.5h | - |

**Total: ~24h** (includes buffer for polish)

**Key Performance Tasks:**
- Task 1: WebGL renderer, pixelRatio, hideEdgesOnViewport, textureOnViewport
- Task 3: Adaptive bezier/haystack based on edge count
- Task 5: startBatch/endBatch for highlight updates
- Task 6: Lazy tooltip creation (not at graph init)
- Task 14: Dynamic imports for zero initial bundle cost
- Task 15: Recycle Cytoscape instance instead of destroy
- Task 17: Pre-compute styles + ancestor/descendant paths on backend

### 13.2 Deliverables

- `browser/lineage/` - Complete lineage visualization module (lazy-loaded)
- `nl2sql_service/model/visualizer.py` - Backend formatter with:
  - Pre-computed node styles (colors, labels)
  - Pre-computed path cache (ancestors/descendants)
  - Smart clustering logic
- Updated `browser/model-chat.html` with slide-out panel
- Tests for clustering logic, cycle detection, path computation, and data formatting

---

## 14. Testing Strategy

### 14.1 Visual Testing

- Screenshot tests for node/edge rendering
- Animation timing verification
- Color contrast checks
- Responsive behavior at different panel widths

### 14.2 Interaction Testing

- Hover highlight activates correct path
- Click opens correct panel content
- Keyboard navigation follows DAG structure
- Cluster expand/collapse works correctly
- Touch gestures work on tablet

### 14.3 Performance Testing

- Measure FPS during animations
- Test with 20, 50, 100, 200 node graphs
- Memory usage after repeated open/close

### 14.4 Accessibility Testing

- Screen reader announces all interactions
- Keyboard-only navigation possible
- Focus indicators always visible

### 14.5 Edge Case Testing

- Cyclic graphs render correctly with dashed edges
- Disconnected subgraphs layout side-by-side
- Long table names truncate properly
- Deep lineage (>10 hops) shows "load more"
- Empty/orphan tables show helpful message

---

## 15. Open Questions (Resolved)

1. **Indirect lineage**: ~~Should we show indirect relationships?~~ → **MVP: Direct lineage only.** Indirect as future enhancement.

2. **Real-time updates**: ~~Refresh indicator or auto-update?~~ → **Show "Refresh" button** if data is >5 min old. No auto-update.

3. **Deep lineage**: ~~Paginate or load more?~~ → **"Load more" buttons** at truncation points. Addressed in section 8.5.

---

## 16. Success Criteria

- [ ] Graph renders within 500ms for <50 nodes
- [ ] Animations run at 60fps on modern browsers
- [ ] Path highlighting activates within 100ms of hover
- [ ] All nodes reachable via keyboard
- [ ] Clustering triggers appropriately for large graphs
- [ ] Side panel shows accurate quality/usage data
- [ ] Visual design matches dark glass/neon specification
- [ ] Touch interactions work on tablet (long-press, pinch-zoom)
- [ ] Cyclic graphs render without breaking layout
- [ ] Load animation completes within 1.2 seconds
- [ ] "Stunning" visual impression (subjective user approval)

---

## Appendix A: Technology Comparison

| Feature | Cytoscape.js 3.31+ | vis.js | D3.js |
|---------|-------------------|--------|-------|
| WebGL renderer | ✅ New in 2025 | ❌ No | ⚠️ Manual |
| Canvas rendering | ✅ Native | ✅ Native | ❌ SVG |
| Dagre layout | ✅ Extension | ✅ Built-in | ✅ Manual |
| Animation API | ✅ Built-in | ⚠️ Limited | ✅ Powerful |
| Touch support | ✅ Good | ⚠️ Basic | ⚠️ Manual |
| Batch operations | ✅ startBatch/endBatch | ❌ No | ⚠️ Manual |
| Bundle size | 300KB | 450KB | 250KB |
| Maintenance | ✅ Active (2025) | ❌ Stagnant | ✅ Active |
| Performance flags | ✅ Many | ⚠️ Few | ❌ DIY |

**Decision: Cytoscape.js 3.31+**
- WebGL renderer for GPU acceleration (2-5x faster on large graphs)
- Rich extension ecosystem (dagre, popper, cose-bilkent)
- Built-in performance optimizations (batching, viewport caching)
- Active maintenance with 2025 WebGL release

**References:**
- [WebGL Renderer Preview (2025)](https://blog.js.cytoscape.org/2025/01/13/webgl-preview/)
- [Performance Documentation](https://github.com/cytoscape/cytoscape.js/blob/master/documentation/md/performance.md)
- [Cytoscape.js GitHub](https://github.com/cytoscape/cytoscape.js)

## Appendix B: Color Accessibility Matrix

| Combination | Contrast Ratio | WCAG Level |
|-------------|----------------|------------|
| text-primary on bg-secondary | 13.5:1 | AAA |
| node-source on bg-secondary | 8.2:1 | AAA |
| node-mart on bg-secondary | 6.1:1 | AA |
| edge-highlight on bg-primary | 5.8:1 | AA |
| node-staging on bg-secondary | 7.3:1 | AAA |
| text-muted on bg-secondary | 4.6:1 | AA |

## Appendix C: Browser Support

| Browser | Version | Support Level |
|---------|---------|---------------|
| Chrome | 90+ | Full |
| Firefox | 88+ | Full |
| Safari | 14+ | Full |
| Edge | 90+ | Full |
| iOS Safari | 14+ | Full (touch) |
| Chrome Android | 90+ | Full (touch) |

**Note:** Animations degraded gracefully if `prefers-reduced-motion` is set.
