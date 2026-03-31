import { useState, useCallback, useEffect } from 'react';
import { Download, Pencil, Trash2, Check, X } from 'lucide-react';
import GlossaryTreeNav from '../components/glossary/GlossaryTreeNav.tsx';
import type { SelectedItem } from '../components/glossary/GlossaryTreeNav.tsx';
import TermDetail from '../components/glossary/TermDetail.tsx';
import SyncPanel from '../components/glossary/SyncPanel.tsx';
import CreateGlossaryModal from '../components/glossary/CreateGlossaryModal.tsx';
import CreateCategoryModal from '../components/glossary/CreateCategoryModal.tsx';
import CreateTermModal from '../components/glossary/CreateTermModal.tsx';
import ExportModal from '../components/glossary/ExportModal.tsx';
import ConfirmDialog from '../components/glossary/ConfirmDialog.tsx';
import MoveCategoryModal from '../components/glossary/MoveCategoryModal.tsx';
import {
  getGlossary, getCategory,
  updateGlossary, deleteGlossary,
  updateCategory, deleteCategory,
} from '../api/ontology.ts';
import { getTermDetail } from '../api/glossary.ts';
import type { OntologyGlossary, OntologyCategory } from '../api/types.ts';
import type { Entity } from '../api/types.ts';

type Tab = 'editor' | 'sync';

export default function Glossary() {
  const [tab, setTab] = useState<Tab>('editor');
  const [selectedItem, setSelectedItem] = useState<SelectedItem | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);

  // Modals
  const [showCreateGlossary, setShowCreateGlossary] = useState(false);
  const [createCategoryTarget, setCreateCategoryTarget] = useState<string | null>(null);
  const [createTermTarget, setCreateTermTarget] = useState<{ glossaryId: string; categoryId?: string } | null>(null);
  const [exportTarget, setExportTarget] = useState<string | null>(null);
  const [confirmDelete, setConfirmDelete] = useState<{ label: string; onConfirm: () => void } | null>(null);
  const [moveCategoryTarget, setMoveCategoryTarget] = useState<{ categoryId: string; glossaryId: string; parentId: string | null } | null>(null);

  // Detail data
  const [glossaryDetail, setGlossaryDetail] = useState<OntologyGlossary | null>(null);
  const [categoryDetail, setCategoryDetail] = useState<OntologyCategory | null>(null);
  const [graphTermDetail, setGraphTermDetail] = useState<Entity | null>(null);

  // Inline edit state for glossary
  const [editingGlossary, setEditingGlossary] = useState(false);
  const [glossaryEditFields, setGlossaryEditFields] = useState({ display_name: '', description: '' });
  const [glossarySaving, setGlossarySaving] = useState(false);

  // Inline edit state for category
  const [editingCategory, setEditingCategory] = useState(false);
  const [categoryEditFields, setCategoryEditFields] = useState({ display_name: '', description: '' });
  const [categorySaving, setCategorySaving] = useState(false);

  const triggerRefresh = useCallback(() => {
    setRefreshKey(k => k + 1);
  }, []);

  // Keyboard shortcut: N → new term (when an ontology glossary is selected)
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'n') return;
      const tag = (e.target as HTMLElement).tagName;
      if (tag === 'INPUT' || tag === 'TEXTAREA' || (e.target as HTMLElement).isContentEditable) return;
      if (selectedItem?.source === 'ontology') {
        setCreateTermTarget({ glossaryId: selectedItem.glossaryId });
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [selectedItem]);

  const handleSelect = useCallback(async (item: SelectedItem) => {
    setSelectedItem(item);
    setGlossaryDetail(null);
    setCategoryDetail(null);
    setGraphTermDetail(null);
    setEditingGlossary(false);
    setEditingCategory(false);

    if (item.source === 'ontology') {
      if (item.type === 'glossary') {
        try {
          const g = await getGlossary(item.id);
          setGlossaryDetail(g);
          setGlossaryEditFields({ display_name: g.display_name, description: g.description ?? '' });
        } catch { /* ignore */ }
      } else if (item.type === 'category') {
        try {
          const c = await getCategory(item.id);
          setCategoryDetail(c);
          setCategoryEditFields({ display_name: c.display_name, description: c.description ?? '' });
        } catch { /* ignore */ }
      }
    } else {
      if (item.type === 'term') {
        try { setGraphTermDetail(await getTermDetail(item.id)); } catch { /* ignore */ }
      }
    }
  }, []);

  // --- Glossary save/delete ---
  const saveGlossary = async () => {
    if (!glossaryDetail) return;
    setGlossarySaving(true);
    try {
      const updated = await updateGlossary(glossaryDetail.id, {
        display_name: glossaryEditFields.display_name,
        description: glossaryEditFields.description,
        expected_version: glossaryDetail.version,
      });
      setGlossaryDetail(updated);
      setEditingGlossary(false);
      triggerRefresh();
    } catch { /* ignore */ } finally { setGlossarySaving(false); }
  };

  const handleDeleteGlossary = () => {
    if (!glossaryDetail) return;
    setConfirmDelete({
      label: `Delete glossary "${glossaryDetail.display_name}"?`,
      onConfirm: async () => {
        await deleteGlossary(glossaryDetail.id);
        setSelectedItem(null);
        setGlossaryDetail(null);
        triggerRefresh();
      },
    });
  };

  // --- Category save/delete ---
  const saveCategory = async () => {
    if (!categoryDetail) return;
    setCategorySaving(true);
    try {
      const updated = await updateCategory(categoryDetail.id, {
        display_name: categoryEditFields.display_name,
        description: categoryEditFields.description,
        expected_version: categoryDetail.version,
      });
      setCategoryDetail(updated);
      setEditingCategory(false);
      triggerRefresh();
    } catch { /* ignore */ } finally { setCategorySaving(false); }
  };

  const handleDeleteCategory = () => {
    if (!categoryDetail) return;
    setConfirmDelete({
      label: `Delete category "${categoryDetail.display_name}"?`,
      onConfirm: async () => {
        await deleteCategory(categoryDetail.id);
        setSelectedItem(null);
        setCategoryDetail(null);
        triggerRefresh();
      },
    });
  };

  return (
    <div className="flex flex-col h-full">
      {/* Tab bar */}
      <div className="px-4 pt-3 pb-0 flex items-center gap-4 border-b border-[var(--border)]">
        <button
          onClick={() => setTab('editor')}
          className={`pb-2 text-sm font-medium border-b-2 transition-colors ${
            tab === 'editor' ? 'border-blue-500 text-[var(--text-primary)]' : 'border-transparent text-[var(--text-muted)] hover:text-[var(--text-secondary)]'
          }`}
        >
          Editor
        </button>
        <button
          onClick={() => setTab('sync')}
          className={`pb-2 text-sm font-medium border-b-2 transition-colors ${
            tab === 'sync' ? 'border-blue-500 text-[var(--text-primary)]' : 'border-transparent text-[var(--text-muted)] hover:text-[var(--text-secondary)]'
          }`}
        >
          Sync
        </button>
      </div>

      {tab === 'editor' ? (
        <div className="flex flex-1 min-h-0">
          {/* Tree nav */}
          <aside className="w-72 border-r border-[var(--border)] bg-[var(--bg-surface)] shrink-0">
            <GlossaryTreeNav
              onSelect={handleSelect}
              selectedId={selectedItem?.id}
              refreshKey={refreshKey}
              onCreateGlossary={() => setShowCreateGlossary(true)}
              onCreateCategory={(gId) => setCreateCategoryTarget(gId)}
              onCreateTerm={(gId, cId) => setCreateTermTarget({ glossaryId: gId, categoryId: cId })}
            onMoveCategory={(catId, gId, parentId) => setMoveCategoryTarget({ categoryId: catId, glossaryId: gId, parentId })}
            />
          </aside>

          {/* Detail panel */}
          <div className="flex-1 overflow-y-auto">
            {!selectedItem && (
              <div className="flex items-center justify-center h-full text-[var(--text-muted)]">
                Select a glossary, category, or term
              </div>
            )}

            {/* ── Graph term — read-only ── */}
            {selectedItem?.source === 'graph' && selectedItem.type === 'term' && graphTermDetail && (
              <div className="p-6 space-y-4">
                <div className="flex items-start justify-between">
                  <div>
                    <h2 className="text-xl font-bold text-[var(--text-primary)]">{(graphTermDetail.properties?.display_name as string) || graphTermDetail.name.split('/').pop() || graphTermDetail.name}</h2>
                    <div className="text-xs text-[var(--text-muted)] mt-1 font-mono truncate max-w-lg">{graphTermDetail.canonical_id}</div>
                  </div>
                  <span className="text-[10px] px-2 py-0.5 rounded bg-[var(--bg-card)] text-[var(--text-muted)] border border-[var(--border)] shrink-0">read-only</span>
                </div>
                {!!graphTermDetail.properties?.description && (
                  <p className="text-sm text-[var(--text-secondary)]">{String(graphTermDetail.properties.description)}</p>
                )}
                {!!graphTermDetail.properties?.overview && (
                  <div>
                    <h3 className="text-sm font-medium text-[var(--text-muted)] mb-1">Overview</h3>
                    <p className="text-sm text-[var(--text-secondary)]">{String(graphTermDetail.properties.overview)}</p>
                  </div>
                )}
                <div className="flex gap-4 text-xs text-[var(--text-muted)]">
                  <span>Source: {graphTermDetail.source_system}</span>
                  <span>Type: {graphTermDetail.entity_type}</span>
                </div>
              </div>
            )}

            {selectedItem?.source === 'graph' && selectedItem.type === 'glossary' && (
              <div className="flex items-center justify-center h-full text-[var(--text-muted)]">
                Expand to view categories and terms
              </div>
            )}

            {selectedItem?.source === 'graph' && selectedItem.type === 'category' && (
              <div className="p-6">
                <h2 className="text-xl font-bold text-[var(--text-primary)]">{selectedItem.id.split('/').pop() || selectedItem.id}</h2>
                <div className="text-xs text-[var(--text-muted)] mt-1 font-mono truncate">{selectedItem.id}</div>
              </div>
            )}

            {/* ── Ontology term — full CRUD ── */}
            {selectedItem?.source === 'ontology' && selectedItem.type === 'term' && (
              <TermDetail
                termId={selectedItem.id}
                glossaryId={selectedItem.glossaryId}
                onDeleted={() => { setSelectedItem(null); triggerRefresh(); }}
                onUpdated={triggerRefresh}
                onTermClick={(id) => handleSelect({ type: 'term', id, glossaryId: selectedItem.glossaryId, source: 'ontology' })}
              />
            )}

            {/* ── Ontology glossary — editable ── */}
            {selectedItem?.source === 'ontology' && selectedItem.type === 'glossary' && glossaryDetail && (
              <div className="p-6 space-y-4">
                <div className="flex items-start justify-between gap-3">
                  {editingGlossary ? (
                    <input
                      autoFocus
                      className="flex-1 text-xl font-bold bg-transparent border-b border-blue-500 outline-none text-[var(--text-primary)]"
                      value={glossaryEditFields.display_name}
                      onChange={e => setGlossaryEditFields(f => ({ ...f, display_name: e.target.value }))}
                    />
                  ) : (
                    <h2 className="text-xl font-bold text-[var(--text-primary)]">{glossaryDetail.display_name}</h2>
                  )}
                  <div className="flex items-center gap-1.5 shrink-0">
                    {editingGlossary ? (
                      <>
                        <button onClick={saveGlossary} disabled={glossarySaving}
                          className="flex items-center gap-1 px-2 py-1 rounded text-xs bg-blue-600 hover:bg-blue-700 text-white disabled:opacity-50">
                          <Check size={11} />{glossarySaving ? 'Saving…' : 'Save'}
                        </button>
                        <button onClick={() => setEditingGlossary(false)}
                          className="p-1 rounded hover:bg-[var(--bg-card)] text-[var(--text-muted)]">
                          <X size={14} />
                        </button>
                      </>
                    ) : (
                      <>
                        <button onClick={() => setEditingGlossary(true)}
                          className="p-1 rounded hover:bg-[var(--bg-card)] text-[var(--text-muted)]" title="Edit">
                          <Pencil size={13} />
                        </button>
                        <button onClick={() => setExportTarget(glossaryDetail.id)}
                          className="flex items-center gap-1.5 px-3 py-1.5 rounded text-xs text-[var(--text-secondary)] border border-[var(--border)] hover:bg-[var(--bg-card)]">
                          <Download size={12} />Export
                        </button>
                        <button onClick={handleDeleteGlossary}
                          className="p-1 rounded hover:bg-[var(--bg-card)] text-red-400" title="Delete">
                          <Trash2 size={13} />
                        </button>
                      </>
                    )}
                  </div>
                </div>
                <div className="text-xs text-[var(--text-muted)] font-mono">{glossaryDetail.id}</div>
                {editingGlossary ? (
                  <textarea
                    className="w-full text-sm bg-[var(--bg-card)] border border-[var(--border)] rounded p-2 outline-none text-[var(--text-secondary)] resize-none"
                    rows={3}
                    placeholder="Description"
                    value={glossaryEditFields.description}
                    onChange={e => setGlossaryEditFields(f => ({ ...f, description: e.target.value }))}
                  />
                ) : (
                  glossaryDetail.description && (
                    <p className="text-sm text-[var(--text-secondary)]">{glossaryDetail.description}</p>
                  )
                )}
                <div className="flex gap-4 text-xs text-[var(--text-muted)]">
                  <span>v{glossaryDetail.version}</span>
                  <span>Source: {glossaryDetail.source_type}</span>
                  {glossaryDetail.term_count != null && <span>{glossaryDetail.term_count} terms</span>}
                </div>
              </div>
            )}

            {/* ── Ontology category — editable ── */}
            {selectedItem?.source === 'ontology' && selectedItem.type === 'category' && categoryDetail && (
              <div className="p-6 space-y-4">
                <div className="flex items-start justify-between gap-3">
                  {editingCategory ? (
                    <input
                      autoFocus
                      className="flex-1 text-xl font-bold bg-transparent border-b border-blue-500 outline-none text-[var(--text-primary)]"
                      value={categoryEditFields.display_name}
                      onChange={e => setCategoryEditFields(f => ({ ...f, display_name: e.target.value }))}
                    />
                  ) : (
                    <h2 className="text-xl font-bold text-[var(--text-primary)]">{categoryDetail.display_name}</h2>
                  )}
                  <div className="flex items-center gap-1.5 shrink-0">
                    {editingCategory ? (
                      <>
                        <button onClick={saveCategory} disabled={categorySaving}
                          className="flex items-center gap-1 px-2 py-1 rounded text-xs bg-blue-600 hover:bg-blue-700 text-white disabled:opacity-50">
                          <Check size={11} />{categorySaving ? 'Saving…' : 'Save'}
                        </button>
                        <button onClick={() => setEditingCategory(false)}
                          className="p-1 rounded hover:bg-[var(--bg-card)] text-[var(--text-muted)]">
                          <X size={14} />
                        </button>
                      </>
                    ) : (
                      <>
                        <button onClick={() => setEditingCategory(true)}
                          className="p-1 rounded hover:bg-[var(--bg-card)] text-[var(--text-muted)]" title="Edit">
                          <Pencil size={13} />
                        </button>
                        <button onClick={handleDeleteCategory}
                          className="p-1 rounded hover:bg-[var(--bg-card)] text-red-400" title="Delete">
                          <Trash2 size={13} />
                        </button>
                      </>
                    )}
                  </div>
                </div>
                <div className="text-xs text-[var(--text-muted)] font-mono">{categoryDetail.id}</div>
                {editingCategory ? (
                  <textarea
                    className="w-full text-sm bg-[var(--bg-card)] border border-[var(--border)] rounded p-2 outline-none text-[var(--text-secondary)] resize-none"
                    rows={3}
                    placeholder="Description"
                    value={categoryEditFields.description}
                    onChange={e => setCategoryEditFields(f => ({ ...f, description: e.target.value }))}
                  />
                ) : (
                  categoryDetail.description && (
                    <p className="text-sm text-[var(--text-secondary)]">{categoryDetail.description}</p>
                  )
                )}
                <div className="flex gap-4 text-xs text-[var(--text-muted)]">
                  <span>v{categoryDetail.version}</span>
                  {categoryDetail.sync_status && <span>Sync: {categoryDetail.sync_status}</span>}
                  {categoryDetail.parent_category_id && <span>Parent: {categoryDetail.parent_category_id}</span>}
                </div>
              </div>
            )}
          </div>
        </div>
      ) : (
        <div className="flex-1 overflow-y-auto">
          <SyncPanel />
        </div>
      )}

      {/* Modals */}
      <CreateGlossaryModal
        open={showCreateGlossary}
        onClose={() => setShowCreateGlossary(false)}
        onCreated={(id) => { triggerRefresh(); handleSelect({ type: 'glossary', id, glossaryId: id, source: 'ontology' }); }}
      />

      {createCategoryTarget && (
        <CreateCategoryModal
          open={true}
          glossaryId={createCategoryTarget}
          onClose={() => setCreateCategoryTarget(null)}
          onCreated={() => triggerRefresh()}
        />
      )}

      {createTermTarget && (
        <CreateTermModal
          open={true}
          glossaryId={createTermTarget.glossaryId}
          categoryId={createTermTarget.categoryId}
          onClose={() => setCreateTermTarget(null)}
          onCreated={(id) => { triggerRefresh(); handleSelect({ type: 'term', id, glossaryId: createTermTarget.glossaryId, source: 'ontology' }); }}
        />
      )}

      {exportTarget && (
        <ExportModal
          open={true}
          glossaryId={exportTarget}
          onClose={() => setExportTarget(null)}
        />
      )}

      {confirmDelete && (
        <ConfirmDialog
          open={true}
          title="Confirm Delete"
          message={confirmDelete.label}
          confirmLabel="Delete"
          confirmVariant="danger"
          onConfirm={() => { confirmDelete.onConfirm(); setConfirmDelete(null); }}
          onCancel={() => setConfirmDelete(null)}
        />
      )}

      {moveCategoryTarget && (
        <MoveCategoryModal
          categoryId={moveCategoryTarget.categoryId}
          currentParentId={moveCategoryTarget.parentId}
          glossaryId={moveCategoryTarget.glossaryId}
          onMoved={() => { setMoveCategoryTarget(null); triggerRefresh(); }}
          onCancel={() => setMoveCategoryTarget(null)}
        />
      )}
    </div>
  );
}
