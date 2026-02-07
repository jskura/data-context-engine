import client from './client.ts';
import type { SearchResults } from './types.ts';

export async function search(params: {
  q: string;
  entity_types?: string[];
  fuzzy?: boolean;
  limit?: number;
  offset?: number;
}): Promise<SearchResults> {
  const { data } = await client.get('/search/', { params: { limit: 25, ...params } });
  return data;
}
