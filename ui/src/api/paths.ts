import client from './client.ts';
import type { FindPathsResponse, RecommendPathsResponse } from './types.ts';

export async function findPaths(params: {
  from: string; to: string; algorithm?: string; max_hops?: number; max_paths?: number;
  entity_types?: string[]; relationship_types?: string[];
}): Promise<FindPathsResponse> {
  const { data } = await client.get('/paths', {
    params: { algorithm: 'shortest', max_hops: 5, max_paths: 10, ...params },
  });
  return data;
}

export async function pathExists(from: string, to: string, maxHops = 10): Promise<{ path_exists: boolean; took_ms: number }> {
  const { data } = await client.get('/paths/exists', { params: { from, to, max_hops: maxHops } });
  return data;
}

export async function recommendPaths(params: {
  tables: string[];
  optimization_goal?: 'shortest' | 'quality' | 'performance';
  max_hops_per_pair?: number;
  max_recommendations?: number;
  relationship_types?: string[];
  entity_types?: string[];
}): Promise<RecommendPathsResponse> {
  const { data } = await client.post('/paths/recommend', {
    tables: params.tables,
    optimization_goal: params.optimization_goal ?? 'shortest',
    max_hops_per_pair: params.max_hops_per_pair ?? 5,
    max_recommendations: params.max_recommendations ?? 5,
    ...(params.relationship_types ? { relationship_types: params.relationship_types } : {}),
    ...(params.entity_types ? { entity_types: params.entity_types } : {}),
  });
  return data;
}
