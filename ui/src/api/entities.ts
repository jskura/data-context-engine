import client from './client.ts';
import type { Entity, EntityWithRelationships, PaginatedEntities } from './types.ts';

export async function getEntities(params: {
  entity_type?: string[];
  source_system?: string[];
  name_contains?: string;
  has_tag?: string;
  offset?: number;
  limit?: number;
}): Promise<PaginatedEntities> {
  const { data } = await client.get('/entities/', { params });
  return data;
}

export async function getEntity(entityId: string): Promise<Entity> {
  const { data } = await client.get(`/entities/${encodeURIComponent(entityId)}`);
  return data;
}

export async function getEntityRelationships(entityId: string, params?: {
  direction?: 'incoming' | 'outgoing' | 'both';
  relationship_type?: string[];
  min_confidence?: number;
  limit?: number;
}): Promise<EntityWithRelationships> {
  const { data } = await client.get(
    `/entities/${encodeURIComponent(entityId)}/relationships`,
    { params: { direction: 'both', limit: 20, ...params } }
  );
  return data;
}
