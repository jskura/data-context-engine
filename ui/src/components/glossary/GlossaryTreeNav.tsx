import { useState, useEffect, useCallback } from 'react';
import { ChevronDown, ChevronRight, BookOpen, FolderOpen, Search, Plus, Tag, MoveRight, Download } from 'lucide-react';
import { getGlossaries, getGlossaryCategories, getGlossaryTerms } from '../../api/glossary.ts';
import { listGlossaries, listCategories, listTerms, importGlossary } from '../../api/ontology.ts';
import SyncStatusBadge from './SyncStatusBadge.tsx';
import type { Entity } from '../../api/types.ts';
import type { OntologyGlossary, OntologyCategory, OntologyTerm } from '../../api/types.ts';

/** Extract a friendly display name from a graph entity, preferring display_name over the raw FQN. */
function entityDisplayName(e: Entity): string {
  return (e.properties?.display_name as string) || e.name.split('/').pop() || e.name;
}

export type SelectedItem =
  | { type: 'glossary'; id: string; glossaryId: string; source: 'graph' | 'ontology' }
  | { type: 'category'; id: string; glossaryId: string; source: 'graph' | 'ontology' }
  | { type: 'term'; id: string; glossaryId: string; source: 'graph' | 'ontology' };

interface GlossaryTreeNavProps {
  onSelect: (item: SelectedItem) => void;
  selectedId?: string;
  refreshKey?: number;
  onCreateGlossary?: () => void;
  onCreateCategory?: (glossaryId: string) => void;
  onCreateTerm?: (glossaryId: string, categoryId?: string) => void;
  onMoveCategory?: (categoryId: string, glossaryId: string, currentParentId: string | null) => void;
}

interface GraphGlossaryNode {
  glossary: Entity;
  categories: Entity[];
  terms: Entity[];
  expanded: boolean;
  loading: boolean;
}

interface OntologyGlossaryNode {
  glossary: OntologyGlossary;
  categories: OntologyCategory[];
  terms: OntologyTerm[];
  expanded: boolean;
  loading: boolean;
}

export default function GlossaryTreeNav({
  onSelect, selectedId, refreshKey, onCreateGlossary, onCreateCategory, onCreateTerm, onMoveCategory,
}: GlossaryTreeNavProps) {
  const [graphNodes, setGraphNodes] = useState<GraphGlossaryNode[]>([]);
  const [ontologyNodes, setOntologyNodes] = useState<OntologyGlossaryNode[]>([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [loading, setLoading] = useState(true);
  const [importing, setImporting] = useState<string | null>(null);

  const handleImport = async (glossaryId: string) => {
    setImporting(glossaryId);
    try {
      await importGlossary(glossaryId);
      loadAll();
    } catch {
      // ignore — user will see no change
    } finally {
      setImporting(null);
    }
  };

  const loadAll = useCallback(() => {
    setLoading(true);
    Promise.all([
      getGlossaries().catch(() => ({ entities: [] as Entity[], total: 0, offset: 0, limit: 0, has_more: false })),
      listGlossaries().catch(() => ({ items: [] as OntologyGlossary[], total: 0 })),
    ]).then(([graphRes, ontRes]) => {
      setGraphNodes(graphRes.entities.map(g => ({
        glossary: g, categories: [], terms: [], expanded: false, loading: false,
      })));
      setOntologyNodes(ontRes.items.map(g => ({
        glossary: g, categories: [], terms: [], expanded: false, loading: false,
      })));
    }).finally(() => setLoading(false));
  }, []);

  useEffect(() => { loadAll(); }, [loadAll, refreshKey]);

  // --- Graph glossary expansion ---
  const toggleGraphGlossary = async (index: number) => {
    const g = graphNodes[index];
    if (g.expanded) {
      setGraphNodes(prev => prev.map((n, i) => i === index ? { ...n, expanded: false } : n));
      return;
    }
    if (g.categories.length === 0 && g.terms.length === 0) {
      setGraphNodes(prev => prev.map((n, i) => i === index ? { ...n, loading: true } : n));
      try {
        const [catRes, termRes] = await Promise.all([
          getGlossaryCategories(g.glossary.canonical_id),
          getGlossaryTerms(g.glossary.canonical_id),
        ]);
        setGraphNodes(prev => prev.map((n, i) =>
          i === index ? { ...n, categories: catRes.entities, terms: termRes.entities, expanded: true, loading: false } : n
        ));
      } catch {
        setGraphNodes(prev => prev.map((n, i) => i === index ? { ...n, loading: false } : n));
      }
    } else {
      setGraphNodes(prev => prev.map((n, i) => i === index ? { ...n, expanded: true } : n));
    }
  };

  // --- Ontology glossary expansion ---
  const toggleOntologyGlossary = async (index: number) => {
    const g = ontologyNodes[index];
    if (g.expanded) {
      setOntologyNodes(prev => prev.map((n, i) => i === index ? { ...n, expanded: false } : n));
      return;
    }
    if (g.categories.length === 0 && g.terms.length === 0) {
      setOntologyNodes(prev => prev.map((n, i) => i === index ? { ...n, loading: true } : n));
      try {
        const [catRes, termRes] = await Promise.all([
          listCategories(g.glossary.id),
          listTerms(g.glossary.id),
        ]);
        setOntologyNodes(prev => prev.map((n, i) =>
          i === index ? { ...n, categories: catRes.items, terms: termRes.items, expanded: true, loading: false } : n
        ));
      } catch {
        setOntologyNodes(prev => prev.map((n, i) => i === index ? { ...n, loading: false } : n));
      }
    } else {
      setOntologyNodes(prev => prev.map((n, i) => i === index ? { ...n, expanded: true } : n));
    }
  };

  const filteredGraphTerms = (terms: Entity[]) =>
    searchQuery.trim()
      ? terms.filter(t => entityDisplayName(t).toLowerCase().includes(searchQuery.toLowerCase()))
      : terms;

  const filteredOntologyTerms = (terms: OntologyTerm[]) =>
    searchQuery.trim()
      ? terms.filter(t => t.display_name.toLowerCase().includes(searchQuery.toLowerCase()))
      : terms;

  return (
    <div className="h-full flex flex-col">
      {/* Header */}
      <div className="p-3 border-b border-[var(--border)] space-y-2">
        <div className="flex items-center justify-between">
          <span className="text-xs font-semibold text-[var(--text-muted)] uppercase tracking-wider">Glossaries</span>
          {onCreateGlossary && (
            <button
              onClick={onCreateGlossary}
              className="p-1 rounded hover:bg-[var(--bg-card)] text-[var(--text-muted)] hover:text-[var(--text-primary)]"
              title="Create glossary"
            >
              <Plus size={14} />
            </button>
          )}
        </div>
        <div className="relative">
          <Search size={14} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-[var(--text-muted)]" />
          <input
            type="text"
            value={searchQuery}
            onChange={e => setSearchQuery(e.target.value)}
            placeholder="Search terms..."
            className="w-full pl-8 pr-3 py-1.5 rounded border border-[var(--border)] bg-[var(--bg-card)] text-xs text-[var(--text-primary)] placeholder:text-[var(--text-muted)] outline-none focus:ring-1 focus:ring-blue-500/40"
          />
        </div>
      </div>

      {/* Tree */}
      <div className="flex-1 overflow-y-auto p-2">
        {loading && (
          <div className="animate-pulse space-y-2 p-2">
            <div className="h-4 bg-[var(--bg-card)] rounded w-3/4" />
            <div className="h-4 bg-[var(--bg-card)] rounded w-1/2" />
          </div>
        )}

        {!loading && graphNodes.length === 0 && ontologyNodes.length === 0 && (
          <div className="text-xs text-[var(--text-muted)] p-2">No glossaries found</div>
        )}

        {/* ── Graph-extracted glossaries (read-only) ── */}
        {graphNodes.map((g, i) => (
          <div key={g.glossary.canonical_id}>
            <div className="flex items-center group">
              <button
                onClick={() => toggleGraphGlossary(i)}
                className={`flex-1 flex items-center gap-1.5 px-2 py-1.5 rounded text-xs font-medium hover:bg-[var(--bg-card)] ${
                  selectedId === g.glossary.canonical_id ? 'bg-[var(--bg-card)] text-[var(--text-primary)]' : 'text-[var(--text-primary)]'
                }`}
              >
                {g.expanded ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
                <BookOpen size={12} className="text-[var(--text-muted)] shrink-0" />
                <span
                  className="truncate"
                  onClick={e => { e.stopPropagation(); onSelect({ type: 'glossary', id: g.glossary.canonical_id, glossaryId: g.glossary.canonical_id, source: 'graph' }); }}
                >
                  {entityDisplayName(g.glossary)}
                </span>
                {g.glossary.properties?.term_count != null && (
                  <span className="ml-auto text-[var(--text-muted)]">{String(g.glossary.properties.term_count)}</span>
                )}
              </button>
              <button
                onClick={() => handleImport(g.glossary.canonical_id)}
                disabled={importing === g.glossary.canonical_id}
                className="hidden group-hover:flex items-center gap-1 mr-1 px-1.5 py-0.5 rounded text-[10px] text-blue-400 hover:bg-blue-500/10"
                title="Import into editor"
              >
                <Download size={10} />
                {importing === g.glossary.canonical_id ? 'Importing…' : 'Import'}
              </button>
            </div>

            {g.loading && (
              <div className="pl-7 py-1 text-xs text-[var(--text-muted)] animate-pulse">Loading...</div>
            )}

            {g.expanded && (
              <>
                {g.categories.map(cat => (
                  <button
                    key={cat.canonical_id}
                    onClick={() => onSelect({ type: 'category', id: cat.canonical_id, glossaryId: g.glossary.canonical_id, source: 'graph' })}
                    className={`w-full flex items-center gap-1.5 pl-6 pr-2 py-1 rounded text-xs hover:bg-[var(--bg-card)] ${
                      selectedId === cat.canonical_id ? 'bg-[var(--bg-card)] text-[var(--text-primary)]' : 'text-[var(--text-secondary)]'
                    }`}
                  >
                    <FolderOpen size={11} className="text-[var(--text-muted)] shrink-0" />
                    <span className="truncate">{entityDisplayName(cat)}</span>
                  </button>
                ))}
                {filteredGraphTerms(g.terms).map(term => (
                  <button
                    key={term.canonical_id}
                    onClick={() => onSelect({ type: 'term', id: term.canonical_id, glossaryId: g.glossary.canonical_id, source: 'graph' })}
                    className={`w-full text-left flex items-center gap-1.5 pl-7 pr-2 py-1 rounded text-xs hover:bg-[var(--bg-card)] ${
                      selectedId === term.canonical_id ? 'bg-[var(--bg-card)] text-[var(--text-primary)]' : 'text-[var(--text-secondary)]'
                    }`}
                  >
                    <Tag size={10} className="text-[var(--text-muted)] shrink-0" />
                    <span className="truncate">{entityDisplayName(term)}</span>
                  </button>
                ))}
                {searchQuery && filteredGraphTerms(g.terms).length === 0 && g.terms.length > 0 && (
                  <div className="pl-7 py-1 text-xs text-[var(--text-muted)]">No matching terms</div>
                )}
              </>
            )}
          </div>
        ))}

        {/* ── User-created ontology glossaries (editable) ── */}
        {ontologyNodes.length > 0 && (
          <>
            {graphNodes.length > 0 && (
              <div className="px-2 py-1.5 mt-1 border-t border-[var(--border)]">
                <span className="text-[10px] font-semibold text-[var(--text-muted)] uppercase tracking-wider">User-created</span>
              </div>
            )}
            {ontologyNodes.map((g, i) => (
              <div key={g.glossary.id}>
                <div className="flex items-center group">
                  <button
                    onClick={() => toggleOntologyGlossary(i)}
                    className={`flex-1 flex items-center gap-1.5 px-2 py-1.5 rounded text-xs font-medium hover:bg-[var(--bg-card)] ${
                      selectedId === g.glossary.id ? 'bg-[var(--bg-card)] text-[var(--text-primary)]' : 'text-[var(--text-primary)]'
                    }`}
                  >
                    {g.expanded ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
                    <BookOpen size={12} className="text-blue-400 shrink-0" />
                    <span
                      className="truncate"
                      onClick={e => { e.stopPropagation(); onSelect({ type: 'glossary', id: g.glossary.id, glossaryId: g.glossary.id, source: 'ontology' }); }}
                    >
                      {g.glossary.display_name}
                    </span>
                  </button>
                  {/* Create buttons visible on hover — only for ontology glossaries */}
                  <div className="hidden group-hover:flex items-center gap-0.5 mr-1">
                    {onCreateCategory && (
                      <button
                        onClick={() => onCreateCategory(g.glossary.id)}
                        className="p-0.5 rounded hover:bg-[var(--bg-card)] text-[var(--text-muted)]"
                        title="Add category"
                      >
                        <FolderOpen size={10} />
                      </button>
                    )}
                    {onCreateTerm && (
                      <button
                        onClick={() => onCreateTerm(g.glossary.id)}
                        className="p-0.5 rounded hover:bg-[var(--bg-card)] text-[var(--text-muted)]"
                        title="Add term"
                      >
                        <Plus size={10} />
                      </button>
                    )}
                  </div>
                </div>

                {g.loading && (
                  <div className="pl-7 py-1 text-xs text-[var(--text-muted)] animate-pulse">Loading...</div>
                )}

                {g.expanded && (
                  <>
                    {g.categories.map(cat => (
                      <div key={cat.id}>
                        <div className="flex items-center group/cat">
                          <button
                            onClick={() => onSelect({ type: 'category', id: cat.id, glossaryId: g.glossary.id, source: 'ontology' })}
                            className={`flex-1 flex items-center gap-1.5 pl-6 pr-2 py-1 rounded text-xs hover:bg-[var(--bg-card)] ${
                              selectedId === cat.id ? 'bg-[var(--bg-card)] text-[var(--text-primary)]' : 'text-[var(--text-secondary)]'
                            }`}
                          >
                            <FolderOpen size={11} className="text-[var(--text-muted)] shrink-0" />
                            <span className="truncate">{cat.display_name}</span>
                            <SyncStatusBadge status={cat.sync_status} />
                          </button>
                          <div className="hidden group-hover/cat:flex items-center gap-0.5 mr-1">
                          {onMoveCategory && (
                            <button
                              onClick={() => onMoveCategory(cat.id, g.glossary.id, cat.parent_category_id ?? null)}
                              className="p-0.5 rounded hover:bg-[var(--bg-card)] text-[var(--text-muted)]"
                              title="Move category"
                            >
                              <MoveRight size={10} />
                            </button>
                          )}
                          {onCreateTerm && (
                            <button
                              onClick={() => onCreateTerm(g.glossary.id, cat.id)}
                              className="p-0.5 rounded hover:bg-[var(--bg-card)] text-[var(--text-muted)]"
                              title="Add term in category"
                            >
                              <Plus size={10} />
                            </button>
                          )}
                          </div>
                        </div>
                        {/* Terms in this category */}
                        {filteredOntologyTerms(g.terms.filter(t => t.category_id === cat.id)).map(term => (
                          <button
                            key={term.id}
                            onClick={() => onSelect({ type: 'term', id: term.id, glossaryId: g.glossary.id, source: 'ontology' })}
                            className={`w-full text-left flex items-center gap-1.5 pl-10 pr-2 py-1 rounded text-xs hover:bg-[var(--bg-card)] ${
                              selectedId === term.id ? 'bg-[var(--bg-card)] text-[var(--text-primary)]' : 'text-[var(--text-secondary)]'
                            }`}
                          >
                            <Tag size={10} className="text-[var(--text-muted)] shrink-0" />
                            <span className="truncate">{term.display_name}</span>
                            <SyncStatusBadge status={term.sync_status} />
                          </button>
                        ))}
                      </div>
                    ))}
                    {/* Uncategorized terms */}
                    {filteredOntologyTerms(g.terms.filter(t => !t.category_id)).map(term => (
                      <button
                        key={term.id}
                        onClick={() => onSelect({ type: 'term', id: term.id, glossaryId: g.glossary.id, source: 'ontology' })}
                        className={`w-full text-left flex items-center gap-1.5 pl-7 pr-2 py-1 rounded text-xs hover:bg-[var(--bg-card)] ${
                          selectedId === term.id ? 'bg-[var(--bg-card)] text-[var(--text-primary)]' : 'text-[var(--text-secondary)]'
                        }`}
                      >
                        <Tag size={10} className="text-[var(--text-muted)] shrink-0" />
                        <span className="truncate">{term.display_name}</span>
                        <SyncStatusBadge status={term.sync_status} />
                      </button>
                    ))}
                    {g.terms.length === 0 && g.categories.length === 0 && (
                      <div className="pl-7 py-1 text-xs text-[var(--text-muted)]">Empty — add a term or category</div>
                    )}
                  </>
                )}
              </div>
            ))}
          </>
        )}
      </div>
    </div>
  );
}
