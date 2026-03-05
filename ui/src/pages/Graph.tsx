import { useState, useEffect, useCallback, useRef } from 'react';
import { useSearchParams } from 'react-router-dom';
import type cytoscape from 'cytoscape';
import { getCytoscapeExport } from '../api/export.ts';
import { getEntityRelationships } from '../api/entities.ts';
import { useEntityDetail } from '../hooks/useEntityDetail.ts';
import { useWizardActivity } from '../context/WizardActivityContext.tsx';
import { useContextOverlay } from '../hooks/useContextOverlay.ts';
import GraphCanvas from '../components/graph/GraphCanvas.tsx';
import GraphControls from '../components/graph/GraphControls.tsx';
import GraphFilterOverlay from '../components/graph/GraphFilterOverlay.tsx';
import GraphLegend from '../components/graph/GraphLegend.tsx';
import EdgeDetail from '../components/graph/EdgeDetail.tsx';
import WizardActivityTicker from '../components/graph/WizardActivityTicker.tsx';
import GraphContextMenu from '../components/graph/GraphContextMenu.tsx';
import InlineGenerationPopover from '../components/wizard/InlineGenerationPopover.tsx';
import ContextDetailPanel from '../components/wizard/ContextDetailPanel.tsx';

export default function Graph() {
  const { open: openEntity } = useEntityDetail();
  const { activity, draftStatusMap } = useWizardActivity();
  const contextOverlay = useContextOverlay();
  const [searchParams, setSearchParams] = useSearchParams();
  const [elements, setElements] = useState<cytoscape.ElementDefinition[]>([]);
  const [layout, setLayout] = useState<string>('cose-bilkent');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [entityTypes, setEntityTypes] = useState<string[]>([]);
  const [relationshipTypes, setRelationshipTypes] = useState<string[]>([]);
  const [selectedEntityTypes, setSelectedEntityTypes] = useState<string[]>([]);
  const [selectedRelationshipTypes, setSelectedRelationshipTypes] = useState<string[]>([]);
  const [minConfidence, setMinConfidence] = useState(0);
  const [edgeDetail, setEdgeDetail] = useState<{ data: Record<string, unknown>; position: { x: number; y: number } } | null>(null);
  const [contextMenu, setContextMenu] = useState<{ nodeId: string; nodeName: string; x: number; y: number } | null>(null);
  const [genPopover, setGenPopover] = useState<{ entityId: string; entityName: string; position: { x: number; y: number } } | null>(null);
  const [focusedNodeId, setFocusedNodeId] = useState<string | null>(null);
  const cyRef = useRef<cytoscape.Core | null>(null);

  const handleCyInit = useCallback((cy: cytoscape.Core) => {
    cyRef.current = cy;
  }, []);

  useEffect(() => {
    getCytoscapeExport({ max_nodes: 200 })
      .then(exp => {
        const nodes = exp.elements.nodes.map(n => ({
          group: 'nodes' as const,
          data: { ...n.data, label: n.data.label.length > 20 ? n.data.label.slice(0, 20) + '...' : n.data.label },
        }));
        const edges = exp.elements.edges.map(e => ({
          group: 'edges' as const,
          data: { ...e.data, id: `${e.data.source}-${e.data.target}-${e.data.relationship_type}` },
        }));
        setElements([...nodes, ...edges]);

        const eTypes = [...new Set(exp.elements.nodes.map(n => n.data.entity_type))].sort();
        const rTypes = [...new Set(exp.elements.edges.map(e => e.data.relationship_type))].sort();
        setEntityTypes(eTypes);
        setRelationshipTypes(rTypes);
      })
      .catch(err => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  // Handle ?entity= URL param: fetch entity into graph, center, highlight, open detail panel
  useEffect(() => {
    const targetEntity = searchParams.get('entity');
    if (!targetEntity || loading) return;

    const focusNode = async () => {
      const cy = cyRef.current;

      // Check if entity already exists in graph
      let nodeExists = elements.some(el => el.data.id === targetEntity);

      if (!nodeExists) {
        // Fetch entity + neighbors and add to graph (same pattern as handleExpandNode)
        try {
          const result = await getEntityRelationships(targetEntity, { direction: 'both', limit: 20 });
          const newNodes: cytoscape.ElementDefinition[] = [];
          const newEdges: cytoscape.ElementDefinition[] = [];

          if (result.entity) {
            const exists = elements.some(el => el.data.id === result.entity.canonical_id);
            if (!exists) {
              newNodes.push({
                group: 'nodes',
                data: {
                  id: result.entity.canonical_id,
                  label: result.entity.name.length > 20 ? result.entity.name.slice(0, 20) + '...' : result.entity.name,
                  entity_type: result.entity.entity_type,
                  source_system: result.entity.source_system,
                },
              });
            }
          }

          // Add neighbor nodes so edges have targets to connect to
          for (const neighbor of (result.neighbors ?? [])) {
            if (!elements.some(el => el.data.id === neighbor.canonical_id) && !newNodes.some(n => n.data.id === neighbor.canonical_id)) {
              newNodes.push({
                group: 'nodes',
                data: {
                  id: neighbor.canonical_id,
                  label: neighbor.name.length > 20 ? neighbor.name.slice(0, 20) + '...' : neighbor.name,
                  entity_type: neighbor.entity_type,
                  source_system: neighbor.source_system,
                },
              });
            }
          }

          for (const rel of result.relationships) {
            const edgeId = `${rel.source_id}-${rel.target_id}-${rel.relationship_type}`;
            if (!elements.some(el => el.data.id === edgeId)) {
              newEdges.push({
                group: 'edges',
                data: {
                  id: edgeId,
                  source: rel.source_id,
                  target: rel.target_id,
                  relationship_type: rel.relationship_type,
                  confidence: rel.confidence,
                },
              });
            }
          }

          if (newNodes.length > 0 || newEdges.length > 0) {
            setElements(prev => [...prev, ...newNodes, ...newEdges]);
            const newETypes = newNodes
              .map(n => n.data.entity_type as string)
              .filter(t => t && !entityTypes.includes(t));
            if (newETypes.length > 0) setEntityTypes(prev => [...prev, ...newETypes].sort());
          }

          nodeExists = true;
        } catch {
          // Entity fetch failed — still remove param
        }
      }

      // Wait a tick for cytoscape to render the new elements
      setTimeout(() => {
        const cy2 = cyRef.current;
        if (cy2 && nodeExists) {
          const node = cy2.getElementById(targetEntity);
          if (node.length > 0) {
            cy2.center(node);
          }
        }
        setFocusedNodeId(targetEntity);
        openEntity(targetEntity);
      }, 200);

      // Remove ?entity= from URL so back button works cleanly
      setSearchParams(prev => {
        const next = new URLSearchParams(prev);
        next.delete('entity');
        return next;
      }, { replace: true });
    };

    focusNode();
  }, [searchParams, loading, elements, entityTypes, openEntity, setSearchParams]);

  const handleNodeClick = useCallback((nodeId: string) => {
    setContextMenu(null);
    setEdgeDetail(null);
    openEntity(nodeId);
  }, [openEntity]);

  const handleEdgeClick = useCallback((_edgeId: string, data: Record<string, unknown>) => {
    setContextMenu(null);
    setEdgeDetail({ data, position: { x: 300, y: 100 } });
  }, []);

  const handleNodeRightClick = useCallback((nodeId: string, position: { x: number; y: number }) => {
    setEdgeDetail(null);
    setGenPopover(null);
    const cy = cyRef.current;
    const node = cy?.getElementById(nodeId);
    const nodeName = node ? (node.data('label') as string) || nodeId : nodeId;
    setContextMenu({ nodeId, nodeName, x: position.x, y: position.y });
  }, []);

  const handleExpandNode = async (nodeId: string) => {
    setContextMenu(null);
    try {
      const result = await getEntityRelationships(nodeId, { direction: 'both', limit: 20 });
      const newNodes: cytoscape.ElementDefinition[] = [];
      const newEdges: cytoscape.ElementDefinition[] = [];

      if (result.entity) {
        const exists = elements.some(el => el.data.id === result.entity.canonical_id);
        if (!exists) {
          newNodes.push({
            group: 'nodes',
            data: {
              id: result.entity.canonical_id,
              label: result.entity.name.length > 20 ? result.entity.name.slice(0, 20) + '...' : result.entity.name,
              entity_type: result.entity.entity_type,
              source_system: result.entity.source_system,
            },
          });
        }
      }

      // Add neighbor nodes so edges have targets to connect to
      for (const neighbor of (result.neighbors ?? [])) {
        if (!elements.some(el => el.data.id === neighbor.canonical_id) && !newNodes.some(n => n.data.id === neighbor.canonical_id)) {
          newNodes.push({
            group: 'nodes',
            data: {
              id: neighbor.canonical_id,
              label: neighbor.name.length > 20 ? neighbor.name.slice(0, 20) + '...' : neighbor.name,
              entity_type: neighbor.entity_type,
              source_system: neighbor.source_system,
            },
          });
        }
      }

      for (const rel of result.relationships) {
        const edgeId = `${rel.source_id}-${rel.target_id}-${rel.relationship_type}`;
        if (!elements.some(el => el.data.id === edgeId)) {
          newEdges.push({
            group: 'edges',
            data: {
              id: edgeId,
              source: rel.source_id,
              target: rel.target_id,
              relationship_type: rel.relationship_type,
              confidence: rel.confidence,
            },
          });
        }
      }

      if (newNodes.length > 0 || newEdges.length > 0) {
        setElements(prev => [...prev, ...newNodes, ...newEdges]);
        const newETypes = newNodes
          .map(n => n.data.entity_type as string)
          .filter(t => t && !entityTypes.includes(t));
        if (newETypes.length > 0) setEntityTypes(prev => [...prev, ...newETypes].sort());
      }
    } catch {
      // silently fail expand
    }
  };

  const filterConfig = (selectedEntityTypes.length > 0 || selectedRelationshipTypes.length > 0 || minConfidence > 0)
    ? { entityTypes: selectedEntityTypes, relationshipTypes: selectedRelationshipTypes, minConfidence }
    : undefined;

  return (
    <div className="flex flex-col h-full">
      <div className="p-4 pb-0 flex items-center justify-between">
        <GraphControls
          layout={layout}
          onLayoutChange={setLayout}
          onZoomIn={() => {
            const cy = cyRef.current;
            if (cy) cy.zoom({ level: cy.zoom() * 1.3, renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 } });
          }}
          onZoomOut={() => {
            const cy = cyRef.current;
            if (cy) cy.zoom({ level: cy.zoom() / 1.3, renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 } });
          }}
          onFit={() => cyRef.current?.fit(undefined, 40)}
        />
        <WizardActivityTicker />
      </div>

      <div className="flex-1 relative p-4">
        {loading && (
          <div className="flex items-center justify-center h-full">
            <div className="animate-pulse text-[var(--text-muted)]">Loading graph data...</div>
          </div>
        )}

        {error && (
          <div className="rounded-xl border border-red-500/30 bg-red-500/5 p-4 text-sm text-red-400">
            {error}
          </div>
        )}

        {!loading && !error && elements.length === 0 && (
          <div className="flex items-center justify-center h-full text-[var(--text-muted)]">
            No graph data available
          </div>
        )}

        {!loading && !error && elements.length > 0 && (
          <>
            <GraphFilterOverlay
              entityTypes={entityTypes}
              relationshipTypes={relationshipTypes}
              selectedEntityTypes={selectedEntityTypes}
              selectedRelationshipTypes={selectedRelationshipTypes}
              minConfidence={minConfidence}
              onEntityTypesChange={setSelectedEntityTypes}
              onRelationshipTypesChange={setSelectedRelationshipTypes}
              onMinConfidenceChange={setMinConfidence}
            />
            <GraphCanvas
              elements={elements}
              layout={layout as 'cose-bilkent' | 'dagre' | 'concentric' | 'breadthfirst' | 'cola'}
              onNodeClick={handleNodeClick}
              onEdgeClick={handleEdgeClick}
              onNodeRightClick={handleNodeRightClick}
              onInit={handleCyInit}
              selectedNodeId={focusedNodeId ?? undefined}
              filterConfig={filterConfig}
              className="h-full"
              wizardEntityStatuses={activity?.entity_statuses}
              draftStatusMap={draftStatusMap as Record<string, string>}
              contextOverlayEntityIds={contextOverlay.isActive ? contextOverlay.overlayEntityIds : undefined}
            />
            <GraphLegend />
          </>
        )}

        {edgeDetail && (
          <EdgeDetail
            data={edgeDetail.data}
            position={edgeDetail.position}
            onClose={() => setEdgeDetail(null)}
          />
        )}

        {contextMenu && (
          <GraphContextMenu
            nodeId={contextMenu.nodeId}
            nodeName={contextMenu.nodeName}
            position={{ x: contextMenu.x, y: contextMenu.y }}
            draftStatus={(draftStatusMap as Record<string, string>)[contextMenu.nodeId] ?? null}
            onClose={() => setContextMenu(null)}
            onGenerateDescription={(nodeId) => {
              const cy = cyRef.current;
              const node = cy?.getElementById(nodeId);
              const name = node ? (node.data('label') as string) || nodeId : nodeId;
              setGenPopover({ entityId: nodeId, entityName: name, position: { x: contextMenu.x, y: contextMenu.y } });
            }}
            onShowContext={(nodeId) => contextOverlay.activateOverlay(nodeId)}
            onExpandNeighborhood={handleExpandNode}
          />
        )}

        {genPopover && (
          <InlineGenerationPopover
            entityId={genPopover.entityId}
            entityName={genPopover.entityName}
            position={genPopover.position}
            onClose={() => setGenPopover(null)}
          />
        )}
      </div>

      <ContextDetailPanel
        breakdown={contextOverlay.breakdown}
        isOpen={contextOverlay.isActive}
        onClose={contextOverlay.deactivateOverlay}
      />
    </div>
  );
}
