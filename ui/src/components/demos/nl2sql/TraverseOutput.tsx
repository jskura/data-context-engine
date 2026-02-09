import { useMemo } from 'react';
import type { TraverseResponse } from '../../../api/types.ts';
import GraphCanvas from '../../graph/GraphCanvas.tsx';
import type cytoscape from 'cytoscape';

const LAYER_COLORS: Record<string, string> = {
  physical: '#3b82f6',
  logical: '#22c55e',
  semantic: '#f97316',
  business: '#a855f7',
};

interface TraverseOutputProps {
  data: TraverseResponse;
}

export default function TraverseOutput({ data }: TraverseOutputProps) {
  const elements: cytoscape.ElementDefinition[] = useMemo(() => {
    const nodes = data.graph_data.nodes.map(n => ({
      data: {
        id: n.id,
        label: n.label,
        entity_type: n.entity_type,
        layer: n.layer,
        source_system: n.source_system ?? '',
      },
    }));

    const edges = data.graph_data.edges.map((e, i) => ({
      data: {
        id: `edge-${i}`,
        source: e.source,
        target: e.target,
        relationship_type: e.relationship_type,
        confidence: e.confidence,
      },
    }));

    return [...nodes, ...edges];
  }, [data.graph_data]);

  return (
    <div className="space-y-4">
      <h3 className="text-sm font-semibold text-[var(--text-primary)]">Traversal Results</h3>

      <div className="flex gap-4 text-xs text-[var(--text-muted)]">
        <span>Strategy: <span className="text-[var(--text-secondary)]">{data.traversal_strategy}</span></span>
        <span>Layers: {data.layers_traversed.join(' → ')}</span>
      </div>

      {/* Layer legend */}
      <div className="flex gap-3">
        {data.layers_traversed.map(layer => (
          <span key={layer} className="flex items-center gap-1.5 text-xs">
            <span
              className="w-2.5 h-2.5 rounded-full"
              style={{ backgroundColor: LAYER_COLORS[layer] ?? '#6b7280' }}
            />
            {layer}
          </span>
        ))}
      </div>

      {/* Mini graph */}
      {elements.length > 0 && (
        <div className="h-64 rounded-lg border border-[var(--border)] bg-[var(--bg-surface)] overflow-hidden">
          <GraphCanvas elements={elements} layout="dagre" />
        </div>
      )}

      {/* Glossary matches */}
      {data.glossary_matches.length > 0 && (
        <div>
          <h4 className="text-xs font-medium text-[var(--text-muted)] mb-2">Glossary Matches</h4>
          <div className="flex flex-wrap gap-2">
            {data.glossary_matches.map((m, i) => (
              <span key={i} className="px-2 py-1 rounded bg-[var(--bg-card)] border border-[var(--border)] text-xs text-[var(--text-secondary)]">
                {m.term} <span className="font-mono text-[var(--text-muted)]">{m.confidence.toFixed(2)}</span>
              </span>
            ))}
          </div>
        </div>
      )}

      {/* Tables found */}
      {data.tables_found.length > 0 && (
        <div>
          <h4 className="text-xs font-medium text-[var(--text-muted)] mb-2">Tables Found</h4>
          <div className="space-y-1">
            {data.tables_found.map((t, i) => (
              <div key={i} className="flex items-center justify-between px-3 py-1.5 rounded bg-[var(--bg-card)] text-sm">
                <span className="font-mono text-[var(--text-primary)]">{t.name}</span>
                <span className="text-xs text-[var(--text-muted)]">relevance: {t.relevance.toFixed(2)}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
