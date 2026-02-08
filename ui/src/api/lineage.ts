import client from './client.ts';
import type { LineageResponse } from './types.ts';

export async function getUpstreamLineage(
  entityId: string,
  params: { max_depth?: number; max_nodes?: number; min_confidence?: number } = {}
): Promise<LineageResponse> {
  const { data } = await client.get(`/lineage/${encodeURIComponent(entityId)}/upstream`, {
    params: { max_depth: 5, max_nodes: 1000, include_properties: true, ...params },
  });
  return data;
}

export async function getDownstreamLineage(
  entityId: string,
  params: { max_depth?: number; max_nodes?: number; min_confidence?: number } = {}
): Promise<LineageResponse> {
  const { data } = await client.get(`/lineage/${encodeURIComponent(entityId)}/downstream`, {
    params: { max_depth: 5, max_nodes: 1000, include_properties: true, ...params },
  });
  return data;
}
