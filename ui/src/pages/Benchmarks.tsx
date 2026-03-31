import { useState, useEffect, useCallback, useMemo } from 'react';
import { getEvalTypes, getEvalRuns, getEvalTrends, getEvalBaselines, getEvalRunDetail, getRunResults } from '../api/eval.ts';
import KPICard from '../components/benchmarks/KPICard.tsx';
import ScoreTrendChart from '../components/benchmarks/ScoreTrendChart.tsx';
import CategoryBreakdown from '../components/benchmarks/CategoryBreakdown.tsx';
import RoleHeatmap from '../components/benchmarks/RoleHeatmap.tsx';
import RunsTable from '../components/benchmarks/RunsTable.tsx';
import RegressionAlerts from '../components/benchmarks/RegressionAlerts.tsx';
import QuestionsTable from '../components/benchmarks/QuestionsTable.tsx';
import QuestionDetail from '../components/benchmarks/QuestionDetail.tsx';
import RunCompare from '../components/benchmarks/RunCompare.tsx';
import type {
  EvalType,
  EvalTypeSummary,
  EvalRunSummary,
  EvalRunDetail,
  EvalResultItem,
  TrendDataPoint,
  BaselineScores,
} from '../api/types.ts';

type Tab = 'dashboard' | 'runs' | 'questions' | 'compare';

const EVAL_TYPE_OPTIONS: { value: EvalType | 'all'; label: string; color: string }[] = [
  { value: 'all', label: 'All Types', color: '#64748B' },
  { value: 'nl2sql', label: 'NL2SQL', color: '#3B82F6' },
  { value: 'graph_traversal', label: 'Graph Traversal', color: '#10B981' },
  { value: 'context_assembly', label: 'Context Assembly', color: '#8B5CF6' },
  { value: 'nl2metadata', label: 'NL2Metadata', color: '#F59E0B' },
];

function formatRelativeTime(iso: string): string {
  const d = new Date(iso);
  const now = new Date();
  const diffMs = now.getTime() - d.getTime();
  const mins = Math.floor(diffMs / (1000 * 60));
  if (mins < 1) return 'just now';
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  const days = Math.floor(hrs / 24);
  if (days < 7) return `${days}d ago`;
  return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
}

export default function Benchmarks() {
  // --- State ---
  const [tab, setTab] = useState<Tab>('dashboard');
  const [evalType, setEvalType] = useState<EvalType | 'all'>('all');
  const [trendDays, setTrendDays] = useState(30);

  // Data
  const [evalTypes, setEvalTypes] = useState<EvalTypeSummary[]>([]);
  const [trends, setTrends] = useState<TrendDataPoint[]>([]);
  const [baselines, setBaselines] = useState<Record<string, BaselineScores>>({});
  const [latestRunDetail, setLatestRunDetail] = useState<EvalRunDetail | null>(null);

  // Runs tab
  const [runs, setRuns] = useState<EvalRunSummary[]>([]);
  const [runsTotal, setRunsTotal] = useState(0);
  const [runsPage, setRunsPage] = useState(0);
  const [runsSortCol, setRunsSortCol] = useState('timestamp');
  const [runsSortDir, setRunsSortDir] = useState<'asc' | 'desc'>('desc');
  const [runsFetched, setRunsFetched] = useState(false);

  // Questions tab
  const [questionResults, setQuestionResults] = useState<EvalResultItem[]>([]);
  const [questionsLoading, setQuestionsLoading] = useState(false);
  const [questionsError, setQuestionsError] = useState<string | null>(null);
  const [selectedQuestionId, setSelectedQuestionId] = useState<string | null>(null);

  // Loading & errors
  const [loading, setLoading] = useState(true);
  const [errors, setErrors] = useState<Record<string, string>>({});

  // --- Fetch dashboard data ---
  useEffect(() => {
    setLoading(true);
    const errs: Record<string, string> = {};

    Promise.allSettled([
      getEvalTypes(),
      getEvalTrends({ type: evalType, days: trendDays }),
      getEvalBaselines(),
      getEvalRuns({ type: evalType, limit: 1, offset: 0 }),
    ]).then(async ([typesR, trendsR, baselinesR, latestR]) => {
      if (typesR.status === 'fulfilled') setEvalTypes(typesR.value);
      else errs.types = typesR.reason?.message || 'Failed to load eval types';

      if (trendsR.status === 'fulfilled') setTrends(trendsR.value);
      else errs.trends = trendsR.reason?.message || 'Failed to load trends';

      if (baselinesR.status === 'fulfilled') setBaselines(baselinesR.value);
      else errs.baselines = baselinesR.reason?.message || 'Failed to load baselines';

      if (latestR.status === 'fulfilled' && latestR.value.runs.length > 0) {
        try {
          const detail = await getEvalRunDetail(latestR.value.runs[0].run_id);
          setLatestRunDetail(detail);
        } catch (e) {
          errs.latestDetail = e instanceof Error ? e.message : 'Failed to load latest run detail';
        }
      }

      setErrors(errs);
      setLoading(false);
    });
  }, [evalType, trendDays]);

  // --- Fetch runs data ---
  const fetchRuns = useCallback(async () => {
    try {
      const data = await getEvalRuns({
        type: evalType,
        limit: 20,
        offset: runsPage * 20,
      });
      setRuns(data.runs);
      setRunsTotal(data.total);
    } catch (e) {
      setErrors(prev => ({ ...prev, runs: e instanceof Error ? e.message : 'Failed to load runs' }));
    } finally {
      setRunsFetched(true);
    }
  }, [evalType, runsPage]);

  useEffect(() => {
    if (tab === 'runs' || tab === 'compare') fetchRuns();
  }, [tab, fetchRuns]);

  // --- Derive latest run ID for Questions tab ---
  const latestRunId = runs.length > 0 ? runs[0].run_id : null;

  // --- Fetch question results when Questions tab is active ---
  useEffect(() => {
    if (tab !== 'questions') return;
    if (!latestRunId) {
      // Need runs data first -- trigger fetchRuns if not loaded
      if (runs.length === 0) fetchRuns();
      return;
    }

    setQuestionsLoading(true);
    setQuestionsError(null);
    setSelectedQuestionId(null);
    getRunResults(latestRunId)
      .then(data => setQuestionResults(data.results))
      .catch(err => setQuestionsError(err instanceof Error ? err.message : 'Failed to load results'))
      .finally(() => setQuestionsLoading(false));
  }, [tab, latestRunId, evalType, runs.length, fetchRuns]);

  // --- Sort runs client-side ---
  const sortedRuns = useMemo(() => {
    const sorted = [...runs].sort((a, b) => {
      const aVal = a[runsSortCol as keyof EvalRunSummary];
      const bVal = b[runsSortCol as keyof EvalRunSummary];
      if (typeof aVal === 'number' && typeof bVal === 'number') {
        return runsSortDir === 'asc' ? aVal - bVal : bVal - aVal;
      }
      const aStr = String(aVal ?? '');
      const bStr = String(bVal ?? '');
      return runsSortDir === 'asc' ? aStr.localeCompare(bStr) : bStr.localeCompare(aStr);
    });
    return sorted;
  }, [runs, runsSortCol, runsSortDir]);

  const handleSort = (col: string) => {
    if (runsSortCol === col) {
      setRunsSortDir(d => d === 'asc' ? 'desc' : 'asc');
    } else {
      setRunsSortCol(col);
      setRunsSortDir('desc');
    }
  };

  // --- Derive hero metrics from latest run ---
  const latestRun = latestRunDetail as EvalRunSummary | null;
  const currentBaseline = evalType !== 'all' ? baselines[evalType] ?? null : null;

  // --- Eval type status badges ---
  const typeStatusMap = useMemo(() => {
    const m: Record<string, EvalTypeSummary> = {};
    for (const t of evalTypes) m[t.eval_type] = t;
    return m;
  }, [evalTypes]);

  // --- Tab definitions ---
  const tabs: { key: Tab; label: string }[] = [
    { key: 'dashboard', label: 'Dashboard' },
    { key: 'runs', label: 'Runs' },
    { key: 'questions', label: 'Questions' },
    { key: 'compare', label: 'Compare' },
  ];

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      {/* Header row */}
      <div className="flex items-center justify-between flex-wrap gap-4">
        <h1 className="text-2xl font-bold text-[var(--text-primary)]">Benchmarks</h1>

        {/* Eval Type Selector */}
        <div className="flex items-center gap-2">
          {EVAL_TYPE_OPTIONS.map(opt => {
            const status = opt.value !== 'all' ? typeStatusMap[opt.value] : null;
            const active = evalType === opt.value;
            return (
              <button
                key={opt.value}
                onClick={() => { setEvalType(opt.value); setRunsPage(0); setRunsFetched(false); }}
                className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium transition-colors ${
                  active
                    ? 'text-white'
                    : 'text-[var(--text-muted)] hover:text-[var(--text-primary)] bg-[var(--bg-surface)] border border-[var(--border)]'
                }`}
                style={active ? { backgroundColor: opt.color } : undefined}
              >
                {opt.label}
                {status?.last_run_status && (
                  <span className={`inline-block w-2 h-2 rounded-full ${
                    status.last_run_status === 'pass' ? 'bg-emerald-400'
                      : status.last_run_status === 'warning' ? 'bg-amber-400'
                      : 'bg-red-400'
                  }`} />
                )}
              </button>
            );
          })}
        </div>
      </div>

      {/* Tab bar */}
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

      {/* ===== Dashboard Tab ===== */}
      {tab === 'dashboard' && (
        <div className="space-y-6">
          {/* Hero KPI Cards */}
          {loading ? (
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
              {[1, 2, 3, 4].map(i => (
                <div key={i} className="h-28 bg-[var(--bg-surface)] animate-pulse rounded-xl border border-[var(--border)]" />
              ))}
            </div>
          ) : latestRun ? (
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
              <KPICard
                label="Success Rate"
                value={`${(latestRun.success_rate * 100).toFixed(1)}%`}
                delta={latestRun.deltas?.success_rate ?? null}
              />
              <KPICard
                label="Avg Confidence"
                value={latestRun.avg_confidence.toFixed(2)}
                delta={latestRun.deltas?.avg_confidence ?? null}
              />
              <KPICard
                label="Avg Latency"
                value={`${latestRun.avg_latency_ms.toFixed(0)}ms`}
                delta={latestRun.deltas?.avg_latency_ms ?? null}
                invertDelta
              />
              <KPICard
                label="Last Run"
                value={formatRelativeTime(latestRun.timestamp)}
                delta={null}
              />
            </div>
          ) : (
            <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-6 text-center text-[var(--text-muted)]">
              No eval runs found. Run <code className="px-1 py-0.5 bg-[var(--bg-card)] rounded text-xs">eval_loop.py run</code> to create one.
            </div>
          )}

          {/* Score Trend Chart */}
          {loading ? (
            <div className="h-80 bg-[var(--bg-surface)] animate-pulse rounded-xl border border-[var(--border)]" />
          ) : errors.trends ? (
            <div className="rounded-xl border border-red-500/30 bg-red-500/5 p-4 text-sm text-red-400">{errors.trends}</div>
          ) : trends.length > 0 ? (
            <ScoreTrendChart
              data={trends}
              baselines={currentBaseline}
              days={trendDays}
              onDaysChange={setTrendDays}
            />
          ) : null}

          {/* Category + Role Row */}
          <div className="grid lg:grid-cols-2 gap-6">
            {/* By Category */}
            {loading ? (
              <div className="h-64 bg-[var(--bg-surface)] animate-pulse rounded-xl border border-[var(--border)]" />
            ) : latestRunDetail?.by_category ? (
              <CategoryBreakdown data={latestRunDetail.by_category} />
            ) : null}

            {/* By Role Heatmap */}
            {loading ? (
              <div className="h-64 bg-[var(--bg-surface)] animate-pulse rounded-xl border border-[var(--border)]" />
            ) : (
              <RoleHeatmap runDetail={latestRunDetail} />
            )}
          </div>

          {/* Regression Alerts */}
          {loading ? (
            <div className="h-24 bg-[var(--bg-surface)] animate-pulse rounded-xl border border-[var(--border)]" />
          ) : (
            <RegressionAlerts latestRun={latestRun} baselines={currentBaseline} />
          )}
        </div>
      )}

      {/* ===== Runs Tab ===== */}
      {tab === 'runs' && (
        <div className="space-y-4">
          {errors.runs && (
            <div className="rounded-xl border border-red-500/30 bg-red-500/5 p-4 text-sm text-red-400">{errors.runs}</div>
          )}
          <RunsTable
            runs={sortedRuns}
            total={runsTotal}
            page={runsPage}
            pageSize={20}
            onPageChange={setRunsPage}
            sortColumn={runsSortCol}
            sortDirection={runsSortDir}
            onSort={handleSort}
          />
        </div>
      )}

      {/* ===== Questions Tab ===== */}
      {tab === 'questions' && (
        <div>
          {selectedQuestionId ? (
            <QuestionDetail
              questionId={selectedQuestionId}
              results={questionResults}
              evalType={evalType === 'all' ? 'nl2sql' : evalType}
              onClose={() => setSelectedQuestionId(null)}
            />
          ) : (
            <>
              {questionsError && (
                <div className="rounded-xl border border-red-500/30 bg-red-500/5 p-4 text-sm text-red-400 mb-4">
                  {questionsError}
                </div>
              )}
              <QuestionsTable
                results={questionResults}
                evalType={evalType === 'all' ? 'nl2sql' : evalType}
                loading={questionsLoading}
                onQuestionClick={(qid) => setSelectedQuestionId(qid)}
              />
            </>
          )}
        </div>
      )}

      {/* ===== Compare Tab ===== */}
      {tab === 'compare' && (
        <RunCompare
          evalType={evalType === 'all' ? 'nl2sql' : evalType}
          runs={runs}
          runsLoading={!runsFetched && !errors.runs}
        />
      )}
    </div>
  );
}
