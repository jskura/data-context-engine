import client from './client.ts';
import type {
  OntologyGlossary,
  OntologyCategory,
  OntologyTerm,
  Paginated,
  SyncConfig,
  SyncRun,
  SyncReport,
} from './types.ts';

const enc = encodeURIComponent;

// --- Glossary CRUD ---

export async function listGlossaries(): Promise<Paginated<OntologyGlossary>> {
  const { data } = await client.get('/ontology/glossaries', { params: { limit: 100 } });
  return data;
}

export async function getGlossary(id: string): Promise<OntologyGlossary> {
  const { data } = await client.get(`/ontology/glossaries/${enc(id)}`);
  return data;
}

export async function createGlossary(body: {
  id: string;
  display_name: string;
  description?: string;
  overview?: string;
}): Promise<OntologyGlossary> {
  const { data } = await client.post('/ontology/glossaries', body);
  return data;
}

export async function updateGlossary(id: string, body: {
  display_name?: string;
  description?: string;
  overview?: string;
  expected_version?: number;
}): Promise<OntologyGlossary> {
  const { data } = await client.put(`/ontology/glossaries/${enc(id)}`, body);
  return data;
}

export async function deleteGlossary(id: string): Promise<void> {
  await client.delete(`/ontology/glossaries/${enc(id)}`);
}

// --- Category CRUD ---

export async function listCategories(glossaryId: string, parentId?: string): Promise<Paginated<OntologyCategory>> {
  const params: Record<string, unknown> = { limit: 200 };
  if (parentId) params.parent_id = parentId;
  const { data } = await client.get(`/ontology/glossaries/${enc(glossaryId)}/categories`, { params });
  return data;
}

export async function getCategory(id: string): Promise<OntologyCategory> {
  const { data } = await client.get(`/ontology/categories/${enc(id)}`);
  return data;
}

export async function createCategory(glossaryId: string, body: {
  id: string;
  display_name: string;
  description?: string;
  parent_category_id?: string;
  contacts?: string[];
}): Promise<OntologyCategory> {
  const { data } = await client.post(`/ontology/glossaries/${enc(glossaryId)}/categories`, body);
  return data;
}

export async function updateCategory(id: string, body: {
  display_name?: string;
  description?: string;
  contacts?: string[];
  expected_version?: number;
}): Promise<OntologyCategory> {
  const { data } = await client.put(`/ontology/categories/${enc(id)}`, body);
  return data;
}

export async function deleteCategory(id: string): Promise<void> {
  await client.delete(`/ontology/categories/${enc(id)}`);
}

export async function moveCategory(id: string, newParentId: string | null): Promise<OntologyCategory> {
  const { data } = await client.put(`/ontology/categories/${enc(id)}/move`, { new_parent_id: newParentId });
  return data;
}

// --- Term CRUD ---

export async function listTerms(glossaryId: string, params?: {
  category_id?: string;
  name_contains?: string;
  offset?: number;
  limit?: number;
}): Promise<Paginated<OntologyTerm>> {
  const { data } = await client.get(`/ontology/glossaries/${enc(glossaryId)}/terms`, {
    params: { limit: 200, ...params },
  });
  return data;
}

export async function getTerm(id: string): Promise<OntologyTerm> {
  const { data } = await client.get(`/ontology/terms/${enc(id)}`);
  return data;
}

export async function createTerm(glossaryId: string, body: {
  id: string;
  display_name: string;
  description: string;
  abbreviation?: string;
  overview?: string;
  category_id?: string;
  contacts?: string[];
}): Promise<OntologyTerm> {
  const { data } = await client.post(`/ontology/glossaries/${enc(glossaryId)}/terms`, body);
  return data;
}

export async function updateTerm(id: string, body: {
  display_name?: string;
  description?: string;
  abbreviation?: string;
  overview?: string;
  contacts?: string[];
  expected_version?: number;
}): Promise<OntologyTerm> {
  const { data } = await client.put(`/ontology/terms/${enc(id)}`, body);
  return data;
}

export async function deleteTerm(id: string): Promise<void> {
  await client.delete(`/ontology/terms/${enc(id)}`);
}

// --- Relationships ---

export async function addSynonym(termId: string, targetTermId: string): Promise<void> {
  await client.post(`/ontology/terms/${enc(termId)}/synonyms`, { target_term_id: targetTermId });
}

export async function removeSynonym(termId: string, targetId: string): Promise<void> {
  await client.delete(`/ontology/terms/${enc(termId)}/synonyms/${enc(targetId)}`);
}

export async function getSynonyms(termId: string): Promise<Paginated<OntologyTerm>> {
  const { data } = await client.get(`/ontology/terms/${enc(termId)}/synonyms`, { params: { limit: 100 } });
  return data;
}

export async function addRelatedTerm(termId: string, targetTermId: string): Promise<void> {
  await client.post(`/ontology/terms/${enc(termId)}/related`, { target_term_id: targetTermId });
}

export async function removeRelatedTerm(termId: string, targetId: string): Promise<void> {
  await client.delete(`/ontology/terms/${enc(termId)}/related/${enc(targetId)}`);
}

export async function getRelatedTerms(termId: string): Promise<Paginated<OntologyTerm>> {
  const { data } = await client.get(`/ontology/terms/${enc(termId)}/related`, { params: { limit: 100 } });
  return data;
}

export async function getDefinitionLinks(termId: string): Promise<Array<{
  source_id: string;
  target_id: string;
  relationship_type: string;
  confidence: number | null;
  properties: Record<string, unknown>;
}>> {
  const { data } = await client.get(`/ontology/terms/${enc(termId)}/definitions`);
  return data;
}

export async function addDefinitionLink(termId: string, assetId: string): Promise<void> {
  await client.post(`/ontology/terms/${enc(termId)}/definitions`, { asset_id: assetId });
}

export async function removeDefinitionLink(termId: string, assetId: string): Promise<void> {
  await client.delete(`/ontology/terms/${enc(termId)}/definitions/${enc(assetId)}`);
}

// --- Export ---

export async function listExporters(): Promise<{ exporters: Array<{ name: string; format: string; description: string }> }> {
  const { data } = await client.get('/ontology/exporters');
  return data;
}

export async function exportGlossary(glossaryId: string, format: string, options?: Record<string, unknown>): Promise<Blob> {
  const { data } = await client.post(
    `/ontology/glossaries/${enc(glossaryId)}/export`,
    { format, options: options ?? {} },
    { responseType: 'blob' },
  );
  return data;
}

// --- Sync ---

export async function getSyncConfig(): Promise<SyncConfig> {
  const { data } = await client.get('/ontology/sync/config');
  return data;
}

export async function getSyncHealth(): Promise<Record<string, unknown>> {
  const { data } = await client.get('/ontology/sync/health');
  return data;
}

export async function pushSync(glossaryId: string, opts?: {
  force?: boolean;
  include_relationships?: boolean;
}): Promise<SyncReport> {
  const { data } = await client.post(`/ontology/sync/push/${enc(glossaryId)}`, {
    force: opts?.force ?? false,
    include_relationships: opts?.include_relationships ?? true,
  });
  return data;
}

export async function getSyncRuns(glossaryId: string, limit = 10): Promise<SyncRun[]> {
  const { data } = await client.get(`/ontology/sync/runs/${enc(glossaryId)}`, { params: { limit } });
  return data;
}

export async function getSyncStatusCounts(glossaryId: string): Promise<Record<string, number>> {
  const { data } = await client.get(`/ontology/glossaries/${enc(glossaryId)}/sync-status-counts`);
  return data;
}


// --- Import ---

export async function importGlossary(graphGlossaryId: string): Promise<{
  glossary: OntologyGlossary;
  categories_imported: number;
  terms_imported: number;
}> {
  const { data } = await client.post('/ontology/glossaries/import', {
    graph_glossary_id: graphGlossaryId,
  });
  return data;
}

// --- Utility ---

export function slugify(text: string): string {
  return text
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 100);
}
