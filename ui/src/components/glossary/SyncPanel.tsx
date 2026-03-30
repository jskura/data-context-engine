import { useState, useEffect, useCallback } from 'react';
import { RefreshCw, AlertTriangle } from 'lucide-react';
import { getSyncConfig, pushSync, getSyncRuns, listGlossaries, getSyncStatusCounts } from '../../api/ontology.ts';
import type { SyncConfig, SyncRun, SyncReport, OntologyGlossary } from '../../api/types.ts';

export default function SyncPanel() {
  const [glossaries, setGlossaries] = useState<OntologyGlossary[]>([]);
  const [selectedGlossary, setSelectedGlossary] = useState<string>('');
  const [config, setConfig] = useState<SyncConfig | null>(null);
  const [configError, setConfigError] = useState<string | null>(null);
  const [runs, setRuns] = useState<SyncRun[]>([]);
  const [pushing, setPushing] = useState(false);
  const [lastReport, setLastReport] = useState<SyncReport | null>(null);
  const [force, setForce] = useState(false);
  const [includeRels, setIncludeRels] = useState(true);
  const [statusCounts, setStatusCounts] = useState<Record<string, number> | null>(null);

  useEffect(() => {
    listGlossaries()
      .then(res => {
        setGlossaries(res.items);
        if (res.items.length > 0) setSelectedGlossary(res.items[0].id);
      })
      .catch(() => {});

    getSyncConfig()
      .then(setConfig)
      .catch(err => {
        const status = (err as { response?: { status?: number } })?.response?.status;
        if (status === 503 || status === 404) {
          setConfigError('Dataplex sync not configured');
        } else {
          setConfigError('Failed to load sync configuration');
        }
      });
  }, []);

  const loadRuns = useCallback(() => {
    if (selectedGlossary) {
      getSyncRuns(selectedGlossary).then(setRuns).catch(() => setRuns([]));
      getSyncStatusCounts(selectedGlossary).then(setStatusCounts).catch(() => {});
    }
  }, [selectedGlossary]);

  useEffect(() => { loadRuns(); }, [loadRuns]);

  const handlePush = async () => {
    if (!selectedGlossary) return;
    setPushing(true);
    setLastReport(null);
    try {
      const report = await pushSync(selectedGlossary, { force, include_relationships: includeRels });
      setLastReport(report);
      loadRuns();
    } catch {
      setLastReport(null);
    } finally {
      setPushing(false);
    }
  };

  if (configError) {
    return (
      <div className="p-6 space-y-4">
        <h2 className="text-lg font-semibold text-[var(--text-primary)]">Dataplex Sync</h2>
        <div className="flex items-center gap-2 text-sm text-amber-400">
          <AlertTriangle size={16} />
          {configError}
        </div>
        <p className="text-sm text-[var(--text-muted)]">
          Configure Dataplex sync in <code className="text-xs font-mono">config/plugins.yaml</code> to enable glossary synchronization.
        </p>
      </div>
    );
  }

  return (
    <div className="p-6 space-y-6">
      <h2 className="text-lg font-semibold text-[var(--text-primary)]">Dataplex Sync</h2>

      {/* Config display */}
      {config && (
        <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-card)] p-4 space-y-2">
          <h3 className="text-xs font-semibold text-[var(--text-muted)] uppercase tracking-wider">Configuration</h3>
          <div className="grid grid-cols-2 gap-2 text-xs">
            <span className="text-[var(--text-muted)]">Project</span>
            <span className="font-mono text-[var(--text-secondary)]">{config.project_id}</span>
            <span className="text-[var(--text-muted)]">Location</span>
            <span className="font-mono text-[var(--text-secondary)]">{config.location}</span>
            <span className="text-[var(--text-muted)]">Auth</span>
            <span className="text-[var(--text-secondary)]">{config.auth_method}</span>
          </div>
          {Object.keys(config.glossary_mapping).length > 0 && (
            <div className="pt-2 border-t border-[var(--border)]">
              <div className="text-[10px] font-semibold text-[var(--text-muted)] uppercase tracking-wider mb-1.5">Glossary Mapping</div>
              {Object.entries(config.glossary_mapping).map(([local, remote]) => (
                <div key={local} className="flex items-center gap-1.5 text-xs py-0.5">
                  <span className="text-[var(--text-secondary)] font-medium truncate">{local}</span>
                  <span className="text-[var(--text-muted)]">→</span>
                  <span className="font-mono text-[var(--text-muted)] truncate text-[10px]">{remote}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Status counts */}
      {statusCounts && (
        <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-card)] p-4">
          <h3 className="text-xs font-semibold text-[var(--text-muted)] uppercase tracking-wider mb-3">Term Status</h3>
          <div className="grid grid-cols-5 gap-2 text-center">
            {[
              { key: 'approved', label: 'Approved', color: 'text-blue-400' },
              { key: 'modified', label: 'Modified', color: 'text-amber-400' },
              { key: 'synced',   label: 'Synced',   color: 'text-green-500' },
              { key: 'pending',  label: 'Pending',  color: 'text-[var(--text-muted)]' },
              { key: 'failed',   label: 'Failed',   color: 'text-red-500' },
            ].map(({ key, label, color }) => (
              <div key={key}>
                <div className={`text-lg font-bold ${color}`}>{statusCounts[key] ?? 0}</div>
                <div className="text-[10px] text-[var(--text-muted)]">{label}</div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Push controls */}
      <div className="space-y-3">
        <div>
          <label className="block text-xs font-medium text-[var(--text-muted)] mb-1">Glossary</label>
          <select
            value={selectedGlossary} onChange={e => setSelectedGlossary(e.target.value)}
            className="w-full px-3 py-1.5 rounded border border-[var(--border)] bg-[var(--bg-card)] text-sm text-[var(--text-primary)] outline-none"
          >
            {glossaries.map(g => (
              <option key={g.id} value={g.id}>{g.display_name}</option>
            ))}
          </select>
        </div>

        <div className="flex items-center gap-4">
          <label className="flex items-center gap-1.5 text-xs text-[var(--text-secondary)] cursor-pointer">
            <input type="checkbox" checked={force} onChange={e => setForce(e.target.checked)}
              className="rounded border-[var(--border)]" />
            Force push all
          </label>
          <label className="flex items-center gap-1.5 text-xs text-[var(--text-secondary)] cursor-pointer">
            <input type="checkbox" checked={includeRels} onChange={e => setIncludeRels(e.target.checked)}
              className="rounded border-[var(--border)]" />
            Include relationships
          </label>
        </div>

        <button
          onClick={handlePush} disabled={pushing || !selectedGlossary}
          className="flex items-center gap-2 px-4 py-2 rounded-lg text-sm bg-blue-600 hover:bg-blue-700 text-white disabled:opacity-50"
        >
          <RefreshCw size={14} className={pushing ? 'animate-spin' : ''} />
          {pushing ? 'Pushing...' : 'Push to Dataplex'}
        </button>
      </div>

      {/* Last push report */}
      {lastReport && (
        <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-card)] p-4 space-y-2">
          <h3 className="text-xs font-semibold text-[var(--text-muted)] uppercase tracking-wider">Last Push Report</h3>
          <div className="grid grid-cols-3 gap-3">
            <div>
              <div className="text-lg font-bold text-green-500">{lastReport.synced_count}</div>
              <div className="text-[10px] text-[var(--text-muted)]">Synced</div>
            </div>
            <div>
              <div className="text-lg font-bold text-red-500">{lastReport.failed_count}</div>
              <div className="text-[10px] text-[var(--text-muted)]">Failed</div>
            </div>
            <div>
              <div className="text-lg font-bold text-[var(--text-secondary)]">{lastReport.skipped_count}</div>
              <div className="text-[10px] text-[var(--text-muted)]">Skipped</div>
            </div>
          </div>
          {lastReport.errors.length > 0 && (
            <div className="mt-2 text-xs text-red-400 space-y-0.5">
              {lastReport.errors.map((e, i) => <div key={i}>{e}</div>)}
            </div>
          )}
        </div>
      )}

      {/* Run history */}
      {runs.length > 0 && (
        <div>
          <h3 className="text-xs font-semibold text-[var(--text-muted)] uppercase tracking-wider mb-2">Run History</h3>
          <div className="rounded-lg border border-[var(--border)] overflow-hidden">
            <table className="w-full text-xs">
              <thead>
                <tr className="bg-[var(--bg-card)]">
                  <th className="text-left px-3 py-2 font-medium text-[var(--text-muted)]">Date</th>
                  <th className="text-left px-3 py-2 font-medium text-[var(--text-muted)]">Status</th>
                  <th className="text-right px-3 py-2 font-medium text-[var(--text-muted)]">Synced</th>
                  <th className="text-right px-3 py-2 font-medium text-[var(--text-muted)]">Failed</th>
                </tr>
              </thead>
              <tbody>
                {runs.map(r => (
                  <tr key={r.run_id} className="border-t border-[var(--border)]">
                    <td className="px-3 py-1.5 text-[var(--text-secondary)]">
                      {new Date(r.started_at).toLocaleDateString()}
                    </td>
                    <td className="px-3 py-1.5">
                      <span className={`px-1.5 py-0.5 rounded text-[10px] font-medium ${
                        r.status === 'completed' ? 'bg-green-500/10 text-green-500' :
                        r.status === 'failed' ? 'bg-red-500/10 text-red-500' :
                        'bg-amber-500/10 text-amber-500'
                      }`}>
                        {r.status}
                      </span>
                    </td>
                    <td className="px-3 py-1.5 text-right text-[var(--text-secondary)]">{r.items_synced}</td>
                    <td className="px-3 py-1.5 text-right text-[var(--text-secondary)]">{r.items_failed}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
