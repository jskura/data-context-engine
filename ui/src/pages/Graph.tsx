import { useState, useEffect, useCallback, useRef } from 'react';
import { useSearchParams, useNavigate } from 'react-router-dom';
import type cytoscape from 'cytoscape';
import { getCytoscapeExport, getCytoscapeJoinsExport } from '../api/export.ts';
import { getEntityRelationships } from '../api/entities.ts';
import { findPaths } from '../api/paths.ts';
import { useEntityDetail } from '../hooks/useEntityDetail.ts';
import { useWizardActivity } from '../context/WizardActivityContext.tsx';
import { useContextOverlay } from '../hooks/useContextOverlay.ts';
import GraphCanvas from '../components/graph/GraphCanvas.tsx';
import type { PathHighlight } from '../components/graph/GraphCanvas.tsx';
import GraphControls from '../components/graph/GraphControls.tsx';
import GraphFilterOverlay from '../components/graph/GraphFilterOverlay.tsx';
import GraphLegend from '../components/graph/GraphLegend.tsx';
import EdgeDetail from '../components/graph/EdgeDetail.tsx';
import WizardActivityTicker from '../components/graph/WizardActivityTicker.tsx';
import GraphContextMenu from '../components/graph/GraphContextMenu.tsx';
import PathResultOverlay from '../components/graph/PathResultOverlay.tsx';
import InlineGenerationPopover from '../components/wizard/InlineGenerationPopover.tsx';
import ContextDetailPanel from '../components/wizard/ContextDetailPanel.tsx';
import type { PathResult } from '../api/types.ts';
import { listGlossaries, listTerms, addDefinitionLink } from '../api/ontology.ts';

function truncateLabel(name: string): string {
  return name.length > 20 ? name.slice(0, 20) + '...' : name;
}

type PathMode = 'idle' | 'selecting-source' | 'selecting-target' | 'found';

export default function Graph() {
  const { open: openEntity } = useEntityDetail();
  const { draftStatusMap } = useWizardActivity();
  const contextOverlay = useContextOverlay();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();

  // --- Mode state ---
  const [mode, setMode] = useState<'full' | 'joins'>(() =>
    searchParams.get('mode') === 'joins' ? 'joins' : 'full'
  );

  const [graphRefreshKey, setGraphRefreshKey] = useState(0);
  const [linkFeedback, setLinkFeedback] = useState<string | null>(null);

  // --- Cached data per mode ---
  const [fullElements, setFullElements] = useState<cytoscape.ElementDefinition[]>([]);
  const [joinsElements, setJoinsElements] = useState<cytoscape.ElementDefinition[] | null>(null);
  const [joinsMaxFrequency, setJoinsMaxFrequency] = useState(1);
  const [joinsWarnings, setJoinsWarnings] = useState<string[]>([]);

  // --- Shared UI state ---
  const [layout, setLayout] = useState<string>('cose-bilkent');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [entityTypes, setEntityTypes] = useState<string[]>([]);
  const [relationshipTypes, setRelationshipTypes] = useState<string[]>([]);
  const [selectedEntityTypes, setSelectedEntityTypes] = useState<string[]>([]);
  const [selectedRelationshipTypes, setSelectedRelationshipTypes] = useState<string[]>([]);
  const [minConfidence, setMinConfidence] = useState(0);
  const [minFrequency, setMinFrequency] = useState(0);
  const [edgeDetail, setEdgeDetail] = useState<{ data: Record<string, unknown>; position: { x: number; y: number } } | null>(null);
  const [contextMenu, setContextMenu] = useState<{ nodeId: string; nodeName: string; x: number; y: number } | null>(null);
  const [genPopover, setGenPopover] = useState<{ entityId: string; entityName: string; position: { x: number; y: number } } | null>(null);
  const [glossaryLinkTarget, setGlossaryLinkTarget] = useState<{ nodeId: string; position: { x: number; y: number } } | null>(null);
  const [glossaryLinkQuery, setGlossaryLinkQuery] = useState('');
  const [glossaryLinkResults, setGlossaryLinkResults] = useState<Array<{ id: string; display_name: string; glossary_id: string }>>([]);
  const [focusedNodeId, setFocusedNodeId] = useState<string | null>(null);
  const cyRef = useRef<cytoscape.Core | null>(null);
  // Saved viewport for mode switch (preserves zoom/pan across Cytoscape rebuilds)
  const savedViewportRef = useRef<{ zoom: number; pan: { x: number; y: number } } | null>(null);

  // --- Pathfinding state ---
  const [pathMode, setPathMode] = useState<PathMode>('idle');
  const [pathSource, setPathSource] = useState<string | null>(null);
  const [pathTarget, setPathTarget] = useState<string | null>(null);
  const [pathResults, setPathResults] = useState<PathResult[] | null>(null);
  const [pathIndex, setPathIndex] = useState(0);
  const [pathLoading, setPathLoading] = useState(false);
  const [pathHighlight, setPathHighlight] = useState<PathHighlight | null>(null);
  const pathRequestIdRef = useRef(0);

  // Whether pathfinding selection is active (suppresses neighborhood focus in GraphCanvas)
  const pathSelecting = pathMode === 'selecting-source' || pathMode === 'selecting-target';

  // --- Derived active elements ---
  const elements = mode === 'full' ? fullElements : (joinsElements ?? []);

  const handleCyInit = useCallback((cy: cytoscape.Core) => {
    cyRef.current = cy;
    // Restore saved viewport from mode switch
    if (savedViewportRef.current) {
      const { zoom, pan } = savedViewportRef.current;
      savedViewportRef.current = null;
      // Defer to after layout completes
      setTimeout(() => {
        cy.zoom(zoom);
        cy.pan(pan);
      }, 50);
    }
  }, []);

  // --- Clear path helper ---
  const clearPath = useCallback(() => {
    pathRequestIdRef.current++;
    setPathMode('idle');
    setPathSource(null);
    setPathTarget(null);
    setPathResults(null);
    setPathIndex(0);
    setPathHighlight(null);
    setPathLoading(false);
    const cy = cyRef.current;
    if (cy) {
      cy.elements().removeClass('path-source path-target path-waypoint path-active path-dimmed path-source-pending');
    }
  }, []);

  // --- Path result → PathHighlight conversion ---
  const applyPathFromResult = useCallback((path: PathResult) => {
    const pathNodes = path.nodes.map(n => n.canonical_id);
    const pathEdgeKeys = path.relationships.map(r =>
      `${r.source_id}-${r.target_id}-${r.relationship_type}`
    );
    setPathHighlight({
      sourceId: pathNodes[0],
      targetId: pathNodes[pathNodes.length - 1],
      pathNodes,
      pathEdgeKeys,
      pathRelationships: path.relationships.map(r => ({
        source_id: r.source_id,
        target_id: r.target_id,
        relationship_type: r.relationship_type,
      })),
      score: path.scores?.composite,
      hopCount: path.hop_count,
    });
  }, []);

  // --- Trigger pathfinding with race condition protection ---
  const triggerPathfinding = useCallback(async (sourceId: string, targetId: string) => {
    const requestId = ++pathRequestIdRef.current;
    setPathLoading(true);
    try {
      const params: Parameters<typeof findPaths>[0] = {
        from: sourceId,
        to: targetId,
        algorithm: 'shortest',
        max_hops: 5,
        max_paths: 5,
      };
      if (mode === 'joins') {
        params.relationship_types = ['JOINED_ON', 'QUERIED_TOGETHER'];
        params.entity_types = ['table', 'view'];
      }
      const response = await findPaths(params);
      if (requestId !== pathRequestIdRef.current) return;

      if (response.paths.length > 0) {
        setPathResults(response.paths);
        setPathIndex(0);
        setPathMode('found');
        applyPathFromResult(response.paths[0]);
      } else {
        setPathResults([]);
        setPathMode('found');
        setPathHighlight(null);
      }
    } catch {
      if (requestId !== pathRequestIdRef.current) return;
      setPathResults([]);
      setPathMode('found');
    } finally {
      if (requestId === pathRequestIdRef.current) {
        setPathLoading(false);
      }
    }
  }, [mode, applyPathFromResult]);

  // --- Fetch and merge entity into active dataset ---
  const fetchAndMergeEntity = useCallback(async (nodeId: string): Promise<boolean> => {
    const result = await getEntityRelationships(nodeId, { direction: 'both', limit: 20 });
    const newNodes: cytoscape.ElementDefinition[] = [];
    const newEdges: cytoscape.ElementDefinition[] = [];

    const currentElements = mode === 'full' ? fullElements : (joinsElements ?? []);
    const existingIds = new Set(currentElements.map(el => el.data.id as string));

    if (result.entity && !existingIds.has(result.entity.canonical_id)) {
      newNodes.push({
        group: 'nodes',
        data: {
          id: result.entity.canonical_id,
          label: truncateLabel(result.entity.name),
          entity_type: result.entity.entity_type,
          source_system: result.entity.source_system,
        },
      });
    }

    const addedNodeIds = new Set(newNodes.map(n => n.data.id as string));
    for (const neighbor of (result.neighbors ?? [])) {
      if (!existingIds.has(neighbor.canonical_id) && !addedNodeIds.has(neighbor.canonical_id)) {
        newNodes.push({
          group: 'nodes',
          data: {
            id: neighbor.canonical_id,
            label: truncateLabel(neighbor.name),
            entity_type: neighbor.entity_type,
            source_system: neighbor.source_system,
          },
        });
        addedNodeIds.add(neighbor.canonical_id);
      }
    }

    for (const rel of result.relationships) {
      const edgeId = `${rel.source_id}-${rel.target_id}-${rel.relationship_type}`;
      if (!existingIds.has(edgeId)) {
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
      if (mode === 'full') {
        setFullElements(prev => [...prev, ...newNodes, ...newEdges]);
      } else {
        setJoinsElements(prev => [...(prev ?? []), ...newNodes, ...newEdges]);
      }
      const newETypes = newNodes
        .map(n => n.data.entity_type as string)
        .filter(t => t && !entityTypes.includes(t));
      if (newETypes.length > 0) setEntityTypes(prev => [...prev, ...newETypes].sort());
    }

    return true;
  }, [mode, fullElements, joinsElements, entityTypes]);

  // --- Initial data load (re-runs on graphRefreshKey) ---
  useEffect(() => {
    getCytoscapeExport({ max_nodes: 200 })
      .then(exp => {
        const nodes = exp.elements.nodes.map(n => ({
          group: 'nodes' as const,
          data: { ...n.data, label: truncateLabel(n.data.label) },
        }));
        const edges = exp.elements.edges.map(e => ({
          group: 'edges' as const,
          data: { ...e.data, id: `${e.data.source}-${e.data.target}-${e.data.relationship_type}` },
        }));
        setFullElements([...nodes, ...edges]);

        const eTypes = [...new Set(exp.elements.nodes.map(n => n.data.entity_type))].sort();
        const rTypes = [...new Set(exp.elements.edges.map(e => e.data.relationship_type))].sort();
        setEntityTypes(eTypes);
        setRelationshipTypes(rTypes);
      })
      .catch(err => setError(err.message))
      .finally(() => setLoading(false));
  }, [graphRefreshKey]);

  // --- Mode switch handler ---
  const handleModeChange = useCallback((newMode: 'full' | 'joins') => {
    if (newMode === mode) return;
    // Save current viewport so we can restore after Cytoscape rebuild
    const cy = cyRef.current;
    if (cy) {
      savedViewportRef.current = { zoom: cy.zoom(), pan: { ...cy.pan() } };
    }
    setMode(newMode);
    clearPath();

    // Update URL
    setSearchParams(prev => {
      const next = new URLSearchParams(prev);
      if (newMode === 'joins') next.set('mode', 'joins');
      else next.delete('mode');
      return next;
    }, { replace: true });

    // Reset filters
    setSelectedEntityTypes([]);
    setSelectedRelationshipTypes([]);
    setMinConfidence(0);
    setMinFrequency(0);

    // Lazy-load joins data
    if (newMode === 'joins' && joinsElements === null) {
      setLoading(true);
      getCytoscapeJoinsExport({ max_nodes: 200 })
        .then(exp => {
          const nodes = exp.elements.nodes.map(n => ({
            group: 'nodes' as const,
            data: { ...n.data, label: truncateLabel(n.data.label) },
          }));
          const edges = exp.elements.edges.map(e => ({
            group: 'edges' as const,
            data: { ...e.data, id: `${e.data.source}-${e.data.target}-${e.data.relationship_type}` },
          }));
          setJoinsElements([...nodes, ...edges]);
          setJoinsMaxFrequency(exp.metadata.max_frequency ?? 1);
          setJoinsWarnings(exp.metadata.warnings ?? []);

          const eTypes = [...new Set(exp.elements.nodes.map(n => n.data.entity_type))].sort();
          const rTypes = [...new Set(exp.elements.edges.map(e => e.data.relationship_type))].sort();
          setEntityTypes(eTypes);
          setRelationshipTypes(rTypes);
        })
        .catch(err => setError(err.message))
        .finally(() => setLoading(false));
    } else if (newMode === 'joins' && joinsElements !== null) {
      // Restore cached type lists
      const eTypes = [...new Set(joinsElements.filter(el => !el.data.source).map(el => el.data.entity_type as string))].sort();
      const rTypes = [...new Set(joinsElements.filter(el => el.data.source).map(el => el.data.relationship_type as string))].sort();
      setEntityTypes(eTypes);
      setRelationshipTypes(rTypes);
    } else {
      // Back to full mode
      const eTypes = [...new Set(fullElements.filter(el => !el.data.source).map(el => el.data.entity_type as string))].sort();
      const rTypes = [...new Set(fullElements.filter(el => el.data.source).map(el => el.data.relationship_type as string))].sort();
      setEntityTypes(eTypes);
      setRelationshipTypes(rTypes);
    }
  }, [mode, joinsElements, fullElements, clearPath, setSearchParams]);

  // --- Handle ?entity= URL param ---
  useEffect(() => {
    const targetEntity = searchParams.get('entity');
    if (!targetEntity || loading) return;

    const focusNode = async () => {
      let nodeExists = elements.some(el => el.data.id === targetEntity);

      if (!nodeExists) {
        try {
          await fetchAndMergeEntity(targetEntity);
          nodeExists = true;
        } catch {
          // Entity fetch failed
        }
      }

      setTimeout(() => {
        const cy = cyRef.current;
        if (cy && nodeExists) {
          const node = cy.getElementById(targetEntity);
          if (node.length > 0) cy.center(node);
        }
        setFocusedNodeId(targetEntity);
        openEntity(targetEntity);
      }, 200);

      setSearchParams(prev => {
        const next = new URLSearchParams(prev);
        next.delete('entity');
        return next;
      }, { replace: true });
    };

    focusNode();
  }, [searchParams, loading, elements, entityTypes, openEntity, setSearchParams, fetchAndMergeEntity]);

  // --- Node click: path-mode aware ---
  const handleNodeClick = useCallback((nodeId: string) => {
    setContextMenu(null);
    setEdgeDetail(null);

    if (pathMode === 'selecting-source') {
      if (nodeId === pathTarget) return;
      setPathSource(nodeId);
      const cy = cyRef.current;
      if (cy) {
        cy.elements().removeClass('path-source-pending');
        cy.$id(nodeId).addClass('path-source-pending');
      }
      if (pathTarget) {
        triggerPathfinding(nodeId, pathTarget);
      } else {
        setPathMode('selecting-target');
      }
      return;
    }

    if (pathMode === 'selecting-target') {
      if (nodeId === pathSource) return;
      setPathTarget(nodeId);
      triggerPathfinding(pathSource!, nodeId);
      return;
    }

    // Default: open entity detail
    openEntity(nodeId);
  }, [pathMode, pathSource, pathTarget, openEntity, triggerPathfinding]);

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
      await fetchAndMergeEntity(nodeId);
    } catch {
      // silently fail expand
    }
  };

  // --- Path actions from context menu ---
  const handleFindPathsFrom = useCallback((nodeId: string) => {
    setPathSource(nodeId);
    setPathTarget(null);
    setPathMode('selecting-target');
    const cy = cyRef.current;
    if (cy) {
      cy.elements().removeClass('path-source-pending');
      cy.$id(nodeId).addClass('path-source-pending');
    }
  }, []);

  const handleFindPathsTo = useCallback((nodeId: string) => {
    if (pathSource && pathSource !== nodeId) {
      setPathTarget(nodeId);
      triggerPathfinding(pathSource, nodeId);
    } else {
      setPathTarget(nodeId);
      setPathSource(null);
      setPathMode('selecting-source');
    }
  }, [pathSource, triggerPathfinding]);

  // --- "Open in Paths" navigation ---
  const handleOpenInPaths = useCallback(() => {
    const params = new URLSearchParams();
    if (mode === 'joins' && pathSource && pathTarget) {
      params.set('tab', 'join-paths');
      params.set('tables', [pathSource, pathTarget].join(','));
    } else if (pathSource && pathTarget) {
      params.set('tab', 'path-finder');
      params.set('from', pathSource);
      params.set('to', pathTarget);
    }
    navigate(`/paths?${params.toString()}`);
  }, [mode, pathSource, pathTarget, navigate]);

  // --- Keyboard shortcuts ---
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      // Don't capture when focused in an input
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement || e.target instanceof HTMLSelectElement) return;

      if (e.key === 'Escape') {
        clearPath();
        return;
      }
      if ((e.key === 'p' || e.key === 'P') && pathMode === 'idle') {
        setPathMode('selecting-source');
        return;
      }
      if (pathMode === 'found' && pathResults && pathResults.length > 1) {
        if (e.key === 'ArrowRight') {
          const next = (pathIndex + 1) % pathResults.length;
          setPathIndex(next);
          applyPathFromResult(pathResults[next]);
        }
        if (e.key === 'ArrowLeft') {
          const prev = (pathIndex - 1 + pathResults.length) % pathResults.length;
          setPathIndex(prev);
          applyPathFromResult(pathResults[prev]);
        }
      }
    };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, [pathMode, pathResults, pathIndex, clearPath, applyPathFromResult]);

  // --- Glossary link picker ---
  useEffect(() => {
    if (!glossaryLinkTarget || !glossaryLinkQuery.trim()) {
      setGlossaryLinkResults([]);
      return;
    }
    const timer = setTimeout(async () => {
      try {
        const gRes = await listGlossaries();
        const results: Array<{ id: string; display_name: string; glossary_id: string }> = [];
        for (const g of gRes.items.slice(0, 5)) {
          const tRes = await listTerms(g.id, { name_contains: glossaryLinkQuery, limit: 5 });
          results.push(...tRes.items.map(t => ({ id: t.id, display_name: t.display_name, glossary_id: t.glossary_id })));
        }
        setGlossaryLinkResults(results);
      } catch {
        setGlossaryLinkResults([]);
      }
    }, 300);
    return () => clearTimeout(timer);
  }, [glossaryLinkQuery, glossaryLinkTarget]);

  const handleLinkToGlossaryTerm = useCallback(async (termId: string) => {
    if (!glossaryLinkTarget) return;
    try {
      await addDefinitionLink(termId, glossaryLinkTarget.nodeId);
      setGlossaryLinkTarget(null);
      setGlossaryLinkQuery('');
      setLinkFeedback('Linked — reloading graph…');
      setGraphRefreshKey(k => k + 1);
      setTimeout(() => setLinkFeedback(null), 3000);
    } catch {
      setLinkFeedback('Link failed');
      setTimeout(() => setLinkFeedback(null), 3000);
    }
  }, [glossaryLinkTarget]);

  // --- Build filter config ---
  const filterConfig = (selectedEntityTypes.length > 0 || selectedRelationshipTypes.length > 0 || minConfidence > 0 || (mode === 'joins' && minFrequency > 0))
    ? { entityTypes: selectedEntityTypes, relationshipTypes: selectedRelationshipTypes, minConfidence, minFrequency: mode === 'joins' ? minFrequency : undefined }
    : undefined;

  // --- Get node name for pathfinding overlay ---
  const getNodeName = (nodeId: string | null): string => {
    if (!nodeId) return '';
    const el = elements.find(e => e.data.id === nodeId);
    return (el?.data.label as string) || nodeId.split(':').pop() || nodeId;
  };

  return (
    <div className="flex flex-col h-full">
      <div className="p-4 pb-0 flex items-center justify-between">
        <GraphControls
          layout={layout}
          onLayoutChange={setLayout}
          mode={mode}
          onModeChange={handleModeChange}
          pathModeActive={pathMode !== 'idle'}
          onTogglePathMode={() => pathMode === 'idle' ? setPathMode('selecting-source') : clearPath()}
          onClearPath={clearPath}
          hasPathHighlight={pathHighlight !== null}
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

        {/* Joins mode warning banner */}
        {mode === 'joins' && joinsWarnings.length > 0 && (
          <div className="absolute top-16 left-1/2 -translate-x-1/2 z-20 max-w-md">
            <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-4 py-2 text-sm text-amber-300">
              {joinsWarnings.join(' ')}
            </div>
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
              mode={mode}
              minFrequency={minFrequency}
              maxFrequency={joinsMaxFrequency}
              onMinFrequencyChange={setMinFrequency}
            />
            <GraphCanvas
              elements={elements}
              layout={layout as 'cose-bilkent' | 'dagre' | 'concentric' | 'breadthfirst' | 'cola'}
              mode={mode}
              maxFrequency={joinsMaxFrequency}
              pathHighlight={pathHighlight}
              pathSelecting={pathSelecting}
              onNodeClick={handleNodeClick}
              onEdgeClick={handleEdgeClick}
              onNodeRightClick={handleNodeRightClick}
              onBackgroundClick={clearPath}
              onInit={handleCyInit}
              selectedNodeId={focusedNodeId ?? undefined}
              filterConfig={filterConfig}
              className="h-full"
            />
            <GraphLegend mode={mode} />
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
            onExpandNeighborhood={mode === 'full' ? handleExpandNode : undefined}
            onFindPathsFrom={handleFindPathsFrom}
            onFindPathsTo={handleFindPathsTo}
            pathSourceSelected={pathSource !== null}
            onLinkToGlossaryTerm={(nodeId) => {
              setGlossaryLinkTarget({ nodeId, position: { x: contextMenu.x, y: contextMenu.y } });
              setGlossaryLinkQuery('');
            }}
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

        {/* Glossary link picker */}
        {glossaryLinkTarget && (
          <div
            className="absolute z-30"
            style={{ left: glossaryLinkTarget.position.x, top: glossaryLinkTarget.position.y }}
          >
            <div className="bg-[var(--bg-surface)] border border-[var(--border)] rounded-lg shadow-xl p-2 w-64">
              <div className="text-xs font-medium text-[var(--text-muted)] mb-1.5 px-1">Link to Glossary Term</div>
              <input
                type="text"
                value={glossaryLinkQuery}
                onChange={e => setGlossaryLinkQuery(e.target.value)}
                placeholder="Search terms..."
                autoFocus
                className="w-full px-2 py-1 rounded border border-[var(--border)] bg-[var(--bg-card)] text-xs text-[var(--text-primary)] outline-none mb-1"
                onKeyDown={e => { if (e.key === 'Escape') { setGlossaryLinkTarget(null); setGlossaryLinkQuery(''); } }}
              />
              <div className="max-h-40 overflow-y-auto">
                {glossaryLinkResults.map(t => (
                  <button
                    key={t.id}
                    onClick={() => handleLinkToGlossaryTerm(t.id)}
                    className="w-full text-left px-2 py-1 rounded text-xs hover:bg-[var(--bg-card)] text-[var(--text-secondary)]"
                  >
                    <div>{t.display_name}</div>
                    <div className="text-[10px] text-[var(--text-muted)]">{t.glossary_id}</div>
                  </button>
                ))}
                {glossaryLinkQuery.trim() && glossaryLinkResults.length === 0 && (
                  <div className="text-xs text-[var(--text-muted)] p-1">No matches</div>
                )}
              </div>
            </div>
          </div>
        )}

        {/* Link feedback toast */}
        {linkFeedback && (
          <div className="absolute bottom-16 left-1/2 -translate-x-1/2 z-40 px-4 py-2 rounded-lg bg-[var(--bg-surface)] border border-[var(--border)] shadow-lg text-xs text-[var(--text-primary)]">
            {linkFeedback}
          </div>
        )}

        {/* Path result overlay */}
        {(pathMode === 'found' || pathLoading) && (
          <PathResultOverlay
            source={getNodeName(pathSource)}
            target={getNodeName(pathTarget)}
            paths={pathResults ?? []}
            currentIndex={pathIndex}
            mode={mode}
            loading={pathLoading}
            onNext={() => {
              if (pathResults && pathResults.length > 1) {
                const next = (pathIndex + 1) % pathResults.length;
                setPathIndex(next);
                applyPathFromResult(pathResults[next]);
              }
            }}
            onPrev={() => {
              if (pathResults && pathResults.length > 1) {
                const prev = (pathIndex - 1 + pathResults.length) % pathResults.length;
                setPathIndex(prev);
                applyPathFromResult(pathResults[prev]);
              }
            }}
            onClear={clearPath}
            onOpenInPaths={handleOpenInPaths}
          />
        )}

        {/* Path selection indicator */}
        {pathMode === 'selecting-source' && (
          <div className="absolute top-4 left-1/2 -translate-x-1/2 z-20">
            <div className="rounded-lg border border-[#C4A46C]/30 bg-[#C4A46C]/10 px-4 py-2 text-sm text-[#C4A46C]">
              Click a node to select the <strong>source</strong> &middot; Press Esc to cancel
            </div>
          </div>
        )}
        {pathMode === 'selecting-target' && (
          <div className="absolute top-4 left-1/2 -translate-x-1/2 z-20">
            <div className="rounded-lg border border-[#C4A46C]/30 bg-[#C4A46C]/10 px-4 py-2 text-sm text-[#C4A46C]">
              Click a node to select the <strong>target</strong> &middot; Press Esc to cancel
            </div>
          </div>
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
