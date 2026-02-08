export const LAYER_COLORS: Record<string, string> = {
  physical: '#3B82F6',
  logical: '#10B981',
  semantic: '#F59E0B',
  business: '#8B5CF6',
  metadata: '#64748B',
};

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
  keyword: '#3B82F6',    // blue
  embedding: '#A855F7',  // purple
  hybrid: '#22C55E',     // green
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
