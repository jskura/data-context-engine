import type { ParseResponse } from '../../../api/types.ts';

const CONCEPT_COLORS: Record<string, string> = {
  METRIC: 'bg-purple-500/10 text-purple-400 border-purple-500/30',
  ENTITY: 'bg-blue-500/10 text-blue-400 border-blue-500/30',
  TEMPORAL: 'bg-cyan-500/10 text-cyan-400 border-cyan-500/30',
  FILTER: 'bg-amber-500/10 text-amber-400 border-amber-500/30',
  RANKING: 'bg-green-500/10 text-green-400 border-green-500/30',
  AGGREGATION: 'bg-orange-500/10 text-orange-400 border-orange-500/30',
  DIMENSION: 'bg-teal-500/10 text-teal-400 border-teal-500/30',
  COMPARISON: 'bg-pink-500/10 text-pink-400 border-pink-500/30',
};

interface ParseOutputProps {
  data: ParseResponse;
}

export default function ParseOutput({ data }: ParseOutputProps) {
  return (
    <div className="space-y-4">
      <h3 className="text-sm font-semibold text-[var(--text-primary)]">Parse Results</h3>

      <div className="flex flex-wrap gap-2">
        {data.concepts.map((concept, i) => (
          <span
            key={i}
            className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border text-xs font-medium ${
              CONCEPT_COLORS[concept.type] ?? 'bg-[var(--bg-card)] text-[var(--text-secondary)] border-[var(--border)]'
            }`}
          >
            <span className="uppercase text-[10px] opacity-70">{concept.type}</span>
            <span>{concept.text}</span>
            <span className="opacity-60 font-mono">{concept.confidence.toFixed(2)}</span>
          </span>
        ))}
      </div>

      {data.intent && (
        <div className="flex items-center gap-3">
          <span className="text-xs text-[var(--text-muted)]">Intent:</span>
          <span className="px-2.5 py-1 rounded-md bg-[var(--bg-card)] border border-[var(--border)] text-sm font-medium text-[var(--text-primary)]">
            {data.intent.type}
          </span>
          <span className="text-xs font-mono text-[var(--text-muted)]">
            ({data.intent.confidence.toFixed(2)})
          </span>
        </div>
      )}

      {data.ambiguities.length > 0 && (
        <div className="space-y-2">
          <h4 className="text-xs font-medium text-[var(--text-muted)]">Ambiguities Detected</h4>
          {data.ambiguities.map((a, i) => (
            <div key={i} className="rounded-lg border border-amber-500/30 bg-amber-500/5 p-3">
              <p className="text-sm text-amber-400 mb-1">{a.clarification_question}</p>
              <div className="flex flex-wrap gap-1.5">
                {a.options.map((opt, j) => (
                  <span key={j} className="px-2 py-0.5 rounded bg-amber-500/10 text-xs text-amber-300">
                    {opt.label}
                  </span>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}

      {data.status === 'CLARIFICATION_NEEDED' && data.clarification && (
        <div className="rounded-lg border border-amber-500/30 bg-amber-500/5 p-3">
          <p className="text-sm text-amber-400">{data.clarification.question}</p>
        </div>
      )}

      <div className="text-xs text-[var(--text-muted)]">
        Processed in {data.processing_time_ms}ms
      </div>
    </div>
  );
}
