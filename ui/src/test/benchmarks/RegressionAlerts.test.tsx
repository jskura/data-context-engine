import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import RegressionAlerts from '../../components/benchmarks/RegressionAlerts.tsx';
import type { EvalRunSummary, BaselineScores } from '../../api/types.ts';

const makeRun = (overrides: Partial<EvalRunSummary> = {}): EvalRunSummary => ({
  run_id: 'run1',
  eval_type: 'nl2sql',
  timestamp: new Date().toISOString(),
  git_commit: 'abc1234',
  git_branch: 'main',
  total_runs: 450,
  questions: 75,
  roles: 6,
  success_rate: 0.65,
  clarification_rate: 0.15,
  error_rate: 0.20,
  validation_pass_rate: 0.60,
  table_match_rate: 0.75,
  avg_confidence: 0.60,
  avg_latency_ms: 2500,
  deltas: null,
  ...overrides,
});

const makeBaseline = (overrides: Partial<BaselineScores> = {}): BaselineScores => ({
  success_rate: 0.72,
  avg_confidence: 0.67,
  avg_latency_ms: 2100,
  validation_pass_rate: 0.69,
  table_match_rate: 0.81,
  established_at: '2026-02-01T00:00:00Z',
  run_id: 'baseline1',
  ...overrides,
});

describe('RegressionAlerts', () => {
  it('shows green checkmark when no regressions', () => {
    const run = makeRun({ success_rate: 0.75, avg_confidence: 0.70, validation_pass_rate: 0.72, table_match_rate: 0.83, avg_latency_ms: 2000 });
    render(<RegressionAlerts latestRun={run} baselines={makeBaseline()} />);
    expect(screen.getByText('All metrics within baseline thresholds')).toBeInTheDocument();
  });

  it('shows regression when success rate drops >5%', () => {
    const run = makeRun({ success_rate: 0.65 }); // 0.65 vs baseline 0.72 = -9.7%
    render(<RegressionAlerts latestRun={run} baselines={makeBaseline()} />);
    expect(screen.getByText('Success Rate')).toBeInTheDocument();
  });

  it('shows no baseline message when baselines null', () => {
    render(<RegressionAlerts latestRun={makeRun()} baselines={null} />);
    expect(screen.getByText(/No baseline established/)).toBeInTheDocument();
  });
});
