/**
 * Layer → entity_types and relationship group → relationship_types mappings.
 * Kept in sync with entityTypeToLayer() in colors.ts and RelationshipType in core/models.py.
 */

export const LAYER_ENTITY_TYPES: Record<string, string[]> = {
  // Only joinable entities — excludes containers (dataset, schema) and catalog metadata
  // (catalog_entry, aspect) that create spurious paths via shared containment.
  Physical: ['table', 'view', 'column'],
  Logical: ['dbt_model', 'dbt_source', 'dbt_test', 'dataform_table', 'dbt_entity', 'dbt_semantic_model', 'dbt_saved_query'],
  Semantic: ['glossary_term', 'glossary_category', 'glossary'],
  Business: ['metric', 'dimension', 'measure', 'dbt_metric', 'dbt_measure', 'dbt_dimension'],
  Metadata: [],
};

export const RELATIONSHIP_TYPE_GROUPS: Record<string, string[]> = {
  Lineage: ['DERIVES_FROM', 'DEPENDS_ON', 'SOURCES_FROM', 'TRANSFORMS_TO', 'DERIVED_FROM'],
  Structural: ['CONTAINS', 'PART_OF', 'HAS_COLUMN'],
  Referential: ['REFERENCES', 'FOREIGN_KEY'],
  Semantic: ['APPLIES_TO', 'RELATED_TO', 'SYNONYM_OF', 'DEFINES', 'CATEGORIZED_IN'],
  Resolution: ['SAME_AS'],
  Quality: ['HAS_TEST', 'TESTS', 'HAS_ASSERTION'],
  Metadata: ['HAS_TAG', 'HAS_ASPECT', 'INSTANCE_OF', 'READS_FROM', 'WRITES_TO'],
};

export const ALL_LAYERS = Object.keys(LAYER_ENTITY_TYPES);
export const ALL_REL_GROUPS = Object.keys(RELATIONSHIP_TYPE_GROUPS);

/** Convert enabled layers to entity_types param. Returns undefined when all layers enabled (no filter). */
export function layersToEntityTypes(enabledLayers: Set<string>): string[] | undefined {
  if (enabledLayers.size === ALL_LAYERS.length) return undefined;
  const types: string[] = [];
  for (const layer of enabledLayers) {
    const layerTypes = LAYER_ENTITY_TYPES[layer];
    if (layerTypes) types.push(...layerTypes);
  }
  return types.length > 0 ? types : undefined;
}

/** Convert enabled relationship groups to relationship_types param. Returns undefined when all groups enabled. */
export function groupsToRelationshipTypes(enabledGroups: Set<string>): string[] | undefined {
  if (enabledGroups.size === ALL_REL_GROUPS.length) return undefined;
  const types: string[] = [];
  for (const group of enabledGroups) {
    const groupTypes = RELATIONSHIP_TYPE_GROUPS[group];
    if (groupTypes) types.push(...groupTypes);
  }
  return types.length > 0 ? types : undefined;
}
