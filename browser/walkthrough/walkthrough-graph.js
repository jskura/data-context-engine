/**
 * Walkthrough Graph - Cytoscape.js visualization for the concept demo
 *
 * Features:
 * - 3D-like convex node styling with gradients
 * - Layer-based node filtering
 * - Edge type filtering with weight visualization
 * - Path highlighting with role-based context
 * - Interactive tooltips on click
 * - Smooth transitions between states
 */

// =============================================================================
// Module State
// =============================================================================

let cyInstance = null;
let isInitialized = false;
let currentRole = 'SALES';
let onNodeClickCallback = null;
let onEdgeClickCallback = null;

// Layer colors - richer gradients for 3D effect
const LAYER_COLORS = {
  physical: {
    bg: '#0e4a5c',
    bgLight: '#1a6b80',
    border: '#22d3ee',
    glow: 'rgba(34, 211, 238, 0.4)',
    text: '#e0f2fe'
  },
  logical: {
    bg: '#5c1a4a',
    bgLight: '#803366',
    border: '#f472b6',
    glow: 'rgba(244, 114, 182, 0.4)',
    text: '#fce7f3'
  },
  semantic: {
    bg: '#3d2a6b',
    bgLight: '#5a3d99',
    border: '#a78bfa',
    glow: 'rgba(167, 139, 250, 0.4)',
    text: '#ede9fe'
  },
  business: {
    bg: '#5c4a0e',
    bgLight: '#806b1a',
    border: '#fbbf24',
    glow: 'rgba(251, 191, 36, 0.4)',
    text: '#fef3c7'
  }
};

// Edge colors by type with weight support
const EDGE_COLORS = {
  lineage: { color: '#64748b', colorStrong: '#94a3b8', style: 'solid' },
  semantic: { color: '#a78bfa', colorStrong: '#c4b5fd', style: 'solid' },
  usage: { color: '#22d3ee', colorStrong: '#67e8f9', style: 'dashed' }
};

// Role-based edge weight modifiers (how important each edge type is to each role)
const ROLE_EDGE_WEIGHTS = {
  FINANCE: { lineage: 1.2, semantic: 1.5, usage: 0.8 },
  SALES: { lineage: 0.8, semantic: 1.0, usage: 1.5 },
  PRODUCT: { lineage: 1.0, semantic: 0.9, usage: 1.4 },
  OPERATIONS: { lineage: 1.1, semantic: 1.0, usage: 1.2 }
};

// =============================================================================
// Initialization
// =============================================================================

async function initWalkthroughGraph(container, nodes, edges) {
  console.log('[WalkthroughGraph] Initializing with', nodes?.length, 'nodes,', edges?.length, 'edges');

  const cytoscape = (await import('https://esm.sh/cytoscape@3.31.0')).default;
  const cytoscapeDagre = (await import('https://esm.sh/cytoscape-dagre@2.5.0')).default;

  if (!isInitialized) {
    cytoscape.use(cytoscapeDagre);
    isInitialized = true;
  }

  // Transform nodes with enhanced visual data
  const cyNodes = nodes.map(n => {
    const colors = LAYER_COLORS[n.layer] || LAYER_COLORS.physical;
    return {
      data: {
        id: n.id,
        label: n.label,
        layer: n.layer,
        nodeType: n.nodeType,
        bgColor: colors.bg,
        bgColorLight: colors.bgLight,
        borderColor: colors.border,
        glowColor: colors.glow,
        textColor: colors.text
      }
    };
  });

  console.log('[WalkthroughGraph] Transformed cyNodes:', cyNodes.length, 'Sample:', cyNodes[0]);

  // Transform edges with weight data
  const cyEdges = edges.map((e, i) => {
    const baseWeight = e.confidence || 0.7;
    return {
      data: {
        id: `edge-${i}`,
        source: e.source,
        target: e.target,
        edgeType: e.edgeType,
        relationshipType: e.relationshipType,
        baseWeight: baseWeight,
        lineColor: EDGE_COLORS[e.edgeType]?.color || '#64748b',
        lineColorStrong: EDGE_COLORS[e.edgeType]?.colorStrong || '#94a3b8',
        lineStyle: EDGE_COLORS[e.edgeType]?.style || 'solid'
      }
    };
  });

  if (cyInstance) {
    cyInstance.elements().remove();
  } else {
    cyInstance = cytoscape({
      container: container,
      renderer: { name: 'canvas' },
      pixelRatio: window.devicePixelRatio > 1 ? 1.5 : 1,
      minZoom: 0.3,
      maxZoom: 2.5,
      userZoomingEnabled: true,
      userPanningEnabled: true,
      boxSelectionEnabled: false,
      styleEnabled: true,
      layout: { name: 'preset' }
    });

    setupEventHandlers();
  }

  cyInstance.style(getStylesheet());
  cyInstance.add([...cyNodes, ...cyEdges]);
  console.log('[WalkthroughGraph] Added elements to graph. Nodes:', cyInstance.nodes().length, 'Edges:', cyInstance.edges().length);

  await runLayout();

  console.log('[WalkthroughGraph] Initialization complete');
  return cyInstance;
}

// =============================================================================
// Enhanced Stylesheet - 3D Convex Nodes
// =============================================================================

function getStylesheet() {
  return [
    // ===================
    // NODE STYLES - 3D Convex Effect
    // ===================
    {
      selector: 'node',
      style: {
        // Shape and size
        'shape': 'round-rectangle',
        'width': 150,
        'height': 55,

        // Solid background (simpler than gradient for now)
        'background-color': 'data(bgColor)',

        // Glowing border
        'border-color': 'data(borderColor)',
        'border-width': 2,
        'border-opacity': 0.9,

        // Text
        'label': 'data(label)',
        'text-wrap': 'ellipsis',
        'text-max-width': 130,
        'text-valign': 'center',
        'text-halign': 'center',
        'font-size': 12,
        'font-family': 'Inter, system-ui, sans-serif',
        'font-weight': 600,
        'color': 'data(textColor)',
        'text-outline-color': 'data(bgColor)',
        'text-outline-width': 1,
        'text-outline-opacity': 0.5,
        'min-zoomed-font-size': 8,

        // Shadow for depth (via overlay)
        'overlay-padding': 6,
        'overlay-opacity': 0,

        // Transitions
        'transition-property': 'opacity, border-width, border-color',
        'transition-duration': '0.3s',
        'transition-timing-function': 'ease-out'
      }
    },

    // Physical layer - tables
    {
      selector: 'node[layer="physical"]',
      style: {
        'shape': 'round-rectangle'
      }
    },

    // Logical layer - models (hexagon-like)
    {
      selector: 'node[layer="logical"]',
      style: {
        'shape': 'round-rectangle',
        'width': 145,
        'height': 52
      }
    },

    // Semantic layer - metrics (diamond with soft corners)
    {
      selector: 'node[layer="semantic"]',
      style: {
        'shape': 'diamond',
        'width': 120,
        'height': 70,
        'corner-radius': 0
      }
    },

    // Business layer - glossary terms (pill shape)
    {
      selector: 'node[layer="business"]',
      style: {
        'shape': 'ellipse',
        'width': 130,
        'height': 50
      }
    },

    // ===================
    // EDGE STYLES - Weighted and Interactive
    // ===================
    {
      selector: 'edge',
      style: {
        'width': 2,
        'line-color': 'data(lineColor)',
        'line-style': 'data(lineStyle)',
        'curve-style': 'bezier',
        'target-arrow-shape': 'triangle',
        'target-arrow-color': 'data(lineColor)',
        'arrow-scale': 0.9,
        'opacity': 0.5,
        'line-cap': 'round',
        'transition-property': 'opacity, width, line-color',
        'transition-duration': '0.3s',
        'transition-timing-function': 'ease-out'
      }
    },

    // Weighted edges (usage type shows strength)
    {
      selector: 'edge[edgeType="usage"]',
      style: {
        'line-style': 'dashed',
        'line-dash-pattern': [8, 4],
        'opacity': 0.6
      }
    },

    // Strong weight edges
    {
      selector: 'edge.strong-weight',
      style: {
        'width': 4,
        'opacity': 0.8,
        'line-color': 'data(lineColorStrong)'
      }
    },

    // Medium weight edges
    {
      selector: 'edge.medium-weight',
      style: {
        'width': 2.5,
        'opacity': 0.6
      }
    },

    // Weak weight edges
    {
      selector: 'edge.weak-weight',
      style: {
        'width': 1.5,
        'opacity': 0.35
      }
    },

    // ===================
    // STATE CLASSES
    // ===================
    {
      selector: '.hidden',
      style: {
        'opacity': 0,
        'visibility': 'hidden'
      }
    },

    {
      selector: '.dimmed',
      style: {
        'opacity': 0.12
      }
    },

    // Highlighted node - glow effect
    {
      selector: 'node.highlighted',
      style: {
        'border-width': 3,
        'opacity': 1,
        'z-index': 100,
        'overlay-color': 'data(borderColor)',
        'overlay-opacity': 0.15,
        'overlay-padding': 8
      }
    },

    // Highlighted edge
    {
      selector: 'edge.highlighted',
      style: {
        'width': 4,
        'opacity': 1,
        'z-index': 99,
        'line-color': 'data(lineColorStrong)',
        'target-arrow-color': 'data(lineColorStrong)'
      }
    },

    // Selected node
    {
      selector: 'node:selected',
      style: {
        'border-width': 4,
        'border-color': '#818cf8',
        'z-index': 101,
        'overlay-color': '#818cf8',
        'overlay-opacity': 0.2,
        'overlay-padding': 10
      }
    },

    // Path animation
    {
      selector: '.path-animate',
      style: {
        'border-width': 4,
        'opacity': 1,
        'overlay-color': 'data(borderColor)',
        'overlay-opacity': 0.25,
        'overlay-padding': 12
      }
    },

    // Hover effect (handled via events, but base style)
    {
      selector: 'node.hover',
      style: {
        'border-width': 3,
        'overlay-opacity': 0.1
      }
    },

    {
      selector: 'edge.hover',
      style: {
        'width': 3,
        'opacity': 0.9
      }
    }
  ];
}

// =============================================================================
// Layout
// =============================================================================

async function runLayout(options = {}) {
  return new Promise((resolve) => {
    const visibleNodes = cyInstance.nodes().not('.hidden');
    console.log('[WalkthroughGraph] runLayout: visible nodes =', visibleNodes.length);

    if (visibleNodes.length === 0) {
      console.warn('[WalkthroughGraph] runLayout: No visible nodes, skipping layout');
      resolve();
      return;
    }

    try {
      const layout = cyInstance.layout({
        name: 'dagre',
        rankDir: 'TB',
        ranksep: 70,
        nodesep: 40,
        rankSep: 70,
        nodeSep: 40,
        padding: 60,
        animate: true,
        animationDuration: 500,
        animationEasing: 'ease-out',
        fit: true,
        ...options,
        stop: () => {
          // Log node positions after layout
          const sample = visibleNodes.first();
          console.log('[WalkthroughGraph] Layout complete. Sample node position:', sample.id(), sample.position());
          resolve();
        }
      });

      layout.run();
    } catch (error) {
      console.error('[WalkthroughGraph] Layout error:', error);
      resolve();
    }
  });
}

// =============================================================================
// Event Handlers
// =============================================================================

function setupEventHandlers() {
  // Node click
  cyInstance.on('tap', 'node', (e) => {
    const node = e.target;
    if (onNodeClickCallback) {
      onNodeClickCallback(node.data(), node);
    }
  });

  // Edge click
  cyInstance.on('tap', 'edge', (e) => {
    const edge = e.target;
    if (onEdgeClickCallback) {
      onEdgeClickCallback(edge.data(), edge);
    }
  });

  // Hover effects
  cyInstance.on('mouseover', 'node', (e) => {
    e.target.addClass('hover');
  });

  cyInstance.on('mouseout', 'node', (e) => {
    e.target.removeClass('hover');
  });

  cyInstance.on('mouseover', 'edge', (e) => {
    e.target.addClass('hover');
  });

  cyInstance.on('mouseout', 'edge', (e) => {
    e.target.removeClass('hover');
  });

  // Background click
  cyInstance.on('tap', (e) => {
    if (e.target === cyInstance) {
      cyInstance.nodes().unselect();
    }
  });
}

// =============================================================================
// Graph State Management - Fixed autofit
// =============================================================================

async function applyGraphState(state) {
  console.log('[WalkthroughGraph] applyGraphState called with:', JSON.stringify(state, null, 2));

  if (!cyInstance) {
    console.error('[WalkthroughGraph] No cyInstance!');
    return;
  }

  console.log('[WalkthroughGraph] Total nodes in graph:', cyInstance.nodes().length);

  cyInstance.startBatch();

  // Reset all elements
  cyInstance.elements().removeClass('hidden dimmed highlighted path-animate strong-weight medium-weight weak-weight');

  // Handle node visibility
  if (state.showNodes === 'all') {
    console.log('[WalkthroughGraph] Showing ALL nodes');
    cyInstance.nodes().removeClass('hidden');
  } else if (Array.isArray(state.showNodes)) {
    console.log('[WalkthroughGraph] Showing specific nodes:', state.showNodes);
    cyInstance.nodes().addClass('hidden');
    let foundCount = 0;
    state.showNodes.forEach(id => {
      const node = cyInstance.getElementById(id);
      if (node.length > 0) {
        node.removeClass('hidden');
        foundCount++;
      } else {
        console.warn('[WalkthroughGraph] Node not found:', id);
      }
    });
    console.log('[WalkthroughGraph] Found', foundCount, 'of', state.showNodes.length, 'nodes');
  }

  // Handle edge visibility
  if (state.showEdges === 'all') {
    cyInstance.edges().removeClass('hidden');
  } else if (state.showEdges === '' || !state.showEdges || state.showEdges.length === 0) {
    cyInstance.edges().addClass('hidden');
  } else if (typeof state.showEdges === 'string') {
    cyInstance.edges().addClass('hidden');
    cyInstance.edges(`[edgeType="${state.showEdges}"]`).removeClass('hidden');
  }

  // Handle node highlighting
  if (state.highlightNodes && state.highlightNodes.length > 0) {
    cyInstance.nodes().addClass('dimmed');
    state.highlightNodes.forEach(id => {
      const node = cyInstance.getElementById(id);
      if (node.length > 0) {
        node.removeClass('dimmed').addClass('highlighted');
      }
    });
  }

  // Handle layer highlighting
  if (state.highlightLayer) {
    cyInstance.nodes().addClass('dimmed');
    cyInstance.nodes(`[layer="${state.highlightLayer}"]`).removeClass('dimmed').addClass('highlighted');
  }

  // Apply edge weights based on role
  if (state.showEdgeWeights) {
    applyEdgeWeights();
  }

  cyInstance.endBatch();

  // Run layout if needed for newly visible nodes
  const visibleNodes = cyInstance.nodes().not('.hidden');
  console.log('[WalkthroughGraph] After state applied, visible nodes:', visibleNodes.length, visibleNodes.map(n => n.id()));

  if (visibleNodes.length > 0) {
    // Always fit to visible elements with proper padding
    await new Promise(resolve => setTimeout(resolve, 50)); // Let batch complete

    if (state.centerOn) {
      const node = cyInstance.getElementById(state.centerOn);
      console.log('[WalkthroughGraph] Centering on:', state.centerOn, 'found:', node?.length > 0);
      if (node && node.length > 0) {
        // Make sure node is visible first
        node.removeClass('hidden');
        cyInstance.animate({
          center: { eles: node },
          zoom: Math.min(state.zoom || 1.2, 1.5),
          duration: 500,
          easing: 'ease-out'
        });
      } else {
        console.warn('[WalkthroughGraph] Node not found for centerOn:', state.centerOn);
      }
    } else {
      // Smart fit: fit to visible elements with padding
      const visibleEles = cyInstance.elements().not('.hidden');
      console.log('[WalkthroughGraph] Fitting to', visibleEles.length, 'visible elements');
      if (visibleEles.length > 0) {
        cyInstance.animate({
          fit: { eles: visibleEles, padding: 80 },
          duration: 500,
          easing: 'ease-out'
        });
      }
    }
  } else {
    console.warn('[WalkthroughGraph] No visible nodes after applying state!');
  }

  // Handle path animation
  if (state.animatePath && state.animatePath.length > 0) {
    setTimeout(() => animatePath(state.animatePath), 600);
  }
}

// =============================================================================
// Edge Weights Based on Role Context
// =============================================================================

function applyEdgeWeights() {
  const roleWeights = ROLE_EDGE_WEIGHTS[currentRole] || ROLE_EDGE_WEIGHTS.SALES;

  cyInstance.edges(':visible').forEach(edge => {
    const edgeType = edge.data('edgeType');
    const baseWeight = edge.data('baseWeight') || 0.7;
    const roleModifier = roleWeights[edgeType] || 1.0;
    const finalWeight = baseWeight * roleModifier;

    // Remove existing weight classes
    edge.removeClass('strong-weight medium-weight weak-weight');

    // Apply weight class
    if (finalWeight >= 1.1) {
      edge.addClass('strong-weight');
    } else if (finalWeight >= 0.8) {
      edge.addClass('medium-weight');
    } else {
      edge.addClass('weak-weight');
    }
  });
}

function setRole(role) {
  currentRole = role;
  applyEdgeWeights();
}

// =============================================================================
// Path Animation
// =============================================================================

async function animatePath(nodeIds) {
  cyInstance.nodes().removeClass('path-animate');
  cyInstance.edges().removeClass('highlighted');

  for (let i = 0; i < nodeIds.length; i++) {
    await new Promise(resolve => {
      setTimeout(() => {
        const node = cyInstance.getElementById(nodeIds[i]);
        if (node && node.length > 0) {
          node.addClass('path-animate');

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
      }, 400);
    });
  }
}

// =============================================================================
// Public API
// =============================================================================

function fitGraph() {
  const visibleEles = cyInstance?.elements().not('.hidden');
  if (visibleEles && visibleEles.length > 0) {
    cyInstance.animate({
      fit: { eles: visibleEles, padding: 80 },
      duration: 300,
      easing: 'ease-out'
    });
  }
}

function zoomIn() {
  const zoom = cyInstance?.zoom() || 1;
  const center = cyInstance?.extent();
  cyInstance?.animate({
    zoom: { level: Math.min(zoom * 1.25, 2.5), position: { x: center.x1 + center.w / 2, y: center.y1 + center.h / 2 } },
    duration: 200
  });
}

function zoomOut() {
  const zoom = cyInstance?.zoom() || 1;
  const center = cyInstance?.extent();
  cyInstance?.animate({
    zoom: { level: Math.max(zoom / 1.25, 0.3), position: { x: center.x1 + center.w / 2, y: center.y1 + center.h / 2 } },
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

function getEdgeData(edgeId) {
  const edge = cyInstance?.getElementById(edgeId);
  return edge?.data();
}

function onNodeClick(callback) {
  onNodeClickCallback = callback;
}

function onEdgeClick(callback) {
  onEdgeClickCallback = callback;
}

function onBackgroundClick(callback) {
  cyInstance?.on('tap', (e) => {
    if (e.target === cyInstance) {
      callback();
    }
  });
}

function highlightEdge(edgeId) {
  const edge = cyInstance?.getElementById(edgeId);
  if (edge && edge.length > 0) {
    cyInstance.edges().removeClass('highlighted');
    edge.addClass('highlighted');
  }
}

function getCytoscape() {
  return cyInstance;
}

// =============================================================================
// Export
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
  getEdgeData,
  onNodeClick,
  onEdgeClick,
  onBackgroundClick,
  highlightEdge,
  setRole,
  applyEdgeWeights,
  getCytoscape
};
