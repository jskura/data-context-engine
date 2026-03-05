import { useState, useCallback, useRef, useEffect } from 'react';
import { useSearchParams } from 'react-router-dom';
import type cytoscape from 'cytoscape';
import { getUpstreamLineage, getDownstreamLineage } from '../api/lineage.ts';
import { useEntityDetail } from '../hooks/useEntityDetail.ts';
import { useWizardActivity } from '../context/WizardActivityContext.tsx';
import { useContextOverlay } from '../hooks/useContextOverlay.ts';
import EntityPicker from '../components/shared/EntityPicker.tsx';
import GraphCanvas from '../components/graph/GraphCanvas.tsx';
import LineageControls from '../components/lineage/LineageControls.tsx';
import LineageTable from '../components/lineage/LineageTable.tsx';
import WizardActivityTicker from '../components/graph/WizardActivityTicker.tsx';
import ContextDetailPanel from '../components/wizard/ContextDetailPanel.tsx';
import type { LineageResponse } from '../api/types.ts';

export default function Lineage() {
  const { open: openEntity } = useEntityDetail();
  const [searchParams, setSearchParams] = useSearchParams();
  const { activity, draftStatusMap } = useWizardActivity();
  const contextOverlay = useContextOverlay();
  const [selectedEntityId, setSelectedEntityId] = useState<string | null>(null);
  const [direction, setDirection] = useState<'upstream' | 'downstream'>('upstream');
  const [maxDepth, setMaxDepth] = useState(5);
  const [minConfidence, setMinConfidence] = useState(0);
  const [tableView, setTableView] = useState(false);
  const [lineageData, setLineageData] = useState<LineageResponse | null>(null);
  const [elements, setElements] = useState<cytoscape.ElementDefinition[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const requestIdRef = useRef(0);

  // Handle URL params: ?entity_id=X&context_overlay=true
  useEffect(() => {
    const entityParam = searchParams.get('entity_id');
    const overlayParam = searchParams.get('context_overlay');

    if (entityParam && entityParam !== selectedEntityId) {
      handleEntitySelect(entityParam);
      if (overlayParam === 'true') {
        contextOverlay.activateOverlay(entityParam);
      }
      // Clean URL params
      setSearchParams(prev => {
        const next = new URLSearchParams(prev);
        next.delete('entity_id');
        next.delete('context_overlay');
        return next;
      }, { replace: true });
    }
  }, [searchParams]); // eslint-disable-line react-hooks/exhaustive-deps

  const fetchLineage = useCallback(async (entityId: string, dir: 'upstream' | 'downstream', depth: number, conf: number) => {
    const thisRequest = ++requestIdRef.current;
    setLoading(true);
    setError(null);
    try {
      const fn = dir === 'upstream' ? getUpstreamLineage : getDownstreamLineage;
      const data = await fn(entityId, { max_depth: depth, min_confidence: conf });
      if (thisRequest !== requestIdRef.current) return; // stale response
      setLineageData(data);

      const nodes: cytoscape.ElementDefinition[] = data.nodes.map(n => ({
        group: 'nodes' as const,
        data: {
          id: n.entity.canonical_id,
          label: n.entity.name.length > 20 ? n.entity.name.slice(0, 20) + '...' : n.entity.name,
          entity_type: n.entity.entity_type,
          source_system: n.entity.source_system,
          depth: n.depth,
          relationship_count: 0,
        },
      }));
      const edges: cytoscape.ElementDefinition[] = data.relationships.map(r => ({
        group: 'edges' as const,
        data: {
          id: `${r.source_id}-${r.target_id}-${r.relationship_type}`,
          source: r.source_id,
          target: r.target_id,
          relationship_type: r.relationship_type,
          confidence: r.confidence,
        },
      }));
      setElements([...nodes, ...edges]);
    } catch (err) {
      if (thisRequest !== requestIdRef.current) return; // stale error
      setError(err instanceof Error ? err.message : 'Failed to load lineage');
    } finally {
      if (thisRequest === requestIdRef.current) setLoading(false);
    }
  }, []);

  const handleEntitySelect = useCallback((id: string) => {
    setSelectedEntityId(id);
    fetchLineage(id, direction, maxDepth, minConfidence);
  }, [direction, maxDepth, minConfidence, fetchLineage]);

  const handleDirectionChange = useCallback((dir: 'upstream' | 'downstream') => {
    setDirection(dir);
    if (selectedEntityId) fetchLineage(selectedEntityId, dir, maxDepth, minConfidence);
  }, [selectedEntityId, maxDepth, minConfidence, fetchLineage]);

  const handleDepthChange = useCallback((depth: number) => {
    setMaxDepth(depth);
    if (selectedEntityId) fetchLineage(selectedEntityId, direction, depth, minConfidence);
  }, [selectedEntityId, direction, minConfidence, fetchLineage]);

  const handleConfidenceChange = useCallback((conf: number) => {
    setMinConfidence(conf);
    if (selectedEntityId) fetchLineage(selectedEntityId, direction, maxDepth, conf);
  }, [selectedEntityId, direction, maxDepth, fetchLineage]);

  const filterConfig = minConfidence > 0 ? { minConfidence } : undefined;

  return (
    <div className="flex flex-col h-full p-6 space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold text-[var(--text-primary)]">Lineage Explorer</h1>
        <WizardActivityTicker />
      </div>

      <div className="max-w-md">
        <EntityPicker onSelect={handleEntitySelect} placeholder="Select an entity to trace lineage..." />
      </div>

      <LineageControls
        direction={direction}
        maxDepth={maxDepth}
        minConfidence={minConfidence}
        tableView={tableView}
        onDirectionChange={handleDirectionChange}
        onMaxDepthChange={handleDepthChange}
        onMinConfidenceChange={handleConfidenceChange}
        onTableViewChange={setTableView}
      />

      {loading && (
        <div className="animate-pulse text-[var(--text-muted)] py-8 text-center">Loading lineage...</div>
      )}

      {error && (
        <div className="rounded-xl border border-red-500/30 bg-red-500/5 p-4 text-sm text-red-400">
          {error}
        </div>
      )}

      {!loading && !error && !selectedEntityId && (
        <div className="flex-1 flex items-center justify-center text-[var(--text-muted)]">
          Select an entity to view its lineage
        </div>
      )}

      {!loading && !error && lineageData && (
        <>
          <div className="text-sm text-[var(--text-muted)]">
            {lineageData.total_nodes} nodes found
            {lineageData.truncated && <span className="text-amber-500 ml-2">(truncated)</span>}
          </div>
          {tableView ? (
            <LineageTable
              nodes={lineageData.nodes}
              relationships={lineageData.relationships}
              onEntityClick={openEntity}
            />
          ) : (
            <div className="flex-1 min-h-[400px]">
              <GraphCanvas
                elements={elements}
                layout="dagre"
                onNodeClick={openEntity}
                selectedNodeId={selectedEntityId ?? undefined}
                filterConfig={filterConfig}
                className="h-full"
                wizardEntityStatuses={activity?.entity_statuses}
                draftStatusMap={draftStatusMap as Record<string, string>}
                contextOverlayEntityIds={contextOverlay.isActive ? contextOverlay.overlayEntityIds : undefined}
              />
            </div>
          )}
        </>
      )}

      <ContextDetailPanel
        breakdown={contextOverlay.breakdown}
        isOpen={contextOverlay.isActive}
        onClose={contextOverlay.deactivateOverlay}
      />
    </div>
  );
}
