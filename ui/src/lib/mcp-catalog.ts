/**
 * MCP Catalog — static data layer for 6 servers, 24 tools, 12 resources, 9 prompts.
 * Also contains executeToolApi() that maps tool params → existing Graph API calls.
 */
import client from '../api/client.ts';

// ─── Types ───────────────────────────────────────────────────────────

export interface McpToolParam {
  name: string;
  type: 'string' | 'number' | 'boolean' | 'string[]';
  description: string;
  required?: boolean;
  default?: string | number | boolean;
  options?: string[];
}

export interface McpTool {
  id: string;
  name: string;
  description: string;
  server: string;
  params: McpToolParam[];
}

export interface McpServer {
  id: string;
  name: string;
  description: string;
  toolCount: number;
  transport: string;
  tools: string[]; // tool IDs
}

export interface McpResource {
  uri: string;
  name: string;
  description: string;
  category: 'Schema' | 'Stats' | 'Glossary' | 'Config';
  dynamic: boolean;
  staticData?: unknown;
  apiPath?: string;
}

export interface McpPrompt {
  id: string;
  name: string;
  description: string;
  params: { name: string; description: string; default?: string }[];
  steps: string[];
}

// ─── Servers ─────────────────────────────────────────────────────────

export const MCP_SERVERS: McpServer[] = [
  {
    id: 'kg-discovery',
    name: 'KG Discovery',
    description: 'Search, explore, and browse entities in the Knowledge Graph. Entity discovery, neighborhood exploration, similarity search, and graph statistics.',
    toolCount: 6,
    transport: 'stdio',
    tools: ['search_entities', 'get_entity_details', 'explore_neighborhood', 'find_similar_entities', 'get_graph_statistics', 'list_entities_by_layer'],
  },
  {
    id: 'kg-lineage',
    name: 'KG Lineage',
    description: 'Trace data lineage, analyze impact, find paths and joins. Upstream/downstream lineage, path finding, join discovery, term-to-table resolution, duplicate detection.',
    toolCount: 6,
    transport: 'stdio',
    tools: ['trace_lineage', 'analyze_impact', 'find_paths', 'discover_joins', 'find_duplicates', 'relate_terms'],
  },
  {
    id: 'kg-context',
    name: 'KG Context',
    description: 'Context assembly, glossary browsing, and semantic resolution. Generates rich context packages, resolves business terms, browses glossaries.',
    toolCount: 6,
    transport: 'stdio',
    tools: ['generate_context', 'resolve_business_term', 'browse_glossary', 'suggest_columns', 'traverse_graph', 'get_concept_resolutions'],
  },
  {
    id: 'kg-governance',
    name: 'KG Governance',
    description: 'Quality monitoring, tag governance, pattern inspection, and health metrics. Graph health assessment, tag management, governance patterns, export.',
    toolCount: 6,
    transport: 'stdio',
    tools: ['get_graph_health', 'query_tags', 'run_pattern_inspection', 'check_layer_health', 'submit_feedback', 'export_graph'],
  },
  {
    id: 'kg-nl2sql',
    name: 'KG NL2SQL',
    description: 'NL2SQL workflows: context generation, table/term catalogs, batch lookups, SQL intent reconstruction, query learning.',
    toolCount: 10,
    transport: 'stdio',
    tools: ['generate_sql_context', 'resolve_business_term_nl2sql', 'batch_table_context', 'list_all_tables', 'list_all_terms', 'discover_joins_nl2sql', 'suggest_columns_nl2sql', 'reconstruct_intent', 'record_query', 'get_concept_resolutions_nl2sql'],
  },
  {
    id: 'kg-metadata',
    name: 'KG Metadata',
    description: 'Metadata wizard and ontology management. Auto-generate descriptions, manage glossaries/terms, export in YAML/SKOS/Dataplex formats.',
    toolCount: 11,
    transport: 'stdio',
    tools: ['generate_description', 'generate_descriptions_batch', 'poll_wizard_job', 'list_drafts', 'accept_all_drafts', 'publish_all_drafts', 'get_wizard_stats', 'manage_glossary', 'manage_term', 'export_glossary', 'list_exporters'],
  },
];

// ─── Tools ───────────────────────────────────────────────────────────

export const MCP_TOOLS: McpTool[] = [
  // === kg-discovery ===
  {
    id: 'search_entities',
    name: 'search_entities',
    description: 'Unified search across all entity types with role-based personalization.',
    server: 'kg-discovery',
    params: [
      { name: 'query', type: 'string', description: 'Search text (entity names, descriptions, properties)', required: true },
      { name: 'entity_types', type: 'string', description: 'Comma-separated entity types to filter (e.g., "table,column")' },
      { name: 'user_role', type: 'string', description: 'Personalization role', options: ['sales', 'marketing', 'finance', 'engineering', 'data', 'executive'] },
      { name: 'fuzzy', type: 'boolean', description: 'Enable fuzzy matching', default: true },
      { name: 'limit', type: 'number', description: 'Maximum results', default: 20 },
    ],
  },
  {
    id: 'get_entity_details',
    name: 'get_entity_details',
    description: 'Get full details for an entity including relationships and tags.',
    server: 'kg-discovery',
    params: [
      { name: 'entity_id', type: 'string', description: 'The entity identifier', required: true },
      { name: 'include_relationships', type: 'boolean', description: 'Include entity relationships', default: true },
      { name: 'include_tags', type: 'boolean', description: 'Include entity tags', default: true },
    ],
  },
  {
    id: 'explore_neighborhood',
    name: 'explore_neighborhood',
    description: 'Explore entities reachable within N hops of a starting entity.',
    server: 'kg-discovery',
    params: [
      { name: 'entity_id', type: 'string', description: 'Starting entity identifier', required: true },
      { name: 'hops', type: 'number', description: 'Maximum traversal depth', default: 2 },
      { name: 'direction', type: 'string', description: 'Traversal direction', default: 'both', options: ['both', 'outgoing', 'incoming'] },
      { name: 'entity_types', type: 'string', description: 'Comma-separated entity types to filter results' },
    ],
  },
  {
    id: 'find_similar_entities',
    name: 'find_similar_entities',
    description: 'Find entities similar to a given entity or text query.',
    server: 'kg-discovery',
    params: [
      { name: 'entity_id', type: 'string', description: 'Find entities similar to this entity' },
      { name: 'text_query', type: 'string', description: 'Find entities similar to this text description' },
      { name: 'algorithm', type: 'string', description: 'Similarity algorithm', default: 'structural', options: ['structural', 'embedding'] },
      { name: 'min_score', type: 'number', description: 'Minimum similarity score 0.0-1.0', default: 0.5 },
    ],
  },
  {
    id: 'get_graph_statistics',
    name: 'get_graph_statistics',
    description: 'Get overall knowledge graph statistics and health metrics.',
    server: 'kg-discovery',
    params: [
      { name: 'include_layer_breakdown', type: 'boolean', description: 'Include per-layer entity/relationship counts', default: false },
    ],
  },
  {
    id: 'list_entities_by_layer',
    name: 'list_entities_by_layer',
    description: 'List entities belonging to a specific architectural layer.',
    server: 'kg-discovery',
    params: [
      { name: 'layer', type: 'string', description: 'Layer name', required: true, options: ['physical', 'logical', 'semantic', 'business', 'metadata'] },
      { name: 'entity_type', type: 'string', description: 'Filter by entity type within the layer' },
      { name: 'limit', type: 'number', description: 'Maximum results per page', default: 50 },
      { name: 'offset', type: 'number', description: 'Pagination offset', default: 0 },
    ],
  },
  // === kg-lineage ===
  {
    id: 'trace_lineage',
    name: 'trace_lineage',
    description: 'Trace upstream or downstream data lineage from an entity. Returns a DAG of lineage relationships.',
    server: 'kg-lineage',
    params: [
      { name: 'entity_id', type: 'string', description: 'Entity identifier', required: true },
      { name: 'direction', type: 'string', description: 'Traversal direction', default: 'upstream', options: ['upstream', 'downstream'] },
      { name: 'max_depth', type: 'number', description: 'Maximum traversal depth', default: 5 },
      { name: 'relationship_types', type: 'string', description: 'Comma-separated relationship types to follow' },
    ],
  },
  {
    id: 'analyze_impact',
    name: 'analyze_impact',
    description: 'Analyze downstream impact of changes to an entity. Shows all affected entities with tag propagation.',
    server: 'kg-lineage',
    params: [
      { name: 'entity_id', type: 'string', description: 'Entity identifier', required: true },
      { name: 'max_depth', type: 'number', description: 'Maximum depth', default: 5 },
      { name: 'include_tags', type: 'boolean', description: 'Include tag propagation details', default: true },
    ],
  },
  {
    id: 'find_paths',
    name: 'find_paths',
    description: 'Find paths between two entities. Supports shortest, all, and optimal path algorithms.',
    server: 'kg-lineage',
    params: [
      { name: 'from_entity', type: 'string', description: 'Starting entity ID', required: true },
      { name: 'to_entity', type: 'string', description: 'Target entity ID', required: true },
      { name: 'algorithm', type: 'string', description: 'Path algorithm', default: 'shortest', options: ['shortest', 'all', 'optimal'] },
      { name: 'max_hops', type: 'number', description: 'Maximum hops', default: 6 },
    ],
  },
  {
    id: 'discover_joins',
    name: 'discover_joins',
    description: 'Discover join relationships for tables. Single table joins or optimal join paths for multiple tables.',
    server: 'kg-lineage',
    params: [
      { name: 'table_id', type: 'string', description: 'Single table entity ID (use this OR tables)' },
      { name: 'tables', type: 'string', description: 'Comma-separated table IDs for multi-table join paths (use this OR table_id)' },
      { name: 'limit', type: 'number', description: 'Maximum results', default: 10 },
    ],
  },
  {
    id: 'find_duplicates',
    name: 'find_duplicates',
    description: 'Detect potential duplicate entities by structural and semantic similarity.',
    server: 'kg-lineage',
    params: [
      { name: 'threshold', type: 'number', description: 'Similarity threshold 0.0-1.0', default: 0.7 },
      { name: 'entity_types', type: 'string', description: 'Comma-separated entity types to check' },
      { name: 'limit', type: 'number', description: 'Maximum results', default: 20 },
    ],
  },
  {
    id: 'relate_terms',
    name: 'relate_terms',
    description: 'Show how two business terms relate and how to join their physical tables. Resolves both terms, finds the semantic path between them, and discovers the physical SQL join path.',
    server: 'kg-lineage',
    params: [
      { name: 'term_a', type: 'string', description: 'First business term (e.g., "revenue")', required: true },
      { name: 'term_b', type: 'string', description: 'Second business term (e.g., "customers")', required: true },
      { name: 'user_role', type: 'string', description: 'Personalization role for disambiguation', options: ['sales', 'marketing', 'finance', 'engineering', 'data', 'executive'] },
      { name: 'max_hops', type: 'number', description: 'Max hops for semantic path search', default: 6 },
    ],
  },
  // === kg-context ===
  {
    id: 'generate_context',
    name: 'generate_context',
    description: 'Generate a rich context package for answering a natural language question. 7-step pipeline: concept extraction → glossary → semantic → logical → physical → joins → packaging.',
    server: 'kg-context',
    params: [
      { name: 'question', type: 'string', description: 'The natural language question', required: true },
      { name: 'user_role', type: 'string', description: 'Personalization role', options: ['sales', 'marketing', 'finance', 'engineering', 'data', 'executive'] },
      { name: 'max_tables', type: 'number', description: 'Maximum tables in context', default: 10 },
      { name: 'extraction_strategy', type: 'string', description: 'Concept extraction strategy', options: ['regex', 'embedding', 'llm_hybrid'] },
      { name: 'include_lineage', type: 'boolean', description: 'Include lineage information', default: true },
      { name: 'include_examples', type: 'boolean', description: 'Include sample queries', default: true },
    ],
  },
  {
    id: 'resolve_business_term',
    name: 'resolve_business_term',
    description: 'Resolve a business term to its definition, SQL expression, and physical data assets.',
    server: 'kg-context',
    params: [
      { name: 'term', type: 'string', description: 'The business term to resolve (e.g., "revenue", "churn rate")', required: true },
      { name: 'user_role', type: 'string', description: 'Personalization role for disambiguation', options: ['sales', 'marketing', 'finance', 'engineering', 'data', 'executive'] },
    ],
  },
  {
    id: 'browse_glossary',
    name: 'browse_glossary',
    description: 'Browse the business glossary. Search terms, list glossaries/categories/terms, or get term details.',
    server: 'kg-context',
    params: [
      { name: 'action', type: 'string', description: 'Action to perform', required: true, options: ['search', 'list_glossaries', 'list_categories', 'list_terms', 'get_term'] },
      { name: 'query', type: 'string', description: 'Search text (for action="search")' },
      { name: 'glossary_id', type: 'string', description: 'Glossary ID (for "list_categories" and "list_terms")' },
      { name: 'term_id', type: 'string', description: 'Term ID (for action="get_term")' },
      { name: 'include_synonyms', type: 'boolean', description: 'Include synonyms in term details', default: true },
    ],
  },
  {
    id: 'suggest_columns',
    name: 'suggest_columns',
    description: 'Suggest relevant columns for specified tables, ranked by key status and usage.',
    server: 'kg-context',
    params: [
      { name: 'table_ids', type: 'string', description: 'Comma-separated table entity IDs', required: true },
      { name: 'keyword', type: 'string', description: 'Optional keyword to filter suggestions' },
      { name: 'limit', type: 'number', description: 'Maximum suggestions', default: 20 },
    ],
  },
  {
    id: 'traverse_graph',
    name: 'traverse_graph',
    description: 'Deep 4-layer graph traversal from starting entities through Business→Semantic→Logical→Physical layers.',
    server: 'kg-context',
    params: [
      { name: 'start_entities', type: 'string', description: 'Comma-separated entity IDs to start from', required: true },
      { name: 'strategies', type: 'string', description: 'Comma-separated traversal strategies' },
      { name: 'max_depth', type: 'number', description: 'Maximum traversal depth', default: 4 },
      { name: 'min_confidence', type: 'number', description: 'Minimum confidence threshold 0.0-1.0', default: 0.3 },
    ],
  },
  {
    id: 'get_concept_resolutions',
    name: 'get_concept_resolutions',
    description: 'Query learned concept-to-entity resolutions. Shows how ambiguous terms were historically resolved.',
    server: 'kg-context',
    params: [
      { name: 'concept', type: 'string', description: 'The concept or business term to look up', required: true },
      { name: 'role', type: 'string', description: 'Filter by user role', options: ['sales', 'marketing', 'finance', 'engineering', 'data', 'executive'] },
      { name: 'limit', type: 'number', description: 'Maximum resolutions', default: 10 },
    ],
  },
  // === kg-governance ===
  {
    id: 'get_graph_health',
    name: 'get_graph_health',
    description: 'Get composite graph quality score (0-100) with density, confidence, freshness metrics.',
    server: 'kg-governance',
    params: [
      { name: 'include_trends', type: 'boolean', description: 'Include historical trend data', default: false },
      { name: 'trend_days', type: 'number', description: 'Days of trend history', default: 30 },
      { name: 'include_layer_health', type: 'boolean', description: 'Include per-layer health breakdown', default: false },
    ],
  },
  {
    id: 'query_tags',
    name: 'query_tags',
    description: 'Search entities by tag category (PII, SENSITIVE, etc.) or get all tags for a specific entity.',
    server: 'kg-governance',
    params: [
      { name: 'action', type: 'string', description: 'Action — "search" or "get"', required: true, options: ['search', 'get'] },
      { name: 'category', type: 'string', description: 'Tag category (for action="search")' },
      { name: 'entity_id', type: 'string', description: 'Entity ID (for action="get")' },
      { name: 'min_confidence', type: 'number', description: 'Minimum confidence (for action="search")' },
    ],
  },
  {
    id: 'run_pattern_inspection',
    name: 'run_pattern_inspection',
    description: 'Execute a governance pattern inspection. Find PII exposure, orphans, stale entities, etc.',
    server: 'kg-governance',
    params: [
      { name: 'pattern', type: 'string', description: 'Pattern template ID', required: true, options: ['find-pii-exposure', 'find-untagged-downstream', 'find-orphan-entities', 'find-low-confidence-paths', 'find-stale-entities', 'find-cross-system-gaps'] },
      { name: 'parameters', type: 'string', description: 'Pattern-specific parameters as JSON' },
      { name: 'limit', type: 'number', description: 'Maximum results', default: 100 },
    ],
  },
  {
    id: 'check_layer_health',
    name: 'check_layer_health',
    description: 'Check health of a specific graph layer. Quality metrics, orphan detection, or detailed stats.',
    server: 'kg-governance',
    params: [
      { name: 'layer', type: 'string', description: 'Layer name', required: true, options: ['physical', 'logical', 'semantic', 'business', 'metadata'] },
      { name: 'action', type: 'string', description: 'Action to perform', default: 'health', options: ['health', 'orphans', 'metrics'] },
      { name: 'limit', type: 'number', description: 'Max orphan results (for action="orphans")', default: 50 },
    ],
  },
  {
    id: 'submit_feedback',
    name: 'submit_feedback',
    description: 'Submit feedback on an entity for confidence adjustment via the learning loop.',
    server: 'kg-governance',
    params: [
      { name: 'entity_id', type: 'string', description: 'Entity to provide feedback on', required: true },
      { name: 'signal', type: 'string', description: 'Feedback signal', required: true, options: ['positive', 'negative', 'correction'] },
      { name: 'feedback_type', type: 'string', description: 'Type of feedback', required: true, options: ['relevance', 'accuracy', 'completeness'] },
      { name: 'details', type: 'string', description: 'Additional details' },
    ],
  },
  {
    id: 'export_graph',
    name: 'export_graph',
    description: 'Export a graph subset in visualization-ready format (Cytoscape.js, D3, GraphML).',
    server: 'kg-governance',
    params: [
      { name: 'format', type: 'string', description: 'Export format', required: true, options: ['cytoscape', 'd3', 'graphml'] },
      { name: 'entity_ids', type: 'string', description: 'Comma-separated entity IDs to include' },
      { name: 'max_nodes', type: 'number', description: 'Maximum nodes to export', default: 100 },
    ],
  },
  // === kg-nl2sql ===
  {
    id: 'generate_sql_context',
    name: 'generate_sql_context',
    description: 'Generate a full context package for answering a natural language question with SQL. 7-step pipeline.',
    server: 'kg-nl2sql',
    params: [
      { name: 'question', type: 'string', description: 'The natural language question', required: true },
      { name: 'user_role', type: 'string', description: 'Personalization role', options: ['sales', 'marketing', 'finance', 'engineering', 'data', 'executive'] },
      { name: 'max_tables', type: 'number', description: 'Maximum tables in context', default: 10 },
      { name: 'extraction_strategy', type: 'string', description: 'Concept extraction strategy', options: ['regex', 'embedding', 'llm_hybrid'] },
      { name: 'include_lineage', type: 'boolean', description: 'Include lineage information', default: true },
      { name: 'include_examples', type: 'boolean', description: 'Include sample queries', default: true },
      { name: 'components', type: 'string', description: 'JSON string for projected context' },
    ],
  },
  {
    id: 'resolve_business_term_nl2sql',
    name: 'resolve_business_term',
    description: 'Resolve a business term to its definition, SQL expression, and physical data assets.',
    server: 'kg-nl2sql',
    params: [
      { name: 'term', type: 'string', description: 'The business term to resolve', required: true },
      { name: 'user_role', type: 'string', description: 'Personalization role', options: ['sales', 'marketing', 'finance', 'engineering', 'data', 'executive'] },
    ],
  },
  {
    id: 'batch_table_context',
    name: 'batch_table_context',
    description: 'Get table search + joins + columns in a single call. Ideal for interactive SQL assistance.',
    server: 'kg-nl2sql',
    params: [
      { name: 'table_name', type: 'string', description: 'Table name to search for', required: true },
      { name: 'include_joins', type: 'boolean', description: 'Include join relationships', default: true },
      { name: 'include_columns', type: 'boolean', description: 'Include column suggestions', default: true },
      { name: 'limit_joins', type: 'number', description: 'Max join results', default: 5 },
      { name: 'limit_columns', type: 'number', description: 'Max column results', default: 20 },
    ],
  },
  {
    id: 'list_all_tables',
    name: 'list_all_tables',
    description: 'List all tables, views, and dbt models in the knowledge graph.',
    server: 'kg-nl2sql',
    params: [],
  },
  {
    id: 'list_all_terms',
    name: 'list_all_terms',
    description: 'List all business glossary terms with definitions and SQL expressions.',
    server: 'kg-nl2sql',
    params: [],
  },
  {
    id: 'discover_joins_nl2sql',
    name: 'discover_joins',
    description: 'Discover join relationships between tables for SQL queries.',
    server: 'kg-nl2sql',
    params: [
      { name: 'table_id', type: 'string', description: 'Single table entity ID' },
      { name: 'tables', type: 'string', description: 'Comma-separated table IDs for multi-table joins' },
      { name: 'limit', type: 'number', description: 'Maximum results', default: 10 },
    ],
  },
  {
    id: 'suggest_columns_nl2sql',
    name: 'suggest_columns',
    description: 'Suggest relevant columns for tables, ranked by key status and usage.',
    server: 'kg-nl2sql',
    params: [
      { name: 'table_ids', type: 'string', description: 'Comma-separated table entity IDs', required: true },
      { name: 'keyword', type: 'string', description: 'Keyword to filter columns' },
      { name: 'limit', type: 'number', description: 'Maximum suggestions', default: 20 },
    ],
  },
  {
    id: 'reconstruct_intent',
    name: 'reconstruct_intent',
    description: 'Reconstruct natural language intent from a SQL query. Useful for audit logs and documentation.',
    server: 'kg-nl2sql',
    params: [
      { name: 'sql', type: 'string', description: 'The SQL query to analyze', required: true },
      { name: 'persist', type: 'boolean', description: 'Persist result as QueryRecord', default: false },
    ],
  },
  {
    id: 'record_query',
    name: 'record_query',
    description: 'Record a question→SQL pair for the learning loop.',
    server: 'kg-nl2sql',
    params: [
      { name: 'question', type: 'string', description: 'The natural language question', required: true },
      { name: 'sql', type: 'string', description: 'The generated SQL query', required: true },
      { name: 'request_id', type: 'string', description: 'Pipeline request ID' },
      { name: 'user_role', type: 'string', description: 'User role for learning' },
    ],
  },
  {
    id: 'get_concept_resolutions_nl2sql',
    name: 'get_concept_resolutions',
    description: 'Query learned concept-to-entity resolutions for disambiguation.',
    server: 'kg-nl2sql',
    params: [
      { name: 'concept', type: 'string', description: 'The concept to look up', required: true },
      { name: 'role', type: 'string', description: 'Filter by user role' },
      { name: 'limit', type: 'number', description: 'Maximum resolutions', default: 10 },
    ],
  },
  // === kg-metadata ===
  {
    id: 'generate_description',
    name: 'generate_description',
    description: 'Auto-generate descriptions for a table and its columns using graph context.',
    server: 'kg-metadata',
    params: [
      { name: 'entity_id', type: 'string', description: 'Table/view/dbt_model entity ID', required: true },
      { name: 'instructions', type: 'string', description: 'Extra instructions for the LLM' },
      { name: 'model', type: 'string', description: 'LLM model override' },
    ],
  },
  {
    id: 'generate_descriptions_batch',
    name: 'generate_descriptions_batch',
    description: 'Batch description generation for multiple tables.',
    server: 'kg-metadata',
    params: [
      { name: 'entity_ids', type: 'string', description: 'Comma-separated table entity IDs', required: true },
      { name: 'instructions', type: 'string', description: 'Extra instructions for the LLM' },
    ],
  },
  {
    id: 'poll_wizard_job',
    name: 'poll_wizard_job',
    description: 'Poll a wizard generation job for status and results.',
    server: 'kg-metadata',
    params: [
      { name: 'job_id', type: 'string', description: 'Job ID from generate_description', required: true },
    ],
  },
  {
    id: 'list_drafts',
    name: 'list_drafts',
    description: 'List generated description drafts with optional filtering.',
    server: 'kg-metadata',
    params: [
      { name: 'status', type: 'string', description: 'Filter by status', options: ['pending', 'accepted', 'edited', 'rejected', 'published'] },
      { name: 'entity_type', type: 'string', description: 'Filter by entity type', options: ['table', 'column', 'view', 'dbt_model'] },
      { name: 'limit', type: 'number', description: 'Maximum drafts', default: 50 },
    ],
  },
  {
    id: 'accept_all_drafts',
    name: 'accept_all_drafts',
    description: 'Accept all pending description drafts.',
    server: 'kg-metadata',
    params: [],
  },
  {
    id: 'publish_all_drafts',
    name: 'publish_all_drafts',
    description: 'Publish all accepted/edited drafts to BigQuery and/or Dataplex.',
    server: 'kg-metadata',
    params: [
      { name: 'targets', type: 'string', description: 'Publish targets', default: 'both', options: ['bigquery', 'dataplex', 'both'] },
      { name: 'dry_run', type: 'boolean', description: 'Simulate without changes', default: false },
    ],
  },
  {
    id: 'get_wizard_stats',
    name: 'get_wizard_stats',
    description: 'Get documentation coverage and generation statistics.',
    server: 'kg-metadata',
    params: [],
  },
  {
    id: 'manage_glossary',
    name: 'manage_glossary',
    description: 'Create, list, get, or delete ontology glossaries.',
    server: 'kg-metadata',
    params: [
      { name: 'action', type: 'string', description: 'Action to perform', required: true, options: ['create', 'list', 'get', 'delete'] },
      { name: 'glossary_id', type: 'string', description: 'Glossary ID (for get/delete, optional for create)' },
      { name: 'display_name', type: 'string', description: 'Display name (for create)' },
      { name: 'description', type: 'string', description: 'Description (for create)' },
    ],
  },
  {
    id: 'manage_term',
    name: 'manage_term',
    description: 'Create, list, get, or delete glossary terms.',
    server: 'kg-metadata',
    params: [
      { name: 'action', type: 'string', description: 'Action to perform', required: true, options: ['create', 'list', 'get', 'delete'] },
      { name: 'glossary_id', type: 'string', description: 'Glossary ID (for create/list)' },
      { name: 'term_id', type: 'string', description: 'Term ID (for get/delete)' },
      { name: 'display_name', type: 'string', description: 'Display name (for create)' },
      { name: 'description', type: 'string', description: 'Term description (for create)' },
      { name: 'abbreviation', type: 'string', description: 'Common abbreviation (for create)' },
      { name: 'category_id', type: 'string', description: 'Category ID (for create)' },
    ],
  },
  {
    id: 'export_glossary',
    name: 'export_glossary',
    description: 'Export a glossary in YAML, SKOS, or Dataplex format.',
    server: 'kg-metadata',
    params: [
      { name: 'glossary_id', type: 'string', description: 'Glossary ID to export', required: true },
      { name: 'format', type: 'string', description: 'Export format', default: 'yaml', options: ['yaml', 'skos', 'dataplex'] },
      { name: 'options', type: 'string', description: 'Format-specific options as JSON' },
    ],
  },
  {
    id: 'list_exporters',
    name: 'list_exporters',
    description: 'List available glossary export formats and capabilities.',
    server: 'kg-metadata',
    params: [],
  },
];

// ─── Resources ───────────────────────────────────────────────────────

export const MCP_RESOURCES: McpResource[] = [
  // Schema (7)
  {
    uri: 'kg://schema/entity-types',
    name: 'Entity Types',
    description: 'All 31 entity types supported by the knowledge graph.',
    category: 'Schema',
    dynamic: false,
    staticData: [
      'table', 'column', 'dataset', 'project', 'view', 'materialized_view',
      'dbt_model', 'dbt_source', 'dbt_seed', 'dbt_snapshot', 'dbt_test', 'dbt_exposure', 'dbt_metric',
      'dataform_table', 'dataform_view', 'dataform_incremental', 'dataform_assertion', 'dataform_declaration',
      'catalog_entry', 'tag_template', 'policy_tag', 'glossary_entry', 'glossary_term', 'glossary_category',
      'lineage_process', 'lineage_run',
      'business_term', 'business_metric', 'business_rule', 'semantic_concept', 'semantic_mapping',
    ],
  },
  {
    uri: 'kg://schema/relationship-types',
    name: 'Relationship Types',
    description: 'All 40+ relationship types for entity connections.',
    category: 'Schema',
    dynamic: false,
    staticData: [
      'CONTAINS', 'BELONGS_TO', 'DEPENDS_ON', 'TRANSFORMS', 'REFERENCES',
      'HAS_COLUMN', 'HAS_TAG', 'DEFINES', 'IMPLEMENTS', 'SAME_AS',
      'DERIVES_FROM', 'FEEDS_INTO', 'TESTS', 'EXPOSES', 'DOCUMENTS',
      'HAS_LINEAGE', 'CO_OCCURS_WITH', 'SIMILAR_TO', 'JOINS_WITH',
    ],
  },
  {
    uri: 'kg://schema/layers',
    name: 'Graph Layers',
    description: 'The 5 architectural layers and their entity type mappings.',
    category: 'Schema',
    dynamic: false,
    staticData: [
      { layer: 'physical', types: ['table', 'column', 'dataset', 'project', 'view', 'materialized_view'] },
      { layer: 'logical', types: ['dbt_model', 'dbt_source', 'dbt_seed', 'dbt_snapshot', 'dataform_table', 'dataform_view', 'dataform_incremental'] },
      { layer: 'semantic', types: ['semantic_concept', 'semantic_mapping', 'glossary_term', 'glossary_category'] },
      { layer: 'business', types: ['business_term', 'business_metric', 'business_rule'] },
      { layer: 'metadata', types: ['catalog_entry', 'tag_template', 'policy_tag', 'lineage_process', 'lineage_run'] },
    ],
  },
  {
    uri: 'kg://schema/roles',
    name: 'Personalization Roles',
    description: 'The 6 user roles for personalized results.',
    category: 'Schema',
    dynamic: false,
    staticData: [
      { role: 'sales', description: 'Revenue, pipeline, customer metrics' },
      { role: 'marketing', description: 'Campaigns, attribution, conversion' },
      { role: 'finance', description: 'P&L, budgets, forecasting' },
      { role: 'engineering', description: 'Infrastructure, pipelines, data quality' },
      { role: 'data', description: 'All domains, technical depth' },
      { role: 'executive', description: 'High-level KPIs, cross-functional' },
    ],
  },
  {
    uri: 'kg://schema/extraction-strategies',
    name: 'Extraction Strategies',
    description: 'Concept extraction strategies for context assembly.',
    category: 'Schema',
    dynamic: false,
    staticData: [
      { id: 'regex', description: 'Zero-dependency pattern matching (default, fastest)' },
      { id: 'embedding', description: 'Vector similarity via Neo4j semantic index' },
      { id: 'llm_hybrid', description: 'LLM structured extraction + grounding verification' },
    ],
  },
  {
    uri: 'kg://schema/pattern-templates',
    name: 'Pattern Templates',
    description: 'Governance pattern inspection templates.',
    category: 'Schema',
    dynamic: false,
    staticData: [
      { id: 'find-pii-exposure', description: 'Find PII data exposed downstream without masking' },
      { id: 'find-untagged-downstream', description: 'Find downstream entities missing governance tags' },
      { id: 'find-orphan-entities', description: 'Find disconnected entities without relationships' },
      { id: 'find-low-confidence-paths', description: 'Find data paths with low confidence links' },
      { id: 'find-stale-entities', description: 'Find entities not updated recently' },
      { id: 'find-cross-system-gaps', description: 'Find gaps between cross-system entity links' },
    ],
  },
  {
    uri: 'kg://schema/export-formats',
    name: 'Export Formats',
    description: 'Available graph export formats.',
    category: 'Schema',
    dynamic: false,
    staticData: [
      { id: 'cytoscape', description: 'Cytoscape.js JSON (nodes + edges)' },
      { id: 'd3', description: 'D3.js force-directed layout' },
      { id: 'graphml', description: 'GraphML XML format' },
    ],
  },
  // Stats (2) — dynamic
  {
    uri: 'kg://stats/overview',
    name: 'Graph Overview',
    description: 'Entity counts, relationship counts, layer breakdown. Cached 5 min.',
    category: 'Stats',
    dynamic: true,
    apiPath: '/statistics',
  },
  {
    uri: 'kg://stats/health-score',
    name: 'Health Score',
    description: 'Graph health score, density, confidence, freshness. Cached 5 min.',
    category: 'Stats',
    dynamic: true,
    apiPath: '/graph/health',
  },
  // Glossary (1) — dynamic
  {
    uri: 'kg://glossary/categories',
    name: 'Glossary Categories',
    description: 'Available glossaries and their categories. Cached 15 min.',
    category: 'Glossary',
    dynamic: true,
    apiPath: '/glossary',
  },
  // Config (2) — static
  {
    uri: 'kg://config/api-base-url',
    name: 'API Base URL',
    description: 'The Graph API base URL.',
    category: 'Config',
    dynamic: false,
    staticData: { base_url: 'http://localhost:8000' },
  },
  {
    uri: 'kg://config/capabilities',
    name: 'Platform Capabilities',
    description: 'Available servers, tools, and features.',
    category: 'Config',
    dynamic: false,
    staticData: {
      tools: 44,
      resources: 12,
      prompts: 8,
      servers: ['kg-discovery', 'kg-lineage', 'kg-context', 'kg-governance', 'kg-nl2sql', 'kg-metadata'],
      features: [
        'entity_search', 'graph_traversal', 'lineage_tracing', 'impact_analysis',
        'context_assembly', 'glossary_browsing', 'tag_management', 'pattern_inspection',
        'health_monitoring', 'feedback_submission', 'path_finding', 'duplicate_detection',
        'nl2sql_context', 'sql_intent_reconstruction', 'query_learning',
        'description_generation', 'ontology_management', 'glossary_export',
      ],
    },
  },
];

// ─── Prompts ─────────────────────────────────────────────────────────

export const MCP_PROMPTS: McpPrompt[] = [
  {
    id: 'explore_data_landscape',
    name: 'Explore Data Landscape',
    description: 'Understand what data exists in the knowledge graph.',
    params: [
      { name: 'user_role', description: 'Personalization role', default: 'data' },
    ],
    steps: [
      'Call get_graph_statistics(include_layer_breakdown=True) to see entity/relationship counts',
      'For each layer with entities, call list_entities_by_layer(layer) to see what\'s available',
      'Summarize the data landscape: data sources, organization, key entity types',
      'Based on the user\'s role, suggest the most relevant starting points',
    ],
  },
  {
    id: 'investigate_data_asset',
    name: 'Investigate Data Asset',
    description: 'Deep-dive into a specific data entity.',
    params: [
      { name: 'entity_id', description: 'The entity to investigate' },
    ],
    steps: [
      'Call get_entity_details(entity_id, include_relationships=True, include_tags=True)',
      'Call trace_lineage(entity_id, direction="upstream") to see data sources',
      'Call trace_lineage(entity_id, direction="downstream") to see consumers',
      'Call find_similar_entities(entity_id) to find related entities',
      'Call query_tags(action="get", entity_id) for governance tags',
      'Provide a comprehensive profile: what it is, data sources, consumers, governance status',
    ],
  },
  {
    id: 'prepare_query_context',
    name: 'Prepare Query Context',
    description: 'Find tables, columns, and joins needed to answer a SQL question.',
    params: [
      { name: 'question', description: 'The natural language question' },
      { name: 'user_role', description: 'Personalization role', default: 'data' },
    ],
    steps: [
      'Call generate_context(question, user_role) for full context assembly',
      'Review the context_package for relevant tables and columns',
      'If multiple tables, call discover_joins(tables=[...table_ids...]) for join paths',
      'Call suggest_columns(table_ids) for relevant columns',
      'Present: recommended tables, key columns, join strategy, sample queries',
    ],
  },
  {
    id: 'audit_data_governance',
    name: 'Audit Data Governance',
    description: 'Run a comprehensive governance audit of the knowledge graph.',
    params: [],
    steps: [
      'Call get_graph_health(include_trends=True, include_layer_health=True) for overall health',
      'Call run_pattern_inspection(pattern="find-pii-exposure") to check PII governance',
      'Call run_pattern_inspection(pattern="find-orphan-entities") to find disconnected entities',
      'Call run_pattern_inspection(pattern="find-stale-entities") to find outdated data',
      'For each layer, call check_layer_health(layer, action="health")',
      'Produce audit report: overall score, critical findings, recommendations',
    ],
  },
  {
    id: 'assess_change_impact',
    name: 'Assess Change Impact',
    description: 'Assess the impact of changing a specific data entity.',
    params: [
      { name: 'entity_id', description: 'The entity being changed' },
    ],
    steps: [
      'Call get_entity_details(entity_id) to understand the entity',
      'Call analyze_impact(entity_id, include_tags=True) to find all affected downstream entities',
      'Call query_tags(action="get", entity_id) to check governance tags',
      'For high-impact downstream entities, check their tags too',
      'Produce a risk assessment: affected count, PII exposure, critical paths, recommendations',
    ],
  },
  {
    id: 'discover_business_terms',
    name: 'Discover Business Terms',
    description: 'Explore business terminology in the knowledge graph.',
    params: [
      { name: 'query', description: 'Search text for terms', default: '' },
    ],
    steps: [
      'Call browse_glossary(action="search", query) to find matching terms',
      'For top results, call resolve_business_term(term) to see definitions and physical mappings',
      'Call browse_glossary(action="list_glossaries") to see available glossary domains',
      'Present: found terms with definitions, SQL expressions, mapped tables/columns, related terms',
    ],
  },
  {
    id: 'nl2sql_workflow',
    name: 'NL2SQL Workflow',
    description: 'End-to-end workflow: resolve terms, generate context, suggest SQL approach.',
    params: [
      { name: 'question', description: 'The natural language question' },
      { name: 'user_role', description: 'Personalization role', default: 'data' },
    ],
    steps: [
      'Call generate_sql_context(question, user_role) for full context assembly',
      'Review context_package for tables, columns, joins, and sample queries',
      'For ambiguous terms, call resolve_business_term(term, user_role) to disambiguate',
      'Call discover_joins(tables=[relevant_table_ids]) for optimal join paths',
      'Call suggest_columns(table_ids) for the most relevant columns',
      'Present: recommended tables, columns, join strategy, business rules, and SQL approach',
    ],
  },
  {
    id: 'relate_business_terms',
    name: 'Relate Business Terms',
    description: 'Discover how two business terms relate semantically and physically — including the SQL join path.',
    params: [
      { name: 'term_a', description: 'First business term (e.g., "revenue")' },
      { name: 'term_b', description: 'Second business term (e.g., "customers")' },
      { name: 'user_role', description: 'Personalization role', default: 'data' },
    ],
    steps: [
      'Call relate_terms(term_a, term_b, user_role) for full resolution',
      'Review term resolutions — what physical tables does each term map to?',
      'Review the semantic path — how are the terms connected in the knowledge graph?',
      'Review the physical join path — what SQL JOIN connects the resolved tables?',
      'If the join path is indirect, call discover_joins(tables=[...table_ids...]) for alternatives',
      'Present: term definitions, semantic relationship, recommended SQL JOIN with columns',
    ],
  },
  {
    id: 'auto_document_tables',
    name: 'Auto-Document Tables',
    description: 'Auto-generate and publish metadata descriptions for undocumented tables.',
    params: [
      { name: 'entity_ids', description: 'Comma-separated table IDs (or leave empty for coverage check)' },
    ],
    steps: [
      'Call get_wizard_stats() to see current documentation coverage',
      'Call generate_descriptions_batch(entity_ids) to start batch generation',
      'Poll poll_wizard_job(job_id) until complete',
      'Call list_drafts(status="pending") to review generated descriptions',
      'Call accept_all_drafts() to accept reviewed descriptions',
      'Call publish_all_drafts(dry_run=true) to preview, then publish_all_drafts() to publish',
    ],
  },
];

// ─── Helpers ─────────────────────────────────────────────────────────

export function getToolById(id: string): McpTool | undefined {
  return MCP_TOOLS.find(t => t.id === id);
}

export function getToolsForServer(serverId: string): McpTool[] {
  return MCP_TOOLS.filter(t => t.server === serverId);
}

export function getResourcesByCategory(category: McpResource['category']): McpResource[] {
  return MCP_RESOURCES.filter(r => r.category === category);
}

// ─── API Executor ────────────────────────────────────────────────────

/**
 * Execute an MCP tool via the existing Graph API.
 * Maps tool params → API calls matching the MCP Python server source.
 */
export async function executeToolApi(
  toolId: string,
  params: Record<string, unknown>,
): Promise<{ data: unknown; durationMs: number }> {
  const start = performance.now();

  const get = async (path: string, qp?: Record<string, unknown>) => {
    const clean: Record<string, unknown> = {};
    if (qp) {
      for (const [k, v] of Object.entries(qp)) {
        if (v !== undefined && v !== null && v !== '') clean[k] = v;
      }
    }
    const resp = await client.get(path, { params: clean });
    return resp.data;
  };

  const post = async (path: string, body?: unknown, opts?: { timeout?: number }) => {
    const resp = await client.post(path, body, opts);
    return resp.data;
  };

  let data: unknown;

  switch (toolId) {
    // --- kg-discovery ---
    case 'search_entities':
      data = await get('/fast/search', {
        q: params.query,
        entity_type: params.entity_types,
        role: params.user_role,
        fuzzy: params.fuzzy,
        limit: params.limit,
      });
      break;

    case 'get_entity_details': {
      const entity = await get(`/entities/${params.entity_id}`);
      const result: Record<string, unknown> = { entity };
      if (params.include_relationships !== false) {
        result.relationships = await get(`/entities/${params.entity_id}/relationships`);
      }
      if (params.include_tags !== false) {
        result.tags = await get(`/tags/${params.entity_id}`);
      }
      data = result;
      break;
    }

    case 'explore_neighborhood':
      data = await get(`/paths/${params.entity_id}/reachable`, {
        max_hops: params.hops,
        direction: params.direction,
        entity_types: params.entity_types,
      });
      break;

    case 'find_similar_entities':
      if (params.entity_id) {
        data = await get(`/similarity/entities/${params.entity_id}/similar`, {
          algorithm: params.algorithm,
          min_score: params.min_score,
        });
      } else if (params.text_query) {
        data = await post('/similarity/search', {
          query: params.text_query,
          min_score: params.min_score,
        });
      } else {
        throw new Error('Either entity_id or text_query must be provided');
      }
      break;

    case 'get_graph_statistics': {
      const stats = await get('/statistics');
      const result2: Record<string, unknown> = { statistics: stats };
      if (params.include_layer_breakdown) {
        result2.layers = await get('/layers/overview');
      }
      data = result2;
      break;
    }

    case 'list_entities_by_layer':
      data = await get(`/layers/${params.layer}/entities`, {
        entity_type: params.entity_type,
        limit: params.limit,
        offset: params.offset,
      });
      break;

    // --- kg-lineage ---
    case 'trace_lineage':
      data = await get(`/lineage/${params.entity_id}/${params.direction || 'upstream'}`, {
        max_depth: params.max_depth,
        relationship_types: params.relationship_types,
      });
      break;

    case 'analyze_impact':
      data = await get(`/impact/${params.entity_id}`, {
        max_depth: params.max_depth,
        include_tags: params.include_tags,
      });
      break;

    case 'find_paths':
      data = await get('/paths', {
        from_id: params.from_entity,
        to_id: params.to_entity,
        algorithm: params.algorithm,
        max_hops: params.max_hops,
      });
      break;

    case 'discover_joins':
      if (params.table_id) {
        data = await get(`/fast/tables/${params.table_id}/joins`, {
          limit: params.limit,
        });
      } else if (params.tables) {
        const tableList = typeof params.tables === 'string'
          ? (params.tables as string).split(',').map(s => s.trim())
          : params.tables;
        data = await post('/paths/recommend', {
          table_ids: tableList,
          limit: params.limit,
        });
      } else {
        throw new Error('Either table_id or tables must be provided');
      }
      break;

    case 'find_duplicates':
      data = await get('/similarity/duplicates', {
        threshold: params.threshold,
        entity_types: params.entity_types,
        limit: params.limit,
      });
      break;

    case 'relate_terms': {
      // Resolve both terms in parallel
      const [resolveA, resolveB] = await Promise.all([
        get('/fast/terms/resolve', { term: params.term_a, role: params.user_role }),
        get('/fast/terms/resolve', { term: params.term_b, role: params.user_role }),
      ]);
      const result_rt: Record<string, unknown> = {
        term_a: { term: params.term_a, resolution: resolveA },
        term_b: { term: params.term_b, resolution: resolveB },
      };
      // Extract entity IDs for semantic path
      const extractId = (r: Record<string, unknown>) => {
        const matches = (r?.matches ?? []) as Record<string, unknown>[];
        if (matches.length > 0) return matches[0].entity_id ?? matches[0].id ?? matches[0].canonical_id;
        return r?.entity_id ?? r?.id;
      };
      const idA = extractId(resolveA as Record<string, unknown>);
      const idB = extractId(resolveB as Record<string, unknown>);
      if (idA && idB) {
        try {
          result_rt.semantic_path = await get('/paths', {
            from: idA, to: idB, algorithm: 'shortest', max_hops: params.max_hops ?? 6,
          });
        } catch { result_rt.semantic_path = { paths: [], note: 'No semantic path found' }; }
      }
      // Extract table IDs for physical join
      const extractTableIds = (r: Record<string, unknown>) => {
        const matches = (r?.matches ?? []) as Record<string, unknown>[];
        const ids: string[] = [];
        for (const m of matches) {
          const tables = (m.tables ?? []) as Record<string, unknown>[];
          for (const t of tables) { if (t.id || t.canonical_id) ids.push((t.canonical_id ?? t.id) as string); }
          if (['table', 'view'].includes(m.entity_type as string) && (m.id || m.canonical_id))
            ids.push((m.canonical_id ?? m.id) as string);
        }
        return ids;
      };
      const tableIds = [...new Set([
        ...extractTableIds(resolveA as Record<string, unknown>),
        ...extractTableIds(resolveB as Record<string, unknown>),
      ])];
      if (tableIds.length >= 2) {
        try {
          result_rt.physical_join_path = await post('/paths/recommend', { table_ids: tableIds });
        } catch { result_rt.physical_join_path = { recommendations: [], note: 'No join path found' }; }
      } else {
        result_rt.physical_join_path = { recommendations: [], note: `Need ≥2 tables (found ${tableIds.length})`, resolved_table_ids: tableIds };
      }
      data = result_rt;
      break;
    }

    // --- kg-context ---
    case 'generate_context':
      data = await post('/deep/context/generate', {
        question: params.question,
        user_role: params.user_role,
        max_tables: params.max_tables,
        extraction_strategy: params.extraction_strategy,
        include_lineage: params.include_lineage,
        include_examples: params.include_examples,
      }, { timeout: 30000 });
      break;

    case 'resolve_business_term':
      data = await get('/fast/terms/resolve', {
        term: params.term,
        role: params.user_role,
      });
      break;

    case 'browse_glossary':
      switch (params.action) {
        case 'search':
          data = await get('/glossary/search', { q: params.query });
          break;
        case 'list_glossaries':
          data = await get('/glossary');
          break;
        case 'list_categories':
          data = await get(`/glossary/${params.glossary_id}/categories`);
          break;
        case 'list_terms':
          data = await get(`/glossary/${params.glossary_id}/terms`);
          break;
        case 'get_term':
          data = await get(`/glossary/terms/${params.term_id}`, {
            include_synonyms: params.include_synonyms,
          });
          break;
        default:
          throw new Error(`Invalid action '${params.action}'`);
      }
      break;

    case 'suggest_columns':
      data = await get('/fast/columns/suggest', {
        table_ids: params.table_ids,
        keyword: params.keyword,
        limit: params.limit,
      });
      break;

    case 'traverse_graph': {
      const startEntities = typeof params.start_entities === 'string'
        ? (params.start_entities as string).split(',').map(s => s.trim())
        : params.start_entities;
      const strategies = params.strategies
        ? (typeof params.strategies === 'string'
            ? (params.strategies as string).split(',').map(s => s.trim())
            : params.strategies)
        : undefined;
      data = await post('/deep/traverse/full', {
        start_entity_ids: startEntities,
        strategies,
        max_depth: params.max_depth,
        min_confidence: params.min_confidence,
      });
      break;
    }

    case 'get_concept_resolutions':
      data = await get('/learning/resolutions', {
        concept: params.concept,
        role: params.role,
        limit: params.limit,
      });
      break;

    // --- kg-governance ---
    case 'get_graph_health': {
      const health = await get('/graph/health');
      const result3: Record<string, unknown> = { health };
      if (params.include_trends) {
        result3.trends = await get('/graph/health/trends', { days: params.trend_days });
      }
      if (params.include_layer_health) {
        result3.layer_health = await get('/layers/health');
      }
      data = result3;
      break;
    }

    case 'query_tags':
      if (params.action === 'search') {
        data = await get('/tags/search', {
          category: params.category,
          min_confidence: params.min_confidence,
        });
      } else if (params.action === 'get') {
        data = await get(`/tags/${params.entity_id}`);
      } else {
        throw new Error(`Unknown action '${params.action}'`);
      }
      break;

    case 'run_pattern_inspection': {
      let parsedParams = params.parameters;
      if (typeof parsedParams === 'string' && parsedParams) {
        try { parsedParams = JSON.parse(parsedParams); } catch { parsedParams = {}; }
      }
      data = await post('/patterns/execute', {
        template_id: params.pattern,
        parameters: parsedParams || {},
        limit: params.limit,
      });
      break;
    }

    case 'check_layer_health':
      switch (params.action || 'health') {
        case 'health':
          data = await get(`/layers/${params.layer}/health`);
          break;
        case 'orphans':
          data = await get(`/layers/${params.layer}/orphans`, { limit: params.limit });
          break;
        case 'metrics':
          data = await get(`/layers/${params.layer}/metrics`);
          break;
        default:
          throw new Error(`Unknown action '${params.action}'`);
      }
      break;

    case 'submit_feedback':
      data = await post('/feedback', {
        entity_id: params.entity_id,
        signal: params.signal,
        feedback_type: params.feedback_type,
        details: params.details,
      });
      break;

    case 'export_graph':
      data = await get(`/export/${params.format}`, {
        entity_ids: params.entity_ids,
        max_nodes: params.max_nodes,
      });
      break;

    // --- kg-nl2sql ---
    case 'generate_sql_context': {
      const payload: Record<string, unknown> = {
        question: params.question,
        user_role: params.user_role,
        max_tables: params.max_tables,
        extraction_strategy: params.extraction_strategy,
        include_lineage: params.include_lineage,
        include_examples: params.include_examples,
      };
      if (typeof params.components === 'string' && params.components) {
        try { payload.components = JSON.parse(params.components as string); } catch { /* ignore */ }
      }
      data = await post('/deep/context/generate', payload, { timeout: 30000 });
      break;
    }

    case 'resolve_business_term_nl2sql':
      data = await get('/fast/terms/resolve', { term: params.term, role: params.user_role });
      break;

    case 'batch_table_context':
      data = await post('/fast/batch', {
        table_name: params.table_name,
        include_joins: params.include_joins,
        include_columns: params.include_columns,
        limit_joins: params.limit_joins,
        limit_columns: params.limit_columns,
      });
      break;

    case 'list_all_tables':
      data = await get('/fast/tables/list');
      break;

    case 'list_all_terms':
      data = await get('/fast/terms/list');
      break;

    case 'discover_joins_nl2sql':
      if (params.table_id) {
        data = await get(`/fast/tables/${params.table_id}/joins`, { limit: params.limit });
      } else if (params.tables) {
        const tl = typeof params.tables === 'string'
          ? (params.tables as string).split(',').map(s => s.trim())
          : params.tables;
        data = await post('/paths/recommend', { table_ids: tl, limit: params.limit });
      } else {
        throw new Error('Either table_id or tables must be provided');
      }
      break;

    case 'suggest_columns_nl2sql':
      data = await get('/fast/columns/suggest', {
        table_ids: params.table_ids,
        keyword: params.keyword,
        limit: params.limit,
      });
      break;

    case 'reconstruct_intent':
      data = await post('/learning/reconstruct', { sql: params.sql, persist: params.persist });
      break;

    case 'record_query':
      data = await post('/learning/query-records', {
        question: params.question,
        sql: params.sql,
        request_id: params.request_id,
        user_role: params.user_role,
      });
      break;

    case 'get_concept_resolutions_nl2sql':
      data = await get('/learning/resolutions', {
        concept: params.concept,
        role: params.role,
        limit: params.limit,
      });
      break;

    // --- kg-metadata ---
    case 'generate_description':
      data = await post('/wizard/generate', {
        entity_id: params.entity_id,
        instructions: params.instructions,
        model: params.model,
      });
      break;

    case 'generate_descriptions_batch': {
      const ids = typeof params.entity_ids === 'string'
        ? (params.entity_ids as string).split(',').map(s => s.trim())
        : params.entity_ids;
      data = await post('/wizard/generate/batch', { entity_ids: ids, instructions: params.instructions });
      break;
    }

    case 'poll_wizard_job':
      data = await get(`/wizard/jobs/${params.job_id}`);
      break;

    case 'list_drafts':
      data = await get('/wizard/drafts', { status: params.status, entity_type: params.entity_type, limit: params.limit });
      break;

    case 'accept_all_drafts':
      data = await post('/wizard/drafts/accept-all');
      break;

    case 'publish_all_drafts':
      data = await post('/wizard/publish-all', undefined, { timeout: 30000 });
      break;

    case 'get_wizard_stats':
      data = await get('/wizard/stats');
      break;

    case 'manage_glossary':
      switch (params.action) {
        case 'list':
          data = await get('/ontology/glossaries');
          break;
        case 'get':
          data = await get(`/ontology/glossaries/${params.glossary_id}`);
          break;
        case 'create':
          data = await post('/ontology/glossaries', {
            id: params.glossary_id,
            display_name: params.display_name,
            description: params.description,
          });
          break;
        default:
          throw new Error(`Unsupported action '${params.action}' in UI executor`);
      }
      break;

    case 'manage_term':
      switch (params.action) {
        case 'list':
          data = await get(`/ontology/glossaries/${params.glossary_id}/terms`);
          break;
        case 'get':
          data = await get(`/ontology/terms/${params.term_id}`);
          break;
        case 'create':
          data = await post(`/ontology/glossaries/${params.glossary_id}/terms`, {
            id: params.term_id,
            display_name: params.display_name,
            description: params.description,
            abbreviation: params.abbreviation,
            category_id: params.category_id,
          });
          break;
        default:
          throw new Error(`Unsupported action '${params.action}' in UI executor`);
      }
      break;

    case 'export_glossary':
      data = await post(`/ontology/glossaries/${params.glossary_id}/export`, {
        format: params.format || 'yaml',
      });
      break;

    case 'list_exporters':
      data = await get('/ontology/exporters');
      break;

    default:
      throw new Error(`Unknown tool: ${toolId}`);
  }

  return { data, durationMs: Math.round(performance.now() - start) };
}
