import type { NL2SQLContextResponse } from '../../../api/types.ts';

interface ContextOutputProps {
  data: NL2SQLContextResponse;
}

export default function NL2SQLContextOutput({ data }: ContextOutputProps) {
  return (
    <div className="space-y-4">
      <h3 className="text-sm font-semibold text-[var(--text-primary)]">Context Package</h3>

      {/* Summary stats */}
      <div className="grid grid-cols-4 gap-3">
        {[
          { label: 'Schema Tables', value: data.schema_tables },
          { label: 'Semantic Metrics', value: data.semantic_metrics },
          { label: 'Temporal Resolution', value: data.temporal_resolution },
          { label: 'Sample Queries', value: data.sample_queries_count },
        ].map(stat => (
          <div key={stat.label} className="rounded-lg bg-[var(--bg-card)] border border-[var(--border)] p-3">
            <div className="text-lg font-bold text-[var(--text-primary)]">{stat.value}</div>
            <div className="text-xs text-[var(--text-muted)]">{stat.label}</div>
          </div>
        ))}
      </div>

      {/* Context summary */}
      {data.context_summary && (
        <div className="rounded-lg bg-[var(--bg-card)] border border-[var(--border)] p-4">
          <p className="text-sm text-[var(--text-secondary)]">{data.context_summary}</p>
        </div>
      )}

      {/* Tables */}
      {data.tables.length > 0 && (
        <div>
          <h4 className="text-xs font-medium text-[var(--text-muted)] mb-2">Tables Included</h4>
          <div className="space-y-1">
            {data.tables.map((t, i) => (
              <div key={i} className="flex items-center justify-between px-3 py-2 rounded bg-[var(--bg-surface)] text-sm">
                <span className="font-mono text-[var(--text-primary)]">{t.name}</span>
                <div className="flex items-center gap-3 text-xs text-[var(--text-muted)]">
                  <span>{t.columns} cols</span>
                  <span>relevance: {t.relevance.toFixed(2)}</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Metrics */}
      {data.metrics.length > 0 && (
        <div>
          <h4 className="text-xs font-medium text-[var(--text-muted)] mb-2">Semantic Metrics</h4>
          <div className="space-y-1">
            {data.metrics.map((m, i) => (
              <div key={i} className="flex items-center justify-between px-3 py-2 rounded bg-[var(--bg-surface)] text-sm">
                <span className="text-[var(--text-primary)]">{m.name}</span>
                <div className="flex items-center gap-3 text-xs text-[var(--text-muted)]">
                  <span className="font-mono">{m.expression}</span>
                  <span>({m.source})</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
