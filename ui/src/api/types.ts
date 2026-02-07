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
  entity_types: Record<string, number>;
}

export interface LayerOverview {
  layers: LayerSummary[];
  total_entities: number;
}

// Role types
export type UserRole = 'sales' | 'marketing' | 'finance' | 'engineering' | 'data' | 'executive';
