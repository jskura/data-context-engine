import client from './client.ts';
import type { FastSearchResponse } from './types.ts';

export async function fastSearch(q: string, params?: {
  user_role?: string;
  entity_types?: string[];
  limit?: number;
}): Promise<FastSearchResponse> {
  const { data } = await client.get('/fast/search/', { params: { q, limit: 10, ...params } });
  return data;
}
