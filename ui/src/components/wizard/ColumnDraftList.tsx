import { Check, CheckCheck, XCircle } from 'lucide-react';
import type { DraftSummary, DraftStatus } from '../../api/types.ts';

interface ColumnDraftListProps {
  columns: DraftSummary[];
  selectedVersionId: string | null;
  onSelectColumn: (draft: DraftSummary) => void;
  onBulkAccept: () => void;
  onBulkReject: () => void;
  loading: boolean;
  actionLoading: boolean;
}

const STATUS_CONFIG: Record<DraftStatus, { label: string; color: string; dotColor: string }> = {
  pending: { label: 'Pending', color: 'bg-amber-500/10 text-amber-500', dotColor: 'bg-amber-500' },
  accepted: { label: 'Accepted', color: 'bg-emerald-500/10 text-emerald-500', dotColor: 'bg-emerald-500' },
  edited: { label: 'Edited', color: 'bg-blue-500/10 text-blue-400', dotColor: 'bg-blue-500' },
  rejected: { label: 'Rejected', color: 'bg-red-500/10 text-red-400', dotColor: 'bg-red-500' },
  published: { label: 'Published', color: 'bg-purple-500/10 text-purple-400', dotColor: 'bg-purple-500' },
};

export default function ColumnDraftList({
  columns,
  selectedVersionId,
  onSelectColumn,
  onBulkAccept,
  onBulkReject,
  loading,
  actionLoading,
}: ColumnDraftListProps) {
  if (loading) {
    return (
      <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)]">
        <div className="px-4 py-3 border-b border-[var(--border)]">
          <div className="h-4 w-32 bg-[var(--bg-card)] animate-pulse rounded" />
        </div>
        <div className="divide-y divide-[var(--border)]">
          {[1, 2, 3].map(i => (
            <div key={i} className="px-4 py-3 flex items-center gap-3 animate-pulse">
              <div className="h-2 w-2 bg-[var(--bg-card)] rounded-full" />
              <div className="h-4 w-24 bg-[var(--bg-card)] rounded" />
              <div className="flex-1" />
              <div className="h-4 w-16 bg-[var(--bg-card)] rounded" />
            </div>
          ))}
        </div>
      </div>
    );
  }

  if (columns.length === 0) {
    return (
      <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-6 text-center">
        <p className="text-sm text-[var(--text-muted)]">
          No column drafts available. Generate descriptions for a table first.
        </p>
      </div>
    );
  }

  const pendingCount = columns.filter(c => c.status === 'pending').length;

  return (
    <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] flex flex-col overflow-hidden">
      {/* Header */}
      <div className="flex items-center justify-between px-4 py-3 border-b border-[var(--border)]">
        <div className="flex items-center gap-2">
          <h4 className="text-sm font-semibold text-[var(--text-primary)]">Column Drafts</h4>
          <span className="text-xs text-[var(--text-muted)]">
            {columns.length} columns
          </span>
          {pendingCount > 0 && (
            <span className="text-xs px-1.5 py-0.5 rounded-full bg-amber-500/10 text-amber-500">
              {pendingCount} pending
            </span>
          )}
        </div>

        {/* Bulk actions */}
        {pendingCount > 0 && (
          <div className="flex items-center gap-2">
            <button
              onClick={onBulkAccept}
              disabled={actionLoading}
              className="flex items-center gap-1 px-2 py-1 text-xs rounded-lg bg-emerald-600/80 text-white hover:bg-emerald-600 transition-colors disabled:opacity-50"
            >
              <CheckCheck size={12} />
              Accept All ({pendingCount})
            </button>
            <button
              onClick={onBulkReject}
              disabled={actionLoading}
              className="flex items-center gap-1 px-2 py-1 text-xs rounded-lg border border-[var(--border)] text-red-400 hover:bg-red-500/10 transition-colors disabled:opacity-50"
            >
              <XCircle size={12} />
              Reject All
            </button>
          </div>
        )}
      </div>

      {/* Column list */}
      <div className="flex-1 overflow-y-auto max-h-48 divide-y divide-[var(--border)]">
        {columns.map(col => {
          const config = STATUS_CONFIG[col.status];
          const isSelected = selectedVersionId === col.version_id;

          return (
            <button
              key={col.version_id}
              onClick={() => onSelectColumn(col)}
              className={`flex items-center gap-3 w-full px-4 py-2.5 text-left transition-colors ${
                isSelected
                  ? 'bg-blue-500/10'
                  : 'hover:bg-[var(--bg-card)]'
              }`}
            >
              {/* Status dot */}
              <div className={`w-2 h-2 rounded-full flex-shrink-0 ${config.dotColor}`} />

              {/* Column name */}
              <span className="text-sm text-[var(--text-primary)] truncate flex-1 font-mono">
                {col.entity_name}
              </span>

              {/* Entity type badge */}
              <span className="text-xs text-[var(--text-muted)]">
                {col.entity_type}
              </span>

              {/* Status badge */}
              <span className={`px-1.5 py-0.5 text-xs rounded-full flex-shrink-0 ${config.color}`}>
                {config.label}
              </span>

              {/* Confidence */}
              <span className="text-xs text-[var(--text-muted)] font-mono w-10 text-right">
                {(col.confidence * 100).toFixed(0)}%
              </span>

              {/* Accepted indicator */}
              {(col.status === 'accepted' || col.status === 'edited') && (
                <Check size={14} className="text-emerald-500 flex-shrink-0" />
              )}
            </button>
          );
        })}
      </div>
    </div>
  );
}
