import { useState, useEffect } from 'react';
import { X } from 'lucide-react';
import { createCategory, slugify } from '../../api/ontology.ts';

interface CreateCategoryModalProps {
  open: boolean;
  glossaryId: string;
  parentCategoryId?: string;
  onClose: () => void;
  onCreated: (id: string) => void;
}

export default function CreateCategoryModal({ open, glossaryId, parentCategoryId, onClose, onCreated }: CreateCategoryModalProps) {
  const [displayName, setDisplayName] = useState('');
  const [id, setId] = useState('');
  const [description, setDescription] = useState('');
  const [idManual, setIdManual] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (open) {
      setDisplayName('');
      setId('');
      setDescription('');
      setIdManual(false);
      setSaving(false);
      setError(null);
    }
  }, [open]);

  useEffect(() => {
    if (!idManual) setId(slugify(displayName));
  }, [displayName, idManual]);

  const handleSubmit = async () => {
    if (!displayName.trim() || !id.trim()) return;
    setSaving(true);
    setError(null);
    try {
      await createCategory(glossaryId, {
        id,
        display_name: displayName,
        description: description || undefined,
        parent_category_id: parentCategoryId,
      });
      onCreated(id);
      onClose();
    } catch (err: unknown) {
      const msg = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail || 'Failed to create category';
      setError(msg);
    } finally {
      setSaving(false);
    }
  };

  useEffect(() => {
    if (!open) return;
    const handler = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 backdrop-blur-sm" onClick={onClose}>
      <div className="bg-[var(--bg-surface)] rounded-lg shadow-xl border border-[var(--border)] w-full max-w-md mx-4" onClick={e => e.stopPropagation()}>
        <div className="flex items-center justify-between px-4 py-3 border-b border-[var(--border)]">
          <h3 className="text-sm font-semibold text-[var(--text-primary)]">
            Create Category{parentCategoryId ? ' (Sub-category)' : ''}
          </h3>
          <button onClick={onClose} className="p-1 rounded hover:bg-[var(--bg-card)] text-[var(--text-muted)]"><X size={14} /></button>
        </div>

        <div className="p-4 space-y-3">
          <div>
            <label className="block text-xs font-medium text-[var(--text-muted)] mb-1">Display Name *</label>
            <input
              type="text" value={displayName} onChange={e => setDisplayName(e.target.value)} autoFocus
              className="w-full px-3 py-1.5 rounded border border-[var(--border)] bg-[var(--bg-card)] text-sm text-[var(--text-primary)] outline-none focus:ring-1 focus:ring-blue-500/40"
              placeholder="e.g. Revenue Metrics"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-[var(--text-muted)] mb-1">ID</label>
            <input
              type="text" value={id}
              onChange={e => { setId(e.target.value); setIdManual(true); }}
              className="w-full px-3 py-1.5 rounded border border-[var(--border)] bg-[var(--bg-card)] text-sm font-mono text-[var(--text-secondary)] outline-none focus:ring-1 focus:ring-blue-500/40"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-[var(--text-muted)] mb-1">Description</label>
            <textarea
              value={description} onChange={e => setDescription(e.target.value)} rows={2}
              className="w-full px-3 py-1.5 rounded border border-[var(--border)] bg-[var(--bg-card)] text-sm text-[var(--text-primary)] outline-none focus:ring-1 focus:ring-blue-500/40 resize-none"
            />
          </div>

          {error && <div className="text-xs text-red-400 bg-red-500/10 border border-red-500/20 rounded px-3 py-1.5">{error}</div>}
        </div>

        <div className="flex justify-end gap-2 px-4 py-3 border-t border-[var(--border)]">
          <button onClick={onClose} className="px-3 py-1.5 rounded text-sm text-[var(--text-secondary)] hover:bg-[var(--bg-card)]">Cancel</button>
          <button
            onClick={handleSubmit} disabled={saving || !displayName.trim() || !id.trim()}
            className="px-3 py-1.5 rounded text-sm bg-blue-600 hover:bg-blue-700 text-white disabled:opacity-50"
          >{saving ? 'Creating...' : 'Create'}</button>
        </div>
      </div>
    </div>
  );
}
