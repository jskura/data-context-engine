interface ComponentBreakdownProps {
  scores: Record<string, number>;
}

const WEIGHTS: Record<string, { weight: string; color: string }> = {
  density: { weight: '25%', color: '#3B82F6' },
  confidence: { weight: '25%', color: '#10B981' },
  cross_layer: { weight: '20%', color: '#F59E0B' },
  freshness: { weight: '15%', color: '#8B5CF6' },
  tag_coverage: { weight: '15%', color: '#EF4444' },
};

export default function ComponentBreakdown({ scores }: ComponentBreakdownProps) {
  return (
    <div className="space-y-3">
      {Object.entries(scores).map(([key, value]) => {
        const meta = WEIGHTS[key] || { weight: '—', color: '#64748B' };
        return (
          <div key={key} className="space-y-1">
            <div className="flex items-center justify-between text-xs">
              <span className="text-[var(--text-secondary)] capitalize">{key.replace(/_/g, ' ')}</span>
              <span className="text-[var(--text-muted)]">{meta.weight} — {value.toFixed(0)}%</span>
            </div>
            <div className="h-2 rounded-full bg-[var(--bg-card)] overflow-hidden">
              <div
                className="h-full rounded-full transition-all"
                style={{ width: `${Math.min(value, 100)}%`, backgroundColor: meta.color }}
              />
            </div>
          </div>
        );
      })}
    </div>
  );
}
