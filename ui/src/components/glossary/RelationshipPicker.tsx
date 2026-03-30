import { useState, useEffect, useRef } from 'react';
import { Search } from 'lucide-react';
import { listTerms } from '../../api/ontology.ts';
import type { OntologyTerm } from '../../api/types.ts';

interface RelationshipPickerProps {
  glossaryId: string;
  exclude: string[];
  onSelect: (termId: string, termName: string) => void;
  onClose: () => void;
}

export default function RelationshipPicker({ glossaryId, exclude, onSelect, onClose }: RelationshipPickerProps) {
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<OntologyTerm[]>([]);
  const [loading, setLoading] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => { inputRef.current?.focus(); }, []);

  useEffect(() => {
    if (!query.trim()) { setResults([]); return; }
    setLoading(true);
    const timer = setTimeout(async () => {
      try {
        const res = await listTerms(glossaryId, { name_contains: query, limit: 10 });
        setResults(res.items.filter(t => !exclude.includes(t.id)));
      } catch {
        setResults([]);
      } finally {
        setLoading(false);
      }
    }, 300);
    return () => clearTimeout(timer);
  }, [query, glossaryId, exclude]);

  useEffect(() => {
    const handler = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, [onClose]);

  return (
    <div className="border border-[var(--border)] rounded-lg bg-[var(--bg-surface)] shadow-lg p-2 w-64">
      <div className="relative mb-2">
        <Search size={12} className="absolute left-2 top-1/2 -translate-y-1/2 text-[var(--text-muted)]" />
        <input
          ref={inputRef}
          type="text" value={query} onChange={e => setQuery(e.target.value)}
          placeholder="Search terms..."
          className="w-full pl-7 pr-2 py-1 rounded border border-[var(--border)] bg-[var(--bg-card)] text-xs text-[var(--text-primary)] outline-none"
        />
      </div>
      {loading && <div className="text-xs text-[var(--text-muted)] animate-pulse p-1">Searching...</div>}
      {!loading && results.length === 0 && query.trim() && (
        <div className="text-xs text-[var(--text-muted)] p-1">No matches</div>
      )}
      <div className="max-h-40 overflow-y-auto">
        {results.map(t => (
          <button
            key={t.id}
            onClick={() => { onSelect(t.id, t.display_name); onClose(); }}
            className="w-full text-left px-2 py-1 rounded text-xs hover:bg-[var(--bg-card)] text-[var(--text-secondary)]"
          >
            {t.display_name}
          </button>
        ))}
      </div>
    </div>
  );
}
