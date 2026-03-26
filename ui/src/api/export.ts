import client from './client.ts';
import type { CytoscapeExport } from './types.ts';

export async function getCytoscapeExport(params: {
  entity_ids?: string[];
  max_nodes?: number;
  include_relationships?: boolean;
} = {}): Promise<CytoscapeExport> {
  const { data } = await client.get('/export/cytoscape', {
    params: { max_nodes: 200, include_relationships: true, ...params },
  });
  return data;
}

export async function getCytoscapeJoinsExport(params: {
  max_nodes?: number;
} = {}): Promise<CytoscapeExport> {
  const { data } = await client.get('/export/cytoscape/joins', {
    params: { max_nodes: 200, ...params },
  });
  return data;
}
