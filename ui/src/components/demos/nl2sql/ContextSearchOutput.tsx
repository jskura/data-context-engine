import type { ContextSearchResultData } from '../../../api/types.ts';

interface ContextSearchOutputProps {
  data: ContextSearchResultData;
}

export default function ContextSearchOutput({ data }: ContextSearchOutputProps) {
  const confidenceColor = data.confidence >= 0.8
    ? 'text-green-400'
    : data.confidence >= 0.5
      ? 'text-amber-400'
      : 'text-red-400';

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-semibold text-[var(--text-primary)]">Context Search Results</h3>
        <div className="flex items-center gap-3">
          <span className={`text-sm font-mono font-medium ${confidenceColor}`}>
            {(data.confidence * 100).toFixed(0)}% confidence
          </span>
          <span className="text-xs text-[var(--text-muted)]">
            {data.processing_time_ms.toFixed(0)}ms
          </span>
        </div>
      </div>

      {/* Reasoning */}
      {data.reasoning && (
        <div className="rounded-lg bg-[var(--bg-card)] border border-[var(--border)] p-3">
          <h4 className="text-xs font-semibold text-[var(--text-muted)] mb-1 uppercase tracking-wider">Agent Reasoning</h4>
          <p className="text-sm text-[var(--text-secondary)] whitespace-pre-wrap">{data.reasoning}</p>
        </div>
      )}

      {/* Stats row */}
      <div className="flex gap-4">
        <div className="rounded-lg bg-blue-500/5 border border-blue-500/20 px-3 py-2 text-center">
          <div className="text-lg font-bold text-blue-400">{data.tables.length}</div>
          <div className="text-xs text-[var(--text-muted)]">Tables</div>
        </div>
        <div className="rounded-lg bg-purple-500/5 border border-purple-500/20 px-3 py-2 text-center">
          <div className="text-lg font-bold text-purple-400">{data.joins.length}</div>
          <div className="text-xs text-[var(--text-muted)]">Joins</div>
        </div>
        <div className="rounded-lg bg-amber-500/5 border border-amber-500/20 px-3 py-2 text-center">
          <div className="text-lg font-bold text-amber-400">{data.concepts.length}</div>
          <div className="text-xs text-[var(--text-muted)]">Concepts</div>
        </div>
        <div className="rounded-lg bg-emerald-500/5 border border-emerald-500/20 px-3 py-2 text-center">
          <div className="text-lg font-bold text-emerald-400">{data.tool_calls.length}</div>
          <div className="text-xs text-[var(--text-muted)]">Tool Calls</div>
        </div>
      </div>

      {/* Concepts */}
      {data.concepts.length > 0 && (
        <div>
          <h4 className="text-xs font-semibold text-[var(--text-muted)] mb-2 uppercase tracking-wider">Resolved Concepts</h4>
          <div className="flex flex-wrap gap-2">
            {data.concepts.map((c, i) => (
              <span key={i} className="inline-flex items-center gap-1.5 rounded-full bg-amber-500/10 px-2.5 py-1 text-xs text-amber-400">
                <span className="font-medium">{c.concept}</span>
                {c.resolved_name && c.resolved_name !== c.concept && (
                  <span className="text-amber-400/60"> → {c.resolved_name}</span>
                )}
              </span>
            ))}
          </div>
        </div>
      )}

      {/* Tables */}
      {data.tables.length > 0 && (
        <div>
          <h4 className="text-xs font-semibold text-[var(--text-muted)] mb-2 uppercase tracking-wider">Discovered Tables</h4>
          <div className="space-y-2">
            {data.tables.map((t, i) => (
              <div key={i} className="rounded-lg bg-[var(--bg-card)] border border-[var(--border)] p-3">
                <div className="flex items-center justify-between mb-1">
                  <span className="text-sm font-mono font-medium text-blue-400">
                    {t.dataset ? `${t.dataset}.${t.name}` : t.name}
                  </span>
                  <span className="text-xs font-mono text-[var(--text-muted)]">
                    {(t.confidence * 100).toFixed(0)}%
                  </span>
                </div>
                {t.description && (
                  <p className="text-xs text-[var(--text-muted)] mb-1">{t.description}</p>
                )}
                {t.relevance_reasoning && (
                  <p className="text-xs text-[var(--text-secondary)] italic mb-1">{t.relevance_reasoning}</p>
                )}
                {t.columns.length > 0 && (
                  <div className="flex flex-wrap gap-1 mt-1">
                    {t.columns.slice(0, 10).map((col, j) => (
                      <span key={j} className="rounded bg-[var(--bg-surface)] px-1.5 py-0.5 text-[10px] font-mono text-[var(--text-muted)]">
                        {col.name}
                        {col.is_key && <span className="text-amber-400 ml-0.5">*</span>}
                      </span>
                    ))}
                    {t.columns.length > 10 && (
                      <span className="text-[10px] text-[var(--text-muted)]">+{t.columns.length - 10} more</span>
                    )}
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Joins */}
      {data.joins.length > 0 && (
        <div>
          <h4 className="text-xs font-semibold text-[var(--text-muted)] mb-2 uppercase tracking-wider">Join Paths</h4>
          <div className="space-y-1">
            {data.joins.map((j, i) => (
              <div key={i} className="text-xs font-mono text-[var(--text-secondary)]">
                <span className="text-purple-400">{j.from_table}</span>
                <span className="text-[var(--text-muted)]"> ↔ </span>
                <span className="text-purple-400">{j.to_table}</span>
                <span className="text-[var(--text-muted)] ml-2">{j.join_condition}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Tool calls */}
      {data.tool_calls.length > 0 && (
        <details className="group">
          <summary className="text-xs font-semibold text-[var(--text-muted)] uppercase tracking-wider cursor-pointer hover:text-[var(--text-secondary)]">
            Agent Tool Calls ({data.tool_calls.length})
          </summary>
          <div className="mt-2 space-y-1">
            {data.tool_calls.map((tc, i) => (
              <div key={i} className="flex items-center gap-2 text-xs">
                <span className="font-mono text-emerald-400">{tc.tool_name}</span>
                <span className="text-[var(--text-muted)]">
                  {tc.duration_ms > 0 && `${tc.duration_ms.toFixed(0)}ms`}
                </span>
                <span className="text-[var(--text-muted)] truncate max-w-[300px]">
                  {JSON.stringify(tc.arguments)}
                </span>
              </div>
            ))}
          </div>
        </details>
      )}
    </div>
  );
}
