/**
 * Lineage Panel - Side panel for node details
 *
 * Features:
 * - Tabbed interface (Overview, Columns, Lineage)
 * - Quality indicators with color coding
 * - Freshness status
 * - Usage statistics
 * - Column list with types
 *
 * Reference: docs/tdd/PHASE_19_2_LINEAGE_VISUALIZATION_TDD.md
 */

// =============================================================================
// Module State
// =============================================================================

let panelElement = null;
let currentNodeData = null;
let activeTab = 'overview';

// =============================================================================
// Panel Initialization
// =============================================================================

/**
 * Initialize the lineage panel.
 * Creates the panel DOM structure if not exists.
 */
export function initLineagePanel(container) {
  if (panelElement) return panelElement;

  panelElement = document.createElement('div');
  panelElement.className = 'lineage-panel';
  panelElement.setAttribute('role', 'complementary');
  panelElement.setAttribute('aria-label', 'Node details panel');
  panelElement.innerHTML = getPanelHTML();

  container.appendChild(panelElement);

  // Set up event listeners
  setupPanelEvents();

  // Listen for node selection events
  document.addEventListener('lineage-node-selected', handleNodeSelected);
  document.addEventListener('lineage-node-deselected', handleNodeDeselected);

  return panelElement;
}

// =============================================================================
// Panel HTML Template
// =============================================================================

function getPanelHTML() {
  return `
    <div class="lineage-panel-header">
      <h2 class="lineage-panel-title" id="panel-title">Node Details</h2>
      <button class="lineage-panel-close" aria-label="Close panel">
        <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M18 6L6 18M6 6l12 12"/>
        </svg>
      </button>
    </div>

    <div class="lineage-panel-tabs" role="tablist">
      <button class="lineage-panel-tab active" role="tab" aria-selected="true" data-tab="overview">
        Overview
      </button>
      <button class="lineage-panel-tab" role="tab" aria-selected="false" data-tab="columns">
        Columns
      </button>
      <button class="lineage-panel-tab" role="tab" aria-selected="false" data-tab="lineage">
        Lineage
      </button>
    </div>

    <div class="lineage-panel-content" role="tabpanel" aria-labelledby="panel-title">
      <!-- Content injected dynamically -->
    </div>
  `;
}

// =============================================================================
// Event Handlers
// =============================================================================

function setupPanelEvents() {
  // Close button
  const closeBtn = panelElement.querySelector('.lineage-panel-close');
  closeBtn.addEventListener('click', closePanel);

  // Tab switching
  const tabs = panelElement.querySelectorAll('.lineage-panel-tab');
  tabs.forEach(tab => {
    tab.addEventListener('click', () => {
      switchTab(tab.dataset.tab);
    });
  });

  // Keyboard navigation for tabs
  const tablist = panelElement.querySelector('[role="tablist"]');
  tablist.addEventListener('keydown', handleTabKeydown);

  // Close on Escape
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && panelElement.classList.contains('open')) {
      closePanel();
    }
  });
}

function handleTabKeydown(e) {
  const tabs = [...panelElement.querySelectorAll('.lineage-panel-tab')];
  const currentIndex = tabs.findIndex(t => t.classList.contains('active'));

  let nextIndex = currentIndex;

  switch (e.key) {
    case 'ArrowLeft':
      nextIndex = currentIndex > 0 ? currentIndex - 1 : tabs.length - 1;
      break;
    case 'ArrowRight':
      nextIndex = currentIndex < tabs.length - 1 ? currentIndex + 1 : 0;
      break;
    case 'Home':
      nextIndex = 0;
      break;
    case 'End':
      nextIndex = tabs.length - 1;
      break;
    default:
      return;
  }

  e.preventDefault();
  tabs[nextIndex].click();
  tabs[nextIndex].focus();
}

function handleNodeSelected(event) {
  currentNodeData = event.detail;
  openPanel();
  renderContent();
}

function handleNodeDeselected() {
  closePanel();
  currentNodeData = null;
}

// =============================================================================
// Panel State Management
// =============================================================================

export function openPanel() {
  panelElement?.classList.add('open');
  panelElement?.querySelector('.lineage-panel-close')?.focus();
}

export function closePanel() {
  panelElement?.classList.remove('open');
}

export function isOpen() {
  return panelElement?.classList.contains('open') || false;
}

function switchTab(tabName) {
  activeTab = tabName;

  // Update tab states
  const tabs = panelElement.querySelectorAll('.lineage-panel-tab');
  tabs.forEach(tab => {
    const isActive = tab.dataset.tab === tabName;
    tab.classList.toggle('active', isActive);
    tab.setAttribute('aria-selected', isActive.toString());
  });

  // Re-render content
  renderContent();
}

// =============================================================================
// Content Rendering
// =============================================================================

function renderContent() {
  if (!currentNodeData) return;

  const content = panelElement.querySelector('.lineage-panel-content');
  const title = panelElement.querySelector('.lineage-panel-title');

  // Update title
  title.textContent = currentNodeData.label || currentNodeData.id;

  // Render appropriate tab content
  switch (activeTab) {
    case 'overview':
      content.innerHTML = renderOverviewTab();
      break;
    case 'columns':
      content.innerHTML = renderColumnsTab();
      break;
    case 'lineage':
      content.innerHTML = renderLineageTab();
      break;
  }
}

// =============================================================================
// Tab Content Renderers
// =============================================================================

function renderOverviewTab() {
  const data = currentNodeData;

  return `
    <div class="lineage-panel-section">
      <div class="lineage-panel-section-title">Type</div>
      <span class="lineage-quality-badge good">${data.nodeType || 'Unknown'}</span>
    </div>

    ${data.sourceSystem ? `
    <div class="lineage-panel-section">
      <div class="lineage-panel-section-title">Source System</div>
      <div style="color: var(--lineage-text-primary); font-size: 13px;">${data.sourceSystem}</div>
    </div>
    ` : ''}

    ${data.qualityScore !== undefined ? `
    <div class="lineage-panel-section">
      <div class="lineage-panel-section-title">Data Quality</div>
      ${renderQualityBadge(data.qualityScore)}
    </div>
    ` : ''}

    ${data.freshnessHours !== undefined ? `
    <div class="lineage-panel-section">
      <div class="lineage-panel-section-title">Freshness</div>
      ${renderFreshness(data.freshnessHours)}
    </div>
    ` : ''}

    <div class="lineage-panel-section">
      <div class="lineage-panel-section-title">Statistics</div>
      <div class="lineage-stats-grid">
        ${data.columnCount !== undefined ? `
        <div class="lineage-stat">
          <div class="lineage-stat-value">${formatNumber(data.columnCount)}</div>
          <div class="lineage-stat-label">Columns</div>
        </div>
        ` : ''}
        ${data.rowCount !== undefined ? `
        <div class="lineage-stat">
          <div class="lineage-stat-value">${formatNumber(data.rowCount)}</div>
          <div class="lineage-stat-label">Rows</div>
        </div>
        ` : ''}
        ${data.queryCountWeek !== undefined ? `
        <div class="lineage-stat">
          <div class="lineage-stat-value">${formatNumber(data.queryCountWeek)}</div>
          <div class="lineage-stat-label">Queries/Week</div>
        </div>
        ` : ''}
      </div>
    </div>
  `;
}

function renderColumnsTab() {
  const data = currentNodeData;

  // In real implementation, columns would be fetched from backend
  // For now, show placeholder or column count
  if (!data.columns || data.columns.length === 0) {
    return `
      <div class="lineage-panel-section">
        <div class="lineage-empty" style="position: relative; height: 200px;">
          <svg class="lineage-empty-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
            <rect x="3" y="3" width="18" height="18" rx="2"/>
            <line x1="3" y1="9" x2="21" y2="9"/>
            <line x1="9" y1="21" x2="9" y2="9"/>
          </svg>
          <div class="lineage-empty-title">Column details not loaded</div>
          <div class="lineage-empty-text">
            ${data.columnCount ? `This table has ${data.columnCount} columns.` : ''}
            Click "Load Columns" to fetch details.
          </div>
        </div>
      </div>
      <button class="lineage-toolbar-btn" style="width: 100%; margin-top: 12px;" onclick="window.loadNodeColumns?.('${data.id}')">
        Load Columns
      </button>
    `;
  }

  return `
    <div class="lineage-panel-section">
      <div class="lineage-panel-section-title">Columns (${data.columns.length})</div>
      <div class="lineage-column-list">
        ${data.columns.map(col => `
          <div class="lineage-column-item">
            <span class="lineage-column-name">${col.name}</span>
            <span class="lineage-column-type">${col.type}</span>
          </div>
        `).join('')}
      </div>
    </div>
  `;
}

function renderLineageTab() {
  const data = currentNodeData;

  // This would show upstream/downstream counts and allow navigation
  return `
    <div class="lineage-panel-section">
      <div class="lineage-panel-section-title">Upstream Dependencies</div>
      <div class="lineage-stat" style="margin-bottom: 12px;">
        <div class="lineage-stat-value">${data.upstreamCount || '?'}</div>
        <div class="lineage-stat-label">Tables feed into this</div>
      </div>
    </div>

    <div class="lineage-panel-section">
      <div class="lineage-panel-section-title">Downstream Impact</div>
      <div class="lineage-stat" style="margin-bottom: 12px;">
        <div class="lineage-stat-value">${data.downstreamCount || '?'}</div>
        <div class="lineage-stat-label">Tables depend on this</div>
      </div>
    </div>

    <div class="lineage-panel-section">
      <div class="lineage-panel-section-title">Actions</div>
      <button class="lineage-toolbar-btn" style="width: 100%; justify-content: flex-start; gap: 8px; height: auto; padding: 12px;">
        <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2">
          <circle cx="11" cy="11" r="8"/>
          <path d="M21 21l-4.35-4.35"/>
        </svg>
        Explore Full Lineage
      </button>
    </div>
  `;
}

// =============================================================================
// Helper Renderers
// =============================================================================

function renderQualityBadge(score) {
  let level, label;

  if (score >= 90) {
    level = 'excellent';
    label = 'Excellent';
  } else if (score >= 70) {
    level = 'good';
    label = 'Good';
  } else if (score >= 50) {
    level = 'fair';
    label = 'Fair';
  } else {
    level = 'poor';
    label = 'Poor';
  }

  return `
    <span class="lineage-quality-badge ${level}">
      <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2">
        ${score >= 70
          ? '<path d="M20 6L9 17l-5-5"/>'
          : '<circle cx="12" cy="12" r="10"/><path d="M12 8v4M12 16h.01"/>'
        }
      </svg>
      ${score}% - ${label}
    </span>
  `;
}

function renderFreshness(hours) {
  let status, label;

  if (hours <= 1) {
    status = 'fresh';
    label = 'Updated within the last hour';
  } else if (hours <= 24) {
    status = 'fresh';
    label = `Updated ${hours} hours ago`;
  } else if (hours <= 168) {
    status = 'stale';
    const days = Math.floor(hours / 24);
    label = `Updated ${days} day${days > 1 ? 's' : ''} ago`;
  } else {
    status = 'very-stale';
    const weeks = Math.floor(hours / 168);
    label = `Updated ${weeks} week${weeks > 1 ? 's' : ''} ago`;
  }

  return `
    <div class="lineage-freshness">
      <span class="lineage-freshness-dot ${status}"></span>
      <span class="lineage-freshness-text">${label}</span>
    </div>
  `;
}

function formatNumber(num) {
  if (num === undefined || num === null) return '?';
  if (num >= 1000000) return (num / 1000000).toFixed(1) + 'M';
  if (num >= 1000) return (num / 1000).toFixed(1) + 'K';
  return num.toLocaleString();
}

// =============================================================================
// Public API
// =============================================================================

export function updateNodeData(data) {
  currentNodeData = data;
  if (isOpen()) {
    renderContent();
  }
}

export function setColumns(nodeId, columns) {
  if (currentNodeData && currentNodeData.id === nodeId) {
    currentNodeData.columns = columns;
    if (activeTab === 'columns') {
      renderContent();
    }
  }
}

export function destroy() {
  document.removeEventListener('lineage-node-selected', handleNodeSelected);
  document.removeEventListener('lineage-node-deselected', handleNodeDeselected);
  panelElement?.remove();
  panelElement = null;
  currentNodeData = null;
}
