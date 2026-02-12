import client from './client.ts';
import type { SimilarEntitiesResponse, EntityComparisonResponse, DuplicatesResponse, TextSimilarityResponse } from './types.ts';

export async function findSimilar(entityId: string, params: {
  limit?: number; min_score?: number; algorithm?: string; include_components?: boolean; embedding_mode?: string;
} = {}): Promise<SimilarEntitiesResponse> {
  const { data } = await client.get(`/similarity/entities/${encodeURIComponent(entityId)}/similar`, {
    params: { limit: 10, min_score: 0.1, algorithm: 'composite', include_components: true, ...params },
  });
  return data;
}

export async function searchByText(query: string, params: {
  min_score?: number; limit?: number; entity_types?: string[];
} = {}): Promise<TextSimilarityResponse> {
  const { data } = await client.post('/similarity/search', {
    query, min_score: 0.3, limit: 10, ...params,
  });
  return data;
}

export async function compareEntities(entityA: string, entityB: string, algorithm: string = 'composite'): Promise<EntityComparisonResponse> {
  const { data } = await client.post('/similarity/compare', {
    entity_a: entityA, entity_b: entityB, include_details: true, algorithm,
  });
  return data;
}

export async function findDuplicates(params: {
  threshold?: number; entity_type?: string; limit?: number; offset?: number;
} = {}): Promise<DuplicatesResponse> {
  const { data } = await client.get('/similarity/duplicates', {
    params: { threshold: 0.5, limit: 25, offset: 0, ...params },
  });
  return data;
}
