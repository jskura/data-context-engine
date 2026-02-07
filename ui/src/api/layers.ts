import client from './client.ts';
import type { LayerOverview } from './types.ts';

export async function getLayerOverview(): Promise<LayerOverview> {
  const { data } = await client.get('/layers/overview');
  return data;
}

export async function getLayerEntityTypes(): Promise<Record<string, string[]>> {
  const { data } = await client.get('/layers/entity-types');
  return data;
}
