import client from './client.ts';
import type {
  SqlAnalysisResponse,
  SqlParseResult,
  TableSuggestion,
  JoinSuggestion,
  SecurityWarning,
  PerformanceWarning,
  TermDisambiguation,
  MetricSuggestion,
} from './types.ts';

export type AnalysisComponent = 'tables' | 'joins' | 'security' | 'performance' | 'disambiguation' | 'metrics';

// --- Backend response shapes (differ from frontend types) ---

interface BackendTableSuggestion {
  table_id: string;
  table_name: string;
  fully_qualified_name: string;
  confidence: number; // 0-100
  reasons: string[];
  columns: { name: string; data_type: string; description?: string }[] | null;
  metadata?: {
    row_count?: number;
    size_bytes?: number | null;
    last_modified?: string | null;
    quality_score?: number | null;
    query_frequency?: number;
  };
}

interface BackendJoinSuggestion {
  from_table: string;
  from_alias?: string;
  to_table: string;
  to_alias?: string;
  join_condition: string;
  confidence: number; // 0-100
  source: string;
  snippet: string;
  explanation?: string;
}

interface BackendSecurityWarning {
  type: string;
  severity: string;
  table: string;
  column: string;
  message: string;
  suggestion: string;
  auto_fix_sql?: string;
  compliance_tags?: string[] | null;
}

interface BackendPerformanceWarning {
  type: string;
  severity: string;
  message: string;
  suggestion: string;
  estimated_cost?: number;
}

interface BackendDisambiguation {
  term: string;
  interpretations: {
    label: string;
    description: string;
    entity_id: string;
    confidence: number;
    is_role_default: boolean;
  }[];
}

interface BackendMetricSuggestion {
  metric_id: string;
  name: string;
  label: string;
  description: string;
  metric_type: string;
  sql_snippet: string;
  confidence: number; // 0-100
  reasons: string[];
  measures: { name: string; agg: string; expr: string; description?: string }[];
  dimensions: string[];
  filters: string[];
  group_name?: string;
}

interface BackendAnalysisResponse {
  request_id: string;
  processing_time_ms: number;
  sql_analysis?: unknown;
  table_suggestions?: BackendTableSuggestion[];
  join_suggestions?: BackendJoinSuggestion[];
  security_warnings?: BackendSecurityWarning[];
  performance_warnings?: BackendPerformanceWarning[];
  disambiguations?: BackendDisambiguation[];
  metric_suggestions?: BackendMetricSuggestion[];
}

// --- Mapping functions ---

function mapTable(b: BackendTableSuggestion): TableSuggestion {
  return {
    entity_id: b.table_id,
    name: b.table_name,
    confidence: b.confidence / 100,
    reasons: b.reasons ?? [],
    relevant_columns: (b.columns ?? []).map(c => ({
      name: c.name,
      data_type: c.data_type,
      description: c.description,
    })),
    match_type: 'exact',
  };
}

function mapJoin(b: BackendJoinSuggestion): JoinSuggestion {
  return {
    left_table: b.from_table,
    right_table: b.to_table,
    join_condition: b.join_condition,
    confidence: b.confidence / 100,
    source: (b.source === 'foreign_key' || b.source === 'usage_pattern' || b.source === 'inferred')
      ? b.source
      : 'inferred',
    sql_snippet: `JOIN ${b.to_table} ${b.to_alias ? b.to_alias + ' ' : ''}ON ${b.join_condition}`,
  };
}

function mapSecurity(b: BackendSecurityWarning): SecurityWarning {
  return {
    column: b.column,
    table: b.table,
    tag: b.type,
    severity: (['high', 'medium', 'low'].includes(b.severity) ? b.severity : 'medium') as SecurityWarning['severity'],
    description: b.message,
    remediation: b.suggestion,
    auto_fix_sql: b.auto_fix_sql,
  };
}

function mapPerformance(b: BackendPerformanceWarning): PerformanceWarning {
  return {
    type: b.type,
    severity: (['high', 'medium', 'low'].includes(b.severity) ? b.severity : 'medium') as PerformanceWarning['severity'],
    description: b.message,
    suggestion: b.suggestion,
    estimated_cost: b.estimated_cost,
  };
}

function mapMetric(b: BackendMetricSuggestion): MetricSuggestion {
  return {
    metric_id: b.metric_id,
    name: b.name,
    label: b.label,
    description: b.description,
    metric_type: b.metric_type,
    sql_snippet: b.sql_snippet,
    confidence: b.confidence / 100,
    reasons: b.reasons ?? [],
    measures: (b.measures ?? []).map(m => ({
      name: m.name,
      agg: m.agg,
      expr: m.expr,
      description: m.description,
    })),
    dimensions: b.dimensions ?? [],
    filters: b.filters ?? [],
    group_name: b.group_name,
  };
}

function mapResponse(data: BackendAnalysisResponse): SqlAnalysisResponse {
  return {
    tables: data.table_suggestions?.map(mapTable),
    joins: data.join_suggestions?.map(mapJoin),
    security: data.security_warnings?.map(mapSecurity),
    performance: data.performance_warnings?.map(mapPerformance),
    disambiguation: data.disambiguations as TermDisambiguation[] | undefined,
    metrics: data.metric_suggestions?.map(mapMetric),
  };
}

// --- Public API ---

export async function analyzeSql(
  sql: string,
  role?: string,
  include?: AnalysisComponent[],
  dialect?: string,
  signal?: AbortSignal,
): Promise<SqlAnalysisResponse> {
  const { data } = await client.post('/sql-assistant/analyze', {
    sql,
    user_role: role,
    include: include ?? ['tables', 'joins', 'security', 'performance', 'disambiguation', 'metrics'],
    dialect: dialect ?? 'bigquery',
  }, { signal });
  return mapResponse(data);
}

/** Lightweight SQL parse — no suggestions, no security, just structure. */
export async function parseSql(
  sql: string,
  cursorPosition?: number,
  dialect?: string,
  signal?: AbortSignal,
): Promise<SqlParseResult> {
  const { data } = await client.post('/sql-assistant/analyze/sql', {
    sql,
    cursor_position: cursorPosition,
    dialect: dialect ?? 'bigquery',
  }, { signal });
  return data;
}

export async function suggestTables(
  sql: string,
  role?: string,
  signal?: AbortSignal,
): Promise<TableSuggestion[]> {
  const { data } = await client.post('/sql-assistant/suggest/tables',
    { sql_fragment: sql, user_role: role },
    { signal },
  );
  const raw: BackendTableSuggestion[] = data.tables ?? data;
  return Array.isArray(raw) ? raw.map(mapTable) : [];
}

export async function suggestJoins(
  sql: string,
  role?: string,
  signal?: AbortSignal,
): Promise<JoinSuggestion[]> {
  const { data } = await client.post('/sql-assistant/suggest/joins',
    { sql_fragment: sql, user_role: role },
    { signal },
  );
  const raw: BackendJoinSuggestion[] = data.joins ?? data;
  return Array.isArray(raw) ? raw.map(mapJoin) : [];
}
