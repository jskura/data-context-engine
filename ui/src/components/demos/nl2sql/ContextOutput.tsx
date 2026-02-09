import type { NL2SQLContextResponse } from '../../../api/types.ts';

interface ContextOutputProps {
  data: NL2SQLContextResponse;
}

export default function NL2SQLContextOutput({ data }: ContextOutputProps) {
  const pkg = data.context_package;

  return (
    <div className="space-y-4">
      <h3 className="text-sm font-semibold text-[var(--text-primary)]">Context Package</h3>

      {/* Summary stats */}
      <div className="grid grid-cols-4 gap-3">
        {[
          { label: 'Schema Tables', value: pkg.schema.tables.length },
          { label: 'Semantic Metrics', value: pkg.semantic.metrics.length },
          { label: 'Business Terms', value: pkg.semantic.business_terms.length },
          { label: 'Sample Queries', value: pkg.samples.queries.length },
        ].map(stat => (
          <div key={stat.label} className="rounded-lg bg-[var(--bg-card)] border border-[var(--border)] p-3">
            <div className="text-lg font-bold text-[var(--text-primary)]">{stat.value}</div>
            <div className="text-xs text-[var(--text-muted)]">{stat.label}</div>
          </div>
        ))}
      </div>

      {/* Tables */}
      {pkg.schema.tables.length > 0 && (
        <div>
          <h4 className="text-xs font-medium text-[var(--text-muted)] mb-2">Tables Included</h4>
          <div className="space-y-1">
            {pkg.schema.tables.map((t, i) => (
              <div key={i} className="flex items-center justify-between px-3 py-2 rounded bg-[var(--bg-surface)] text-sm">
                <span className="font-mono text-[var(--text-primary)]">{t.full_name || t.name}</span>
                <div className="flex items-center gap-3 text-xs text-[var(--text-muted)]">
                  <span>{t.columns.length} cols</span>
                  {t.description && <span className="max-w-[200px] truncate">{t.description}</span>}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Metrics */}
      {pkg.semantic.metrics.length > 0 && (
        <div>
          <h4 className="text-xs font-medium text-[var(--text-muted)] mb-2">Semantic Metrics</h4>
          <div className="space-y-1">
            {pkg.semantic.metrics.map((m, i) => (
              <div key={i} className="flex items-center justify-between px-3 py-2 rounded bg-[var(--bg-surface)] text-sm">
                <span className="text-[var(--text-primary)]">{m.name}</span>
                <span className="font-mono text-xs text-[var(--text-muted)]">{m.expression}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Business terms */}
      {pkg.semantic.business_terms.length > 0 && (
        <div>
          <h4 className="text-xs font-medium text-[var(--text-muted)] mb-2">Business Terms</h4>
          <div className="space-y-1">
            {pkg.semantic.business_terms.map((bt, i) => (
              <div key={i} className="px-3 py-2 rounded bg-[var(--bg-surface)] text-sm">
                <span className="font-medium text-[var(--text-primary)]">{bt.term}</span>
                <p className="text-xs text-[var(--text-muted)] mt-0.5">{bt.definition}</p>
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
