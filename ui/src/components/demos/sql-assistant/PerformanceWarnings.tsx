import { Gauge } from 'lucide-react';
import type { PerformanceWarning } from '../../../api/types.ts';

const SEVERITY_STYLES: Record<string, string> = {
  high: 'border-red-500/30 bg-red-500/5',
  medium: 'border-amber-500/30 bg-amber-500/5',
  low: 'border-yellow-500/30 bg-yellow-500/5',
};

interface PerformanceWarningsProps {
  warnings: PerformanceWarning[];
}

export default function PerformanceWarnings({ warnings }: PerformanceWarningsProps) {
  if (warnings.length === 0) {
    return <p className="text-sm text-green-400 py-4">No performance issues detected.</p>;
  }

  return (
    <div className="space-y-2">
      {warnings.map((w, i) => (
        <div key={i} className={`rounded-lg border p-3 ${SEVERITY_STYLES[w.severity] ?? ''}`}>
          <div className="flex items-center gap-2 mb-1.5">
            <Gauge size={14} className={w.severity === 'high' ? 'text-red-400' : 'text-amber-400'} />
            <span className="text-sm font-medium text-[var(--text-primary)]">{w.type}</span>
            <span className="text-xs text-[var(--text-muted)] uppercase">{w.severity}</span>
            {w.estimated_cost != null && (
              <span className="ml-auto text-xs font-mono text-[var(--text-muted)]">
                ~${w.estimated_cost.toFixed(4)}
              </span>
            )}
          </div>
          <p className="text-xs text-[var(--text-secondary)] mb-1">{w.description}</p>
          <p className="text-xs text-[var(--text-muted)]">{w.suggestion}</p>
        </div>
      ))}
    </div>
  );
}
