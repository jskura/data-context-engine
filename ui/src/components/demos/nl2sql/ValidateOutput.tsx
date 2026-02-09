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
  const v = data.validation;
  const allPassed = v.syntax_valid && v.tables_exist && v.columns_exist && v.permissions_ok;

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2">
        <h3 className="text-sm font-semibold text-[var(--text-primary)]">Validation Results</h3>
        {allPassed ? (
          <span className="px-2 py-0.5 rounded-full bg-green-500/10 text-green-400 text-xs font-medium">VALID</span>
        ) : (
          <span className="px-2 py-0.5 rounded-full bg-red-500/10 text-red-400 text-xs font-medium">INVALID</span>
        )}
      </div>

      <div className="space-y-1">
        <CheckRow label="Syntax Check" passed={v.syntax_valid} />
        <CheckRow label="Tables Exist" passed={v.tables_exist} />
        <CheckRow label="Columns Exist" passed={v.columns_exist} />
        <CheckRow label="Permissions" passed={v.permissions_ok} />
      </div>

      {v.errors.length > 0 && (
        <div className="rounded-lg border border-red-500/30 bg-red-500/5 p-3">
          <h4 className="text-xs font-medium text-red-400 mb-1">Errors</h4>
          <ul className="text-xs text-red-300 space-y-0.5">
            {v.errors.map((e, i) => <li key={i}>{e}</li>)}
          </ul>
        </div>
      )}

      {/* Execution plan */}
      {data.execution_plan && (
        <div className="rounded-lg bg-[var(--bg-card)] border border-[var(--border)] p-4">
          <div className="flex items-center justify-between">
            <div>
              <div className="flex items-center gap-2 mb-1">
                <AlertTriangle size={14} className="text-[var(--text-muted)]" />
                <h4 className="text-xs font-medium text-[var(--text-muted)]">Cost Estimate</h4>
              </div>
              <div className={`text-lg font-bold font-mono ${
                data.execution_plan.estimated_cost_usd < 0.01 ? 'text-green-400' :
                data.execution_plan.estimated_cost_usd < 0.1 ? 'text-amber-400' : 'text-red-400'
              }`}>
                ${data.execution_plan.estimated_cost_usd.toFixed(4)}
              </div>
            </div>
            <div className="text-right">
              <div className="text-xs text-[var(--text-muted)]">Data processed</div>
              <div className="text-sm text-[var(--text-secondary)] font-mono">
                {(data.execution_plan.estimated_bytes_processed / 1024 / 1024).toFixed(1)} MB
              </div>
            </div>
          </div>
          {data.execution_plan.stages.length > 0 && (
            <div className="mt-3 text-xs text-[var(--text-muted)]">
              {data.execution_plan.stages.length} execution stages
            </div>
          )}
        </div>
      )}

      {/* Warnings & suggestions */}
      {data.warnings.length > 0 && (
        <div className="rounded-lg border border-amber-500/30 bg-amber-500/5 p-3">
          <h4 className="text-xs font-medium text-amber-400 mb-1">Warnings</h4>
          <ul className="text-xs text-amber-300 space-y-0.5">
            {data.warnings.map((w, i) => <li key={i}>{w}</li>)}
          </ul>
        </div>
      )}

      {data.suggestions.length > 0 && (
        <div className="rounded-lg border border-blue-500/30 bg-blue-500/5 p-3">
          <h4 className="text-xs font-medium text-blue-400 mb-1">Suggestions</h4>
          <ul className="text-xs text-blue-300 space-y-0.5">
            {data.suggestions.map((s, i) => <li key={i}>{s}</li>)}
          </ul>
        </div>
      )}

      <div className="text-xs text-[var(--text-muted)]">
        Processed in {data.processing_time_ms}ms
      </div>
    </div>
  );
}
