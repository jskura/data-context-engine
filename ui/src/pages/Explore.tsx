import { useState, useEffect, useCallback } from 'react';
import { search } from '../api/search.ts';
import { getEntities } from '../api/entities.ts';
import { getLayerEntityTypes } from '../api/layers.ts';
import { getStatistics } from '../api/statistics.ts';
import { useEntityDetail } from '../hooks/useEntityDetail.ts';
import SearchBar from '../components/shared/SearchBar.tsx';
import DataTable, { type Column } from '../components/shared/DataTable.tsx';
import LayerBadge from '../components/shared/LayerBadge.tsx';
import { entityTypeToLayer, LAYER_COLORS, entitySubtitle } from '../lib/colors.ts';
import type { SearchResults, GraphStats } from '../api/types.ts';

function timeAgo(dateStr: string): string {
  const diff = Date.now() - new Date(dateStr).getTime();
  const mins = Math.floor(diff / 60000);
  if (mins < 60) return `${mins}m ago`;
  const hours = Math.floor(mins / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.floor(hours / 24);
  return `${days}d ago`;
}

export default function Explore() {
  const { open: openEntity } = useEntityDetail();
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<SearchResults | null>(null);
  const [loading, setLoading] = useState(false);
  const [offset, setOffset] = useState(0);
  const [selectedTypes, setSelectedTypes] = useState<string[]>([]);
  const [selectedSources, setSelectedSources] = useState<string[]>([]);
  const [layerTypes, setLayerTypes] = useState<Record<string, string[]>>({});
  const [stats, setStats] = useState<GraphStats | null>(null);

  useEffect(() => {
    getLayerEntityTypes().then(setLayerTypes).catch(() => {});
    getStatistics().then(setStats).catch(() => {});
  }, []);

  const doSearch = useCallback(() => {
    const hasFilters = selectedTypes.length > 0 || selectedSources.length > 0;
    if (!query && !hasFilters) {
      setResults(null);
      return;
    }
    setLoading(true);

    if (query) {
      // Text search with optional type filter
      search({
        q: query,
        entity_types: selectedTypes.length > 0 ? selectedTypes : undefined,
        fuzzy: true,
        limit: 25,
        offset,
      })
        .then(setResults)
        .catch(() => setResults(null))
        .finally(() => setLoading(false));
    } else {
      // Browse by filters only (no search query)
      getEntities({
        entity_type: selectedTypes.length > 0 ? selectedTypes : undefined,
        source_system: selectedSources.length > 0 ? selectedSources : undefined,
        limit: 25,
        offset,
      })
        .then((data) => {
          // Convert PaginatedEntities to SearchResults format
          setResults({
            query: '',
            results: data.entities.map(e => ({
              entity: e,
              score: 1.0,
              matched_fields: [],
            })),
            total: data.total,
            took_ms: 0,
          });
        })
        .catch(() => setResults(null))
        .finally(() => setLoading(false));
    }
  }, [query, selectedTypes, selectedSources, offset]);

  useEffect(() => {
    doSearch();
  }, [doSearch]);

  const handleSearch = useCallback((q: string) => {
    setQuery(q);
    setOffset(0);
  }, []);

  const toggleType = (t: string) => {
    setSelectedTypes(prev =>
      prev.includes(t) ? prev.filter(x => x !== t) : [...prev, t]
    );
    setOffset(0);
  };

  const toggleSource = (s: string) => {
    setSelectedSources(prev =>
      prev.includes(s) ? prev.filter(x => x !== s) : [...prev, s]
    );
    setOffset(0);
  };

  const clearFilters = () => {
    setSelectedTypes([]);
    setSelectedSources([]);
    setOffset(0);
  };

  const columns: Column[] = [
    {
      key: 'name',
      label: 'Name',
      sortable: true,
      render: (_, row) => {
        const entity = row.entity as Record<string, unknown>;
        const subtitle = entitySubtitle(
          String(entity.canonical_id || ''),
          String(entity.source_system || ''),
          String(entity.entity_type || ''),
          (entity.properties as Record<string, unknown>) || {},
        );
        return (
          <div>
            <span className="font-mono text-blue-500 cursor-pointer hover:underline">
              {String(entity.name)}
            </span>
            {subtitle && (
              <div className="text-xs text-[var(--text-muted)] mt-0.5">{subtitle}</div>
            )}
          </div>
        );
      },
    },
    {
      key: 'type',
      label: 'Type',
      render: (_, row) => {
        const entity = row.entity as Record<string, unknown>;
        return <LayerBadge entityType={String(entity.entity_type)} />;
      },
    },
    {
      key: 'source',
      label: 'Source',
      render: (_, row) => {
        const entity = row.entity as Record<string, unknown>;
        return <span className="text-[var(--text-secondary)]">{String(entity.source_system)}</span>;
      },
    },
    {
      key: 'extracted_at',
      label: 'Extracted',
      sortable: true,
      render: (_, row) => {
        const entity = row.entity as Record<string, unknown>;
        const at = entity.extracted_at;
        return (
          <span className="text-[var(--text-muted)] text-xs">
            {at ? timeAgo(String(at)) : '—'}
          </span>
        );
      },
    },
  ];

  const tableData = results?.results.map(r => ({
    entity: r.entity,
    name: r.entity.name,
    type: r.entity.entity_type,
    source: r.entity.source_system,
    extracted_at: r.entity.extracted_at,
    score: r.score,
  })) || [];

  const sourceSystems = stats ? Object.keys(stats.source_system_counts) : [];

  // Group entity types by layer
  const layerGroups = Object.entries(layerTypes).map(([layer, types]) => ({
    layer,
    types,
    color: LAYER_COLORS[layer] || '#64748B',
  }));

  return (
    <div className="flex h-full">
      {/* Filter Sidebar */}
      <aside className="w-60 border-r border-[var(--border)] bg-[var(--bg-surface)] p-4 overflow-y-auto shrink-0">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-sm font-medium text-[var(--text-primary)]">Filters</h3>
          {(selectedTypes.length > 0 || selectedSources.length > 0) && (
            <button onClick={clearFilters} className="text-xs text-blue-500 hover:underline">
              Clear all
            </button>
          )}
        </div>

        {/* Entity types by layer */}
        {layerGroups.length > 0 ? (
          layerGroups.map(g => (
            <div key={g.layer} className="mb-3">
              <div className="flex items-center gap-1.5 mb-1">
                <span className="w-2 h-2 rounded-sm" style={{ backgroundColor: g.color }} />
                <span className="text-xs font-medium text-[var(--text-muted)] uppercase">{g.layer}</span>
              </div>
              {g.types.map(t => (
                <label key={t} className="flex items-center gap-2 py-0.5 text-sm text-[var(--text-secondary)] cursor-pointer hover:text-[var(--text-primary)]">
                  <input
                    type="checkbox"
                    checked={selectedTypes.includes(t)}
                    onChange={() => toggleType(t)}
                    className="rounded border-[var(--border)]"
                  />
                  {t}
                </label>
              ))}
            </div>
          ))
        ) : (
          <div className="text-xs text-[var(--text-muted)]">Loading entity types...</div>
        )}

        {/* Source systems */}
        {sourceSystems.length > 0 && (
          <div className="mt-4 pt-4 border-t border-[var(--border)]">
            <span className="text-xs font-medium text-[var(--text-muted)] uppercase">Sources</span>
            {sourceSystems.map(s => (
              <label key={s} className="flex items-center gap-2 py-0.5 text-sm text-[var(--text-secondary)] cursor-pointer hover:text-[var(--text-primary)]">
                <input
                  type="checkbox"
                  checked={selectedSources.includes(s)}
                  onChange={() => toggleSource(s)}
                  className="rounded border-[var(--border)]"
                />
                {s}
              </label>
            ))}
          </div>
        )}
      </aside>

      {/* Main content */}
      <div className="flex-1 p-6 overflow-y-auto">
        <div className="max-w-5xl mx-auto space-y-4">
          <h1 className="text-2xl font-bold text-[var(--text-primary)]">Explore Entities</h1>

          <SearchBar
            onSearch={handleSearch}
            placeholder="Search entities by name..."
            debounceMs={300}
          />

          {loading && (
            <div className="text-sm text-[var(--text-muted)]">Searching...</div>
          )}

          {!query && !loading && (
            <div className="text-center py-12">
              <p className="text-[var(--text-muted)]">
                {stats?.total_entities?.toLocaleString() ?? '...'} entities in the graph
              </p>
              <p className="text-sm text-[var(--text-muted)] mt-1">
                Search for entities or browse using filters
              </p>
            </div>
          )}

          {results && (
            <>
              <div className="text-sm text-[var(--text-muted)]">
                {results.total} results ({results.took_ms}ms)
              </div>
              <DataTable
                columns={columns}
                data={tableData}
                onRowClick={(row) => {
                  const entity = row.entity as Record<string, unknown>;
                  openEntity(String(entity.canonical_id));
                }}
                pagination={results.total > 25 ? {
                  total: results.total,
                  offset,
                  limit: 25,
                  onPageChange: setOffset,
                } : undefined}
              />
            </>
          )}
        </div>
      </div>
    </div>
  );
}
