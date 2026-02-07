import client from './client.ts';

export async function fastSearch(q: string, params?: {
  user_role?: string;
  entity_types?: string[];
  limit?: number;
}): Promise<unknown> {
  const { data } = await client.get('/fast/search', { params: { q, limit: 10, ...params } });
  return data;
}
