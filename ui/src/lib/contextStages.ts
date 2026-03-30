/**
 * Stage Data Extraction Engine.
 *
 * Parses a ContextPackage into 10 PipelineStage objects, each containing
 * the Cytoscape elements, token estimates, and detail metadata that stage
 * contributes to the context package.
 *
 * Key design decisions:
 * - Columns are NOT individual graph nodes. Tables carry a column count badge.
 * - Stages 10-12 (examples, personalization, assembly) merged into "Finalization".
 * - Token estimates are approximate (JSON.stringify length / 4).
 */

import type cytoscape from 'cytoscape';
import type { ContextPackage, TableRecommendation } from '../api/types.ts';

// ---------------------------------------------------------------------------
// Stage definitions
// ---------------------------------------------------------------------------

export const STAGE_DEFS = [
  { id: 'concepts',       name: 'Concepts',        icon: 'Lightbulb',  color: '#C4A46C' },
  { id: 'terms',          name: 'Terms',            icon: 'BookOpen',   color: '#8F7EB8' },
  { id: 'embedding',      name: 'Semantic Search',  icon: 'Sparkles',   color: '#9B6FE0' },
  { id: 'metrics',        name: 'Metrics',          icon: 'BarChart2',  color: '#6FA585' },
  { id: 'layer-business', name: 'Business',         icon: 'Briefcase',  color: '#B8A080' },
  { id: 'layer-semantic', name: 'Semantic',         icon: 'Diamond',    color: '#C4A46C' },
  { id: 'layer-logical',  name: 'Logical',          icon: 'Layers',     color: '#8CAA8F' },
  { id: 'layer-physical', name: 'Physical',         icon: 'Database',   color: '#6E8FA5' },
  { id: 'joins',          name: 'Joins',            icon: 'GitMerge',   color: '#7E8A9A' },
  { id: 'finalization',   name: 'Finalization',     icon: 'Package',    color: '#80A0B8' },
] as const;

export type StageId = typeof STAGE_DEFS[number]['id'];

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

/** Full provenance data for an entity in the context package. */
export interface EntityProvenance {
  /** The concept(s) that led to this entity being discovered */
  derivedFromConcepts?: string[];
  /** Glossary term that resolved to this entity */
  resolvedViaTerm?: { termName: string; termId: string; definition: string; matchType: string; matchConfidence: number };
  /** SQL expression associated with this entity */
  sqlExpression?: string;
  /** Column references (canonical IDs) that link this entity */
  columnReferences?: string[];
  /** Model references (canonical IDs) */
  modelReferences?: string[];
  /** Embedding sub-scores */
  embeddingScores?: { semantic?: number; structural?: number; similarity: number; matchSource?: string };
  /** Join conditions (for join path entities) */
  joinConditions?: Array<{ leftColumn: string; rightColumn: string; joinType: string; confidence: number; source: string }>;
  /** Table description (for table entities) */
  description?: string;
  /** Column details (for table entities) */
  columns?: Array<{ name: string; dataType: string; role?: string; description?: string }>;
  /** Metric SQL snippet */
  metricSql?: string;
  /** Metric dimensions */
  metricDimensions?: string[];
}

export interface StageDetail {
  entityId: string;
  entityName: string;
  entityType: string;
  confidence: number;
  discoverySource?: string;
  reason?: string;
  tokenContribution?: number;
  columnCount?: number;
  /** Full provenance data — click to expand */
  provenance?: EntityProvenance;
}

export interface StageStats {
  tables: number;
  columns: number;
  concepts: number;
  joins: number;
  metrics: number;
}

export interface PipelineStage {
  id: StageId;
  name: string;
  icon: string;
  color: string;
  nodes: cytoscape.ElementDefinition[];
  edges: cytoscape.ElementDefinition[];
  /** IDs of entities in the real knowledge graph that this stage selects.
   *  Used for highlighting nodes on the full graph view. */
  graphMatchIds: string[];
  tokenEstimate: number;
  details: StageDetail[];
  stats: StageStats;
}

export interface CumulativeState {
  allElements: cytoscape.ElementDefinition[];
  allNodeIds: Set<string>;
  /** IDs that exist in the real knowledge graph (for highlighting on full graph) */
  allGraphMatchIds: Set<string>;
  cumulativeTokens: number;
  cumulativeStats: StageStats;
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function estimateTokens(data: unknown): number {
  try { return Math.ceil(JSON.stringify(data).length / 4); }
  catch { return 0; }
}

function makeNode(
  id: string, label: string, entityType: string,
  sourceSystem: string, stageId: string,
  extra?: Record<string, unknown>,
): cytoscape.ElementDefinition {
  return {
    group: 'nodes',
    data: { id, label: label.length > 22 ? label.slice(0, 22) + '...' : label, entity_type: entityType, source_system: sourceSystem, stage: stageId, ...extra },
  };
}

function makeEdge(
  source: string, target: string, relType: string,
  stageId: string, confidence: number = 1,
): cytoscape.ElementDefinition {
  return {
    group: 'edges',
    data: { id: `${source}-${target}-${relType}`, source, target, relationship_type: relType, confidence, stage: stageId },
  };
}

const LAYER_ENTITY_TYPES: Record<string, string[]> = {
  'layer-business': ['glossary_category', 'business_term'],
  'layer-semantic': ['dbt_metric', 'dbt_exposure', 'semantic_model'],
  'layer-logical': ['dbt_model', 'dbt_source', 'dataform_table'],
  'layer-physical': ['table', 'view'],
};

// entityTypeToLayer available for consumers if needed
export function entityTypeToLayer(et: string): string | null {
  for (const [layer, types] of Object.entries(LAYER_ENTITY_TYPES)) {
    if (types.includes(et)) return layer;
  }
  return null;
}

// ---------------------------------------------------------------------------
// Stage extraction
// ---------------------------------------------------------------------------

export function extractStages(pkg: ContextPackage): PipelineStage[] {
  const allNodeIds = new Set<string>();
  const stages: PipelineStage[] = [];

  for (const def of STAGE_DEFS) {
    const stage = extractSingleStage(def.id as StageId, def, pkg, allNodeIds);
    // Register nodes
    for (const n of stage.nodes) allNodeIds.add(n.data.id as string);
    stages.push(stage);
  }
  return stages;
}

function extractSingleStage(
  id: StageId, def: typeof STAGE_DEFS[number],
  pkg: ContextPackage, existingIds: Set<string>,
): PipelineStage {
  const base = { id, name: def.name, icon: def.icon, color: def.color };
  const nodes: cytoscape.ElementDefinition[] = [];
  const edges: cytoscape.ElementDefinition[] = [];
  const graphMatchIds: string[] = [];
  const details: StageDetail[] = [];
  const stats: StageStats = { tables: 0, columns: 0, concepts: 0, joins: 0, metrics: 0 };

  switch (id) {
    // -----------------------------------------------------------------------
    case 'concepts': {
      for (const c of pkg.business_concepts ?? []) {
        const nid = `concept:${c.concept}`;
        if (existingIds.has(nid)) continue;
        nodes.push(makeNode(nid, c.concept, c.type || 'dimension', 'context', id));
        details.push({
          entityId: nid, entityName: c.concept, entityType: c.type || 'dimension', confidence: c.confidence,
          reason: `Extracted from question: "${c.original_text}"`,
          provenance: {
            derivedFromConcepts: c.synonyms?.length ? c.synonyms : undefined,
          },
        });
        stats.concepts++;
      }
      break;
    }

    // -----------------------------------------------------------------------
    case 'terms': {
      for (const m of pkg.semantic_mappings ?? []) {
        if (!m.glossary_term) continue;
        const nid = `term:${m.glossary_term.term_id}`;
        if (existingIds.has(nid)) continue;
        nodes.push(makeNode(nid, m.glossary_term.term_name, 'glossary_term', 'glossary', id));
        // Real graph ID for highlighting
        graphMatchIds.push(m.glossary_term.term_id);
        details.push({
          entityId: nid, entityName: m.glossary_term.term_name, entityType: 'glossary_term',
          confidence: m.glossary_term.match_confidence, reason: `${m.glossary_term.match_type} match for "${m.concept.concept}"`,
          provenance: {
            derivedFromConcepts: [m.concept.concept],
            resolvedViaTerm: {
              termName: m.glossary_term.term_name,
              termId: m.glossary_term.term_id,
              definition: m.glossary_term.definition,
              matchType: m.glossary_term.match_type,
              matchConfidence: m.glossary_term.match_confidence,
            },
            sqlExpression: m.sql_expression ?? undefined,
            columnReferences: m.column_references?.length ? m.column_references : undefined,
            modelReferences: m.model_references?.length ? m.model_references : undefined,
          },
        });
        const conceptId = `concept:${m.concept.concept}`;
        if (existingIds.has(conceptId)) {
          edges.push(makeEdge(conceptId, nid, 'RESOLVES_TO', id, m.glossary_term.match_confidence));
        }
        // Also add model_references and column_references as graph matches
        for (const ref of m.model_references ?? []) graphMatchIds.push(ref);
        for (const ref of m.column_references ?? []) graphMatchIds.push(ref);
      }
      break;
    }

    // -----------------------------------------------------------------------
    case 'embedding': {
      const rawMatches = pkg.metadata?.embedding_discovery?.raw_matches ?? [];
      for (const rm of rawMatches) {
        if (existingIds.has(rm.entity_id)) continue;
        nodes.push(makeNode(rm.entity_id, rm.name, rm.entity_type, 'embedding', id, { discovery_source: 'embedding' }));
        // entity_id is already a real graph ID
        graphMatchIds.push(rm.entity_id);
        details.push({
          entityId: rm.entity_id, entityName: rm.name, entityType: rm.entity_type,
          confidence: rm.similarity_score, discoverySource: 'embedding',
          reason: `similarity: ${rm.similarity_score.toFixed(2)}`,
          provenance: {
            embeddingScores: {
              similarity: rm.similarity_score,
              semantic: rm.semantic_score,
              structural: rm.structural_score,
              matchSource: rm.match_source,
            },
          },
        });
      }
      break;
    }

    // -----------------------------------------------------------------------
    case 'metrics': {
      for (const met of pkg.metric_definitions ?? []) {
        const nid = `metric:${met.name}`;
        if (existingIds.has(nid)) continue;
        nodes.push(makeNode(nid, met.label || met.name, 'dbt_metric', 'semantic', id));
        details.push({
          entityId: nid, entityName: met.label || met.name, entityType: met.metric_type,
          confidence: met.relevance_score, reason: met.description,
          provenance: {
            metricSql: met.sql_snippet ?? met.expression ?? undefined,
            metricDimensions: met.dimensions?.length ? met.dimensions : undefined,
            description: met.description,
          },
        });
        stats.metrics++;
        // Edge: concept → metric if concept exists
        const conceptId = `concept:${met.name}`;
        if (existingIds.has(conceptId)) {
          edges.push(makeEdge(conceptId, nid, 'RESOLVES_TO', id, met.relevance_score));
        }
      }
      break;
    }

    // -----------------------------------------------------------------------
    case 'layer-business':
    case 'layer-semantic':
    case 'layer-logical':
    case 'layer-physical': {
      const layerTypes = LAYER_ENTITY_TYPES[id] ?? [];
      const tables = (pkg.recommended_tables ?? []).filter(t => {
        const et = t.canonical_id.split(':')[0] === 'bigquery' ? 'table' : guessEntityType(t);
        return layerTypes.includes(et);
      });
      // For physical layer, if no entity_type hint, assume all unassigned tables are physical
      const assignedTables = id === 'layer-physical'
        ? getUnassignedTables(pkg.recommended_tables ?? [], existingIds)
        : tables;
      const actualTables = id === 'layer-physical' ? assignedTables : tables;

      for (const t of actualTables) {
        addTableNode(t, id, nodes, edges, details, stats, existingIds, pkg);
        // Table canonical_id is a real graph ID
        if (t.canonical_id) graphMatchIds.push(t.canonical_id);
      }
      break;
    }

    // -----------------------------------------------------------------------
    case 'joins': {
      for (const jp of pkg.join_paths ?? []) {
        for (let i = 0; i < jp.tables.length - 1; i++) {
          const src = jp.tables[i];
          const tgt = jp.tables[i + 1];
          // Only add edge if both endpoints exist
          if ((existingIds.has(src) || nodes.some(n => n.data.id === src)) &&
              (existingIds.has(tgt) || nodes.some(n => n.data.id === tgt))) {
            const eid = `join-${i}-${src}-${tgt}`;
            if (!edges.some(e => e.data.id === eid)) {
              edges.push(makeEdge(src, tgt, 'JOINS', id, jp.path_confidence));
            }
          }
        }
        stats.joins++;
        details.push({
          entityId: `joinpath-${jp.tables.join('-')}`,
          entityName: (jp.table_names ?? jp.tables.map(t => t.split('.').pop())).join(' → '),
          entityType: 'join_path', confidence: jp.path_confidence,
          reason: `${jp.path_length} hops`,
          provenance: {
            joinConditions: jp.conditions?.map(c => ({
              leftColumn: c.left_column,
              rightColumn: c.right_column,
              joinType: c.join_type,
              confidence: c.confidence,
              source: c.source,
            })),
          },
        });
      }
      break;
    }

    // -----------------------------------------------------------------------
    case 'finalization': {
      // No new graph nodes. Aggregate examples + personalization + assembly.
      for (const eq of pkg.example_queries ?? []) {
        details.push({
          entityId: `example-${eq.natural_language.slice(0, 30)}`,
          entityName: eq.natural_language.length > 60 ? eq.natural_language.slice(0, 60) + '...' : eq.natural_language,
          entityType: 'example_query', confidence: eq.similarity_score,
          reason: eq.verified ? 'verified' : undefined,
        });
      }
      break;
    }
  }

  // Compute token estimate
  const tokenEstimate = computeStageTokens(id, pkg, details);

  return { ...base, nodes, edges, graphMatchIds, tokenEstimate, details, stats };
}

// ---------------------------------------------------------------------------
// Table node helper
// ---------------------------------------------------------------------------

function addTableNode(
  t: TableRecommendation, stageId: StageId,
  nodes: cytoscape.ElementDefinition[], edges: cytoscape.ElementDefinition[],
  details: StageDetail[], stats: StageStats,
  existingIds: Set<string>, pkg: ContextPackage,
) {
  const nid = t.canonical_id || `table:${t.name}`;
  if (existingIds.has(nid) || nodes.some(n => n.data.id === nid)) return;

  const colCount = t.columns.length;
  nodes.push(makeNode(nid, t.name, 'table', 'physical', stageId, {
    column_count: colCount,
    discovery_source: t.discovery_source || 'keyword',
  }));
  // Find which concepts/terms mapped to this table
  const derivedConcepts: string[] = [];
  const resolvedTerm = (() => {
    for (const m of pkg.semantic_mappings ?? []) {
      if (m.model_references?.includes(nid) || m.model_references?.includes(t.name)) {
        derivedConcepts.push(m.concept.concept);
        if (m.glossary_term) {
          return {
            termName: m.glossary_term.term_name,
            termId: m.glossary_term.term_id,
            definition: m.glossary_term.definition,
            matchType: m.glossary_term.match_type,
            matchConfidence: m.glossary_term.match_confidence,
          };
        }
      }
    }
    return undefined;
  })();

  details.push({
    entityId: nid, entityName: t.name, entityType: 'table',
    confidence: t.relevance_score,
    discoverySource: t.discovery_source,
    reason: t.relevance_reason,
    tokenContribution: estimateTokens(t),
    columnCount: colCount,
    provenance: {
      derivedFromConcepts: derivedConcepts.length ? derivedConcepts : undefined,
      resolvedViaTerm: resolvedTerm,
      description: t.description ?? undefined,
      columns: t.columns.map(c => ({
        name: c.name,
        dataType: c.data_type,
        role: c.role,
        description: c.description ?? undefined,
      })),
    },
  });
  stats.tables++;
  stats.columns += colCount;

  // Edges: concept/term → table via semantic mappings
  for (const m of pkg.semantic_mappings ?? []) {
    if (m.model_references?.includes(nid) || m.model_references?.includes(t.name)) {
      const conceptId = `concept:${m.concept.concept}`;
      if (existingIds.has(conceptId)) {
        edges.push(makeEdge(conceptId, nid, 'MAPS_TO', stageId, m.confidence));
      }
      if (m.glossary_term) {
        const termId = `term:${m.glossary_term.term_id}`;
        if (existingIds.has(termId)) {
          edges.push(makeEdge(termId, nid, 'DEFINES', stageId, m.glossary_term.match_confidence));
        }
      }
    }
  }
}

// ---------------------------------------------------------------------------
// Entity type guessing
// ---------------------------------------------------------------------------

function guessEntityType(t: TableRecommendation): string {
  const id = t.canonical_id || '';
  if (id.startsWith('dbt_model:') || id.startsWith('model:')) return 'dbt_model';
  if (id.startsWith('dbt_source:') || id.startsWith('source:')) return 'dbt_source';
  if (id.startsWith('dataform:')) return 'dataform_table';
  if (id.startsWith('glossary:')) return 'glossary_category';
  if (id.startsWith('semantic_model:')) return 'semantic_model';
  return 'table';
}

function getUnassignedTables(tables: TableRecommendation[], existingIds: Set<string>): TableRecommendation[] {
  return tables.filter(t => {
    const nid = t.canonical_id || `table:${t.name}`;
    return !existingIds.has(nid);
  });
}

// ---------------------------------------------------------------------------
// Token estimation per stage
// ---------------------------------------------------------------------------

function computeStageTokens(id: StageId, pkg: ContextPackage, details: StageDetail[]): number {
  switch (id) {
    case 'concepts':
      return estimateTokens(pkg.business_concepts);
    case 'terms':
      return estimateTokens(pkg.semantic_mappings?.filter(m => m.glossary_term));
    case 'embedding':
      return estimateTokens(pkg.metadata?.embedding_discovery?.raw_matches);
    case 'metrics':
      return estimateTokens(pkg.metric_definitions);
    case 'layer-business':
    case 'layer-semantic':
    case 'layer-logical':
    case 'layer-physical': {
      // Sum token contributions from tables assigned to this stage
      return details.reduce((sum, d) => sum + (d.tokenContribution ?? 0), 0);
    }
    case 'joins':
      return estimateTokens(pkg.join_paths);
    case 'finalization':
      return estimateTokens(pkg.example_queries) + estimateTokens(pkg.intents) + estimateTokens(pkg.warnings);
    default:
      return 0;
  }
}

// ---------------------------------------------------------------------------
// Cumulative state
// ---------------------------------------------------------------------------

export function getCumulativeState(stages: PipelineStage[], index: number): CumulativeState {
  const allElements: cytoscape.ElementDefinition[] = [];
  const allNodeIds = new Set<string>();
  const allGraphMatchIds = new Set<string>();
  let cumulativeTokens = 0;
  const cumulativeStats: StageStats = { tables: 0, columns: 0, concepts: 0, joins: 0, metrics: 0 };

  for (let i = 0; i <= Math.min(index, stages.length - 1); i++) {
    const s = stages[i];
    allElements.push(...s.nodes, ...s.edges);
    for (const n of s.nodes) allNodeIds.add(n.data.id as string);
    for (const gid of s.graphMatchIds) allGraphMatchIds.add(gid);
    cumulativeTokens += s.tokenEstimate;
    cumulativeStats.tables += s.stats.tables;
    cumulativeStats.columns += s.stats.columns;
    cumulativeStats.concepts += s.stats.concepts;
    cumulativeStats.joins += s.stats.joins;
    cumulativeStats.metrics += s.stats.metrics;
  }

  return { allElements, allNodeIds, allGraphMatchIds, cumulativeTokens, cumulativeStats };
}
