import type { ConfidenceBreakdown as ConfidenceBreakdownType } from '../../api/types.ts';

interface ConfidenceBreakdownProps {
  breakdown: ConfidenceBreakdownType;
  confidence: number;
}

const SOURCES = [
  { key: 'lineage' as const, label: 'Lineage', color: '#3B82F6', value: 0.1 },
  { key: 'glossary' as const, label: 'Glossary', color: '#F59E0B', value: 0.1 },
  { key: 'dbt_docs' as const, label: 'dbt', color: '#FF694B', value: 0.1 },
  { key: 'usage' as const, label: 'Usage', color: '#38BDF8', value: 0.1 },
  { key: 'quality' as const, label: 'Quality', color: '#22C55E', value: 0.1 },
];

export default function ConfidenceBreakdown({ breakdown, confidence }: ConfidenceBreakdownProps) {
  const base = breakdown.base;
  const total = confidence;

  return (
    <div className="space-y-2">
      {/* Stacked bar */}
      <div className="h-4 rounded-full overflow-hidden bg-[var(--bg-card)] flex">
        {/* Base segment */}
        <div
          className="h-full"
          style={{ width: `${base * 100}%`, backgroundColor: '#64748B' }}
          title={`Base: ${base}`}
        />
        {/* Source segments */}
        {SOURCES.map((src) => {
          const active = breakdown[src.key];
          if (!active) return null;
          return (
            <div
              key={src.key}
              className="h-full"
              style={{ width: `${src.value * 100}%`, backgroundColor: src.color }}
              title={`${src.label}: +${src.value}`}
            />
          );
        })}
      </div>

      {/* Labels */}
      <div className="flex items-center gap-3 flex-wrap text-xs">
        <span className="flex items-center gap-1">
          <span className="w-2 h-2 rounded-full" style={{ backgroundColor: '#64748B' }} />
          <span className="text-[var(--text-muted)]">Base {base}</span>
        </span>
        {SOURCES.map((src) => (
          <span key={src.key} className="flex items-center gap-1">
            <span className="w-2 h-2 rounded-full" style={{ backgroundColor: src.color, opacity: breakdown[src.key] ? 1 : 0.3 }} />
            <span className={breakdown[src.key] ? 'text-[var(--text-secondary)]' : 'text-[var(--text-muted)] line-through'}>
              {src.label} {breakdown[src.key] ? `+${src.value}` : ''}
            </span>
          </span>
        ))}
        <span className="ml-auto font-medium text-[var(--text-primary)]">{(total * 100).toFixed(0)}%</span>
      </div>
    </div>
  );
}
