/**
 * Model Chat API — calls the Graph API directly for metadata exploration.
 *
 * Routes user questions to Graph API endpoints based on keyword intent
 * detection, with conversation state so follow-up questions ("what columns
 * does it have?") resolve against previously discussed entities. When a
 * question is ambiguous between several entities, returns a clarification
 * prompt instead of guessing.
 */

import { createApiClient } from './client.ts';
import { getEntity } from './entities.ts';
import type { ModelChatResponse, ModelClarification } from './types.ts';

// Use a dedicated client with longer timeout for chat queries
const client = createApiClient(30000);

// ─── Conversation state (per conversation_id, in-memory) ────────────

interface ConversationState {
  /** Entities from the last answer, focus entity first */
  entities: FastSearchResult[];
  /** Candidates offered in the last clarification, keyed by option id */
  candidates: Map<string, FastSearchResult>;
}

const conversations = new Map<string, ConversationState>();

function getConversation(id: string): ConversationState {
  let state = conversations.get(id);
  if (!state) {
    state = { entities: [], candidates: new Map() };
    conversations.set(id, state);
  }
  return state;
}

/** Words that refer back to something already discussed */
const REFERENTIAL_PATTERN =
  /\b(it|its|this|that|these|those|them|they|the (?:same|one|table|entity|model|term|column))\b/i;

// ─── Intent detection (simple keyword routing) ──────────────────────

type Intent =
  | 'search'
  | 'lineage'
  | 'relationship'
  | 'comparison'
  | 'definition'
  | 'stats'
  | 'columns'
  | 'path';

function detectIntent(question: string): Intent {
  const q = question.toLowerCase();
  if (q.includes('lineage') || q.includes('come from') || q.includes('upstream') || q.includes('downstream') || q.includes('depends'))
    return 'lineage';
  if (q.includes('join') || q.includes('related') || q.includes('connects to') || q.includes('relationship'))
    return 'relationship';
  if (q.includes('compare') || q.includes('difference') || q.includes(' vs '))
    return 'comparison';
  if (q.includes('define') || q.includes('definition') || q.includes('what is') || q.includes('what does') || q.includes('meaning') || q.includes('glossary'))
    return 'definition';
  if (q.includes('stats') || q.includes('how many') || q.includes('count') || q.includes('health') || q.includes('overview'))
    return 'stats';
  if (q.includes('column') || q.includes('schema') || q.includes('fields'))
    return 'columns';
  if (q.includes('path') || q.includes('between') || q.includes('connect'))
    return 'path';
  return 'search';
}

function extractSearchTerms(question: string): string[] {
  const stopWords = new Set([
    'what', 'which', 'where', 'how', 'show', 'find', 'list', 'tell',
    'me', 'the', 'a', 'an', 'is', 'are', 'does', 'do', 'can', 'will',
    'about', 'for', 'from', 'with', 'that', 'this', 'have', 'has',
    'contain', 'contains', 'table', 'tables', 'column', 'columns',
    'all', 'any', 'between', 'and', 'or', 'not', 'no', 'if',
    'data', 'database', 'schema', 'model', 'describe', 'definition',
    'of', 'in', 'to', 'by', 'on', 'at', 'it', 'its', 'be', 'been',
    'get', 'give', 'would', 'could', 'should', 'there', 'their',
    'what\'s', 'difference', 'compare', 'vs',
    // referential words — follow-ups resolve via conversation state instead
    'them', 'they', 'these', 'those', 'same', 'one', 'more',
  ]);
  const words = question.toLowerCase().replace(/[?.,!]/g, '').split(/\s+/);
  const terms = words.filter(w => !stopWords.has(w) && w.length > 2);
  // Prefer underscored names (table/column names)
  const underscored = terms.filter(t => t.includes('_'));
  return underscored.length > 0 ? underscored : terms;
}

// ─── Graph API helpers ──────────────────────────────────────────────

interface FastSearchResult {
  entity_id?: string;
  name?: string;
  entity_type?: string;
  combined_confidence?: number;
  description?: string;
  alternatives?: FastSearchResult[];
}

async function graphSearch(query: string, limit = 10): Promise<FastSearchResult[]> {
  try {
    const { data } = await client.get('/fast/search', { params: { q: query, limit } });
    return data?.results ?? [];
  } catch (err) { console.error('[modelChat] graphSearch failed:', err); return []; }
}

async function tableSearch(query: string, limit = 10): Promise<FastSearchResult[]> {
  try {
    const { data } = await client.get('/fast/tables/search', { params: { q: query, limit } });
    return data?.results ?? [];
  } catch (err) { console.error('[modelChat] tableSearch failed:', err); return []; }
}

async function resolveGlossary(term: string): Promise<Record<string, unknown>> {
  try {
    const { data } = await client.get('/fast/terms/resolve', { params: { term } });
    return data ?? {};
  } catch (err) { console.error('[modelChat] resolveGlossary failed:', err); return {}; }
}

async function glossarySearch(query: string): Promise<Record<string, unknown>[]> {
  try {
    const { data } = await client.get('/glossary/search', { params: { q: query } });
    return data?.entities ?? data?.results ?? data?.terms ?? [];
  } catch (err) { console.error('[modelChat] glossarySearch failed:', err); return []; }
}

async function getJoins(tableName: string): Promise<Record<string, unknown>[]> {
  try {
    const { data } = await client.get(`/fast/tables/${tableName}/joins`, { params: { limit: 10 } });
    return Array.isArray(data) ? data : (data?.joins ?? data?.results ?? []);
  } catch { return []; }
}

async function getColumns(tableName: string): Promise<Record<string, unknown>[]> {
  try {
    const { data } = await client.get('/fast/columns/suggest', { params: { context: tableName, limit: 30 } });
    return data?.suggestions ?? data?.columns ?? data?.results ?? [];
  } catch { return []; }
}

async function getGraphHealth(): Promise<Record<string, unknown>> {
  try {
    const { data } = await client.get('/graph/health/');
    return data ?? {};
  } catch { return {}; }
}

// ─── Focus-entity resolution (shared across intent handlers) ────────

interface FocusResolution {
  entity: FastSearchResult | null;
  candidates: FastSearchResult[];
  query: string;
  /** True when the entity came from conversation state, not a fresh search */
  usedContext: boolean;
}

/**
 * Resolve which entity a question is about:
 * 1. An explicitly clarified entity (user picked from a disambiguation prompt)
 * 2. The previously discussed entity, when the question is a follow-up
 *    ("what columns does it have?") or contains no searchable terms
 * 3. A fresh graph search on the extracted terms
 */
async function resolveFocusEntity(
  question: string,
  state: ConversationState,
  clarifiedEntityId?: string,
): Promise<FocusResolution> {
  const terms = extractSearchTerms(question);
  const query = terms[0] ?? question;

  if (clarifiedEntityId) {
    let entity = state.candidates.get(clarifiedEntityId) ?? null;
    if (!entity) {
      try {
        const e = await getEntity(clarifiedEntityId);
        entity = { entity_id: e.canonical_id, name: e.name, entity_type: e.entity_type, combined_confidence: 1 };
      } catch { /* fall through to search */ }
    }
    if (entity) return { entity, candidates: [entity], query, usedContext: false };
  }

  const isFollowUp = REFERENTIAL_PATTERN.test(question) || terms.length === 0;
  if (isFollowUp && state.entities.length > 0) {
    return { entity: state.entities[0], candidates: [state.entities[0]], query, usedContext: true };
  }

  const results = await graphSearch(query, 5);
  if (results.length === 0 && state.entities.length > 0) {
    // Nothing matched — assume the user is still talking about the last entity
    return { entity: state.entities[0], candidates: [state.entities[0]], query, usedContext: true };
  }
  return { entity: results[0] ?? null, candidates: results, query, usedContext: false };
}

const entityKey = (e: FastSearchResult): string => e.entity_id ?? e.name ?? '';

/**
 * When a fresh search is ambiguous (several distinct entities with nearly
 * equal confidence), ask the user which one they meant instead of guessing.
 */
function maybeClarify(
  question: string,
  resolution: FocusResolution,
  state: ConversationState,
): ModelChatResponse | null {
  const { candidates, usedContext } = resolution;
  if (usedContext || candidates.length < 2) return null;
  // An exact name match is not ambiguous, even if other results score closely
  if ((candidates[0].name ?? '').toLowerCase() === resolution.query.toLowerCase()) return null;

  const topConf = candidates[0].combined_confidence ?? 0.7;
  const ambiguous = candidates.filter(c =>
    Math.abs((c.combined_confidence ?? 0.7) - topConf) <= 0.05
  );
  const distinctNames = new Set(ambiguous.map(c => (c.name ?? '').toLowerCase()));
  if (ambiguous.length < 2 || distinctNames.size < 2) return null;

  state.candidates = new Map(ambiguous.map(c => [entityKey(c), c]));
  const clarification: ModelClarification = {
    question: `I found several entities that could match — which one did you mean?`,
    options: ambiguous.slice(0, 4).map(c => ({
      id: entityKey(c),
      label: c.name ?? '',
      description: c.description?.slice(0, 80),
      entity_type: c.entity_type,
    })),
    reason: 'Multiple entities matched with similar confidence.',
  };
  return {
    answer: '',
    confidence: topConf,
    citations: [],
    follow_ups: [],
    query_type: 'clarification',
    entities_referenced: [],
    clarification,
  };
}

// ─── Response builders ──────────────────────────────────────────────

function entitiesToGraphData(entities: FastSearchResult[]) {
  if (!entities.length) return undefined;
  return {
    nodes: entities.slice(0, 20).map(e => ({
      id: e.entity_id ?? e.name ?? '',
      label: e.name ?? '',
      type: e.entity_type ?? 'entity',
      properties: {},
    })),
    edges: [] as { source: string; target: string; type: string; label?: string }[],
  };
}

function buildResponse(
  answer: string,
  entities: FastSearchResult[],
  opts: Partial<ModelChatResponse> = {},
): ModelChatResponse {
  const confidence = entities.length > 0
    ? entities.reduce((sum, e) => sum + (e.combined_confidence ?? 0.7), 0) / entities.length
    : 0;
  return {
    answer,
    confidence,
    citations: entities.slice(0, 5).map(e => ({
      source: `${e.entity_type}: ${e.name}`,
      entity_id: e.entity_id,
      confidence: e.combined_confidence,
    })),
    graph_data: entitiesToGraphData(entities),
    follow_ups: [],
    query_type: 'graph_result',
    entities_referenced: entities.map(e => e.entity_id ?? '').filter(Boolean),
    ...opts,
  };
}

// ─── Intent handlers ────────────────────────────────────────────────

async function handleSearch(question: string, state: ConversationState): Promise<ModelChatResponse> {
  const terms = extractSearchTerms(question);
  const isFollowUp = (REFERENTIAL_PATTERN.test(question) || terms.length === 0) && state.entities.length > 0;
  const query = isFollowUp ? (state.entities[0].name ?? '') : (terms[0] ?? question);

  const [searchResults, tableResults] = await Promise.all([
    graphSearch(query),
    tableSearch(query),
  ]);

  // Merge, deduplicate
  const seen = new Set<string>();
  const all: FastSearchResult[] = [];
  for (const r of [...searchResults, ...tableResults]) {
    const key = (r.name ?? '').toLowerCase();
    if (key && !seen.has(key)) { seen.add(key); all.push(r); }
  }

  if (!all.length) {
    return buildResponse(
      `No entities found matching "${query}". The Graph API may be unreachable — check that the backend is running on port 8000.`,
      [],
      { query_type: 'not_found', follow_ups: ['Show graph stats', 'Search for a different term'] },
    );
  }

  const lines = [`Found ${all.length} entities matching "${query}":\n`];
  for (const e of all.slice(0, 10)) {
    const desc = e.description ? ` — ${(e.description as string).slice(0, 80)}` : '';
    lines.push(`- **${e.name}** (${e.entity_type})${desc}`);
  }

  return buildResponse(lines.join('\n'), all, {
    follow_ups: [`What columns does ${all[0].name} have?`, `What joins to ${all[0].name}?`, `Show lineage for ${all[0].name}`],
  });
}

async function handleDefinition(question: string, state: ConversationState): Promise<ModelChatResponse> {
  const terms = extractSearchTerms(question);
  const query = terms[0] ?? (state.entities[0]?.name ?? question);

  const [resolved, glossaryResults] = await Promise.all([
    resolveGlossary(query),
    glossarySearch(query),
  ]);

  const lines: string[] = [];
  const entities: FastSearchResult[] = [];

  if (resolved.term) {
    lines.push(`**${resolved.term}**: ${resolved.definition ?? 'No definition available'}`);
    if (resolved.tables && Array.isArray(resolved.tables) && (resolved.tables as string[]).length > 0) {
      lines.push(`\nMapped tables: ${(resolved.tables as string[]).join(', ')}`);
    }
    if (resolved.sql_expression) {
      lines.push(`\nSQL expression: \`${resolved.sql_expression}\``);
    }
    entities.push({ name: resolved.term as string, entity_type: 'glossary_term', combined_confidence: 0.9 });
  }

  for (const item of glossaryResults as Record<string, unknown>[]) {
    const name = (item.name ?? item.term ?? '') as string;
    if (name && !entities.some(e => e.name?.toLowerCase() === name.toLowerCase())) {
      const def = (item.definition ?? '') as string;
      lines.push(`\n**${name}**: ${def || 'No definition'}`);
      entities.push({ name, entity_type: 'glossary_term', combined_confidence: 0.8 });
    }
  }

  if (!lines.length) {
    // Fall back to search
    return handleSearch(question, state);
  }

  return buildResponse(lines.join('\n'), entities, {
    follow_ups: [`Search for tables related to ${query}`, `Show all glossary terms`],
  });
}

async function handleRelationship(
  question: string,
  state: ConversationState,
  clarifiedEntityId?: string,
): Promise<ModelChatResponse> {
  const resolution = await resolveFocusEntity(question, state, clarifiedEntityId);
  if (!resolution.entity) {
    return buildResponse(`Could not find entity "${resolution.query}".`, [], { query_type: 'not_found' });
  }
  const clarify = maybeClarify(question, resolution, state);
  if (clarify) return clarify;

  const entity = resolution.entity;
  const joins = await getJoins(entity.name ?? resolution.query);

  const lines = [`**${entity.name}** (${entity.entity_type}) has ${joins.length} join relationships:\n`];
  for (const j of joins.slice(0, 10)) {
    const name = (j.table_name ?? j.name ?? '') as string;
    const jtype = (j.join_type ?? j.type ?? '') as string;
    const conf = (j.confidence ?? '') as string | number;
    lines.push(`- **${name}** via ${jtype}${conf ? ` (confidence: ${conf})` : ''}`);
  }

  if (!joins.length) {
    lines.push('No join relationships found. Try running the Usage Extraction pipeline to discover joins from query logs.');
  }

  const entities: FastSearchResult[] = [entity, ...joins.map(j => ({
    name: (j.table_name ?? j.name ?? '') as string,
    entity_type: 'table',
    combined_confidence: (j.confidence ?? 0.7) as number,
  }))];

  // Build graph edges
  const graphData = entitiesToGraphData(entities);
  if (graphData) {
    graphData.edges = joins.slice(0, 10).map(j => ({
      source: entity.entity_id ?? entity.name ?? '',
      target: (j.table_name ?? j.name ?? '') as string,
      type: (j.join_type ?? 'JOINS') as string,
    }));
  }

  return buildResponse(lines.join('\n'), entities, {
    graph_data: graphData,
    follow_ups: joins.length > 0
      ? [`What columns does ${entity.name} have?`, `Show lineage for ${entity.name}`]
      : [`Search for ${resolution.query}`, `Show all tables`],
  });
}

async function handleColumns(
  question: string,
  state: ConversationState,
  clarifiedEntityId?: string,
): Promise<ModelChatResponse> {
  const resolution = await resolveFocusEntity(question, state, clarifiedEntityId);
  if (!resolution.entity) {
    return buildResponse(`Could not find entity "${resolution.query}".`, [], { query_type: 'not_found' });
  }
  const clarify = maybeClarify(question, resolution, state);
  if (clarify) return clarify;

  const entity = resolution.entity;
  const columns = await getColumns(entity.name ?? resolution.query);

  const lines = [`**${entity.name}** has ${columns.length} columns:\n`];
  for (const col of columns.slice(0, 25)) {
    const name = (col.name ?? '') as string;
    const dtype = (col.data_type ?? col.type ?? '') as string;
    const desc = (col.description ?? '') as string;
    lines.push(`- \`${name}\`${dtype ? ` (${dtype})` : ''}${desc ? ` — ${desc.slice(0, 60)}` : ''}`);
  }

  if (!columns.length) {
    lines.push('No columns found for this entity.');
  }

  return buildResponse(lines.join('\n'), [entity], {
    follow_ups: [`What joins to ${entity.name}?`, `Show lineage for ${entity.name}`],
  });
}

async function handleComparison(question: string): Promise<ModelChatResponse> {
  const terms = extractSearchTerms(question);

  // Pick the best match per search term (one entity per term)
  const bestPerTerm: FastSearchResult[] = [];
  for (const term of terms.slice(0, 4)) {
    const results = await graphSearch(term, 3);
    const best = results.find(r => !bestPerTerm.some(e => e.name?.toLowerCase() === r.name?.toLowerCase()));
    if (best) bestPerTerm.push(best);
  }

  if (bestPerTerm.length < 2) {
    return buildResponse(
      `Found ${bestPerTerm.length} entities but need at least 2 for comparison. Try being more specific.`,
      bestPerTerm,
      { query_type: 'not_found' },
    );
  }

  // Get columns for all entities (up to 3)
  const entities = bestPerTerm.slice(0, 3);
  const allCols = await Promise.all(entities.map(e => getColumns(e.name ?? '')));

  const lines: string[] = [];

  if (entities.length === 2) {
    const [a, b] = entities;
    const [cols_a, cols_b] = allCols;
    const colNamesA = new Set(cols_a.map(c => (c.name as string ?? '').toLowerCase()));
    const colNamesB = new Set(cols_b.map(c => (c.name as string ?? '').toLowerCase()));
    const common = [...colNamesA].filter(c => colNamesB.has(c));
    const onlyA = [...colNamesA].filter(c => !colNamesB.has(c));
    const onlyB = [...colNamesB].filter(c => !colNamesA.has(c));

    lines.push(
      `## Comparison: \`${a.name}\` vs \`${b.name}\`\n`,
      `| Aspect | ${a.name} | ${b.name} |`,
      `|--------|-------|-------|`,
      `| Type | ${a.entity_type} | ${b.entity_type} |`,
      `| Columns | ${cols_a.length} | ${cols_b.length} |`,
      `| Common columns | ${common.length} | ${common.length} |`,
    );
    if (common.length > 0) lines.push(`\n**Common columns:** ${common.slice(0, 10).join(', ')}`);
    if (onlyA.length > 0) lines.push(`\n**Only in ${a.name}:** ${onlyA.slice(0, 10).join(', ')}`);
    if (onlyB.length > 0) lines.push(`\n**Only in ${b.name}:** ${onlyB.slice(0, 10).join(', ')}`);
  } else {
    // 3-way comparison
    lines.push(`## Comparison: ${entities.map(e => `\`${e.name}\``).join(' vs ')}\n`);
    const header = `| Aspect | ${entities.map(e => e.name).join(' | ')} |`;
    const sep = `|--------${entities.map(() => '|-------').join('')}|`;
    lines.push(header, sep);
    lines.push(`| Type | ${entities.map(e => e.entity_type).join(' | ')} |`);
    lines.push(`| Columns | ${allCols.map(c => c.length).join(' | ')} |`);

    const colSets = allCols.map(cols => new Set(cols.map(c => (c.name as string ?? '').toLowerCase())));
    const allColNames = new Set(colSets.flatMap(s => [...s]));
    const sharedByAll = [...allColNames].filter(c => colSets.every(s => s.has(c)));
    lines.push(`| Shared columns | ${sharedByAll.length} | ${sharedByAll.length} | ${sharedByAll.length} |`);

    if (sharedByAll.length > 0) lines.push(`\n**Columns in all ${entities.length}:** ${sharedByAll.slice(0, 10).join(', ')}`);
    for (let i = 0; i < entities.length; i++) {
      const unique = [...colSets[i]].filter(c => colSets.every((s, j) => j === i || !s.has(c)));
      if (unique.length > 0) lines.push(`\n**Only in ${entities[i].name}:** ${unique.slice(0, 8).join(', ')}`);
    }
  }

  return buildResponse(lines.join('\n'), entities, {
    follow_ups: entities.slice(0, 2).map(e => `What joins to ${e.name}?`),
  });
}

async function handleStats(): Promise<ModelChatResponse> {
  const health = await getGraphHealth();
  if (!health.total_entities) {
    return buildResponse('Graph health endpoint unreachable.', [], { query_type: 'error' });
  }

  const relDist = (health.relationship_type_distribution ?? {}) as Record<string, number>;
  const topRels = Object.entries(relDist).sort((a, b) => b[1] - a[1]).slice(0, 8);

  const lines = [
    '## Knowledge Graph Statistics\n',
    `- **Entities:** ${health.total_entities}`,
    `- **Relationships:** ${health.total_relationships}`,
    `- **Quality Score:** ${health.quality_score}/100`,
    `- **Edge Density:** ${(health.edge_density as number)?.toFixed(2)}`,
    `- **Orphan Nodes:** ${health.orphan_count}`,
    `- **Cross-layer Edges:** ${(health.cross_layer_percentage as number)?.toFixed(1)}%`,
    `\n### Relationship Types`,
    ...topRels.map(([type, count]) => `- ${type.replace('RelationshipType.', '')}: ${count}`),
  ];

  return buildResponse(lines.join('\n'), [], {
    query_type: 'stats',
    follow_ups: ['Search for tables', 'Show all glossary terms', 'What tables have no description?'],
  });
}

async function handleLineage(
  question: string,
  state: ConversationState,
  clarifiedEntityId?: string,
): Promise<ModelChatResponse> {
  const resolution = await resolveFocusEntity(question, state, clarifiedEntityId);
  if (!resolution.entity) {
    return buildResponse(`Could not find entity "${resolution.query}".`, [], { query_type: 'not_found' });
  }
  const clarify = maybeClarify(question, resolution, state);
  if (clarify) return clarify;

  const entity = resolution.entity;
  const entityId = entity.entity_id ?? entity.name ?? '';

  // Use reachability to find connected entities
  const direction = question.toLowerCase().includes('downstream') ? 'outgoing' : 'incoming';
  let reachable: Record<string, unknown>[] = [];
  let lineageError: string | null = null;
  try {
    const { data } = await client.get(`/paths/${encodeURIComponent(entityId)}/reachable`, {
      params: { hops: 4, direction, limit: 15 },
    });
    reachable = data?.reachable_entities ?? [];
  } catch (err) {
    lineageError = err instanceof Error ? err.message : 'Lineage lookup failed';
  }

  const lines = [`**${entity.name}** ${direction === 'incoming' ? 'upstream' : 'downstream'} lineage:\n`];
  const lineageEntities: FastSearchResult[] = [entity];

  if (lineageError) {
    lines.push(`Lineage lookup failed: ${lineageError}`);
  } else if (reachable.length > 0) {
    for (const item of reachable) {
      const e = (item.entity ?? item) as Record<string, unknown>;
      const name = (e.name ?? '') as string;
      const etype = (e.entity_type ?? '') as string;
      const dist = (item.distance ?? '') as number;
      if (name) {
        lines.push(`- **${name}** (${etype}) — ${dist} hop${dist !== 1 ? 's' : ''} away`);
        lineageEntities.push({ name, entity_type: etype, combined_confidence: 0.7 });
      }
    }
  } else {
    lines.push('No lineage connections found. The entity may not have upstream/downstream relationships in the graph.');
  }

  return buildResponse(lines.join('\n'), lineageEntities, {
    follow_ups: [
      direction === 'incoming' ? `Show downstream lineage for ${entity.name}` : `Show upstream lineage for ${entity.name}`,
      `What columns does ${entity.name} have?`,
    ],
  });
}

// ─── Main entry point ───────────────────────────────────────────────

export async function sendChatMessage(
  question: string,
  conversation_id?: string,
  _role?: string,
  clarification_response?: string,
): Promise<ModelChatResponse> {
  const convId = conversation_id ?? crypto.randomUUID();
  const state = getConversation(convId);
  const intent = detectIntent(question);

  let response: ModelChatResponse;
  switch (intent) {
    case 'definition': response = await handleDefinition(question, state); break;
    case 'relationship': response = await handleRelationship(question, state, clarification_response); break;
    case 'columns': response = await handleColumns(question, state, clarification_response); break;
    case 'comparison': response = await handleComparison(question); break;
    case 'stats': response = await handleStats(); break;
    case 'lineage': response = await handleLineage(question, state, clarification_response); break;
    case 'search':
    case 'path': // paths use search for now
    default: response = await handleSearch(question, state); break;
  }

  // Remember what this turn was about so follow-ups can refer back to it
  if (!response.clarification) {
    const cited = response.citations
      .filter(c => c.entity_id || c.source)
      .map(c => ({
        entity_id: c.entity_id,
        name: c.source?.split(': ').pop(),
        combined_confidence: c.confidence,
      }));
    if (cited.length > 0) state.entities = cited;
  }

  response.conversation_id = convId;
  response.technical_details = JSON.stringify(
    {
      intent,
      search_terms: extractSearchTerms(question),
      clarification_response: clarification_response ?? null,
      context_entities: state.entities.slice(0, 3).map(e => e.name),
    },
    null,
    2,
  );
  return response;
}

export async function streamChatMessage(
  question: string,
  conversation_id?: string,
  role?: string,
  _onChunk?: (chunk: string) => void,
): Promise<ModelChatResponse> {
  // Stream not needed — Graph API calls are fast
  return sendChatMessage(question, conversation_id, role);
}

export async function getModelStats(): Promise<Record<string, unknown>> {
  return getGraphHealth();
}
