import client from './client.ts';
import type { GraphStats } from './types.ts';

export async function getStatistics(): Promise<GraphStats> {
  const { data } = await client.get('/statistics/');
  return data;
}
