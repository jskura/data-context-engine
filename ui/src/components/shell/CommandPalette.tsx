import { useState, useEffect, useRef, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { Command } from 'cmdk';
import { Search, FileText, ArrowRight, UserCircle } from 'lucide-react';
import { search } from '../../api/search.ts';
import { useEntityDetail } from '../../hooks/useEntityDetail.ts';
import { useRole } from '../../hooks/useRole.ts';
import { NAV_ITEMS, ROLES } from '../../lib/constants.ts';
import { entitySubtitle } from '../../lib/colors.ts';
import type { UserRole } from '../../api/types.ts';

interface FastResult {
  canonical_id: string;
  name: string;
  entity_type: string;
  subtitle: string;
  score?: number;
}

export default function CommandPalette() {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<FastResult[]>([]);
  const [loading, setLoading] = useState(false);
  const navigate = useNavigate();
  const { open: openEntity } = useEntityDetail();
  const { setRole } = useRole();
  const debounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  // Cmd+K / Ctrl+K toggle
  useEffect(() => {
    function handleKey(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key === 'k') {
        e.preventDefault();
        setOpen(o => !o);
      }
    }
    window.addEventListener('keydown', handleKey);
    return () => window.removeEventListener('keydown', handleKey);
  }, []);

  const doSearch = useCallback((q: string) => {
    if (!q || q.startsWith('>') || q.startsWith('@')) {
      setResults([]);
      return;
    }
    setLoading(true);
    search({ q, fuzzy: true, limit: 10 })
      .then((data) => {
        setResults(data.results?.map(r => ({
          canonical_id: r.entity.canonical_id,
          name: r.entity.name,
          entity_type: r.entity.entity_type,
          subtitle: entitySubtitle(r.entity.canonical_id, r.entity.source_system, r.entity.entity_type, r.entity.properties),
          score: r.score,
        })) || []);
      })
      .catch(() => setResults([]))
      .finally(() => setLoading(false));
  }, []);

  const handleChange = (value: string) => {
    setQuery(value);
    if (debounceRef.current) clearTimeout(debounceRef.current);
    debounceRef.current = setTimeout(() => doSearch(value), 200);
  };

  const handleClose = () => {
    setOpen(false);
    setQuery('');
    setResults([]);
  };

  const isNavMode = query.startsWith('>');
  const isRoleMode = query.startsWith('@');
  const navFilter = query.slice(1).toLowerCase();
  const allNavItems = NAV_ITEMS.flatMap(g => g.items).filter(i => i.enabled);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center pt-[20vh]" onClick={handleClose}>
      <div className="fixed inset-0 bg-black/50" />
      <div
        className="relative w-full max-w-[640px] rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] shadow-2xl overflow-hidden"
        onClick={e => e.stopPropagation()}
      >
        <Command shouldFilter={false}>
          <div className="flex items-center gap-2 border-b border-[var(--border)] px-4">
            <Search size={16} className="text-[var(--text-muted)]" />
            <Command.Input
              value={query}
              onValueChange={handleChange}
              placeholder="Search entities... (> pages, @ roles)"
              className="flex-1 bg-transparent py-3 text-sm text-[var(--text-primary)] placeholder:text-[var(--text-muted)] outline-none"
              autoFocus
            />
            <kbd className="text-[10px] px-1.5 py-0.5 rounded border border-[var(--border)] text-[var(--text-muted)]">
              esc
            </kbd>
          </div>
          <Command.List className="max-h-80 overflow-y-auto p-2">
            {loading && (
              <Command.Loading>
                <div className="px-3 py-2 text-sm text-[var(--text-muted)]">Searching...</div>
              </Command.Loading>
            )}

            {isNavMode && (
              <Command.Group heading="Pages">
                {allNavItems
                  .filter(i => i.label.toLowerCase().includes(navFilter))
                  .map(item => (
                    <Command.Item
                      key={item.path}
                      onSelect={() => { navigate(item.path); handleClose(); }}
                      className="flex items-center gap-2 px-3 py-2 rounded-lg text-sm cursor-pointer text-[var(--text-primary)] hover:bg-[var(--bg-card)] data-[selected=true]:bg-[var(--bg-card)]"
                    >
                      <ArrowRight size={14} />
                      {item.label}
                    </Command.Item>
                  ))}
              </Command.Group>
            )}

            {isRoleMode && (
              <Command.Group heading="Switch Role">
                {ROLES
                  .filter(r => r.label.toLowerCase().includes(navFilter))
                  .map(r => (
                    <Command.Item
                      key={r.value}
                      onSelect={() => { setRole(r.value as UserRole); handleClose(); }}
                      className="flex items-center gap-2 px-3 py-2 rounded-lg text-sm cursor-pointer text-[var(--text-primary)] hover:bg-[var(--bg-card)] data-[selected=true]:bg-[var(--bg-card)]"
                    >
                      <UserCircle size={14} />
                      {r.label}
                    </Command.Item>
                  ))}
              </Command.Group>
            )}

            {!isNavMode && !isRoleMode && results.length > 0 && (
              <Command.Group heading="Entities">
                {results.map(r => (
                  <Command.Item
                    key={r.canonical_id}
                    onSelect={() => { openEntity(r.canonical_id); handleClose(); }}
                    className="flex items-center gap-2 px-3 py-2 rounded-lg cursor-pointer text-[var(--text-primary)] hover:bg-[var(--bg-card)] data-[selected=true]:bg-[var(--bg-card)]"
                  >
                    <FileText size={14} className="text-[var(--text-muted)] shrink-0" />
                    <div className="min-w-0 flex-1">
                      <span className="text-sm font-mono truncate block">{r.name}</span>
                      <span className="text-[11px] text-[var(--text-muted)] truncate block">{r.subtitle}</span>
                    </div>
                    <span className="text-[var(--text-muted)] text-xs shrink-0">{r.entity_type}</span>
                  </Command.Item>
                ))}
              </Command.Group>
            )}

            {!isNavMode && !isRoleMode && !loading && query && results.length === 0 && (
              <Command.Empty>
                <div className="px-3 py-6 text-center text-sm text-[var(--text-muted)]">
                  No results found for "{query}"
                </div>
              </Command.Empty>
            )}

            {!query && (
              <div className="px-3 py-4 text-sm text-[var(--text-muted)]">
                <p>Type to search entities</p>
                <p className="mt-1">
                  <kbd className="font-mono bg-[var(--bg-card)] px-1 rounded">&gt;</kbd> Navigate pages
                  {' '}
                  <kbd className="font-mono bg-[var(--bg-card)] px-1 rounded">@</kbd> Switch role
                </p>
              </div>
            )}
          </Command.List>
        </Command>
      </div>
    </div>
  );
}
