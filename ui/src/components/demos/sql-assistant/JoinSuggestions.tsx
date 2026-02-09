import { Plus, Link } from 'lucide-react';
import type { JoinSuggestion } from '../../../api/types.ts';

const SOURCE_LABELS: Record<string, { label: string; color: string }> = {
  foreign_key: { label: 'FK', color: 'bg-green-500/10 text-green-400' },
  usage_pattern: { label: 'Usage', color: 'bg-purple-500/10 text-purple-400' },
  inferred: { label: 'Inferred', color: 'bg-amber-500/10 text-amber-400' },
};

interface JoinSuggestionsProps {
  suggestions: JoinSuggestion[];
  onAccept: (suggestion: JoinSuggestion) => void;
}

export default function JoinSuggestions({ suggestions, onAccept }: JoinSuggestionsProps) {
  if (suggestions.length === 0) {
    return <p className="text-sm text-[var(--text-muted)] py-4">No join suggestions available.</p>;
  }

  return (
    <div className="space-y-2">
      {suggestions.map((j, i) => {
        const srcInfo = SOURCE_LABELS[j.source] ?? { label: j.source, color: 'bg-[var(--bg-card)] text-[var(--text-muted)]' };
        const confColor = j.confidence >= 0.8 ? 'text-green-400' : j.confidence >= 0.5 ? 'text-amber-400' : 'text-red-400';

        return (
          <div key={i} className="rounded-lg border border-[var(--border)] bg-[var(--bg-surface)] p-3">
            <div className="flex items-center justify-between mb-2">
              <div className="flex items-center gap-2">
                <Link size={12} className="text-[var(--text-muted)]" />
                <span className="font-mono text-sm text-[var(--text-primary)]">
                  {j.left_table} → {j.right_table}
                </span>
                <span className={`px-1.5 py-0.5 rounded text-[10px] font-medium ${srcInfo.color}`}>
                  {srcInfo.label}
                </span>
                <span className={`text-xs font-mono ${confColor}`}>{j.confidence.toFixed(2)}</span>
              </div>
              <button
                onClick={() => onAccept(j)}
                className="flex items-center gap-1 px-2 py-1 rounded text-xs bg-blue-500/10 text-blue-400 hover:bg-blue-500/20 transition-colors"
              >
                <Plus size={12} /> Add
              </button>
            </div>
            <pre className="text-xs font-mono text-[var(--text-muted)] bg-[var(--bg-card)] rounded p-2 overflow-auto">
              {j.sql_snippet}
            </pre>
          </div>
        );
      })}
    </div>
  );
}
