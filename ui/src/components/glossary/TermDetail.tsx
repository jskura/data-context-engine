import { useState, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { Pencil, Trash2, X, Plus, Network } from 'lucide-react';
import { getTerm, updateTerm, deleteTerm, getSynonyms, getRelatedTerms, addSynonym, removeSynonym, addRelatedTerm, removeRelatedTerm, addDefinitionLink, removeDefinitionLink, getDefinitionLinks } from '../../api/ontology.ts';
import type { OntologyTerm } from '../../api/types.ts';
import { useEntityDetail } from '../../hooks/useEntityDetail.ts';
import RelationshipPicker from './RelationshipPicker.tsx';
import AssetLinker from './AssetLinker.tsx';
import ConfirmDialog from './ConfirmDialog.tsx';

interface TermDetailProps {
  termId: string;
  glossaryId: string;
  onDeleted?: () => void;
  onUpdated?: () => void;
  onTermClick?: (termId: string) => void;
}

export default function TermDetail({ termId, glossaryId, onDeleted, onUpdated, onTermClick }: TermDetailProps) {
  const navigate = useNavigate();
  const { open: openEntityDetail } = useEntityDetail();
  const [term, setTerm] = useState<OntologyTerm | null>(null);
  const [synonyms, setSynonyms] = useState<OntologyTerm[]>([]);
  const [related, setRelated] = useState<OntologyTerm[]>([]);
  const [definitions, setDefinitions] = useState<Array<{ target_id: string; properties: Record<string, unknown> }>>([]);
  const [loading, setLoading] = useState(true);
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState({ display_name: '', description: '', abbreviation: '', overview: '' });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showDeleteConfirm, setShowDeleteConfirm] = useState(false);
  const [showSynonymPicker, setShowSynonymPicker] = useState(false);
  const [showRelatedPicker, setShowRelatedPicker] = useState(false);
  const [showAssetLinker, setShowAssetLinker] = useState(false);

  const loadData = useCallback(() => {
    setLoading(true);
    setError(null);
    Promise.allSettled([
      getTerm(termId),
      getSynonyms(termId),
      getRelatedTerms(termId),
      getDefinitionLinks(termId),
    ]).then(([termR, synR, relR, defR]) => {
      if (termR.status === 'fulfilled') {
        setTerm(termR.value);
        setForm({
          display_name: termR.value.display_name,
          description: termR.value.description,
          abbreviation: termR.value.abbreviation || '',
          overview: termR.value.overview || '',
        });
      }
      if (synR.status === 'fulfilled') setSynonyms(synR.value.items);
      if (relR.status === 'fulfilled') setRelated(relR.value.items);
      if (defR.status === 'fulfilled') setDefinitions(defR.value);
      setLoading(false);
    });
  }, [termId]);

  useEffect(() => { loadData(); setEditing(false); }, [loadData]);

  const handleSave = useCallback(async () => {
    if (!term) return;
    setSaving(true);
    setError(null);
    try {
      const updated = await updateTerm(termId, {
        display_name: form.display_name,
        description: form.description,
        abbreviation: form.abbreviation || undefined,
        overview: form.overview || undefined,
        expected_version: term.version,
      });
      setTerm(updated);
      setEditing(false);
      onUpdated?.();
    } catch (err: unknown) {
      const resp = (err as { response?: { status?: number; data?: { detail?: string } } })?.response;
      if (resp?.status === 409) {
        setError('Modified by another user. Refresh and try again.');
      } else {
        setError(resp?.data?.detail || 'Failed to save');
      }
    } finally {
      setSaving(false);
    }
  }, [term, termId, form, onUpdated]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement).tagName;
      const inInput = tag === 'INPUT' || tag === 'TEXTAREA' || (e.target as HTMLElement).isContentEditable;
      if (e.key === 'e' && !inInput && !editing) { setEditing(true); return; }
      if (e.key === 's' && e.ctrlKey && editing) { e.preventDefault(); handleSave(); return; }
      if (e.key === 'Escape' && editing) { setEditing(false); return; }
      if (e.key === 'Delete' && !inInput && !editing) { setShowDeleteConfirm(true); return; }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [editing, handleSave]);

  const handleDelete = async () => {
    setShowDeleteConfirm(false);
    try {
      await deleteTerm(termId);
      onDeleted?.();
    } catch {
      setError('Failed to delete term');
    }
  };

  const handleAddSynonym = async (targetId: string) => {
    try {
      await addSynonym(termId, targetId);
      const res = await getSynonyms(termId);
      setSynonyms(res.items);
    } catch { /* ignore */ }
  };

  const handleRemoveSynonym = async (targetId: string) => {
    try {
      await removeSynonym(termId, targetId);
      setSynonyms(prev => prev.filter(s => s.id !== targetId));
    } catch { /* ignore */ }
  };

  const handleAddRelated = async (targetId: string) => {
    try {
      await addRelatedTerm(termId, targetId);
      const res = await getRelatedTerms(termId);
      setRelated(res.items);
    } catch { /* ignore */ }
  };

  const handleRemoveRelated = async (targetId: string) => {
    try {
      await removeRelatedTerm(termId, targetId);
      setRelated(prev => prev.filter(r => r.id !== targetId));
    } catch { /* ignore */ }
  };

  const handleAddAsset = async (assetId: string) => {
    try {
      await addDefinitionLink(termId, assetId);
      const defs = await getDefinitionLinks(termId);
      setDefinitions(defs);
    } catch { /* ignore */ }
  };

  const handleRemoveAsset = async (assetId: string) => {
    try {
      await removeDefinitionLink(termId, assetId);
      setDefinitions(prev => prev.filter(d => d.target_id !== assetId));
    } catch { /* ignore */ }
  };

  if (loading) {
    return (
      <div className="animate-pulse space-y-4 p-6">
        <div className="h-6 bg-[var(--bg-card)] rounded w-1/2" />
        <div className="h-4 bg-[var(--bg-card)] rounded w-3/4" />
        <div className="h-4 bg-[var(--bg-card)] rounded w-2/3" />
      </div>
    );
  }

  if (!term) {
    return <div className="p-6 text-[var(--text-muted)]">Term not found</div>;
  }

  return (
    <div className="p-6 space-y-6">
      {/* Header */}
      <div className="flex items-start justify-between">
        <div>
          {editing ? (
            <input
              type="text" value={form.display_name}
              onChange={e => setForm(f => ({ ...f, display_name: e.target.value }))}
              className="text-xl font-bold text-[var(--text-primary)] bg-transparent border-b border-[var(--border)] outline-none w-full"
            />
          ) : (
            <h2 className="text-xl font-bold text-[var(--text-primary)]">{term.display_name}</h2>
          )}
          <div className="flex items-center gap-2 mt-1 text-xs text-[var(--text-muted)]">
            <span className="font-mono">{term.id}</span>
            <span>&middot;</span>
            <span>v{term.version}</span>
          </div>
        </div>
        <div className="flex items-center gap-1">
          {editing ? (
            <>
              <button onClick={() => { setEditing(false); setForm({ display_name: term.display_name, description: term.description, abbreviation: term.abbreviation || '', overview: term.overview || '' }); }}
                className="px-2 py-1 rounded text-xs text-[var(--text-secondary)] hover:bg-[var(--bg-card)]">Cancel</button>
              <button onClick={handleSave} disabled={saving}
                className="px-2 py-1 rounded text-xs bg-blue-600 hover:bg-blue-700 text-white disabled:opacity-50">
                {saving ? 'Saving...' : 'Save'}
              </button>
            </>
          ) : (
            <>
              <button onClick={() => setEditing(true)} className="p-1.5 rounded hover:bg-[var(--bg-card)] text-[var(--text-muted)]" title="Edit">
                <Pencil size={14} />
              </button>
              <button onClick={() => setShowDeleteConfirm(true)} className="p-1.5 rounded hover:bg-[var(--bg-card)] text-red-400" title="Delete">
                <Trash2 size={14} />
              </button>
            </>
          )}
        </div>
      </div>

      {error && (
        <div className="text-xs text-red-400 bg-red-500/10 border border-red-500/20 rounded px-3 py-1.5">{error}</div>
      )}

      {/* Description */}
      <div>
        <h3 className="text-sm font-medium text-[var(--text-muted)] mb-1">Description</h3>
        {editing ? (
          <textarea value={form.description} onChange={e => setForm(f => ({ ...f, description: e.target.value }))}
            rows={4} className="w-full px-3 py-1.5 rounded border border-[var(--border)] bg-[var(--bg-card)] text-sm text-[var(--text-primary)] outline-none resize-none" />
        ) : (
          <p className="text-sm text-[var(--text-secondary)]">{term.description || 'No description'}</p>
        )}
      </div>

      {/* Abbreviation */}
      {(editing || term.abbreviation) && (
        <div>
          <h3 className="text-sm font-medium text-[var(--text-muted)] mb-1">Abbreviation</h3>
          {editing ? (
            <input type="text" value={form.abbreviation} onChange={e => setForm(f => ({ ...f, abbreviation: e.target.value }))}
              className="w-full px-3 py-1.5 rounded border border-[var(--border)] bg-[var(--bg-card)] text-sm text-[var(--text-primary)] outline-none" />
          ) : (
            <p className="text-sm text-[var(--text-secondary)] font-mono">{term.abbreviation}</p>
          )}
        </div>
      )}

      {/* Overview */}
      {(editing || term.overview) && (
        <div>
          <h3 className="text-sm font-medium text-[var(--text-muted)] mb-1">Overview</h3>
          {editing ? (
            <textarea value={form.overview} onChange={e => setForm(f => ({ ...f, overview: e.target.value }))}
              rows={3} className="w-full px-3 py-1.5 rounded border border-[var(--border)] bg-[var(--bg-card)] text-sm text-[var(--text-primary)] outline-none resize-none" />
          ) : (
            <p className="text-sm text-[var(--text-secondary)]">{term.overview}</p>
          )}
        </div>
      )}

      {/* Synonyms */}
      <div>
        <div className="flex items-center justify-between mb-2">
          <h3 className="text-sm font-medium text-[var(--text-muted)]">Synonyms</h3>
          <button onClick={() => setShowSynonymPicker(!showSynonymPicker)}
            className="p-1 rounded hover:bg-[var(--bg-card)] text-[var(--text-muted)]" title="Add synonym">
            <Plus size={14} />
          </button>
        </div>
        {showSynonymPicker && (
          <div className="mb-2">
            <RelationshipPicker
              glossaryId={glossaryId}
              exclude={[termId, ...synonyms.map(s => s.id)]}
              onSelect={(id) => handleAddSynonym(id)}
              onClose={() => setShowSynonymPicker(false)}
            />
          </div>
        )}
        <div className="flex flex-wrap gap-1.5">
          {synonyms.map(s => (
            <span key={s.id} className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full border border-[var(--border)] text-xs text-[var(--text-secondary)]">
              <button
                onClick={() => onTermClick?.(s.id)}
                className="hover:text-blue-400 hover:underline"
                title={`Go to ${s.display_name}`}
              >
                {s.display_name}
              </button>
              <button onClick={() => handleRemoveSynonym(s.id)} className="text-[var(--text-muted)] hover:text-red-400">
                <X size={10} />
              </button>
            </span>
          ))}
          {synonyms.length === 0 && !showSynonymPicker && (
            <span className="text-xs text-[var(--text-muted)]">No synonyms</span>
          )}
        </div>
      </div>

      {/* Related Terms */}
      <div>
        <div className="flex items-center justify-between mb-2">
          <h3 className="text-sm font-medium text-[var(--text-muted)]">Related Terms</h3>
          <button onClick={() => setShowRelatedPicker(!showRelatedPicker)}
            className="p-1 rounded hover:bg-[var(--bg-card)] text-[var(--text-muted)]" title="Add related term">
            <Plus size={14} />
          </button>
        </div>
        {showRelatedPicker && (
          <div className="mb-2">
            <RelationshipPicker
              glossaryId={glossaryId}
              exclude={[termId, ...related.map(r => r.id)]}
              onSelect={(id) => handleAddRelated(id)}
              onClose={() => setShowRelatedPicker(false)}
            />
          </div>
        )}
        <div className="space-y-1">
          {related.map(r => (
            <div key={r.id} className="flex items-center justify-between group">
              <button
                onClick={() => onTermClick?.(r.id)}
                className="text-sm text-[var(--text-secondary)] hover:text-blue-400 hover:underline text-left"
                title={`Go to ${r.display_name}`}
              >
                {r.display_name}
              </button>
              <button onClick={() => handleRemoveRelated(r.id)}
                className="hidden group-hover:block p-0.5 text-[var(--text-muted)] hover:text-red-400">
                <X size={12} />
              </button>
            </div>
          ))}
          {related.length === 0 && !showRelatedPicker && (
            <span className="text-xs text-[var(--text-muted)]">No related terms</span>
          )}
        </div>
      </div>

      {/* Linked Assets */}
      <div>
        <div className="flex items-center justify-between mb-2">
          <h3 className="text-sm font-medium text-[var(--text-muted)]">Linked Assets</h3>
          <button onClick={() => setShowAssetLinker(!showAssetLinker)}
            className="p-1 rounded hover:bg-[var(--bg-card)] text-[var(--text-muted)]" title="Link asset">
            <Plus size={14} />
          </button>
        </div>
        {showAssetLinker && (
          <div className="mb-2">
            <AssetLinker
              exclude={definitions.map(d => d.target_id)}
              onSelect={(id) => handleAddAsset(id)}
              onClose={() => setShowAssetLinker(false)}
            />
          </div>
        )}
        <div className="space-y-1">
          {definitions.map(d => (
            <div key={d.target_id} className="flex items-center justify-between group">
              <button
                onClick={() => openEntityDetail(d.target_id)}
                className="text-sm text-blue-500 hover:text-blue-400 hover:underline text-left"
                title="View details"
              >
                {String(d.properties?.target_name || d.target_id)}
                <span className="text-xs text-[var(--text-muted)] ml-1">({String(d.properties?.target_type || 'asset')})</span>
              </button>
              <div className="hidden group-hover:flex items-center gap-1">
                <button
                  onClick={() => navigate('/graph?entity=' + encodeURIComponent(d.target_id))}
                  className="p-0.5 text-[var(--text-muted)] hover:text-blue-400"
                  title="Show in Graph"
                >
                  <Network size={12} />
                </button>
                <button onClick={() => handleRemoveAsset(d.target_id)}
                  className="p-0.5 text-[var(--text-muted)] hover:text-red-400"
                  title="Remove link"
                >
                  <X size={12} />
                </button>
              </div>
            </div>
          ))}
          {definitions.length === 0 && !showAssetLinker && (
            <span className="text-xs text-[var(--text-muted)]">No linked assets</span>
          )}
        </div>
      </div>

      <ConfirmDialog
        open={showDeleteConfirm}
        title="Delete Term"
        message={`Are you sure you want to delete "${term.display_name}"? This cannot be undone.`}
        confirmLabel="Delete"
        confirmVariant="danger"
        onConfirm={handleDelete}
        onCancel={() => setShowDeleteConfirm(false)}
      />
    </div>
  );
}
