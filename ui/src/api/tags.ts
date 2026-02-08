import client from './client.ts';
import type { EntityTags, TagSearchResponse } from './types.ts';

export async function getEntityTags(entityId: string): Promise<EntityTags> {
  const { data } = await client.get(`/tags/${encodeURIComponent(entityId)}`);
  return data;
}

export async function searchByTag(
  category: string,
  params: { limit?: number; offset?: number } = {}
): Promise<TagSearchResponse> {
  const { data } = await client.get('/tags/search', {
    params: { category, limit: 50, offset: 0, ...params },
  });
  return data;
}
