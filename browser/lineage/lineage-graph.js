/**
 * Lineage Graph - Stunning visualization using Cytoscape.js
 *
 * Features:
 * - WebGL rendering for large graphs (50+ nodes)
 * - Dark glass/neon theme
 * - Lazy-loaded Tippy tooltips
 * - Batched path highlighting
 * - Instance recycling (not destroy)
 *
 * Reference: docs/tdd/PHASE_19_2_LINEAGE_VISUALIZATION_TDD.md
 */

// =============================================================================
// Module State (Singleton Pattern - Recycle, Don't Destroy)
// =============================================================================

let cyInstance = null;
let currentContainer = null;  // Track the current container
let pathCache = {};
let lastHighlightedNode = null;
let hoverTimeout = null;
let isInitialized = false;

// =============================================================================
// Initialization
// =============================================================================

/**
 * Initialize or get existing Cytoscape instance.
 * Uses recycling pattern for better memory performance.
 */
export async function initLineageGraph(container, data) {
  // Lazy load Cytoscape and extensions
  const cytoscape = (await import('https://esm.sh/cytoscape@3.31.0')).default;

  // Load dagre extension
  const cytoscapeDagre = (await import('https://esm.sh/cytoscape-dagre@2.5.0')).default;
  if (!isInitialized) {
    cytoscape.use(cytoscapeDagre);
  }

  // Check if container has changed or old container is no longer in DOM
  const containerChanged = cyInstance && (
    currentContainer !== container ||
    !document.body.contains(currentContainer)
  );

  // Destroy old instance if container changed
  if (containerChanged) {
    cyInstance.nodes().forEach(n => n._tippy?.destroy());
    cyInstance.destroy();
    cyInstance = null;
    currentContainer = null;
  }

  // Recycle existing instance or create new
  if (cyInstance) {
    // Clear existing elements
    cyInstance.elements().remove();
    // Destroy any existing tooltips
    cyInstance.nodes().forEach(n => n._tippy?.destroy());
  } else {
    // Create new instance with performance flags
    cyInstance = cytoscape({
      container: container,

      // WebGL renderer for GPU acceleration (Cytoscape 3.31+)
      renderer: {
        name: 'canvas',
        webgl: data.useWebGL  // Backend recommends based on node count
      },

      // Performance flags
      pixelRatio: 1,              // Don't render at 2x on retina
      hideEdgesOnViewport: data.totalNodeCount > 500,  // Hide edges during pan/zoom
      textureOnViewport: true,    // Cache viewport as texture

      // Zoom limits
      minZoom: 0.25,
      maxZoom: 2.0,

      // Interaction
      userZoomingEnabled: true,
      userPanningEnabled: true,
      boxSelectionEnabled: false,

      // Styling
      styleEnabled: true,

      // Layout will be set per-graph
      layout: { name: 'preset' }
    });

    // Set up event handlers (once)
    setupEventHandlers();
    isInitialized = true;
    // Track the current container
    currentContainer = container;
  }

  // Store path cache for O(1) highlight lookup
  pathCache = data.pathCache || {};

  // Apply stylesheet
  cyInstance.style(getStylesheet(data.totalNodeCount));

  // Add elements
  cyInstance.add([...data.nodes, ...data.edges]);

  // Run layout with animation
  await runLayout(data);

  // Start entrance animation
  await playEntranceAnimation();

  return cyInstance;
}

// =============================================================================
// Stylesheet (Canvas-Native Rendering)
// =============================================================================

function getStylesheet(nodeCount) {
  // Use bezier for small graphs, haystack for large
  const curveStyle = nodeCount > 100 ? 'haystack' : 'bezier';

  return [
    // Node styling - pre-computed colors from backend
    {
      selector: 'node',
      style: {
        'shape': 'round-rectangle',
        'width': 200,
        'height': 70,
        'background-color': 'data(bgColor)',
        'border-color': 'data(accentColor)',
        'border-width': 2,
        'label': 'data(displayLabel)',
        'text-wrap': 'wrap',
        'text-max-width': 180,
        'text-valign': 'center',
        'text-halign': 'center',
        'font-size': 11,
        'font-family': 'system-ui, -apple-system, sans-serif',
        'color': '#f1f5f9',
        'text-outline-width': 0,
        'min-zoomed-font-size': 8,  // Hide labels when zoomed out
        'transition-property': 'border-width, opacity',
        'transition-duration': '0.2s'
      }
    },

    // Cluster nodes
    {
      selector: 'node[isCluster]',
      style: {
        'shape': 'round-rectangle',
        'background-opacity': 0.8,
        'border-style': 'dashed',
        'font-style': 'italic'
      }
    },

    // Edge styling - adaptive curve style
    {
      selector: 'edge',
      style: {
        'width': 2,
        'line-color': '#64748b',
        'line-opacity': 0.4,
        'curve-style': curveStyle,
        'haystack-radius': 0.5,
        'target-arrow-shape': 'triangle',
        'target-arrow-color': '#64748b',
        'arrow-scale': 0.8,
        'transition-property': 'line-color, line-opacity, width',
        'transition-duration': '0.2s'
      }
    },

    // Cyclic edges
    {
      selector: 'edge[edgeType="cyclic"]',
      style: {
        'line-style': 'dashed',
        'target-arrow-shape': 'triangle',
        'source-arrow-shape': 'triangle',
        'line-color': '#f59e0b'
      }
    },

    // Selected node
    {
      selector: 'node:selected',
      style: {
        'border-width': 4,
        'border-color': '#6366f1'
      }
    },

    // Highlighted state (during path highlight)
    {
      selector: 'node.highlighted',
      style: {
        'border-width': 3,
        'opacity': 1
      }
    },
    {
      selector: 'node.dimmed',
      style: {
        'opacity': 0.15
      }
    },
    {
      selector: 'edge.highlighted',
      style: {
        'line-color': '#6366f1',
        'line-opacity': 1,
        'width': 3
      }
    },
    {
      selector: 'edge.dimmed',
      style: {
        'line-opacity': 0.1
      }
    }
  ];
}

// =============================================================================
// Layout
// =============================================================================

async function runLayout(data) {
  return new Promise((resolve) => {
    const layout = cyInstance.layout({
      name: 'dagre',
      rankDir: data.layoutHint || 'TB',  // Top-to-bottom
      ranksep: 80,
      nodesep: 40,
      rankSep: 80,
      nodeSep: 40,
      padding: 40,
      animate: true,
      animationDuration: 400,
      animationEasing: 'ease-out',
      fit: true,
      stop: resolve
    });

    layout.run();
  });
}

// =============================================================================
// Entrance Animation
// =============================================================================

async function playEntranceAnimation() {
  // Nodes are already positioned by layout
  // Animate edges drawing in

  const edges = cyInstance.edges();

  // Hide all edges initially
  edges.style('opacity', 0);

  // Stagger edge reveal
  return new Promise((resolve) => {
    edges.forEach((edge, i) => {
      setTimeout(() => {
        edge.animate({
          style: { 'opacity': 1, 'line-opacity': 0.4 },
          duration: 300,
          easing: 'ease-out'
        });

        // Resolve after last edge
        if (i === edges.length - 1) {
          setTimeout(resolve, 300);
        }
      }, i * 20);  // 20ms stagger
    });

    // If no edges, resolve immediately
    if (edges.length === 0) resolve();
  });
}

// =============================================================================
// Event Handlers
// =============================================================================

function setupEventHandlers() {
  // Hover: Path highlighting with debounce
  cyInstance.on('mouseover', 'node', (e) => {
    const nodeId = e.target.id();

    // Skip if already highlighted
    if (nodeId === lastHighlightedNode) return;

    clearTimeout(hoverTimeout);
    hoverTimeout = setTimeout(() => {
      highlightPath(nodeId);
      lastHighlightedNode = nodeId;
      showTooltip(e.target);
    }, 50);  // 50ms debounce
  });

  cyInstance.on('mouseout', 'node', (e) => {
    clearTimeout(hoverTimeout);
    hoverTimeout = setTimeout(() => {
      resetHighlight();
      lastHighlightedNode = null;
      hideTooltip(e.target);
    }, 100);
  });

  // Click: Select node and open panel
  cyInstance.on('tap', 'node', (e) => {
    const node = e.target;
    const data = node.data();

    // Dispatch custom event for parent to handle
    const event = new CustomEvent('lineage-node-selected', {
      detail: {
        id: data.id,
        label: data.label,
        nodeType: data.nodeType,
        columnCount: data.columnCount,
        sourceSystem: data.sourceSystem,
        freshnessHours: data.freshnessHours,
        rowCount: data.rowCount,
        qualityScore: data.qualityScore,
        queryCountWeek: data.queryCountWeek
      }
    });
    document.dispatchEvent(event);
  });

  // Background click: Deselect
  cyInstance.on('tap', (e) => {
    if (e.target === cyInstance) {
      cyInstance.nodes().unselect();
      document.dispatchEvent(new CustomEvent('lineage-node-deselected'));
    }
  });

  // Keyboard navigation
  document.addEventListener('keydown', handleKeyboard);
}

// =============================================================================
// Path Highlighting (Batched for Performance)
// =============================================================================

function highlightPath(nodeId) {
  const paths = pathCache[nodeId];
  if (!paths) return;

  const pathNodes = new Set([
    nodeId,
    ...paths.ancestors,
    ...paths.descendants
  ]);

  // CRITICAL: Batch all style changes
  cyInstance.startBatch();

  cyInstance.nodes().forEach(n => {
    if (pathNodes.has(n.id())) {
      n.removeClass('dimmed').addClass('highlighted');
    } else {
      n.removeClass('highlighted').addClass('dimmed');
    }
  });

  cyInstance.edges().forEach(e => {
    const sourceInPath = pathNodes.has(e.source().id());
    const targetInPath = pathNodes.has(e.target().id());
    if (sourceInPath && targetInPath) {
      e.removeClass('dimmed').addClass('highlighted');
    } else {
      e.removeClass('highlighted').addClass('dimmed');
    }
  });

  cyInstance.endBatch();

  // Announce for screen readers
  announceForScreenReader(`Highlighting ${pathNodes.size} nodes in lineage path`);
}

function resetHighlight() {
  cyInstance.startBatch();
  cyInstance.elements().removeClass('highlighted dimmed');
  cyInstance.endBatch();
}

// =============================================================================
// Tooltips (Lazy-Loaded)
// =============================================================================

let tippyModule = null;

async function showTooltip(node) {
  // Lazy load Tippy
  if (!tippyModule) {
    tippyModule = await import('https://esm.sh/tippy.js@6.3.7');
  }

  const tippy = tippyModule.default;

  // Create tooltip only if not exists
  if (!node._tippy) {
    const data = node.data();

    node._tippy = tippy(document.body, {
      getReferenceClientRect: () => {
        const bb = node.renderedBoundingBox();
        const container = cyInstance.container().getBoundingClientRect();
        return {
          width: bb.w,
          height: bb.h,
          top: container.top + bb.y1,
          bottom: container.top + bb.y2,
          left: container.left + bb.x1,
          right: container.left + bb.x2,
        };
      },
      content: buildTooltipContent(data),
      allowHTML: true,
      placement: 'right',
      interactive: false,
      appendTo: document.body,
      theme: 'lineage-dark',
      animation: 'shift-away',
      duration: [200, 150]
    });
  }

  node._tippy.show();
}

function hideTooltip(node) {
  node._tippy?.hide();
}

function buildTooltipContent(data) {
  return `
    <div class="lineage-tooltip">
      <div class="tooltip-header">${data.label}</div>
      <div class="tooltip-type">${data.nodeType}</div>
      ${data.columnCount ? `<div class="tooltip-meta">${data.columnCount} columns</div>` : ''}
      ${data.sourceSystem ? `<div class="tooltip-meta">Source: ${data.sourceSystem}</div>` : ''}
      ${data.qualityScore ? `<div class="tooltip-meta">Quality: ${data.qualityScore}%</div>` : ''}
    </div>
  `;
}

// =============================================================================
// Keyboard Navigation
// =============================================================================

function handleKeyboard(e) {
  if (!cyInstance) return;

  const selected = cyInstance.nodes(':selected');
  if (selected.length === 0) return;

  const current = selected[0];
  let next = null;

  switch (e.key) {
    case 'ArrowUp':
      // Move to parent (upstream)
      next = current.incomers('node').first();
      break;
    case 'ArrowDown':
      // Move to child (downstream)
      next = current.outgoers('node').first();
      break;
    case 'ArrowLeft':
    case 'ArrowRight':
      // Move to sibling
      const siblings = current.neighborhood('node');
      if (siblings.length > 0) {
        const currentIndex = siblings.indexOf(current);
        const direction = e.key === 'ArrowRight' ? 1 : -1;
        const nextIndex = (currentIndex + direction + siblings.length) % siblings.length;
        next = siblings[nextIndex];
      }
      break;
    case 'Enter':
      // Trigger click event
      current.emit('tap');
      break;
    case 'Escape':
      // Deselect
      cyInstance.nodes().unselect();
      resetHighlight();
      break;
  }

  if (next && next.length > 0) {
    e.preventDefault();
    current.unselect();
    next.select();
    cyInstance.center(next);
    highlightPath(next.id());
  }
}

// =============================================================================
// Accessibility
// =============================================================================

function announceForScreenReader(message) {
  const announcer = document.getElementById('lineage-announcer');
  if (announcer) {
    announcer.textContent = message;
  }
}

// =============================================================================
// Cluster Expansion
// =============================================================================

export function expandCluster(clusterId) {
  const cluster = cyInstance.getElementById(clusterId);
  if (!cluster || !cluster.data('isCluster')) return;

  const childNodeIds = cluster.data('childNodeIds');
  const position = cluster.position();

  // Fade out cluster
  cluster.animate({
    style: { opacity: 0 },
    duration: 200,
    complete: () => {
      // TODO: Add child nodes from backend
      // This requires fetching the full node data
      cluster.remove();
    }
  });
}

// =============================================================================
// Public API
// =============================================================================

export function fitGraph() {
  cyInstance?.fit(50);  // 50px padding
}

export function zoomIn() {
  const zoom = cyInstance?.zoom() || 1;
  cyInstance?.zoom(Math.min(zoom * 1.2, 2));
}

export function zoomOut() {
  const zoom = cyInstance?.zoom() || 1;
  cyInstance?.zoom(Math.max(zoom / 1.2, 0.25));
}

export function resetZoom() {
  cyInstance?.fit(50);
}

export function getSelectedNode() {
  const selected = cyInstance?.nodes(':selected');
  return selected?.length > 0 ? selected[0].data() : null;
}

export function selectNode(nodeId) {
  cyInstance?.nodes().unselect();
  const node = cyInstance?.getElementById(nodeId);
  if (node) {
    node.select();
    cyInstance.center(node);
    highlightPath(nodeId);
  }
}

export function clearGraph() {
  // Destroy tooltips
  cyInstance?.nodes().forEach(n => n._tippy?.destroy());
  // Clear elements
  cyInstance?.elements().remove();
  // Reset state
  pathCache = {};
  lastHighlightedNode = null;
  // Note: We don't reset currentContainer here to allow recycling
  // The container check in initLineageGraph handles stale containers
}
