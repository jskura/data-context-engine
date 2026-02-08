import type { PathScores } from '../../api/types.ts';

interface PathScoreBreakdownProps {
  scores: PathScores;
}

const SCORE_ITEMS = [
  { key: 'hop_score', label: 'Hop Count', weight: '30%', color: '#3B82F6' },
  { key: 'quality_score', label: 'Quality', weight: '25%', color: '#10B981' },
  { key: 'freshness_score', label: 'Freshness', weight: '20%', color: '#F59E0B' },
  { key: 'usage_score', label: 'Usage', weight: '15%', color: '#8B5CF6' },
  { key: 'test_score', label: 'Tests', weight: '10%', color: '#EF4444' },
] as const;

export default function PathScoreBreakdown({ scores }: PathScoreBreakdownProps) {
  return (
    <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4 space-y-3">
      <div className="flex items-center justify-between">
        <span className="text-sm font-medium text-[var(--text-muted)]">Score Breakdown</span>
        <span className="text-lg font-bold text-[var(--text-primary)] font-mono">{scores.composite.toFixed(2)}</span>
      </div>
      {SCORE_ITEMS.map(item => {
        const val = scores[item.key];
        return (
          <div key={item.key} className="space-y-1">
            <div className="flex items-center justify-between text-xs">
              <span className="text-[var(--text-secondary)]">{item.label}</span>
              <span className="text-[var(--text-muted)]">{item.weight} - {val.toFixed(2)}</span>
            </div>
            <div className="h-1.5 rounded-full bg-[var(--bg-card)] overflow-hidden">
              <div
                className="h-full rounded-full transition-all"
                style={{ width: `${val * 100}%`, backgroundColor: item.color }}
              />
            </div>
          </div>
        );
      })}
    </div>
  );
}
