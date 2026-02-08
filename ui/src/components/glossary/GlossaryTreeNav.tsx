import { useState, useEffect } from 'react';
import { ChevronDown, ChevronRight, BookOpen, Search } from 'lucide-react';
import { getGlossaries, getGlossaryTerms, searchGlossary } from '../../api/glossary.ts';
import type { Entity } from '../../api/types.ts';

/** Prefer display_name from properties over the raw resource name. */
function displayName(entity: Entity): string {
  return String(entity.properties?.display_name || entity.name || entity.canonical_id);
}

interface GlossaryTreeNavProps {
  onTermSelect: (termId: string) => void;
  selectedTermId?: string;
}

interface GlossaryNode {
  entity: Entity;
  terms: Entity[];
  expanded: boolean;
  loading: boolean;
}

export default function GlossaryTreeNav({ onTermSelect, selectedTermId }: GlossaryTreeNavProps) {
  const [glossaries, setGlossaries] = useState<GlossaryNode[]>([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [searchResults, setSearchResults] = useState<Entity[] | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    getGlossaries()
      .then(res => {
        setGlossaries(res.entities.map(e => ({
          entity: e,
          terms: [],
          expanded: false,
          loading: false,
        })));
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  const toggleGlossary = async (index: number) => {
    const g = glossaries[index];
    if (g.expanded) {
      setGlossaries(prev => prev.map((n, i) => i === index ? { ...n, expanded: false } : n));
      return;
    }
    if (g.terms.length === 0) {
      setGlossaries(prev => prev.map((n, i) => i === index ? { ...n, loading: true } : n));
      try {
        const res = await getGlossaryTerms(g.entity.canonical_id);
        setGlossaries(prev => prev.map((n, i) =>
          i === index ? { ...n, terms: res.entities, expanded: true, loading: false } : n
        ));
      } catch {
        setGlossaries(prev => prev.map((n, i) =>
          i === index ? { ...n, loading: false } : n
        ));
      }
    } else {
      setGlossaries(prev => prev.map((n, i) => i === index ? { ...n, expanded: true } : n));
    }
  };

  useEffect(() => {
    if (!searchQuery.trim()) {
      setSearchResults(null);
      return;
    }
    const timer = setTimeout(() => {
      searchGlossary(searchQuery)
        .then(res => setSearchResults(res.entities))
        .catch(() => setSearchResults([]));
    }, 300);
    return () => clearTimeout(timer);
  }, [searchQuery]);

  const displayItems = searchResults ?? null;

  return (
    <div className="h-full flex flex-col">
      <div className="p-3 border-b border-[var(--border)]">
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

      <div className="flex-1 overflow-y-auto p-2">
        {loading && (
          <div className="animate-pulse space-y-2 p-2">
            <div className="h-4 bg-[var(--bg-card)] rounded w-3/4" />
            <div className="h-4 bg-[var(--bg-card)] rounded w-1/2" />
          </div>
        )}

        {displayItems ? (
          displayItems.length === 0 ? (
            <div className="text-xs text-[var(--text-muted)] p-2">No matching terms</div>
          ) : (
            displayItems.map(term => (
              <button
                key={term.canonical_id}
                onClick={() => onTermSelect(term.canonical_id)}
                className={`w-full text-left px-3 py-1.5 rounded text-xs hover:bg-[var(--bg-card)] ${
                  selectedTermId === term.canonical_id
                    ? 'bg-[var(--bg-card)] text-[var(--text-primary)]'
                    : 'text-[var(--text-secondary)]'
                }`}
              >
                {displayName(term)}
              </button>
            ))
          )
        ) : (
          glossaries.map((g, i) => (
            <div key={g.entity.canonical_id}>
              <button
                onClick={() => toggleGlossary(i)}
                className="w-full flex items-center gap-1.5 px-2 py-1.5 rounded text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--bg-card)]"
              >
                {g.expanded ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
                <BookOpen size={12} className="text-[var(--text-muted)]" />
                {displayName(g.entity)}
                {g.terms.length > 0 && (
                  <span className="ml-auto text-[var(--text-muted)]">{g.terms.length}</span>
                )}
              </button>
              {g.loading && (
                <div className="pl-7 py-1 text-xs text-[var(--text-muted)] animate-pulse">Loading...</div>
              )}
              {g.expanded && g.terms.map(term => (
                <button
                  key={term.canonical_id}
                  onClick={() => onTermSelect(term.canonical_id)}
                  className={`w-full text-left pl-7 pr-2 py-1 rounded text-xs hover:bg-[var(--bg-card)] ${
                    selectedTermId === term.canonical_id
                      ? 'bg-[var(--bg-card)] text-[var(--text-primary)]'
                      : 'text-[var(--text-secondary)]'
                  }`}
                >
                  {displayName(term)}
                </button>
              ))}
            </div>
          ))
        )}
      </div>
    </div>
  );
}
