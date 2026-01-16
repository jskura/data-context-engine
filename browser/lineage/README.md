# Lineage Visualization Module

High-performance data lineage visualization using Cytoscape.js with WebGL acceleration.

## Features

- **WebGL Rendering**: GPU-accelerated rendering for graphs with 50+ nodes
- **Dark Glass Theme**: Stunning neon-accented dark theme
- **Canvas-Native Styling**: Pre-computed styles for optimal performance
- **Lazy Loading**: Dynamic imports for zero initial bundle cost
- **Batched Operations**: Efficient path highlighting with batch updates
- **Accessible**: Full keyboard navigation and ARIA support
- **Instance Recycling**: Memory-efficient singleton pattern

## Files

| File | Purpose |
|------|---------|
| `index.js` | Main entry point and public API |
| `lineage-graph.js` | Cytoscape.js setup and event handlers |
| `lineage-panel.js` | Side panel component for node details |
| `lineage-styles.css` | Dark glass theme and CSS variables |

## Usage

```javascript
import { createLineageVisualization } from './lineage/index.js';

const viz = await createLineageVisualization({
  container: document.getElementById('lineage-root'),
  data: lineageData,  // From backend visualizer.py
  onNodeClick: (node) => console.log('Clicked:', node),
  onError: (error) => console.error(error)
});

// API methods
viz.fit();          // Fit graph to view
viz.zoomIn();       // Zoom in
viz.zoomOut();      // Zoom out
viz.resetZoom();    // Reset to fit view
viz.selectNode(id); // Select and center on node
viz.openPanel();    // Open details panel
viz.closePanel();   // Close details panel
viz.destroy();      // Clean up
```

## Data Format

The visualization expects data from `nl2sql_service/model/visualizer.py`:

```javascript
{
  nodes: [
    {
      data: {
        id: 'node_1',
        label: 'orders',
        displayLabel: 'orders',
        nodeType: 'table',
        bgColor: 'rgba(34, 211, 238, 0.15)',
        accentColor: '#22d3ee',
        // Optional metadata
        columnCount: 15,
        rowCount: 1000000,
        qualityScore: 95,
        freshnessHours: 2
      }
    }
  ],
  edges: [
    {
      data: {
        id: 'e1',
        source: 'node_1',
        target: 'node_2',
        edgeType: 'derives_from'
      }
    }
  ],
  pathCache: {
    'node_1': {
      ancestors: ['node_0'],
      descendants: ['node_2', 'node_3']
    }
  },
  totalNodeCount: 25,
  useWebGL: false,  // Backend recommends based on node count
  layoutHint: 'TB'  // Top-to-bottom dagre layout
}
```

## Keyboard Navigation

| Key | Action |
|-----|--------|
| Arrow Up | Navigate to parent node |
| Arrow Down | Navigate to child node |
| Arrow Left/Right | Navigate to sibling |
| Enter | Open node details |
| Escape | Deselect / close panel |

## Performance Considerations

1. **WebGL Mode**: Automatically enabled for 50+ nodes
2. **Curve Style**: Bezier for <100 edges, haystack for larger graphs
3. **Hide Edges on Viewport**: Edges hidden during pan/zoom for 500+ nodes
4. **Lazy Tooltips**: Tippy instances created on first hover, not initialization
5. **Batch Updates**: All highlight operations wrapped in `startBatch()/endBatch()`

## CSS Variables

Override theme colors via CSS variables:

```css
:root {
  --lineage-bg-primary: #0f172a;
  --lineage-color-table: #22d3ee;
  --lineage-color-model: #34d399;
  /* See lineage-styles.css for full list */
}
```

## Browser Support

- Chrome 90+
- Firefox 88+
- Safari 14+
- Edge 90+

Requires ES modules support for dynamic imports.

## Reference

Technical Design Document: `docs/tdd/PHASE_19_2_LINEAGE_VISUALIZATION_TDD.md`
