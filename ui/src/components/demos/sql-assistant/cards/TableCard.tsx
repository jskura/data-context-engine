import { useState, useMemo } from 'react';
import { Plus, Check } from 'lucide-react';
import { insertTable, previewRewrite } from '../../../../lib/queryRewriter.ts';
import type { TableSuggestion } from '../../../../api/types.ts';

interface TableCardProps {
  suggestion: TableSuggestion;
  /** Current SQL text — needed for preview diff. */
  currentSql: string;
  onAccept: (suggestion: TableSuggestion) => void;
}

export default function TableCard({ suggestion, currentSql, onAccept }: TableCardProps) {
  const [expanded, setExpanded] = useState(false);
  const [applied, setApplied] = useState(false);

  const confColor = suggestion.confidence >= 0.8 ? 'text-green-400'
    : suggestion.confidence >= 0.5 ? 'text-amber-400' : 'text-red-400';

  // Compute preview lazily when expanded
  const preview = useMemo(() => {
    if (!expanded) return null;
    const rewrite = insertTable(currentSql, suggestion);
    return previewRewrite(currentSql, rewrite);
  }, [expanded, currentSql, suggestion]);

  const handleApply = () => {
    if (applied) return;
    onAccept(suggestion);
    setApplied(true);
    setTimeout(() => setApplied(false), 5000);
  };

  return (
    <div
      className={`rounded-lg border border-[var(--border)] bg-[var(--bg-card)] p-2.5 cursor-pointer transition-all duration-150 hover:border-blue-500/30 ${
        applied ? 'opacity-50' : ''
      }`}
      onClick={() => setExpanded(!expanded)}
      onDoubleClick={(e) => { e.stopPropagation(); handleApply(); }}
    >
      {/* Summary row (always visible) */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <span className="font-mono text-sm font-medium text-[var(--text-primary)]">
            {suggestion.name}
          </span>
          <span className={`text-xs font-mono ${confColor}`}>
            {suggestion.confidence.toFixed(2)}
          </span>
        </div>
        {/* PRIMARY apply action — the button */}
        <button
          onClick={(e) => { e.stopPropagation(); handleApply(); }}
          className="flex items-center gap-1 px-2 py-0.5 rounded text-xs bg-blue-500/10 text-blue-400 hover:bg-blue-500/20"
        >
          {applied ? <Check size={12} /> : <Plus size={12} />}
          {applied ? 'Added' : 'Add'}
        </button>
      </div>

      {/* Expanded detail (on click) */}
      {expanded && (
        <div className="mt-2 pt-2 border-t border-[var(--border)] space-y-1.5">
          {suggestion.reasons.length > 0 && (
            <p className="text-xs text-[var(--text-muted)]">
              Why: {suggestion.reasons.join(', ')}
            </p>
          )}
          {suggestion.relevant_columns.length > 0 && (
            <div className="space-y-0.5">
              <p className="text-[10px] text-[var(--text-muted)] uppercase tracking-wider">Columns</p>
              <div className="flex flex-wrap gap-1">
                {suggestion.relevant_columns.map((col, i) => (
                  <span key={i} className="px-1.5 py-0.5 rounded bg-[var(--bg-surface)] text-[10px] text-[var(--text-muted)] font-mono">
                    {col.name}: {col.data_type}
                  </span>
                ))}
              </div>
            </div>
          )}
          {/* Preview diff — shows proposed SQL change */}
          {preview && (
            <div className="mt-1.5 rounded bg-[var(--bg-surface)] p-2 font-mono text-[10px] leading-relaxed">
              <p className="text-[var(--text-muted)] line-through">{preview.before.split('\n').slice(-2).join('\n')}</p>
              <p className="text-green-400">{preview.after.split('\n').slice(-2).join('\n')}</p>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
