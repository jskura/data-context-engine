import { useState, useEffect, useRef } from 'react';
import { Search } from 'lucide-react';
import client from '../../api/client.ts';

interface AssetLinkerProps {
  exclude: string[];
  onSelect: (assetId: string, assetName: string) => void;
  onClose: () => void;
}

interface SearchResult {
  name: string;
  entity_id: string;
  entity_type: string;
  source_system: string;
}

export default function AssetLinker({ exclude, onSelect, onClose }: AssetLinkerProps) {
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<SearchResult[]>([]);
  const [loading, setLoading] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => { inputRef.current?.focus(); }, []);

  useEffect(() => {
    if (!query.trim()) { setResults([]); return; }
    setLoading(true);
    const timer = setTimeout(async () => {
      try {
        const { data } = await client.get('/fast/search', {
          params: { q: query, limit: 10 },
        });
        const items = (data.results ?? []) as SearchResult[];
        setResults(items.filter(r => !exclude.includes(r.entity_id)));
      } catch {
        setResults([]);
      } finally {
        setLoading(false);
      }
    }, 300);
    return () => clearTimeout(timer);
  }, [query, exclude]);

  useEffect(() => {
    const handler = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, [onClose]);

  return (
    <div className="border border-[var(--border)] rounded-lg bg-[var(--bg-surface)] shadow-lg p-2 w-72">
      <div className="relative mb-2">
        <Search size={12} className="absolute left-2 top-1/2 -translate-y-1/2 text-[var(--text-muted)]" />
        <input
          ref={inputRef}
          type="text" value={query} onChange={e => setQuery(e.target.value)}
          placeholder="Search tables, views..."
          className="w-full pl-7 pr-2 py-1 rounded border border-[var(--border)] bg-[var(--bg-card)] text-xs text-[var(--text-primary)] outline-none"
        />
      </div>
      {loading && <div className="text-xs text-[var(--text-muted)] animate-pulse p-1">Searching...</div>}
      {!loading && results.length === 0 && query.trim() && (
        <div className="text-xs text-[var(--text-muted)] p-1">No matches</div>
      )}
      <div className="max-h-48 overflow-y-auto">
        {results.map(r => (
          <button
            key={r.entity_id}
            onClick={() => { onSelect(r.entity_id, r.name); onClose(); }}
            className="w-full text-left px-2 py-1.5 rounded text-xs hover:bg-[var(--bg-card)]"
          >
            <div className="text-[var(--text-primary)]">{r.name}</div>
            <div className="text-[10px] text-[var(--text-muted)]">{r.entity_type} &middot; {r.source_system}</div>
          </button>
        ))}
      </div>
    </div>
  );
}
