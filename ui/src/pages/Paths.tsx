import { useState, useCallback } from 'react';
import { useEntityDetail } from '../hooks/useEntityDetail.ts';
import EntityPicker from '../components/shared/EntityPicker.tsx';
import PathVisualizer from '../components/paths/PathVisualizer.tsx';
import PathScoreBreakdown from '../components/paths/PathScoreBreakdown.tsx';
import SimilarityResults from '../components/paths/SimilarityResults.tsx';
import EntityComparison from '../components/paths/EntityComparison.tsx';
import DuplicatesList from '../components/paths/DuplicatesList.tsx';
import { findPaths } from '../api/paths.ts';
import { findSimilar, compareEntities, findDuplicates } from '../api/similarity.ts';
import type {
  FindPathsResponse,
  SimilarEntitiesResponse,
  EntityComparisonResponse,
  DuplicatesResponse,
} from '../api/types.ts';

type Tab = 'paths' | 'similarity' | 'duplicates';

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

  // Similarity state
  const [simEntityId, setSimEntityId] = useState('');
  const [simResults, setSimResults] = useState<SimilarEntitiesResponse | null>(null);
  const [comparison, setComparison] = useState<EntityComparisonResponse | null>(null);
  const [simLoading, setSimLoading] = useState(false);

  // Duplicates state
  const [dupThreshold, setDupThreshold] = useState(0.5);
  const [dupEntityId, setDupEntityId] = useState('');
  const [dupEntityName, setDupEntityName] = useState('');
  const [dupResults, setDupResults] = useState<DuplicatesResponse | null>(null);
  const [dupSimilarResults, setDupSimilarResults] = useState<SimilarEntitiesResponse | null>(null);
  const [dupLoading, setDupLoading] = useState(false);

  const handleFindPaths = useCallback(async () => {
    if (!fromId || !toId) return;
    setPathLoading(true);
    setPathError(null);
    try {
      const data = await findPaths({ from: fromId, to: toId, algorithm, max_hops: maxHops });
      setPathResults(data);
    } catch (err) {
      setPathError(err instanceof Error ? err.message : 'Failed to find paths');
    } finally {
      setPathLoading(false);
    }
  }, [fromId, toId, algorithm, maxHops]);

  const handleFindSimilar = useCallback(async (entityId: string) => {
    setSimEntityId(entityId);
    setSimLoading(true);
    setComparison(null);
    try {
      const data = await findSimilar(entityId);
      setSimResults(data);
    } catch {
      setSimResults(null);
    } finally {
      setSimLoading(false);
    }
  }, []);

  const handleCompare = useCallback(async (otherId: string) => {
    if (!simEntityId) return;
    try {
      const data = await compareEntities(simEntityId, otherId);
      setComparison(data);
    } catch {
      // silently fail
    }
  }, [simEntityId]);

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

  const tabs: { key: Tab; label: string }[] = [
    { key: 'paths', label: 'Path Finder' },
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

      {tab === 'similarity' && (
        <div className="space-y-4">
          <div className="max-w-md">
            <EntityPicker onSelect={(id) => handleFindSimilar(id)} placeholder="Select entity to find similar..." />
          </div>
          {simLoading && <div className="animate-pulse text-[var(--text-muted)]">Finding similar entities...</div>}
          {simResults && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <SimilarityResults
                results={simResults.similar_entities}
                onSelect={handleCompare}
              />
              {comparison && <EntityComparison comparison={comparison} />}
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
