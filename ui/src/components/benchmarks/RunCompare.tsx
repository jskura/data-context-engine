import { useState, useEffect } from 'react';
import { ArrowRight, GitCommit, TrendingUp, TrendingDown, Minus, ExternalLink } from 'lucide-react';
import { compareRuns } from '../../api/eval.ts';
import DiffTable from './DiffTable.tsx';
import type { EvalRunSummary, CompareResult, EvalType, ChangedQuestion } from '../../api/types.ts';

// --- Delta display helper ---

function DeltaValue({ value, format = 'percent', invertColors = false }: {
  value: number;
  format?: 'percent' | 'ms' | 'number';
  invertColors?: boolean;
}) {
  const isPositive = value > 0;
  const isNegative = value < 0;
  const isNeutral = value === 0;

  // For latency, lower is better (invert colors)
  const isImprovement = invertColors ? isNegative : isPositive;
  const isDegradation = invertColors ? isPositive : isNegative;

  let display: string;
  switch (format) {
    case 'percent':
      display = `${isPositive ? '+' : ''}${(value * 100).toFixed(1)}%`;
      break;
    case 'ms':
      display = `${isPositive ? '+' : ''}${value.toFixed(0)}ms`;
      break;
    default:
      display = `${isPositive ? '+' : ''}${value.toFixed(2)}`;
      break;
  }

  return (
    <span className={`inline-flex items-center gap-1 text-xs font-mono ${
      isImprovement ? 'text-blue-400' :
      isDegradation ? 'text-red-400' :
      'text-slate-400'
    }`}>
      {isImprovement && <TrendingUp size={12} />}
      {isDegradation && <TrendingDown size={12} />}
      {isNeutral && <Minus size={12} />}
      {display}
    </span>
  );
}

// --- Metric card for side-by-side ---

function MetricComparison({ label, valueA, valueB, delta, format = 'percent', invertColors = false }: {
  label: string;
  valueA: number;
  valueB: number;
  delta: number;
  format?: 'percent' | 'ms' | 'number';
  invertColors?: boolean;
}) {
  const formatValue = (v: number): string => {
    switch (format) {
      case 'percent': return `${(v * 100).toFixed(1)}%`;
      case 'ms': return `${v.toFixed(0)}ms`;
      default: return v.toFixed(2);
    }
  };

  return (
    <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-card)] p-3">
      <div className="text-xs text-[var(--text-muted)] mb-2">{label}</div>
      <div className="flex items-end justify-between">
        <div className="text-sm font-mono text-[var(--text-muted)]">{formatValue(valueA)}</div>
        <ArrowRight size={14} className="text-[var(--text-muted)] mx-2" />
        <div className="text-sm font-mono text-[var(--text-primary)]">{formatValue(valueB)}</div>
      </div>
      <div className="mt-1 text-right">
        <DeltaValue value={delta} format={format} invertColors={invertColors} />
      </div>
    </div>
  );
}

// --- Changed questions list ---

function ChangedQuestionsList({ questions }: { questions: ChangedQuestion[] }) {
  if (questions.length === 0) {
    return (
      <p className="text-sm text-[var(--text-muted)] italic">No questions changed status between runs.</p>
    );
  }

  const statusColor = (status: string): string => {
    if (status === 'SUCCESS') return 'text-emerald-400';
    if (status === 'CLARIFICATION_NEEDED' || status === 'LOW_CONFIDENCE') return 'text-amber-400';
    return 'text-red-400';
  };

  return (
    <div className="space-y-2">
      {questions.map(q => (
        <div
          key={`${q.question_id}-${q.role}`}
          className="flex items-center gap-3 rounded-lg border border-[var(--border)] bg-[var(--bg-card)] px-3 py-2"
        >
          <span className="font-mono text-xs text-[var(--text-muted)] w-12 shrink-0">{q.question_id}</span>
          <span className="text-sm text-[var(--text-primary)] flex-1 truncate">{q.question_text}</span>
          <span className="text-xs text-[var(--text-muted)] w-20 shrink-0">{q.role}</span>
          <span className={`text-xs font-mono w-24 shrink-0 text-right ${statusColor(q.status_a)}`}>
            {q.status_a.replace(/_/g, ' ')}
          </span>
          <ArrowRight size={12} className="text-[var(--text-muted)] shrink-0" />
          <span className={`text-xs font-mono w-24 shrink-0 ${statusColor(q.status_b)}`}>
            {q.status_b.replace(/_/g, ' ')}
          </span>
        </div>
      ))}
    </div>
  );
}

// --- Run selector dropdown ---

function RunSelector({ label, runs, value, onChange }: {
  label: string;
  runs: EvalRunSummary[];
  value: string;
  onChange: (runId: string) => void;
}) {
  return (
    <div className="flex-1">
      <label className="block text-xs text-[var(--text-muted)] mb-1">{label}</label>
      <select
        value={value}
        onChange={e => onChange(e.target.value)}
        className="w-full text-sm rounded-lg border border-[var(--border)] bg-[var(--bg-surface)] text-[var(--text-primary)] px-3 py-2 focus:outline-none focus:ring-1 focus:ring-blue-500"
      >
        <option value="">Select a run...</option>
        {runs.map(run => (
          <option key={run.run_id} value={run.run_id}>
            {new Date(run.timestamp).toLocaleString()} - {run.git_commit.slice(0, 7)} ({(run.success_rate * 100).toFixed(1)}%)
          </option>
        ))}
      </select>
    </div>
  );
}

// --- Main Component ---

interface RunCompareProps {
  evalType: EvalType;
  runs: EvalRunSummary[];
  runsLoading: boolean;
}

export default function RunCompare({ evalType, runs, runsLoading }: RunCompareProps) {
  const [runAId, setRunAId] = useState<string>('');
  const [runBId, setRunBId] = useState<string>('');
  const [compareResult, setCompareResult] = useState<CompareResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Auto-select last two runs when runs load
  useEffect(() => {
    if (runs.length >= 2 && !runAId && !runBId) {
      setRunAId(runs[1].run_id); // second-to-last
      setRunBId(runs[0].run_id); // latest
    }
  }, [runs, runAId, runBId]);

  // Fetch comparison when both runs selected
  useEffect(() => {
    if (!runAId || !runBId || runAId === runBId) {
      setCompareResult(null);
      return;
    }

    setLoading(true);
    setError(null);
    compareRuns(runAId, runBId)
      .then(setCompareResult)
      .catch(err => setError(err instanceof Error ? err.message : 'Failed to compare runs'))
      .finally(() => setLoading(false));
  }, [runAId, runBId]);

  // Reset selections when evalType changes
  useEffect(() => {
    setRunAId('');
    setRunBId('');
    setCompareResult(null);
    setError(null);
  }, [evalType]);

  if (runsLoading) {
    return (
      <div className="space-y-4">
        <div className="h-12 bg-[var(--bg-card)] animate-pulse rounded-lg" />
        <div className="h-64 bg-[var(--bg-card)] animate-pulse rounded-lg" />
      </div>
    );
  }

  if (runs.length < 2) {
    return (
      <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-8 text-center">
        <p className="text-sm text-[var(--text-muted)]">
          At least 2 evaluation runs are required for comparison. Run more evaluations first.
        </p>
      </div>
    );
  }

  // Build git diff link if commits differ
  const gitDiffUrl = compareResult &&
    compareResult.run_a.git_commit !== compareResult.run_b.git_commit
    ? `https://github.com/jskura/data-context-engine/compare/${compareResult.run_a.git_commit}...${compareResult.run_b.git_commit}`
    : null;

  return (
    <div className="space-y-6">
      {/* Run selectors */}
      <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4">
        <div className="flex items-end gap-4">
          <RunSelector label="Run A (baseline)" runs={runs} value={runAId} onChange={setRunAId} />
          <ArrowRight size={20} className="text-[var(--text-muted)] mb-2" />
          <RunSelector label="Run B (current)" runs={runs} value={runBId} onChange={setRunBId} />
        </div>
        {runAId === runBId && runAId !== '' && (
          <p className="mt-2 text-xs text-amber-400">Select two different runs to compare.</p>
        )}
      </div>

      {/* Error */}
      {error && (
        <div className="rounded-xl border border-red-500/30 bg-red-500/5 p-4 text-sm text-red-400">{error}</div>
      )}

      {/* Loading */}
      {loading && (
        <div className="space-y-4">
          <div className="h-32 bg-[var(--bg-card)] animate-pulse rounded-xl" />
          <div className="h-48 bg-[var(--bg-card)] animate-pulse rounded-xl" />
        </div>
      )}

      {/* Results */}
      {compareResult && !loading && (
        <>
          {/* Git info */}
          <div className="flex items-center gap-4 text-xs text-[var(--text-muted)]">
            <span className="flex items-center gap-1">
              <GitCommit size={12} />
              Run A: {compareResult.run_a.git_commit.slice(0, 7)} ({compareResult.run_a.git_branch})
            </span>
            <ArrowRight size={12} />
            <span className="flex items-center gap-1">
              <GitCommit size={12} />
              Run B: {compareResult.run_b.git_commit.slice(0, 7)} ({compareResult.run_b.git_branch})
            </span>
            {gitDiffUrl && (
              <a
                href={gitDiffUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="flex items-center gap-1 text-blue-400 hover:text-blue-300 transition-colors"
              >
                <ExternalLink size={12} />
                View diff
              </a>
            )}
          </div>

          {/* Summary deltas */}
          <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4">
            <h3 className="text-sm font-medium text-[var(--text-muted)] mb-3">Summary Metrics</h3>
            <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-3">
              <MetricComparison
                label="Success Rate"
                valueA={compareResult.run_a.success_rate}
                valueB={compareResult.run_b.success_rate}
                delta={compareResult.summary_deltas.success_rate ?? 0}
                format="percent"
              />
              <MetricComparison
                label="Avg Confidence"
                valueA={compareResult.run_a.avg_confidence}
                valueB={compareResult.run_b.avg_confidence}
                delta={compareResult.summary_deltas.avg_confidence ?? 0}
                format="number"
              />
              <MetricComparison
                label="Avg Latency"
                valueA={compareResult.run_a.avg_latency_ms}
                valueB={compareResult.run_b.avg_latency_ms}
                delta={compareResult.summary_deltas.avg_latency_ms ?? 0}
                format="ms"
                invertColors
              />
              <MetricComparison
                label="Validation Pass Rate"
                valueA={compareResult.run_a.validation_pass_rate}
                valueB={compareResult.run_b.validation_pass_rate}
                delta={compareResult.summary_deltas.validation_pass_rate ?? 0}
                format="percent"
              />
              <MetricComparison
                label="Table Match Rate"
                valueA={compareResult.run_a.table_match_rate}
                valueB={compareResult.run_b.table_match_rate}
                delta={compareResult.summary_deltas.table_match_rate ?? 0}
                format="percent"
              />
            </div>
          </div>

          {/* Category diff */}
          <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4">
            <h3 className="text-sm font-medium text-[var(--text-muted)] mb-3">By Category</h3>
            <DiffTable
              data={compareResult.by_category}
              labelHeader="Category"
              formatLabel={(key) => key.replace(/_/g, ' ')}
            />
          </div>

          {/* Role diff */}
          <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4">
            <h3 className="text-sm font-medium text-[var(--text-muted)] mb-3">By Role</h3>
            <DiffTable
              data={compareResult.by_role}
              labelHeader="Role"
              formatLabel={(key) => key}
            />
          </div>

          {/* Changed questions */}
          {compareResult.changed_questions && compareResult.changed_questions.length > 0 && (
            <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4">
              <h3 className="text-sm font-medium text-[var(--text-muted)] mb-3">
                Questions That Changed Status
                <span className="ml-2 text-xs text-[var(--text-muted)]">
                  ({compareResult.changed_questions.length})
                </span>
              </h3>
              <ChangedQuestionsList questions={compareResult.changed_questions} />
            </div>
          )}
        </>
      )}
    </div>
  );
}
