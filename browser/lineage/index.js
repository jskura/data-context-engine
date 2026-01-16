/**
 * Lineage Visualization - Main Entry Point
 *
 * This module exports all public APIs and provides the main
 * initialization function for the lineage visualization.
 *
 * Usage:
 *   import { createLineageVisualization } from './lineage/index.js';
 *
 *   const viz = await createLineageVisualization({
 *     container: document.getElementById('lineage-root'),
 *     data: lineageData,  // From backend visualizer
 *     onNodeClick: (node) => console.log('Clicked:', node)
 *   });
 *
 * Reference: docs/tdd/PHASE_19_2_LINEAGE_VISUALIZATION_TDD.md
 */

import {
  initLineageGraph,
  fitGraph,
  zoomIn,
  zoomOut,
  resetZoom,
  selectNode,
  getSelectedNode,
  clearGraph,
  expandCluster
} from './lineage-graph.js';

import {
  initLineagePanel,
  openPanel,
  closePanel,
  isOpen as isPanelOpen,
  updateNodeData,
  setColumns,
  destroy as destroyPanel
} from './lineage-panel.js';

// =============================================================================
// Main Initialization
// =============================================================================

/**
 * Create a complete lineage visualization with graph and panel.
 *
 * @param {Object} options Configuration options
 * @param {HTMLElement} options.container - Container element
 * @param {Object} options.data - Visualization data from backend
 * @param {Function} options.onNodeClick - Callback when node is clicked
 * @param {Function} options.onError - Error callback
 * @returns {Object} API object for controlling the visualization
 */
export async function createLineageVisualization(options) {
  const {
    container,
    data,
    onNodeClick,
    onError = console.error
  } = options;

  if (!container) {
    throw new Error('Container element is required');
  }

  if (!data) {
    throw new Error('Visualization data is required');
  }

  // Set up container structure
  setupContainer(container);

  // Show loading state
  showLoading(container);

  try {
    // Get the graph container
    const graphContainer = container.querySelector('.lineage-graph');

    // Initialize the graph
    const cyInstance = await initLineageGraph(graphContainer, data);

    // Initialize the panel
    initLineagePanel(container);

    // Add toolbar
    addToolbar(container);

    // Add legend
    addLegend(container, data);

    // Add accessibility elements
    addAccessibilityElements(container);

    // Set up custom click handler
    if (onNodeClick) {
      document.addEventListener('lineage-node-selected', (e) => {
        onNodeClick(e.detail);
      });
    }

    // Hide loading
    hideLoading(container);

    // Return API
    return {
      fit: fitGraph,
      zoomIn,
      zoomOut,
      resetZoom,
      selectNode,
      getSelectedNode,
      expandCluster,
      openPanel,
      closePanel,
      isPanelOpen,
      updateNodeData,
      setColumns,
      clear: clearGraph,
      destroy: () => destroy(container),
      getCytoscape: () => cyInstance
    };

  } catch (error) {
    onError(error);
    showError(container, error.message);
    throw error;
  }
}

// =============================================================================
// Container Setup
// =============================================================================

function setupContainer(container) {
  container.classList.add('lineage-container');
  container.innerHTML = `
    <div class="lineage-graph" tabindex="0" role="application" aria-label="Data lineage graph"></div>
    <div class="lineage-loading">
      <div class="lineage-loading-spinner"></div>
      <div class="lineage-loading-text">Loading lineage graph...</div>
    </div>
  `;
}

function showLoading(container) {
  const loading = container.querySelector('.lineage-loading');
  if (loading) loading.style.display = 'flex';
}

function hideLoading(container) {
  const loading = container.querySelector('.lineage-loading');
  if (loading) loading.style.display = 'none';
}

function showError(container, message) {
  hideLoading(container);
  const errorEl = document.createElement('div');
  errorEl.className = 'lineage-empty';
  errorEl.innerHTML = `
    <svg class="lineage-empty-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
      <circle cx="12" cy="12" r="10"/>
      <path d="M12 8v4M12 16h.01"/>
    </svg>
    <div class="lineage-empty-title">Failed to load lineage</div>
    <div class="lineage-empty-text">${message}</div>
  `;
  container.appendChild(errorEl);
}

// =============================================================================
// Toolbar
// =============================================================================

function addToolbar(container) {
  const toolbar = document.createElement('div');
  toolbar.className = 'lineage-toolbar';
  toolbar.innerHTML = `
    <button class="lineage-toolbar-btn" data-action="fit" aria-label="Fit graph to view" title="Fit to view">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
        <path d="M15 3h6v6M9 21H3v-6M21 3l-7 7M3 21l7-7"/>
      </svg>
    </button>
    <button class="lineage-toolbar-btn" data-action="zoom-in" aria-label="Zoom in" title="Zoom in">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
        <circle cx="11" cy="11" r="8"/>
        <path d="M21 21l-4.35-4.35M11 8v6M8 11h6"/>
      </svg>
    </button>
    <button class="lineage-toolbar-btn" data-action="zoom-out" aria-label="Zoom out" title="Zoom out">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
        <circle cx="11" cy="11" r="8"/>
        <path d="M21 21l-4.35-4.35M8 11h6"/>
      </svg>
    </button>
  `;

  toolbar.addEventListener('click', (e) => {
    const btn = e.target.closest('[data-action]');
    if (!btn) return;

    switch (btn.dataset.action) {
      case 'fit':
        fitGraph();
        break;
      case 'zoom-in':
        zoomIn();
        break;
      case 'zoom-out':
        zoomOut();
        break;
    }
  });

  container.appendChild(toolbar);
}

// =============================================================================
// Legend
// =============================================================================

function addLegend(container, data) {
  // Collect unique node types from data
  const nodeTypes = new Set();
  if (data.nodes) {
    data.nodes.forEach(node => {
      if (node.data?.nodeType) {
        nodeTypes.add(node.data.nodeType);
      }
    });
  }

  // Map node types to CSS classes
  const typeMap = {
    'table': 'table',
    'view': 'view',
    'model': 'model',
    'source': 'source',
    'metric': 'metric',
    'dimension': 'dimension',
    'cluster': 'cluster'
  };

  const legend = document.createElement('div');
  legend.className = 'lineage-legend';
  legend.setAttribute('role', 'list');
  legend.setAttribute('aria-label', 'Node type legend');

  let html = '';
  nodeTypes.forEach(type => {
    const cssClass = typeMap[type.toLowerCase()] || 'table';
    html += `
      <div class="lineage-legend-item" role="listitem">
        <span class="lineage-legend-dot ${cssClass}"></span>
        <span>${type}</span>
      </div>
    `;
  });

  // Add cluster if present
  const hasClusters = data.nodes?.some(n => n.data?.isCluster);
  if (hasClusters) {
    html += `
      <div class="lineage-legend-item" role="listitem">
        <span class="lineage-legend-dot cluster"></span>
        <span>Cluster</span>
      </div>
    `;
  }

  legend.innerHTML = html;
  container.appendChild(legend);
}

// =============================================================================
// Accessibility
// =============================================================================

function addAccessibilityElements(container) {
  // Skip link
  const skipLink = document.createElement('a');
  skipLink.href = '#lineage-graph-end';
  skipLink.className = 'lineage-skip-link';
  skipLink.textContent = 'Skip lineage graph';
  container.insertBefore(skipLink, container.firstChild);

  // End marker for skip link
  const endMarker = document.createElement('div');
  endMarker.id = 'lineage-graph-end';
  endMarker.tabIndex = -1;
  container.appendChild(endMarker);

  // Live region for announcements
  const announcer = document.createElement('div');
  announcer.id = 'lineage-announcer';
  announcer.setAttribute('aria-live', 'polite');
  announcer.setAttribute('aria-atomic', 'true');
  container.appendChild(announcer);
}

// =============================================================================
// Cleanup
// =============================================================================

function destroy(container) {
  clearGraph();
  destroyPanel();
  container.innerHTML = '';
  container.classList.remove('lineage-container');
}

// =============================================================================
// Re-exports
// =============================================================================

export {
  fitGraph,
  zoomIn,
  zoomOut,
  resetZoom,
  selectNode,
  getSelectedNode,
  expandCluster,
  clearGraph
} from './lineage-graph.js';

export {
  openPanel,
  closePanel,
  isOpen as isPanelOpen,
  updateNodeData,
  setColumns
} from './lineage-panel.js';
