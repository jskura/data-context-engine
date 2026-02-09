import { useState, useMemo } from 'react';
import { Plus, Check } from 'lucide-react';
import { insertMetric, previewRewrite } from '../../../../lib/queryRewriter.ts';
import type { MetricSuggestion } from '../../../../api/types.ts';

interface MetricCardProps {
  metric: MetricSuggestion;
  currentSql: string;
  onApply: (metric: MetricSuggestion) => void;
}

const TYPE_COLORS: Record<string, string> = {
  simple: 'bg-purple-500/10 text-purple-400',
  derived: 'bg-indigo-500/10 text-indigo-400',
  cumulative: 'bg-violet-500/10 text-violet-400',
  ratio: 'bg-fuchsia-500/10 text-fuchsia-400',
};

export default function MetricCard({ metric, currentSql, onApply }: MetricCardProps) {
  const [expanded, setExpanded] = useState(false);
  const [applied, setApplied] = useState(false);

  const confColor = metric.confidence >= 0.8 ? 'text-green-400'
    : metric.confidence >= 0.5 ? 'text-amber-400' : 'text-red-400';

  const preview = useMemo(() => {
    if (!expanded) return null;
    const rewrite = insertMetric(currentSql, metric);
    return previewRewrite(currentSql, rewrite);
  }, [expanded, currentSql, metric]);

  const handleApply = () => {
    if (applied) return;
    onApply(metric);
    setApplied(true);
    setTimeout(() => setApplied(false), 5000);
  };

  return (
    <div
      className={`rounded-lg border border-[var(--border)] bg-[var(--bg-card)] p-2.5 cursor-pointer transition-all duration-150 hover:border-purple-500/30 ${
        applied ? 'opacity-50' : ''
      }`}
      onClick={() => setExpanded(!expanded)}
      onDoubleClick={(e) => { e.stopPropagation(); handleApply(); }}
    >
      {/* Summary row */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <span className="font-mono text-sm font-medium text-[var(--text-primary)]">
            {metric.label}
          </span>
          <span className={`px-1.5 py-0.5 rounded text-[10px] ${TYPE_COLORS[metric.metric_type] ?? 'bg-purple-500/10 text-purple-400'}`}>
            {metric.metric_type}
          </span>
          <span className={`text-xs font-mono ${confColor}`}>
            {metric.confidence.toFixed(2)}
          </span>
        </div>
        <button
          onClick={(e) => { e.stopPropagation(); handleApply(); }}
          className="flex items-center gap-1 px-2 py-0.5 rounded text-xs bg-purple-500/10 text-purple-400 hover:bg-purple-500/20"
        >
          {applied ? <Check size={12} /> : <Plus size={12} />}
          {applied ? 'Applied' : 'Apply'}
        </button>
      </div>

      {/* Expanded detail */}
      {expanded && (
        <div className="mt-2 pt-2 border-t border-[var(--border)] space-y-1.5">
          <p className="text-xs text-[var(--text-muted)]">{metric.description}</p>

          {/* SQL snippet */}
          <div>
            <p className="text-[10px] text-[var(--text-muted)] uppercase tracking-wider">SQL Expression</p>
            <code className="block mt-0.5 px-2 py-1 rounded bg-[var(--bg-surface)] text-[11px] text-purple-300 font-mono">
              {metric.sql_snippet}
            </code>
          </div>

          {/* Reasons */}
          {metric.reasons.length > 0 && (
            <p className="text-xs text-[var(--text-muted)]">
              Why: {metric.reasons.join(', ')}
            </p>
          )}

          {/* Dimensions */}
          {metric.dimensions.length > 0 && (
            <div>
              <p className="text-[10px] text-[var(--text-muted)] uppercase tracking-wider">Valid Dimensions</p>
              <div className="flex flex-wrap gap-1 mt-0.5">
                {metric.dimensions.map((dim, i) => (
                  <span key={i} className="px-1.5 py-0.5 rounded bg-[var(--bg-surface)] text-[10px] text-[var(--text-muted)] font-mono">
                    {dim}
                  </span>
                ))}
              </div>
            </div>
          )}

          {/* Filters */}
          {metric.filters.length > 0 && (
            <div>
              <p className="text-[10px] text-[var(--text-muted)] uppercase tracking-wider">Default Filters</p>
              {metric.filters.map((f, i) => (
                <code key={i} className="block mt-0.5 px-2 py-0.5 rounded bg-amber-500/5 text-[10px] text-amber-400 font-mono">
                  {f}
                </code>
              ))}
            </div>
          )}

          {/* Preview diff */}
          {preview && (
            <div className="mt-1.5 rounded bg-[var(--bg-surface)] p-2 font-mono text-[10px] leading-relaxed">
              <p className="text-[var(--text-muted)] line-through">{preview.before.split('\n')[0]}</p>
              <p className="text-green-400">{preview.after.split('\n')[0]}</p>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
