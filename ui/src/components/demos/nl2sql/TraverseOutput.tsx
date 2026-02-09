import type { TraverseResponse } from '../../../api/types.ts';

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
  const layers = [...new Set(data.tables_found.map(t => t.layer))];
  const glossaryMatches = data.traversal_path.steps
    .flatMap(s => s.matches ?? []);

  return (
    <div className="space-y-4">
      <h3 className="text-sm font-semibold text-[var(--text-primary)]">Traversal Results</h3>

      <div className="flex gap-4 text-xs text-[var(--text-muted)]">
        <span>Algorithm: <span className="text-[var(--text-secondary)]">{data.traversal_path.algorithm}</span></span>
        <span>Steps: {data.traversal_path.steps.length}</span>
        <span>Nodes visited: {data.traversal_path.statistics.nodes_visited}</span>
        <span>Depth: {data.traversal_path.statistics.max_depth}</span>
      </div>

      {/* Layer legend */}
      {layers.length > 0 && (
        <div className="flex gap-3">
          {layers.map(layer => (
            <span key={layer} className="flex items-center gap-1.5 text-xs">
              <span
                className="w-2.5 h-2.5 rounded-full"
                style={{ backgroundColor: LAYER_COLORS[layer] ?? '#6b7280' }}
              />
              {layer}
            </span>
          ))}
        </div>
      )}

      {/* Traversal steps */}
      {data.traversal_path.steps.length > 0 && (
        <div>
          <h4 className="text-xs font-medium text-[var(--text-muted)] mb-2">Traversal Steps</h4>
          <div className="space-y-1">
            {data.traversal_path.steps.map((step, i) => (
              <div key={i} className="flex items-center gap-2 px-3 py-1.5 rounded bg-[var(--bg-card)] text-xs">
                <span className="font-mono text-[var(--text-muted)] w-6">{step.step}</span>
                <span className="text-[var(--text-secondary)]">{step.action}</span>
                {step.input && (
                  <span className="text-[var(--text-muted)]">({step.input.join(', ')})</span>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Glossary matches */}
      {glossaryMatches.length > 0 && (
        <div>
          <h4 className="text-xs font-medium text-[var(--text-muted)] mb-2">Glossary Matches</h4>
          <div className="flex flex-wrap gap-2">
            {glossaryMatches.map((m, i) => (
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
                <div className="flex items-center gap-2">
                  <span
                    className="w-2 h-2 rounded-full"
                    style={{ backgroundColor: LAYER_COLORS[t.layer] ?? '#6b7280' }}
                  />
                  <span className="font-mono text-[var(--text-primary)]">{t.name}</span>
                </div>
                <div className="flex items-center gap-3 text-xs text-[var(--text-muted)]">
                  <span>{t.reason}</span>
                  <span className="font-mono">relevance: {t.relevance_score.toFixed(2)}</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="text-xs text-[var(--text-muted)]">
        Processed in {data.processing_time_ms}ms
      </div>
    </div>
  );
}
