// --- Neutral, muted layer palette ---
export const LAYER_COLORS: Record<string, string> = {
  physical: '#6E8FA5',   // steel blue
  logical: '#6FA585',    // sage
  semantic: '#C4A46C',   // warm sand
  business: '#8F7EB8',   // dusty lavender
  metadata: '#7E8A9A',   // cool gray
};

// Graph-specific edge constants
export const GRAPH_EDGE_COLOR = '#4B5563';
export const GRAPH_SAME_AS_COLOR = '#B8976A';

export const TAG_COLORS: Record<string, string> = {
  PII: '#EF4444',
  PII_ANONYMIZED: '#EF4444',
  FINANCIAL: '#F59E0B',
  FINANCIAL_SUMMARY: '#F59E0B',
  COMPLIANCE: '#8B5CF6',
  SENSITIVITY: '#F97316',
  STATISTICAL: '#0EA5E9',
  DOMAIN: '#94A3B8',
};

export const DISCOVERY_COLORS: Record<string, string> = {
  keyword: '#6E8FA5',
  embedding: '#8F7EB8',
  hybrid: '#6FA585',
};

export const SOURCE_COLORS: Record<string, string> = {
  bigquery: '#4285F4',
  dbt: '#FF694B',
  dataform: '#34A853',
  dataplex: '#FBBC04',
};

function interpolateColor(c1: string, c2: string, t: number): string {
  const r1 = parseInt(c1.slice(1, 3), 16);
  const g1 = parseInt(c1.slice(3, 5), 16);
  const b1 = parseInt(c1.slice(5, 7), 16);
  const r2 = parseInt(c2.slice(1, 3), 16);
  const g2 = parseInt(c2.slice(3, 5), 16);
  const b2 = parseInt(c2.slice(5, 7), 16);
  const r = Math.round(r1 + (r2 - r1) * t);
  const g = Math.round(g1 + (g2 - g1) * t);
  const b = Math.round(b1 + (b2 - b1) * t);
  return `#${r.toString(16).padStart(2, '0')}${g.toString(16).padStart(2, '0')}${b.toString(16).padStart(2, '0')}`;
}

export function confidenceColor(value: number): string {
  const clamped = Math.max(0, Math.min(1, value));
  if (clamped < 0.5) return interpolateColor('#EF4444', '#EAB308', clamped * 2);
  return interpolateColor('#EAB308', '#22C55E', (clamped - 0.5) * 2);
}

export function entityTypeToLayer(entityType: string): string {
  const map: Record<string, string> = {
    table: 'physical', view: 'physical', column: 'physical', schema: 'physical', dataset: 'physical',
    catalog_entry: 'physical', aspect: 'physical',
    dbt_model: 'logical', dbt_source: 'logical', dbt_test: 'logical', dataform_table: 'logical',
    glossary_term: 'semantic', glossary_category: 'semantic', glossary: 'semantic',
    metric: 'business', dimension: 'business', measure: 'business',
    dbt_metric: 'business', dbt_measure: 'business', dbt_dimension: 'business',
    dbt_entity: 'logical', dbt_semantic_model: 'logical', dbt_saved_query: 'logical',
  };
  return map[entityType?.toLowerCase()] || 'metadata';
}

/**
 * Build a short context line for search results to disambiguate entities.
 * e.g. "BigQuery . zendesk . tickets" for a column, "dbt . mrr" for a measure.
 */
export function entitySubtitle(
  canonicalId: string,
  sourceSystem: string,
  entityType: string,
  properties: Record<string, unknown>,
): string {
  const source = sourceSystem.replace('Extractor', '');
  const parts: string[] = [source];

  const colonIdx = canonicalId.indexOf(':');
  const idPath = colonIdx >= 0 ? canonicalId.slice(colonIdx + 1) : canonicalId;
  const segments = idPath.split('.');

  const p = properties || {};
  const et = entityType?.toLowerCase() || '';

  if (source === 'BigQuery') {
    const datasetId = (p.dataset_id as string) || (segments.length >= 3 ? segments[segments.length - 2] : '');
    if (et === 'column' && segments.length >= 4) {
      parts.push(`${segments[segments.length - 3]}.${segments[segments.length - 2]}`);
    } else if (datasetId) {
      parts.push(datasetId);
    }
  } else if (source === 'Dbt') {
    if (et === 'column' || et === 'dbt_column') {
      const parent = (p.parent_table_name as string) || '';
      if (parent) parts.push(parent);
    } else if (et === 'dbt_source') {
      const schema = (p.schema as string) || (p.source_name as string) || '';
      if (schema) parts.push(schema);
    } else if (et === 'dbt_model') {
      const schema = (p.schema as string) || '';
      if (schema) parts.push(schema);
    } else if (et === 'dbt_measure' || et === 'dbt_dimension' || et === 'dbt_entity') {
      const sm = (p.semantic_model as string) || '';
      if (sm) parts.push(sm);
    } else if (et === 'dbt_metric') {
      const group = (p.group as string) || '';
      if (group) parts.push(group);
    } else if (et === 'dbt_semantic_model') {
      const schema = (p.schema_name as string) || '';
      if (schema) parts.push(schema);
    } else if (et === 'dbt_test') {
      const testName = (p.test_name as string) || '';
      if (testName) parts.push(testName);
    }
  } else if (source === 'DataplexCatalog') {
    const fqn = (p.fully_qualified_name as string) || '';
    if (fqn) {
      const fqnPath = fqn.includes(':') ? fqn.split(':')[1] : fqn;
      const fqnSegs = fqnPath.split('.');
      if (fqnSegs.length >= 3) parts.push(`${fqnSegs[fqnSegs.length - 2]}.${fqnSegs[fqnSegs.length - 1]}`);
    }
  } else if (source === 'DataplexGlossary') {
    const parentCat = (p.parent_category as string) || (p.parent_glossary as string) || '';
    const match = parentCat.match(/glossaries\/([^/]+)/);
    if (match) parts.push(match[1].replace(/-/g, ' '));
  }

  return parts.join(' \u00b7 ');
}

/** Cytoscape node shape by entity type layer */
export function layerToShape(layer: string): string {
  const map: Record<string, string> = {
    physical: 'ellipse',
    logical: 'round-rectangle',
    semantic: 'diamond',
    business: 'hexagon',
    metadata: 'octagon',
  };
  return map[layer] || 'ellipse';
}

/** Human-readable layer labels */
export const LAYER_LABELS: Record<string, string> = {
  physical: 'Physical',
  logical: 'Logical',
  semantic: 'Semantic',
  business: 'Business',
  metadata: 'Metadata',
};

/** Short descriptions for each layer */
export const LAYER_DESCRIPTIONS: Record<string, string> = {
  physical: 'Tables, columns, datasets, views',
  logical: 'dbt models, sources, tests',
  semantic: 'Glossary terms, categories',
  business: 'Metrics, measures, dimensions',
  metadata: 'Tags, aspects, other',
};

// --- Wizard Integration Colors (Phase 22.6) ---

export const WIZARD_COLORS = {
  generating: '#14B8A6',
  queued: '#14B8A6',
  context_source: '#F59E0B',
  context_ring: '#5EEAD4',
} as const;

export const DRAFT_BADGE_COLORS: Record<string, string> = {
  pending: '#8B5CF6',
  accepted: '#22C55E',
  edited: '#22C55E',
  published: '#22C55E',
  rejected: '#EF4444',
} as const;

export const CONTEXT_CATEGORY_COLORS: Record<string, string> = {
  upstream_lineage: '#3B82F6',
  downstream_lineage: '#0EA5E9',
  glossary_terms: '#F59E0B',
  dbt_links: '#FF694B',
  usage_stats: '#38BDF8',
  quality_info: '#22C55E',
  tags: '#94A3B8',
  semantic_layer: '#A855F7',
} as const;
