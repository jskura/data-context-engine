# Phase 22: Graph Explorer UI — Implementation Prompt

> **Use this prompt** when running an agent to implement Phase 22.
> Copy the relevant sub-phase section and paste it as the agent prompt.
> Each sub-phase is self-contained with all context needed.

---

## Prerequisites (run once before any sub-phase)

Before starting implementation, ensure:
1. Neo4j is running: `./scripts/start_neo4j.sh`
2. Graph API is running: `cd /home/admin_jskuratowicz_altostrat_com/data-context-engine && python -m knowledge_extraction.api.main` (port 8000)
3. Verify API: `curl http://localhost:8000/api/v1/statistics/`

CORS fix needed — add `http://localhost:5173` to allowed origins in `knowledge_extraction/api/config.py` line 57:
```python
cors_origins: List[str] = Field(
    default=["http://localhost:3000", "http://localhost:8080", "http://localhost:5173"],
```

---

## SUB-PHASE 22.1: Core Shell, Shared Components, Overview & Explore

### Context

You are building a new React application for the Graph Context Engine — a knowledge graph platform with 80+ API endpoints. The backend is a FastAPI app running on port 8000 with 18 REST routers. The UI lives in a new `ui/` directory at the project root.

Read these files for full design context:
- `docs/tdd/PHASE_22_GRAPH_EXPLORER_UI_TDD.md` — Full technical design
- `docs/design/GRAPH_EXPLORER_UI_PRD.md` — Product requirements and design system
- `docs/tdd/PHASE_22_GRAPH_EXPLORER_UI_CRITICAL_ANALYSIS.md` — Risks and mitigations
- `knowledge_extraction/api/models/responses.py` — Pydantic response models (source of truth for TypeScript types)
- `knowledge_extraction/api/routers/graph_health.py` — GraphHealthResponse model (defined inline, not in responses.py)

### Task

Implement Phase 22.1 — the application shell, design system, shared components, and two initial pages. Follow this exact sequence:

#### Step 1: Scaffold (create `ui/` directory with all config files)

Create the React + Vite + TypeScript + Tailwind project in `ui/`:

```bash
cd /home/admin_jskuratowicz_altostrat_com/data-context-engine
mkdir -p ui
cd ui
npm create vite@latest . -- --template react-ts
npm install
npm install -D tailwindcss @tailwindcss/vite
npm install react-router-dom axios recharts cmdk lucide-react
npm install -D @types/react-router-dom
```

**vite.config.ts** — Must include Tailwind plugin and API proxy:
```typescript
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      }
    }
  }
})
```

**src/styles/globals.css** — Tailwind v4 import + dark mode CSS variables:
```css
@import "tailwindcss";

@custom-variant dark (&:where(.dark, .dark *));

:root {
  --bg-primary: #F8FAFC;
  --bg-surface: #FFFFFF;
  --bg-card: #F1F5F9;
  --border: #E2E8F0;
  --text-primary: #0F172A;
  --text-secondary: #475569;
  --text-muted: #94A3B8;
}

.dark {
  --bg-primary: #0F172A;
  --bg-surface: #1E293B;
  --bg-card: #334155;
  --border: #475569;
  --text-primary: #F1F5F9;
  --text-secondary: #94A3B8;
  --text-muted: #64748B;
}

body {
  background-color: var(--bg-primary);
  color: var(--text-primary);
  font-family: 'Inter', system-ui, -apple-system, sans-serif;
}
```

#### Step 2: API Client + TypeScript Types

Create `src/api/client.ts` — Axios instance with role interceptor:
```typescript
import axios from 'axios';

const client = axios.create({
  baseURL: '/api/v1',
  timeout: 10000,
});

client.interceptors.request.use((config) => {
  const role = localStorage.getItem('user_role');
  if (role && config.params) {
    config.params.user_role = role;
  } else if (role) {
    config.params = { user_role: role };
  }
  return config;
});

client.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response) {
      return Promise.reject(new Error(error.response.data?.error || error.message));
    }
    return Promise.reject(new Error('Graph API unavailable at localhost:8000'));
  }
);

export default client;
```

Create `src/api/types.ts` — TypeScript interfaces derived from these exact Pydantic models in `knowledge_extraction/api/models/responses.py`:

```typescript
// From EntityResponse in responses.py
export interface Entity {
  canonical_id: string;
  entity_type: string;
  name: string;
  source_system: string;
  extracted_at: string;
  properties: Record<string, any>;
}

// From RelationshipResponse in responses.py
export interface Relationship {
  source_id: string;
  target_id: string;
  relationship_type: string;
  confidence: number; // 0.0-1.0
  last_verified?: string;
  properties: Record<string, any>;
}

// From EntityWithRelationshipsResponse
export interface EntityWithRelationships {
  entity: Entity;
  relationships: Relationship[];
  total_relationships: number;
}

// From PaginatedEntitiesResponse
export interface PaginatedEntities {
  entities: Entity[];
  total: number;
  offset: number;
  limit: number;
  has_more: boolean;
}

// From SearchResultItem + SearchResponse
export interface SearchResult {
  entity: Entity;
  score: number;
  matched_fields: string[];
}

export interface SearchResults {
  query: string;
  results: SearchResult[];
  total: number;
  took_ms: number;
}

// From GraphStatistics
export interface GraphStats {
  total_entities: number;
  total_relationships: number;
  entity_counts: Record<string, number>;
  relationship_counts: Record<string, number>;
  source_system_counts: Record<string, number>;
  last_extraction?: string;
  avg_edges_per_node?: number;
  cross_system_links?: number;
  isolated_nodes?: number;
  relationship_confidence?: Record<string, number>;
  usage_edges?: number;
  avg_usage_frequency?: number;
  density_target_progress?: number;
}

// From GraphHealthResponse in routers/graph_health.py (NOT in responses.py)
export interface GraphHealth {
  quality_score: number; // 0-100
  total_entities: number;
  total_relationships: number;
  edge_density: number;
  orphan_count: number;
  confidence_avg: number;
  low_confidence_count: number;
  cross_layer_percentage: number;
  tag_coverage_percentage: number;
  freshness_percentage: number;
  component_scores: Record<string, number>;
  relationship_type_distribution: Record<string, number>;
  timestamp: string;
}

// From GraphHealthTrendPoint + GraphHealthTrendsResponse
export interface GraphHealthTrend {
  date: string;
  quality_score: number;
  edge_density: number;
  confidence_avg: number;
  cross_layer_percentage: number;
  tag_coverage_percentage: number;
  freshness_percentage: number;
  total_entities: number;
  total_relationships: number;
}

export interface GraphHealthTrends {
  trends: GraphHealthTrend[];
  period_days: number;
  latest_score: number;
  score_change: number;
}

// Layer overview (from routers/layers.py)
export interface LayerSummary {
  layer: string;
  entity_count: number;
  entity_types: Record<string, number>;
}

export interface LayerOverview {
  layers: LayerSummary[];
  total_entities: number;
}

// Role types (from knowledge_extraction/personalization/)
export type UserRole = 'sales' | 'marketing' | 'finance' | 'engineering' | 'data' | 'executive';
```

Create API modules — one per router consumed in 22.1:

**`src/api/entities.ts`**:
```typescript
import client from './client';
import { Entity, EntityWithRelationships, PaginatedEntities } from './types';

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
```

**`src/api/search.ts`**:
```typescript
import client from './client';
import { SearchResults } from './types';

export async function search(params: {
  q: string;
  entity_types?: string[];
  fuzzy?: boolean;
  limit?: number;
  offset?: number;
}): Promise<SearchResults> {
  const { data } = await client.get('/search/', { params: { limit: 25, ...params } });
  return data;
}
```

**`src/api/health.ts`**:
```typescript
import client from './client';
import { GraphHealth, GraphHealthTrends } from './types';

export async function getGraphHealth(): Promise<GraphHealth> {
  const { data } = await client.get('/graph/health/');
  return data;
}

export async function getGraphHealthTrends(days: number = 30): Promise<GraphHealthTrends> {
  const { data } = await client.get('/graph/health/trends', { params: { days } });
  return data;
}
```

**`src/api/statistics.ts`**:
```typescript
import client from './client';
import { GraphStats } from './types';

export async function getStatistics(): Promise<GraphStats> {
  const { data } = await client.get('/statistics/');
  return data;
}
```

**`src/api/layers.ts`**:
```typescript
import client from './client';
import { LayerOverview } from './types';

export async function getLayerOverview(): Promise<LayerOverview> {
  const { data } = await client.get('/layers/overview');
  return data;
}

export async function getLayerEntityTypes(): Promise<Record<string, string[]>> {
  const { data } = await client.get('/layers/entity-types');
  return data;
}
```

**`src/api/fast.ts`**:
```typescript
import client from './client';

export async function fastSearch(q: string, params?: {
  user_role?: string;
  entity_types?: string[];
  limit?: number;
}): Promise<any> {
  const { data } = await client.get('/fast/search', { params: { q, limit: 10, ...params } });
  return data;
}
```

#### Step 3: Color System + Constants

Create `src/lib/colors.ts`:
```typescript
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
    dbt_model: 'logical', dbt_source: 'logical', dbt_test: 'logical', dataform_table: 'logical',
    glossary_term: 'semantic', glossary_category: 'semantic', glossary: 'semantic',
    metric: 'business', dimension: 'business', measure: 'business',
  };
  return map[entityType?.toLowerCase()] || 'metadata';
}
```

Create `src/lib/constants.ts`:
```typescript
import type { UserRole } from '../api/types';

export const ROLES: { value: UserRole; label: string }[] = [
  { value: 'data', label: 'Data' },
  { value: 'engineering', label: 'Engineering' },
  { value: 'finance', label: 'Finance' },
  { value: 'marketing', label: 'Marketing' },
  { value: 'sales', label: 'Sales' },
  { value: 'executive', label: 'Executive' },
];

export const NAV_ITEMS = [
  { group: 'Explore', items: [
    { path: '/',         label: 'Overview',   icon: 'LayoutDashboard', shortcut: '1', enabled: true },
    { path: '/explore',  label: 'Explore',    icon: 'Search',          shortcut: '2', enabled: true },
    { path: '/graph',    label: 'Graph',      icon: 'Network',         shortcut: '3', enabled: false },
    { path: '/lineage',  label: 'Lineage',    icon: 'GitBranch',       shortcut: '4', enabled: false },
    { path: '/glossary', label: 'Glossary',   icon: 'BookOpen',        shortcut: '5', enabled: false },
  ]},
  { group: 'Intelligence', items: [
    { path: '/paths',      label: 'Paths',      icon: 'Route',       shortcut: '6', enabled: false },
    { path: '/governance', label: 'Governance', icon: 'Shield',       shortcut: '7', enabled: false },
    { path: '/patterns',   label: 'Patterns',   icon: 'Layers',      shortcut: '8', enabled: false },
    { path: '/health',     label: 'Health',     icon: 'HeartPulse',   shortcut: '9', enabled: false },
  ]},
  { group: 'Context', items: [
    { path: '/context', label: 'Context', icon: 'Brain', shortcut: '0', enabled: false },
  ]},
] as const;
```

#### Step 4: Hooks + Contexts

Create `src/context/RoleContext.tsx` — Stores selected role in localStorage, provides to all children.

Create `src/hooks/useRole.ts` — `useRole()` returns `{ role, setRole }` from context.

Create `src/context/EntityDetailContext.tsx` — Manages which entity is shown in the slide-over panel. Provides `{ entityId, isOpen, open(id), close() }`.

Create `src/hooks/useEntityDetail.ts` — `useEntityDetail()` returns the context value.

Create `src/hooks/useApi.ts` — Generic data fetching hook:
```typescript
function useApi<T>(fetcher: () => Promise<T>, deps?: any[]): {
  data: T | null;
  loading: boolean;
  error: string | null;
  refetch: () => void;
}
```
Calls fetcher on mount and when deps change. Uses AbortController for cleanup.

#### Step 5: Shell Components

**`src/components/shell/WorkspaceRail.tsx`**:
- 48px wide (icons only) by default
- Expands to 240px on hover (with 200ms delay to avoid flicker)
- Uses icons from `lucide-react`
- Groups separated by a thin divider line
- Active page: left accent bar (2px, blue-500) + highlighted bg
- Disabled items: muted icon color, no click handler, `title="Coming in Phase 22.X"`
- RoleSelector pinned to bottom
- Register keyboard shortcuts: Cmd+1 through Cmd+0 → navigate to corresponding page

**`src/components/shell/CommandPalette.tsx`**:
- Use `cmdk` library for the interaction model
- Triggered by Cmd+K / Ctrl+K (register globally)
- Input modes: default = entity search via `GET /api/v1/fast/search?q=...`, `>` prefix = page navigation, `@` prefix = role switch
- 200ms debounce on search input, cancel previous request
- Results grouped: Entities (clickable → EntityDetailPanel), Pages, Actions
- Keyboard: arrows navigate, Enter selects, Esc closes
- Max-width 640px, centered modal with backdrop

**`src/components/shell/RoleSelector.tsx`**:
- Dropdown showing current role with icon
- Options from `ROLES` constant
- On change: `setRole(newRole)` → saves to localStorage
- Shows role label when rail is expanded, just icon when collapsed

**`src/components/shell/Layout.tsx`**:
- Flex layout: WorkspaceRail (left) + main content (center, flex-1) + EntityDetailPanel (right, conditional)
- CommandPalette rendered as modal overlay
- React Router `<Outlet />` for page content

#### Step 6: Shared Components

**`src/components/shared/EntityDetailPanel.tsx`**:
- Right slide-over panel, 400px wide, with semi-transparent backdrop
- Opens when `useEntityDetail().isOpen` is true
- Fetches: `getEntity(entityId)` + `getEntityRelationships(entityId)`
- Sections: Header (name, LayerBadge, source badge), Properties (key-value), Relationships (grouped by type, each with ConfidenceIndicator), Actions ("View Lineage", "View Impact" etc — disabled if page not built)
- Close on Esc or backdrop click
- Animate slide-in from right (CSS transition)

**`src/components/shared/ConfidenceIndicator.tsx`**:
- Props: `value: number` (0.0-1.0), `size?: 'sm' | 'md'`
- Horizontal bar filled to `value * 100%` using `confidenceColor(value)`
- Shows numeric value next to bar (e.g., "0.85")

**`src/components/shared/TagBadge.tsx`**:
- Props: `tag: string`, `variant?: 'solid' | 'outline'`
- Colored pill using TAG_COLORS lookup
- Falls back to slate for unknown tags

**`src/components/shared/LayerBadge.tsx`**:
- Props: `entityType: string`
- Maps entity type → layer via `entityTypeToLayer()`, then colors via LAYER_COLORS
- Shows layer name as text

**`src/components/shared/SearchBar.tsx`**:
- Props: `onSearch: (query: string) => void`, `placeholder?: string`, `debounceMs?: number`
- Input with search icon, optional fuzzy toggle checkbox
- Debounces onSearch callback (default 300ms)
- Clears on Esc

**`src/components/shared/DataTable.tsx`**:
- Props: `columns: Column[]`, `data: any[]`, `onRowClick?: (row) => void`, `pagination?: { total, offset, limit, onPageChange }`
- Sortable column headers (click to toggle asc/desc)
- Pagination controls (Prev/Next) when pagination prop provided
- Empty state: "No results found" message

#### Step 7: Chart Components

**`src/components/charts/QualityGauge.tsx`**:
- Props: `value: number` (0-100), `size?: number` (default 120)
- SVG radial gauge: arc from red (0) through yellow (50) to green (100)
- Large number in center
- Color: <40 red, 40-70 yellow, >70 green

**`src/components/charts/StackedBar.tsx`**:
- Props: `data: { label: string; value: number; color: string }[]`
- Horizontal stacked bar with legend below
- Each segment proportional to value/total

**`src/components/charts/Donut.tsx`**:
- Props: `data: { label: string; value: number; color: string }[]`
- SVG donut chart with legend
- Center text: total count

**`src/components/charts/Sparkline.tsx`**:
- Props: `data: number[]`, `color?: string`, `height?: number`
- SVG line chart, no axes, just the trend line with area fill

#### Step 8: Overview Page (`/`)

**`src/pages/Overview.tsx`**:

Fetches 4 API calls in parallel on mount using `Promise.allSettled`:
1. `getGraphHealth()` → hero metrics + quality gauge
2. `getGraphHealthTrends(30)` → sparkline
3. `getStatistics()` → entity/relationship counts, type distributions
4. `getLayerOverview()` → layer breakdown

Layout:
- **Hero strip** (top): 5 metric cards in a row — Total Entities, Total Relationships, Quality Score (QualityGauge small), Edge Density, Orphan Count
- **Two-column section**: Layer Composition (StackedBar, data from layers overview colored by LAYER_COLORS) | Source Breakdown (Donut, data from statistics.source_system_counts colored by SOURCE_COLORS)
- **Full-width**: Health Trend (Sparkline, data from trends.quality_score over 30 days)
- **Quick Actions**: Cards linking to other pages ("Explore Entities", "View Graph Health", "Run Patterns" etc)

Each section loads independently — if one API fails, show error message in that section only.

#### Step 9: Explore Page (`/explore`)

**`src/pages/Explore.tsx`**:

Layout: 240px filter sidebar (left) + search bar + results table (right).

**Filter sidebar**:
- Entity type checkboxes grouped by layer (fetch groups from `getLayerEntityTypes()`)
- Source system checkboxes (from statistics `source_system_counts` keys)
- Clear all filters button

**Search flow**:
1. SearchBar at top (300ms debounce)
2. On search or filter change: `search({ q, entity_types: selectedTypes, fuzzy, limit: 25, offset })`
3. Results in DataTable with columns: Name (monospace, clickable → `openEntityDetail(id)`), Type (LayerBadge), Source, Extracted At (relative time like "2 days ago")
4. Pagination: 25 per page, offset-based

**Empty state**: When no search query, show total entity count and prompt "Search for entities or browse using filters".

#### Step 10: App Entry Point

**`src/App.tsx`**:
```typescript
import { BrowserRouter, Routes, Route } from 'react-router-dom';
import { RoleProvider } from './context/RoleContext';
import { EntityDetailProvider } from './context/EntityDetailContext';
import Layout from './components/shell/Layout';
import Overview from './pages/Overview';
import Explore from './pages/Explore';

export default function App() {
  return (
    <BrowserRouter>
      <RoleProvider>
        <EntityDetailProvider>
          <Routes>
            <Route element={<Layout />}>
              <Route path="/" element={<Overview />} />
              <Route path="/explore" element={<Explore />} />
            </Route>
          </Routes>
        </EntityDetailProvider>
      </RoleProvider>
    </BrowserRouter>
  );
}
```

**`src/main.tsx`**: Mount App, import globals.css. Apply `dark` class to `<html>` by default.

#### Step 11: Dark/Light Mode Toggle

Add a theme toggle button in the WorkspaceRail (above RoleSelector). Toggle `dark` class on `document.documentElement`. Persist to localStorage key `theme`.

#### Step 12: Tests

Set up Vitest + React Testing Library. Create tests for:
1. `colors.ts` — confidenceColor returns correct colors at 0, 0.5, 1.0
2. WorkspaceRail — renders all 10 nav items
3. CommandPalette — opens on Cmd+K
4. EntityDetailPanel — renders entity data when open
5. Overview — renders metric cards (mock API with MSW or vi.mock)
6. Explore — search triggers API call with correct params

Install test deps:
```bash
npm install -D vitest @testing-library/react @testing-library/jest-dom @testing-library/user-event jsdom
```

Add to `vite.config.ts`:
```typescript
test: {
  environment: 'jsdom',
  globals: true,
  setupFiles: './src/test/setup.ts',
}
```

### Verification

After implementation:
1. `cd ui && npm run dev` — should start on http://localhost:5173
2. Overview page loads with live data from all 4 API endpoints
3. Explore page searches and returns entities
4. Cmd+K opens command palette, searches work
5. Click any entity → EntityDetailPanel slides in
6. Role selector changes role, persists on refresh
7. Dark mode default, toggle works
8. `npm run test` — all tests pass

### Files Created (expected ~30 files)

```
ui/
├── index.html
├── package.json
├── vite.config.ts
├── tsconfig.json
├── tailwind.config.ts (if needed for v4)
├── postcss.config.js (if needed for v4)
├── src/
│   ├── main.tsx
│   ├── App.tsx
│   ├── api/
│   │   ├── client.ts
│   │   ├── types.ts
│   │   ├── entities.ts
│   │   ├── search.ts
│   │   ├── health.ts
│   │   ├── statistics.ts
│   │   ├── layers.ts
│   │   └── fast.ts
│   ├── components/
│   │   ├── shell/
│   │   │   ├── WorkspaceRail.tsx
│   │   │   ├── CommandPalette.tsx
│   │   │   ├── RoleSelector.tsx
│   │   │   └── Layout.tsx
│   │   ├── shared/
│   │   │   ├── EntityDetailPanel.tsx
│   │   │   ├── ConfidenceIndicator.tsx
│   │   │   ├── TagBadge.tsx
│   │   │   ├── LayerBadge.tsx
│   │   │   ├── SearchBar.tsx
│   │   │   └── DataTable.tsx
│   │   └── charts/
│   │       ├── QualityGauge.tsx
│   │       ├── StackedBar.tsx
│   │       ├── Donut.tsx
│   │       └── Sparkline.tsx
│   ├── pages/
│   │   ├── Overview.tsx
│   │   └── Explore.tsx
│   ├── hooks/
│   │   ├── useApi.ts
│   │   ├── useRole.ts
│   │   └── useEntityDetail.ts
│   ├── context/
│   │   ├── RoleContext.tsx
│   │   └── EntityDetailContext.tsx
│   ├── lib/
│   │   ├── colors.ts
│   │   └── constants.ts
│   ├── styles/
│   │   └── globals.css
│   └── test/
│       ├── setup.ts
│       └── *.test.tsx
```

---

## SUB-PHASE 22.2: Graph Explorer, Lineage, Glossary

### Context

Phase 22.1 is complete. The `ui/` directory has a working React app with shell, design system, shared components, Overview and Explore pages. Now add 3 visualization pages and the critical GraphCanvas shared component.

Read these files for context:
- `docs/tdd/PHASE_22_GRAPH_EXPLORER_UI_TDD.md` — Section "Sub-Phase 22.2"
- `ui/src/lib/colors.ts` — Color system (already built)
- `ui/src/components/shared/EntityDetailPanel.tsx` — Entity detail (already built)
- `knowledge_extraction/api/routers/export.py` — Cytoscape export endpoint
- `knowledge_extraction/api/routers/lineage.py` — Lineage endpoints
- `knowledge_extraction/api/routers/glossary.py` — Glossary endpoints

### Task

Implement Phase 22.2 — GraphCanvas component, Graph Explorer, Lineage, and Glossary pages.

#### Step 1: Install Cytoscape

```bash
cd ui
npm install cytoscape cytoscape-cose-bilkent cytoscape-dagre
npm install -D @types/cytoscape
```

#### Step 2: API Client Extensions

Create `src/api/export.ts`:
```typescript
import client from './client';

export async function exportCytoscape(params?: {
  entity_ids?: string[];
  max_nodes?: number;
  include_relationships?: boolean;
}): Promise<any> {
  const { data } = await client.get('/export/cytoscape', {
    params: { max_nodes: 200, include_relationships: true, ...params }
  });
  return data;
}
```

Create `src/api/lineage.ts`:
```typescript
import client from './client';

export async function getUpstream(entityId: string, params?: {
  max_depth?: number;
  min_confidence?: number;
  max_nodes?: number;
}) { /* GET /lineage/{entityId}/upstream */ }

export async function getDownstream(entityId: string, params?: {
  max_depth?: number;
  min_confidence?: number;
  max_nodes?: number;
}) { /* GET /lineage/{entityId}/downstream */ }
```

Create `src/api/glossary.ts`:
```typescript
import client from './client';

// GET /glossary/glossaries
// GET /glossary/glossaries/{id}/categories
// GET /glossary/glossaries/{id}/terms
// GET /glossary/terms/{id}
// GET /glossary/terms/{id}/synonyms
// GET /glossary/terms/{id}/related
// GET /glossary/terms/{id}/definitions
// GET /glossary/search?q=...
```

#### Step 3: GraphCanvas Component (CRITICAL — reused in 4+ pages)

Create `src/components/graph/GraphCanvas.tsx`:

Props:
```typescript
interface GraphCanvasProps {
  elements: cytoscape.ElementDefinition[];
  layout?: 'cose-bilkent' | 'dagre' | 'concentric' | 'breadthfirst';
  onNodeClick?: (nodeId: string) => void;
  onEdgeClick?: (edgeId: string, data: any) => void;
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

- Initialize Cytoscape instance in a `useEffect`, mount to a ref div
- Register cose-bilkent and dagre extensions
- Node style: `background-color` from `entityTypeToLayer()` → `LAYER_COLORS`, label = `name` (truncated 20 chars), size = `Math.min(60, Math.max(30, degree * 5 + 20))`
- Edge style: `width` = `confidence * 3 + 1`, `opacity` = `confidence * 0.7 + 0.3`, `line-color` = `confidenceColor(confidence)`, label = relationship_type on hover only
- Click handlers: `cy.on('tap', 'node', ...)`, `cy.on('cxttap', 'node', ...)` for right-click
- Filter: when filterConfig changes, show/hide elements based on entity_type, relationship_type, confidence >= minConfidence
- Cleanup: destroy Cytoscape instance on unmount

Create `src/components/graph/GraphControls.tsx` — Layout selector dropdown, Zoom in/out/fit buttons.

Create `src/components/graph/GraphFilterOverlay.tsx` — Floating panel with entity type checkboxes, relationship type checkboxes, confidence threshold slider (0.0-1.0).

#### Step 4: Graph Explorer Page (`/graph`)

- Full viewport height (minus shell) GraphCanvas
- Initial data from `exportCytoscape({ max_nodes: 200 })`
- The Cytoscape export returns `{ nodes: [...], edges: [...] }` — transform to Cytoscape ElementDefinition format
- GraphControls (top-right, absolute positioned)
- GraphFilterOverlay (top-left, toggleable panel)
- Node click → `openEntityDetail(nodeId)`
- Right-click → context menu: "Expand Neighborhood" → fetch `getEntityRelationships(nodeId)` → add new nodes/edges to graph
- Edge click → show EdgeDetail popover with confidence, relationship type, strength

#### Step 5: Lineage Page (`/lineage`)

- Top bar: EntityPicker (search type-ahead using `fastSearch()`), Direction toggle (Upstream/Downstream/Both), Depth slider (1-10, default 5), Confidence slider (0.0-1.0)
- GraphCanvas below, using dagre layout (left-to-right)
- When entity selected + params change → fetch `getUpstream()` and/or `getDownstream()` → transform LineageResponse to Cytoscape elements
- Toggle: "Table View" switches from graph to a DataTable showing name, type, depth, path, confidence
- Node click → EntityDetailPanel

#### Step 6: Glossary Page (`/glossary`)

- Left panel (280px): Tree navigation
  - Level 1: Glossaries (from `GET /glossary/glossaries`)
  - Level 2: Categories (from `GET /glossary/glossaries/{id}/categories`)
  - Level 3: Terms (from `GET /glossary/glossaries/{id}/terms` or `GET /glossary/categories/{id}/terms`)
- Right panel: Term detail
  - Name, definition, SQL expression
  - Synonyms list (from `GET /glossary/terms/{id}/synonyms`)
  - Related terms (from `GET /glossary/terms/{id}/related`)
  - Data assets (from `GET /glossary/terms/{id}/definitions`) — clickable → EntityDetailPanel
- Search bar at top of tree for `GET /glossary/search?q=...`

#### Step 7: Enable Nav Items

In `src/lib/constants.ts`, set `enabled: true` for Graph, Lineage, Glossary nav items.

#### Step 8: Tests

- GraphCanvas renders with mock elements
- Graph page loads export data
- Lineage page: entity picker triggers search
- Glossary tree navigation loads children

### Verification

1. Graph page renders 200 nodes with colored edges from live export endpoint
2. Right-click a node → "Expand" adds neighbors
3. Lineage page: pick an entity, see upstream/downstream tree
4. Glossary: browse tree → click term → see definition + asset links
5. All entity clicks open EntityDetailPanel

---

## SUB-PHASE 22.3: Paths & Similarity

### Context

Phases 22.1-22.2 are complete. The app has shell, shared components, GraphCanvas, 5 pages. Now add the Paths & Similarity page with 3 tabs.

Read: `docs/tdd/PHASE_22_GRAPH_EXPLORER_UI_TDD.md` — Section "Sub-Phase 22.3"

### Task

Implement the `/paths` page with 3 tabs: Path Finder, Similarity, Duplicates.

#### API Endpoints Used

```
GET  /api/v1/paths?from=...&to=...&algorithm=shortest|all|optimal&max_hops=1-10&max_paths=1-50
GET  /api/v1/paths/exists?from=...&to=...&max_hops=1-15
POST /api/v1/paths/recommend          body: { tables: [...], optimization_goal, max_hops_per_pair }
POST /api/v1/paths/compare            body: { source_id, target_id }
GET  /api/v1/similarity/entities/{id}/similar?limit=10&min_score=0.5&algorithm=composite&include_components=true
POST /api/v1/similarity/compare       body: { entity_a, entity_b, include_details: true }
GET  /api/v1/similarity/duplicates?threshold=0.5-1.0&entity_type=...&limit=50
```

#### Components to Build

1. **`src/pages/Paths.tsx`** — Tabbed page (Path Finder | Similarity | Duplicates)
2. **`src/components/paths/PathVisualizer.tsx`** — Linear horizontal path flow (entity → relationship → entity → ...) with score below
3. **`src/components/paths/PathScoreBreakdown.tsx`** — 5 horizontal bars for score components (hop_count 30%, quality 25%, freshness 20%, usage 15%, tests 10%)
4. **`src/components/paths/SimilarityResults.tsx`** — List of similar entities with score bars showing component breakdown
5. **`src/components/paths/EntityComparison.tsx`** — Two-column side-by-side: shared columns (green), unique left (blue), unique right (orange)
6. **`src/components/paths/DuplicatesList.tsx`** — Pairs table with similarity score, entity type, recommendation

#### Key Behaviors

- Path Finder: Two EntityPicker inputs + algorithm selector + max hops slider. On submit → fetch paths → show PathVisualizer for each path + PathScoreBreakdown
- Multi-table: Add more entity pickers (3+), use `POST /paths/recommend` for join recommendation
- Similarity: One EntityPicker → fetch similar → SimilarityResults. Click "Compare" on any result → EntityComparison
- Duplicates: Threshold slider (default 0.9) → `GET /similarity/duplicates` → DuplicatesList

Enable `Paths` in nav constants.

### Verification

1. Enter two entity IDs → find paths with 3 algorithm options
2. Score breakdown shows 5 weighted components
3. Similarity finds similar entities with score bars
4. Compare two entities side-by-side
5. Duplicate detection returns pairs above threshold

---

## SUB-PHASE 22.4: Governance, Patterns, Health

### Context

Phases 22.1-22.3 complete. Now add 3 operational pages.

Read: `docs/tdd/PHASE_22_GRAPH_EXPLORER_UI_TDD.md` — Section "Sub-Phase 22.4"

### Task

Implement Governance, Patterns, and Health pages.

#### API Endpoints Used

```
GET  /api/v1/tags/search?category=PII&min_confidence=0&include_propagated=true&limit=500
GET  /api/v1/tags/{entity_id}              (entity_id is path param)
POST /api/v1/tags/propagate                body: { entity_id?, dry_run? }
GET  /api/v1/impact/{entity_id}?max_depth=5&max_nodes=500&include_tags=true
GET  /api/v1/patterns/templates
POST /api/v1/patterns/execute              body: { template_id, parameters: {...}, limit }
GET  /api/v1/graph/health/
GET  /api/v1/graph/health/trends?days=30
GET  /api/v1/layers/health
GET  /api/v1/layers/{layer}/orphans?limit=100
GET  /api/v1/feedback/stats?days=30
```

#### Pages to Build

**`/governance`** — Two tabs:
1. Tag Explorer: Tag category cards with counts → click category → entity list with TagBadges → click entity → tag detail (detected vs propagated, confidence, source)
2. Impact Analysis: EntityPicker → depth slider → GraphCanvas showing downstream blast radius with confidence decay (edges fade). PII-tagged nodes get red borders. AffectedEntitiesList table below.

**`/patterns`** — Template gallery:
- 6 cards from `GET /patterns/templates` (orphans, PII exposure, low confidence, stale, untagged downstream, cross-system gaps)
- Click card → ParameterForm (dynamic fields from template.parameters) → Run → PatternResults table with actions (View Entity, View Lineage)

**`/health`** — Dashboard:
- Large QualityGauge (200px) with quality_score
- ComponentBreakdown: 5 bars (density 25%, confidence 25%, cross_layer 20%, tags 15%, freshness 15%) from component_scores
- TrendChart: 30-day multi-series line chart (quality, density, confidence, tags, freshness) using Recharts LineChart
- LayerHealthMatrix: grid showing per-layer health from `GET /layers/health`
- FeedbackStats: cards showing total feedback, by signal, relationships adjusted from `GET /feedback/stats`

Enable Governance, Patterns, Health in nav constants.

### Verification

1. Tag Explorer shows PII category with entity count
2. Impact tree for an entity shows downstream with fading edges
3. All 6 pattern templates load and execute
4. Health gauge shows quality score
5. 30-day trend chart renders with data

---

## SUB-PHASE 22.5: Context Assembly Visualizer

### Context

Phases 22.1-22.4 complete. All 9 pages working. Now build the capstone Context Engine page.

Read: `docs/tdd/PHASE_22_GRAPH_EXPLORER_UI_TDD.md` — Section "Sub-Phase 22.5"

### Task

Implement the Context Assembly Visualizer at `/context`.

#### API Endpoints Used

```
POST /api/v1/deep/context/generate
  body: {
    question: string,
    user_id?: string,
    user_role?: string,
    user_department?: string,
    max_tokens?: number,       // default 50000
    include_examples?: boolean,
    include_lineage?: boolean,
    include_quality_info?: boolean,
    explanation_level?: string  // "brief" | "detailed"
  }
  → Returns context package with steps

POST /api/v1/deep/traverse/full
  body: {
    start_entities: string[],
    strategies: string[],
    max_depth?: number,
    min_confidence?: number,
    user_id?: string,
    user_role?: string
  }

GET  /api/v1/fast/terms/resolve?term=...&role=...
POST /api/v1/context/terms/lookup  body: { term, include_related?, include_mappings? }
```

#### Components to Build

1. **`src/pages/Context.tsx`** — Main page with question input, role selector, execute button, step pipeline, output viewer
2. **`src/components/context/StepPipeline.tsx`** — 7-step vertical stepper:
   - ① Concept Extraction → ② Term Resolution → ③ Entity Discovery → ④ Relationship Traversal → ⑤ Context Pruning → ⑥ Personalization → ⑦ Package Assembly
   - Each step: number + name, status (pending/running/complete), expandable detail
3. **`src/components/context/StepDetail.tsx`** — Expandable card showing step output (concepts, terms, entities, etc.)
4. **`src/components/context/ContextOutput.tsx`** — Collapsible JSON viewer (use `<pre>` with syntax highlighting), token estimate (chars / 4), copy button, export button
5. **`src/components/context/RoleComparison.tsx`** — Two-column: run same question with 2 roles, show differences. Shared entities highlighted, unique entities badged.

#### Key Behavior

1. User enters NL question (e.g., "Average order value by segment this quarter?")
2. Role is from RoleContext (already selected in sidebar)
3. Click "Generate Context" → `POST /deep/context/generate`
4. Parse response into 7 steps. If the API returns a flat context blob (not step-by-step), simulate steps by showing: extracted concepts from the question text, resolved terms, discovered entities, relationships traversed, etc.
5. Show StepPipeline with progressive reveal (animate each step appearing)
6. At step 7, show full context package in ContextOutput
7. "Compare Roles" button: select a second role, re-run, show RoleComparison

Enable Context in nav constants.

### Verification

1. Enter a question → context generates
2. 7 steps display with data at each step
3. JSON output viewer shows full context package
4. Token estimate shown
5. Compare two roles → see different entities recommended
6. All 10 nav items now enabled and working

---

## Post-Implementation Checklist

After all 5 sub-phases are complete:

- [ ] All 10 pages render with live API data
- [ ] All 6 user journeys from PRD are walkable end-to-end
- [ ] Command palette searches entities, navigates pages, switches roles
- [ ] Entity Detail Panel opens from every page
- [ ] Dark mode default, light mode toggle
- [ ] `npm run build` succeeds (production build)
- [ ] `npm run test` passes all tests
- [ ] Page load < 2s, search < 300ms
- [ ] No console errors in browser DevTools
