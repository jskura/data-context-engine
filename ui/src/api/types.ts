// From EntityResponse in responses.py
export interface Entity {
  canonical_id: string;
  entity_type: string;
  name: string;
  source_system: string;
  extracted_at: string;
  properties: Record<string, unknown>;
}

// From RelationshipResponse in responses.py
export interface Relationship {
  source_id: string;
  target_id: string;
  relationship_type: string;
  confidence: number; // 0.0-1.0
  last_verified?: string;
  properties: Record<string, unknown>;
}

// From EntityWithRelationshipsResponse
export interface EntityWithRelationships {
  entity: Entity;
  relationships: Relationship[];
  neighbors?: Entity[];
  total_relationships: number;
}

// From PaginatedEntitiesResponse
export interface PaginatedEntities {
  entities: Entity[];
  total: number;
  offset: number;
  limit: number;
  has_more: boolean;
}

// From SearchResultItem + SearchResponse
export interface SearchResult {
  entity: Entity;
  score: number;
  matched_fields: string[];
}

export interface SearchResults {
  query: string;
  results: SearchResult[];
  total: number;
  took_ms: number;
}

// From GraphStatistics
export interface GraphStats {
  total_entities: number;
  total_relationships: number;
  entity_counts: Record<string, number>;
  relationship_counts: Record<string, number>;
  source_system_counts: Record<string, number>;
  last_extraction?: string;
  avg_edges_per_node?: number;
  cross_system_links?: number;
  isolated_nodes?: number;
  relationship_confidence?: Record<string, number>;
  usage_edges?: number;
  avg_usage_frequency?: number;
  density_target_progress?: number;
}

// From GraphHealthResponse in routers/graph_health.py
export interface GraphHealth {
  quality_score: number; // 0-100
  total_entities: number;
  total_relationships: number;
  edge_density: number;
  orphan_count: number;
  confidence_avg: number;
  low_confidence_count: number;
  cross_layer_percentage: number;
  tag_coverage_percentage: number;
  freshness_percentage: number;
  component_scores: Record<string, number>;
  relationship_type_distribution: Record<string, number>;
  timestamp: string;
}

// From GraphHealthTrendPoint + GraphHealthTrendsResponse
export interface GraphHealthTrend {
  date: string;
  quality_score: number;
  edge_density: number;
  confidence_avg: number;
  cross_layer_percentage: number;
  tag_coverage_percentage: number;
  freshness_percentage: number;
  total_entities: number;
  total_relationships: number;
}

export interface GraphHealthTrends {
  trends: GraphHealthTrend[];
  period_days: number;
  latest_score: number;
  score_change: number;
}

// Layer overview (from routers/layers.py)
export interface LayerSummary {
  layer: string;
  entity_count: number;
  relationship_count: number;
  entity_type_counts: { entity_type: string; count: number; percentage: number }[];
  coverage_percentage: number;
  health_score: number;
}

export interface LayerOverview {
  layers: Record<string, LayerSummary>;
}

// Fast Search (different shape from /search — flattened results, not wrapped)
export interface FastSearchResult {
  entity_id?: string;
  id?: string;
  name: string;
  entity_type: string;
  confidence?: number;
  relevance_score?: number;
  role_boost?: number;
  description?: string;
  source_system?: string;
  [key: string]: unknown;
}

export interface FastSearchResponse {
  query: string;
  results: FastSearchResult[];
  total_found: number;
  sources_searched: string[];
  needs_disambiguation: boolean;
  took_ms: number;
}

// Role types
export type UserRole = 'sales' | 'marketing' | 'finance' | 'engineering' | 'data' | 'executive';

// --- Lineage ---
export interface LineageNode {
  entity: Entity;
  depth: number;
  path: string[];
}

export interface LineageResponse {
  root_entity_id: string;
  direction: 'upstream' | 'downstream';
  max_depth: number;
  nodes: LineageNode[];
  relationships: Relationship[];
  total_nodes: number;
  truncated: boolean;
}

// --- Export (Cytoscape format) ---
export interface CytoscapeNode {
  data: {
    id: string;
    label: string;
    entity_type: string;
    source_system: string;
    total_join_frequency?: number;  // Join Paths mode: sum of edge frequencies
  };
}

export interface CytoscapeEdge {
  data: {
    source: string;
    target: string;
    relationship_type: string;
    confidence: number;
    // Join Paths mode extensions (present only on join edges)
    frequency?: number;
    co_occurrence_count?: number;
    join_count?: number;
    join_types?: string;        // JSON string: {"INNER": 400, "LEFT": 80}
    first_seen?: string;        // ISO datetime
    last_seen?: string;         // ISO datetime
  };
}

export interface CytoscapeExport {
  elements: {
    nodes: CytoscapeNode[];
    edges: CytoscapeEdge[];
  };
  metadata: {
    node_count: number;
    edge_count: number;
    exported_at: string;
    took_ms: number;
    max_frequency?: number;    // Join Paths mode: for opacity normalization
    warnings?: string[];       // e.g. "No join data available"
  };
}

// --- Graph Visualization Data ---
export interface GraphNode {
  id: string;
  label: string;
  type: string;
  source: string;
  properties: Record<string, unknown>;
}

export interface GraphEdge {
  source: string;
  target: string;
  type: string;
  properties: Record<string, unknown>;
}

export interface GraphData {
  nodes: GraphNode[];
  edges: GraphEdge[];
  total_nodes: number;
  total_edges: number;
}

// --- Glossary ---
export interface GlossaryTerm {
  canonical_id: string;
  entity_type: string;
  name: string;
  source_system: string;
  extracted_at: string;
  properties: Record<string, unknown>;
}

// --- Paths ---
export interface PathNode {
  canonical_id: string;
  entity_type: string;
  name: string;
  source_system: string;
  properties: Record<string, unknown>;
}

export interface PathRelationship {
  source_id: string;
  target_id: string;
  relationship_type: string;
  properties: Record<string, unknown>;
}

export interface PathScores {
  composite: number;
  hop_score: number;
  quality_score: number;
  freshness_score: number;
  usage_score: number;
  test_score: number;
}

export interface PathResult {
  path_id: string;
  nodes: PathNode[];
  relationships: PathRelationship[];
  hop_count: number;
  scores?: PathScores;
}

export interface FindPathsResponse {
  source_id: string;
  target_id: string;
  algorithm: string;
  max_hops: number;
  paths: PathResult[];
  total_paths_found: number;
  truncated: boolean;
  took_ms: number;
}

// --- Join Path Recommendations (from pathfinder/models.py) ---
export interface JoinStep {
  from_table: string;
  to_table: string;
  via_path: string[];
  nodes: PathNode[];
  relationships: PathRelationship[];
  join_type: string;
  score: number;
}

export interface PathRecommendation {
  recommendation_id: string;
  join_sequence: JoinStep[];
  total_hops: number;
  composite_score: number;
  notes: string[];
}

export interface RecommendPathsResponse {
  tables: string[];
  optimization_goal: string;
  recommendations: PathRecommendation[];
  warnings: string[];
  took_ms: number;
}

// --- Similarity ---
export interface SimilarEntity {
  entity: Entity;
  similarity_score: number;
  components?: Record<string, number>;
  matching_columns?: string[];
}

export interface SimilarEntitiesResponse {
  source_entity_id: string;
  similar_entities: SimilarEntity[];
  total_found: number;
  algorithm: string;
  min_score_threshold: number;
  took_ms: number;
}

export interface EntityComparisonResponse {
  entity_a: Entity;
  entity_b: Entity;
  similarity_score: number;
  components: Record<string, number>;
  column_comparison?: {
    common_columns: string[];
    only_in_a: string[];
    only_in_b: string[];
    type_mismatches: { column: string; type_a: string; type_b: string }[];
  };
  recommendation: string;
  algorithm: string;
}

export interface DuplicatePair {
  entity_a: Entity;
  entity_b: Entity;
  similarity_score: number;
  components: Record<string, number>;
  reason: string;
}

export interface DuplicatesResponse {
  duplicate_pairs: DuplicatePair[];
  total_pairs: number;
  threshold: number;
  scanned_entities: number;
  took_ms: number;
}

// --- Text Similarity Search ---
export interface TextSimilarityMatch {
  entity_id: string;
  name: string;
  entity_type: string;
  similarity_score: number;
  match_reason: string;
}

export interface TextSimilarityResponse {
  results: TextSimilarityMatch[];
  total_found: number;
  query: string;
  took_ms: number;
}

// --- Tags ---
export interface Tag {
  id: string;
  infotype: string;
  category: string;
  confidence: number;
  source: string;
  is_propagated: boolean;
  detected_at?: string;
}

export interface EntityTags {
  entity_id: string;
  tags: Tag[];
  total_tags: number;
  took_ms: number;
}

export interface TagSearchResult {
  entity_id: string;
  entity_type?: string;
  name?: string;
  tags: Tag[];
}

export interface TagSearchResponse {
  category: string;
  results: TagSearchResult[];
  total: number;
  took_ms: number;
}

// --- Impact ---
export interface ImpactedEntity {
  entity_id: string;
  entity_type?: string;
  name?: string;
  depth: number;
  path_confidence: number;
  tags: string[];
}

export interface ImpactAnalysisResponse {
  root_entity_id: string;
  affected_entities: ImpactedEntity[];
  total_affected: number;
  max_depth: number;
  took_ms: number;
}

// --- Patterns ---
export interface PatternParameter {
  name: string;
  type: string;
  description: string;
  required: boolean;
  default?: unknown;
  suggestions_key?: string;
}

export interface PatternSuggestions {
  entity_type: string[];
  source_system: string[];
  tag_category: string[];
}

export interface PatternTemplate {
  id: string;
  name: string;
  description: string;
  category: string;
  parameters: PatternParameter[];
}

export interface PatternMatch {
  entity_id?: string;
  entity_type?: string;
  name?: string;
  properties: Record<string, unknown>;
}

export interface PatternExecutionResponse {
  template_id: string;
  matches: PatternMatch[];
  total: number;
  took_ms: number;
}

// --- Feedback ---
export interface FeedbackStats {
  total_feedback: number;
  by_type: Record<string, number>;
  by_signal: Record<string, number>;
  by_source: Record<string, number>;
  unique_users: number;
  unprocessed_count: number;
  relationships_adjusted: number;
  patterns_created: number;
  period_days: number;
}

// --- Layer Health ---
export interface LayerHealth {
  layer: string;
  health_score: number;
  coverage_score: number;
  documentation_score: number;
  freshness_score: number;
  completeness_score: number;
  issues: string[];
  recommendations: string[];
  assessed_at: string;
}

export interface AllLayersHealth {
  layers: Record<string, LayerHealth>;
  overall_health_score: number;
  assessed_at: string;
}

// --- Discovery Source ---
export type DiscoverySource = 'keyword' | 'embedding' | 'hybrid';

export interface EmbeddingDiscoveryStats {
  glossary_matches_count: number;
  table_matches_count: number;
  raw_matches_count: number;
  search_time_ms: number;
  total_candidates: number;
  min_similarity_used: number;
  table_matches?: TableRecommendation[];
  glossary_matches?: Array<{
    term_id: string;
    term_name: string;
    definition: string;
    match_type: string;
    match_confidence: number;
    discovery_source: string;
  }>;
  raw_matches?: Array<{
    entity_id: string;
    entity_type: string;
    name: string;
    similarity_score: number;
    structural_score?: number;
    semantic_score?: number;
    match_source: string;
  }>;
}

// --- Component-Selectable Projection ---
export interface TableSelection {
  layer?: 'all' | 'physical' | 'logical';
  enrich_from?: string[];
  include_columns?: boolean;
}

export interface JoinSelection {
  physical_only?: boolean;
  max_paths?: number;
}

export interface MetricSelection {
  bind_to_physical?: boolean;
}

export interface GlossarySelection {
  grounded?: boolean;
}

export interface ComponentSelection {
  tables?: TableSelection;
  joins?: JoinSelection;
  metrics?: MetricSelection;
  glossary?: GlossarySelection;
  examples?: boolean;
  subgraph?: boolean;
}

export interface ProjectedTable {
  canonical_id: string;
  table_id: string;
  name: string;
  fqn: string;
  project_id: string;
  dataset_id: string;
  relevance_score: number;
  columns: ColumnDetail[];
  resolved_from?: string;
}

export interface ProjectedJoinCondition {
  left_column_name: string;
  right_column_name: string;
  join_type: string;
}

export interface ProjectedJoin {
  tables: string[];
  table_names: string[];
  conditions: ProjectedJoinCondition[];
  path_confidence: number;
  collapsed_through?: string[];
}

export interface ProjectedGlossaryTerm {
  glossary_term: {
    term_name: string;
    definition: string;
    sql_expression?: string;
  };
  column_references: string[];
}

export interface ProjectedContext {
  tables?: ProjectedTable[];
  joins?: ProjectedJoin[];
  glossary?: ProjectedGlossaryTerm[];
  metrics?: unknown[];
  examples?: unknown[];
  subgraph?: unknown;
  provenance?: Record<string, unknown>;
}

// --- Context Assembly ---
export interface ContextGenerationRequest {
  question: string;
  user_role?: string;
  max_tokens?: number;
  include_examples?: boolean;
  explanation_level?: string;
  enable_embeddings?: boolean;
  embedding_mode?: 'structural' | 'semantic' | 'hybrid';
  components?: ComponentSelection;
}

export interface BusinessConcept {
  concept: string;
  original_text: string;
  position: number;
  type: string; // metric, dimension, entity, filter, temporal
  synonyms: string[];
  confidence: number;
}

export interface SemanticMapping {
  concept: BusinessConcept;
  glossary_term: {
    term_id: string;
    term_name: string;
    definition: string;
    match_type: string;
    match_confidence: number;
  } | null;
  sql_expression: string | null;
  column_references: string[];
  model_references: string[];
  confidence: number;
  discovery_source?: DiscoverySource;
}

// --- Column Role (from ColumnRole enum in context/models.py) ---
export type ColumnRole = 'dimension' | 'measure' | 'key' | 'attribute' | 'temporal';

export interface ColumnDetail {
  canonical_id: string;
  name: string;
  data_type: string;
  description: string | null;
  role?: ColumnRole;
  measure_agg?: string;
  measure_expr?: string;
}

export interface TableRecommendation {
  canonical_id: string;
  name: string;
  description: string | null;
  relevance_score: number;
  relevance_reason: string;
  columns: ColumnDetail[];
  row_count: number | null;
  quality_score: number | null;
  usage_frequency: number;
  recommended_filters?: string[];
  warnings: string[];
  discovery_source?: DiscoverySource;
}

// --- Metric & Saved Query types (from context/models.py) ---
export interface MeasureInfo {
  id: string;
  name: string;
  agg: string;
  expr: string;
  description?: string;
  semantic_model?: string;
  column_id?: string | null;
}

export interface MetricDefinition {
  id: string;
  name: string;
  label: string;
  description: string;
  metric_type: string; // simple, derived, cumulative, ratio
  measures: MeasureInfo[];
  dimensions: string[];
  filters: string[];
  expression?: string | null;
  sql_snippet?: string | null;
  relevance_score: number;
}

export interface SavedQueryInfo {
  id: string;
  name: string;
  description: string;
  metrics: string[];
  group_by: string[];
  where: string[];
  relevance_score?: number;
}

export interface SqlGuidance {
  metric_expressions: Record<string, string>;
  recommended_aggregations: { column: string; agg: string }[];
  recommended_filters: { table?: string; condition: string; metric?: string }[];
  business_rules: string[];
  grain_hints: { table: string; grain: string }[];
}

export interface JoinPath {
  tables: string[];
  table_names: string[];
  conditions: { left_column: string; right_column: string; join_type: string; confidence: number; source: string }[];
  path_confidence: number;
  path_length: number;
}

export interface ExampleQuery {
  natural_language: string;
  sql: string;
  similarity_score: number;
  tables_used: string[];
  verified: boolean;
}

export interface ContextPackage {
  question: string;
  confidence: number;
  confidence_level: string;
  business_concepts: BusinessConcept[];
  semantic_mappings: SemanticMapping[];
  recommended_tables: TableRecommendation[];
  join_paths: JoinPath[];
  example_queries: ExampleQuery[];
  prompt_context: string;
  user_context: Record<string, unknown> | null;
  intents: string[];
  warnings: string[];
  metric_definitions?: MetricDefinition[];
  saved_queries?: SavedQueryInfo[];
  sql_guidance?: SqlGuidance;
  metadata?: {
    embedding_discovery?: EmbeddingDiscoveryStats;
    discovery_source_counts?: Record<string, number>;
    total_processing_time_ms?: number;
    [key: string]: unknown;
  };
}

export interface ContextGenerationResponse {
  question: string;
  context_package: ContextPackage;
  projected?: ProjectedContext | null;
  tables_included: number;
  columns_included: number;
  examples_included: number;
  token_estimate: number;
  explanation: Record<string, unknown> | null;
  took_ms: number;
}

// --- Context Search (ADK Agent) Types ---

export interface ContextSearchToolCall {
  tool_name: string;
  arguments: Record<string, unknown>;
  duration_ms: number;
}

export interface ContextSearchColumn {
  name: string;
  data_type?: string;
  description?: string;
  is_key: boolean;
  relevance?: string;
}

export interface ContextSearchTable {
  entity_id: string;
  name: string;
  description?: string;
  dataset?: string;
  columns: ContextSearchColumn[];
  relevance_reasoning: string;
  confidence: number;
}

export interface ContextSearchJoin {
  from_table: string;
  to_table: string;
  join_condition: string;
  confidence: number;
  source: string;
}

export interface ContextSearchConcept {
  concept: string;
  resolved_entity_id?: string;
  resolved_name?: string;
  definition?: string;
  confidence: number;
}

export interface ContextSearchExampleQuery {
  natural_language: string;
  sql: string;
  tables_used: string[];
}

export interface ContextSearchResultData {
  question: string;
  tables: ContextSearchTable[];
  joins: ContextSearchJoin[];
  concepts: ContextSearchConcept[];
  example_queries: ContextSearchExampleQuery[];
  sql_guidance: Record<string, string>;
  confidence: number;
  reasoning: string;
  tool_calls: ContextSearchToolCall[];
  processing_time_ms: number;
  model_used: string;
  error?: string;
}

export interface ContextSearchResponse {
  success: boolean;
  result?: ContextSearchResultData;
  processing_time_ms: number;
  error?: string;
}

export interface ContextSearchSSEEvent {
  event_type: 'tool_call' | 'tool_result' | 'reasoning' | 'result' | 'error';
  data: Record<string, unknown>;
  timestamp: number;
}

export interface TermLookupMatch {
  term_id: string;
  term_name: string;
  definition: string;
  match_type: string;
  confidence: number;
}

export interface TermLookupResponse {
  term: string;
  found: boolean;
  matches: TermLookupMatch[];
  related_terms: string[];
  column_mappings: string[];
}

// --- NL2SQL Pipeline Types (matched to backend Pydantic models) ---
export type ConceptType = 'METRIC' | 'ENTITY' | 'TEMPORAL' | 'FILTER' | 'RANKING' | 'AGGREGATION' | 'COMPARISON' | 'DIMENSION';

export interface ParsedConcept {
  text: string;
  type: ConceptType;
  confidence: number;
  normalized?: string;
  source?: string;
}

export interface DetectedIntent {
  type: string;
  confidence: number;
  secondary_intents: string[];
}

export interface AmbiguityOption {
  value: string;
  label: string;
  description: string;
}

export interface ClarificationNeeded {
  question: string;
  options: AmbiguityOption[];
  round: number;
  max_rounds: number;
}

/** A resolved clarification from a previous round. */
export interface Clarification {
  concept: string;
  resolved_to: string;
}

export interface ParseResponse {
  request_id: string;
  status: 'SUCCESS' | 'CLARIFICATION_NEEDED' | 'LOW_CONFIDENCE' | 'ERROR' | 'PARTIAL';
  concepts: ParsedConcept[];
  intent?: DetectedIntent;
  ambiguities: { concept: string; options: AmbiguityOption[]; clarification_question: string }[];
  clarification?: ClarificationNeeded;
  confidence_scores: Record<string, any>;
  resolved_terms: Record<string, string>;
  processing_time_ms: number;
}

export interface GlossaryMatch {
  term: string;
  glossary_id: string;
  confidence: number;
  match_type: string;
}

export interface TraversalStep {
  step: number;
  action: string;
  input?: string[];
  matches?: GlossaryMatch[];
  from?: string[];
  to?: string[];
  relationships?: string[];
}

export interface TraversalPath {
  algorithm: string;
  steps: TraversalStep[];
  statistics: { nodes_visited: number; edges_traversed: number; max_depth: number; time_ms: number };
}

export interface FoundTable {
  id: string;
  name: string;
  full_name?: string;
  relevance_score: number;
  reason: string;
  columns: string[];
  layer: string;
}

export interface TraverseResponse {
  request_id: string;
  status: string;
  traversal_path: TraversalPath;
  tables_found: FoundTable[];
  join_paths: { tables: string[]; condition: string; type: string; confidence: number }[];
  processing_time_ms: number;
}

export interface NL2SQLContextResponse {
  request_id: string;
  status: string;
  context_package: {
    schema: {
      tables: { name: string; full_name: string; description?: string; columns: { name: string; type: string; description?: string }[]; row_count?: number }[];
      relationships: { from: string; to: string; type: string }[];
    };
    semantic: {
      metrics: { name: string; expression: string; description?: string }[];
      dimensions: { name: string; table: string; key_column: string }[];
      business_terms: { term: string; definition: string; synonyms: string[]; related_columns: string[] }[];
    };
    temporal: { current_date: string; current_quarter?: string; fiscal_year_start_month: number };
    samples: { queries: { question: string; sql: string; similarity?: number }[]; values: Record<string, any[]> };
  };
  processing_time_ms: number;
}

export interface GenerateResponse {
  request_id: string;
  status: string;
  sql: string;
  explanation: string;
  confidence: number;
  alternatives: { description: string; sql: string; trade_off: string }[];
  llm_trace?: {
    model: string;
    turns: { turn: number; role: string; content: string; tokens: number }[];
    total_tokens: number;
    input_tokens: number;
    output_tokens: number;
    time_ms: number;
  };
  processing_time_ms: number;
}

export interface ValidateResponse {
  request_id: string;
  status: string;
  validation: {
    syntax_valid: boolean;
    tables_exist: boolean;
    columns_exist: boolean;
    permissions_ok: boolean;
    errors: string[];
  };
  execution_plan?: {
    estimated_bytes_processed: number;
    estimated_bytes_billed: number;
    estimated_cost_usd: number;
    stages: { stage: number; operation: string; table?: string; rows_estimated?: number }[];
  };
  warnings: string[];
  suggestions: string[];
  processing_time_ms: number;
}

export interface LlmTraceEntry {
  phase: string;
  prompt: string;
  response: string;
  model: string;
  tokens_prompt: number;
  tokens_completion: number;
  latency_ms: number;
}

// --- SQL Parse Result (lightweight, from /analyze/sql) ---
export interface DetectedTable {
  name: string;
  alias?: string;
  fully_qualified?: string;
  schema?: string;
}

export interface DetectedColumn {
  name: string;
  table_ref?: string;
  resolved_table?: string;
}

export interface IncompleteClause {
  type: string;        // "SELECT" | "FROM" | "JOIN_ON" | "WHERE" | "GROUP_BY" etc.
  position: number;
  context: string;
}

export interface SqlSyntaxError {
  message: string;
  position?: number;
  line?: number;
  column?: number;
}

export interface SqlParseResult {
  detected_tables: DetectedTable[];
  detected_columns: DetectedColumn[];
  incomplete_clauses: IncompleteClause[];
  ambiguous_terms: string[];
  syntax_errors: SqlSyntaxError[];
  is_valid: boolean;
}

// --- SQL Assistant Types ---
export interface TableSuggestion {
  entity_id: string;
  name: string;
  confidence: number;
  reasons: string[];
  relevant_columns: { name: string; data_type: string; description?: string }[];
  match_type: string;
}

export interface JoinSuggestion {
  left_table: string;
  right_table: string;
  join_condition: string;
  confidence: number;
  source: 'foreign_key' | 'usage_pattern' | 'inferred';
  sql_snippet: string;
}

export interface SecurityWarning {
  column: string;
  table: string;
  tag: string;
  severity: 'high' | 'medium' | 'low';
  description: string;
  remediation: string;
  auto_fix_sql?: string;
}

export interface PerformanceWarning {
  type: string;
  severity: 'high' | 'medium' | 'low';
  description: string;
  suggestion: string;
  estimated_cost?: number;
}

export interface TermDisambiguation {
  term: string;
  interpretations: {
    label: string;
    description: string;
    entity_id: string;
    confidence: number;
    is_role_default: boolean;
  }[];
}

export interface MetricSuggestion {
  metric_id: string;
  name: string;
  label: string;
  description: string;
  metric_type: string; // simple, derived, cumulative, ratio
  sql_snippet: string; // Ready-to-use SQL expression (e.g. "SUM(mrr_amount)")
  confidence: number;  // 0-1
  reasons: string[];
  measures: { name: string; agg: string; expr: string; description?: string }[];
  dimensions: string[];
  filters: string[];
  group_name?: string;
}

export interface SqlAnalysisResponse {
  tables?: TableSuggestion[];
  joins?: JoinSuggestion[];
  security?: SecurityWarning[];
  performance?: PerformanceWarning[];
  disambiguation?: TermDisambiguation[];
  metrics?: MetricSuggestion[];
}

// --- NL2 Metadata Chat Types ---
export interface ChatCitation {
  source: string;
  entity_id?: string;
  confidence?: number;
}

export interface ChatGraphData {
  nodes: { id: string; label: string; type: string; properties?: Record<string, unknown> }[];
  edges: { source: string; target: string; type: string; label?: string }[];
}

export interface ModelClarificationOption {
  id: string;
  label: string;
  description?: string;
  entity_type?: string;
}

export interface ModelClarification {
  question: string;
  options: ModelClarificationOption[];
  reason?: string;
  default_choice?: string;
  default_reason?: string;
}

export interface ModelChatResponse {
  answer: string;
  confidence: number;
  citations: ChatCitation[];
  graph_data?: ChatGraphData;
  follow_ups: string[];
  technical_details?: string;
  query_type: string;
  entities_referenced: string[];
  clarification?: ModelClarification;
  conversation_id?: string;
}

export interface ModelStatsResponse {
  total_entities: number;
  total_relationships: number;
  entity_types: Record<string, number>;
  relationship_types: Record<string, number>;
}

// --- Reasoning Event Types ---
export interface ReasoningEvent {
  event_id: string;
  event_type: string;
  agent_id: string;
  session_id?: string;
  user_id?: string;
  user_role?: string;
  chosen_entity_ids: string[];
  rejected_entity_ids: string[];
  relationship_ids_used: string[];
  rationale?: string;
  confidence: number;
  context_snapshot: Record<string, unknown>;
  user_accepted?: boolean;
  user_correction?: string;
}

// =====================================================
// Evaluation & Benchmarking Types (Phase 23.3)
// =====================================================

export type EvalType = 'nl2sql' | 'graph_traversal' | 'context_assembly' | 'nl2metadata';

export type EvalRunStatus = 'pass' | 'fail' | 'warning';

export interface EvalTypeSummary {
  eval_type: EvalType;
  display_name: string;
  total_runs: number;
  last_run_timestamp: string | null;
  last_run_status: EvalRunStatus | null;
}

export interface EvalRunSummary {
  run_id: string;
  eval_type: EvalType;
  timestamp: string;
  git_commit: string;
  git_branch: string;
  total_runs: number;
  questions: number;
  roles: number;
  success_rate: number;
  clarification_rate: number;
  error_rate: number;
  validation_pass_rate: number;
  table_match_rate: number;
  avg_confidence: number;
  avg_latency_ms: number;
  deltas: Record<string, number> | null;
}

export interface PaginatedEvalRuns {
  runs: EvalRunSummary[];
  total: number;
}

export interface CategoryStats {
  total: number;
  success_rate: number;
  clarification_rate: number;
  error_rate: number;
  avg_confidence: number;
}

export interface RoleStats {
  total: number;
  success_rate: number;
  avg_confidence: number;
}

export interface EvalResultItem {
  question_id: string;
  question_text: string;
  category: string;
  role: string;
  pipeline_status: 'SUCCESS' | 'CLARIFICATION_NEEDED' | 'LOW_CONFIDENCE' | 'ERROR';
  confidence: number | null;
  total_time_ms: number;
  concepts_extracted: string[];
  ambiguities_detected: string[];
  clarification_question: string | null;
  tables_selected: string[];
  join_paths_found: number;
  validation_pass: boolean | null;
  validation_errors: string[];
  table_match: boolean | null;
  disambiguation_correct: boolean | null;
  error_message: string | null;
}

export interface EvalRunDetail extends EvalRunSummary {
  by_category: Record<string, CategoryStats>;
  by_role: Record<string, RoleStats>;
  results: EvalResultItem[];
}

export interface TrendDataPoint {
  timestamp: string;
  git_commit: string;
  eval_type: EvalType;
  success_rate: number;
  avg_confidence: number;
  avg_latency_ms: number;
  validation_pass_rate: number;
  table_match_rate: number;
}

export interface BaselineScores {
  success_rate: number;
  avg_confidence: number;
  avg_latency_ms: number;
  validation_pass_rate: number;
  table_match_rate: number;
  established_at: string;
  run_id: string;
}

// =====================================================
// Evaluation Compare Types (Phase 23.4)
// =====================================================

export interface CategoryDiff {
  run_a: number;
  run_b: number;
  delta: number;
}

export interface RoleDiff {
  run_a: number;
  run_b: number;
  delta: number;
}

export interface ChangedQuestion {
  question_id: string;
  question_text: string;
  category: string;
  role: string;
  status_a: string;
  status_b: string;
  confidence_a: number | null;
  confidence_b: number | null;
}

export interface CompareResult {
  run_a: EvalRunSummary;
  run_b: EvalRunSummary;
  summary_deltas: Record<string, number>;
  by_category: Record<string, CategoryDiff>;
  by_role: Record<string, RoleDiff>;
  changed_questions: ChangedQuestion[];
}

export interface EvalResultsResponse {
  results: EvalResultItem[];
  total: number;
}

// =====================================================
// Wizard Types (Phase 25)
// =====================================================

export type GenerationStrategy = 'naive' | 'graph_enriched' | 'incremental';
export type DraftStatus = 'pending' | 'accepted' | 'edited' | 'rejected' | 'published';
export type PublishTarget = 'bigquery' | 'dataplex' | 'both';
export type JobStatus = 'pending' | 'running' | 'completed' | 'failed' | 'cancelled';

export interface GenerationRequest {
  entity_id: string;
  strategy?: GenerationStrategy;
  context_depth?: number;
  model?: string;
  instructions?: string;
  include_columns?: boolean;
  include_documented?: boolean;
}

export interface BatchGenerationRequest {
  entity_ids: string[];
  strategy?: GenerationStrategy;
  context_depth?: number;
  model?: string;
  instructions?: string;
  include_columns?: boolean;
  include_documented?: boolean;
}

export interface DraftVersion {
  version_id: string;
  entity_id: string;
  entity_type: string;
  entity_name: string;
  version_number: number;
  current_description: string | null;
  draft_description: string;
  status: DraftStatus;
  strategy: GenerationStrategy;
  model_used: string;
  instructions: string | null;
  generated_at: string;
  reviewed_at: string | null;
  reviewer_notes: string | null;
  confidence: number;
  context_snapshot: Record<string, unknown>;
  is_current: boolean;
}

export interface DraftSummary {
  version_id: string;
  entity_id: string;
  entity_type: string;
  entity_name: string;
  version_number: number;
  current_description: string | null;
  draft_description: string;
  status: DraftStatus;
  strategy: GenerationStrategy;
  model_used: string;
  generated_at: string;
  confidence: number;
  is_current: boolean;
}

export interface WizardJob {
  job_id: string;
  entity_id: string;
  status: JobStatus;
  created_at: string;
  completed_at: string | null;
  result: GenerationResult | null;
  error: string | null;
  progress: Record<string, number | string>;
}

export interface GenerationResult {
  table_draft: DraftSummary | null;
  column_drafts: DraftSummary[];
  skipped_count: number;
  context_stats: Record<string, number>;
  generation_time_ms: number;
}

export interface EditRequest {
  description: string;
  notes?: string;
}

export interface RegenerateRequest {
  instructions: string;
  model?: string;
}

export interface RejectRequest {
  reason?: string;
}

export interface PublishRequest {
  entity_ids: string[];
  targets?: PublishTarget;
  dry_run?: boolean;
}

export interface PublishResult {
  published: string[];
  failed: { entity_id: string; error: string }[];
  dry_run: boolean;
  targets_used: string[];
}

export interface WizardStats {
  total_entities: number;
  documented: number;
  undocumented: number;
  drafts_pending: number;
  drafts_accepted: number;
  drafts_published: number;
  drafts_rejected: number;
  coverage_pct: number;
  acceptance_rate: number;
  avg_confidence: number;
  by_type: Record<string, Record<string, number>>;
}

export interface DatasetCoverage {
  dataset_id: string;
  tables: { entity_id: string; name: string; has_description: boolean; draft_status: DraftStatus | null }[];
  table_coverage_pct: number;
  column_coverage_pct: number;
  total_tables: number;
  total_columns: number;
  documented_tables: number;
  documented_columns: number;
}

// --- Wizard Activity (Phase 22.6) ---

export type EntityGenerationStatus =
  | 'queued'
  | 'assembling'
  | 'generating'
  | 'completed'
  | 'failed';

export interface BatchProgress {
  total: number;
  completed: number;
  failed: number;
  current_entity_id: string | null;
  queued_entity_ids: string[];
}

export interface ActiveJob {
  job_id: string;
  entity_id: string;
  status: JobStatus;
  progress: BatchProgress | null;
  started_at: string;
  context_entity_ids: string[];
}

export interface WizardActivity {
  active_jobs: ActiveJob[];
  entity_statuses: Record<string, EntityGenerationStatus>;
}

export interface ContextEntity {
  entity_id: string;
  entity_type: string;
  name: string;
  contribution: string;
}

export interface ConfidenceBreakdown {
  base: number;
  lineage: boolean;
  glossary: boolean;
  dbt_docs: boolean;
  usage: boolean;
  quality: boolean;
}

export interface ContextBreakdown {
  entity_id: string;
  entity_name: string;
  strategy: GenerationStrategy;
  confidence: number;
  confidence_breakdown: ConfidenceBreakdown;
  categories: {
    upstream_lineage: ContextEntity[];
    downstream_lineage: ContextEntity[];
    glossary_terms: ContextEntity[];
    dbt_links: ContextEntity[];
    usage_stats: Record<string, unknown> | null;
    quality_info: Record<string, unknown> | null;
    tags: Array<{ key: string; value: string }>;
    semantic_layer: ContextEntity[];
  };
  all_entity_ids: string[];
}

export interface DraftStatusMap {
  statuses: Record<string, DraftStatus>;
  total: number;
}

// --- Ontology Editor Types ---

export interface OntologyGlossary {
  id: string;
  display_name: string;
  description: string;
  overview: string;
  source_type: string;
  created_at: string;
  updated_at: string;
  version: number;
  term_count?: number;
}

export interface OntologyCategory {
  id: string;
  glossary_id: string;
  display_name: string;
  description: string;
  parent_category_id: string | null;
  contacts: string[];
  source_type: string;
  created_at: string;
  updated_at: string;
  version: number;
  nesting_level: number;
  sync_status: string | null;
  last_synced_at: string | null;
  dataplex_entry_name: string | null;
}

export interface OntologyTerm {
  id: string;
  glossary_id: string;
  display_name: string;
  description: string;
  abbreviation: string;
  overview: string;
  category_id: string | null;
  contacts: string[];
  source_type: string;
  created_at: string;
  updated_at: string;
  version: number;
  sync_status: string | null;
  last_synced_at: string | null;
  dataplex_entry_name: string | null;
  sql_expression?: string;
}

export interface Paginated<T> {
  items: T[];
  total: number;
  offset: number;
  limit: number;
}

export interface SyncConfig {
  project_id: string;
  location: string;
  auth_method: string;
  glossary_mapping: Record<string, string>;
  enabled: boolean;
}

export interface SyncRun {
  run_id: string;
  glossary_id: string;
  status: string;
  started_at: string;
  completed_at: string | null;
  items_synced: number;
  items_failed: number;
  errors: string[];
}

export interface SyncReport {
  run_id: string;
  glossary_id: string;
  status: string;
  started_at: string;
  completed_at: string;
  total_items: number;
  synced_count: number;
  failed_count: number;
  skipped_count: number;
  errors: string[];
  warnings: string[];
}
