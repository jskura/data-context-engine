import { CheckCircle2, XCircle, AlertTriangle } from 'lucide-react';
import type { ValidateResponse } from '../../../api/types.ts';

interface ValidateOutputProps {
  data: ValidateResponse;
}

function CheckRow({ label, passed, detail }: { label: string; passed: boolean; detail?: string }) {
  return (
    <div className="flex items-center justify-between px-3 py-2 rounded bg-[var(--bg-surface)]">
      <div className="flex items-center gap-2">
        {passed ? (
          <CheckCircle2 size={14} className="text-green-400" />
        ) : (
          <XCircle size={14} className="text-red-400" />
        )}
        <span className="text-sm text-[var(--text-primary)]">{label}</span>
      </div>
      {detail && <span className="text-xs text-[var(--text-muted)]">{detail}</span>}
    </div>
  );
}

export default function ValidateOutput({ data }: ValidateOutputProps) {
  const costUsd = data.cost_estimate.estimated_cost_usd;
  const costColor = costUsd < 0.01 ? 'text-green-400' : costUsd < 0.1 ? 'text-amber-400' : 'text-red-400';

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2">
        <h3 className="text-sm font-semibold text-[var(--text-primary)]">Validation Results</h3>
        {data.valid ? (
          <span className="px-2 py-0.5 rounded-full bg-green-500/10 text-green-400 text-xs font-medium">VALID</span>
        ) : (
          <span className="px-2 py-0.5 rounded-full bg-red-500/10 text-red-400 text-xs font-medium">INVALID</span>
        )}
      </div>

      <div className="space-y-1">
        <CheckRow
          label="Syntax Check"
          passed={data.syntax_check.passed}
          detail={data.syntax_check.error}
        />
        <CheckRow
          label="Table Existence"
          passed={data.table_existence.passed}
          detail={data.table_existence.missing?.join(', ')}
        />
        <CheckRow
          label="Permissions"
          passed={data.permissions.passed}
          detail={data.permissions.denied?.join(', ')}
        />
      </div>

      {/* Cost estimate */}
      <div className="rounded-lg bg-[var(--bg-card)] border border-[var(--border)] p-4">
        <div className="flex items-center justify-between">
          <div>
            <h4 className="text-xs font-medium text-[var(--text-muted)]">Cost Estimate</h4>
            <div className={`text-lg font-bold font-mono ${costColor}`}>
              ${costUsd.toFixed(4)}
            </div>
          </div>
          <div className="text-right">
            <div className="text-xs text-[var(--text-muted)]">Data processed</div>
            <div className="text-sm text-[var(--text-secondary)] font-mono">
              {(data.cost_estimate.estimated_bytes / 1024 / 1024).toFixed(1)} MB
            </div>
          </div>
        </div>
      </div>

      {/* Execution plan */}
      <div className="rounded-lg bg-[var(--bg-card)] border border-[var(--border)] p-4">
        <div className="flex items-center gap-2 mb-2">
          <AlertTriangle size={14} className="text-[var(--text-muted)]" />
          <h4 className="text-xs font-medium text-[var(--text-muted)]">Execution Plan</h4>
        </div>
        <div className="flex items-center gap-3">
          <span className="text-sm text-[var(--text-primary)]">{data.execution_plan.stages} stages</span>
          <span className="text-xs text-[var(--text-muted)]">{data.execution_plan.description}</span>
        </div>
      </div>
    </div>
  );
}
