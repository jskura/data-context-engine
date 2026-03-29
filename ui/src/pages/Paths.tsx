import { useState, useCallback, useEffect } from 'react';
import { useSearchParams } from 'react-router-dom';
import { X, Plus } from 'lucide-react';
import { useEntityDetail } from '../hooks/useEntityDetail.ts';
import EntityPicker from '../components/shared/EntityPicker.tsx';
import PathVisualizer from '../components/paths/PathVisualizer.tsx';
import PathScoreBreakdown from '../components/paths/PathScoreBreakdown.tsx';
import SimilarityResults from '../components/paths/SimilarityResults.tsx';
import EntityComparison from '../components/paths/EntityComparison.tsx';
import DuplicatesList from '../components/paths/DuplicatesList.tsx';
import PathFilters from '../components/paths/PathFilters.tsx';
import JoinPathResults from '../components/paths/JoinPathResults.tsx';
import { findPaths, recommendPaths } from '../api/paths.ts';
import { findSimilar, searchByText, compareEntities, findDuplicates } from '../api/similarity.ts';
import { layersToEntityTypes, groupsToRelationshipTypes, ALL_LAYERS, ALL_REL_GROUPS } from '../lib/pathFilters.ts';
import type {
  FindPathsResponse,
  SimilarEntitiesResponse,
  EntityComparisonResponse,
  DuplicatesResponse,
  TextSimilarityResponse,
  SimilarEntity,
  RecommendPathsResponse,
} from '../api/types.ts';

type Tab = 'paths' | 'joinpaths' | 'similarity' | 'duplicates';
type SimMode = 'entity' | 'text';
type SimAlgorithm = 'composite' | 'embedding';
type EmbeddingStrategy = 'hybrid' | 'semantic' | 'structural';

export default function Paths() {
  const { open: openEntity } = useEntityDetail();
  const [tab, setTab] = useState<Tab>('paths');

  // Path Finder state
  const [fromId, setFromId] = useState('');
  const [toId, setToId] = useState('');
  const [algorithm, setAlgorithm] = useState('shortest');
  const [maxHops, setMaxHops] = useState(5);
  const [pathResults, setPathResults] = useState<FindPathsResponse | null>(null);
  const [pathLoading, setPathLoading] = useState(false);
  const [pathError, setPathError] = useState<string | null>(null);

  // Filter state (shared between Path Finder and Join Paths)
  const [enabledLayers, setEnabledLayers] = useState<Set<string>>(() => new Set(ALL_LAYERS));
  const [enabledRelGroups, setEnabledRelGroups] = useState<Set<string>>(() => new Set(ALL_REL_GROUPS));
  const [filtersCollapsed, setFiltersCollapsed] = useState(true);

  // Join Paths state
  const [joinTables, setJoinTables] = useState<{ id: string; name: string }[]>([]);
  const [joinGoal, setJoinGoal] = useState<'shortest' | 'quality' | 'performance'>('shortest');
  const [joinMaxHops, setJoinMaxHops] = useState(5);
  const [joinResults, setJoinResults] = useState<RecommendPathsResponse | null>(null);
  const [joinLoading, setJoinLoading] = useState(false);
  const [joinError, setJoinError] = useState<string | null>(null);

  // Similarity state
  const [simMode, setSimMode] = useState<SimMode>('entity');
  const [simAlgorithm, setSimAlgorithm] = useState<SimAlgorithm>('composite');
  const [embeddingStrategy, setEmbeddingStrategy] = useState<EmbeddingStrategy>('hybrid');
  const [simMinScore, setSimMinScore] = useState(0.1);
  const [simEntityId, setSimEntityId] = useState('');
  const [simTextQuery, setSimTextQuery] = useState('');
  const [simResults, setSimResults] = useState<SimilarEntitiesResponse | null>(null);
  const [simTextResults, setSimTextResults] = useState<TextSimilarityResponse | null>(null);
  const [comparison, setComparison] = useState<EntityComparisonResponse | null>(null);
  const [simLoading, setSimLoading] = useState(false);
  const [simError, setSimError] = useState<string | null>(null);

  // Duplicates state
  const [dupThreshold, setDupThreshold] = useState(0.5);
  const [dupEntityId, setDupEntityId] = useState('');
  const [dupEntityName, setDupEntityName] = useState('');
  const [dupResults, setDupResults] = useState<DuplicatesResponse | null>(null);
  const [dupSimilarResults, setDupSimilarResults] = useState<SimilarEntitiesResponse | null>(null);
  const [dupLoading, setDupLoading] = useState(false);

  // URL pre-fill support: ?from=X&to=Y&tab=join-paths&tables=A,B,C
  const [searchParams, setSearchParams] = useSearchParams();
  useEffect(() => {
    const urlTab = searchParams.get('tab');
    const urlFrom = searchParams.get('from');
    const urlTo = searchParams.get('to');
    const urlTables = searchParams.get('tables');

    if (urlTab) {
      const tabMap: Record<string, Tab> = {
        'path-finder': 'paths',
        'join-paths': 'joinpaths',
        'similarity': 'similarity',
        'duplicates': 'duplicates',
      };
      if (tabMap[urlTab]) setTab(tabMap[urlTab]);
    }

    if (urlFrom) setFromId(urlFrom);
    if (urlTo) setToId(urlTo);
    if (urlTables) {
      const ids = urlTables.split(',').filter(Boolean);
      // Derive readable name from canonical IDs like "bq:project.analytics.dim_customers"
      setJoinTables(ids.map(id => {
        const lastSep = Math.max(id.lastIndexOf('.'), id.lastIndexOf(':'));
        const name = lastSep >= 0 ? id.slice(lastSep + 1) : id;
        return { id, name };
      }));
    }

    if (urlTab || urlFrom || urlTo || urlTables) {
      setSearchParams({}, { replace: true });
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleToggleLayer = useCallback((layer: string) => {
    setEnabledLayers(prev => {
      const next = new Set(prev);
      if (next.has(layer)) next.delete(layer);
      else next.add(layer);
      return next;
    });
  }, []);

  const handleToggleRelGroup = useCallback((group: string) => {
    setEnabledRelGroups(prev => {
      const next = new Set(prev);
      if (next.has(group)) next.delete(group);
      else next.add(group);
      return next;
    });
  }, []);

  const handleFindPaths = useCallback(async () => {
    if (!fromId || !toId) return;
    setPathLoading(true);
    setPathError(null);
    try {
      const entity_types = layersToEntityTypes(enabledLayers);
      const relationship_types = groupsToRelationshipTypes(enabledRelGroups);
      const data = await findPaths({
        from: fromId, to: toId, algorithm, max_hops: maxHops,
        ...(entity_types ? { entity_types } : {}),
        ...(relationship_types ? { relationship_types } : {}),
      });
      setPathResults(data);
    } catch (err) {
      setPathError(err instanceof Error ? err.message : 'Failed to find paths');
    } finally {
      setPathLoading(false);
    }
  }, [fromId, toId, algorithm, maxHops, enabledLayers, enabledRelGroups]);

  const handleRecommendPaths = useCallback(async () => {
    if (joinTables.length < 2) return;
    setJoinLoading(true);
    setJoinError(null);
    try {
      const entity_types = layersToEntityTypes(enabledLayers);
      const relationship_types = groupsToRelationshipTypes(enabledRelGroups);
      const data = await recommendPaths({
        tables: joinTables.map(t => t.id),
        optimization_goal: joinGoal,
        max_hops_per_pair: joinMaxHops,
        ...(entity_types ? { entity_types } : {}),
        ...(relationship_types ? { relationship_types } : {}),
      });
      setJoinResults(data);
    } catch (err) {
      setJoinError(err instanceof Error ? err.message : 'Failed to find join paths');
    } finally {
      setJoinLoading(false);
    }
  }, [joinTables, joinGoal, joinMaxHops, enabledLayers, enabledRelGroups]);

  const handleAddJoinTable = useCallback((id: string, name: string) => {
    setJoinTables(prev => {
      if (prev.some(t => t.id === id)) return prev;
      if (prev.length >= 10) return prev;
      return [...prev, { id, name }];
    });
  }, []);

  const handleRemoveJoinTable = useCallback((id: string) => {
    setJoinTables(prev => prev.filter(t => t.id !== id));
  }, []);

  const handleFindSimilar = useCallback(async (entityId?: string) => {
    setSimLoading(true);
    setSimError(null);
    setComparison(null);
    setSimResults(null);
    setSimTextResults(null);
    try {
      if (simMode === 'text') {
        if (!simTextQuery.trim()) return;
        const data = await searchByText(simTextQuery, { min_score: simMinScore, limit: 20 });
        setSimTextResults(data);
      } else {
        const id = entityId || simEntityId;
        if (!id) return;
        setSimEntityId(id);
        const data = await findSimilar(id, {
          algorithm: simAlgorithm,
          min_score: simMinScore,
          include_components: true,
          ...(simAlgorithm === 'embedding' ? { embedding_mode: embeddingStrategy } : {}),
        });
        setSimResults(data);
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Similarity search failed';
      setSimError(msg);
    } finally {
      setSimLoading(false);
    }
  }, [simMode, simAlgorithm, embeddingStrategy, simMinScore, simEntityId, simTextQuery]);

  const handleCompare = useCallback(async (otherId: string) => {
    if (!simEntityId) return;
    try {
      const data = await compareEntities(simEntityId, otherId, simAlgorithm);
      setComparison(data);
    } catch (err) {
      setSimError(err instanceof Error ? err.message : 'Comparison failed');
    }
  }, [simEntityId, simAlgorithm]);

  const handleFindDuplicates = useCallback(async () => {
    setDupLoading(true);
    setDupResults(null);
    setDupSimilarResults(null);
    try {
      if (dupEntityId) {
        const data = await findSimilar(dupEntityId, { min_score: dupThreshold });
        setDupSimilarResults(data);
      } else {
        const data = await findDuplicates({ threshold: dupThreshold });
        setDupResults(data);
      }
    } catch {
      setDupResults(null);
      setDupSimilarResults(null);
    } finally {
      setDupLoading(false);
    }
  }, [dupThreshold, dupEntityId]);

  // Map text search results to SimilarEntity[] for reuse with SimilarityResults component
  const textResultsAsSimilar: SimilarEntity[] | null = simTextResults
    ? simTextResults.results.map(r => ({
        entity: {
          canonical_id: r.entity_id,
          entity_type: r.entity_type,
          name: r.name,
          source_system: '',
          extracted_at: '',
          properties: {},
        },
        similarity_score: r.similarity_score,
        matching_columns: [r.match_reason],
      }))
    : null;

  const tabs: { key: Tab; label: string }[] = [
    { key: 'paths', label: 'Path Finder' },
    { key: 'joinpaths', label: 'Join Paths' },
    { key: 'similarity', label: 'Similarity' },
    { key: 'duplicates', label: 'Duplicates' },
  ];

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      <h1 className="text-2xl font-bold text-[var(--text-primary)]">Paths & Similarity</h1>

      <div className="flex gap-1 border-b border-[var(--border)]">
        {tabs.map(t => (
          <button
            key={t.key}
            onClick={() => setTab(t.key)}
            className={`px-4 py-2 text-sm font-medium border-b-2 transition-colors ${
              tab === t.key
                ? 'border-blue-500 text-blue-500'
                : 'border-transparent text-[var(--text-muted)] hover:text-[var(--text-primary)]'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === 'paths' && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="text-xs text-[var(--text-muted)] block mb-1">From</label>
              <EntityPicker onSelect={(id) => setFromId(id)} placeholder="Select source entity..." />
            </div>
            <div>
              <label className="text-xs text-[var(--text-muted)] block mb-1">To</label>
              <EntityPicker onSelect={(id) => setToId(id)} placeholder="Select target entity..." />
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-4">
            <div className="flex items-center gap-2 text-sm">
              <span className="text-[var(--text-muted)]">Algorithm:</span>
              {['shortest', 'all', 'optimal'].map(a => (
                <label key={a} className="flex items-center gap-1 cursor-pointer">
                  <input
                    type="radio"
                    name="algorithm"
                    checked={algorithm === a}
                    onChange={() => setAlgorithm(a)}
                    className="accent-blue-500"
                  />
                  <span className="text-[var(--text-secondary)] capitalize">{a}</span>
                </label>
              ))}
            </div>
            <label className="flex items-center gap-2 text-sm">
              <span className="text-[var(--text-muted)]">Max Hops: {maxHops}</span>
              <input type="range" min={1} max={10} value={maxHops} onChange={e => setMaxHops(parseInt(e.target.value))} className="w-20" />
            </label>
            <button
              onClick={handleFindPaths}
              disabled={!fromId || !toId || pathLoading}
              className="px-4 py-2 rounded-lg bg-blue-500 text-white text-sm font-medium hover:bg-blue-600 disabled:opacity-40 disabled:cursor-not-allowed"
            >
              {pathLoading ? 'Searching...' : 'Find Paths'}
            </button>
          </div>

          <PathFilters
            enabledLayers={enabledLayers}
            onToggleLayer={handleToggleLayer}
            enabledRelGroups={enabledRelGroups}
            onToggleRelGroup={handleToggleRelGroup}
            collapsed={filtersCollapsed}
            onToggleCollapse={() => setFiltersCollapsed(c => !c)}
          />

          {pathError && (
            <div className="rounded-xl border border-red-500/30 bg-red-500/5 p-4 text-sm text-red-400">{pathError}</div>
          )}

          {pathResults && (
            <div className="space-y-4">
              <div className="text-sm text-[var(--text-muted)]">
                {pathResults.total_paths_found} paths found ({pathResults.took_ms}ms)
                {pathResults.truncated && <span className="text-amber-500 ml-2">(truncated)</span>}
              </div>
              {pathResults.paths.map(p => (
                <div key={p.path_id} className="space-y-3">
                  <PathVisualizer path={p} onNodeClick={openEntity} />
                  {p.scores && <PathScoreBreakdown scores={p.scores} />}
                </div>
              ))}
              {pathResults.paths.length === 0 && (
                <div className="text-center py-8 text-[var(--text-muted)]">No paths found between these entities</div>
              )}
            </div>
          )}
        </div>
      )}

      {tab === 'joinpaths' && (
        <div className="space-y-4">
          {/* Selected tables list */}
          <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)]">
            <div className="px-4 py-3 border-b border-[var(--border)] flex items-center justify-between">
              <div className="flex items-center gap-2">
                <span className="text-sm font-medium text-[var(--text-primary)]">Tables to join</span>
                <span className={`text-xs px-1.5 py-0.5 rounded-full font-mono ${
                  joinTables.length >= 2
                    ? 'bg-blue-500/15 text-blue-400'
                    : 'bg-[var(--bg-secondary)] text-[var(--text-muted)]'
                }`}>
                  {joinTables.length} / 10
                </span>
              </div>
              {joinTables.length > 0 && (
                <button
                  onClick={() => setJoinTables([])}
                  className="text-xs text-[var(--text-muted)] hover:text-red-400 transition-colors"
                >
                  Clear all
                </button>
              )}
            </div>

            {joinTables.length > 0 && (
              <div className="px-4 py-2 flex flex-wrap gap-2 border-b border-[var(--border)]">
                {joinTables.map((t, i) => (
                  <span
                    key={t.id}
                    className="inline-flex items-center gap-1.5 pl-2 pr-1 py-1 rounded-lg bg-blue-500/10 border border-blue-500/20 text-xs"
                  >
                    <span className="text-blue-400/60 font-mono text-[10px]">{i + 1}</span>
                    <span className="font-mono text-[var(--text-primary)]">{t.name}</span>
                    <button
                      onClick={() => handleRemoveJoinTable(t.id)}
                      className="p-0.5 rounded hover:bg-red-500/20 text-[var(--text-muted)] hover:text-red-400 transition-colors"
                    >
                      <X size={12} />
                    </button>
                  </span>
                ))}
              </div>
            )}

            <div className="px-4 py-3">
              <div className="flex items-center gap-2 mb-1">
                <Plus size={14} className="text-[var(--text-muted)]" />
                <span className="text-xs text-[var(--text-muted)]">
                  {joinTables.length === 0
                    ? 'Search and add tables — need at least 2'
                    : joinTables.length === 1
                      ? 'Add one more table to enable search'
                      : joinTables.length >= 10
                        ? 'Maximum 10 tables reached'
                        : 'Add another table'}
                </span>
              </div>
              <EntityPicker
                onSelect={handleAddJoinTable}
                placeholder="Search for a table to add..."
                key={joinTables.length}
              />
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-4">
            <div className="flex items-center gap-2 text-sm">
              <span className="text-[var(--text-muted)]">Goal:</span>
              {(['shortest', 'quality', 'performance'] as const).map(g => (
                <label key={g} className="flex items-center gap-1 cursor-pointer">
                  <input
                    type="radio"
                    name="joinGoal"
                    checked={joinGoal === g}
                    onChange={() => setJoinGoal(g)}
                    className="accent-blue-500"
                  />
                  <span className="text-[var(--text-secondary)] capitalize">{g}</span>
                </label>
              ))}
            </div>
            <label className="flex items-center gap-2 text-sm">
              <span className="text-[var(--text-muted)]">Max Hops: {joinMaxHops}</span>
              <input type="range" min={1} max={10} value={joinMaxHops} onChange={e => setJoinMaxHops(parseInt(e.target.value))} className="w-20" />
            </label>
            <button
              onClick={handleRecommendPaths}
              disabled={joinTables.length < 2 || joinLoading}
              className="px-4 py-2 rounded-lg bg-blue-500 text-white text-sm font-medium hover:bg-blue-600 disabled:opacity-40 disabled:cursor-not-allowed"
            >
              {joinLoading ? 'Searching...' : 'Find Join Paths'}
            </button>
          </div>

          <PathFilters
            enabledLayers={enabledLayers}
            onToggleLayer={handleToggleLayer}
            enabledRelGroups={enabledRelGroups}
            onToggleRelGroup={handleToggleRelGroup}
            collapsed={filtersCollapsed}
            onToggleCollapse={() => setFiltersCollapsed(c => !c)}
          />

          {joinError && (
            <div className="rounded-xl border border-red-500/30 bg-red-500/5 p-4 text-sm text-red-400">{joinError}</div>
          )}

          {joinResults && <JoinPathResults response={joinResults} onNodeClick={openEntity} />}
        </div>
      )}

      {tab === 'similarity' && (
        <div className="space-y-4">
          {/* Search Mode Toggle */}
          <div className="flex items-center gap-2">
            <span className="text-xs text-[var(--text-muted)]">Mode:</span>
            {(['entity', 'text'] as const).map(m => (
              <button
                key={m}
                onClick={() => { setSimMode(m); setSimError(null); setSimResults(null); setSimTextResults(null); setComparison(null); }}
                className={`px-3 py-1 text-xs font-medium rounded-md transition-colors ${
                  simMode === m
                    ? 'bg-blue-500 text-white'
                    : 'bg-[var(--bg-secondary)] text-[var(--text-muted)] hover:text-[var(--text-primary)]'
                }`}
              >
                By {m === 'entity' ? 'Entity' : 'Text'}
              </button>
            ))}
          </div>

          {/* Entity or Text Input */}
          <div className="max-w-lg">
            {simMode === 'entity' ? (
              <EntityPicker
                onSelect={(id) => { setSimEntityId(id); handleFindSimilar(id); }}
                placeholder="Select entity to find similar..."
              />
            ) : (
              <input
                type="text"
                value={simTextQuery}
                onChange={e => setSimTextQuery(e.target.value)}
                onKeyDown={e => { if (e.key === 'Enter') handleFindSimilar(); }}
                placeholder="Describe what you're looking for (e.g. customer revenue tables)..."
                className="w-full px-3 py-2 rounded-lg border border-[var(--border)] bg-[var(--bg-primary)] text-sm text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:outline-none focus:ring-2 focus:ring-blue-500/40"
              />
            )}
          </div>

          {/* Algorithm + Min Score Controls */}
          <div className="flex flex-wrap items-center gap-4">
            <div className="flex items-center gap-2 text-sm">
              <span className="text-[var(--text-muted)]">Algorithm:</span>
              {(['composite', 'embedding'] as const).map(a => (
                <label key={a} className="flex items-center gap-1 cursor-pointer">
                  <input
                    type="radio"
                    name="simAlgorithm"
                    checked={simAlgorithm === a}
                    onChange={() => setSimAlgorithm(a)}
                    className="accent-blue-500"
                  />
                  <span className="text-[var(--text-secondary)] capitalize">{a}</span>
                </label>
              ))}
            </div>
            {simAlgorithm === 'embedding' && (
              <div className="flex items-center gap-2 text-sm">
                <span className="text-[var(--text-muted)]">Strategy:</span>
                {(['hybrid', 'semantic', 'structural'] as const).map(s => (
                  <label key={s} className="flex items-center gap-1 cursor-pointer">
                    <input
                      type="radio"
                      name="embeddingStrategy"
                      checked={embeddingStrategy === s}
                      onChange={() => setEmbeddingStrategy(s)}
                      className="accent-purple-500"
                    />
                    <span className="text-[var(--text-secondary)] capitalize">{s}</span>
                  </label>
                ))}
              </div>
            )}
            <label className="flex items-center gap-2 text-sm">
              <span className="text-[var(--text-muted)]">Min Score: {simMinScore.toFixed(2)}</span>
              <input
                type="range"
                min={0}
                max={1}
                step={0.05}
                value={simMinScore}
                onChange={e => setSimMinScore(parseFloat(e.target.value))}
                className="w-28"
              />
            </label>
            {simMode === 'text' && (
              <button
                onClick={() => handleFindSimilar()}
                disabled={!simTextQuery.trim() || simLoading}
                className="px-4 py-2 rounded-lg bg-blue-500 text-white text-sm font-medium hover:bg-blue-600 disabled:opacity-40 disabled:cursor-not-allowed"
              >
                {simLoading ? 'Searching...' : 'Search'}
              </button>
            )}
          </div>

          {/* Error Display */}
          {simError && (
            <div className="rounded-xl border border-red-500/30 bg-red-500/5 p-4 text-sm text-red-400">{simError}</div>
          )}

          {/* Loading */}
          {simLoading && <div className="animate-pulse text-[var(--text-muted)]">Finding similar entities...</div>}

          {/* Entity-mode results */}
          {simResults && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <div className="text-sm text-[var(--text-muted)] mb-2">
                  {simResults.total_found} similar entities found ({simResults.took_ms}ms)
                </div>
                <SimilarityResults
                  results={simResults.similar_entities}
                  onSelect={handleCompare}
                />
              </div>
              {comparison && <EntityComparison comparison={comparison} />}
            </div>
          )}

          {/* Text-mode results */}
          {textResultsAsSimilar && (
            <div>
              <div className="text-sm text-[var(--text-muted)] mb-2">
                {simTextResults!.total_found} matches for "{simTextResults!.query}" ({simTextResults!.took_ms}ms)
              </div>
              <SimilarityResults
                results={textResultsAsSimilar}
                onSelect={(id) => openEntity(id)}
              />
            </div>
          )}

          {/* Empty state */}
          {!simLoading && !simError && !simResults && !simTextResults && (
            <div className="text-center py-8 text-[var(--text-muted)] text-sm">
              {simMode === 'entity' ? 'Select an entity to find similar ones' : 'Type a query and press Search'}
            </div>
          )}
        </div>
      )}

      {tab === 'duplicates' && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-end gap-4">
            <div className="flex-1 min-w-[200px] max-w-sm">
              <label className="text-xs text-[var(--text-muted)] block mb-1">Entity (optional)</label>
              <EntityPicker
                onSelect={(id, name) => { setDupEntityId(id); setDupEntityName(name); }}
                onClear={() => { setDupEntityId(''); setDupEntityName(''); }}
                placeholder="Search for an entity..."
              />
            </div>
            <label className="flex items-center gap-2 text-sm">
              <span className="text-[var(--text-muted)]">Threshold: {dupThreshold.toFixed(2)}</span>
              <input
                type="range"
                min={dupEntityId ? 0.1 : 0.5}
                max={1}
                step={0.05}
                value={dupThreshold}
                onChange={e => setDupThreshold(parseFloat(e.target.value))}
                className="w-32"
              />
            </label>
            <button
              onClick={handleFindDuplicates}
              disabled={dupLoading}
              className="px-4 py-2 rounded-lg bg-blue-500 text-white text-sm font-medium hover:bg-blue-600 disabled:opacity-40"
            >
              {dupLoading ? 'Searching...' : dupEntityId ? 'Find Duplicates' : 'Scan All'}
            </button>
          </div>
          {dupEntityId && (
            <div className="text-xs text-[var(--text-muted)]">
              Finding entities similar to <span className="font-mono text-[var(--text-secondary)]">{dupEntityName}</span>
            </div>
          )}
          {dupSimilarResults && (
            <div className="space-y-2">
              <div className="text-sm text-[var(--text-muted)]">
                {dupSimilarResults.similar_entities.length} similar entities found
              </div>
              <SimilarityResults
                results={dupSimilarResults.similar_entities}
                onSelect={(id) => openEntity(id)}
              />
            </div>
          )}
          {dupResults && (
            <>
              <div className="text-sm text-[var(--text-muted)]">
                {dupResults.total_pairs} duplicate pairs found ({dupResults.took_ms}ms) — scanned {dupResults.scanned_entities} entities
              </div>
              <DuplicatesList pairs={dupResults.duplicate_pairs} onEntityClick={openEntity} />
            </>
          )}
        </div>
      )}
    </div>
  );
}
