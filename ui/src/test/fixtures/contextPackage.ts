/**
 * Test fixture: a realistic ContextPackage for testing the stage extraction engine.
 */
import type { ContextPackage } from '../../api/types.ts';

export const MOCK_CONTEXT_PACKAGE: ContextPackage = {
  question: 'What is our total revenue by region?',
  confidence: 0.85,
  confidence_level: 'HIGH',
  business_concepts: [
    { concept: 'revenue', original_text: 'revenue', position: 22, type: 'metric', synonyms: ['sales', 'income'], confidence: 0.95 },
    { concept: 'region', original_text: 'region', position: 35, type: 'dimension', synonyms: ['area', 'territory'], confidence: 0.9 },
  ],
  semantic_mappings: [
    {
      concept: { concept: 'revenue', original_text: 'revenue', position: 22, type: 'metric', synonyms: [], confidence: 0.95 },
      glossary_term: { term_id: 'glossary:revenue', term_name: 'Revenue', definition: 'Total income from sales', match_type: 'exact', match_confidence: 0.98 },
      sql_expression: 'SUM(amount)',
      column_references: ['bigquery:proj.analytics.fct_orders.amount'],
      model_references: ['bigquery:proj.analytics.fct_orders'],
      confidence: 0.92,
      discovery_source: 'keyword',
    },
    {
      concept: { concept: 'region', original_text: 'region', position: 35, type: 'dimension', synonyms: [], confidence: 0.9 },
      glossary_term: { term_id: 'glossary:region', term_name: 'Region', definition: 'Geographic sales area', match_type: 'synonym', match_confidence: 0.85 },
      sql_expression: null,
      column_references: ['bigquery:proj.analytics.dim_regions.region_name'],
      model_references: ['bigquery:proj.analytics.dim_regions'],
      confidence: 0.88,
      discovery_source: 'keyword',
    },
    {
      concept: { concept: 'revenue', original_text: 'revenue', position: 22, type: 'metric', synonyms: [], confidence: 0.95 },
      glossary_term: null,
      sql_expression: null,
      column_references: [],
      model_references: [],
      confidence: 0.5,
    },
  ],
  recommended_tables: [
    {
      canonical_id: 'bigquery:proj.analytics.fct_orders',
      name: 'fct_orders',
      description: 'Fact table with all order transactions',
      relevance_score: 0.95,
      relevance_reason: 'Contains revenue amount column',
      columns: [
        { canonical_id: 'col:order_id', name: 'order_id', data_type: 'STRING', description: 'Primary key', role: 'key' },
        { canonical_id: 'col:amount', name: 'amount', data_type: 'FLOAT64', description: 'Transaction amount', role: 'measure', measure_agg: 'sum' },
        { canonical_id: 'col:order_date', name: 'order_date', data_type: 'DATE', description: 'Date of order', role: 'temporal' },
        { canonical_id: 'col:customer_id', name: 'customer_id', data_type: 'STRING', description: 'FK to customers', role: 'key' },
        { canonical_id: 'col:region_id', name: 'region_id', data_type: 'STRING', description: 'FK to regions', role: 'dimension' },
      ],
      row_count: 1000000,
      quality_score: 0.9,
      usage_frequency: 500,
      warnings: [],
      discovery_source: 'keyword',
    },
    {
      canonical_id: 'bigquery:proj.analytics.dim_regions',
      name: 'dim_regions',
      description: 'Region dimension table',
      relevance_score: 0.88,
      relevance_reason: 'Contains region dimension for grouping',
      columns: [
        { canonical_id: 'col:region_id2', name: 'region_id', data_type: 'STRING', description: 'Primary key', role: 'key' },
        { canonical_id: 'col:region_name', name: 'region_name', data_type: 'STRING', description: 'Region name', role: 'dimension' },
        { canonical_id: 'col:country', name: 'country', data_type: 'STRING', description: 'Country', role: 'dimension' },
      ],
      row_count: 50,
      quality_score: 0.95,
      usage_frequency: 300,
      warnings: [],
      discovery_source: 'keyword',
    },
    {
      canonical_id: 'bigquery:proj.analytics.dim_customers',
      name: 'dim_customers',
      description: 'Customer dimension table',
      relevance_score: 0.6,
      relevance_reason: 'Embedding match: customer segment related',
      columns: [
        { canonical_id: 'col:cust_id', name: 'customer_id', data_type: 'STRING', description: null, role: 'key' },
        { canonical_id: 'col:name', name: 'name', data_type: 'STRING', description: null, role: 'attribute' },
      ],
      row_count: 50000,
      quality_score: 0.85,
      usage_frequency: 200,
      warnings: [],
      discovery_source: 'embedding',
    },
  ],
  join_paths: [
    {
      tables: ['bigquery:proj.analytics.fct_orders', 'bigquery:proj.analytics.dim_regions'],
      table_names: ['fct_orders', 'dim_regions'],
      conditions: [{ left_column: 'region_id', right_column: 'region_id', join_type: 'INNER', confidence: 0.95, source: 'foreign_key' }],
      path_confidence: 0.95,
      path_length: 1,
    },
  ],
  example_queries: [
    {
      natural_language: 'Show total revenue by geographic region',
      sql: 'SELECT r.region_name, SUM(o.amount) FROM fct_orders o JOIN dim_regions r ON o.region_id = r.region_id GROUP BY 1',
      similarity_score: 0.92,
      tables_used: ['fct_orders', 'dim_regions'],
      verified: true,
    },
  ],
  prompt_context: 'Context for: What is our total revenue by region?\n\n## Tables\n...\n',
  user_context: null,
  intents: ['AGGREGATE', 'GROUP'],
  warnings: [],
  metric_definitions: [
    {
      id: 'metric:total_revenue',
      name: 'total_revenue',
      label: 'Total Revenue',
      description: 'Sum of all order amounts',
      metric_type: 'simple',
      measures: [{ id: 'm1', name: 'amount', agg: 'sum', expr: 'amount', description: 'Order amount' }],
      dimensions: ['region_name', 'order_date'],
      filters: [],
      sql_snippet: 'SUM(amount)',
      relevance_score: 0.9,
    },
  ],
  metadata: {
    embedding_discovery: {
      glossary_matches_count: 1,
      table_matches_count: 1,
      raw_matches_count: 2,
      search_time_ms: 45,
      total_candidates: 100,
      min_similarity_used: 0.3,
      raw_matches: [
        { entity_id: 'glossary:territory', entity_type: 'glossary_term', name: 'Territory', similarity_score: 0.72, match_source: 'semantic' },
        { entity_id: 'bigquery:proj.analytics.dim_customers', entity_type: 'table', name: 'dim_customers', similarity_score: 0.65, match_source: 'semantic' },
      ],
    },
    discovery_source_counts: { keyword: 2, embedding: 1 },
    total_processing_time_ms: 350,
  },
};

/** Minimal empty context package for testing edge cases */
export const EMPTY_CONTEXT_PACKAGE: ContextPackage = {
  question: 'Test',
  confidence: 0,
  confidence_level: 'UNCERTAIN',
  business_concepts: [],
  semantic_mappings: [],
  recommended_tables: [],
  join_paths: [],
  example_queries: [],
  prompt_context: '',
  user_context: null,
  intents: [],
  warnings: [],
};
