import client from './client.ts';
import type {
  EvalType,
  EvalTypeSummary,
  EvalRunStatus,
  PaginatedEvalRuns,
  EvalRunDetail,
  TrendDataPoint,
  BaselineScores,
  EvalResultsResponse,
  CompareResult,
  CategoryDiff,
  RoleDiff,
  ChangedQuestion,
} from './types.ts';

// =====================================================
// Backend response shapes (different from frontend types)
// =====================================================

interface BackendEvalTypeSummary {
  eval_type: string;
  run_count: number;
  latest_run_id: string | null;
  latest_timestamp: string | null;
  latest_success_rate: number | null;
}

interface BackendTrendsResponse {
  eval_type: string;
  days: number;
  data_points: (TrendDataPoint & { run_id?: string })[];
}

interface BackendBaselineEntry {
  eval_type: string;
  baseline_run_id: string;
  baseline_timestamp: string;
  success_rate: number;
  avg_confidence: number;
  avg_latency_ms: number;
  validation_pass_rate: number;
  table_match_rate: number;
}

interface BackendMetricDelta {
  metric: string;
  run_a_value: number;
  run_b_value: number;
  delta: number;
  delta_pct: number | null;
}

interface BackendCategoryDelta {
  category: string;
  run_a_success_rate: number;
  run_b_success_rate: number;
  delta: number;
}

interface BackendRoleDelta {
  role: string;
  run_a_success_rate: number;
  run_b_success_rate: number;
  delta: number;
}

interface BackendCompareResponse {
  run_a: PaginatedEvalRuns['runs'][0];
  run_b: PaginatedEvalRuns['runs'][0];
  metric_deltas: BackendMetricDelta[];
  category_deltas: BackendCategoryDelta[];
  role_deltas: BackendRoleDelta[];
  status_changes: ChangedQuestion[];
}

// =====================================================
// Helpers
// =====================================================

const DISPLAY_NAMES: Record<string, string> = {
  nl2sql: 'NL2SQL',
  graph_traversal: 'Graph Traversal',
  context_assembly: 'Context Assembly',
  nl2metadata: 'NL2Metadata',
};

function deriveRunStatus(successRate: number | null): EvalRunStatus | null {
  if (successRate === null || successRate === undefined) return null;
  if (successRate >= 0.8) return 'pass';
  if (successRate >= 0.5) return 'warning';
  return 'fail';
}

// =====================================================
// API functions
// =====================================================

/**
 * GET /api/v1/eval/types
 * Returns available eval types with run counts and last run status.
 */
export async function getEvalTypes(): Promise<EvalTypeSummary[]> {
  const { data } = await client.get<{ types: BackendEvalTypeSummary[] }>('/eval/types');
  return (data.types || []).map((t) => ({
    eval_type: t.eval_type as EvalType,
    display_name: DISPLAY_NAMES[t.eval_type] || t.eval_type,
    total_runs: t.run_count,
    last_run_timestamp: t.latest_timestamp,
    last_run_status: deriveRunStatus(t.latest_success_rate),
  }));
}

/**
 * GET /api/v1/eval/runs?type=&limit=&offset=
 * Returns paginated eval run history.
 */
export async function getEvalRuns(params: {
  type?: EvalType | 'all';
  limit?: number;
  offset?: number;
}): Promise<PaginatedEvalRuns> {
  const queryParams: Record<string, string | number> = {};
  if (params.type && params.type !== 'all') queryParams.type = params.type;
  if (params.limit !== undefined) queryParams.limit = params.limit;
  if (params.offset !== undefined) queryParams.offset = params.offset;
  const { data } = await client.get<PaginatedEvalRuns>('/eval/runs', {
    params: queryParams,
  });
  return data;
}

/**
 * GET /api/v1/eval/runs/{run_id}
 * Returns full detail for a single run including by_category, by_role, and results.
 */
export async function getEvalRunDetail(runId: string): Promise<EvalRunDetail> {
  const { data } = await client.get<EvalRunDetail>(`/eval/runs/${encodeURIComponent(runId)}`);
  return data;
}

/**
 * GET /api/v1/eval/trends?type=&days=30
 * Returns time-series trend data points for charts.
 */
export async function getEvalTrends(params: {
  type?: EvalType | 'all';
  days?: number;
}): Promise<TrendDataPoint[]> {
  const queryParams: Record<string, string | number> = {};
  if (params.type && params.type !== 'all') queryParams.type = params.type;
  if (params.days !== undefined) queryParams.days = params.days;
  const { data } = await client.get<BackendTrendsResponse>('/eval/trends', {
    params: queryParams,
  });
  return data.data_points || [];
}

/**
 * GET /api/v1/eval/baselines
 * Returns baseline scores per eval type for regression detection.
 */
export async function getEvalBaselines(): Promise<Record<string, BaselineScores>> {
  const { data } = await client.get<{ baselines: BackendBaselineEntry[] }>('/eval/baselines');
  const result: Record<string, BaselineScores> = {};
  for (const entry of data.baselines || []) {
    result[entry.eval_type] = {
      success_rate: entry.success_rate,
      avg_confidence: entry.avg_confidence,
      avg_latency_ms: entry.avg_latency_ms,
      validation_pass_rate: entry.validation_pass_rate,
      table_match_rate: entry.table_match_rate,
      established_at: entry.baseline_timestamp,
      run_id: entry.baseline_run_id,
    };
  }
  return result;
}

// =====================================================
// Phase 23.4 additions
// =====================================================

export interface ResultFilters {
  category?: string;
  role?: string;
  status?: string;
}

/**
 * GET /api/v1/eval/runs/{run_id}/results?category=&role=&status=
 * Returns individual question results for a run, with optional filters.
 */
export async function getRunResults(
  runId: string,
  filters?: ResultFilters
): Promise<EvalResultsResponse> {
  const params: Record<string, string> = {};
  if (filters?.category) params.category = filters.category;
  if (filters?.role) params.role = filters.role;
  if (filters?.status) params.status = filters.status;
  const { data } = await client.get<EvalResultsResponse>(
    `/eval/runs/${encodeURIComponent(runId)}/results`,
    { params }
  );
  return data;
}

/**
 * GET /api/v1/eval/compare?run_a={id}&run_b={id}
 * Returns side-by-side comparison of two evaluation runs.
 */
export async function compareRuns(
  runA: string,
  runB: string
): Promise<CompareResult> {
  const { data } = await client.get<BackendCompareResponse>('/eval/compare', {
    params: { run_a: runA, run_b: runB },
  });

  // Transform metric_deltas array → summary_deltas Record
  const summary_deltas: Record<string, number> = {};
  for (const md of data.metric_deltas || []) {
    summary_deltas[md.metric] = md.delta;
  }

  // Transform category_deltas array → by_category Record
  const by_category: Record<string, CategoryDiff> = {};
  for (const cd of data.category_deltas || []) {
    by_category[cd.category] = {
      run_a: cd.run_a_success_rate,
      run_b: cd.run_b_success_rate,
      delta: cd.delta,
    };
  }

  // Transform role_deltas array → by_role Record
  const by_role: Record<string, RoleDiff> = {};
  for (const rd of data.role_deltas || []) {
    by_role[rd.role] = {
      run_a: rd.run_a_success_rate,
      run_b: rd.run_b_success_rate,
      delta: rd.delta,
    };
  }

  return {
    run_a: data.run_a,
    run_b: data.run_b,
    summary_deltas,
    by_category,
    by_role,
    changed_questions: data.status_changes || [],
  };
}
