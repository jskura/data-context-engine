import client from './client.ts';
import type { TermLookupResponse } from './types.ts';

export async function lookupTerm(term: string): Promise<TermLookupResponse> {
  const { data } = await client.post('/context/terms/lookup', {
    term,
    include_related: true,
    include_mappings: true,
  });
  return data;
}
