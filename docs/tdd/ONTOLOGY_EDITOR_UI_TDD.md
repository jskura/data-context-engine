# Ontology Editor UI — Technical Design Document

**Status:** Draft
**Date:** 2026-03-24
**PRD:** `docs/design/ONTOLOGY_EDITOR_UI_PRD.md`
**Scope:** Extend `/glossary` page with CRUD editing + Dataplex sync panel

---

## 1. Overview

Convert the read-only Glossary page into a full ontology editor by:
1. Creating `ui/src/api/ontology.ts` — typed API client for all 20+ ontology endpoints
2. Replacing `Glossary.tsx` with `GlossaryEditor.tsx` — tabbed layout (Editor | Sync)
3. Enhancing `GlossaryTreeNav` — categories, create/delete, sync status dots
4. Enhancing `TermDetail` — inline editing, relationship management
5. Adding modals for create operations and sync panel

No new routes or navigation changes. The existing `/glossary` route points to the new page component.

---

## 2. File Plan

### 2.1 New Files

```
ui/src/
├── api/
│   └── ontology.ts                     # Ontology CRUD + sync API client
├── components/
│   └── glossary/
│       ├── CreateGlossaryModal.tsx      # Create glossary modal
│       ├── CreateCategoryModal.tsx      # Create category modal
│       ├── CreateTermModal.tsx          # Create term modal
│       ├── RelationshipPicker.tsx       # Type-ahead for synonym/related
│       ├── AssetLinker.tsx             # Search + link data assets
│       ├── SyncPanel.tsx              # Dataplex sync status + push + history
│       ├── SyncStatusBadge.tsx        # Colored dot for sync status
│       ├── ExportModal.tsx            # Export format picker
│       └── ConfirmDialog.tsx          # Reusable confirm dialog
```

### 2.2 Modified Files

```
ui/src/
├── pages/
│   ├── Glossary.tsx                    # Rewrite: tabbed layout (Editor | Sync)
│   └── Graph.tsx                       # Add glossary link picker state + handler
├── components/
│   ├── glossary/
│   │   ├── GlossaryTreeNav.tsx         # Add categories, CRUD buttons, sync dots
│   │   └── TermDetail.tsx              # Add edit mode, relationship management
│   └── graph/
│       └── GraphContextMenu.tsx        # Add "Link to Glossary Term..." menu item
├── api/
│   └── types.ts                        # Add ontology-specific types
├── App.tsx                             # No route change (still /glossary)
```

### 2.3 No Changes Needed

- `ui/src/lib/constants.ts` — nav stays the same (`/glossary` label "Glossary")
- `ui/src/api/glossary.ts` — kept for backward compat; new code uses `ontology.ts`
- Backend — all endpoints already exist

---

## 3. TypeScript Types

Add to `ui/src/api/types.ts` (or define in `ontology.ts` and export):

```typescript
// =====================================================
// Ontology Editor Types
// =====================================================

export interface OntologyGlossary {
  id: string;
  display_name: string;
  description: string | null;
  overview: string | null;
  created_at: string | null;
  updated_at: string | null;
  created_by: string | null;
  version: number;
  source_type: string;
  category_count: number | null;
  term_count: number | null;
}

export interface OntologyCategory {
  id: string;
  glossary_id: string;
  display_name: string;
  description: string | null;
  overview: string | null;
  parent_category_id: string | null;
  nesting_level: number;
  created_at: string | null;
  updated_at: string | null;
  version: number;
  contacts: { name?: string; email?: string }[];
  term_count: number | null;
  subcategory_count: number | null;
  // Sync fields (from sync engine)
  sync_status?: string | null;
  last_synced_at?: string | null;
  dataplex_entry_name?: string | null;
}

export interface OntologyTerm {
  id: string;
  glossary_id: string;
  display_name: string;
  description: string;
  abbreviation: string | null;
  overview: string | null;
  category_id: string | null;
  created_at: string | null;
  updated_at: string | null;
  version: number;
  source_type: string;
  contacts: { name?: string; email?: string }[];
  synonym_count: number | null;
  related_count: number | null;
  definition_count: number | null;
  // Sync fields
  sync_status?: string | null;
  last_synced_at?: string | null;
  sync_error?: string | null;
  dataplex_entry_name?: string | null;
}

export interface Paginated<T> {
  items: T[];
  total: number;
  offset: number;
  limit: number;
}

// Sync types
export interface SyncConfig {
  project_id: string;
  location: string;
  auth_method: string;
  glossary_mapping: Record<string, string>;
  max_backoff_seconds: number;
  max_sync_runs: number;
}

export interface SyncHealth {
  connected: boolean;
  project_id: string;
  glossaries_found: string[];
  errors: string[];
}

export interface SyncItemResult {
  entity_id: string;
  entity_type: string;
  action: string;
  success: boolean;
  dataplex_entry_name: string | null;
  error: string | null;
}

export interface SyncReport {
  run_id: string;
  glossary_id: string;
  status: 'success' | 'partial' | 'failed';
  started_at: string;
  finished_at: string | null;
  duration_seconds: number | null;
  terms_created: number;
  terms_updated: number;
  terms_failed: number;
  categories_created: number;
  categories_updated: number;
  categories_failed: number;
  relationships_synced: number;
  relationships_failed: number;
  relationships_skipped: number;
  items: SyncItemResult[];
  errors: string[];
  warnings: string[];
}

export interface SyncRun {
  run_id: string;
  glossary_id: string;
  status: string;
  started_at: string;
  finished_at: string | null;
  terms_created: number;
  terms_updated: number;
  terms_failed: number;
  categories_created: number;
  errors: string[];
}
```

---

## 4. API Client (`ui/src/api/ontology.ts`)

All calls go through the shared axios `client` (`ui/src/api/client.ts`) with `baseURL: '/api/v1'`.

```typescript
import client from './client.ts';
import type {
  OntologyGlossary, OntologyCategory, OntologyTerm,
  Paginated, SyncConfig, SyncReport, SyncRun,
} from './types.ts';

const enc = encodeURIComponent;

// ── Glossary CRUD ──────────────────────────────────────
export async function listOntologyGlossaries(): Promise<Paginated<OntologyGlossary>> {
  const { data } = await client.get('/ontology/glossaries', { params: { limit: 100 } });
  return data;
}

export async function getOntologyGlossary(id: string): Promise<OntologyGlossary> {
  const { data } = await client.get(`/ontology/glossaries/${enc(id)}`);
  return data;
}

export async function createGlossary(body: {
  id: string; display_name: string; description?: string; overview?: string;
}): Promise<OntologyGlossary> {
  const { data } = await client.post('/ontology/glossaries', body);
  return data;
}

export async function updateGlossary(id: string, body: {
  display_name?: string; description?: string; overview?: string; expected_version?: number;
}): Promise<OntologyGlossary> {
  const { data } = await client.put(`/ontology/glossaries/${enc(id)}`, body);
  return data;
}

export async function deleteGlossary(id: string): Promise<void> {
  await client.delete(`/ontology/glossaries/${enc(id)}`);
}

// ── Category CRUD ──────────────────────────────────────
export async function listCategories(glossaryId: string, parentId?: string): Promise<Paginated<OntologyCategory>> {
  const { data } = await client.get(`/ontology/glossaries/${enc(glossaryId)}/categories`, {
    params: { parent_id: parentId, limit: 200 },
  });
  return data;
}

export async function getCategory(id: string): Promise<OntologyCategory> {
  const { data } = await client.get(`/ontology/categories/${enc(id)}`);
  return data;
}

export async function createCategory(glossaryId: string, body: {
  id: string; display_name: string; description?: string;
  parent_category_id?: string; contacts?: { name?: string; email?: string }[];
}): Promise<OntologyCategory> {
  const { data } = await client.post(`/ontology/glossaries/${enc(glossaryId)}/categories`, body);
  return data;
}

export async function updateCategory(id: string, body: {
  display_name?: string; description?: string; contacts?: { name?: string; email?: string }[];
  expected_version?: number;
}): Promise<OntologyCategory> {
  const { data } = await client.put(`/ontology/categories/${enc(id)}`, body);
  return data;
}

export async function deleteCategory(id: string): Promise<void> {
  await client.delete(`/ontology/categories/${enc(id)}`);
}

export async function moveCategory(id: string, newParentId: string | null): Promise<OntologyCategory> {
  const { data } = await client.put(`/ontology/categories/${enc(id)}/move`, {
    new_parent_id: newParentId,
  });
  return data;
}

// ── Term CRUD ──────────────────────────────────────────
export async function listTerms(glossaryId: string, params?: {
  category_id?: string; name_contains?: string; offset?: number; limit?: number;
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
  id: string; display_name: string; description: string;
  abbreviation?: string; overview?: string; category_id?: string;
  contacts?: { name?: string; email?: string }[];
}): Promise<OntologyTerm> {
  const { data } = await client.post(`/ontology/glossaries/${enc(glossaryId)}/terms`, body);
  return data;
}

export async function updateTerm(id: string, body: {
  display_name?: string; description?: string; abbreviation?: string;
  overview?: string; contacts?: { name?: string; email?: string }[];
  expected_version?: number;
}): Promise<OntologyTerm> {
  const { data } = await client.put(`/ontology/terms/${enc(id)}`, body);
  return data;
}

export async function deleteTerm(id: string): Promise<void> {
  await client.delete(`/ontology/terms/${enc(id)}`);
}

// ── Relationships ──────────────────────────────────────
export async function addSynonym(termId: string, targetTermId: string): Promise<void> {
  await client.post(`/ontology/terms/${enc(termId)}/synonyms`, { target_term_id: targetTermId });
}

export async function removeSynonym(termId: string, targetId: string): Promise<void> {
  await client.delete(`/ontology/terms/${enc(termId)}/synonyms/${enc(targetId)}`);
}

export async function getSynonyms(termId: string): Promise<Paginated<OntologyTerm>> {
  const { data } = await client.get(`/ontology/terms/${enc(termId)}/synonyms`);
  return data;
}

export async function addRelatedTerm(termId: string, targetTermId: string): Promise<void> {
  await client.post(`/ontology/terms/${enc(termId)}/related`, { target_term_id: targetTermId });
}

export async function removeRelatedTerm(termId: string, targetId: string): Promise<void> {
  await client.delete(`/ontology/terms/${enc(termId)}/related/${enc(targetId)}`);
}

export async function getRelatedTerms(termId: string): Promise<Paginated<OntologyTerm>> {
  const { data } = await client.get(`/ontology/terms/${enc(termId)}/related`);
  return data;
}

export async function addDefinitionLink(termId: string, assetId: string): Promise<void> {
  await client.post(`/ontology/terms/${enc(termId)}/definitions`, { asset_id: assetId });
}

export async function removeDefinitionLink(termId: string, assetId: string): Promise<void> {
  await client.delete(`/ontology/terms/${enc(termId)}/definitions/${enc(assetId)}`);
}

// ── Export ──────────────────────────────────────────────
export async function listExporters(): Promise<{ exporters: { name: string; format: string; description: string }[] }> {
  const { data } = await client.get('/ontology/exporters');
  return data;
}

export async function exportGlossary(glossaryId: string, format: string, options?: Record<string, unknown>): Promise<Blob> {
  const { data } = await client.post(
    `/ontology/glossaries/${enc(glossaryId)}/export`,
    { format, options },
    { responseType: 'blob' },
  );
  return data;
}

// ── Sync ───────────────────────────────────────────────
export async function getSyncConfig(): Promise<SyncConfig> {
  const { data } = await client.get('/ontology/sync/config');
  return data;
}

export async function getSyncHealth(): Promise<Record<string, unknown>> {
  const { data } = await client.get('/ontology/sync/health');
  return data;
}

export async function pushSync(glossaryId: string, opts?: {
  force?: boolean; include_relationships?: boolean;
}): Promise<SyncReport> {
  const { data } = await client.post(`/ontology/sync/push/${enc(glossaryId)}`, null, {
    params: { force: opts?.force, include_relationships: opts?.include_relationships },
  });
  return data;
}

export async function getSyncRuns(glossaryId: string, limit = 10): Promise<SyncRun[]> {
  const { data } = await client.get(`/ontology/sync/runs/${enc(glossaryId)}`, { params: { limit } });
  return data;
}
```

**Interceptor note**: The existing axios interceptor injects `user_role` into params. Ontology endpoints don't use `user_role`, but the backend ignores unknown query params, so this is harmless. No interceptor skip needed (unlike `/wizard`).

---

## 5. Component Specifications

### 5.1 `Glossary.tsx` (Page Rewrite)

**Current:** Simple 2-column layout with tree + detail.
**New:** Tabbed layout wrapping Editor and Sync views.

```tsx
// State
const [tab, setTab] = useState<'editor' | 'sync'>('editor');
const [selectedItem, setSelectedItem] = useState<{
  type: 'glossary' | 'category' | 'term';
  id: string;
  glossaryId: string;
} | null>(null);
const [refreshKey, setRefreshKey] = useState(0);  // bump to trigger tree refresh

// Layout
<div className="flex flex-col h-full">
  {/* Tab bar */}
  <div className="flex border-b border-[var(--border)] px-4">
    <TabButton active={tab === 'editor'} onClick={() => setTab('editor')}>Editor</TabButton>
    <TabButton active={tab === 'sync'} onClick={() => setTab('sync')}>Sync</TabButton>
  </div>

  {/* Tab content */}
  {tab === 'editor' ? (
    <div className="flex flex-1 overflow-hidden">
      <aside className="w-72 border-r ...">
        <GlossaryTreeNav
          onSelect={setSelectedItem}
          selected={selectedItem}
          refreshKey={refreshKey}
        />
      </aside>
      <div className="flex-1 overflow-y-auto">
        <DetailPanel item={selectedItem} onMutate={() => setRefreshKey(k => k + 1)} />
      </div>
    </div>
  ) : (
    <SyncPanel />
  )}
</div>
```

**`DetailPanel`** dispatches to the correct editor based on `item.type`:
- `type === 'glossary'` → `GlossaryDetail` (view/edit glossary)
- `type === 'category'` → `CategoryDetail` (view/edit category)
- `type === 'term'` → `TermDetail` (enhanced with inline edit + relationships)

### 5.2 `GlossaryTreeNav.tsx` (Enhanced)

**Changes from current:**
1. **Data source**: Switch from `glossary.ts` (graph traversal API) to `ontology.ts` (CRUD API)
2. **Category nesting**: Load categories per glossary, show as intermediate tree level
3. **Create buttons**: "+ Glossary" in header, "+ Category" / "+ Term" per glossary
4. **Sync status dots**: Colored indicator next to each term/category
5. **Context menu**: Right-click on items for rename/delete/export actions

**Tree structure:**
```
▸ SaaS Analytics Glossary          [+Cat] [+Term]
  ▸ Finance                        ● synced
    Revenue                        ● modified
    Cost of Goods Sold             ● synced
    Monthly Recurring Revenue      ● approved
  ▸ Product
    Active Users                   ● pending
  (uncategorized)
    Churn Rate                     ● synced
▸ Another Glossary
```

**Data loading strategy:**
- On mount: `listOntologyGlossaries()` → populate top-level
- On glossary expand: `listCategories(glossaryId)` + `listTerms(glossaryId)` in parallel
- Terms grouped by `category_id` (null = uncategorized group at bottom)
- `refreshKey` prop change triggers full reload

**Sync status dot colors:**
```typescript
const SYNC_STATUS_COLORS: Record<string, string> = {
  synced: 'bg-green-500',
  modified: 'bg-amber-500',
  approved: 'bg-blue-500',
  pending: 'bg-gray-400',
  failed: 'bg-red-500',
  rejected: 'bg-red-300',
};
```

### 5.3 `TermDetail.tsx` (Enhanced)

**Changes:**
1. **Data source**: Switch from graph traversal API to `ontology.ts` (`getTerm`, `getSynonyms`, `getRelatedTerms`)
2. **Edit mode**: Toggle between view and edit mode
3. **Relationship management**: Add/remove synonyms, related terms, definition links
4. **Sync status display**: Badge showing current sync status + last synced timestamp

**Edit mode structure:**
```tsx
const [editing, setEditing] = useState(false);
const [form, setForm] = useState({ display_name: '', description: '', abbreviation: '', overview: '' });

// On "Edit" click → populate form from current term, setEditing(true)
// On "Save" → call updateTerm(termId, { ...form, expected_version: term.version })
// On "Cancel" → setEditing(false), discard form changes
// On 409 response → show version conflict toast
```

**Relationship sections:**
```
Synonyms: [Revenue] [Income] [×]              [+ Add Synonym]
Related:  [MRR] [ARR] [×]                     [+ Add Related]
Assets:   [dim_revenue] [fct_invoices] [×]     [+ Link Asset]
```

Each relationship chip has an `×` button to remove. The `+` button opens a `RelationshipPicker` or `AssetLinker` popover.

### 5.4 `CreateGlossaryModal.tsx`

Simple modal with:
- `display_name` input (required) — on change, auto-generates `id` slug
- `id` input (auto-filled, editable) — validated against `^[a-z0-9][a-z0-9-]*[a-z0-9]$`
- `description` textarea (optional)
- Create / Cancel buttons
- On submit: `createGlossary({ id, display_name, description })`
- On success: close modal, trigger tree refresh, select new glossary

### 5.5 `CreateCategoryModal.tsx`

Props: `glossaryId: string`, `parentCategoryId?: string`

Fields:
- `display_name` (required) → auto-slug `id`
- `id` (editable)
- `description` (optional)
- `parent_category_id` (pre-filled if creating under a parent)
- On submit: `createCategory(glossaryId, { id, display_name, description, parent_category_id })`

### 5.6 `CreateTermModal.tsx`

Props: `glossaryId: string`, `categoryId?: string`

Fields:
- `display_name` (required) → auto-slug `id`
- `id` (editable)
- `description` (required) — the term's definition
- `abbreviation` (optional)
- `category_id` (dropdown of existing categories, pre-filled if creating under a category)
- On submit: `createTerm(glossaryId, { id, display_name, description, abbreviation, category_id })`

### 5.7 `RelationshipPicker.tsx`

Type-ahead search popover for adding synonyms or related terms.

Props: `glossaryId: string`, `onSelect: (termId: string) => void`, `exclude: string[]`

Behavior:
- Text input with debounced search (300ms)
- Calls `listTerms(glossaryId, { name_contains: query })` for filtering
- Renders matching terms as selectable items
- Filters out terms in `exclude` list (already linked)
- On select: calls parent's `onSelect`, closes popover

### 5.8 `AssetLinker.tsx`

Search for data assets (tables/columns) to create DEFINES relationships.

Props: `onSelect: (assetId: string) => void`, `exclude: string[]`

Behavior:
- Text input with debounced search
- Calls existing search endpoint: `client.get('/search', { params: { q, entity_type: 'table', limit: 10 } })`
- Shows matching entities with type and source badges
- On select: calls parent's `onSelect`

### 5.9 `SyncPanel.tsx`

Full-width panel showing Dataplex sync status and controls.

**State:**
```typescript
const [config, setConfig] = useState<SyncConfig | null>(null);
const [configError, setConfigError] = useState(false);
const [runs, setRuns] = useState<SyncRun[]>([]);
const [pushing, setPushing] = useState(false);
const [lastReport, setLastReport] = useState<SyncReport | null>(null);
const [selectedGlossary, setSelectedGlossary] = useState<string>('');
const [force, setForce] = useState(false);
const [includeRelationships, setIncludeRelationships] = useState(true);
```

**Layout:**
```
┌──────────────────────────────────────────────────┐
│  Dataplex Sync                                   │
│                                                  │
│  [Glossary selector dropdown]                    │
│                                                  │
│  Config:  project-id / us-central1 / ADC         │
│  Mapping: saas-analytics-glossary → saas-...     │
│                                                  │
│  ☐ Force push all  ☑ Include relationships       │
│  [Push to Dataplex]                              │
│                                                  │
│  ── Last Push Report ──                          │
│  Status: partial | 12 created, 2 failed          │
│  Errors: [expandable list]                       │
│                                                  │
│  ── Run History ──                               │
│  [Table of recent runs]                          │
└──────────────────────────────────────────────────┘
```

**On mount:**
1. `getSyncConfig()` → populate config or show "Not configured"
2. If config has glossary_mapping, default `selectedGlossary` to first key
3. `getSyncRuns(selectedGlossary)` → populate history

**Push flow:**
1. Set `pushing = true`
2. Call `pushSync(selectedGlossary, { force, include_relationships: includeRelationships })`
3. Set `lastReport` from response
4. Refresh runs: `getSyncRuns(selectedGlossary)`
5. Set `pushing = false`

### 5.10 `SyncStatusBadge.tsx`

Small reusable component:

```tsx
interface SyncStatusBadgeProps {
  status: string | null | undefined;
}

export default function SyncStatusBadge({ status }: SyncStatusBadgeProps) {
  if (!status) return null;
  const color = SYNC_STATUS_COLORS[status] ?? 'bg-gray-300';
  return (
    <span className={`inline-block w-2 h-2 rounded-full ${color}`} title={status} />
  );
}
```

### 5.11 `ConfirmDialog.tsx`

```tsx
interface ConfirmDialogProps {
  open: boolean;
  title: string;
  message: string;
  confirmLabel?: string;      // default "Delete"
  confirmVariant?: 'danger' | 'primary';
  onConfirm: () => void;
  onCancel: () => void;
}
```

Renders as a modal overlay with backdrop. Accessible: focus trap, Escape to cancel.

### 5.12 `GraphContextMenu.tsx` (Modified)

**Current:** 6 menu items (Generate Description, Open in Wizard, Show Context, Find Paths From/To, Expand Neighborhood, View Lineage).

**Add:** New menu item **"Link to Glossary Term..."** in a new separator group between Wizard actions and Path actions.

```tsx
// New prop
onLinkToGlossaryTerm?: (nodeId: string) => void;

// New menu item (after "Show Generation Context", before path divider)
{onLinkToGlossaryTerm && (
  <button
    onClick={() => { onLinkToGlossaryTerm(nodeId); onClose(); }}
    className="w-full flex items-center gap-2 px-3 py-1.5 text-sm text-left text-[var(--text-primary)] hover:bg-[var(--bg-card)]"
  >
    <BookOpen size={14} className="text-[#C4A46C]" />
    Link to Glossary Term...
  </button>
)}
```

Uses `BookOpen` icon (already imported in tree nav) with semantic layer color `#C4A46C`.

### 5.13 `Graph.tsx` (Modified) — Glossary Link Picker

**New state:**
```typescript
const [glossaryLinkTarget, setGlossaryLinkTarget] = useState<{
  nodeId: string;
  position: { x: number; y: number };
} | null>(null);
```

**Handler passed to GraphContextMenu:**
```typescript
onLinkToGlossaryTerm={(nodeId) => {
  // Use the context menu position for the picker
  setGlossaryLinkTarget({ nodeId, position: contextMenuPosition });
}}
```

**Picker rendering (conditionally, when `glossaryLinkTarget` is set):**
```tsx
{glossaryLinkTarget && (
  <GlossaryTermPicker
    position={glossaryLinkTarget.position}
    onSelect={async (termId) => {
      await addDefinitionLink(termId, glossaryLinkTarget.nodeId);
      // Refresh graph data to show new DEFINES edge + term node
      refreshGraph();
      setGlossaryLinkTarget(null);
      showToast('Linked to glossary term');
    }}
    onClose={() => setGlossaryLinkTarget(null)}
  />
)}
```

**`GlossaryTermPicker`** is a thin wrapper around `RelationshipPicker` positioned absolutely on the graph canvas. It:
1. Calls `listOntologyGlossaries()` on mount to get all glossary IDs
2. Searches across all glossaries: `listTerms(glossaryId, { name_contains: query })`
3. Renders results in a floating popover at the specified position
4. Clicking outside or pressing Escape closes it

**Graph refresh after linking:**
After creating the DEFINES link, the graph needs to show the new edge. The `refreshGraph()` function re-fetches the neighborhood of the target node, which will include the newly linked glossary term. If the term was not previously on the graph, it appears as a new diamond node.

### 5.14 `ExportModal.tsx`

Props: `glossaryId: string`, `onClose: () => void`

Fields:
- Format dropdown: YAML, JSON, Dataplex NDJSON, SKOS
- Format-specific options (simplified for MVP — just the format selector)
- Export button → `exportGlossary(glossaryId, format)` → trigger download

---

## 6. State Management

No global state store (Redux/Zustand). Each component manages its own state via `useState`. Communication between components uses:

1. **Props down**: Parent passes callbacks (`onMutate`, `onSelect`) to children
2. **Refresh key**: Parent increments `refreshKey` after mutations; tree observes via `useEffect` dependency
3. **Local form state**: Edit modes use local `useState` form objects

This matches the existing pattern in the codebase (e.g., `Governance.tsx`, `Explore.tsx`).

---

## 7. Auto-Slug Generation

Shared utility function:

```typescript
export function slugify(text: string): string {
  return text
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 100);
}
```

Used in all create modals: `display_name` onChange handler sets `id = slugify(display_name)` unless user has manually edited the ID field (`idManuallyEdited` flag).

---

## 8. Error Handling

### 8.1 API Error Mapping

```typescript
async function handleApiError(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const detail = error.response?.data?.detail;
    if (typeof detail === 'string') return detail;
    if (detail?.message) return detail.message;
    if (error.response?.status === 409) return 'This item was modified by another user. Refresh and try again.';
    if (error.response?.status === 404) return 'Item not found. It may have been deleted.';
  }
  return 'An unexpected error occurred.';
}
```

### 8.2 Toast Notifications

Use a lightweight toast approach (CSS + setState) matching existing UI patterns. No external library.

```tsx
const [toast, setToast] = useState<{ message: string; type: 'success' | 'error' } | null>(null);

// Show toast for 3 seconds
const showToast = (message: string, type: 'success' | 'error' = 'success') => {
  setToast({ message, type });
  setTimeout(() => setToast(null), 3000);
};
```

### 8.3 Validation

Client-side validation mirrors backend rules:
- ID: `^[a-z0-9][a-z0-9-]*[a-z0-9]$` (shown as inline error)
- Display name: required, 1-200 chars
- Description: required for terms, 1-5000 chars
- Nesting level: max 3 (disable creating child categories at level 3)

---

## 9. Sync Panel — Status Computation

The sync panel doesn't have a dedicated backend endpoint for status counts (how many terms are approved/modified/synced). Two approaches:

**Approach A (chosen):** Load all terms via `listTerms(glossaryId, { limit: 5000 })` and compute counts client-side. The Dataplex limit is 5000 terms per glossary, so this is bounded.

```typescript
const counts = terms.reduce((acc, t) => {
  const status = t.sync_status || 'pending';
  acc[status] = (acc[status] || 0) + 1;
  return acc;
}, {} as Record<string, number>);
```

**Approach B (future):** Add `GET /ontology/glossaries/{id}/sync-summary` to the backend that returns aggregated counts via Cypher. Worth doing if the term list call becomes slow.

---

## 10. Build Sequence

Implementation order (each step is independently testable):

### Step 1: API Client + Types
- Create `ui/src/api/ontology.ts` with all functions
- Add ontology types to `ui/src/api/types.ts`
- Verify by calling endpoints from browser console

### Step 2: Tree Nav Enhancement
- Rewrite `GlossaryTreeNav` to use ontology API
- Add category nesting (expand glossary → load categories + terms)
- Add sync status dots (`SyncStatusBadge`)
- Add "+ Glossary", "+ Category", "+ Term" buttons

### Step 3: Create Modals
- `CreateGlossaryModal`, `CreateCategoryModal`, `CreateTermModal`
- `ConfirmDialog` for delete operations
- Wire into tree nav buttons

### Step 4: Detail Panel Enhancement
- Rewrite `TermDetail` to use ontology API + edit mode
- Add `RelationshipPicker` for synonyms/related terms
- Add `AssetLinker` for DEFINES relationships
- Implement delete with confirmation

### Step 5: Page Rewrite + Sync Panel
- Rewrite `Glossary.tsx` with Editor/Sync tabs
- Create `SyncPanel` with config display, push button, run history
- Create `ExportModal`

### Step 6: Graph Context Menu — Link to Glossary Term
- Add `onLinkToGlossaryTerm` prop + menu item to `GraphContextMenu`
- Add `GlossaryTermPicker` popover (reuses `RelationshipPicker` search pattern)
- Wire into `Graph.tsx`: state, handler, picker rendering, graph refresh after link
- Test: right-click table → link to term → DEFINES edge appears on graph

### Step 7: Polish
- Keyboard shortcuts (E to edit, Escape to cancel, Ctrl+S to save)
- Toast notifications for success/error feedback
- Loading states and skeleton animations

---

## 11. Testing Strategy

### 11.1 Unit Tests (vitest)

```
ui/src/test/
  ontology-api.test.ts          # API client function tests (mock axios)
  GlossaryTreeNav.test.tsx      # Tree rendering, expand/collapse, create buttons
  TermDetail.test.tsx            # View mode, edit mode, save, cancel
  CreateGlossaryModal.test.tsx   # Form validation, slugify, submit
  SyncPanel.test.tsx             # Config display, push flow, history
  SyncStatusBadge.test.tsx       # Color mapping
```

### 11.2 E2E Tests (Playwright)

Add to `tests/e2e/`:
```
test_glossary_editor_e2e.py     # Full create→edit→delete flow through UI
test_glossary_sync_e2e.py       # Sync panel display and push (mocked Dataplex)
```

### 11.3 Key Test Scenarios

**Tree Nav:**
- Loads glossaries on mount
- Expanding a glossary loads categories and terms
- Terms grouped under correct categories
- Create glossary button opens modal
- Sync status dots render correct colors

**Term Editor:**
- Clicking Edit enables form fields
- Save calls updateTerm with correct payload
- Cancel reverts to view mode without API call
- Version conflict (409) shows toast
- Delete shows confirmation, then calls deleteTerm

**Create Modals:**
- Auto-slug generation from display name
- Manual ID override
- Validation prevents submit with invalid ID
- Successful create triggers tree refresh

**Graph — Link to Glossary Term:**
- Context menu shows "Link to Glossary Term..." item
- Clicking opens picker popover at correct position
- Type-ahead search filters glossary terms
- Selecting a term calls `addDefinitionLink(termId, nodeId)`
- Graph refreshes to show new DEFINES edge
- New glossary term node appears if not already on graph (diamond shape, semantic layer)
- Picker closes on Escape or click-outside
- Error toast shown on API failure

**Sync Panel:**
- Shows "Not configured" when sync config returns 503
- Displays glossary mapping from config
- Push button calls pushSync and shows report
- Run history table loads and displays

---

## 12. Migration Notes

### 12.1 Glossary API Transition

The existing `ui/src/api/glossary.ts` calls the **graph traversal** glossary endpoints (`/glossary/...`), which read from the graph entities created by the Dataplex extractor. The new `ontology.ts` calls the **ontology editor** endpoints (`/ontology/...`), which read from the dedicated `GLOSSARY_TERM` / `GLOSSARY_CATEGORY` / `GLOSSARY` nodes created by the editor.

These are **different data sources** in Neo4j:
- `/glossary/...` — reads generic `Entity` nodes with `entity_type=glossary_term`
- `/ontology/...` — reads `GLOSSARY_TERM` nodes with structured fields

The enhanced tree nav will use `ontology.ts` exclusively. The old `glossary.ts` remains available for other consumers (e.g., context assembly references the traversal API).

### 12.2 Backward Compatibility

- No route changes — `/glossary` still works
- No nav changes — same sidebar item
- Old `glossary.ts` not deleted (other components may use it)
- `TermDetail` and `GlossaryTreeNav` will use ontology API but fall back to graph API if ontology returns empty (for glossaries that were imported but not yet in the editor)

---

## 13. Design Tokens

Stick to existing CSS variables and Tailwind classes. No new design system tokens. Key patterns:

```css
/* Backgrounds */
var(--bg-surface)    /* sidebar */
var(--bg-card)       /* cards, hover states */
var(--bg-primary)    /* primary buttons */

/* Text */
var(--text-primary)  /* headings */
var(--text-secondary) /* body text */
var(--text-muted)    /* labels, placeholders */

/* Borders */
var(--border)        /* default borders */

/* Interactive */
.rounded .border .hover:bg-[var(--bg-card)]  /* standard interactive pattern */
```

Modal backdrop: `bg-black/50` with `backdrop-blur-sm`. Modal panel: `bg-[var(--bg-surface)]` with `rounded-lg shadow-xl`.
