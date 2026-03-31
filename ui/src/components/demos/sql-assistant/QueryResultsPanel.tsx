import { useState } from 'react';
import type { QueryExecutionResult } from '../../../hooks/useQueryExecution.ts';

interface QueryResultsPanelProps {
  result: QueryExecutionResult | null;
  executing: boolean;
}

function formatBytes(bytes: number): string {
  if (bytes === 0) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB', 'TB'];
  const i = Math.floor(Math.log(bytes) / Math.log(1024));
  return `${(bytes / Math.pow(1024, i)).toFixed(i > 0 ? 1 : 0)} ${units[i]}`;
}

function formatCost(usd: number): string {
  if (usd === 0) return '$0.00';
  if (usd < 0.01) return `$${usd.toFixed(6)}`;
  return `$${usd.toFixed(2)}`;
}

export default function QueryResultsPanel({ result, executing }: QueryResultsPanelProps) {
  const [collapsed, setCollapsed] = useState(false);

  if (!result && !executing) return null;

  // Loading state
  if (executing) {
    return (
      <div className="mt-3 rounded-lg border border-[var(--border)] bg-[var(--bg-surface)] overflow-hidden">
        <div className="px-4 py-3 flex items-center gap-2">
          <div className="w-3 h-3 border-2 border-blue-500 border-t-transparent rounded-full animate-spin" />
          <span className="text-xs text-[var(--text-muted)]">Executing query...</span>
        </div>
      </div>
    );
  }

  if (!result) return null;

  // Error state
  if (result.status === 'error') {
    return (
      <div className="mt-3 rounded-lg border border-red-500/30 bg-red-500/5 overflow-hidden">
        <div className="px-4 py-3">
          <div className="flex items-center gap-2 mb-1">
            <span className="text-red-400 text-xs font-medium">Error</span>
            {result.error_type && (
              <span className="text-[9px] px-1.5 py-0.5 rounded bg-red-500/10 text-red-400">
                {result.error_type}
              </span>
            )}
          </div>
          <p className="text-xs text-red-300 font-mono whitespace-pre-wrap">{result.error}</p>
        </div>
      </div>
    );
  }

  // Success state
  return (
    <div className="mt-3 rounded-lg border border-[var(--border)] bg-[var(--bg-surface)] overflow-hidden">
      {/* Header with stats */}
      <div className="px-4 py-2 flex items-center justify-between border-b border-[var(--border)] bg-[var(--bg-card)]">
        <div className="flex items-center gap-3 text-[10px] text-[var(--text-muted)]">
          <span className="text-[var(--text-primary)] font-medium text-xs">
            Results
          </span>
          <span>{result.total_rows} row{result.total_rows !== 1 ? 's' : ''}</span>
          {result.truncated && (
            <span className="text-amber-400">(truncated)</span>
          )}
          <span>{result.execution_time_ms}ms</span>
          <span>{formatBytes(result.bytes_processed)}</span>
          <span>{formatCost(result.estimated_cost_usd)}</span>
        </div>
        <button
          onClick={() => setCollapsed(!collapsed)}
          className="text-[var(--text-muted)] hover:text-[var(--text-primary)] text-xs px-1"
        >
          {collapsed ? 'Expand' : 'Collapse'}
        </button>
      </div>

      {/* Warnings */}
      {result.warnings.length > 0 && !collapsed && (
        <div className="px-4 py-1.5 border-b border-[var(--border)] bg-amber-500/5">
          {result.warnings.map((w, i) => (
            <p key={i} className="text-[10px] text-amber-400">{w}</p>
          ))}
        </div>
      )}

      {/* Data table */}
      {!collapsed && result.columns.length > 0 && (
        <div className="overflow-auto max-h-[300px]">
          <table className="w-full text-xs font-mono">
            <thead className="sticky top-0 bg-[var(--bg-card)] z-10">
              <tr>
                {result.columns.map((col, i) => (
                  <th
                    key={i}
                    className="px-3 py-2 text-left font-medium text-[var(--text-primary)] border-b border-[var(--border)] whitespace-nowrap"
                  >
                    <span>{col.name}</span>
                    <span className="ml-1.5 text-[9px] text-[var(--text-muted)] font-normal">
                      {col.type}
                    </span>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {result.rows.map((row, rowIdx) => (
                <tr
                  key={rowIdx}
                  className="border-b border-[var(--border)] hover:bg-[var(--bg-card)] transition-colors"
                >
                  {row.map((cell, colIdx) => (
                    <td
                      key={colIdx}
                      className="px-3 py-1.5 text-[var(--text-secondary)] whitespace-nowrap max-w-[300px] truncate"
                      title={cell != null ? String(cell) : 'NULL'}
                    >
                      {cell != null ? String(cell) : (
                        <span className="text-[var(--text-muted)] italic">NULL</span>
                      )}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Empty result set */}
      {!collapsed && result.columns.length === 0 && result.rows.length === 0 && (
        <div className="px-4 py-6 text-center text-xs text-[var(--text-muted)]">
          Query returned no results.
        </div>
      )}
    </div>
  );
}
