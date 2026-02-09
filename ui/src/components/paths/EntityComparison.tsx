import LayerBadge from '../shared/LayerBadge.tsx';
import type { EntityComparisonResponse } from '../../api/types.ts';

interface EntityComparisonProps {
  comparison: EntityComparisonResponse;
}

const GRAPH_SIGNALS = new Set(['lineage_overlap', 'neighbor_similarity', 'tag_overlap']);

const COMPONENT_LABELS: Record<string, string> = {
  column_overlap: 'Column Overlap',
  name_similarity: 'Name Similarity',
  schema_structure: 'Schema Structure',
  statistical: 'Statistical',
  lineage_overlap: 'Lineage Overlap',
  neighbor_similarity: 'Neighbor Similarity',
  tag_overlap: 'Tag Overlap',
};

export default function EntityComparison({ comparison }: EntityComparisonProps) {
  const { entity_a, entity_b, similarity_score, components, column_comparison, recommendation, algorithm } = comparison;

  const isEmbedding = algorithm === 'embedding';

  return (
    <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4 space-y-4">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <span className="text-sm font-medium text-[var(--text-muted)]">Comparison</span>
          <span className={`px-2 py-0.5 text-[10px] font-semibold rounded-full ${
            isEmbedding
              ? 'bg-purple-500/15 text-purple-400 border border-purple-500/30'
              : 'bg-blue-500/15 text-blue-400 border border-blue-500/30'
          }`}>
            {algorithm}
          </span>
        </div>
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

      {/* Component Score Breakdown */}
      {components && !isEmbedding && (
        <div className="space-y-1.5">
          <span className="text-xs font-medium text-[var(--text-muted)]">Score Breakdown</span>
          {Object.entries(components).map(([key, value]) => {
            const isGraph = GRAPH_SIGNALS.has(key);
            const label = COMPONENT_LABELS[key] || key;
            return (
              <div key={key} className="flex items-center gap-2 text-xs">
                <span className={`w-36 truncate ${isGraph ? 'italic text-emerald-400' : 'text-[var(--text-secondary)]'}`}>
                  {isGraph ? `${label} *` : label}
                </span>
                <div className="flex-1 h-2 rounded-full bg-[var(--bg-card)] overflow-hidden">
                  <div
                    className={`h-full rounded-full transition-all ${isGraph ? 'bg-emerald-500' : 'bg-blue-500'}`}
                    style={{ width: `${(value * 100).toFixed(0)}%` }}
                  />
                </div>
                <span className="w-10 text-right font-mono text-[var(--text-muted)]">
                  {(value * 100).toFixed(0)}%
                </span>
              </div>
            );
          })}
          <div className="text-[10px] text-[var(--text-muted)] mt-1">* Graph-aware signals</div>
        </div>
      )}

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
