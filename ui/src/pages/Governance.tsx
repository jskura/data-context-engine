import { useState, useCallback } from 'react';
import { useEntityDetail } from '../hooks/useEntityDetail.ts';
import { useWizardActivity } from '../context/WizardActivityContext.tsx';
import EntityPicker from '../components/shared/EntityPicker.tsx';
import TagCategoryBrowser from '../components/governance/TagCategoryBrowser.tsx';
import AffectedEntitiesList from '../components/governance/AffectedEntitiesList.tsx';
import GraphCanvas from '../components/graph/GraphCanvas.tsx';
import { analyzeImpact } from '../api/impact.ts';
import { TAG_COLORS } from '../lib/colors.ts';
import type { ImpactAnalysisResponse } from '../api/types.ts';
import type cytoscape from 'cytoscape';

type Tab = 'tags' | 'impact';

export default function Governance() {
  const { open: openEntity } = useEntityDetail();
  const { draftStatusMap } = useWizardActivity();
  const [tab, setTab] = useState<Tab>('tags');

  // Impact state
  const [impactData, setImpactData] = useState<ImpactAnalysisResponse | null>(null);
  const [impactElements, setImpactElements] = useState<cytoscape.ElementDefinition[]>([]);
  const [impactDepth, setImpactDepth] = useState(5);
  const [impactLoading, setImpactLoading] = useState(false);
  const [impactError, setImpactError] = useState<string | null>(null);

  const categories = Object.keys(TAG_COLORS);

  const handleImpactAnalysis = useCallback(async (entityId: string) => {
    setImpactLoading(true);
    setImpactError(null);
    try {
      const data = await analyzeImpact(entityId, { max_depth: impactDepth });
      setImpactData(data);

      const nodes: cytoscape.ElementDefinition[] = [
        {
          group: 'nodes',
          data: {
            id: data.root_entity_id,
            label: 'Root',
            entity_type: 'root',
            relationship_count: data.affected_entities.length,
          },
        },
        ...data.affected_entities.map(e => ({
          group: 'nodes' as const,
          data: {
            id: e.entity_id,
            label: (e.name || e.entity_id).slice(0, 20),
            entity_type: e.entity_type || 'unknown',
            relationship_count: 0,
            has_pii: e.tags.some(t => t.toUpperCase().includes('PII')),
          },
        })),
      ];
      const edges: cytoscape.ElementDefinition[] = data.affected_entities.map(e => ({
        group: 'edges' as const,
        data: {
          id: `${data.root_entity_id}-${e.entity_id}`,
          source: data.root_entity_id,
          target: e.entity_id,
          relationship_type: 'impacts',
          confidence: e.path_confidence,
        },
      }));
      setImpactElements([...nodes, ...edges]);
    } catch (err) {
      setImpactError(err instanceof Error ? err.message : 'Failed to analyze impact');
    } finally {
      setImpactLoading(false);
    }
  }, [impactDepth]);

  const tabs: { key: Tab; label: string }[] = [
    { key: 'tags', label: 'Tags' },
    { key: 'impact', label: 'Impact Analysis' },
  ];

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      <h1 className="text-2xl font-bold text-[var(--text-primary)]">Governance</h1>

      <div className="flex gap-1 border-b border-[var(--border)]">
        {tabs.map(t => (
          <button
            key={t.key}
            onClick={() => setTab(t.key)}
            className={`px-4 py-2 text-sm font-medium border-b-2 transition-colors ${
              tab === t.key
                ? 'border-blue-500 text-blue-500'
                : 'border-transparent text-[var(--text-muted)] hover:text-[var(--text-primary)]'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === 'tags' && (
        <TagCategoryBrowser categories={categories} />
      )}

      {tab === 'impact' && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-end gap-4">
            <div className="max-w-md flex-1">
              <EntityPicker onSelect={(id) => handleImpactAnalysis(id)} placeholder="Select entity to analyze impact..." />
            </div>
            <label className="flex items-center gap-2 text-sm">
              <span className="text-[var(--text-muted)]">Depth: {impactDepth}</span>
              <input
                type="range"
                min={1}
                max={10}
                value={impactDepth}
                onChange={e => setImpactDepth(parseInt(e.target.value))}
                className="w-24"
              />
            </label>
          </div>

          {impactLoading && <div className="animate-pulse text-[var(--text-muted)]">Analyzing impact...</div>}
          {impactError && (
            <div className="rounded-xl border border-red-500/30 bg-red-500/5 p-4 text-sm text-red-400">{impactError}</div>
          )}

          {impactData && (
            <>
              <div className="text-sm text-[var(--text-muted)]">
                {impactData.total_affected} affected entities ({impactData.took_ms}ms)
              </div>
              {impactElements.length > 0 && (
                <div className="h-96">
                  <GraphCanvas
                    elements={impactElements}
                    layout="dagre"
                    onNodeClick={openEntity}
                    selectedNodeId={impactData.root_entity_id}
                    className="h-full"
                    draftStatusMap={draftStatusMap as Record<string, string>}
                  />
                </div>
              )}
              <AffectedEntitiesList
                entities={impactData.affected_entities}
                onEntityClick={openEntity}
              />
            </>
          )}
        </div>
      )}
    </div>
  );
}
