import { useState, useMemo } from 'react';
import { Shield, Check } from 'lucide-react';
import { applySecurityFix, previewRewrite } from '../../../../lib/queryRewriter.ts';
import type { SecurityWarning } from '../../../../api/types.ts';

interface SecurityCardProps {
  warning: SecurityWarning;
  currentSql: string;
  onApply: (warning: SecurityWarning) => void;
}

const SEVERITY_COLORS: Record<string, string> = {
  high: 'bg-red-500/10 text-red-400',
  medium: 'bg-amber-500/10 text-amber-400',
  low: 'bg-yellow-500/10 text-yellow-400',
};

export default function SecurityCard({ warning, currentSql, onApply }: SecurityCardProps) {
  const [expanded, setExpanded] = useState(false);
  const [applied, setApplied] = useState(false);

  const preview = useMemo(() => {
    if (!expanded) return null;
    const rewrite = applySecurityFix(currentSql, warning);
    return previewRewrite(currentSql, rewrite);
  }, [expanded, currentSql, warning]);

  const handleApply = () => {
    if (applied || !warning.auto_fix_sql) return;
    onApply(warning);
    setApplied(true);
    setTimeout(() => setApplied(false), 5000);
  };

  return (
    <div
      className={`rounded-lg border border-[var(--border)] bg-[var(--bg-card)] p-2.5 cursor-pointer transition-all duration-150 hover:border-red-500/30 ${
        applied ? 'opacity-50' : ''
      }`}
      onClick={() => setExpanded(!expanded)}
      onDoubleClick={(e) => { e.stopPropagation(); handleApply(); }}
    >
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <span className="font-mono text-sm font-medium text-[var(--text-primary)]">
            {warning.table}.{warning.column}
          </span>
          <span className={`px-1.5 py-0.5 rounded text-[10px] ${SEVERITY_COLORS[warning.severity] ?? ''}`}>
            {warning.severity}
          </span>
          <span className="px-1.5 py-0.5 rounded bg-red-500/10 text-red-400 text-[10px]">
            {warning.tag}
          </span>
        </div>
        {warning.auto_fix_sql && (
          <button
            onClick={(e) => { e.stopPropagation(); handleApply(); }}
            className="flex items-center gap-1 px-2 py-0.5 rounded text-xs bg-red-500/10 text-red-400 hover:bg-red-500/20"
          >
            {applied ? <Check size={12} /> : <Shield size={12} />}
            {applied ? 'Fixed' : 'Fix'}
          </button>
        )}
      </div>

      {expanded && (
        <div className="mt-2 pt-2 border-t border-[var(--border)] space-y-1.5">
          <p className="text-xs text-[var(--text-muted)]">{warning.description}</p>
          <p className="text-xs text-[var(--text-secondary)]">
            Remediation: {warning.remediation}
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
