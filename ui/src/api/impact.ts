import client from './client.ts';
import type { ImpactAnalysisResponse } from './types.ts';

export async function analyzeImpact(
  entityId: string,
  params: { max_depth?: number; include_tags?: boolean } = {}
): Promise<ImpactAnalysisResponse> {
  const { data } = await client.get(`/impact/${encodeURIComponent(entityId)}`, {
    params: { max_depth: 5, include_tags: true, ...params },
  });
  return data;
}
