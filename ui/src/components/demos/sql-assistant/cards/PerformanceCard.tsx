import { useState } from 'react';
import { AlertTriangle } from 'lucide-react';
import type { PerformanceWarning } from '../../../../api/types.ts';

interface PerformanceCardProps {
  warning: PerformanceWarning;
  currentSql: string;
  onApply: (warning: PerformanceWarning) => void;
}

const SEVERITY_COLORS: Record<string, string> = {
  high: 'bg-red-500/10 text-red-400',
  medium: 'bg-amber-500/10 text-amber-400',
  low: 'bg-yellow-500/10 text-yellow-400',
};

export default function PerformanceCard({ warning, currentSql: _currentSql, onApply }: PerformanceCardProps) {
  const [expanded, setExpanded] = useState(false);

  return (
    <div
      className="rounded-lg border border-[var(--border)] bg-[var(--bg-card)] p-2.5 cursor-pointer transition-all duration-150 hover:border-amber-500/30"
      onClick={() => setExpanded(!expanded)}
      onDoubleClick={(e) => { e.stopPropagation(); onApply(warning); }}
    >
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <AlertTriangle size={12} className="text-amber-400" />
          <span className="text-sm font-medium text-[var(--text-primary)]">
            {warning.type}
          </span>
          <span className={`px-1.5 py-0.5 rounded text-[10px] ${SEVERITY_COLORS[warning.severity] ?? ''}`}>
            {warning.severity}
          </span>
        </div>
        {warning.estimated_cost != null && (
          <span className="text-[10px] text-[var(--text-muted)] font-mono">
            ~${warning.estimated_cost.toFixed(2)}
          </span>
        )}
      </div>

      {expanded && (
        <div className="mt-2 pt-2 border-t border-[var(--border)] space-y-1.5">
          <p className="text-xs text-[var(--text-muted)]">{warning.description}</p>
          <p className="text-xs text-[var(--text-secondary)]">
            Suggestion: {warning.suggestion}
          </p>
        </div>
      )}
    </div>
  );
}
