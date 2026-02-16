import { useState } from 'react';
import { X, Upload, CheckCircle2, AlertCircle } from 'lucide-react';
import type { PublishTarget, PublishResult } from '../../api/types.ts';

interface PublishDialogProps {
  open: boolean;
  acceptedCount: number;
  acceptedEntityIds: string[];
  onClose: () => void;
  onPublish: (targets: PublishTarget, dryRun: boolean) => Promise<PublishResult>;
}

export default function PublishDialog({
  open,
  acceptedCount,
  acceptedEntityIds,
  onClose,
  onPublish,
}: PublishDialogProps) {
  const [target, setTarget] = useState<PublishTarget>('both');
  const [dryRun, setDryRun] = useState(false);
  const [publishing, setPublishing] = useState(false);
  const [result, setResult] = useState<PublishResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  if (!open) return null;

  const handlePublish = async () => {
    setPublishing(true);
    setError(null);
    setResult(null);
    try {
      const res = await onPublish(target, dryRun);
      setResult(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Publish failed');
    } finally {
      setPublishing(false);
    }
  };

  const handleClose = () => {
    setResult(null);
    setError(null);
    onClose();
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50">
      <div className="w-full max-w-md rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] shadow-xl">
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-[var(--border)]">
          <h3 className="text-lg font-semibold text-[var(--text-primary)]">Publish Descriptions</h3>
          <button
            onClick={handleClose}
            className="p-1 rounded-lg hover:bg-[var(--bg-card)] text-[var(--text-muted)]"
          >
            <X size={18} />
          </button>
        </div>

        {/* Body */}
        <div className="px-6 py-4 space-y-4">
          {/* Summary */}
          <div className="rounded-lg bg-[var(--bg-card)] p-3">
            <div className="text-sm text-[var(--text-secondary)]">
              <span className="font-bold text-[var(--text-primary)]">{acceptedCount}</span>{' '}
              accepted draft{acceptedCount === 1 ? '' : 's'} ready to publish
            </div>
          </div>

          {!result && (
            <>
              {/* Target selector */}
              <div>
                <label className="block text-sm font-medium text-[var(--text-secondary)] mb-1.5">
                  Publish Target
                </label>
                <div className="flex gap-2">
                  {(['bigquery', 'dataplex', 'both'] as PublishTarget[]).map(t => (
                    <button
                      key={t}
                      onClick={() => setTarget(t)}
                      className={`flex-1 px-3 py-2 text-sm rounded-lg border transition-colors ${
                        target === t
                          ? 'border-blue-500 bg-blue-500/10 text-blue-400'
                          : 'border-[var(--border)] text-[var(--text-secondary)] hover:bg-[var(--bg-card)]'
                      }`}
                    >
                      {t === 'bigquery' ? 'BigQuery' : t === 'dataplex' ? 'Dataplex' : 'Both'}
                    </button>
                  ))}
                </div>
              </div>

              {/* Dry run toggle */}
              <label className="flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={dryRun}
                  onChange={e => setDryRun(e.target.checked)}
                  className="rounded border-[var(--border)] accent-blue-500"
                />
                <span className="text-sm text-[var(--text-secondary)]">
                  Dry run (preview changes without writing)
                </span>
              </label>
            </>
          )}

          {/* Result */}
          {result && (
            <div className="space-y-3">
              <div className="flex items-center gap-2">
                {result.failed.length === 0 ? (
                  <CheckCircle2 size={20} className="text-emerald-500" />
                ) : (
                  <AlertCircle size={20} className="text-amber-500" />
                )}
                <span className="text-sm font-medium text-[var(--text-primary)]">
                  {result.dry_run ? 'Dry Run Complete' : 'Publish Complete'}
                </span>
              </div>

              <div className="text-sm text-[var(--text-secondary)] space-y-1">
                <p>Published: {result.published.length} entities</p>
                {result.failed.length > 0 && (
                  <p className="text-red-400">Failed: {result.failed.length} entities</p>
                )}
                <p className="text-xs text-[var(--text-muted)]">
                  Targets: {result.targets_used.join(', ')}
                </p>
              </div>

              {result.failed.length > 0 && (
                <div className="rounded-lg border border-red-500/30 bg-red-500/5 p-3 max-h-32 overflow-y-auto">
                  <div className="text-xs text-red-400 space-y-1">
                    {result.failed.map((f, i) => (
                      <div key={i}>
                        <span className="font-mono">{f.entity_id}</span>: {f.error}
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          {/* Error */}
          {error && (
            <div className="rounded-lg border border-red-500/30 bg-red-500/5 p-3">
              <div className="text-sm text-red-400">{error}</div>
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="flex justify-end gap-2 px-6 py-4 border-t border-[var(--border)]">
          <button
            onClick={handleClose}
            className="px-4 py-2 text-sm rounded-lg border border-[var(--border)] text-[var(--text-secondary)] hover:bg-[var(--bg-card)] transition-colors"
          >
            {result ? 'Close' : 'Cancel'}
          </button>
          {!result && (
            <button
              onClick={handlePublish}
              disabled={publishing || acceptedCount === 0}
              className="flex items-center gap-2 px-4 py-2 text-sm rounded-lg bg-blue-600 text-white hover:bg-blue-700 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
            >
              <Upload size={16} />
              {publishing ? 'Publishing...' : dryRun ? 'Preview' : 'Publish'}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
