import { useState, useCallback } from 'react';
import { Download } from 'lucide-react';
import GlossaryTreeNav from '../components/glossary/GlossaryTreeNav.tsx';
import type { SelectedItem } from '../components/glossary/GlossaryTreeNav.tsx';
import TermDetail from '../components/glossary/TermDetail.tsx';
import SyncPanel from '../components/glossary/SyncPanel.tsx';
import CreateGlossaryModal from '../components/glossary/CreateGlossaryModal.tsx';
import CreateCategoryModal from '../components/glossary/CreateCategoryModal.tsx';
import CreateTermModal from '../components/glossary/CreateTermModal.tsx';
import ExportModal from '../components/glossary/ExportModal.tsx';
import { getGlossary } from '../api/ontology.ts';
import type { OntologyGlossary, OntologyCategory } from '../api/types.ts';
import { getCategory } from '../api/ontology.ts';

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

  // Detail data for glossary/category views
  const [glossaryDetail, setGlossaryDetail] = useState<OntologyGlossary | null>(null);
  const [categoryDetail, setCategoryDetail] = useState<OntologyCategory | null>(null);

  const triggerRefresh = useCallback(() => {
    setRefreshKey(k => k + 1);
  }, []);

  const handleSelect = useCallback(async (item: SelectedItem) => {
    setSelectedItem(item);
    setGlossaryDetail(null);
    setCategoryDetail(null);
    if (item.type === 'glossary') {
      try { setGlossaryDetail(await getGlossary(item.id)); } catch { /* ignore */ }
    } else if (item.type === 'category') {
      try { setCategoryDetail(await getCategory(item.id)); } catch { /* ignore */ }
    }
  }, []);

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
            />
          </aside>

          {/* Detail panel */}
          <div className="flex-1 overflow-y-auto">
            {!selectedItem && (
              <div className="flex items-center justify-center h-full text-[var(--text-muted)]">
                Select a glossary, category, or term
              </div>
            )}

            {selectedItem?.type === 'term' && (
              <TermDetail
                termId={selectedItem.id}
                glossaryId={selectedItem.glossaryId}
                onDeleted={() => { setSelectedItem(null); triggerRefresh(); }}
                onUpdated={triggerRefresh}
              />
            )}

            {selectedItem?.type === 'glossary' && glossaryDetail && (
              <div className="p-6 space-y-4">
                <div className="flex items-start justify-between">
                  <div>
                    <h2 className="text-xl font-bold text-[var(--text-primary)]">{glossaryDetail.display_name}</h2>
                    <div className="text-xs text-[var(--text-muted)] mt-1 font-mono">{glossaryDetail.id}</div>
                  </div>
                  <button
                    onClick={() => setExportTarget(glossaryDetail.id)}
                    className="flex items-center gap-1.5 px-3 py-1.5 rounded text-xs text-[var(--text-secondary)] border border-[var(--border)] hover:bg-[var(--bg-card)]"
                  >
                    <Download size={12} />
                    Export
                  </button>
                </div>
                {glossaryDetail.description && (
                  <p className="text-sm text-[var(--text-secondary)]">{glossaryDetail.description}</p>
                )}
                {glossaryDetail.overview && (
                  <div>
                    <h3 className="text-sm font-medium text-[var(--text-muted)] mb-1">Overview</h3>
                    <p className="text-sm text-[var(--text-secondary)]">{glossaryDetail.overview}</p>
                  </div>
                )}
                <div className="flex gap-4 text-xs text-[var(--text-muted)]">
                  <span>v{glossaryDetail.version}</span>
                  <span>Source: {glossaryDetail.source_type}</span>
                  {glossaryDetail.term_count != null && <span>{glossaryDetail.term_count} terms</span>}
                </div>
              </div>
            )}

            {selectedItem?.type === 'category' && categoryDetail && (
              <div className="p-6 space-y-4">
                <h2 className="text-xl font-bold text-[var(--text-primary)]">{categoryDetail.display_name}</h2>
                <div className="text-xs text-[var(--text-muted)] font-mono">{categoryDetail.id}</div>
                {categoryDetail.description && (
                  <p className="text-sm text-[var(--text-secondary)]">{categoryDetail.description}</p>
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
        onCreated={(id) => { triggerRefresh(); handleSelect({ type: 'glossary', id, glossaryId: id }); }}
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
          onCreated={(id) => { triggerRefresh(); handleSelect({ type: 'term', id, glossaryId: createTermTarget.glossaryId }); }}
        />
      )}

      {exportTarget && (
        <ExportModal
          open={true}
          glossaryId={exportTarget}
          onClose={() => setExportTarget(null)}
        />
      )}
    </div>
  );
}
