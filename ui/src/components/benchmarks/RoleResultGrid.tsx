import { CheckCircle, XCircle, AlertTriangle, ExternalLink } from 'lucide-react';
import type { EvalResultItem, EvalType } from '../../api/types.ts';

const ROLES = ['SALES', 'MARKETING', 'FINANCE', 'ENGINEERING', 'DATA', 'EXECUTIVE'];

const STATUS_CELL_COLORS: Record<string, string> = {
  SUCCESS: 'border-emerald-500/30 bg-emerald-500/5',
  CLARIFICATION_NEEDED: 'border-amber-500/30 bg-amber-500/5',
  LOW_CONFIDENCE: 'border-amber-500/30 bg-amber-500/5',
  ERROR: 'border-red-500/30 bg-red-500/5',
  NOT_FOUND: 'border-red-500/30 bg-red-500/5',
};

const STATUS_ICONS: Record<string, { icon: typeof CheckCircle; color: string }> = {
  SUCCESS: { icon: CheckCircle, color: 'text-emerald-400' },
  CLARIFICATION_NEEDED: { icon: AlertTriangle, color: 'text-amber-400' },
  LOW_CONFIDENCE: { icon: AlertTriangle, color: 'text-amber-400' },
  ERROR: { icon: XCircle, color: 'text-red-400' },
  NOT_FOUND: { icon: XCircle, color: 'text-red-400' },
};

interface RoleResultGridProps {
  results: EvalResultItem[];
  evalType: EvalType;
  onDetailClick: (questionId: string) => void;
}

export default function RoleResultGrid({ results, evalType, onDetailClick }: RoleResultGridProps) {
  const resultByRole = new Map<string, EvalResultItem>();
  for (const r of results) {
    resultByRole.set(r.role.toUpperCase(), r);
  }

  const questionId = results[0]?.question_id;

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <span className="text-xs text-[var(--text-muted)]">Results by Role</span>
        {questionId && (
          <button
            onClick={() => onDetailClick(questionId)}
            className="flex items-center gap-1 text-xs text-blue-400 hover:text-blue-300 transition-colors"
          >
            <ExternalLink size={12} />
            Full Detail
          </button>
        )}
      </div>

      <div className="grid grid-cols-6 gap-2">
        {ROLES.map(role => {
          const result = resultByRole.get(role);

          if (!result) {
            return (
              <div
                key={role}
                className="rounded-lg border border-[var(--border)] bg-[var(--bg-surface)] p-3 text-center"
              >
                <div className="text-xs font-medium text-[var(--text-muted)] mb-1">{role}</div>
                <div className="text-xs text-[var(--text-muted)] italic">No data</div>
              </div>
            );
          }

          const cellColor = STATUS_CELL_COLORS[result.pipeline_status] ?? 'border-slate-500/30 bg-slate-500/5';
          const iconConfig = STATUS_ICONS[result.pipeline_status] ?? STATUS_ICONS.ERROR;
          const Icon = iconConfig.icon;

          return (
            <div
              key={role}
              className={`rounded-lg border ${cellColor} p-3 text-center`}
            >
              <div className="text-xs font-medium text-[var(--text-muted)] mb-2">{role}</div>
              <div className="flex justify-center mb-1">
                <Icon size={18} className={iconConfig.color} />
              </div>
              <div className="text-xs text-[var(--text-primary)] font-mono">
                {result.confidence !== null ? result.confidence.toFixed(2) : '--'}
              </div>
              <div className="text-[10px] text-[var(--text-muted)] mt-1">
                {result.total_time_ms}ms
              </div>

              {/* Eval-type-specific summary */}
              {evalType === 'nl2sql' && (
                <div className="mt-2 space-y-0.5">
                  {result.table_match !== null && (
                    <div className="text-[10px]">
                      <span className={result.table_match ? 'text-emerald-400' : 'text-red-400'}>
                        {result.table_match ? 'Table match' : 'No table match'}
                      </span>
                    </div>
                  )}
                  {result.validation_pass !== null && (
                    <div className="text-[10px]">
                      <span className={result.validation_pass ? 'text-emerald-400' : 'text-red-400'}>
                        {result.validation_pass ? 'Validated' : 'Validation fail'}
                      </span>
                    </div>
                  )}
                </div>
              )}

              {evalType === 'graph_traversal' && result.tables_selected.length > 0 && (
                <div className="mt-2 text-[10px] text-[var(--text-muted)]">
                  {result.tables_selected.length} entities
                </div>
              )}

              {evalType === 'context_assembly' && (
                <div className="mt-2 text-[10px] text-[var(--text-muted)]">
                  {result.tables_selected.length} tables
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
