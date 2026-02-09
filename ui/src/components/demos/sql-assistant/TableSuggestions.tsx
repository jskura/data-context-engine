import { Plus } from 'lucide-react';
import type { TableSuggestion } from '../../../api/types.ts';

interface TableSuggestionsProps {
  suggestions: TableSuggestion[];
  onAccept: (suggestion: TableSuggestion) => void;
}

export default function TableSuggestions({ suggestions, onAccept }: TableSuggestionsProps) {
  if (suggestions.length === 0) {
    return <p className="text-sm text-[var(--text-muted)] py-4">No table suggestions available.</p>;
  }

  return (
    <div className="space-y-2">
      {suggestions.map((s, i) => {
        const confColor = s.confidence >= 0.8 ? 'text-green-400' : s.confidence >= 0.5 ? 'text-amber-400' : 'text-red-400';
        return (
          <div key={i} className="rounded-lg border border-[var(--border)] bg-[var(--bg-surface)] p-3">
            <div className="flex items-center justify-between mb-1.5">
              <div className="flex items-center gap-2">
                <span className="font-mono text-sm font-medium text-[var(--text-primary)]">{s.name}</span>
                <span className={`text-xs font-mono ${confColor}`}>({s.confidence.toFixed(2)})</span>
              </div>
              <button
                onClick={() => onAccept(s)}
                className="flex items-center gap-1 px-2 py-1 rounded text-xs bg-blue-500/10 text-blue-400 hover:bg-blue-500/20 transition-colors"
              >
                <Plus size={12} /> Add
              </button>
            </div>
            {s.reasons.length > 0 && (
              <p className="text-xs text-[var(--text-muted)] mb-1.5">
                Why: {s.reasons.join(', ')}
              </p>
            )}
            {s.relevant_columns.length > 0 && (
              <div className="flex flex-wrap gap-1">
                {s.relevant_columns.slice(0, 6).map((col, ci) => (
                  <span key={ci} className="px-1.5 py-0.5 rounded bg-[var(--bg-card)] text-[10px] text-[var(--text-muted)] font-mono">
                    {col.name}: {col.data_type}
                  </span>
                ))}
                {s.relevant_columns.length > 6 && (
                  <span className="text-[10px] text-[var(--text-muted)]">+{s.relevant_columns.length - 6} more</span>
                )}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
