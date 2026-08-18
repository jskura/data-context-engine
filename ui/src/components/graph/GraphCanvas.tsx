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

export interface PathHighlight {
  sourceId: string;
  targetId: string;
  pathNodes: string[];
  pathEdgeKeys: string[];
  pathRelationships?: Array<{
    source_id: string;
    target_id: string;
    relationship_type: string;
  }>;
  score?: number;
  hopCount?: number;
}

interface GraphCanvasProps {
  elements: cytoscape.ElementDefinition[];
  layout?: 'cose-bilkent' | 'dagre' | 'concentric' | 'breadthfirst' | 'cola';
  mode?: 'full' | 'joins';
  maxFrequency?: number;
  pathHighlight?: PathHighlight | null;
  onNodeClick?: (nodeId: string) => void;
  onEdgeClick?: (edgeId: string, data: Record<string, unknown>) => void;
  onNodeRightClick?: (nodeId: string, position: { x: number; y: number }) => void;
  onBackgroundClick?: () => void;
  onInit?: (cy: cytoscape.Core) => void;
  selectedNodeId?: string;
  pathSelecting?: boolean;       // true when user is selecting source/target for pathfinding
  stageMode?: boolean;           // Package Builder stage glow styles
  filterConfig?: {
    entityTypes?: string[];
    relationshipTypes?: string[];
    minConfidence?: number;
    minFrequency?: number;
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

/** Parse a canonical ID into source system badge and display path.
 *  e.g. "bigquery:project.dataset.table" → { system: "bigquery", path: "project.dataset.table" }
 *  Falls back to sourceSystem node data if no prefix delimiter found. */
function parseCanonicalId(canonicalId: string, sourceSystem: string): { system: string; path: string } {
  const colonIdx = canonicalId.indexOf(':');
  if (colonIdx > 0 && colonIdx < canonicalId.length - 1) {
    return {
      system: canonicalId.slice(0, colonIdx),
      path: canonicalId.slice(colonIdx + 1),
    };
  }
  return { system: sourceSystem, path: canonicalId };
}

interface EdgeTooltipData {
  x: number;
  y: number;
  relationshipType: string;
  frequency: number;
  joinTypes: Record<string, number> | null;
  confidence: number;
  lastSeen: string | null;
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

const PHYSICAL_EDGE_COLOR = '#6E8FA5';
const PATH_HIGHLIGHT_COLOR = '#C4A46C';

function getLayerColor(el: cytoscape.NodeSingular): string {
  const eType = el.data('entity_type') as string;
  return LAYER_COLORS[entityTypeToLayer(eType)] || '#7E8A9A';
}

interface StyleOptions {
  isJoins: boolean;
  stageMode: boolean;
  sizeField: string;
  maxSizeVal: number;
  maxF: number;
  isDark: boolean;
}

function computeMaxSizeVal(elements: cytoscape.ElementDefinition[], sizeField: string): number {
  return Math.max(
    1,
    ...elements
      .filter(el => el.group === 'nodes' || !el.data.source)
      .map(el => (el.data as Record<string, unknown>)[sizeField] as number || 0)
  );
}

// eslint-disable-next-line @typescript-eslint/no-explicit-any
function buildStylesheet({ isJoins, stageMode, sizeField, maxSizeVal, maxF, isDark }: StyleOptions): any[] {
  const labelColor = isDark ? '#CBD5E1' : '#334155';
  const labelOutlineColor = isDark ? '#0F172A' : '#F8FAFC';

  const nodeSize = (el: cytoscape.NodeSingular) => {
    const val = (el.data(sizeField) as number) || 0;
    return 16 + (val / maxSizeVal) * 12;
  };

  const baseEdgeStyle = {
    width: (el: cytoscape.EdgeSingular) => {
      const c = (el.data('confidence') as number) ?? 0.5;
      return 0.75 + c * 1.25;
    },
    'line-color': isJoins ? PHYSICAL_EDGE_COLOR : GRAPH_EDGE_COLOR,
    opacity: isJoins
      ? (el: cytoscape.EdgeSingular) => {
          const freq = (el.data('frequency') as number)
            ?? (el.data('co_occurrence_count') as number)
            ?? 0;
          return 0.08 + (Math.log(freq + 1) / Math.log(maxF + 1)) * 0.77;
        }
      : 0.35,
    'target-arrow-shape': 'triangle',
    'target-arrow-color': isJoins ? PHYSICAL_EDGE_COLOR : GRAPH_EDGE_COLOR,
    'arrow-scale': 0.6,
    'curve-style': 'bezier',
    label: '',
    'transition-property': 'opacity, width',
    'transition-duration': '200ms',
  };

  return [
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
        width: nodeSize,
        height: nodeSize,
        label: 'data(label)',
        'text-valign': 'bottom',
        'text-halign': 'center',
        'font-size': '9px',
        color: labelColor,
        'text-margin-y': 4,
        'text-max-width': '140px',
        'text-wrap': 'ellipsis',
        'text-outline-width': 2,
        'text-outline-color': labelOutlineColor,
        'text-outline-opacity': 0.6,
        'transition-property': 'background-opacity, border-opacity, opacity, text-opacity, width, height',
        'transition-duration': '200ms',
      },
    },
    // --- Dimmed ---
    {
      selector: 'node.dimmed',
      style: {
        'background-opacity': 0.03,
        'border-opacity': 0.06,
        'text-opacity': 0.06,
        'z-index': 0,
        events: 'no',
      },
    },
    // --- Highlighted ---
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
        width: (el: cytoscape.NodeSingular) => nodeSize(el) * 1.15,
        height: (el: cytoscape.NodeSingular) => nodeSize(el) * 1.15,
      },
    },
    // --- Neighborhood ---
    {
      selector: 'node.neighborhood',
      style: {
        'background-opacity': 0.18,
        'border-opacity': 0.9,
        'text-opacity': 1,
        'z-index': 10,
      },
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
      },
    },
    // --- Discovery source borders ---
    {
      selector: 'node[discovery_source="embedding"]',
      style: {
        'border-width': 3,
        'border-color': '#8F7EB8',
        'border-style': 'dashed',
      },
    },
    {
      selector: 'node[discovery_source="hybrid"]',
      style: {
        'border-width': 3,
        'border-color': '#6FA585',
        'border-style': 'solid',
      },
    },
    // --- Filtered: hidden ---
    { selector: 'node.filtered', style: { display: 'none' } as cytoscape.Css.Node },

    // --- Path highlight styles ---
    {
      selector: 'node.path-source, node.path-target',
      style: {
        'border-width': 3.5,
        'border-opacity': 1,
        'background-opacity': 0.25,
        'text-opacity': 1,
        'overlay-color': (el: cytoscape.NodeSingular) => getLayerColor(el),
        'overlay-opacity': 0.12,
        'overlay-padding': 8,
        'z-index': 999,
      },
    },
    {
      selector: 'node.path-waypoint',
      style: {
        'border-opacity': 0.9,
        'border-width': 2.5,
        'background-opacity': 0.18,
        'text-opacity': 1,
        'z-index': 100,
      },
    },
    {
      selector: 'node.path-dimmed',
      style: {
        'background-opacity': 0.03,
        'border-opacity': 0.06,
        'text-opacity': 0.06,
        'z-index': 0,
        events: 'no',
      },
    },
    {
      selector: 'node.path-source-pending',
      style: {
        'border-width': 3,
        'border-opacity': 0.8,
        'overlay-color': (el: cytoscape.NodeSingular) => getLayerColor(el),
        'overlay-opacity': 0.1,
        'overlay-padding': 6,
        'z-index': 500,
      },
    },
    {
      selector: 'edge.path-active',
      style: {
        'line-color': PATH_HIGHLIGHT_COLOR,
        'target-arrow-color': PATH_HIGHLIGHT_COLOR,
        width: 3,
        opacity: 0.85,
        'z-index': 999,
      },
    },
    {
      selector: 'edge.path-dimmed',
      style: {
        opacity: 0.03,
        'z-index': 0,
        events: 'no',
      },
    },

    // --- Base edge ---
    { selector: 'edge', style: baseEdgeStyle },
    ...(isJoins ? [
      // QUERIED_TOGETHER: dashed in joins mode
      {
        selector: 'edge[relationship_type="QUERIED_TOGETHER"]',
        style: {
          'line-style': 'dashed',
          'line-dash-pattern': [6, 4],
        },
      },
    ] : [
      // SAME_AS: dashed amber (full mode only)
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
        },
      },
    ]),
    // --- Dimmed edge ---
    {
      selector: 'edge.dimmed',
      style: { opacity: 0.03, 'z-index': 0, events: 'no' },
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
      },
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
      },
    },
    // --- Edge hover: show type label (full mode) ---
    ...(!isJoins ? [{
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
      },
    }] : []),
    // --- Filtered edge: hidden ---
    { selector: 'edge.filtered', style: { display: 'none' } as cytoscape.Css.Edge },
    // --- Stage glow styles (Package Builder) ---
    ...(stageMode ? [
      {
        selector: 'node.stage-active',
        style: {
          'border-width': 5,
          'border-opacity': 1,
          'background-opacity': 0.4,
          'text-opacity': 1,
          'overlay-opacity': 0.2,
          'overlay-padding': 10,
          'z-index': 999,
          width: 28,
          height: 28,
        },
      },
      {
        selector: 'node.stage-settled',
        style: {
          'border-width': 3,
          'border-opacity': 0.8,
          'background-opacity': 0.2,
          'text-opacity': 0.9,
          'z-index': 100,
          width: 24,
          height: 24,
        },
      },
      {
        selector: 'edge.stage-active',
        style: { opacity: 0.9, width: 3, 'z-index': 999 },
      },
      {
        selector: 'edge.stage-settled',
        style: { opacity: 0.5, width: 2, 'z-index': 100 },
      },
      // --- Package dimmed: ghostly but visible background graph ---
      {
        selector: 'node.pkg-dimmed',
        style: {
          'background-opacity': 0.06,
          'border-opacity': 0.15,
          'text-opacity': 0.2,
          'z-index': 0,
        },
      },
      {
        selector: 'edge.pkg-dimmed',
        style: { opacity: 0.08, 'z-index': 0 },
      },
    ] : []),
    // --- Suppress default :selected overlay ---
    { selector: ':selected', style: { 'overlay-opacity': 0 } as cytoscape.Css.Node },
  ];
}

export default function GraphCanvas({
  elements,
  layout = 'cose-bilkent',
  mode = 'full',
  maxFrequency = 1,
  pathHighlight,
  onNodeClick,
  onEdgeClick,
  onNodeRightClick,
  onBackgroundClick,
  onInit,
  selectedNodeId,
  pathSelecting = false,
  stageMode = false,
  filterConfig,
  className = '',
}: GraphCanvasProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const cyRef = useRef<cytoscape.Core | null>(null);
  // Suppress neighborhood focus when pathfinding is active (selecting or path displayed)
  const suppressNeighborhoodRef = useRef(false);
  suppressNeighborhoodRef.current = pathSelecting || pathHighlight != null;
  const [initError, setInitError] = useState<string | null>(null);
  const [tooltip, setTooltip] = useState<TooltipData | null>(null);
  const [edgeTooltip, setEdgeTooltip] = useState<EdgeTooltipData | null>(null);

  // Latest-value refs: the Cytoscape instance is expensive to rebuild, so event
  // handlers and filters read through refs instead of the instance depending on
  // (frequently changing) prop identities. This keeps the graph stable across
  // parent re-renders — no destroy/recreate, no layout re-run, no flicker.
  const callbacksRef = useRef({ onNodeClick, onEdgeClick, onNodeRightClick, onBackgroundClick, onInit });
  callbacksRef.current = { onNodeClick, onEdgeClick, onNodeRightClick, onBackgroundClick, onInit };
  const layoutRef = useRef(layout);
  layoutRef.current = layout;
  // Layout already applied to the current instance (skip redundant re-runs)
  const appliedLayoutRef = useRef<string | null>(null);
  const filterConfigRef = useRef(filterConfig);
  filterConfigRef.current = filterConfig;

  const applyFilter = useCallback((cy: cytoscape.Core) => {
    const config = filterConfigRef.current;
    if (!config) {
      cy.elements().removeClass('filtered');
      return;
    }
    cy.nodes().forEach(node => {
      const eType = node.data('entity_type') as string;
      const hidden =
        (config.entityTypes && config.entityTypes.length > 0 && !config.entityTypes.includes(eType));
      if (hidden) node.addClass('filtered');
      else node.removeClass('filtered');
    });
    cy.edges().forEach(edge => {
      const rType = edge.data('relationship_type') as string;
      const conf = edge.data('confidence') as number;
      let hidden =
        (config.relationshipTypes && config.relationshipTypes.length > 0 && !config.relationshipTypes.includes(rType)) ||
        (config.minConfidence != null && conf < config.minConfidence);
      // Frequency filter for joins mode
      if (!hidden && config.minFrequency != null && config.minFrequency > 0) {
        const freq = (edge.data('frequency') as number)
          ?? (edge.data('co_occurrence_count') as number)
          ?? 0;
        if (freq < config.minFrequency) hidden = true;
      }
      if (hidden) edge.addClass('filtered');
      else edge.removeClass('filtered');
    });
  }, []);

  const highlightNeighborhood = useCallback((cy: cytoscape.Core, nodeId: string) => {
    const node = cy.$id(nodeId);
    if (node.length === 0) return;

    cy.elements().removeClass('dimmed highlighted neighborhood sibling sibling-edge');
    cy.elements().addClass('dimmed');

    node.removeClass('dimmed').addClass('highlighted');

    const connectedEdges = node.connectedEdges().filter((e: cytoscape.EdgeSingular) => !e.hasClass('filtered'));
    connectedEdges.removeClass('dimmed').addClass('neighborhood');
    connectedEdges.connectedNodes().not(node).forEach((n: cytoscape.NodeSingular) => {
      if (!n.hasClass('filtered')) {
        n.removeClass('dimmed').addClass('neighborhood');
      }
    });

    const sameAsEdges = connectedEdges.filter(
      (e: cytoscape.EdgeSingular) => e.data('relationship_type') === 'SAME_AS'
    );
    sameAsEdges.addClass('sibling-edge');
    sameAsEdges.connectedNodes().not(node).addClass('sibling');
  }, []);

  const applyPathHighlight = useCallback((cy: cytoscape.Core, path: PathHighlight) => {
    cy.elements().removeClass('dimmed highlighted neighborhood sibling sibling-edge path-source path-target path-waypoint path-active path-dimmed');
    cy.elements().addClass('path-dimmed');

    cy.$id(path.sourceId).removeClass('path-dimmed').addClass('path-source');
    cy.$id(path.targetId).removeClass('path-dimmed').addClass('path-target');

    for (const nodeId of path.pathNodes) {
      if (nodeId !== path.sourceId && nodeId !== path.targetId) {
        cy.$id(nodeId).removeClass('path-dimmed').addClass('path-waypoint');
      }
    }

    for (const edgeKey of path.pathEdgeKeys) {
      let edge = cy.$id(edgeKey);
      if (edge.length === 0 && path.pathRelationships) {
        const rel = path.pathRelationships.find(r =>
          `${r.source_id}-${r.target_id}-${r.relationship_type}` === edgeKey
        );
        if (rel) {
          edge = cy.$id(`${rel.target_id}-${rel.source_id}-${rel.relationship_type}`);
        }
      }
      edge.removeClass('path-dimmed').addClass('path-active');
    }
  }, []);

  // Destroy the instance when mode/stageMode change (event wiring and style
  // branches differ per mode) and on unmount. The sync effect below rebuilds it.
  useEffect(() => {
    return () => {
      cyRef.current?.destroy();
      cyRef.current = null;
    };
  }, [mode, stageMode]);

  // Create the instance on first data, then sync incrementally on element
  // changes — preserving node positions, zoom, and pan.
  useEffect(() => {
    const container = containerRef.current;
    if (!container || elements.length === 0) return;

    const isJoins = mode === 'joins';
    const sizeField = isJoins ? 'total_join_frequency' : 'relationship_count';
    const styleOpts: StyleOptions = {
      isJoins,
      stageMode,
      sizeField,
      maxSizeVal: computeMaxSizeVal(elements, sizeField),
      maxF: Math.max(1, maxFrequency),
      isDark: document.documentElement.classList.contains('dark'),
    };

    const existing = cyRef.current;
    if (existing) {
      // Incremental sync. Requires stable ids on every element; if any are
      // missing, fall back to wholesale replacement.
      const allHaveIds = elements.every(el => el.data.id != null);
      if (allHaveIds) {
        const incoming = new Map(elements.map(el => [el.data.id as string, el]));
        const toRemove = existing.elements().filter(el => !incoming.has(el.id()));
        const existingIds = new Set<string>();
        existing.elements().forEach(el => {
          existingIds.add(el.id());
          const def = incoming.get(el.id());
          if (def) {
            // id/source/target are immutable in Cytoscape — update the rest
            const { id: _id, source: _s, target: _t, ...rest } = def.data as Record<string, unknown>;
            el.data(rest);
          }
        });
        const toAdd = elements.filter(el => !existingIds.has(el.data.id as string));

        if (toRemove.length > 0) existing.remove(toRemove);
        if (toAdd.length > 0) existing.add(toAdd);
        existing.style(buildStylesheet(styleOpts));

        if (toAdd.length > 0 || toRemove.length > 0) {
          // randomize:false keeps existing positions as the starting point
          // (cose-bilkent) so the graph doesn't jump when nodes are added.
          const config = LAYOUT_CONFIGS[layoutRef.current] || LAYOUT_CONFIGS['cose-bilkent'];
          existing.layout({ ...config, randomize: false } as cytoscape.LayoutOptions).run();
        }
      } else {
        existing.elements().remove();
        existing.add(elements);
        existing.style(buildStylesheet(styleOpts));
        const config = LAYOUT_CONFIGS[layoutRef.current] || LAYOUT_CONFIGS['cose-bilkent'];
        existing.layout(config).run();
      }
      applyFilter(existing);
      return;
    }

    setInitError(null);
    let cy: cytoscape.Core;
    try {
      cy = cytoscape({
        container,
        elements,
        style: buildStylesheet(styleOpts),
        layout: LAYOUT_CONFIGS[layoutRef.current] || LAYOUT_CONFIGS['cose-bilkent'],
        minZoom: 0.1,
        maxZoom: 5,
      });
    } catch (err) {
      setInitError(err instanceof Error ? err.message : 'Failed to initialize graph');
      return;
    }

    // --- Node click ---
    cy.on('tap', 'node', (evt) => {
      const node = evt.target;
      if (!suppressNeighborhoodRef.current) {
        highlightNeighborhood(cy, node.id());
      }
      callbacksRef.current.onNodeClick?.(node.id());
    });

    // --- Edge click ---
    cy.on('tap', 'edge', (evt) => {
      const edge = evt.target;
      callbacksRef.current.onEdgeClick?.(edge.id(), edge.data());
    });

    // --- Right-click ---
    cy.on('cxttap', 'node', (evt) => {
      const nodeId = evt.target.id();
      const pos = evt.renderedPosition || evt.position;
      callbacksRef.current.onNodeRightClick?.(nodeId, { x: pos.x, y: pos.y });
    });

    // --- Background click ---
    cy.on('tap', (evt) => {
      if (evt.target === cy) {
        cy.elements().removeClass('dimmed highlighted neighborhood sibling sibling-edge path-source path-target path-waypoint path-active path-dimmed path-source-pending');
        callbacksRef.current.onBackgroundClick?.();
      }
    });

    // --- Box selection ---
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

        selected.unselect();
      }
    });

    // --- Edge hover ---
    if (isJoins) {
      // Joins mode: HTML tooltip with frequency data
      cy.on('mouseover', 'edge', (evt) => {
        const edge = evt.target;
        const midpoint = edge.renderedMidpoint();
        const joinTypesRaw = edge.data('join_types') as string | undefined;
        let joinTypes: Record<string, number> | null = null;
        if (joinTypesRaw) {
          try { joinTypes = JSON.parse(joinTypesRaw); } catch { /* ignore */ }
        }
        setEdgeTooltip({
          x: midpoint.x,
          y: midpoint.y,
          relationshipType: edge.data('relationship_type') as string,
          frequency: (edge.data('frequency') as number) ?? (edge.data('co_occurrence_count') as number) ?? 0,
          joinTypes,
          confidence: (edge.data('confidence') as number) ?? 0,
          lastSeen: (edge.data('last_seen') as string) ?? null,
        });
      });
      cy.on('mouseout', 'edge', () => setEdgeTooltip(null));
    } else {
      // Full mode: Cytoscape label on hover
      cy.on('mouseover', 'edge', (evt) => evt.target.addClass('hover'));
      cy.on('mouseout', 'edge', (evt) => evt.target.removeClass('hover'));
    }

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
    cy.on('viewport', () => { setTooltip(null); setEdgeTooltip(null); });

    cyRef.current = cy;
    appliedLayoutRef.current = layoutRef.current;
    callbacksRef.current.onInit?.(cy);
    applyFilter(cy);
  }, [elements, mode, maxFrequency, stageMode, applyFilter, highlightNeighborhood]);

  // Layout change: re-run layout on the existing instance
  useEffect(() => {
    const cy = cyRef.current;
    if (!cy || appliedLayoutRef.current === layout) return;
    appliedLayoutRef.current = layout;
    const config = LAYOUT_CONFIGS[layout] || LAYOUT_CONFIGS['cose-bilkent'];
    cy.layout(config).run();
  }, [layout]);

  // Theme change: recompute label colors without rebuilding the instance
  useEffect(() => {
    const observer = new MutationObserver(() => {
      const cy = cyRef.current;
      if (!cy) return;
      const isJoins = mode === 'joins';
      const sizeField = isJoins ? 'total_join_frequency' : 'relationship_count';
      cy.style(buildStylesheet({
        isJoins,
        stageMode,
        sizeField,
        maxSizeVal: computeMaxSizeVal(elements, sizeField),
        maxF: Math.max(1, maxFrequency),
        isDark: document.documentElement.classList.contains('dark'),
      }));
    });
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ['class'] });
    return () => observer.disconnect();
  }, [elements, mode, maxFrequency, stageMode]);

  // External selection (URL param, etc.)
  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) return;

    cy.elements().removeClass('dimmed highlighted neighborhood sibling sibling-edge');

    if (selectedNodeId) {
      highlightNeighborhood(cy, selectedNodeId);
    }
  }, [selectedNodeId, highlightNeighborhood]);

  // Path highlight
  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) return;

    cy.elements().removeClass('path-source path-target path-waypoint path-active path-dimmed path-source-pending');

    if (pathHighlight) {
      applyPathHighlight(cy, pathHighlight);
    }
  }, [pathHighlight, applyPathHighlight]);

  // Filter changes: skip re-application when the config is deep-equal (parents
  // often rebuild the object each render)
  const lastFilterJsonRef = useRef<string | undefined>(undefined);
  useEffect(() => {
    const json = filterConfig ? JSON.stringify(filterConfig) : undefined;
    if (json === lastFilterJsonRef.current) return;
    lastFilterJsonRef.current = json;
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
      <div
        ref={containerRef}
        className="w-full h-full bg-[var(--bg-card)] rounded-xl border border-[var(--border)]"
      />

      {/* Node hover tooltip */}
      {tooltip && (() => {
        const parsed = parseCanonicalId(tooltip.canonicalId, tooltip.sourceSystem);
        return (
        <div
          className="absolute z-30 pointer-events-none"
          style={{
            left: Math.min(tooltip.x + 14, (containerRef.current?.offsetWidth ?? 400) - 440),
            top: Math.max(tooltip.y - 12, 8),
          }}
        >
          <div className="bg-[var(--bg-surface)] border border-[var(--border)] rounded-lg shadow-xl px-3 py-2.5 min-w-[200px] max-w-[440px] backdrop-blur-sm">
            <div className="flex items-center gap-1.5 mb-1 flex-wrap">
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
              {parsed.system && (
                <span className="text-[9px] font-semibold uppercase tracking-wide px-1.5 py-0.5 rounded bg-[var(--bg-card)] text-[var(--text-secondary)] border border-[var(--border)]">
                  {parsed.system}
                </span>
              )}
              <span className="text-[10px] text-[var(--text-muted)] ml-auto">
                {tooltip.entityType}
              </span>
            </div>
            <div className="text-[13px] font-semibold text-[var(--text-primary)] mt-1.5 break-words leading-snug">
              {tooltip.label}
            </div>
            <div className="text-[11px] font-mono text-[var(--text-muted)] mt-1 break-words leading-relaxed" style={{ overflowWrap: 'anywhere' }}>
              {parsed.path}
            </div>
            <div className="text-[10px] text-[var(--text-muted)] mt-1.5">
              {tooltip.degree} connection{tooltip.degree !== 1 ? 's' : ''}
            </div>
          </div>
        </div>
        );
      })()}

      {/* Edge hover tooltip (joins mode) */}
      {edgeTooltip && (
        <div
          className="absolute z-30 pointer-events-none"
          style={{
            left: Math.min(edgeTooltip.x + 14, (containerRef.current?.offsetWidth ?? 400) - 280),
            top: Math.max(edgeTooltip.y - 12, 8),
          }}
        >
          <div className="bg-[var(--bg-surface)] border border-[var(--border)] rounded-lg shadow-xl px-3 py-2.5 min-w-[180px] max-w-[280px] backdrop-blur-sm">
            <div className="text-[11px] font-medium text-[var(--text-primary)] mb-1">
              {edgeTooltip.relationshipType}
            </div>
            <div className="text-[10px] text-[var(--text-secondary)]">
              Frequency: {edgeTooltip.frequency.toLocaleString()} queries
            </div>
            {edgeTooltip.joinTypes && (
              <div className="text-[10px] text-[var(--text-muted)] mt-0.5">
                {Object.entries(edgeTooltip.joinTypes)
                  .map(([type, count]) => {
                    const total = edgeTooltip.frequency || 1;
                    const pct = Math.round((count / total) * 100);
                    return `${type} ${pct}%`;
                  })
                  .join(', ')}
              </div>
            )}
            <div className="text-[10px] text-[var(--text-muted)] mt-0.5">
              Confidence: {edgeTooltip.confidence.toFixed(2)}
            </div>
            {edgeTooltip.lastSeen && (
              <div className="text-[10px] text-[var(--text-muted)]">
                Last seen: {new Date(edgeTooltip.lastSeen).toLocaleDateString()}
              </div>
            )}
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
