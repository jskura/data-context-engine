# Phase 22 Implementation TDD: Graph Explorer UI — Phases 22.2–22.4

**Version**: 1.1
**Date**: 2026-02-07
**Status**: Ready for Implementation
**Depends on**: Phase 22.1 (complete — 40 files in `ui/`)
**Parent TDD**: `docs/tdd/PHASE_22_GRAPH_EXPLORER_UI_TDD.md`
**PRD**: `docs/design/GRAPH_EXPLORER_UI_PRD.md`

---

## Context

Phase 22.1 is complete: 40 files in `ui/` providing a React 19 + Vite 7 + TypeScript + Tailwind CSS 4 shell with 2 working pages (Overview, Explore). The remaining 7 pages are stubbed in the nav rail but have no routes, components, or API modules. This TDD covers the full implementation of Phases 22.2 through 22.4, designed for handover to a developer agent.

> **Phase 22.5 (Context Assembly Visualizer) is deferred** — not in scope for this implementation round.

**Current state**: 2 of 9 pages working. TypeScript compiles clean. Vite builds in 3.8s.
**Target state**: All 9 pages working with graph visualization, lineage, glossary, paths, governance, patterns, and health dashboard.

## Implementation Sequence

Execute phases sequentially. Within each phase, follow this order:
1. Add TypeScript types to `ui/src/api/types.ts`
2. Create API modules in `ui/src/api/`
3. Build shared/reusable components
4. Build page-specific components
5. Create the page component
6. Wire route in `App.tsx` and enable in `constants.ts`
7. Verify with `npx tsc --noEmit && npx vite build`

## Prerequisites (Before Phase 22.2)

```bash
cd ui
npm install cytoscape cytoscape-cose-bilkent cytoscape-dagre cytoscape-cola @types/cytoscape
```

Add to `ui/src/vite-env.d.ts`:
```typescript
declare module 'cytoscape-cose-bilkent';
declare module 'cytoscape-dagre';
declare module 'cytoscape-cola';
```

---

# PHASE 22.2: Graph Explorer + Lineage + Glossary

## 22.2.1 — New TypeScript Types

**File**: `ui/src/api/types.ts` — append these interfaces:

```typescript
// --- Lineage ---
export interface LineageNode {
  entity: Entity;
  depth: number;
  path: string[]; // relationship types traversed
}

export interface LineageResponse {
  root_entity_id: string;
  direction: 'upstream' | 'downstream';
  max_depth: number;
  nodes: LineageNode[];
  relationships: Relationship[];
  total_nodes: number;
  truncated: boolean;
}

// --- Export (Cytoscape format) ---
export interface CytoscapeNode {
  data: {
    id: string;
    label: string;
    entity_type: string;
    source_system: string;
  };
}

export interface CytoscapeEdge {
  data: {
    source: string;
    target: string;
    relationship_type: string;
    confidence: number;
  };
}

export interface CytoscapeExport {
  elements: {
    nodes: CytoscapeNode[];
    edges: CytoscapeEdge[];
  };
  metadata: {
    node_count: number;
    edge_count: number;
    exported_at: string;
    took_ms: number;
  };
}

// --- Graph Visualization Data ---
export interface GraphNode {
  id: string;
  label: string;
  type: string;
  source: string;
  properties: Record<string, unknown>;
}

export interface GraphEdge {
  source: string;
  target: string;
  type: string;
  properties: Record<string, unknown>;
}

export interface GraphData {
  nodes: GraphNode[];
  edges: GraphEdge[];
  total_nodes: number;
  total_edges: number;
}

// --- Glossary ---
export interface GlossaryTerm {
  canonical_id: string;
  entity_type: string;
  name: string;
  source_system: string;
  extracted_at: string;
  properties: Record<string, unknown>;
}

// --- Fast Search (different shape from /search) ---
export interface FastSearchResult {
  entity_id?: string;
  id?: string;
  name: string;
  entity_type: string;
  confidence?: number;
  relevance_score?: number;
  role_boost?: number;
  description?: string;
  source_system?: string;
  [key: string]: unknown;
}

export interface FastSearchResponse {
  query: string;
  results: FastSearchResult[];
  total_found: number;
  sources_searched: string[];
  needs_disambiguation: boolean;
  took_ms: number;
}
```

> **Note**: The `/fast/search` endpoint returns a **different shape** from `/search`. Result items are flattened dicts (not wrapped in `{ entity, score, matched_fields }`), and the response uses `total_found` (not `total`) with additional `sources_searched` and `needs_disambiguation` fields. The EntityPicker component must use `result.entity_id ?? result.id` for the entity ID and `result.name` directly (not `result.entity.name`).

## 22.2.2 — New API Modules

### `ui/src/api/lineage.ts`

```typescript
import client from './client.ts';
import type { LineageResponse } from './types.ts';

export async function getUpstreamLineage(
  entityId: string,
  params: { max_depth?: number; max_nodes?: number; min_confidence?: number } = {}
): Promise<LineageResponse> {
  const { data } = await client.get(`/lineage/${encodeURIComponent(entityId)}/upstream`, {
    params: { max_depth: 5, max_nodes: 1000, include_properties: true, ...params },
  });
  return data;
}

export async function getDownstreamLineage(
  entityId: string,
  params: { max_depth?: number; max_nodes?: number; min_confidence?: number } = {}
): Promise<LineageResponse> {
  const { data } = await client.get(`/lineage/${encodeURIComponent(entityId)}/downstream`, {
    params: { max_depth: 5, max_nodes: 1000, include_properties: true, ...params },
  });
  return data;
}
```

### `ui/src/api/export.ts`

```typescript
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
```

### `ui/src/api/glossary.ts`

```typescript
import client from './client.ts';
import type { PaginatedEntities, Entity } from './types.ts';

export async function getGlossaries(params: { offset?: number; limit?: number } = {}): Promise<PaginatedEntities> {
  const { data } = await client.get('/glossary/glossaries', { params: { offset: 0, limit: 100, ...params } });
  return data;
}

export async function getGlossaryTerms(glossaryId: string, params: { category_id?: string; offset?: number; limit?: number } = {}): Promise<PaginatedEntities> {
  const { data } = await client.get(`/glossary/glossaries/${encodeURIComponent(glossaryId)}/terms`, { params: { offset: 0, limit: 100, ...params } });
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

export async function searchGlossary(q: string, params: { limit?: number } = {}): Promise<PaginatedEntities> {
  const { data } = await client.get('/glossary/search', { params: { q, limit: 50, ...params } });
  return data;
}
```

> **Note**: The `/export/cytoscape` endpoint returns a plain dict (no Pydantic model), but its structure matches the `CytoscapeExport` interface above. No formal schema validation exists on the backend for this endpoint.

## 22.2.3 — GraphCanvas Component (Critical Shared Component)

**File**: `ui/src/components/graph/GraphCanvas.tsx`

This is the most important component in the entire UI. It wraps Cytoscape.js and is reused by Graph, Lineage, and Governance (impact tree) pages.

### Props Interface

```typescript
import type cytoscape from 'cytoscape';

interface GraphCanvasProps {
  elements: cytoscape.ElementDefinition[];
  layout?: 'cose-bilkent' | 'dagre' | 'concentric' | 'breadthfirst' | 'cola';
  onNodeClick?: (nodeId: string) => void;
  onEdgeClick?: (edgeId: string, data: Record<string, unknown>) => void;
  onNodeRightClick?: (nodeId: string, position: { x: number; y: number }) => void;
  selectedNodeId?: string;
  filterConfig?: {
    entityTypes?: string[];
    relationshipTypes?: string[];
    minConfidence?: number;
  };
  className?: string;
}
```

### Implementation Notes

- Use `useRef` for Cytoscape instance, `useEffect` for initialization/teardown
- On mount: create `cytoscape({ container: ref.current, elements, style, layout })`
- On `elements` change: `cy.json({ elements })` then re-layout
- On `filterConfig` change: filter client-side — hide nodes/edges not matching, no API call
- On `selectedNodeId` change: add `.selected` class to that node (3px blue border, 1.1x scale)
- Cleanup: `cy.destroy()` in useEffect cleanup

### Node Styling Rules

```
color: LAYER_COLORS[entityTypeToLayer(entity_type)] from lib/colors.ts
label: entity name truncated to 20 chars, positioned below node
size: 30 + (relationship_count / max_relationship_count) * 30   (range: 30-60px)
selected: 3px blue border (#3B82F6), scale 1.1x
hover: tooltip with full name + entity type
```

### Edge Styling Rules

```
width: confidence * 3 + 1          (range: 1-4px)
opacity: confidence * 0.7 + 0.3    (range: 0.3-1.0)
color: confidenceColor(confidence)  from lib/colors.ts
arrow: triangle target arrowhead
label: relationship_type, visible on hover only
```

### Layout Configs

- **cose-bilkent** (default for Graph): Force-directed, `nodeRepulsion: 8000`, `idealEdgeLength: 100`
- **dagre** (default for Lineage): Hierarchical left-to-right, `rankDir: 'LR'`, `rankSep: 150`
- **concentric**: Circular by centrality, `minNodeSpacing: 50`
- **breadthfirst**: Tree layout, `directed: true`

## 22.2.4 — Graph Explorer Page

**File**: `ui/src/pages/Graph.tsx`

### Layout

```
+--------------------------------------------------+
| Graph Controls (layout dropdown, zoom, fit)       |
+--------------------------------------------------+
|                                                   |
|        GraphCanvas (full remaining viewport)      |
|                                                   |
|  +------------------+                             |
|  | Filter Overlay    |  (floating, top-left)      |
|  | Entity types [x]  |                            |
|  | Rel types [x]     |                            |
|  | Confidence ---    |                            |
|  +------------------+                             |
+--------------------------------------------------+
```

### Data Flow

1. On mount: `getCytoscapeExport({ max_nodes: 200 })` -> convert to Cytoscape elements -> render
2. Node click: `openEntity(nodeId)` -> opens EntityDetailPanel
3. Node right-click: show context menu at cursor position with "Expand Neighborhood"
4. "Expand Neighborhood": `getEntityRelationships(nodeId, { direction: 'both' })` -> add new nodes/edges to existing graph (incremental, not replace)
5. Filter changes: update `filterConfig` prop -> GraphCanvas hides/shows elements client-side

### Components to Create

- `ui/src/components/graph/GraphControls.tsx` — Layout dropdown (4 options), zoom in/out buttons, "Fit" button
- `ui/src/components/graph/GraphFilterOverlay.tsx` — Floating panel with entity type checkboxes, relationship type checkboxes, confidence range slider (0.0-1.0)
- `ui/src/components/graph/EdgeDetail.tsx` — Small popover on edge click showing: relationship type, confidence, source-to-target names

## 22.2.5 — Lineage Page

**File**: `ui/src/pages/Lineage.tsx`

### Layout

```
+--------------------------------------------------+
| EntityPicker [____v]  Direction: * Up  o Down     |
| Depth: -------- 5   Confidence: ------ 0.5       |
+--------------------------------------------------+
|                                                   |
|  GraphCanvas (dagre layout, L-to-R flow)          |
|  Root node at left, depth increases rightward     |
|                                                   |
+--------------------------------------------------+
```

### Data Flow

1. User types in EntityPicker -> debounced `fastSearch(q, { limit: 10 })` -> dropdown results
2. User selects entity + direction -> `getUpstreamLineage(id, { max_depth, min_confidence })` or `getDownstreamLineage(...)`
3. Convert `LineageResponse` to Cytoscape elements:
   - Each `node` in `response.nodes` -> `{ data: { id: entity.canonical_id, label: entity.name, entity_type: entity.entity_type, depth: node.depth } }`
   - Each `rel` in `response.relationships` -> `{ data: { source: rel.source_id, target: rel.target_id, ... } }`
4. Root node: larger size (50px), bold border
5. Confidence slider: client-side filter
6. Table view toggle: switch from GraphCanvas to LineageTable

### Components to Create

- `ui/src/components/shared/EntityPicker.tsx` — Reusable search type-ahead using `fastSearch`. Debounce 200ms. Props: `onSelect: (id: string, name: string) => void; placeholder?: string`
- `ui/src/components/lineage/LineageControls.tsx` — Direction radio buttons, depth slider (1-10), confidence slider (0.0-1.0), table view toggle button
- `ui/src/components/lineage/LineageTable.tsx` — DataTable showing: Name (monospace, clickable), Type (LayerBadge), Depth, Path (rel types joined by arrow), Confidence (ConfidenceIndicator)

## 22.2.6 — Glossary Page

**File**: `ui/src/pages/Glossary.tsx`

### Layout

```
+--------------+-----------------------------------+
| Tree Nav     | Term Detail                       |
| (280px)      |                                   |
|              | Term Name                         |
| Search [__]  | ----------------------------------+
|              | Definition: ...                   |
| > Glossary A | SQL Expression: SELECT ...        |
|   > Cat 1   |                                   |
|     Term 1  | Synonyms: [badge] [badge]         |
|     Term 2  | Related: [link] [link]            |
|   > Cat 2   |                                   |
| > Glossary B | Linked Assets:                    |
|              |   dim_customers (dbt_model)       |
+--------------+-----------------------------------+
```

### Data Flow

1. On mount: `getGlossaries()` -> populate tree root level
2. Click glossary: `getGlossaryTerms(glossaryId)` -> expand tree with terms
3. Click term: `getTermDetail(termId)` -> show in right panel
4. Load related: `getTermSynonyms(termId)` + `getTermRelated(termId)` in parallel
5. Click linked asset -> `openEntity(assetId)` -> EntityDetailPanel
6. Search: `searchGlossary(q)` -> filter tree to matching terms

### Components to Create

- `ui/src/components/glossary/GlossaryTreeNav.tsx` — Collapsible tree with search. Each item shows name + entity count badge. Props: `onTermSelect: (termId: string) => void`
- `ui/src/components/glossary/TermDetail.tsx` — Right panel: name (h2), definition (paragraph), SQL expression (code block monospace), synonyms (TagBadge list), related terms (clickable), linked assets (clickable to EntityDetailPanel)

## 22.2.7 — Wiring

**`ui/src/App.tsx`** — Add routes:
```tsx
import Graph from './pages/Graph.tsx';
import Lineage from './pages/Lineage.tsx';
import Glossary from './pages/Glossary.tsx';
// Inside <Routes>:
<Route path="/graph" element={<Graph />} />
<Route path="/lineage" element={<Lineage />} />
<Route path="/glossary" element={<Glossary />} />
```

**`ui/src/lib/constants.ts`** — Set `enabled: true` for `/graph`, `/lineage`, `/glossary`.

---

# PHASE 22.3: Paths & Similarity

## 22.3.1 — New TypeScript Types

Append to `ui/src/api/types.ts`:

```typescript
// --- Paths ---
export interface PathNode {
  canonical_id: string;
  entity_type: string;
  name: string;
  source_system: string;
  properties: Record<string, unknown>;
}

export interface PathRelationship {
  source_id: string;
  target_id: string;
  relationship_type: string;
  properties: Record<string, unknown>;
}

export interface PathScores {
  composite: number;
  hop_score: number;
  quality_score: number;
  freshness_score: number;
  usage_score: number;
  test_score: number;
}

export interface PathResult {
  path_id: string;
  nodes: PathNode[];
  relationships: PathRelationship[];
  hop_count: number;
  scores?: PathScores;
}

export interface FindPathsResponse {
  source_id: string;
  target_id: string;
  algorithm: string;
  max_hops: number;
  paths: PathResult[];
  total_paths_found: number;
  truncated: boolean;
  took_ms: number;
}

// --- Similarity ---
export interface SimilarEntity {
  entity: Entity;
  similarity_score: number;
  components?: Record<string, number>;  // generic dict, not fixed keys
  matching_columns?: string[];
}

export interface SimilarEntitiesResponse {
  source_entity_id: string;
  similar_entities: SimilarEntity[];
  total_found: number;
  algorithm: string;
  min_score_threshold: number;
  took_ms: number;
}

export interface EntityComparisonResponse {
  entity_a: Entity;
  entity_b: Entity;
  similarity_score: number;
  components: Record<string, number>;
  column_comparison?: {
    common_columns: string[];
    only_in_a: string[];
    only_in_b: string[];
    type_mismatches: { column: string; type_a: string; type_b: string }[];
  };
  recommendation: string;
}

export interface DuplicatePair {
  entity_a: Entity;
  entity_b: Entity;
  similarity_score: number;
  components: Record<string, number>;
  reason: string;
}

export interface DuplicatesResponse {
  duplicate_pairs: DuplicatePair[];
  total_pairs: number;
  threshold: number;
  scanned_entities: number;
  took_ms: number;
}
```

### New Types: Join Path Recommendations (from pathfinder/models.py)

```typescript
export interface JoinStep {
  from_table: string;
  to_table: string;
  via_path: string[];
  nodes: PathNode[];          // Full path nodes with entity_type for visual traversal
  relationships: PathRelationship[];  // Relationship types between each hop
  join_type: string;
  score: number;
}

export interface PathRecommendation {
  recommendation_id: string;
  join_sequence: JoinStep[];
  total_hops: number;
  composite_score: number;
  notes: string[];
}

export interface RecommendPathsResponse {
  tables: string[];
  optimization_goal: string;
  recommendations: PathRecommendation[];
  warnings: string[];
  took_ms: number;
}
```

## 22.3.2 — New API Modules

### `ui/src/api/paths.ts`

```typescript
import client from './client.ts';
import type { FindPathsResponse, RecommendPathsResponse } from './types.ts';

export async function findPaths(params: {
  from: string; to: string; algorithm?: string; max_hops?: number; max_paths?: number;
  entity_types?: string[]; relationship_types?: string[];
}): Promise<FindPathsResponse> {
  const { data } = await client.get('/paths', {
    params: { algorithm: 'shortest', max_hops: 5, max_paths: 10, ...params },
  });
  return data;
}

export async function pathExists(from: string, to: string, maxHops = 10): Promise<{ path_exists: boolean; took_ms: number }> {
  const { data } = await client.get('/paths/exists', { params: { from, to, max_hops: maxHops } });
  return data;
}

export async function recommendPaths(params: {
  tables: string[];
  optimization_goal?: 'shortest' | 'quality' | 'performance';
  max_hops_per_pair?: number;
  max_recommendations?: number;
}): Promise<RecommendPathsResponse> {
  const { data } = await client.post('/paths/recommend', {
    tables: params.tables,
    optimization_goal: params.optimization_goal ?? 'shortest',
    max_hops_per_pair: params.max_hops_per_pair ?? 5,
    max_recommendations: params.max_recommendations ?? 5,
  });
  return data;
}
```

### `ui/src/lib/pathFilters.ts` (NEW)

Static mappings synced with `entityTypeToLayer()` in `colors.ts` and `RelationshipType` in `core/models.py`:

```typescript
export const LAYER_ENTITY_TYPES: Record<string, string[]> = {
  // Only joinable entities — containers (dataset, schema) and catalog metadata
  // (catalog_entry, aspect) excluded to prevent spurious paths via shared containment.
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

export function layersToEntityTypes(enabledLayers: Set<string>): string[] | undefined;
export function groupsToRelationshipTypes(enabledGroups: Set<string>): string[] | undefined;
```

### `ui/src/api/similarity.ts`

```typescript
import client from './client.ts';
import type { SimilarEntitiesResponse, EntityComparisonResponse, DuplicatesResponse } from './types.ts';

export async function findSimilar(entityId: string, params: {
  limit?: number; min_score?: number; algorithm?: string;
} = {}): Promise<SimilarEntitiesResponse> {
  const { data } = await client.get(`/similarity/entities/${encodeURIComponent(entityId)}/similar`, {
    params: { limit: 10, min_score: 0.5, algorithm: 'composite', ...params },
  });
  return data;
}

export async function compareEntities(entityA: string, entityB: string): Promise<EntityComparisonResponse> {
  const { data } = await client.post('/similarity/compare', {
    entity_a: entityA, entity_b: entityB, include_details: true,
  });
  return data;
}

export async function findDuplicates(params: {
  threshold?: number; entity_type?: string; limit?: number; offset?: number;
} = {}): Promise<DuplicatesResponse> {
  const { data } = await client.get('/similarity/duplicates', {
    params: { threshold: 0.8, limit: 25, offset: 0, ...params },
  });
  return data;
}
```

## 22.3.3 — Paths Page (Tabbed: Path Finder | Join Paths | Similarity | Duplicates)

**File**: `ui/src/pages/Paths.tsx`

### Path Finder Tab
- Two EntityPickers (From / To) + algorithm radio (Shortest/All/Optimal) + max hops slider
- Collapsible PathFilters panel with layer chips and relationship type checkboxes
- Filter state: `enabledLayers: Set<string>`, `enabledRelGroups: Set<string>` (all enabled by default)
- `handleFindPaths` calls `layersToEntityTypes()` / `groupsToRelationshipTypes()` to compute filter params
- Results: PathVisualizer (horizontal flow) + PathScoreBreakdown (5 bars)

### Join Paths Tab
- Multi-table EntityPicker (add 2-10 tables as removable chips)
- Optimization goal radio (shortest/quality/performance) + max hops per pair slider
- Calls `POST /paths/recommend` via `recommendPaths()` API function
- Results: JoinPathResults component showing recommendation cards

### Similarity Tab
- One EntityPicker -> results list with score bars and component breakdown
- Click pair to compare side-by-side

### Duplicates Tab
- Threshold slider (0.5-1.0) + type/source filters -> duplicate pairs table

### Components to Create

- `ui/src/components/paths/PathVisualizer.tsx` — Linear horizontal flow: entity->relationship->entity chain. Nodes clickable. Props: `path: PathResult; onNodeClick: (id: string) => void`
- `ui/src/components/paths/PathScoreBreakdown.tsx` — 5 horizontal bars (Hop Count 30%, Quality 25%, Freshness 20%, Usage 15%, Tests 10%). Props: `scores: PathScores`
- `ui/src/components/paths/PathFilters.tsx` — Collapsible filter panel. Props: `enabledLayers, onToggleLayer, enabledRelGroups, onToggleRelGroup, collapsed, onToggleCollapse`. Layer chips with colored dots from `LAYER_COLORS`; relationship checkboxes with count badges.
- `ui/src/components/paths/JoinPathResults.tsx` — Recommendation cards with full path visualization per join step (nodes with LayerBadge + relationship type labels, matching PathVisualizer pattern). Renders each `JoinStep.nodes[]` and `JoinStep.relationships[]` as a horizontal flow. Props: `response: RecommendPathsResponse; onNodeClick: (id: string) => void`
- `ui/src/components/paths/SimilarityResults.tsx` — List with score bars + component breakdown. Props: `results: SimilarEntity[]; onSelect: (id: string) => void`
- `ui/src/components/paths/EntityComparison.tsx` — Side-by-side columns: common (green), unique-left (blue), unique-right (orange). Props: `comparison: EntityComparisonResponse`
- `ui/src/components/paths/DuplicatesList.tsx` — DataTable with entity pairs, scores, recommendation badges. Props: `pairs: DuplicatePair[]; onEntityClick: (id: string) => void`

## 22.3.4 — Wiring

Add route `/paths`, enable in constants.

---

# PHASE 22.4: Governance + Patterns + Health

## 22.4.1 — New TypeScript Types

Append to `ui/src/api/types.ts`:

```typescript
// --- Tags ---
export interface Tag {
  id: string;
  infotype: string;
  category: string;
  confidence: number;
  source: string;
  is_propagated: boolean;
  detected_at?: string;
}

export interface EntityTags {
  entity_id: string;
  tags: Tag[];
  total_tags: number;
  took_ms: number;
}

export interface TagSearchResult {
  entity_id: string;
  entity_type?: string;
  name?: string;
  tags: Tag[];
}

export interface TagSearchResponse {
  category: string;
  results: TagSearchResult[];
  total: number;
  took_ms: number;
}

// --- Impact ---
export interface ImpactedEntity {
  entity_id: string;
  entity_type?: string;
  name?: string;
  depth: number;
  path_confidence: number;
  tags: string[];
}

export interface ImpactAnalysisResponse {
  root_entity_id: string;
  affected_entities: ImpactedEntity[];
  total_affected: number;
  max_depth: number;
  took_ms: number;
}

// --- Patterns ---
export interface PatternParameter {
  name: string;
  type: string;
  description: string;
  required: boolean;
  default?: unknown;
}

export interface PatternTemplate {
  id: string;
  name: string;
  description: string;
  category: string;
  parameters: PatternParameter[];
}

export interface PatternMatch {
  entity_id?: string;
  entity_type?: string;
  name?: string;
  properties: Record<string, unknown>;
}

export interface PatternExecutionResponse {
  template_id: string;
  matches: PatternMatch[];
  total: number;
  took_ms: number;
}

// --- Feedback ---
export interface FeedbackStats {
  total_feedback: number;
  by_type: Record<string, number>;
  by_signal: Record<string, number>;
  by_source: Record<string, number>;
  unique_users: number;
  unprocessed_count: number;
  relationships_adjusted: number;
  patterns_created: number;
  period_days: number;
}

// --- Layer Health ---
export interface LayerHealth {
  layer: string;
  health_score: number;
  coverage_score: number;
  documentation_score: number;
  freshness_score: number;
  completeness_score: number;
  issues: string[];
  recommendations: string[];
  assessed_at: string;
}

export interface AllLayersHealth {
  layers: Record<string, LayerHealth>;  // dict keyed by layer name, not array
  overall_health_score: number;
  assessed_at: string;
}
```

## 22.4.2 — New API Modules

### `ui/src/api/tags.ts`

```typescript
import client from './client.ts';
import type { EntityTags, TagSearchResponse } from './types.ts';

export async function getEntityTags(entityId: string): Promise<EntityTags> {
  const { data } = await client.get(`/tags/${encodeURIComponent(entityId)}`);
  return data;
}

export async function searchByTag(
  category: string,
  params: { limit?: number; offset?: number } = {}
): Promise<TagSearchResponse> {
  const { data } = await client.get('/tags/search', {
    params: { category, limit: 50, offset: 0, ...params },
  });
  return data;
}
```

### `ui/src/api/impact.ts`

```typescript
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
```

### `ui/src/api/patterns.ts`

```typescript
import client from './client.ts';
import type { PatternTemplate, PatternExecutionResponse } from './types.ts';

export async function getPatternTemplates(): Promise<PatternTemplate[]> {
  const { data } = await client.get('/patterns/templates');
  return data;
}

export async function executePattern(
  templateId: string,
  parameters: Record<string, unknown>,
  limit = 50
): Promise<PatternExecutionResponse> {
  const { data } = await client.post('/patterns/execute', {
    template_id: templateId,
    parameters,
    limit,
  });
  return data;
}
```

### `ui/src/api/feedback.ts`

```typescript
import client from './client.ts';
import type { FeedbackStats } from './types.ts';

export async function getFeedbackStats(days = 30): Promise<FeedbackStats> {
  const { data } = await client.get('/feedback/stats', { params: { days } });
  return data;
}
```

### Add to `ui/src/api/layers.ts`

```typescript
import type { AllLayersHealth } from './types.ts';

export async function getLayersHealth(): Promise<AllLayersHealth> {
  const { data } = await client.get('/layers/health');
  return data;
}
```

## 22.4.3 — Governance Page (Tabbed: Tags | Impact Analysis)

**File**: `ui/src/pages/Governance.tsx`

### Tags Tab
- Left panel: tag category list with entity counts
- Right panel: entities with that tag, showing detected vs propagated, confidence

### Impact Analysis Tab
- EntityPicker + depth slider -> `analyzeImpact()` -> GraphCanvas (dagre) + AffectedEntitiesList table
- PII-tagged nodes get red border in GraphCanvas
- Confidence fades by depth

### Components to Create

- `ui/src/components/governance/TagCategoryBrowser.tsx` — Left/right panel: category list (left), entity results (right). Shows tag counts per category, entity names, detected/propagated badges, confidence indicators.
- `ui/src/components/governance/TagEntityDetail.tsx` — Detailed view of an entity's tags: infotype, category, confidence, source, is_propagated, detected_at. Clickable entity name opens EntityDetailPanel.
- `ui/src/components/governance/AffectedEntitiesList.tsx` — DataTable: Name (clickable), Type (LayerBadge), Depth, Confidence (ConfidenceIndicator), Tags (TagBadge list).

## 22.4.4 — Patterns Page

**File**: `ui/src/pages/Patterns.tsx`

- Template gallery (6 cards in 2x3 grid), category badges (Discovery=emerald, Governance=purple, Quality=amber)
- Click card -> parameter form (dynamic from template.parameters)
- Run -> results table with entity links

### Components to Create

- `ui/src/components/patterns/TemplateGallery.tsx` — 2x3 grid of cards. Each card: name, description, category badge (colored by category). Props: `templates: PatternTemplate[]; onSelect: (id: string) => void`
- `ui/src/components/patterns/ParameterForm.tsx` — Dynamic form: text input for string params, number input for int/float. Required fields marked. Props: `parameters: PatternParameter[]; onSubmit: (values: Record<string, unknown>) => void`
- `ui/src/components/patterns/PatternResults.tsx` — DataTable with entity name (clickable to EntityDetailPanel), entity type, properties. Props: `matches: PatternMatch[]; onEntityClick: (id: string) => void`

## 22.4.5 — Health Page

**File**: `ui/src/pages/Health.tsx`

Load 4 datasets with `Promise.allSettled`:
1. `getGraphHealth()` — quality score + components
2. `getGraphHealthTrends(30)` — 30-day trends
3. `getLayersHealth()` — per-layer health
4. `getFeedbackStats(30)` — feedback stats

### Layout
- QualityGauge (reuse from `components/charts/`) + ComponentBreakdown (5 weighted bars)
- TrendChart (Recharts LineChart, 5 toggleable series)
- LayerHealthMatrix (DataTable: layer, entities, rels, score, status dot)
- FeedbackStats (metric cards)

### Components to Create

- `ui/src/components/health/ComponentBreakdown.tsx` — 5 labeled horizontal bars with weights. Shows component name, score, and weight percentage. Props: `scores: Record<string, number>`
- `ui/src/components/health/TrendChart.tsx` — Recharts LineChart with 5 toggleable series (quality, density, confidence, cross-layer, freshness). Toggle buttons above chart. Props: `trends: GraphHealthTrend[]`
- `ui/src/components/health/LayerHealthMatrix.tsx` — Grid/table with status dots. Green >70, yellow >40, red <40. Columns: layer name, health score, coverage, documentation, freshness, completeness, status indicator. Iterate via `Object.entries(layers)` since backend returns `Record<string, LayerHealth>`. Props: `layers: Record<string, LayerHealth>`
- `ui/src/components/health/FeedbackStats.tsx` — Metric cards: total feedback, unique users, relationships adjusted, patterns created. Props: `stats: FeedbackStats`

## 22.4.6 — Wiring

Add routes `/governance`, `/patterns`, `/health`. Enable in constants.

---

# Cross-Cutting Conventions

## Styling Rules
- CSS variables only: `bg-[var(--bg-surface)]`, `text-[var(--text-primary)]`
- Card pattern: `rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4`
- Page container: `p-6 max-w-7xl mx-auto space-y-6`
- Loading: `animate-pulse` with `bg-[var(--bg-card)]`
- Errors: `border-red-500/30 bg-red-500/5 text-red-400`

## EntityDetailPanel Integration
Every clickable entity name: `openEntity(entity.canonical_id)` via `useEntityDetail()` hook.

## Shared EntityPicker Component
Build in Phase 22.2 as `ui/src/components/shared/EntityPicker.tsx`. Reused in Lineage, Paths, Governance.

## Color System (from `ui/src/lib/colors.ts`)
- Layer: Physical=#3B82F6, Logical=#10B981, Semantic=#F59E0B, Business=#8B5CF6
- Confidence: 0.0=#EF4444 (red), 0.5=#EAB308 (yellow), 1.0=#22C55E (green) — use `confidenceColor()` function
- Tags: PII=#EF4444, FINANCIAL=#F59E0B, COMPLIANCE=#8B5CF6 — use `TAG_COLORS` map

---

# File Inventory

## Phase 22.2 (15 new files)
- `ui/src/api/lineage.ts`, `export.ts`, `glossary.ts`
- `ui/src/components/graph/GraphCanvas.tsx`, `GraphControls.tsx`, `GraphFilterOverlay.tsx`, `EdgeDetail.tsx`
- `ui/src/components/shared/EntityPicker.tsx`
- `ui/src/components/lineage/LineageControls.tsx`, `LineageTable.tsx`
- `ui/src/components/glossary/GlossaryTreeNav.tsx`, `TermDetail.tsx`
- `ui/src/pages/Graph.tsx`, `Lineage.tsx`, `Glossary.tsx`

## Phase 22.3 (10 new files)
- `ui/src/api/paths.ts`, `similarity.ts`
- `ui/src/lib/pathFilters.ts`
- `ui/src/components/paths/PathVisualizer.tsx`, `PathScoreBreakdown.tsx`, `PathFilters.tsx`, `JoinPathResults.tsx`, `SimilarityResults.tsx`, `EntityComparison.tsx`, `DuplicatesList.tsx`
- `ui/src/pages/Paths.tsx`
- `ui/e2e/paths.spec.ts`

## Phase 22.4 (15 new files)
- `ui/src/api/tags.ts`, `impact.ts`, `patterns.ts`, `feedback.ts`
- `ui/src/components/governance/TagCategoryBrowser.tsx`, `TagEntityDetail.tsx`, `AffectedEntitiesList.tsx`
- `ui/src/components/patterns/TemplateGallery.tsx`, `ParameterForm.tsx`, `PatternResults.tsx`
- `ui/src/components/health/ComponentBreakdown.tsx`, `TrendChart.tsx`, `LayerHealthMatrix.tsx`, `FeedbackStats.tsx`
- `ui/src/pages/Governance.tsx`, `Patterns.tsx`, `Health.tsx`

## Modified files (all phases)
- `ui/src/api/types.ts` — all new interfaces
- `ui/src/api/fast.ts` — fix return type to `Promise<FastSearchResponse>`
- `ui/src/api/layers.ts` — add `getLayersHealth()`
- `ui/src/App.tsx` — add 7 routes
- `ui/src/lib/constants.ts` — enable 7 nav items
- `ui/package.json` — add cytoscape deps (cytoscape, cytoscape-cose-bilkent, cytoscape-dagre, cytoscape-cola)

**Total: ~37 new files + 6 modified files**

---

# Verification

After each phase:
```bash
cd ui
npx tsc --noEmit            # TypeScript check
npx vite build              # Production build
npm run dev                 # Dev server at port 5173, proxies to API on 8000
```

Before testing against live API:
```bash
./scripts/start_neo4j.sh
./scripts/start_api.sh --bg
curl -s http://localhost:8000/api/v1/health/ | python3 -m json.tool
```

End-to-end checklist:
- [ ] All 9 nav items enabled and clickable
- [ ] Overview loads metrics
- [ ] Explore searches entities
- [ ] Graph renders Cytoscape canvas with nodes/edges
- [ ] Lineage shows upstream/downstream flow
- [ ] Glossary tree loads terms
- [ ] Paths finds paths between entities
- [ ] Governance shows tags and impact
- [ ] Patterns lists templates and runs them
- [ ] Health shows quality gauge and trends
- [ ] EntityDetailPanel works from every page
- [ ] Dark/light mode works on all pages
- [ ] Keyboard shortcuts (Cmd+1-9) navigate all pages
