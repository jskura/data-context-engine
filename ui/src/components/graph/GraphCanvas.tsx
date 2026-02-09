import { useState, useRef, useEffect, useCallback } from 'react';
import cytoscape from 'cytoscape';
import coseBilkent from 'cytoscape-cose-bilkent';
import dagre from 'cytoscape-dagre';
import cola from 'cytoscape-cola';
import { entityTypeToLayer, layerToShape, LAYER_COLORS, confidenceColor } from '../../lib/colors.ts';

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

const LAYOUT_CONFIGS: Record<string, cytoscape.LayoutOptions> = {
  'cose-bilkent': {
    name: 'cose-bilkent',
    nodeRepulsion: 8000,
    idealEdgeLength: 100,
    animate: false,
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

  useEffect(() => {
    if (!containerRef.current || elements.length === 0) return;
    setInitError(null);

    const maxRels = Math.max(
      1,
      ...elements
        .filter(el => el.group === 'nodes' || !el.data.source)
        .map(el => (el.data as Record<string, unknown>).relationship_count as number || 0)
    );

    let cy: cytoscape.Core;
    try {
    cy = cytoscape({
      container: containerRef.current,
      elements,
      style: [
        {
          selector: 'node',
          style: {
            label: 'data(label)',
            'text-valign': 'bottom',
            'text-halign': 'center',
            'font-size': '10px',
            color: '#94A3B8',
            'text-margin-y': 6,
            'text-max-width': '80px',
            'text-wrap': 'ellipsis',
            shape: (el: cytoscape.NodeSingular) => {
              const eType = el.data('entity_type') as string;
              return layerToShape(entityTypeToLayer(eType)) as cytoscape.Css.NodeShape;
            },
            width: (el: cytoscape.NodeSingular) => {
              const rc = (el.data('relationship_count') as number) || 0;
              return 30 + (rc / maxRels) * 30;
            },
            height: (el: cytoscape.NodeSingular) => {
              const rc = (el.data('relationship_count') as number) || 0;
              return 30 + (rc / maxRels) * 30;
            },
            'background-color': (el: cytoscape.NodeSingular) => {
              const eType = el.data('entity_type') as string;
              const layer = entityTypeToLayer(eType);
              return LAYER_COLORS[layer] || '#64748B';
            },
          } as cytoscape.Css.Node,
        },
        {
          selector: 'node.selected',
          style: {
            'border-width': 3,
            'border-color': '#60A5FA',
            'border-opacity': 1,
            'overlay-color': '#3B82F6',
            'overlay-opacity': 0.12,
            'overlay-padding': 10,
            'underlay-color': '#3B82F6',
            'underlay-opacity': 0.06,
            'underlay-padding': 18,
            'z-index': 999,
            width: (el: cytoscape.NodeSingular) => {
              const rc = (el.data('relationship_count') as number) || 0;
              return (30 + (rc / maxRels) * 30) * 1.12;
            },
            height: (el: cytoscape.NodeSingular) => {
              const rc = (el.data('relationship_count') as number) || 0;
              return (30 + (rc / maxRels) * 30) * 1.12;
            },
          } as cytoscape.Css.Node,
        },
        {
          selector: 'node.sibling',
          style: {
            'border-width': 3,
            'border-color': '#F59E0B',
            'border-style': 'dashed',
            'background-opacity': 1,
            'overlay-color': '#F59E0B',
            'overlay-opacity': 0.15,
            'overlay-padding': 6,
          } as cytoscape.Css.Node,
        },
        {
          selector: 'node[discovery_source="embedding"]',
          style: {
            'border-width': 3,
            'border-color': '#A855F7',
            'border-style': 'dashed',
          } as cytoscape.Css.Node,
        },
        {
          selector: 'node[discovery_source="hybrid"]',
          style: {
            'border-width': 3,
            'border-color': '#22C55E',
            'border-style': 'solid',
          } as cytoscape.Css.Node,
        },
        {
          selector: 'node.filtered',
          style: { display: 'none' } as cytoscape.Css.Node,
        },
        {
          selector: 'edge',
          style: {
            width: (el: cytoscape.EdgeSingular) => {
              const c = (el.data('confidence') as number) ?? 0.5;
              return c * 3 + 1;
            },
            'line-color': (el: cytoscape.EdgeSingular) => {
              const c = (el.data('confidence') as number) ?? 0.5;
              return confidenceColor(c);
            },
            opacity: (el: cytoscape.EdgeSingular) => {
              const c = (el.data('confidence') as number) ?? 0.5;
              return c * 0.7 + 0.3;
            },
            'target-arrow-shape': 'triangle',
            'target-arrow-color': (el: cytoscape.EdgeSingular) => {
              const c = (el.data('confidence') as number) ?? 0.5;
              return confidenceColor(c);
            },
            'curve-style': 'bezier',
            label: '',
          } as cytoscape.Css.Edge,
        },
        {
          selector: 'edge[relationship_type="SAME_AS"]',
          style: {
            'line-style': 'dashed',
            'line-dash-pattern': [6, 4],
            'line-color': '#F59E0B',
            'target-arrow-color': '#F59E0B',
            'target-arrow-shape': 'diamond',
            width: 2.5,
            opacity: 0.9,
          } as cytoscape.Css.Edge,
        },
        {
          selector: 'edge.sibling-edge',
          style: {
            'line-color': '#F59E0B',
            'target-arrow-color': '#F59E0B',
            width: 3.5,
            opacity: 1,
            'z-index': 10,
          } as cytoscape.Css.Edge,
        },
        {
          selector: 'edge.hover',
          style: {
            label: 'data(relationship_type)',
            'font-size': '9px',
            color: '#94A3B8',
            'text-rotation': 'autorotate',
          } as cytoscape.Css.Edge,
        },
        {
          selector: 'edge.filtered',
          style: { display: 'none' } as cytoscape.Css.Edge,
        },
      ],
      layout: LAYOUT_CONFIGS[layout] || LAYOUT_CONFIGS['cose-bilkent'],
      minZoom: 0.1,
      maxZoom: 5,
    });

    cy.on('tap', 'node', (evt) => {
      const node = evt.target;
      const nodeId = node.id();

      // Select clicked node
      cy.nodes().removeClass('selected');
      node.addClass('selected');

      // Clear previous sibling highlights
      cy.elements().removeClass('sibling').removeClass('sibling-edge');

      // Find SAME_AS siblings (connected via SAME_AS in either direction)
      const sameAsEdges = node.connectedEdges().filter(
        (e: cytoscape.EdgeSingular) => e.data('relationship_type') === 'SAME_AS'
      );
      sameAsEdges.addClass('sibling-edge');
      sameAsEdges.connectedNodes().not(node).addClass('sibling');

      onNodeClick?.(nodeId);
    });

    cy.on('tap', 'edge', (evt) => {
      const edge = evt.target;
      onEdgeClick?.(edge.id(), edge.data());
    });

    cy.on('cxttap', 'node', (evt) => {
      const nodeId = evt.target.id();
      const pos = evt.renderedPosition || evt.position;
      onNodeRightClick?.(nodeId, { x: pos.x, y: pos.y });
    });

    cy.on('tap', (evt) => {
      if (evt.target === cy) {
        cy.nodes().removeClass('selected');
        cy.elements().removeClass('sibling').removeClass('sibling-edge');
      }
    });

    cy.on('mouseover', 'edge', (evt) => evt.target.addClass('hover'));
    cy.on('mouseout', 'edge', (evt) => evt.target.removeClass('hover'));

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
  }, [elements, layout, onNodeClick, onEdgeClick, onNodeRightClick, onInit, applyFilter]);

  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) return;
    cy.nodes().removeClass('selected');
    if (selectedNodeId) {
      cy.$id(selectedNodeId).addClass('selected');
    }
  }, [selectedNodeId]);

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
    <div
      ref={containerRef}
      className={`w-full h-full min-h-[400px] bg-[var(--bg-card)] rounded-xl border border-[var(--border)] ${className}`}
    />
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
