import { useState, useEffect } from 'react';
import { listCategories, moveCategory } from '../../api/ontology.ts';
import type { OntologyCategory } from '../../api/types.ts';

interface MoveCategoryModalProps {
  categoryId: string;
  currentParentId: string | null;
  glossaryId: string;
  onMoved: () => void;
  onCancel: () => void;
}

export default function MoveCategoryModal({ categoryId, currentParentId, glossaryId, onMoved, onCancel }: MoveCategoryModalProps) {
  const [categories, setCategories] = useState<OntologyCategory[]>([]);
  const [selected, setSelected] = useState<string | null>(currentParentId);
  const [moving, setMoving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    listCategories(glossaryId).then(res => {
      setCategories(res.items.filter(c => c.id !== categoryId));
    }).catch(() => {});
  }, [glossaryId, categoryId]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onCancel(); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onCancel]);

  const handleMove = async () => {
    setMoving(true);
    setError(null);
    try {
      await moveCategory(categoryId, selected);
      onMoved();
    } catch {
      setError('Move failed');
      setMoving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 backdrop-blur-sm" onClick={onCancel}>
      <div className="bg-[var(--bg-surface)] rounded-lg shadow-xl border border-[var(--border)] p-6 max-w-sm w-full mx-4" onClick={e => e.stopPropagation()}>
        <h3 className="text-sm font-semibold text-[var(--text-primary)] mb-1">Move Category</h3>
        <p className="text-xs text-[var(--text-muted)] mb-4">Select a new parent category, or move to the top level.</p>

        <div className="space-y-1 mb-4 max-h-48 overflow-y-auto">
          <label className="flex items-center gap-2 px-2 py-1.5 rounded hover:bg-[var(--bg-card)] cursor-pointer">
            <input type="radio" checked={selected === null} onChange={() => setSelected(null)} />
            <span className="text-sm text-[var(--text-secondary)]">Top level (no parent)</span>
          </label>
          {categories.map(cat => (
            <label key={cat.id} className="flex items-center gap-2 px-2 py-1.5 rounded hover:bg-[var(--bg-card)] cursor-pointer">
              <input type="radio" checked={selected === cat.id} onChange={() => setSelected(cat.id)} />
              <span className="text-sm text-[var(--text-secondary)]">{cat.display_name}</span>
            </label>
          ))}
        </div>

        {error && <div className="text-xs text-red-400 mb-3">{error}</div>}

        <div className="flex justify-end gap-2">
          <button onClick={onCancel} className="px-3 py-1.5 rounded text-sm text-[var(--text-secondary)] hover:bg-[var(--bg-card)]">Cancel</button>
          <button onClick={handleMove} disabled={moving} className="px-3 py-1.5 rounded text-sm bg-blue-600 hover:bg-blue-700 text-white disabled:opacity-50">
            {moving ? 'Moving...' : 'Move'}
          </button>
        </div>
      </div>
    </div>
  );
}
