import { useState, useCallback, Fragment } from 'react';
import { ChevronDown, ChevronRight, ChevronLeft, ArrowUpDown } from 'lucide-react';
import { getEvalRunDetail } from '../../api/eval.ts';
import type { EvalRunSummary, EvalRunDetail } from '../../api/types.ts';

interface RunsTableProps {
  runs: EvalRunSummary[];
  total: number;
  page: number;
  pageSize: number;
  onPageChange: (page: number) => void;
  sortColumn: string;
  sortDirection: 'asc' | 'desc';
  onSort: (column: string) => void;
}

function DeltaBadge({ value, invert = false }: { value: number | undefined; invert?: boolean }) {
  if (value === undefined || value === 0) return null;
  const isGood = invert ? value < 0 : value > 0;
  return (
    <span className={`ml-1 inline-flex items-center text-[10px] font-medium px-1 rounded ${
      isGood ? 'bg-emerald-500/15 text-emerald-500' : 'bg-red-500/15 text-red-500'
    }`}>
      {value > 0 ? '+' : ''}{(value * 100).toFixed(1)}
    </span>
  );
}

function formatTimestamp(ts: string): string {
  const d = new Date(ts);
  const now = new Date();
  const diffMs = now.getTime() - d.getTime();
  const diffHrs = Math.floor(diffMs / (1000 * 60 * 60));
  if (diffHrs < 1) return `${Math.floor(diffMs / (1000 * 60))}m ago`;
  if (diffHrs < 24) return `${diffHrs}h ago`;
  if (diffHrs < 48) return 'Yesterday';
  return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
}

const COLUMNS = [
  { key: 'timestamp', label: 'Time', sortable: true },
  { key: 'git_commit', label: 'Commit', sortable: true },
  { key: 'eval_type', label: 'Type', sortable: true },
  { key: 'total_runs', label: 'Runs', sortable: true },
  { key: 'success_rate', label: 'Success', sortable: true },
  { key: 'avg_confidence', label: 'Confidence', sortable: true },
  { key: 'avg_latency_ms', label: 'Latency', sortable: true },
];

const EVAL_TYPE_COLORS: Record<string, string> = {
  nl2sql: '#3B82F6',
  graph_traversal: '#10B981',
  context_assembly: '#8B5CF6',
};

export default function RunsTable({
  runs, total, page, pageSize, onPageChange, sortColumn, sortDirection, onSort,
}: RunsTableProps) {
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<EvalRunDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);

  const toggleExpand = useCallback(async (runId: string) => {
    if (expandedId === runId) {
      setExpandedId(null);
      setDetail(null);
      return;
    }
    setExpandedId(runId);
    setDetailLoading(true);
    try {
      const d = await getEvalRunDetail(runId);
      setDetail(d);
    } catch {
      setDetail(null);
    } finally {
      setDetailLoading(false);
    }
  }, [expandedId]);

  const totalPages = Math.ceil(total / pageSize);

  return (
    <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] overflow-hidden">
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-[var(--border)] bg-[var(--bg-card)]">
              <th className="w-8 px-2 py-3" />
              {COLUMNS.map(col => (
                <th
                  key={col.key}
                  className={`text-left px-3 py-3 text-[var(--text-muted)] font-medium ${
                    col.sortable ? 'cursor-pointer hover:text-[var(--text-primary)] select-none' : ''
                  }`}
                  onClick={() => col.sortable && onSort(col.key)}
                >
                  <div className="flex items-center gap-1">
                    {col.label}
                    {col.sortable && sortColumn === col.key && (
                      <ArrowUpDown size={12} className={sortDirection === 'desc' ? 'rotate-180' : ''} />
                    )}
                  </div>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {runs.map(run => (
              <Fragment key={run.run_id}>
                <tr
                  className="border-b border-[var(--border)] hover:bg-[var(--bg-card)] cursor-pointer transition-colors"
                  onClick={() => toggleExpand(run.run_id)}
                >
                  <td className="px-2 py-3 text-[var(--text-muted)]">
                    {expandedId === run.run_id ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
                  </td>
                  <td className="px-3 py-3 text-[var(--text-primary)]">
                    {formatTimestamp(run.timestamp)}
                  </td>
                  <td className="px-3 py-3 font-mono text-xs text-[var(--text-secondary)]">
                    {run.git_commit.slice(0, 7)}
                  </td>
                  <td className="px-3 py-3">
                    <span
                      className="inline-flex px-2 py-0.5 rounded-full text-xs font-medium text-white"
                      style={{ backgroundColor: EVAL_TYPE_COLORS[run.eval_type] || '#64748B' }}
                    >
                      {run.eval_type.replace(/_/g, ' ')}
                    </span>
                  </td>
                  <td className="px-3 py-3 font-mono text-[var(--text-secondary)]">
                    {run.total_runs}
                  </td>
                  <td className="px-3 py-3 font-mono text-[var(--text-primary)]">
                    {(run.success_rate * 100).toFixed(1)}%
                    <DeltaBadge value={run.deltas?.success_rate} />
                  </td>
                  <td className="px-3 py-3 font-mono text-[var(--text-secondary)]">
                    {run.avg_confidence.toFixed(2)}
                    <DeltaBadge value={run.deltas?.avg_confidence} />
                  </td>
                  <td className="px-3 py-3 font-mono text-[var(--text-secondary)]">
                    {run.avg_latency_ms.toFixed(0)}ms
                    <DeltaBadge value={run.deltas?.avg_latency_ms} invert />
                  </td>
                </tr>

                {expandedId === run.run_id && (
                  <tr className="border-b border-[var(--border)]">
                    <td colSpan={8} className="p-4 bg-[var(--bg-card)]">
                      {detailLoading ? (
                        <div className="animate-pulse space-y-3">
                          <div className="h-4 bg-[var(--bg-surface)] rounded w-1/3" />
                          <div className="h-20 bg-[var(--bg-surface)] rounded" />
                        </div>
                      ) : detail ? (
                        <div className="space-y-4">
                          {/* Summary */}
                          <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-xs">
                            <div>
                              <div className="text-[var(--text-muted)]">Questions</div>
                              <div className="font-mono text-[var(--text-primary)]">{detail.questions}</div>
                            </div>
                            <div>
                              <div className="text-[var(--text-muted)]">Roles</div>
                              <div className="font-mono text-[var(--text-primary)]">{detail.roles}</div>
                            </div>
                            <div>
                              <div className="text-[var(--text-muted)]">Validation Pass</div>
                              <div className="font-mono text-[var(--text-primary)]">{(detail.validation_pass_rate * 100).toFixed(1)}%</div>
                            </div>
                            <div>
                              <div className="text-[var(--text-muted)]">Table Match</div>
                              <div className="font-mono text-[var(--text-primary)]">{(detail.table_match_rate * 100).toFixed(1)}%</div>
                            </div>
                          </div>

                          {/* By Category */}
                          {Object.keys(detail.by_category).length > 0 && (
                            <div>
                              <h4 className="text-xs font-medium text-[var(--text-muted)] mb-2">By Category</h4>
                              <div className="overflow-x-auto">
                                <table className="w-full text-xs">
                                  <thead>
                                    <tr className="border-b border-[var(--border)]">
                                      <th className="text-left px-2 py-1 text-[var(--text-muted)]">Category</th>
                                      <th className="text-right px-2 py-1 text-[var(--text-muted)]">Total</th>
                                      <th className="text-right px-2 py-1 text-[var(--text-muted)]">Success</th>
                                      <th className="text-right px-2 py-1 text-[var(--text-muted)]">Clarify</th>
                                      <th className="text-right px-2 py-1 text-[var(--text-muted)]">Error</th>
                                      <th className="text-right px-2 py-1 text-[var(--text-muted)]">Confidence</th>
                                    </tr>
                                  </thead>
                                  <tbody>
                                    {Object.entries(detail.by_category).map(([cat, stats]) => (
                                      <tr key={cat} className="border-b border-[var(--border)]">
                                        <td className="px-2 py-1 text-[var(--text-primary)] capitalize">{cat.replace(/_/g, ' ')}</td>
                                        <td className="px-2 py-1 text-right font-mono text-[var(--text-secondary)]">{stats.total}</td>
                                        <td className="px-2 py-1 text-right font-mono text-emerald-500">{(stats.success_rate * 100).toFixed(0)}%</td>
                                        <td className="px-2 py-1 text-right font-mono text-amber-500">{(stats.clarification_rate * 100).toFixed(0)}%</td>
                                        <td className="px-2 py-1 text-right font-mono text-red-500">{(stats.error_rate * 100).toFixed(0)}%</td>
                                        <td className="px-2 py-1 text-right font-mono text-[var(--text-secondary)]">{stats.avg_confidence.toFixed(2)}</td>
                                      </tr>
                                    ))}
                                  </tbody>
                                </table>
                              </div>
                            </div>
                          )}

                          {/* By Role */}
                          {Object.keys(detail.by_role).length > 0 && (
                            <div>
                              <h4 className="text-xs font-medium text-[var(--text-muted)] mb-2">By Role</h4>
                              <div className="flex flex-wrap gap-2">
                                {Object.entries(detail.by_role).map(([role, stats]) => (
                                  <div key={role} className="rounded-lg border border-[var(--border)] px-3 py-2 text-xs">
                                    <div className="font-medium text-[var(--text-primary)] capitalize">{role.toLowerCase()}</div>
                                    <div className="font-mono text-[var(--text-secondary)]">
                                      {(stats.success_rate * 100).toFixed(0)}% success / {stats.avg_confidence.toFixed(2)} conf
                                    </div>
                                  </div>
                                ))}
                              </div>
                            </div>
                          )}
                        </div>
                      ) : (
                        <div className="text-sm text-red-400">Failed to load run detail</div>
                      )}
                    </td>
                  </tr>
                )}
              </Fragment>
            ))}
          </tbody>
        </table>
      </div>

      {/* Pagination */}
      <div className="flex items-center justify-between px-4 py-3 border-t border-[var(--border)]">
        <div className="text-xs text-[var(--text-muted)]">
          Showing {page * pageSize + 1}-{Math.min((page + 1) * pageSize, total)} of {total} runs
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => onPageChange(page - 1)}
            disabled={page === 0}
            className="p-1 rounded hover:bg-[var(--bg-card)] disabled:opacity-30 disabled:cursor-not-allowed text-[var(--text-secondary)]"
          >
            <ChevronLeft size={16} />
          </button>
          <span className="text-xs text-[var(--text-secondary)]">
            {page + 1} / {totalPages}
          </span>
          <button
            onClick={() => onPageChange(page + 1)}
            disabled={page >= totalPages - 1}
            className="p-1 rounded hover:bg-[var(--bg-card)] disabled:opacity-30 disabled:cursor-not-allowed text-[var(--text-secondary)]"
          >
            <ChevronRight size={16} />
          </button>
        </div>
      </div>
    </div>
  );
}
