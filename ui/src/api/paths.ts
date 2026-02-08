import client from './client.ts';
import type { FindPathsResponse } from './types.ts';

export async function findPaths(params: {
  from: string; to: string; algorithm?: string; max_hops?: number; max_paths?: number;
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
