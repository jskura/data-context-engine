import client from './client.ts';
import type { GraphHealth, GraphHealthTrends } from './types.ts';

export async function getGraphHealth(): Promise<GraphHealth> {
  const { data } = await client.get('/graph/health/');
  return data;
}

export async function getGraphHealthTrends(days: number = 30): Promise<GraphHealthTrends> {
  const { data } = await client.get('/graph/health/trends', { params: { days } });
  return data;
}
