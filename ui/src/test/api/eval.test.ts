import { vi, describe, it, expect, beforeEach } from 'vitest';
import client from '../../api/client.ts';
import { getEvalTypes, getEvalRuns, getEvalRunDetail, getEvalTrends, getEvalBaselines } from '../../api/eval.ts';

vi.mock('../../api/client.ts');

const mockGet = vi.mocked(client.get);

describe('eval API module', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('getEvalTypes calls /eval/types and transforms backend response', async () => {
    // Backend returns { types: [...] } with backend field names
    mockGet.mockResolvedValueOnce({
      data: {
        types: [
          { eval_type: 'nl2sql', run_count: 5, latest_run_id: 'r1', latest_timestamp: '2026-01-01T00:00:00Z', latest_success_rate: 0.85 },
        ],
      },
    } as never);
    const result = await getEvalTypes();
    expect(mockGet).toHaveBeenCalledWith('/eval/types');
    expect(result).toHaveLength(1);
    // Verify field remapping
    expect(result[0].eval_type).toBe('nl2sql');
    expect(result[0].display_name).toBe('NL2SQL');
    expect(result[0].total_runs).toBe(5);
    expect(result[0].last_run_timestamp).toBe('2026-01-01T00:00:00Z');
    expect(result[0].last_run_status).toBe('pass'); // 0.85 >= 0.8
  });

  it('getEvalTypes derives correct run status from success_rate', async () => {
    mockGet.mockResolvedValueOnce({
      data: {
        types: [
          { eval_type: 'nl2sql', run_count: 1, latest_run_id: null, latest_timestamp: null, latest_success_rate: 0.65 },
          { eval_type: 'graph_traversal', run_count: 1, latest_run_id: null, latest_timestamp: null, latest_success_rate: 0.40 },
          { eval_type: 'context_assembly', run_count: 1, latest_run_id: null, latest_timestamp: null, latest_success_rate: null },
        ],
      },
    } as never);
    const result = await getEvalTypes();
    expect(result[0].last_run_status).toBe('warning'); // 0.5 <= 0.65 < 0.8
    expect(result[1].last_run_status).toBe('fail');    // < 0.5
    expect(result[2].last_run_status).toBeNull();       // null success rate
  });

  it('getEvalRuns passes type filter', async () => {
    mockGet.mockResolvedValueOnce({ data: { runs: [], total: 0, offset: 0, limit: 20, has_more: false } } as never);
    await getEvalRuns({ type: 'nl2sql', limit: 20, offset: 0 });
    expect(mockGet).toHaveBeenCalledWith('/eval/runs', { params: { type: 'nl2sql', limit: 20, offset: 0 } });
  });

  it('getEvalRuns omits type for "all"', async () => {
    mockGet.mockResolvedValueOnce({ data: { runs: [], total: 0, offset: 0, limit: 10, has_more: false } } as never);
    await getEvalRuns({ type: 'all', limit: 10, offset: 0 });
    expect(mockGet).toHaveBeenCalledWith('/eval/runs', { params: { limit: 10, offset: 0 } });
  });

  it('getEvalRunDetail calls /eval/runs/{id}', async () => {
    mockGet.mockResolvedValueOnce({ data: { run_id: 'r1' } } as never);
    await getEvalRunDetail('r1');
    expect(mockGet).toHaveBeenCalledWith('/eval/runs/r1');
  });

  it('getEvalTrends calls /eval/trends and unwraps data_points', async () => {
    // Backend returns { eval_type, days, data_points: [...] }
    mockGet.mockResolvedValueOnce({
      data: {
        eval_type: 'graph_traversal',
        days: 60,
        data_points: [
          { timestamp: '2026-01-01T00:00:00Z', run_id: 'r1', git_commit: 'abc', eval_type: 'graph_traversal', success_rate: 0.8, avg_confidence: 0.9, avg_latency_ms: 100, validation_pass_rate: 0.7, table_match_rate: 0.6 },
        ],
      },
    } as never);
    const result = await getEvalTrends({ type: 'graph_traversal', days: 60 });
    expect(mockGet).toHaveBeenCalledWith('/eval/trends', { params: { type: 'graph_traversal', days: 60 } });
    expect(result).toHaveLength(1);
    expect(result[0].timestamp).toBe('2026-01-01T00:00:00Z');
  });

  it('getEvalBaselines calls /eval/baselines and transforms to Record', async () => {
    // Backend returns { baselines: [...] }
    mockGet.mockResolvedValueOnce({
      data: {
        baselines: [
          {
            eval_type: 'nl2sql',
            baseline_run_id: 'r_base',
            baseline_timestamp: '2026-01-01T00:00:00Z',
            success_rate: 0.7,
            avg_confidence: 0.8,
            avg_latency_ms: 1000,
            validation_pass_rate: 0.6,
            table_match_rate: 0.5,
          },
        ],
      },
    } as never);
    const result = await getEvalBaselines();
    expect(mockGet).toHaveBeenCalledWith('/eval/baselines');
    expect(result.nl2sql).toBeDefined();
    expect(result.nl2sql.success_rate).toBe(0.7);
    expect(result.nl2sql.run_id).toBe('r_base');
    expect(result.nl2sql.established_at).toBe('2026-01-01T00:00:00Z');
  });
});
