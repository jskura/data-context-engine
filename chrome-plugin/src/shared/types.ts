// Message types for inter-component communication

export interface SqlChangedMessage {
  type: "SQL_CHANGED";
  sql: string;
  timestamp?: number;
}

export interface ContextLoadingMessage {
  type: "CONTEXT_LOADING";
}

export interface ContextReadyMessage {
  type: "CONTEXT_READY";
  context: BatchContextResult;
}

export interface ContextErrorMessage {
  type: "CONTEXT_ERROR";
  error: string;
}

export interface PanelInitMessage {
  type: "PANEL_INIT";
}

export interface SearchMessage {
  type: "SEARCH";
  query: string;
  role?: string;
}

export interface SearchResultsMessage {
  type: "SEARCH_RESULTS";
  results: UnifiedSearchResponse;
}

export interface InsertSqlMessage {
  type: "INSERT_SQL";
  text: string;
  position?: number;
}

export interface InsertCompleteMessage {
  type: "INSERT_COMPLETE";
  success: boolean;
}

export interface DeepDiveMessage {
  type: "DEEP_DIVE";
  question: string;
  role?: string;
}

export interface DeepContextReadyMessage {
  type: "DEEP_CONTEXT_READY";
  context: any;
}

export interface FeedbackMessage {
  type: "FEEDBACK";
  entityId: string;
  signal: "positive" | "negative";
  context: Record<string, any>;
}

export interface ApiHealthyMessage {
  type: "API_HEALTHY";
}

export interface DiagnosticsMessage {
  type: "DIAGNOSTICS";
  data: Record<string, any>;
}

export type ServiceWorkerMessage =
  | SqlChangedMessage
  | ContextLoadingMessage
  | ContextReadyMessage
  | ContextErrorMessage
  | SearchResultsMessage
  | DeepContextReadyMessage
  | ApiHealthyMessage
  | DiagnosticsMessage;

export type PanelMessage =
  | PanelInitMessage
  | SearchMessage
  | InsertSqlMessage
  | DeepDiveMessage
  | FeedbackMessage;

// --- API Response types ---

export interface TableSearchResult {
  entity_id: string;
  name: string;
  description: string | null;
  confidence: number;
  match_type: "exact" | "prefix" | "contains";
  schema_name: string | null;
  dataset_name: string | null;
}

export interface TableSearchResponse {
  query: string;
  results: TableSearchResult[];
  total_found: number;
  took_ms: number;
}

export interface JoinSuggestion {
  from_table: string;
  to_table: string;
  join_type: string;
  join_condition: string;
  confidence: number;
  source: "foreign_key" | "similarity" | "usage_pattern";
}

export interface JoinDiscoveryResponse {
  table_id: string;
  joins: JoinSuggestion[];
  total_found: number;
  took_ms: number;
}

export interface ColumnSuggestion {
  canonical_id: string;
  name: string;
  table_name: string;
  data_type: string;
  description: string | null;
  relevance_score: number;
  sample_values: string[];
}

export interface ColumnSuggestResponse {
  context_tables: string[];
  suggestions: ColumnSuggestion[];
  total_found: number;
  took_ms: number;
}

export interface TermResolution {
  term: string;
  resolved_entity_id: string;
  resolved_name: string;
  entity_type: string;
  confidence: number;
  sql_expression: string | null;
  definition: string | null;
  alternatives: Record<string, any>[];
  needs_disambiguation: boolean;
}

export interface TermResolveResponse {
  term: string;
  resolution: TermResolution | null;
  took_ms: number;
}

export interface UnifiedSearchResult {
  entity_id?: string;
  id?: string;
  name: string;
  entity_type: string;
  confidence: number;
  relevance_score?: number;
  description?: string | null;
  sql_expression?: string | null;
  definition?: string | null;
  [key: string]: any;
}

export interface UnifiedSearchResponse {
  query: string;
  results: UnifiedSearchResult[];
  total_found: number;
  sources_searched: string[];
  needs_disambiguation: boolean;
  took_ms: number;
}

export interface BatchTableRequest {
  table_name: string;
  include_joins: boolean;
  include_columns: boolean;
  user_role: string | null;
  limit_joins: number;
  limit_columns: number;
}

export interface BatchTableResponse {
  table: TableSearchResponse;
  joins: JoinDiscoveryResponse | null;
  columns: ColumnSuggestResponse | null;
  took_ms: number;
}

// Aggregated context from multiple batch responses
export interface BatchContextResult {
  tables: Record<string, BatchTableResponse>;
  took_ms: number;
}
