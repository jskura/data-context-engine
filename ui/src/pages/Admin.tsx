import { useEffect, useState, useCallback, useRef } from 'react';
import {
  getSystemConfig, getPipelineSteps, runPipelineStep, getJobs, getJob,
  type SystemConfig, type PipelineStep, type PipelineJob,
} from '../api/admin.ts';
import {
  Play, RefreshCw, CheckCircle2, XCircle, Loader2, Database,
  Server, Plug, ChevronDown, ChevronRight,
} from 'lucide-react';

const STATUS_ICON: Record<string, React.ReactNode> = {
  pending:   <Loader2 size={16} className="text-yellow-500 animate-spin" />,
  running:   <Loader2 size={16} className="text-blue-500 animate-spin" />,
  completed: <CheckCircle2 size={16} className="text-green-500" />,
  failed:    <XCircle size={16} className="text-red-500" />,
};

const GROUP_ORDER = ['extract', 'intelligence', 'pipeline'];

export default function Admin() {
  const [config, setConfig] = useState<SystemConfig | null>(null);
  const [steps, setSteps] = useState<PipelineStep[]>([]);
  const [jobs, setJobs] = useState<PipelineJob[]>([]);
  const [loading, setLoading] = useState(true);
  const [runningStep, setRunningStep] = useState<string | null>(null);
  const [expandedJob, setExpandedJob] = useState<string | null>(null);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const fetchAll = useCallback(async () => {
    try {
      const [cfg, st, jb] = await Promise.all([
        getSystemConfig(), getPipelineSteps(), getJobs(),
      ]);
      setConfig(cfg);
      setSteps(st);
      setJobs(jb);
    } catch (e) {
      console.error('Failed to load admin data', e);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { fetchAll(); }, [fetchAll]);

  // Poll running jobs
  useEffect(() => {
    const hasRunning = jobs.some(j => j.status === 'running' || j.status === 'pending');
    if (hasRunning && !pollRef.current) {
      pollRef.current = setInterval(async () => {
        const updated = await getJobs();
        setJobs(updated);
        if (!updated.some(j => j.status === 'running' || j.status === 'pending')) {
          clearInterval(pollRef.current!);
          pollRef.current = null;
          // Refresh config to get updated counts
          getSystemConfig().then(setConfig).catch(() => {});
        }
      }, 2000);
    }
    return () => {
      if (pollRef.current) { clearInterval(pollRef.current); pollRef.current = null; }
    };
  }, [jobs]);

  async function handleRun(stepId: string) {
    setRunningStep(stepId);
    try {
      const job = await runPipelineStep(stepId);
      setJobs(prev => [job, ...prev]);
      setExpandedJob(job.job_id);
    } catch (e: any) {
      alert(`Failed to start: ${e.message}`);
    } finally {
      setRunningStep(null);
    }
  }

  async function handleRefreshJob(jobId: string) {
    try {
      const updated = await getJob(jobId);
      setJobs(prev => prev.map(j => j.job_id === jobId ? updated : j));
    } catch (e) {
      console.error('Failed to refresh job', e);
    }
  }

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <Loader2 size={32} className="animate-spin text-blue-500" />
      </div>
    );
  }

  const groupedSteps = GROUP_ORDER.map(g => ({
    group: g,
    steps: steps.filter(s => s.group === g),
  })).filter(g => g.steps.length > 0);

  return (
    <div className="p-6 max-w-5xl mx-auto space-y-8">
      <h1 className="text-2xl font-bold text-[var(--text-primary)]">Admin</h1>

      {/* System Config */}
      {config && (
        <section className="bg-[var(--bg-card)] border border-[var(--border)] rounded-lg p-5">
          <h2 className="text-lg font-semibold text-[var(--text-primary)] mb-4 flex items-center gap-2">
            <Server size={20} /> System Status
          </h2>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4 text-sm">
            <Stat label="Environment" value={config.environment} />
            <Stat label="GCP Project" value={config.gcp_project_id || '—'} />
            <Stat
              label="Neo4j"
              value={config.neo4j_connected ? 'Connected' : 'Disconnected'}
              className={config.neo4j_connected ? 'text-green-500' : 'text-red-500'}
            />
            <Stat label="Neo4j URI" value={config.neo4j_uri} />
            <Stat label="Entities" value={config.entity_count.toLocaleString()} />
            <Stat label="Relationships" value={config.relationship_count.toLocaleString()} />
            <Stat label="Database" value={config.neo4j_database} />
            <Stat label="Config" value={config.config_path} />
          </div>
          {config.plugins.length > 0 && (
            <div className="mt-4 flex items-center gap-2 flex-wrap">
              <Plug size={14} className="text-[var(--text-muted)]" />
              <span className="text-xs text-[var(--text-muted)]">Plugins:</span>
              {config.plugins.map(p => (
                <span key={p} className="text-xs px-2 py-0.5 rounded bg-blue-500/10 text-blue-400">{p}</span>
              ))}
            </div>
          )}
        </section>
      )}

      {/* Pipeline Steps */}
      <section className="bg-[var(--bg-card)] border border-[var(--border)] rounded-lg p-5">
        <h2 className="text-lg font-semibold text-[var(--text-primary)] mb-4 flex items-center gap-2">
          <Database size={20} /> Pipeline Steps
        </h2>
        <div className="space-y-6">
          {groupedSteps.map(({ group, steps: groupSteps }) => (
            <div key={group}>
              <h3 className="text-xs uppercase tracking-wider text-[var(--text-muted)] mb-2 font-medium">
                {group}
              </h3>
              <div className="space-y-2">
                {groupSteps.map(step => {
                  const isRunning = runningStep === step.id ||
                    jobs.some(j => j.step === step.id && (j.status === 'running' || j.status === 'pending'));
                  return (
                    <div
                      key={step.id}
                      className="flex items-center justify-between p-3 rounded-md bg-[var(--bg-main)] border border-[var(--border)]"
                    >
                      <div className="flex-1 min-w-0">
                        <div className="font-medium text-sm text-[var(--text-primary)]">{step.name}</div>
                        <div className="text-xs text-[var(--text-muted)] truncate">{step.description}</div>
                      </div>
                      <button
                        onClick={() => handleRun(step.id)}
                        disabled={isRunning}
                        className="ml-4 flex items-center gap-1.5 px-3 py-1.5 rounded text-sm font-medium
                          bg-blue-600 hover:bg-blue-700 text-white disabled:opacity-50 disabled:cursor-not-allowed
                          transition-colors"
                      >
                        {isRunning ? <Loader2 size={14} className="animate-spin" /> : <Play size={14} />}
                        {isRunning ? 'Running…' : 'Run'}
                      </button>
                    </div>
                  );
                })}
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* Job History */}
      <section className="bg-[var(--bg-card)] border border-[var(--border)] rounded-lg p-5">
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-lg font-semibold text-[var(--text-primary)]">Job History</h2>
          <button
            onClick={fetchAll}
            className="text-[var(--text-muted)] hover:text-[var(--text-primary)] transition-colors"
            title="Refresh"
          >
            <RefreshCw size={16} />
          </button>
        </div>
        {jobs.length === 0 ? (
          <p className="text-sm text-[var(--text-muted)]">No jobs yet. Run a pipeline step above.</p>
        ) : (
          <div className="space-y-2">
            {jobs.map(job => (
              <div key={job.job_id} className="border border-[var(--border)] rounded-md overflow-hidden">
                <button
                  onClick={() => setExpandedJob(expandedJob === job.job_id ? null : job.job_id)}
                  className="w-full flex items-center gap-3 p-3 text-left hover:bg-[var(--bg-main)] transition-colors"
                >
                  {expandedJob === job.job_id ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
                  {STATUS_ICON[job.status]}
                  <span className="text-sm font-medium text-[var(--text-primary)] flex-1">{job.step}</span>
                  <span className="text-xs text-[var(--text-muted)]">{job.job_id}</span>
                  {job.duration_seconds != null && (
                    <span className="text-xs text-[var(--text-muted)]">{job.duration_seconds}s</span>
                  )}
                  {(job.status === 'running' || job.status === 'pending') && (
                    <button
                      onClick={(e) => { e.stopPropagation(); handleRefreshJob(job.job_id); }}
                      className="text-[var(--text-muted)] hover:text-blue-500"
                      title="Refresh"
                    >
                      <RefreshCw size={12} />
                    </button>
                  )}
                </button>
                {expandedJob === job.job_id && (
                  <div className="px-4 pb-3 space-y-2">
                    <div className="text-xs text-[var(--text-muted)] flex gap-4 flex-wrap">
                      {job.started_at && <span>Started: {new Date(job.started_at).toLocaleString()}</span>}
                      {job.finished_at && <span>Finished: {new Date(job.finished_at).toLocaleString()}</span>}
                    </div>
                    {job.error && (
                      <div className="text-xs text-red-400 bg-red-500/10 rounded p-2 font-mono">{job.error}</div>
                    )}
                    {job.output.length > 0 && (
                      <pre className="text-xs text-[var(--text-secondary)] bg-[var(--bg-main)] rounded p-2 max-h-60 overflow-auto font-mono whitespace-pre-wrap">
                        {job.output.join('\n')}
                      </pre>
                    )}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

function Stat({ label, value, className = '' }: { label: string; value: string | number; className?: string }) {
  return (
    <div>
      <div className="text-xs text-[var(--text-muted)]">{label}</div>
      <div className={`font-medium text-[var(--text-primary)] ${className}`}>{String(value)}</div>
    </div>
  );
}
