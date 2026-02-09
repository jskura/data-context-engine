import { useState, useMemo } from 'react';
import { Plus, Check } from 'lucide-react';
import { insertJoin, previewRewrite } from '../../../../lib/queryRewriter.ts';
import type { JoinSuggestion } from '../../../../api/types.ts';

interface JoinCardProps {
  suggestion: JoinSuggestion;
  currentSql: string;
  onAccept: (suggestion: JoinSuggestion) => void;
}

const SOURCE_COLORS: Record<string, string> = {
  foreign_key: 'bg-green-500/10 text-green-400',
  usage_pattern: 'bg-blue-500/10 text-blue-400',
  inferred: 'bg-amber-500/10 text-amber-400',
};

export default function JoinCard({ suggestion, currentSql, onAccept }: JoinCardProps) {
  const [expanded, setExpanded] = useState(false);
  const [applied, setApplied] = useState(false);

  const confColor = suggestion.confidence >= 0.8 ? 'text-green-400'
    : suggestion.confidence >= 0.5 ? 'text-amber-400' : 'text-red-400';

  const preview = useMemo(() => {
    if (!expanded) return null;
    const rewrite = insertJoin(currentSql, suggestion);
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
      className={`rounded-lg border border-[var(--border)] bg-[var(--bg-card)] p-2.5 cursor-pointer transition-all duration-150 hover:border-purple-500/30 ${
        applied ? 'opacity-50' : ''
      }`}
      onClick={() => setExpanded(!expanded)}
      onDoubleClick={(e) => { e.stopPropagation(); handleApply(); }}
    >
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <span className="font-mono text-sm font-medium text-[var(--text-primary)]">
            {suggestion.left_table} &rarr; {suggestion.right_table}
          </span>
          <span className={`text-xs font-mono ${confColor}`}>
            {suggestion.confidence.toFixed(2)}
          </span>
          <span className={`px-1.5 py-0.5 rounded text-[10px] ${SOURCE_COLORS[suggestion.source] ?? 'bg-gray-500/10 text-gray-400'}`}>
            {suggestion.source.replace('_', ' ')}
          </span>
        </div>
        <button
          onClick={(e) => { e.stopPropagation(); handleApply(); }}
          className="flex items-center gap-1 px-2 py-0.5 rounded text-xs bg-purple-500/10 text-purple-400 hover:bg-purple-500/20"
        >
          {applied ? <Check size={12} /> : <Plus size={12} />}
          {applied ? 'Added' : 'Add'}
        </button>
      </div>

      {expanded && (
        <div className="mt-2 pt-2 border-t border-[var(--border)] space-y-1.5">
          <p className="text-xs text-[var(--text-muted)] font-mono">
            ON {suggestion.join_condition}
          </p>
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
