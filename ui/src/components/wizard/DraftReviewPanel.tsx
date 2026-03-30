import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Check, Pencil, RefreshCw, XCircle, Clock, ChevronDown, Sparkles, Network, Database, Columns3, Tag } from 'lucide-react';
import type { DraftVersion, DraftStatus, Entity } from '../../api/types.ts';

interface DraftReviewPanelProps {
  draft: DraftVersion | null;
  versionHistory: DraftVersion[];
  loading: boolean;
  onAccept: (versionId: string) => void;
  onEdit: (versionId: string, description: string, notes?: string) => void;
  onRegenerate: (entityId: string, instructions: string) => void;
  onReject: (versionId: string, reason?: string) => void;
  onSelectVersion: (version: DraftVersion) => void;
  onGenerateClick?: (entityId: string, tableName: string) => void;
  actionLoading: boolean;
  selectedEntityId?: string | null;
  selectedTableName?: string | null;
  selectedEntity?: Entity | null;
}

const STATUS_BADGE: Record<DraftStatus, { label: string; color: string }> = {
  pending: { label: 'Pending', color: 'bg-amber-500/10 text-amber-500' },
  accepted: { label: 'Accepted', color: 'bg-emerald-500/10 text-emerald-500' },
  edited: { label: 'Edited', color: 'bg-blue-500/10 text-blue-400' },
  rejected: { label: 'Rejected', color: 'bg-red-500/10 text-red-400' },
  published: { label: 'Published', color: 'bg-purple-500/10 text-purple-400' },
};

export default function DraftReviewPanel({
  draft,
  versionHistory,
  loading,
  onAccept,
  onEdit,
  onRegenerate,
  onReject,
  onSelectVersion,
  onGenerateClick,
  actionLoading,
  selectedEntityId,
  selectedTableName,
  selectedEntity,
}: DraftReviewPanelProps) {
  const navigate = useNavigate();
  const [editMode, setEditMode] = useState(false);
  const [editedText, setEditedText] = useState('');
  const [editNotes, setEditNotes] = useState('');
  const [regenInstructions, setRegenInstructions] = useState('');
  const [showRegenInput, setShowRegenInput] = useState(false);
  const [rejectReason, setRejectReason] = useState('');
  const [showRejectInput, setShowRejectInput] = useState(false);
  const [showVersionMenu, setShowVersionMenu] = useState(false);

  if (loading) {
    return (
      <div className="flex-1 rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-6">
        <div className="animate-pulse space-y-4">
          <div className="h-5 w-48 bg-[var(--bg-card)] rounded" />
          <div className="grid grid-cols-2 gap-4">
            <div className="h-40 bg-[var(--bg-card)] rounded" />
            <div className="h-40 bg-[var(--bg-card)] rounded" />
          </div>
        </div>
      </div>
    );
  }

  if (!draft) {
    // No draft — show existing entity metadata if available
    if (selectedEntityId && selectedEntity) {
      const props = selectedEntity.properties ?? {};
      const description = props.description as string | undefined;
      const columns = (props.columns ?? props.column_names) as string[] | undefined;
      const tags = props.tags as Record<string, string> | string[] | undefined;
      const rowCount = props.row_count as number | undefined;
      const sizeBytes = props.size_bytes as number | undefined;
      const partitionColumn = props.partition_column as string | undefined;
      const clusteringColumns = props.clustering_columns as string[] | undefined;

      return (
        <div className="flex-1 rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] flex flex-col overflow-hidden">
          {/* Header */}
          <div className="flex items-center justify-between px-4 py-3 border-b border-[var(--border)]">
            <div className="flex items-center gap-3 min-w-0">
              <Database size={16} className="text-[var(--text-muted)] flex-shrink-0" />
              <h3 className="text-sm font-semibold text-[var(--text-primary)] truncate">
                {selectedTableName}
              </h3>
              <span className="px-2 py-0.5 text-xs rounded-full bg-[var(--bg-card)] text-[var(--text-muted)]">
                {selectedEntity.entity_type}
              </span>
              <span className="text-xs text-[var(--text-muted)]">
                {selectedEntity.source_system}
              </span>
            </div>
            <div className="flex items-center gap-2 flex-shrink-0">
              {onGenerateClick && (
                <button
                  onClick={() => onGenerateClick(selectedEntityId, selectedTableName || '')}
                  className="inline-flex items-center gap-1.5 px-4 py-2 text-xs rounded-lg bg-blue-600 text-white hover:bg-blue-700 transition-colors"
                >
                  <Sparkles size={14} />
                  Generate Description
                </button>
              )}
            </div>
          </div>

          {/* Entity details */}
          <div className="flex-1 overflow-y-auto p-4 space-y-4">
            {/* Description */}
            <div>
              <h4 className="text-xs font-medium text-[var(--text-muted)] mb-1.5">Current Description</h4>
              {description ? (
                <p className="text-sm text-[var(--text-secondary)] whitespace-pre-wrap leading-relaxed">
                  {description}
                </p>
              ) : (
                <p className="text-sm text-[var(--text-muted)] italic">No description</p>
              )}
            </div>

            {/* Stats row */}
            {(rowCount != null || sizeBytes != null || partitionColumn) && (
              <div className="flex flex-wrap gap-4">
                {rowCount != null && (
                  <div className="text-xs">
                    <span className="text-[var(--text-muted)]">Rows: </span>
                    <span className="text-[var(--text-primary)] font-medium">{rowCount.toLocaleString()}</span>
                  </div>
                )}
                {sizeBytes != null && (
                  <div className="text-xs">
                    <span className="text-[var(--text-muted)]">Size: </span>
                    <span className="text-[var(--text-primary)] font-medium">
                      {sizeBytes > 1_073_741_824 ? `${(sizeBytes / 1_073_741_824).toFixed(1)} GB` : `${(sizeBytes / 1_048_576).toFixed(1)} MB`}
                    </span>
                  </div>
                )}
                {partitionColumn && (
                  <div className="text-xs">
                    <span className="text-[var(--text-muted)]">Partition: </span>
                    <span className="text-[var(--text-primary)] font-mono">{partitionColumn}</span>
                  </div>
                )}
                {clusteringColumns && clusteringColumns.length > 0 && (
                  <div className="text-xs">
                    <span className="text-[var(--text-muted)]">Clustering: </span>
                    <span className="text-[var(--text-primary)] font-mono">{clusteringColumns.join(', ')}</span>
                  </div>
                )}
              </div>
            )}

            {/* Columns */}
            {columns && columns.length > 0 && (
              <div>
                <h4 className="text-xs font-medium text-[var(--text-muted)] mb-1.5 flex items-center gap-1.5">
                  <Columns3 size={12} />
                  Columns ({columns.length})
                </h4>
                <div className="flex flex-wrap gap-1.5">
                  {columns.map(col => (
                    <span key={col} className="px-2 py-0.5 text-xs font-mono rounded bg-[var(--bg-card)] text-[var(--text-secondary)]">
                      {col}
                    </span>
                  ))}
                </div>
              </div>
            )}

            {/* Tags */}
            {tags && (Array.isArray(tags) ? tags.length > 0 : Object.keys(tags).length > 0) && (
              <div>
                <h4 className="text-xs font-medium text-[var(--text-muted)] mb-1.5 flex items-center gap-1.5">
                  <Tag size={12} />
                  Tags
                </h4>
                <div className="flex flex-wrap gap-1.5">
                  {Array.isArray(tags)
                    ? tags.map(t => (
                        <span key={t} className="px-2 py-0.5 text-xs rounded bg-blue-500/10 text-blue-400">
                          {t}
                        </span>
                      ))
                    : Object.entries(tags).map(([k, v]) => (
                        <span key={k} className="px-2 py-0.5 text-xs rounded bg-blue-500/10 text-blue-400">
                          {k}: {v}
                        </span>
                      ))
                  }
                </div>
              </div>
            )}
          </div>
        </div>
      );
    }

    // No entity selected at all
    if (selectedEntityId) {
      return (
        <div className="flex-1 rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] flex items-center justify-center">
          <div className="text-center text-[var(--text-muted)] space-y-3">
            <p className="text-sm font-medium text-[var(--text-primary)]">{selectedTableName}</p>
            <p className="text-sm">No draft generated yet for this table</p>
            {onGenerateClick && (
              <button
                onClick={() => onGenerateClick(selectedEntityId, selectedTableName || '')}
                className="inline-flex items-center gap-1.5 px-4 py-2 text-sm rounded-lg bg-blue-600 text-white hover:bg-blue-700 transition-colors"
              >
                <Sparkles size={14} />
                Generate Description
              </button>
            )}
          </div>
        </div>
      );
    }

    return (
      <div className="flex-1 rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] flex items-center justify-center">
        <div className="text-center text-[var(--text-muted)]">
          <p className="text-sm">Select a table or column to review its draft</p>
        </div>
      </div>
    );
  }

  const badge = STATUS_BADGE[draft.status];
  const isPending = draft.status === 'pending';
  const canAct = isPending && !actionLoading;

  const handleStartEdit = () => {
    setEditedText(draft.draft_description);
    setEditNotes('');
    setEditMode(true);
    setShowRegenInput(false);
    setShowRejectInput(false);
  };

  const handleSaveEdit = () => {
    onEdit(draft.version_id, editedText, editNotes || undefined);
    setEditMode(false);
  };

  const handleRegenerate = () => {
    if (regenInstructions.trim()) {
      onRegenerate(draft.entity_id, regenInstructions.trim());
      setShowRegenInput(false);
      setRegenInstructions('');
    }
  };

  const handleReject = () => {
    onReject(draft.version_id, rejectReason || undefined);
    setShowRejectInput(false);
    setRejectReason('');
  };

  return (
    <div className="flex-1 rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] flex flex-col overflow-hidden">
      {/* Header */}
      <div className="flex items-center justify-between px-4 py-3 border-b border-[var(--border)]">
        <div className="flex items-center gap-3 min-w-0">
          <h3 className="text-sm font-semibold text-[var(--text-primary)] truncate">
            {draft.entity_name}
          </h3>
          <span className={`px-2 py-0.5 text-xs rounded-full ${badge.color}`}>
            {badge.label}
          </span>
          <span className="text-xs text-[var(--text-muted)]">
            v{draft.version_number}
          </span>
        </div>

        <div className="flex items-center gap-2 flex-shrink-0">
          {/* Confidence */}
          <span className="text-xs text-[var(--text-muted)]" title="Generation confidence">
            {(draft.confidence * 100).toFixed(0)}%
          </span>

          {/* Strategy */}
          <span className="text-xs px-1.5 py-0.5 rounded bg-[var(--bg-card)] text-[var(--text-muted)]">
            {draft.strategy}
          </span>

          {/* Model */}
          <span className="text-xs text-[var(--text-muted)]">
            {draft.model_used}
          </span>

          {/* Timestamp */}
          <span className="flex items-center gap-1 text-xs text-[var(--text-muted)]">
            <Clock size={12} />
            {new Date(draft.generated_at).toLocaleString()}
          </span>

          {/* View Context Graph */}
          <button
            onClick={() => navigate(`/lineage?entity_id=${encodeURIComponent(draft.entity_id)}&context_overlay=true`)}
            title="View context sources in graph"
            className="flex items-center gap-1 px-2 py-1 text-xs rounded-lg border border-[var(--border)] hover:bg-[var(--bg-card)] text-[var(--text-secondary)]"
          >
            <Network size={12} />
            Context Graph
          </button>

          {/* Version history dropdown */}
          {versionHistory.length > 1 && (
            <div className="relative">
              <button
                onClick={() => setShowVersionMenu(!showVersionMenu)}
                className="flex items-center gap-1 px-2 py-1 text-xs rounded-lg border border-[var(--border)] hover:bg-[var(--bg-card)] text-[var(--text-secondary)]"
              >
                History ({versionHistory.length})
                <ChevronDown size={12} />
              </button>
              {showVersionMenu && (
                <div className="absolute right-0 top-full mt-1 z-20 w-56 rounded-lg border border-[var(--border)] bg-[var(--bg-surface)] shadow-xl max-h-48 overflow-y-auto">
                  {versionHistory.map(v => (
                    <button
                      key={v.version_id}
                      onClick={() => { onSelectVersion(v); setShowVersionMenu(false); }}
                      className={`w-full flex items-center justify-between px-3 py-2 text-xs hover:bg-[var(--bg-card)] transition-colors ${
                        v.version_id === draft.version_id ? 'bg-blue-500/10 text-blue-400' : 'text-[var(--text-secondary)]'
                      }`}
                    >
                      <span>v{v.version_number}</span>
                      <span className={`px-1.5 py-0.5 rounded-full ${STATUS_BADGE[v.status].color}`}>
                        {STATUS_BADGE[v.status].label}
                      </span>
                      <span className="text-[var(--text-muted)]">
                        {new Date(v.generated_at).toLocaleDateString()}
                      </span>
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      {/* Side-by-side content */}
      <div className="flex-1 grid grid-cols-2 gap-0 overflow-hidden">
        {/* Left: Current description */}
        <div className="border-r border-[var(--border)] flex flex-col overflow-hidden">
          <div className="px-4 py-2 border-b border-[var(--border)] bg-[var(--bg-card)]">
            <span className="text-xs font-medium text-[var(--text-muted)]">Current Description</span>
          </div>
          <div className="flex-1 overflow-y-auto p-4">
            {draft.current_description ? (
              <p className="text-sm text-[var(--text-secondary)] whitespace-pre-wrap leading-relaxed">
                {draft.current_description}
              </p>
            ) : (
              <p className="text-sm text-[var(--text-muted)] italic">
                No existing description
              </p>
            )}
          </div>
        </div>

        {/* Right: Draft description */}
        <div className="flex flex-col overflow-hidden">
          <div className="px-4 py-2 border-b border-[var(--border)] bg-[var(--bg-card)]">
            <span className="text-xs font-medium text-[var(--text-muted)]">Draft Description</span>
          </div>
          <div className="flex-1 overflow-y-auto p-4">
            {editMode ? (
              <div className="space-y-3">
                <textarea
                  value={editedText}
                  onChange={e => setEditedText(e.target.value)}
                  className="w-full h-32 px-3 py-2 text-sm rounded-lg border border-blue-500/50 bg-[var(--bg-card)] text-[var(--text-primary)] resize-none focus:outline-none focus:ring-2 focus:ring-blue-500/50"
                />
                <input
                  type="text"
                  value={editNotes}
                  onChange={e => setEditNotes(e.target.value)}
                  placeholder="Reviewer notes (optional)"
                  className="w-full px-3 py-1.5 text-sm rounded-lg border border-[var(--border)] bg-[var(--bg-card)] text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:outline-none focus:ring-2 focus:ring-blue-500/50"
                />
                <div className="flex gap-2">
                  <button
                    onClick={handleSaveEdit}
                    disabled={actionLoading || !editedText.trim()}
                    className="px-3 py-1.5 text-xs rounded-lg bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50"
                  >
                    Save Edit
                  </button>
                  <button
                    onClick={() => setEditMode(false)}
                    className="px-3 py-1.5 text-xs rounded-lg border border-[var(--border)] text-[var(--text-secondary)] hover:bg-[var(--bg-card)]"
                  >
                    Cancel
                  </button>
                </div>
              </div>
            ) : (
              <p className="text-sm text-[var(--text-primary)] whitespace-pre-wrap leading-relaxed">
                {draft.draft_description}
              </p>
            )}
          </div>
        </div>
      </div>

      {/* Regenerate input */}
      {showRegenInput && (
        <div className="px-4 py-3 border-t border-[var(--border)] bg-[var(--bg-card)]">
          <div className="flex gap-2">
            <input
              type="text"
              value={regenInstructions}
              onChange={e => setRegenInstructions(e.target.value)}
              placeholder="What should be different? e.g., 'Focus on business context'"
              className="flex-1 px-3 py-1.5 text-sm rounded-lg border border-[var(--border)] bg-[var(--bg-surface)] text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:outline-none focus:ring-2 focus:ring-blue-500/50"
              onKeyDown={e => { if (e.key === 'Enter') handleRegenerate(); }}
            />
            <button
              onClick={handleRegenerate}
              disabled={!regenInstructions.trim() || actionLoading}
              className="px-3 py-1.5 text-xs rounded-lg bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50"
            >
              Regenerate
            </button>
            <button
              onClick={() => { setShowRegenInput(false); setRegenInstructions(''); }}
              className="px-3 py-1.5 text-xs rounded-lg border border-[var(--border)] text-[var(--text-secondary)] hover:bg-[var(--bg-card)]"
            >
              Cancel
            </button>
          </div>
        </div>
      )}

      {/* Reject input */}
      {showRejectInput && (
        <div className="px-4 py-3 border-t border-[var(--border)] bg-[var(--bg-card)]">
          <div className="flex gap-2">
            <input
              type="text"
              value={rejectReason}
              onChange={e => setRejectReason(e.target.value)}
              placeholder="Reason for rejection (optional)"
              className="flex-1 px-3 py-1.5 text-sm rounded-lg border border-[var(--border)] bg-[var(--bg-surface)] text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:outline-none focus:ring-2 focus:ring-blue-500/50"
              onKeyDown={e => { if (e.key === 'Enter') handleReject(); }}
            />
            <button
              onClick={handleReject}
              disabled={actionLoading}
              className="px-3 py-1.5 text-xs rounded-lg bg-red-600 text-white hover:bg-red-700 disabled:opacity-50"
            >
              Confirm Reject
            </button>
            <button
              onClick={() => { setShowRejectInput(false); setRejectReason(''); }}
              className="px-3 py-1.5 text-xs rounded-lg border border-[var(--border)] text-[var(--text-secondary)] hover:bg-[var(--bg-card)]"
            >
              Cancel
            </button>
          </div>
        </div>
      )}

      {/* Action buttons */}
      {!editMode && (
        <div className="flex items-center gap-2 px-4 py-3 border-t border-[var(--border)]">
          <button
            onClick={() => onAccept(draft.version_id)}
            disabled={!canAct}
            title="Accept as-is"
            className="flex items-center gap-1.5 px-3 py-1.5 text-xs rounded-lg bg-emerald-600 text-white hover:bg-emerald-700 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
          >
            <Check size={14} />
            Accept
          </button>
          <button
            onClick={handleStartEdit}
            disabled={!canAct}
            title="Edit then accept"
            className="flex items-center gap-1.5 px-3 py-1.5 text-xs rounded-lg border border-[var(--border)] text-[var(--text-secondary)] hover:bg-[var(--bg-card)] transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
          >
            <Pencil size={14} />
            Edit
          </button>
          <button
            onClick={() => { setShowRegenInput(true); setShowRejectInput(false); }}
            disabled={!canAct}
            title="Regenerate with feedback"
            className="flex items-center gap-1.5 px-3 py-1.5 text-xs rounded-lg border border-[var(--border)] text-[var(--text-secondary)] hover:bg-[var(--bg-card)] transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
          >
            <RefreshCw size={14} />
            Regenerate
          </button>
          <button
            onClick={() => { setShowRejectInput(true); setShowRegenInput(false); }}
            disabled={!canAct}
            title="Reject draft"
            className="flex items-center gap-1.5 px-3 py-1.5 text-xs rounded-lg border border-[var(--border)] text-red-400 hover:bg-red-500/10 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
          >
            <XCircle size={14} />
            Reject
          </button>
        </div>
      )}
    </div>
  );
}
