/**
 * Walkthrough Graph - Cytoscape.js visualization for the concept demo
 *
 * This module handles the graph rendering and animations for the walkthrough.
 * It supports:
 * - Layer-based node filtering
 * - Edge type filtering
 * - Path highlighting
 * - Smooth transitions between states
 */

// =============================================================================
// Module State
// =============================================================================

let cyInstance = null;
let isInitialized = false;

// Layer colors
const LAYER_COLORS = {
  physical: { bg: 'rgba(34, 211, 238, 0.15)', border: '#22d3ee', text: '#e0f2fe' },
  logical: { bg: 'rgba(244, 114, 182, 0.15)', border: '#f472b6', text: '#fce7f3' },
  semantic: { bg: 'rgba(167, 139, 250, 0.15)', border: '#a78bfa', text: '#ede9fe' },
  business: { bg: 'rgba(251, 191, 36, 0.15)', border: '#fbbf24', text: '#fef3c7' }
};

// Edge colors by type
const EDGE_COLORS = {
  lineage: { color: '#64748b', style: 'solid' },
  semantic: { color: '#a78bfa', style: 'solid' },
  usage: { color: '#22d3ee', style: 'dashed' }
};

// =============================================================================
// Initialization
// =============================================================================

/**
 * Initialize the Cytoscape graph
 * @param {HTMLElement} container - The container element
 * @param {Array} nodes - Node data from GRAPH_NODES
 * @param {Array} edges - Edge data from GRAPH_EDGES
 */
async function initWalkthroughGraph(container, nodes, edges) {
  // Lazy load Cytoscape
  const cytoscape = (await import('https://esm.sh/cytoscape@3.31.0')).default;

  // Load dagre for layout
  const cytoscapeDagre = (await import('https://esm.sh/cytoscape-dagre@2.5.0')).default;
  if (!isInitialized) {
    cytoscape.use(cytoscapeDagre);
    isInitialized = true;
  }

  // Transform nodes for Cytoscape
  const cyNodes = nodes.map(n => ({
    data: {
      id: n.id,
      label: n.label,
      layer: n.layer,
      nodeType: n.nodeType,
      bgColor: LAYER_COLORS[n.layer]?.bg || 'rgba(100, 116, 139, 0.15)',
      borderColor: LAYER_COLORS[n.layer]?.border || '#64748b',
      textColor: LAYER_COLORS[n.layer]?.text || '#f1f5f9'
    }
  }));

  // Transform edges for Cytoscape
  const cyEdges = edges.map((e, i) => ({
    data: {
      id: `edge-${i}`,
      source: e.source,
      target: e.target,
      edgeType: e.edgeType,
      relationshipType: e.relationshipType,
      lineColor: EDGE_COLORS[e.edgeType]?.color || '#64748b',
      lineStyle: EDGE_COLORS[e.edgeType]?.style || 'solid'
    }
  }));

  // Create or recycle instance
  if (cyInstance) {
    cyInstance.elements().remove();
  } else {
    cyInstance = cytoscape({
      container: container,
      renderer: { name: 'canvas' },
      pixelRatio: 1,
      minZoom: 0.3,
      maxZoom: 2.5,
      userZoomingEnabled: true,
      userPanningEnabled: true,
      boxSelectionEnabled: false,
      styleEnabled: true,
      layout: { name: 'preset' }
    });
  }

  // Apply stylesheet
  cyInstance.style(getStylesheet());

  // Add elements
  cyInstance.add([...cyNodes, ...cyEdges]);

  // Run initial layout
  await runLayout();

  return cyInstance;
}

// =============================================================================
// Stylesheet
// =============================================================================

function getStylesheet() {
  return [
    // Node base style
    {
      selector: 'node',
      style: {
        'shape': 'round-rectangle',
        'width': 140,
        'height': 50,
        'background-color': 'data(bgColor)',
        'border-color': 'data(borderColor)',
        'border-width': 2,
        'label': 'data(label)',
        'text-wrap': 'ellipsis',
        'text-max-width': 120,
        'text-valign': 'center',
        'text-halign': 'center',
        'font-size': 11,
        'font-family': 'Inter, system-ui, sans-serif',
        'font-weight': 500,
        'color': 'data(textColor)',
        'min-zoomed-font-size': 8,
        'transition-property': 'opacity, border-width, background-color',
        'transition-duration': '0.3s',
        'transition-timing-function': 'ease-out'
      }
    },

    // Business layer (glossary terms) - different shape
    {
      selector: 'node[layer="business"]',
      style: {
        'shape': 'ellipse',
        'width': 120,
        'height': 45
      }
    },

    // Semantic layer (metrics) - different shape
    {
      selector: 'node[layer="semantic"]',
      style: {
        'shape': 'diamond',
        'width': 100,
        'height': 60
      }
    },

    // Edge base style
    {
      selector: 'edge',
      style: {
        'width': 1.5,
        'line-color': 'data(lineColor)',
        'line-style': 'data(lineStyle)',
        'curve-style': 'bezier',
        'target-arrow-shape': 'triangle',
        'target-arrow-color': 'data(lineColor)',
        'arrow-scale': 0.8,
        'opacity': 0.6,
        'transition-property': 'opacity, width, line-color',
        'transition-duration': '0.3s',
        'transition-timing-function': 'ease-out'
      }
    },

    // Hidden state
    {
      selector: '.hidden',
      style: {
        'opacity': 0,
        'visibility': 'hidden'
      }
    },

    // Dimmed state
    {
      selector: '.dimmed',
      style: {
        'opacity': 0.15
      }
    },

    // Highlighted node
    {
      selector: 'node.highlighted',
      style: {
        'border-width': 4,
        'opacity': 1,
        'z-index': 100
      }
    },

    // Highlighted edge
    {
      selector: 'edge.highlighted',
      style: {
        'width': 3,
        'opacity': 1,
        'z-index': 99
      }
    },

    // Selected node
    {
      selector: 'node:selected',
      style: {
        'border-width': 4,
        'border-color': '#6366f1',
        'z-index': 101
      }
    },

    // Path animation class
    {
      selector: '.path-animate',
      style: {
        'border-width': 4,
        'opacity': 1
      }
    }
  ];
}

// =============================================================================
// Layout
// =============================================================================

async function runLayout(options = {}) {
  return new Promise((resolve) => {
    const layout = cyInstance.layout({
      name: 'dagre',
      rankDir: 'TB',
      ranksep: 60,
      nodesep: 30,
      rankSep: 60,
      nodeSep: 30,
      padding: 50,
      animate: true,
      animationDuration: 500,
      animationEasing: 'ease-out',
      fit: true,
      ...options,
      stop: resolve
    });
    layout.run();
  });
}

// =============================================================================
// Graph State Management
// =============================================================================

/**
 * Apply a graph state from step definition
 * @param {Object} state - The graphState object from a step
 */
async function applyGraphState(state) {
  if (!cyInstance) return;

  cyInstance.startBatch();

  // Reset all elements
  cyInstance.elements().removeClass('hidden dimmed highlighted path-animate');

  // Handle node visibility
  if (state.showNodes === 'all') {
    cyInstance.nodes().removeClass('hidden');
  } else if (Array.isArray(state.showNodes)) {
    cyInstance.nodes().addClass('hidden');
    state.showNodes.forEach(id => {
      cyInstance.getElementById(id).removeClass('hidden');
    });
  }

  // Handle edge visibility
  if (state.showEdges === 'all') {
    cyInstance.edges().removeClass('hidden');
  } else if (state.showEdges === '' || !state.showEdges || state.showEdges.length === 0) {
    cyInstance.edges().addClass('hidden');
  } else if (typeof state.showEdges === 'string') {
    // Filter by edge type
    cyInstance.edges().addClass('hidden');
    cyInstance.edges(`[edgeType="${state.showEdges}"]`).removeClass('hidden');
  }

  // Handle node highlighting
  if (state.highlightNodes && state.highlightNodes.length > 0) {
    // Dim non-highlighted nodes
    cyInstance.nodes().addClass('dimmed');
    state.highlightNodes.forEach(id => {
      cyInstance.getElementById(id).removeClass('dimmed').addClass('highlighted');
    });
  }

  // Handle layer highlighting
  if (state.highlightLayer) {
    cyInstance.nodes().addClass('dimmed');
    cyInstance.nodes(`[layer="${state.highlightLayer}"]`).removeClass('dimmed').addClass('highlighted');
  }

  cyInstance.endBatch();

  // Handle centering
  if (state.centerOn) {
    const node = cyInstance.getElementById(state.centerOn);
    if (node && node.length > 0) {
      cyInstance.animate({
        center: { eles: node },
        zoom: state.zoom || 1,
        duration: 500,
        easing: 'ease-out'
      });
    }
  } else if (state.zoom) {
    cyInstance.animate({
      fit: { eles: cyInstance.elements(':visible'), padding: 50 },
      duration: 500,
      easing: 'ease-out'
    });
    // Then adjust zoom
    setTimeout(() => {
      cyInstance.animate({
        zoom: state.zoom,
        duration: 300,
        easing: 'ease-out'
      });
    }, 500);
  }

  // Handle path animation
  if (state.animatePath && state.animatePath.length > 0) {
    animatePath(state.animatePath);
  }
}

/**
 * Animate a path through nodes
 * @param {Array} nodeIds - Ordered array of node IDs to animate through
 */
async function animatePath(nodeIds) {
  // Reset
  cyInstance.nodes().removeClass('path-animate');

  // Animate each node in sequence
  for (let i = 0; i < nodeIds.length; i++) {
    await new Promise(resolve => {
      setTimeout(() => {
        const node = cyInstance.getElementById(nodeIds[i]);
        if (node && node.length > 0) {
          node.addClass('path-animate');

          // Also highlight edges between consecutive nodes
          if (i > 0) {
            const prevId = nodeIds[i - 1];
            const edges = cyInstance.edges().filter(e =>
              (e.source().id() === prevId && e.target().id() === nodeIds[i]) ||
              (e.source().id() === nodeIds[i] && e.target().id() === prevId)
            );
            edges.addClass('highlighted');
          }
        }
        resolve();
      }, 300);
    });
  }
}

// =============================================================================
// Public API
// =============================================================================

function fitGraph() {
  cyInstance?.fit(50);
}

function zoomIn() {
  const zoom = cyInstance?.zoom() || 1;
  cyInstance?.animate({
    zoom: Math.min(zoom * 1.3, 2.5),
    duration: 200
  });
}

function zoomOut() {
  const zoom = cyInstance?.zoom() || 1;
  cyInstance?.animate({
    zoom: Math.max(zoom / 1.3, 0.3),
    duration: 200
  });
}

function selectNode(nodeId) {
  cyInstance?.nodes().unselect();
  const node = cyInstance?.getElementById(nodeId);
  if (node && node.length > 0) {
    node.select();
    cyInstance.animate({
      center: { eles: node },
      duration: 300
    });
  }
  return node?.data();
}

function getNodeData(nodeId) {
  const node = cyInstance?.getElementById(nodeId);
  return node?.data();
}

function onNodeClick(callback) {
  cyInstance?.on('tap', 'node', (e) => {
    callback(e.target.data());
  });
}

function onBackgroundClick(callback) {
  cyInstance?.on('tap', (e) => {
    if (e.target === cyInstance) {
      callback();
    }
  });
}

function getCytoscape() {
  return cyInstance;
}

// =============================================================================
// Export to window
// =============================================================================

window.WalkthroughGraph = {
  init: initWalkthroughGraph,
  applyState: applyGraphState,
  animatePath,
  fitGraph,
  zoomIn,
  zoomOut,
  selectNode,
  getNodeData,
  onNodeClick,
  onBackgroundClick,
  getCytoscape
};
