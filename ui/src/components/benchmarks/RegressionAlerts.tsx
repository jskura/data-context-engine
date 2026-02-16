import { AlertTriangle, CheckCircle } from 'lucide-react';
import type { EvalRunSummary, BaselineScores } from '../../api/types.ts';

interface RegressionAlertsProps {
  latestRun: EvalRunSummary | null;
  baselines: BaselineScores | null;
}

interface Regression {
  metric: string;
  label: string;
  baseline: number;
  current: number;
  delta: number;       // Negative = regression
  severity: 'critical' | 'warning';
  isLatency: boolean;
}

const METRIC_LABELS: Record<string, string> = {
  success_rate: 'Success Rate',
  avg_confidence: 'Avg Confidence',
  validation_pass_rate: 'Validation Pass Rate',
  table_match_rate: 'Table Match Rate',
  avg_latency_ms: 'Avg Latency',
};

const REGRESSION_THRESHOLD = 0.05; // 5%
const CRITICAL_THRESHOLD = 0.10;   // 10%

function detectRegressions(run: EvalRunSummary, baselines: BaselineScores): Regression[] {
  const regressions: Regression[] = [];

  const metrics: { key: string; isLatency: boolean }[] = [
    { key: 'success_rate', isLatency: false },
    { key: 'avg_confidence', isLatency: false },
    { key: 'validation_pass_rate', isLatency: false },
    { key: 'table_match_rate', isLatency: false },
    { key: 'avg_latency_ms', isLatency: true },
  ];

  for (const { key, isLatency } of metrics) {
    const baselineVal = baselines[key as keyof BaselineScores];
    const currentVal = run[key as keyof EvalRunSummary];
    if (typeof baselineVal !== 'number' || typeof currentVal !== 'number') continue;

    let delta: number;
    if (isLatency) {
      // For latency, regression = current > baseline
      delta = baselineVal !== 0 ? (currentVal - baselineVal) / baselineVal : 0;
      if (delta <= REGRESSION_THRESHOLD) continue;
    } else {
      // For rates, regression = current < baseline
      delta = baselineVal !== 0 ? (currentVal - baselineVal) / baselineVal : 0;
      if (delta >= -REGRESSION_THRESHOLD) continue;
    }

    regressions.push({
      metric: key,
      label: METRIC_LABELS[key] || key,
      baseline: baselineVal,
      current: currentVal,
      delta,
      severity: Math.abs(delta) >= CRITICAL_THRESHOLD ? 'critical' : 'warning',
      isLatency,
    });
  }

  return regressions.sort((a, b) => Math.abs(b.delta) - Math.abs(a.delta));
}

function formatMetricValue(value: number, isLatency: boolean): string {
  if (isLatency) return `${value.toFixed(0)}ms`;
  return value > 1 ? value.toFixed(0) : `${(value * 100).toFixed(1)}%`;
}

export default function RegressionAlerts({ latestRun, baselines }: RegressionAlertsProps) {
  if (!latestRun || !baselines) {
    return (
      <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4">
        <h3 className="text-sm font-medium text-[var(--text-muted)] mb-3">Regression Alerts</h3>
        <div className="text-sm text-[var(--text-muted)] text-center py-4">
          No baseline established. Run `eval_loop.py set-baseline` to set one.
        </div>
      </div>
    );
  }

  const regressions = detectRegressions(latestRun, baselines);

  return (
    <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4">
      <h3 className="text-sm font-medium text-[var(--text-muted)] mb-3">Regression Alerts</h3>

      {regressions.length === 0 ? (
        <div className="flex items-center gap-2 text-sm text-emerald-500 py-4 justify-center">
          <CheckCircle size={16} />
          <span>All metrics within baseline thresholds</span>
        </div>
      ) : (
        <div className="space-y-2">
          {regressions.map(r => (
            <div
              key={r.metric}
              className={`flex items-start gap-3 rounded-lg border p-3 ${
                r.severity === 'critical'
                  ? 'border-red-500/30 bg-red-500/5'
                  : 'border-amber-500/30 bg-amber-500/5'
              }`}
            >
              <AlertTriangle
                size={16}
                className={`mt-0.5 flex-shrink-0 ${
                  r.severity === 'critical' ? 'text-red-500' : 'text-amber-500'
                }`}
              />
              <div className="flex-1 min-w-0">
                <div className="flex items-center justify-between">
                  <span className={`text-sm font-medium ${
                    r.severity === 'critical' ? 'text-red-400' : 'text-amber-400'
                  }`}>
                    {r.label}
                  </span>
                  <span className={`text-xs font-mono px-1.5 py-0.5 rounded ${
                    r.severity === 'critical' ? 'bg-red-500/20 text-red-400' : 'bg-amber-500/20 text-amber-400'
                  }`}>
                    {r.severity === 'critical' ? 'CRITICAL' : 'WARNING'}
                  </span>
                </div>
                <div className="text-xs text-[var(--text-muted)] mt-1">
                  Baseline: <span className="font-mono">{formatMetricValue(r.baseline, r.isLatency)}</span>
                  {' '} → Current: <span className="font-mono">{formatMetricValue(r.current, r.isLatency)}</span>
                  {' '} ({(r.delta * 100).toFixed(1)}%)
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
