import { useState, useRef, useEffect, useCallback } from 'react';
import { Search, X } from 'lucide-react';
import { search } from '../../api/search.ts';
import LayerBadge from './LayerBadge.tsx';
import { entitySubtitle } from '../../lib/colors.ts';

interface PickerResult {
  entity_id: string;
  name: string;
  entity_type: string;
  subtitle: string;
}

interface EntityPickerProps {
  onSelect: (id: string, name: string) => void;
  onClear?: () => void;
  placeholder?: string;
  value?: string;
}

export default function EntityPicker({ onSelect, onClear, placeholder = 'Search entities...', value }: EntityPickerProps) {
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<PickerResult[]>([]);
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [display, setDisplay] = useState(value || '');
  const debounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const containerRef = useRef<HTMLDivElement>(null);

  const doSearch = useCallback((q: string) => {
    if (!q.trim()) {
      setResults([]);
      setOpen(false);
      return;
    }
    setLoading(true);
    search({ q, fuzzy: true, limit: 10 })
      .then(res => {
        setResults(res.results.map(r => ({
          entity_id: r.entity.canonical_id,
          name: r.entity.name,
          entity_type: r.entity.entity_type,
          subtitle: entitySubtitle(r.entity.canonical_id, r.entity.source_system, r.entity.entity_type, r.entity.properties),
        })));
        setOpen(true);
      })
      .catch(() => setResults([]))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    if (debounceRef.current) clearTimeout(debounceRef.current);
    debounceRef.current = setTimeout(() => doSearch(query), 200);
    return () => { if (debounceRef.current) clearTimeout(debounceRef.current); };
  }, [query, doSearch]);

  useEffect(() => {
    function handleClickOutside(e: MouseEvent) {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    }
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const handleSelect = (result: PickerResult) => {
    setDisplay(result.name);
    setQuery('');
    setOpen(false);
    onSelect(result.entity_id, result.name);
  };

  const handleClear = () => {
    setDisplay('');
    setQuery('');
    setResults([]);
    setOpen(false);
    onClear?.();
  };

  return (
    <div ref={containerRef} className="relative">
      <div className="relative">
        <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-[var(--text-muted)]" />
        <input
          type="text"
          value={display || query}
          onChange={e => {
            setDisplay('');
            setQuery(e.target.value);
          }}
          onFocus={() => { if (results.length > 0) setOpen(true); }}
          placeholder={placeholder}
          className="w-full pl-9 pr-8 py-2 rounded-lg border border-[var(--border)] bg-[var(--bg-surface)] text-sm text-[var(--text-primary)] placeholder:text-[var(--text-muted)] outline-none focus:ring-2 focus:ring-blue-500/40"
        />
        {(display || query) && (
          <button
            onClick={handleClear}
            className="absolute right-2 top-1/2 -translate-y-1/2 text-[var(--text-muted)] hover:text-[var(--text-primary)]"
          >
            <X size={14} />
          </button>
        )}
      </div>

      {open && (
        <div className="absolute z-50 w-full mt-1 rounded-lg border border-[var(--border)] bg-[var(--bg-surface)] shadow-lg max-h-64 overflow-y-auto">
          {loading && (
            <div className="px-3 py-2 text-sm text-[var(--text-muted)]">Searching...</div>
          )}
          {!loading && results.length === 0 && query && (
            <div className="px-3 py-2 text-sm text-[var(--text-muted)]">No results found</div>
          )}
          {results.map((r) => (
            <button
              key={r.entity_id}
              onClick={() => handleSelect(r)}
              title={r.entity_id}
              className="w-full px-3 py-1.5 text-left flex items-center gap-2 hover:bg-[var(--bg-card)] group"
            >
              <div className="min-w-0 flex-1">
                <span className="text-sm font-mono text-[var(--text-primary)] truncate block">{r.name}</span>
                <span className="text-[11px] text-[var(--text-muted)] truncate block">{r.subtitle}</span>
              </div>
              <LayerBadge entityType={r.entity_type} />
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
