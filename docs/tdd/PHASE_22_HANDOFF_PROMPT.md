# Phase 22 Developer Agent Handoff Prompt

**Purpose**: This document provides all context needed for a developer agent to implement Phases 22.2–22.4 of the Graph Explorer UI without additional guidance.

---

## Project Context

You are implementing the remaining 7 pages of a 9-page React application for a knowledge graph exploration platform. The app lives in `ui/` within a larger Python-based knowledge extraction and graph platform.

> **Phase 22.5 (Context Assembly Visualizer) is deferred** — not in scope for this implementation round.

### Tech Stack
- **React 19** + **Vite 7** + **TypeScript** (~5.9)
- **Tailwind CSS 4** (CSS variables for theming — no static color classes)
- **Recharts 3** (charts — already used in Overview page)
- **Cytoscape.js** (graph visualization — to be added in Phase 22.2)
- **cmdk** (command palette — already used)
- **lucide-react** (icons — already used)
- **axios** (HTTP client — already configured)
- **react-router-dom 7** (routing — already configured)

### What's Already Built (Phase 22.1 — 40 files)

| Category | Files | Key Patterns |
|----------|-------|--------------|
| Shell | `Layout.tsx`, `WorkspaceRail.tsx`, `CommandPalette.tsx`, `RoleSelector.tsx` | Sidebar nav with keyboard shortcuts (Cmd+1-0) |
| Pages | `Overview.tsx`, `Explore.tsx` | Full working pages consuming Graph API |
| API Layer | `client.ts`, `fast.ts`, `health.ts`, `statistics.ts`, `layers.ts`, `entities.ts` | axios client with role injection, error handling |
| Types | `types.ts` | Entity, Relationship, GraphHealth, GraphStats, etc. |
| Charts | `QualityGauge.tsx`, `Donut.tsx`, `StackedBar.tsx`, `Sparkline.tsx` | SVG-based, CSS variable colors |
| Shared | `ConfidenceIndicator.tsx`, `LayerBadge.tsx`, `TagBadge.tsx`, `DataTable.tsx` | Reusable UI components |
| Context | `RoleContext.tsx`, `EntityDetailContext.tsx` | React context for role selection and entity detail panel |
| Config | `constants.ts`, `colors.ts` | Nav items (8 disabled), layer/tag/source color maps |

### What Needs to Be Built (Phases 22.2–22.4)

7 new pages: Graph, Lineage, Glossary, Paths, Governance, Patterns, Health

~37 new files + 6 modified files. Full specification in the TDD.

---

## Key Reference File: Implementation TDD

**`docs/tdd/PHASE_22_IMPLEMENTATION_TDD.md`** — This is your primary specification. It contains:
- Exact TypeScript interfaces to add
- Complete API module code
- Component props, layouts (ASCII diagrams), and data flows
- Wiring instructions for each phase
- File inventory for each phase

**Read this TDD thoroughly before starting any implementation.**

---

## Execution Instructions

### Phase Order

Execute phases strictly in order: **22.2 → 22.3 → 22.4**

Each phase depends on components from the previous phase (especially GraphCanvas from 22.2 and EntityPicker from 22.2, which are reused across later phases).

### Within Each Phase

Follow this order:
1. Add TypeScript types to `ui/src/api/types.ts`
2. Create API modules in `ui/src/api/`
3. Build shared/reusable components first
4. Build page-specific components
5. Create the page component
6. Wire route in `App.tsx` and enable nav item in `constants.ts`
7. **Verify**: `cd ui && npx tsc --noEmit && npx vite build`

### Before Phase 22.2

Install Cytoscape dependencies (3 layout packages needed):
```bash
cd ui
npm install cytoscape cytoscape-cose-bilkent cytoscape-dagre cytoscape-cola @types/cytoscape
```

Add module declarations to `ui/src/vite-env.d.ts`:
```typescript
declare module 'cytoscape-cose-bilkent';
declare module 'cytoscape-dagre';
declare module 'cytoscape-cola';
```

---

## Key Conventions to Follow

### Styling

**CSS variables only** — never use static Tailwind color classes like `bg-blue-500`. Always use the theming variables:

```tsx
// CORRECT
className="bg-[var(--bg-surface)] text-[var(--text-primary)] border-[var(--border)]"

// WRONG
className="bg-gray-800 text-white border-gray-700"
```

Common patterns:
- **Card**: `rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4`
- **Page container**: `p-6 max-w-7xl mx-auto space-y-6`
- **Loading skeleton**: `animate-pulse` with `bg-[var(--bg-card)]`
- **Error state**: `border-red-500/30 bg-red-500/5 text-red-400`

### API Client Usage

All API calls go through the shared axios client at `ui/src/api/client.ts`:

```typescript
import client from './client.ts';

export async function getSomething(id: string): Promise<SomeType> {
  const { data } = await client.get(`/some-endpoint/${encodeURIComponent(id)}`);
  return data;
}
```

The client automatically:
- Prepends `/api/v1` to all paths
- Injects `user_role` from localStorage
- Handles errors uniformly

### Entity Navigation

Every clickable entity name in the UI should open the EntityDetailPanel:

```typescript
import { useEntityDetail } from '../context/EntityDetailContext.tsx';

function MyComponent() {
  const { openEntity } = useEntityDetail();
  return <button onClick={() => openEntity(entity.canonical_id)}>{entity.name}</button>;
}
```

### Data Loading Pattern

Use `Promise.allSettled` for loading multiple datasets (see `Overview.tsx` for the canonical example):

```typescript
useEffect(() => {
  Promise.allSettled([getA(), getB(), getC()]).then(([aR, bR, cR]) => {
    if (aR.status === 'fulfilled') setA(aR.value);
    else setErrors(prev => ({ ...prev, a: aR.reason?.message }));
    // ...
    setLoading(false);
  });
}, []);
```

### Component File Structure

```
ui/src/
  api/           # API modules (one per backend domain)
  components/
    charts/      # Reusable chart components (existing)
    shared/      # Cross-page components (ConfidenceIndicator, DataTable, etc.)
    shell/       # App shell (Layout, WorkspaceRail, etc.)
    graph/       # GraphCanvas and related (Phase 22.2)
    lineage/     # Lineage-specific components (Phase 22.2)
    glossary/    # Glossary-specific components (Phase 22.2)
    paths/       # Path/similarity components (Phase 22.3)
    governance/  # Tag/impact components (Phase 22.4)
    patterns/    # Pattern template components (Phase 22.4)
    health/      # Health dashboard components (Phase 22.4)
  context/       # React context providers
  lib/           # Utilities (colors.ts, constants.ts)
  pages/         # Top-level page components (one per route)
```

---

## Existing Code to Study

Before implementing, read these files to understand established patterns:

| File | What to Learn |
|------|---------------|
| `ui/src/pages/Overview.tsx` | Page structure, data loading with Promise.allSettled, error handling, metric cards, Section component |
| `ui/src/pages/Explore.tsx` | Search interaction, entity list rendering, EntityDetailPanel integration |
| `ui/src/api/client.ts` | Axios client setup, role injection, error interceptor |
| `ui/src/api/health.ts` | API module pattern (import client, export typed functions) |
| `ui/src/lib/colors.ts` | Color maps (LAYER_COLORS, TAG_COLORS, SOURCE_COLORS), `confidenceColor()`, `entityTypeToLayer()` |
| `ui/src/lib/constants.ts` | NAV_ITEMS structure — set `enabled: true` for new pages |
| `ui/src/context/EntityDetailContext.tsx` | `useEntityDetail()` hook — `openEntity(id)` |
| `ui/src/context/RoleContext.tsx` | `useRole()` hook — get current role |
| `ui/src/components/shared/DataTable.tsx` | Reusable table component |
| `ui/src/components/shared/ConfidenceIndicator.tsx` | Confidence bar component |
| `ui/src/components/shared/LayerBadge.tsx` | Entity type badge with layer coloring |
| `ui/src/components/shared/TagBadge.tsx` | Tag badge component |
| `ui/src/App.tsx` | Route structure — add new `<Route>` elements inside the `<Route element={<Layout />}>` wrapper |

---

## Wiring Checklist (per phase)

### App.tsx Routes

Add imports and `<Route>` elements inside the existing `<Route element={<Layout />}>`:

```tsx
// Add imports at top
import Graph from './pages/Graph.tsx';
import Lineage from './pages/Lineage.tsx';
// ... etc

// Add routes inside <Route element={<Layout />}>
<Route path="/graph" element={<Graph />} />
<Route path="/lineage" element={<Lineage />} />
// ... etc
```

### constants.ts Nav Items

Change `enabled: false` to `enabled: true` for each page as you implement it. The nav items are already defined — just flip the boolean. (7 pages total: Graph, Lineage, Glossary, Paths, Governance, Patterns, Health.)

---

## Verification After Each Phase

```bash
cd ui

# 1. Type check (must pass with 0 errors)
npx tsc --noEmit

# 2. Production build (must succeed)
npx vite build

# 3. Dev server (visual check)
npm run dev
# Open http://localhost:5173 — verify new pages render
```

### Testing Against Live API (Optional)

```bash
# Start backend services
./scripts/start_neo4j.sh
./scripts/start_api.sh --bg

# Verify API is up
curl -s http://localhost:8000/api/v1/health/ | python3 -m json.tool

# Dev server proxies /api to localhost:8000 automatically
cd ui && npm run dev
```

---

## Common Pitfalls

1. **Don't use static Tailwind colors** — always use CSS variables for dark/light mode compatibility
2. **Always `encodeURIComponent` entity IDs in URL paths** — they may contain special characters
3. **Import with `.ts`/`.tsx` extensions** — Vite requires explicit extensions in imports
4. **Use `client.get`/`client.post`** — never use raw `axios` or `fetch`
5. **Use `Promise.allSettled`** not `Promise.all` — individual API failures shouldn't break the entire page
6. **GraphCanvas cleanup** — always `cy.destroy()` in useEffect cleanup to prevent memory leaks
7. **Debounce search inputs** — EntityPicker should debounce at 200ms to avoid flooding the API
8. **`fastSearch()` returns a different shape from `search()`** — results are flattened dicts (not `{ entity, score, matched_fields }`), response has `total_found` (not `total`), and extra fields `sources_searched` and `needs_disambiguation`. Use `result.entity_id ?? result.id` for entity IDs, and `result.name` directly (not `result.entity.name`).
9. **`AllLayersHealth.layers` is a dict, not array** — iterate with `Object.entries(layers)`, not `layers.map()`
10. **pip install --break-system-packages** — required on this system if you need to install Python packages

---

## Final Deliverable

All 9 pages working:
1. Overview (existing)
2. Explore (existing)
3. Graph (22.2)
4. Lineage (22.2)
5. Glossary (22.2)
6. Paths (22.3)
7. Governance (22.4)
8. Patterns (22.4)
9. Health (22.4)

All nav items enabled. TypeScript clean. Vite build passes. Dark/light mode works on all pages. EntityDetailPanel accessible from every page. Keyboard shortcuts (Cmd+1-9) navigate to all pages.
