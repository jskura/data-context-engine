import LayerBadge from '../shared/LayerBadge.tsx';
import type { EntityComparisonResponse } from '../../api/types.ts';

interface EntityComparisonProps {
  comparison: EntityComparisonResponse;
}

export default function EntityComparison({ comparison }: EntityComparisonProps) {
  const { entity_a, entity_b, similarity_score, column_comparison, recommendation } = comparison;

  return (
    <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4 space-y-4">
      <div className="flex items-center justify-between">
        <span className="text-sm font-medium text-[var(--text-muted)]">Comparison</span>
        <span className="text-lg font-bold font-mono text-[var(--text-primary)]">{(similarity_score * 100).toFixed(0)}% similar</span>
      </div>

      <div className="grid grid-cols-2 gap-4">
        <div className="rounded-lg border border-[var(--border)] p-3">
          <div className="font-mono text-sm text-[var(--text-primary)]">{entity_a.name}</div>
          <LayerBadge entityType={entity_a.entity_type} />
          <div className="text-xs text-[var(--text-muted)] mt-1">{entity_a.source_system}</div>
        </div>
        <div className="rounded-lg border border-[var(--border)] p-3">
          <div className="font-mono text-sm text-[var(--text-primary)]">{entity_b.name}</div>
          <LayerBadge entityType={entity_b.entity_type} />
          <div className="text-xs text-[var(--text-muted)] mt-1">{entity_b.source_system}</div>
        </div>
      </div>

      {column_comparison && (
        <div className="space-y-2">
          {column_comparison.common_columns.length > 0 && (
            <div>
              <span className="text-xs font-medium text-green-500">Common Columns ({column_comparison.common_columns.length})</span>
              <div className="flex flex-wrap gap-1 mt-1">
                {column_comparison.common_columns.map(c => (
                  <span key={c} className="px-1.5 py-0.5 text-[10px] rounded bg-green-500/10 text-green-500 font-mono">{c}</span>
                ))}
              </div>
            </div>
          )}
          {column_comparison.only_in_a.length > 0 && (
            <div>
              <span className="text-xs font-medium text-blue-500">Only in {entity_a.name} ({column_comparison.only_in_a.length})</span>
              <div className="flex flex-wrap gap-1 mt-1">
                {column_comparison.only_in_a.map(c => (
                  <span key={c} className="px-1.5 py-0.5 text-[10px] rounded bg-blue-500/10 text-blue-500 font-mono">{c}</span>
                ))}
              </div>
            </div>
          )}
          {column_comparison.only_in_b.length > 0 && (
            <div>
              <span className="text-xs font-medium text-orange-500">Only in {entity_b.name} ({column_comparison.only_in_b.length})</span>
              <div className="flex flex-wrap gap-1 mt-1">
                {column_comparison.only_in_b.map(c => (
                  <span key={c} className="px-1.5 py-0.5 text-[10px] rounded bg-orange-500/10 text-orange-500 font-mono">{c}</span>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {recommendation && (
        <div className="px-3 py-2 rounded-lg bg-[var(--bg-card)] text-sm text-[var(--text-secondary)]">
          {recommendation}
        </div>
      )}
    </div>
  );
}
