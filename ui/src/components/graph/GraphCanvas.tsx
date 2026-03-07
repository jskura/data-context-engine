import { useState, useRef, useEffect, useCallback } from 'react';
import cytoscape from 'cytoscape';
import coseBilkent from 'cytoscape-cose-bilkent';
import dagre from 'cytoscape-dagre';
import cola from 'cytoscape-cola';
import {
  entityTypeToLayer,
  layerToShape,
  LAYER_COLORS,
  LAYER_LABELS,
  GRAPH_EDGE_COLOR,
  GRAPH_SAME_AS_COLOR,
} from '../../lib/colors.ts';

cytoscape.use(coseBilkent);
cytoscape.use(dagre);
cytoscape.use(cola);

interface GraphCanvasProps {
  elements: cytoscape.ElementDefinition[];
  layout?: 'cose-bilkent' | 'dagre' | 'concentric' | 'breadthfirst' | 'cola';
  onNodeClick?: (nodeId: string) => void;
  onEdgeClick?: (edgeId: string, data: Record<string, unknown>) => void;
  onNodeRightClick?: (nodeId: string, position: { x: number; y: number }) => void;
  onInit?: (cy: cytoscape.Core) => void;
  selectedNodeId?: string;
  filterConfig?: {
    entityTypes?: string[];
    relationshipTypes?: string[];
    minConfidence?: number;
  };
  className?: string;
}

interface TooltipData {
  x: number;
  y: number;
  label: string;
  entityType: string;
  layer: string;
  canonicalId: string;
  sourceSystem: string;
  degree: number;
}

const LAYOUT_CONFIGS: Record<string, cytoscape.LayoutOptions> = {
  'cose-bilkent': {
    name: 'cose-bilkent',
    nodeRepulsion: 10000,
    idealEdgeLength: 130,
    animate: false,
    padding: 50,
  } as cytoscape.LayoutOptions,
  dagre: {
    name: 'dagre',
    rankDir: 'LR',
    rankSep: 150,
    animate: false,
  } as cytoscape.LayoutOptions,
  concentric: {
    name: 'concentric',
    minNodeSpacing: 50,
    animate: false,
  } as cytoscape.LayoutOptions,
  breadthfirst: {
    name: 'breadthfirst',
    directed: true,
    animate: false,
  } as cytoscape.LayoutOptions,
  cola: {
    name: 'cola',
    animate: false,
    maxSimulationTime: 2000,
  } as cytoscape.LayoutOptions,
};

function getLayerColor(el: cytoscape.NodeSingular): string {
  const eType = el.data('entity_type') as string;
  return LAYER_COLORS[entityTypeToLayer(eType)] || '#7E8A9A';
}

export default function GraphCanvas({
  elements,
  layout = 'cose-bilkent',
  onNodeClick,
  onEdgeClick,
  onNodeRightClick,
  onInit,
  selectedNodeId,
  filterConfig,
  className = '',
}: GraphCanvasProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const cyRef = useRef<cytoscape.Core | null>(null);
  const [initError, setInitError] = useState<string | null>(null);
  const [tooltip, setTooltip] = useState<TooltipData | null>(null);

  const applyFilter = useCallback((cy: cytoscape.Core) => {
    if (!filterConfig) {
      cy.elements().removeClass('filtered');
      return;
    }
    cy.nodes().forEach(node => {
      const eType = node.data('entity_type') as string;
      const hidden =
        (filterConfig.entityTypes && filterConfig.entityTypes.length > 0 && !filterConfig.entityTypes.includes(eType));
      if (hidden) node.addClass('filtered');
      else node.removeClass('filtered');
    });
    cy.edges().forEach(edge => {
      const rType = edge.data('relationship_type') as string;
      const conf = edge.data('confidence') as number;
      const hidden =
        (filterConfig.relationshipTypes && filterConfig.relationshipTypes.length > 0 && !filterConfig.relationshipTypes.includes(rType)) ||
        (filterConfig.minConfidence != null && conf < filterConfig.minConfidence);
      if (hidden) edge.addClass('filtered');
      else edge.removeClass('filtered');
    });
  }, [filterConfig]);

  // Highlight a node and its 1-hop neighborhood, dimming everything else
  const highlightNeighborhood = useCallback((cy: cytoscape.Core, nodeId: string) => {
    const node = cy.$id(nodeId);
    if (node.length === 0) return;

    cy.elements().removeClass('dimmed highlighted neighborhood sibling sibling-edge');
    cy.elements().addClass('dimmed');

    // Focal node
    node.removeClass('dimmed').addClass('highlighted');

    // 1-hop neighbors + connecting edges
    const connectedEdges = node.connectedEdges().filter((e: cytoscape.EdgeSingular) => !e.hasClass('filtered'));
    connectedEdges.removeClass('dimmed').addClass('neighborhood');
    connectedEdges.connectedNodes().not(node).forEach((n: cytoscape.NodeSingular) => {
      if (!n.hasClass('filtered')) {
        n.removeClass('dimmed').addClass('neighborhood');
      }
    });

    // SAME_AS siblings
    const sameAsEdges = connectedEdges.filter(
      (e: cytoscape.EdgeSingular) => e.data('relationship_type') === 'SAME_AS'
    );
    sameAsEdges.addClass('sibling-edge');
    sameAsEdges.connectedNodes().not(node).addClass('sibling');
  }, []);

  useEffect(() => {
    if (!containerRef.current || elements.length === 0) return;
    setInitError(null);

    const maxRels = Math.max(
      1,
      ...elements
        .filter(el => el.group === 'nodes' || !el.data.source)
        .map(el => (el.data as Record<string, unknown>).relationship_count as number || 0)
    );

    // Theme-aware label colors
    const isDark = document.documentElement.classList.contains('dark');
    const labelColor = isDark ? '#CBD5E1' : '#334155';
    const labelOutlineColor = isDark ? '#0F172A' : '#F8FAFC';

    let cy: cytoscape.Core;
    try {
    cy = cytoscape({
      container: containerRef.current,
      elements,
      style: [
        // --- Base node: ring style ---
        {
          selector: 'node',
          style: {
            'background-color': (el: cytoscape.NodeSingular) => getLayerColor(el),
            'background-opacity': 0.12,
            'border-width': 2.5,
            'border-color': (el: cytoscape.NodeSingular) => getLayerColor(el),
            'border-opacity': 0.85,
            shape: (el: cytoscape.NodeSingular) => {
              const eType = el.data('entity_type') as string;
              return layerToShape(entityTypeToLayer(eType)) as cytoscape.Css.NodeShape;
            },
            width: (el: cytoscape.NodeSingular) => {
              const rc = (el.data('relationship_count') as number) || 0;
              return 16 + (rc / maxRels) * 12;
            },
            height: (el: cytoscape.NodeSingular) => {
              const rc = (el.data('relationship_count') as number) || 0;
              return 16 + (rc / maxRels) * 12;
            },
            label: 'data(label)',
            'text-valign': 'bottom',
            'text-halign': 'center',
            'font-size': '9px',
            color: labelColor,
            'text-margin-y': 4,
            'text-max-width': '70px',
            'text-wrap': 'ellipsis',
            'text-outline-width': 2,
            'text-outline-color': labelOutlineColor,
            'text-outline-opacity': 0.6,
            'transition-property': 'background-opacity, border-opacity, opacity, text-opacity, width, height',
            'transition-duration': '200ms',
          } as cytoscape.Css.Node,
        },
        // --- Dimmed (neighborhood focus active, this node not in neighborhood) ---
        {
          selector: 'node.dimmed',
          style: {
            'background-opacity': 0.03,
            'border-opacity': 0.06,
            'text-opacity': 0.06,
            'z-index': 0,
            events: 'no',
          } as cytoscape.Css.Node,
        },
        // --- Highlighted: the clicked/focused node ---
        {
          selector: 'node.highlighted',
          style: {
            'background-opacity': 0.28,
            'border-opacity': 1,
            'border-width': 3.5,
            'text-opacity': 1,
            'overlay-color': (el: cytoscape.NodeSingular) => getLayerColor(el),
            'overlay-opacity': 0.12,
            'overlay-padding': 8,
            'z-index': 999,
            width: (el: cytoscape.NodeSingular) => {
              const rc = (el.data('relationship_count') as number) || 0;
              return (16 + (rc / maxRels) * 12) * 1.15;
            },
            height: (el: cytoscape.NodeSingular) => {
              const rc = (el.data('relationship_count') as number) || 0;
              return (16 + (rc / maxRels) * 12) * 1.15;
            },
          } as cytoscape.Css.Node,
        },
        // --- Neighborhood: 1-hop context around focused node ---
        {
          selector: 'node.neighborhood',
          style: {
            'background-opacity': 0.18,
            'border-opacity': 0.9,
            'text-opacity': 1,
            'z-index': 10,
          } as cytoscape.Css.Node,
        },
        // --- SAME_AS sibling ---
        {
          selector: 'node.sibling',
          style: {
            'border-width': 3,
            'border-color': GRAPH_SAME_AS_COLOR,
            'border-style': 'dashed',
            'background-opacity': 0.18,
            'border-opacity': 1,
            'overlay-color': GRAPH_SAME_AS_COLOR,
            'overlay-opacity': 0.1,
            'overlay-padding': 5,
            'text-opacity': 1,
            'z-index': 20,
          } as cytoscape.Css.Node,
        },
        // --- Discovery source borders ---
        {
          selector: 'node[discovery_source="embedding"]',
          style: {
            'border-width': 3,
            'border-color': '#8F7EB8',
            'border-style': 'dashed',
          } as cytoscape.Css.Node,
        },
        {
          selector: 'node[discovery_source="hybrid"]',
          style: {
            'border-width': 3,
            'border-color': '#6FA585',
            'border-style': 'solid',
          } as cytoscape.Css.Node,
        },
        // --- Filtered: hidden ---
        {
          selector: 'node.filtered',
          style: { display: 'none' } as cytoscape.Css.Node,
        },

        // --- Base edge: muted slate, thin ---
        {
          selector: 'edge',
          style: {
            width: (el: cytoscape.EdgeSingular) => {
              const c = (el.data('confidence') as number) ?? 0.5;
              return 0.75 + c * 1.25;
            },
            'line-color': GRAPH_EDGE_COLOR,
            opacity: 0.35,
            'target-arrow-shape': 'triangle',
            'target-arrow-color': GRAPH_EDGE_COLOR,
            'arrow-scale': 0.6,
            'curve-style': 'bezier',
            label: '',
            'transition-property': 'opacity, width',
            'transition-duration': '200ms',
          } as cytoscape.Css.Edge,
        },
        // --- SAME_AS: dashed amber ---
        {
          selector: 'edge[relationship_type="SAME_AS"]',
          style: {
            'line-style': 'dashed',
            'line-dash-pattern': [6, 4],
            'line-color': GRAPH_SAME_AS_COLOR,
            'target-arrow-color': GRAPH_SAME_AS_COLOR,
            'target-arrow-shape': 'diamond',
            width: 1.5,
            opacity: 0.5,
          } as cytoscape.Css.Edge,
        },
        // --- Dimmed edge ---
        {
          selector: 'edge.dimmed',
          style: {
            opacity: 0.03,
            'z-index': 0,
            events: 'no',
          } as cytoscape.Css.Edge,
        },
        // --- Neighborhood edge ---
        {
          selector: 'edge.neighborhood',
          style: {
            opacity: 0.65,
            width: (el: cytoscape.EdgeSingular) => {
              const c = (el.data('confidence') as number) ?? 0.5;
              return 1 + c * 1.5;
            },
            'z-index': 10,
          } as cytoscape.Css.Edge,
        },
        // --- SAME_AS sibling edge highlight ---
        {
          selector: 'edge.sibling-edge',
          style: {
            'line-color': GRAPH_SAME_AS_COLOR,
            'target-arrow-color': GRAPH_SAME_AS_COLOR,
            width: 2.5,
            opacity: 0.9,
            'z-index': 20,
          } as cytoscape.Css.Edge,
        },
        // --- Edge hover: show type label ---
        {
          selector: 'edge.hover',
          style: {
            label: 'data(relationship_type)',
            'font-size': '8px',
            color: labelColor,
            'text-outline-width': 1.5,
            'text-outline-color': labelOutlineColor,
            'text-outline-opacity': 0.5,
            'text-rotation': 'autorotate',
            opacity: 0.7,
          } as cytoscape.Css.Edge,
        },
        // --- Filtered edge: hidden ---
        {
          selector: 'edge.filtered',
          style: { display: 'none' } as cytoscape.Css.Edge,
        },
        // --- Suppress Cytoscape's default :selected overlay ---
        {
          selector: ':selected',
          style: { 'overlay-opacity': 0 } as cytoscape.Css.Node,
        },
      ],
      layout: LAYOUT_CONFIGS[layout] || LAYOUT_CONFIGS['cose-bilkent'],
      minZoom: 0.1,
      maxZoom: 5,
    });

    // --- Node click: neighborhood focus ---
    cy.on('tap', 'node', (evt) => {
      const node = evt.target;
      highlightNeighborhood(cy, node.id());
      onNodeClick?.(node.id());
    });

    // --- Edge click ---
    cy.on('tap', 'edge', (evt) => {
      const edge = evt.target;
      onEdgeClick?.(edge.id(), edge.data());
    });

    // --- Right-click ---
    cy.on('cxttap', 'node', (evt) => {
      const nodeId = evt.target.id();
      const pos = evt.renderedPosition || evt.position;
      onNodeRightClick?.(nodeId, { x: pos.x, y: pos.y });
    });

    // --- Background click: clear all highlights ---
    cy.on('tap', (evt) => {
      if (evt.target === cy) {
        cy.elements().removeClass('dimmed highlighted neighborhood sibling sibling-edge');
      }
    });

    // --- Box selection: highlight all selected nodes' neighborhoods ---
    cy.on('boxend', () => {
      const selected = cy.$(':selected');
      if (selected.nonempty()) {
        cy.elements().removeClass('dimmed highlighted neighborhood sibling sibling-edge');
        cy.elements().addClass('dimmed');

        selected.nodes().forEach((node: cytoscape.NodeSingular) => {
          node.removeClass('dimmed').addClass('highlighted');
          const connectedEdges = node.connectedEdges().filter((e: cytoscape.EdgeSingular) => !e.hasClass('filtered'));
          connectedEdges.removeClass('dimmed').addClass('neighborhood');
          connectedEdges.connectedNodes().forEach((n: cytoscape.NodeSingular) => {
            if (!n.hasClass('filtered') && !n.hasClass('highlighted')) {
              n.removeClass('dimmed').addClass('neighborhood');
            }
          });
        });

        // Clear Cytoscape's built-in :selected state (we use our own classes)
        selected.unselect();
      }
    });

    // --- Edge hover ---
    cy.on('mouseover', 'edge', (evt) => evt.target.addClass('hover'));
    cy.on('mouseout', 'edge', (evt) => evt.target.removeClass('hover'));

    // --- Node hover: tooltip ---
    cy.on('mouseover', 'node', (evt) => {
      const node = evt.target;
      const pos = node.renderedPosition();
      const eType = (node.data('entity_type') as string) || 'unknown';
      setTooltip({
        x: pos.x,
        y: pos.y,
        label: (node.data('label') as string) || node.id(),
        entityType: eType,
        layer: entityTypeToLayer(eType),
        canonicalId: node.id(),
        sourceSystem: (node.data('source_system') as string) || '',
        degree: node.degree(),
      });
    });
    cy.on('mouseout', 'node', () => setTooltip(null));
    cy.on('viewport', () => setTooltip(null));

    cyRef.current = cy;
    onInit?.(cy);
    applyFilter(cy);
    } catch (err) {
      setInitError(err instanceof Error ? err.message : 'Failed to initialize graph');
      return;
    }

    return () => {
      cy.destroy();
      cyRef.current = null;
    };
  }, [elements, layout, onNodeClick, onEdgeClick, onNodeRightClick, onInit, applyFilter, highlightNeighborhood]);

  // External selection (URL param, etc.)
  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) return;

    cy.elements().removeClass('dimmed highlighted neighborhood sibling sibling-edge');

    if (selectedNodeId) {
      highlightNeighborhood(cy, selectedNodeId);
    }
  }, [selectedNodeId, highlightNeighborhood]);

  useEffect(() => {
    const cy = cyRef.current;
    if (cy) applyFilter(cy);
  }, [filterConfig, applyFilter]);

  if (initError) {
    return (
      <div className={`w-full h-full min-h-[400px] bg-[var(--bg-card)] rounded-xl border border-red-500/30 flex items-center justify-center ${className}`}>
        <p className="text-sm text-red-400">Graph error: {initError}</p>
      </div>
    );
  }

  return (
    <div className={`relative w-full h-full min-h-[400px] ${className}`}>
      {/* Cytoscape canvas */}
      <div
        ref={containerRef}
        className="w-full h-full bg-[var(--bg-card)] rounded-xl border border-[var(--border)]"
      />

      {/* Hover tooltip */}
      {tooltip && (
        <div
          className="absolute z-30 pointer-events-none"
          style={{
            left: Math.min(tooltip.x + 14, (containerRef.current?.offsetWidth ?? 400) - 220),
            top: Math.max(tooltip.y - 12, 8),
          }}
        >
          <div className="bg-[var(--bg-surface)] border border-[var(--border)] rounded-lg shadow-xl px-3 py-2.5 min-w-[160px] max-w-[260px] backdrop-blur-sm">
            {/* Layer badge */}
            <div className="flex items-center gap-1.5 mb-1">
              <span
                className="w-2 h-2 rounded-full shrink-0"
                style={{ backgroundColor: LAYER_COLORS[tooltip.layer] || '#7E8A9A' }}
              />
              <span
                className="text-[10px] font-medium uppercase tracking-wider"
                style={{ color: LAYER_COLORS[tooltip.layer] || '#7E8A9A' }}
              >
                {LAYER_LABELS[tooltip.layer] || tooltip.layer}
              </span>
              <span className="text-[10px] text-[var(--text-muted)] ml-auto">
                {tooltip.entityType}
              </span>
            </div>
            {/* Canonical ID */}
            <div className="text-[11px] font-mono text-[var(--text-secondary)] truncate" title={tooltip.canonicalId}>
              {tooltip.canonicalId}
            </div>
            {/* Degree */}
            <div className="text-[10px] text-[var(--text-muted)] mt-1">
              {tooltip.degree} connection{tooltip.degree !== 1 ? 's' : ''}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export function fitGraph(cy: cytoscape.Core | null) {
  cy?.fit(undefined, 40);
}

export function zoomIn(cy: cytoscape.Core | null) {
  if (!cy) return;
  cy.zoom({ level: cy.zoom() * 1.3, renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 } });
}

export function zoomOut(cy: cytoscape.Core | null) {
  if (!cy) return;
  cy.zoom({ level: cy.zoom() / 1.3, renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 } });
}
