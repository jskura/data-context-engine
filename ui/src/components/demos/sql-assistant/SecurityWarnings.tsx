import { ShieldAlert, Wrench } from 'lucide-react';
import type { SecurityWarning } from '../../../api/types.ts';

const SEVERITY_STYLES: Record<string, string> = {
  high: 'border-red-500/30 bg-red-500/5',
  medium: 'border-amber-500/30 bg-amber-500/5',
  low: 'border-yellow-500/30 bg-yellow-500/5',
};

const SEVERITY_BADGE: Record<string, string> = {
  high: 'bg-red-500/10 text-red-400',
  medium: 'bg-amber-500/10 text-amber-400',
  low: 'bg-yellow-500/10 text-yellow-400',
};

interface SecurityWarningsProps {
  warnings: SecurityWarning[];
  onApplyFix?: (warning: SecurityWarning) => void;
}

export default function SecurityWarnings({ warnings, onApplyFix }: SecurityWarningsProps) {
  if (warnings.length === 0) {
    return <p className="text-sm text-green-400 py-4">No security issues detected.</p>;
  }

  return (
    <div className="space-y-2">
      {warnings.map((w, i) => (
        <div key={i} className={`rounded-lg border p-3 ${SEVERITY_STYLES[w.severity] ?? ''}`}>
          <div className="flex items-center justify-between mb-1.5">
            <div className="flex items-center gap-2">
              <ShieldAlert size={14} className={w.severity === 'high' ? 'text-red-400' : 'text-amber-400'} />
              <span className="font-mono text-sm text-[var(--text-primary)]">
                {w.table}.{w.column}
              </span>
              <span className={`px-1.5 py-0.5 rounded text-[10px] font-medium uppercase ${SEVERITY_BADGE[w.severity] ?? ''}`}>
                {w.severity}
              </span>
              <span className="px-1.5 py-0.5 rounded bg-[var(--bg-card)] text-[10px] text-[var(--text-muted)]">
                {w.tag}
              </span>
            </div>
          </div>
          <p className="text-xs text-[var(--text-secondary)] mb-1">{w.description}</p>
          <p className="text-xs text-[var(--text-muted)]">Remediation: {w.remediation}</p>
          {w.auto_fix_sql && onApplyFix && (
            <div className="mt-2 flex items-center gap-2">
              <pre className="flex-1 text-xs font-mono text-[var(--text-muted)] bg-[var(--bg-card)] rounded p-1.5 overflow-auto">
                {w.auto_fix_sql}
              </pre>
              <button
                onClick={() => onApplyFix(w)}
                className="flex items-center gap-1 px-2 py-1 rounded text-xs bg-blue-500/10 text-blue-400 hover:bg-blue-500/20 transition-colors whitespace-nowrap"
              >
                <Wrench size={12} /> Apply
              </button>
            </div>
          )}
        </div>
      ))}
    </div>
  );
}
