import { useState, useEffect, useCallback } from 'react';
import { ChevronDown, ChevronRight, BookOpen, FolderOpen, Search, Plus } from 'lucide-react';
import { listGlossaries, listCategories, listTerms } from '../../api/ontology.ts';
import type { OntologyGlossary, OntologyCategory, OntologyTerm } from '../../api/types.ts';
import SyncStatusBadge from './SyncStatusBadge.tsx';

export type SelectedItem = {
  type: 'glossary' | 'category' | 'term';
  id: string;
  glossaryId: string;
};

interface GlossaryTreeNavProps {
  onSelect: (item: SelectedItem) => void;
  selectedId?: string;
  refreshKey?: number;
  onCreateGlossary?: () => void;
  onCreateCategory?: (glossaryId: string) => void;
  onCreateTerm?: (glossaryId: string, categoryId?: string) => void;
}

interface GlossaryNode {
  glossary: OntologyGlossary;
  categories: OntologyCategory[];
  terms: OntologyTerm[];
  expanded: boolean;
  loading: boolean;
}

export default function GlossaryTreeNav({
  onSelect, selectedId, refreshKey, onCreateGlossary, onCreateCategory, onCreateTerm,
}: GlossaryTreeNavProps) {
  const [glossaries, setGlossaries] = useState<GlossaryNode[]>([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [searchResults, setSearchResults] = useState<OntologyTerm[] | null>(null);
  const [loading, setLoading] = useState(true);

  const loadGlossaries = useCallback(() => {
    setLoading(true);
    listGlossaries()
      .then(res => {
        setGlossaries(res.items.map(g => ({
          glossary: g,
          categories: [],
          terms: [],
          expanded: false,
          loading: false,
        })));
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => { loadGlossaries(); }, [loadGlossaries, refreshKey]);

  const toggleGlossary = async (index: number) => {
    const g = glossaries[index];
    if (g.expanded) {
      setGlossaries(prev => prev.map((n, i) => i === index ? { ...n, expanded: false } : n));
      return;
    }
    if (g.categories.length === 0 && g.terms.length === 0) {
      setGlossaries(prev => prev.map((n, i) => i === index ? { ...n, loading: true } : n));
      try {
        const [catRes, termRes] = await Promise.all([
          listCategories(g.glossary.id),
          listTerms(g.glossary.id),
        ]);
        setGlossaries(prev => prev.map((n, i) =>
          i === index ? { ...n, categories: catRes.items, terms: termRes.items, expanded: true, loading: false } : n
        ));
      } catch {
        setGlossaries(prev => prev.map((n, i) => i === index ? { ...n, loading: false } : n));
      }
    } else {
      setGlossaries(prev => prev.map((n, i) => i === index ? { ...n, expanded: true } : n));
    }
  };

  // Debounced search across all glossaries
  useEffect(() => {
    if (!searchQuery.trim()) {
      setSearchResults(null);
      return;
    }
    const timer = setTimeout(async () => {
      try {
        const results: OntologyTerm[] = [];
        const gRes = await listGlossaries();
        for (const g of gRes.items.slice(0, 5)) {
          const tRes = await listTerms(g.id, { name_contains: searchQuery, limit: 10 });
          results.push(...tRes.items);
        }
        setSearchResults(results);
      } catch {
        setSearchResults([]);
      }
    }, 300);
    return () => clearTimeout(timer);
  }, [searchQuery]);

  // Group terms by category for display
  const getUncategorizedTerms = (node: GlossaryNode) =>
    node.terms.filter(t => !t.category_id);

  const getTermsInCategory = (node: GlossaryNode, catId: string) =>
    node.terms.filter(t => t.category_id === catId);

  return (
    <div className="h-full flex flex-col">
      {/* Header with search + create */}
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

      {/* Tree content */}
      <div className="flex-1 overflow-y-auto p-2">
        {loading && (
          <div className="animate-pulse space-y-2 p-2">
            <div className="h-4 bg-[var(--bg-card)] rounded w-3/4" />
            <div className="h-4 bg-[var(--bg-card)] rounded w-1/2" />
          </div>
        )}

        {/* Search results */}
        {searchResults ? (
          searchResults.length === 0 ? (
            <div className="text-xs text-[var(--text-muted)] p-2">No matching terms</div>
          ) : (
            searchResults.map(term => (
              <button
                key={term.id}
                onClick={() => onSelect({ type: 'term', id: term.id, glossaryId: term.glossary_id })}
                className={`w-full text-left px-3 py-1.5 rounded text-xs hover:bg-[var(--bg-card)] ${
                  selectedId === term.id ? 'bg-[var(--bg-card)] text-[var(--text-primary)]' : 'text-[var(--text-secondary)]'
                }`}
              >
                <div>{term.display_name}</div>
                <div className="text-[10px] text-[var(--text-muted)]">{term.glossary_id}</div>
              </button>
            ))
          )
        ) : (
          /* Glossary tree */
          glossaries.map((g, i) => (
            <div key={g.glossary.id}>
              {/* Glossary row */}
              <div className="flex items-center group">
                <button
                  onClick={() => toggleGlossary(i)}
                  className={`flex-1 flex items-center gap-1.5 px-2 py-1.5 rounded text-xs font-medium hover:bg-[var(--bg-card)] ${
                    selectedId === g.glossary.id ? 'bg-[var(--bg-card)] text-[var(--text-primary)]' : 'text-[var(--text-primary)]'
                  }`}
                >
                  {g.expanded ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
                  <BookOpen size={12} className="text-[var(--text-muted)]" />
                  <span className="truncate" onClick={e => { e.stopPropagation(); onSelect({ type: 'glossary', id: g.glossary.id, glossaryId: g.glossary.id }); }}>
                    {g.glossary.display_name}
                  </span>
                  {g.glossary.term_count != null && (
                    <span className="ml-auto text-[var(--text-muted)]">{g.glossary.term_count}</span>
                  )}
                </button>
                {/* Create buttons on hover */}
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

              {/* Expanded: categories then uncategorized terms */}
              {g.expanded && (
                <>
                  {g.categories.map(cat => (
                    <div key={cat.id}>
                      <button
                        onClick={() => onSelect({ type: 'category', id: cat.id, glossaryId: g.glossary.id })}
                        className={`w-full flex items-center gap-1.5 pl-6 pr-2 py-1 rounded text-xs hover:bg-[var(--bg-card)] ${
                          selectedId === cat.id ? 'bg-[var(--bg-card)] text-[var(--text-primary)]' : 'text-[var(--text-secondary)]'
                        }`}
                      >
                        <FolderOpen size={11} className="text-[var(--text-muted)] shrink-0" />
                        <span className="truncate">{cat.display_name}</span>
                        <SyncStatusBadge status={cat.sync_status} />
                      </button>
                      {/* Terms in category */}
                      {getTermsInCategory(g, cat.id).map(term => (
                        <button
                          key={term.id}
                          onClick={() => onSelect({ type: 'term', id: term.id, glossaryId: g.glossary.id })}
                          className={`w-full text-left pl-10 pr-2 py-1 rounded text-xs hover:bg-[var(--bg-card)] ${
                            selectedId === term.id ? 'bg-[var(--bg-card)] text-[var(--text-primary)]' : 'text-[var(--text-secondary)]'
                          }`}
                        >
                          <span className="flex items-center gap-1.5">
                            <span className="truncate">{term.display_name}</span>
                            <SyncStatusBadge status={term.sync_status} />
                          </span>
                        </button>
                      ))}
                    </div>
                  ))}

                  {/* Uncategorized terms */}
                  {getUncategorizedTerms(g).map(term => (
                    <button
                      key={term.id}
                      onClick={() => onSelect({ type: 'term', id: term.id, glossaryId: g.glossary.id })}
                      className={`w-full text-left pl-7 pr-2 py-1 rounded text-xs hover:bg-[var(--bg-card)] ${
                        selectedId === term.id ? 'bg-[var(--bg-card)] text-[var(--text-primary)]' : 'text-[var(--text-secondary)]'
                      }`}
                    >
                      <span className="flex items-center gap-1.5">
                        <span className="truncate">{term.display_name}</span>
                        <SyncStatusBadge status={term.sync_status} />
                      </span>
                    </button>
                  ))}
                </>
              )}
            </div>
          ))
        )}
      </div>
    </div>
  );
}
