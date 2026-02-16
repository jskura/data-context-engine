import { TrendingUp, TrendingDown, Minus } from 'lucide-react';

interface KPICardProps {
  label: string;
  value: string;
  delta: number | null;
  deltaLabel?: string;
  invertDelta?: boolean;
}

export default function KPICard({ label, value, delta, deltaLabel = 'vs prev', invertDelta = false }: KPICardProps) {
  const isPositive = delta !== null && delta !== 0
    ? invertDelta ? delta < 0 : delta > 0
    : null;

  return (
    <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-6">
      <div className="text-xs text-[var(--text-muted)] uppercase tracking-wide mb-1">{label}</div>
      <div className="text-3xl font-bold text-[var(--text-primary)] font-mono">{value}</div>
      {delta !== null && (
        <div className={`flex items-center gap-1 mt-2 text-xs font-medium ${
          delta === 0
            ? 'text-slate-400'
            : isPositive
              ? 'text-emerald-500'
              : 'text-red-500'
        }`}>
          {delta === 0 ? (
            <Minus size={14} />
          ) : isPositive ? (
            <TrendingUp size={14} />
          ) : (
            <TrendingDown size={14} />
          )}
          <span>
            {delta > 0 ? '+' : ''}{invertDelta && delta !== 0
              ? `${Math.abs(delta).toFixed(delta > 100 ? 0 : 2)}${label.includes('%') || label.includes('Rate') ? 'pp' : ''}`
              : `${delta.toFixed(delta > 100 ? 0 : 2)}${label.includes('%') || label.includes('Rate') ? 'pp' : ''}`
            }
          </span>
          <span className="text-[var(--text-muted)]">{deltaLabel}</span>
        </div>
      )}
    </div>
  );
}
