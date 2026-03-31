import client from './client.ts';
import type { PaginatedEntities, Entity } from './types.ts';

export async function getGlossaries(params: { offset?: number; limit?: number } = {}): Promise<PaginatedEntities> {
  const { data } = await client.get('/glossary/glossaries', { params: { offset: 0, limit: 100, ...params } });
  return data;
}

export async function getGlossaryCategories(glossaryId: string, params: { include_nested?: boolean; offset?: number; limit?: number } = {}): Promise<PaginatedEntities> {
  const { data } = await client.get(`/glossary/glossaries/${encodeURIComponent(glossaryId)}/categories`, { params: { include_nested: true, offset: 0, limit: 200, ...params } });
  return data;
}

export async function getGlossaryTerms(glossaryId: string, params: { category_id?: string; offset?: number; limit?: number } = {}): Promise<PaginatedEntities> {
  const { data } = await client.get(`/glossary/glossaries/${encodeURIComponent(glossaryId)}/terms`, { params: { offset: 0, limit: 200, ...params } });
  return data;
}

export async function getTermDetail(termId: string): Promise<Entity> {
  const { data } = await client.get(`/glossary/terms/${encodeURIComponent(termId)}`);
  return data;
}

export async function getTermSynonyms(termId: string): Promise<PaginatedEntities> {
  const { data } = await client.get(`/glossary/terms/${encodeURIComponent(termId)}/synonyms`, { params: { limit: 50 } });
  return data;
}

export async function getTermRelated(termId: string): Promise<PaginatedEntities> {
  const { data } = await client.get(`/glossary/terms/${encodeURIComponent(termId)}/related`, { params: { limit: 50 } });
  return data;
}

export interface DefinitionRelationship {
  source_id: string;
  target_id: string;
  relationship_type: string;
  confidence: number | null;
  properties: Record<string, unknown>;
}

export async function getTermDefinitions(termId: string): Promise<DefinitionRelationship[]> {
  const { data } = await client.get(`/glossary/terms/${encodeURIComponent(termId)}/definitions`);
  return data;
}

export async function searchGlossary(q: string, params: { limit?: number } = {}): Promise<PaginatedEntities> {
  const { data } = await client.get('/glossary/search', { params: { q, limit: 50, ...params } });
  return data;
}
