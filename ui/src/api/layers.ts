import client from './client.ts';
import type { LayerOverview, AllLayersHealth } from './types.ts';

export async function getLayerOverview(): Promise<LayerOverview> {
  const { data } = await client.get('/layers/overview');
  return data;
}

export async function getLayerEntityTypes(): Promise<Record<string, string[]>> {
  const { data } = await client.get('/layers/entity-types');
  return data;
}

export async function getLayersHealth(): Promise<AllLayersHealth> {
  const { data } = await client.get('/layers/health');
  return data;
}
