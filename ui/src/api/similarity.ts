import client from './client.ts';
import type { SimilarEntitiesResponse, EntityComparisonResponse, DuplicatesResponse } from './types.ts';

export async function findSimilar(entityId: string, params: {
  limit?: number; min_score?: number; algorithm?: string;
} = {}): Promise<SimilarEntitiesResponse> {
  const { data } = await client.get(`/similarity/entities/${encodeURIComponent(entityId)}/similar`, {
    params: { limit: 10, min_score: 0.3, algorithm: 'composite', ...params },
  });
  return data;
}

export async function compareEntities(entityA: string, entityB: string): Promise<EntityComparisonResponse> {
  const { data } = await client.post('/similarity/compare', {
    entity_a: entityA, entity_b: entityB, include_details: true,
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
