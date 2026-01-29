# Walkthrough Module

Interactive guided tour demonstrating the Data Context Engine concept.

## Overview

This module provides a 12-step narrative walkthrough that explains:
1. The problem of ambiguous business terms
2. How data sources are connected
3. The four-layer knowledge graph architecture
4. Different relationship types (lineage, semantic, usage)
5. How NL2SQL queries traverse the graph
6. Business impact and ROI

## Files

| File | Purpose |
|------|---------|
| `walkthrough.js` | Alpine.js main controller |
| `walkthrough-graph.js` | Cytoscape.js graph visualization |
| `walkthrough-steps.js` | 12 step definitions with content and graph states |

## Usage

The walkthrough is accessed via `/demo-walkthrough.html`.

### Modes

- **Guided Tour**: Step-by-step narrative with automated graph transitions
- **Explore**: Free-form graph exploration with node details on click

### Keyboard Navigation

- `→` or `Space`: Next step
- `←`: Previous step
- Click step dots to jump to any step

## Step Structure

Each step in `walkthrough-steps.js` defines:

```javascript
{
  id: 'unique-id',
  title: 'Step Title',
  layer: 'physical|logical|semantic|business|all',
  layerLabel: 'Display Label',
  content: 'HTML content for tour panel',
  graphState: {
    showNodes: ['node1', 'node2'] | 'all',
    highlightNodes: ['node1'],
    showEdges: 'lineage' | 'semantic' | 'usage' | 'all' | [],
    centerOn: 'nodeId',
    zoom: 0.8,
    highlightLayer: 'physical',
    animatePath: ['node1', 'node2', 'node3']
  }
}
```

## Graph State Options

| Option | Type | Description |
|--------|------|-------------|
| `showNodes` | Array or `'all'` | Which nodes to display |
| `highlightNodes` | Array | Nodes to highlight (others dim) |
| `showEdges` | String or Array | Filter edges by type |
| `centerOn` | String | Node ID to center on |
| `zoom` | Number | Zoom level (0.3 - 2.5) |
| `highlightLayer` | String | Highlight all nodes in a layer |
| `animatePath` | Array | Animate traversal through nodes |

## Dependencies

- Cytoscape.js (loaded from esm.sh)
- cytoscape-dagre (layout)
- GSAP (animations)
- Alpine.js (reactivity)
- Tailwind CSS (styling)

## Layer Colors

| Layer | Color | Hex |
|-------|-------|-----|
| Physical | Cyan | `#22d3ee` |
| Logical | Pink | `#f472b6` |
| Semantic | Purple | `#a78bfa` |
| Business | Amber | `#fbbf24` |

## Customization

To add or modify steps:
1. Edit `walkthrough-steps.js`
2. Add new step objects to the `WALKTHROUGH_STEPS` array
3. Define graph state for each step
4. Write HTML content for the tour panel

## Related Files

- `/shared/mock-data.js` - Graph data and business terms
- `/demo-walkthrough.html` - Main HTML page
