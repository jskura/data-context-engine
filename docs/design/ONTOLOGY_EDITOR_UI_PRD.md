# Ontology Editor UI — Product Requirements Document

**Status:** Draft
**Date:** 2026-03-24
**Scope:** Extend `/glossary` page from read-only browser to full CRUD editor + Dataplex sync panel
**Dependencies:** `knowledge_extraction/api/routers/ontology.py` (20+ endpoints, all implemented), Dataplex sync engine (Phase 1 complete)

---

## 1. Executive Summary

Convert the existing read-only Glossary page (`/glossary`) into a full ontology editor. The backend CRUD API (20+ endpoints) has been implemented since January 2026, but the UI has remained a read-only term browser. This phase adds create/edit/delete capabilities for glossaries, categories, and terms — plus a Dataplex sync panel to push approved terms to Google Cloud.

**Non-goals:**
- No new page or route — we extend `/glossary` in place
- No rich text editor for `overview` fields (plain textarea is sufficient for MVP)
- No drag-and-drop category reordering (use move-to-parent modal instead)
- No bulk import UI (use CLI or API directly)

---

## 2. Problem Statement

Users can browse glossary terms in the UI but must use the API directly (curl/Postman) to create or edit anything. This creates friction for:
- **Data stewards** defining business terms and categories
- **Analysts** adding synonyms or linking terms to data assets
- **Platform admins** pushing curated ontologies to Dataplex

The backend is ready — we need a UI surface.

---

## 3. User Journeys

### 3.1 Create a Glossary + First Terms

1. User clicks **"+ New Glossary"** button in tree nav header
2. Modal opens: ID (auto-slugified from display name), display name, description
3. User submits → glossary appears in tree
4. User clicks **"+ Category"** button next to the glossary → creates "Finance" category
5. User clicks **"+ Term"** button next to the category → creates "Revenue" term with definition
6. Term appears in tree under the category

### 3.2 Edit a Term's Definition and Add Synonyms

1. User selects a term in tree → detail panel shows on right
2. User clicks **"Edit"** button → fields become editable inline
3. User updates description, adds abbreviation "CLV"
4. User clicks **"+ Synonym"** → type-ahead picker shows existing terms → selects "Customer Lifetime Value"
5. User clicks **"Save"** → term updated, `sync_status` transitions to `modified`

### 3.3 Link a Term to a Data Asset

1. User views a term → scrolls to "Linked Assets" section
2. Clicks **"+ Link Asset"** → search input for entity canonical IDs
3. Types "dim_customers" → autocomplete shows matching tables from graph
4. Selects → DEFINES relationship created

### 3.4 Link a Term to an Asset from the Graph

1. User is exploring the knowledge graph on the **Graph** page
2. User right-clicks a table node (e.g., `dim_customers`) → context menu appears
3. User clicks **"Link to Glossary Term..."**
4. A popover/picker appears listing glossary terms (type-ahead search)
5. User selects "Customer" → DEFINES relationship created (term → table)
6. Graph re-renders showing the new DEFINES edge between the glossary term and the table
7. If the glossary term node is not currently on the graph, it is added as a new diamond node

### 3.5 Push to Dataplex

1. User switches to **"Sync"** tab (top-level tab next to "Editor")
2. Sees sync status summary: X approved, Y modified, Z synced
3. Clicks **"Push to Dataplex"** → confirmation dialog
4. Progress: terms/categories syncing, relationship linking
5. Report shown: created/updated/failed counts, error details for failures

### 3.6 Export Glossary

1. User right-clicks glossary name in tree → "Export..."
2. Modal: format selector (YAML, Dataplex NDJSON, SKOS RDF), format-specific options
3. User selects format → download starts

---

## 4. Information Architecture

### 4.1 Page Layout

The `/glossary` page keeps its current 2-column layout but adds tabs and editing controls:

```
┌─────────────────────────────────────────────────────────────┐
│  [Editor]  [Sync]                            (top-level tabs)
├──────────────┬──────────────────────────────────────────────┤
│  Tree Nav    │  Detail / Edit Panel                        │
│  ──────────  │  ────────────────                           │
│  [+ Glossary]│  Term: "Revenue"                [Edit][Del] │
│              │                                             │
│  ▸ SaaS GL   │  Display Name: Annual Recurring Revenue    │
│    ▸ Finance │  Abbreviation: ARR                         │
│      Revenue │  Description: ...                          │
│      Cost    │  Overview: ...                             │
│      MRR     │                                             │
│    ▸ Product │  Synonyms: [CLV] [LTV]         [+ Synonym] │
│      Users   │  Related: [MRR] [Churn]        [+ Related] │
│  ▸ Other GL  │  Linked Assets: [dim_revenue]  [+ Link]    │
│              │                                             │
│  [+ Cat]     │  Sync Status: ● modified                   │
│  [+ Term]    │  Last synced: 2026-03-20 14:30             │
├──────────────┴──────────────────────────────────────────────┤
│                                                             │
│  [Sync Tab]                                                │
│  Status: 12 approved, 3 modified, 45 synced               │
│  [Push to Dataplex]  [View History]                        │
│  Last run: 2026-03-20 — success (15 created, 2 updated)   │
└─────────────────────────────────────────────────────────────┘
```

### 4.2 Top-Level Tabs

| Tab | Content |
|-----|---------|
| **Editor** | Tree nav (left) + detail/edit panel (right) — the main editing experience |
| **Sync** | Dataplex sync status, push button, run history table |

### 4.3 Tree Nav Enhancements

Current tree: glossaries → expand → terms (flat list).

Enhanced tree:
- **Header actions**: "+ New Glossary" button
- **Glossary row**: expand/collapse, right-click context menu (rename, delete, export)
- **Category rows**: indented under glossary, expandable, context menu (rename, move, delete)
- **Term rows**: indented under category (or glossary root if uncategorized), click to view, context menu (delete)
- **Inline add buttons**: "+ Category" and "+ Term" buttons visible when a glossary is expanded
- **Sync status indicator**: colored dot on each term/category (green=synced, amber=modified, gray=pending, red=failed)

### 4.4 Detail Panel Modes

The right panel has two modes:

**View Mode** (default):
- Read-only display of term/category/glossary properties
- Relationship lists (synonyms, related, definitions)
- Edit/Delete buttons in header

**Edit Mode** (after clicking Edit):
- Inline form fields replace static text
- Save/Cancel buttons
- Validation errors shown inline
- Auto-slug ID generation for new entities (from display name)

---

## 5. Component Inventory

### 5.1 New Components

| Component | Purpose |
|-----------|---------|
| `GlossaryEditorPage` | Top-level page with Editor/Sync tabs (replaces current `Glossary.tsx`) |
| `TermEditor` | Inline edit form for term properties |
| `CategoryEditor` | Inline edit form for category properties |
| `GlossaryEditor` | Inline edit form for glossary properties |
| `CreateGlossaryModal` | Modal for creating a new glossary |
| `CreateCategoryModal` | Modal for creating a new category |
| `CreateTermModal` | Modal for creating a new term |
| `RelationshipPicker` | Type-ahead search for adding synonyms/related terms |
| `AssetLinker` | Search + link data assets (DEFINES relationships) |
| `SyncPanel` | Dataplex sync status, push button, run history |
| `SyncStatusBadge` | Colored dot + label for sync_status |
| `ExportModal` | Format selector + options for glossary export |
| `ContextMenu` | Right-click context menu (reusable) |
| `ConfirmDialog` | Confirmation dialog for destructive actions |

### 5.2 Modified Components

| Component | Changes |
|-----------|---------|
| `GlossaryTreeNav` | Add create buttons, category nesting, sync status dots, context menus |
| `TermDetail` | Add Edit/Delete buttons, toggle between view/edit mode |
| `GraphContextMenu` | Add "Link to Glossary Term..." menu item |
| `Graph.tsx` | Add state + handler for glossary link picker, refresh graph on link creation |

### 5.3 New API Service

`ui/src/api/ontology.ts` — wraps all `/api/v1/ontology/*` endpoints:

```typescript
// Glossary CRUD
createGlossary(data): Promise<Glossary>
updateGlossary(id, data): Promise<Glossary>
deleteGlossary(id): Promise<void>

// Category CRUD
createCategory(glossaryId, data): Promise<Category>
updateCategory(id, data): Promise<Category>
deleteCategory(id): Promise<void>
moveCategory(id, newParentId): Promise<Category>

// Term CRUD
createTerm(glossaryId, data): Promise<Term>
updateTerm(id, data): Promise<Term>
deleteTerm(id): Promise<void>

// Relationships
addSynonym(termId, targetId): Promise<void>
removeSynonym(termId, targetId): Promise<void>
addRelatedTerm(termId, targetId): Promise<void>
removeRelatedTerm(termId, targetId): Promise<void>
addDefinitionLink(termId, assetId): Promise<void>
removeDefinitionLink(termId, assetId): Promise<void>

// Ontology list endpoints (for editor tree)
listGlossaries(): Promise<PaginatedGlossaries>
listCategories(glossaryId): Promise<PaginatedCategories>
listTerms(glossaryId, categoryId?): Promise<PaginatedTerms>
getGlossary(id): Promise<Glossary>
getCategory(id): Promise<Category>
getTerm(id): Promise<Term>

// Export
listExporters(): Promise<ExporterInfo[]>
exportGlossary(glossaryId, format, options): Promise<Blob>

// Sync
getSyncConfig(): Promise<SyncConfig>
getSyncHealth(): Promise<SyncHealth>
pushSync(glossaryId, force?, includeRelationships?): Promise<SyncReport>
getSyncRuns(glossaryId): Promise<SyncRun[]>
```

---

## 6. Interaction Details

### 6.1 Auto-Slug ID Generation

When the user types a display name in a create modal, the ID field auto-generates:
- "Annual Recurring Revenue" → `annual-recurring-revenue`
- Lowercase, replace spaces/special chars with hyphens, strip leading/trailing hyphens
- User can override the auto-generated ID before submitting

### 6.2 Optimistic Locking

All update operations send `expected_version`. If the backend returns 409 (version conflict), show a toast: "This item was modified by another user. Please refresh and try again."

### 6.3 Inline Editing vs. Modals

- **Create** operations use modals (need multiple required fields)
- **Edit** operations use inline forms (replace static text with input fields)
- **Delete** operations show a confirmation dialog
- **Relationship add** uses a popover with type-ahead search

### 6.4 Tree Refresh Strategy

After any mutation (create/update/delete):
- Refresh the affected subtree (not the entire tree)
- If a term was created, auto-select it in the tree
- If a term was deleted, clear the detail panel

### 6.5 Graph Context Menu — "Link to Glossary Term"

Available on right-click for **any entity node** on the Graph page (not just tables).

**Flow:**
1. Right-click node → context menu shows existing items + new **"Link to Glossary Term..."**
2. Click → context menu closes, a floating picker appears near the node position
3. Picker: text input with type-ahead search across all glossary terms (via `listTerms`)
4. User selects a term → API call: `addDefinitionLink(termId, nodeCanonicalId)`
5. On success:
   - If the term node is already on the graph: add a DEFINES edge
   - If not: add the term as a new diamond node + the DEFINES edge
   - Show success toast
6. On error: show error toast, picker stays open

**Picker component:** Reuses `RelationshipPicker` from the editor (same search-and-select pattern), but rendered as an absolutely-positioned popover on the Graph page instead of inside the editor panel.

**Edge case — which glossary?** The picker searches across all glossaries. The term's `glossary_id` determines where the DEFINES relationship is stored. No glossary selection needed from the user.

### 6.6 Keyboard Shortcuts

| Shortcut | Action |
|----------|--------|
| `E` | Enter edit mode (when a term/category is selected) |
| `Escape` | Cancel edit mode / close modal |
| `Ctrl+S` | Save current edit |
| `Delete` | Open delete confirmation (when selected) |
| `N` | Open create term modal (when a glossary/category is selected) |

---

## 7. Dataplex Sync Panel

The Sync tab shows:

### 7.1 Status Summary

```
┌─────────────────────────────────────────────┐
│  Sync Status for: SaaS Analytics Glossary   │
│                                             │
│  ● 12 Approved (ready to push)             │
│  ● 3 Modified (need re-sync)               │
│  ● 45 Synced (up to date)                  │
│  ● 2 Failed (see errors below)             │
│  ○ 5 Pending (awaiting approval)           │
│                                             │
│  [Push to Dataplex]  [Force Push All]       │
│                                             │
│  ☑ Include relationships (synonyms, etc.)   │
└─────────────────────────────────────────────┘
```

### 7.2 Run History Table

| Column | Description |
|--------|-------------|
| Run ID | UUID (truncated) |
| Started | Timestamp |
| Duration | Seconds |
| Status | success / partial / failed |
| Terms Created | Count |
| Terms Updated | Count |
| Failed | Count (expandable for error details) |

### 7.3 Sync Config Display

Read-only display of configured sync settings:
- Project ID, location, auth method
- Glossary mapping (editor ID → Dataplex ID)
- "Not configured" state with instructions if `sync.dataplex` not in plugins.yaml

---

## 8. Error Handling

| Scenario | UX |
|----------|-----|
| Validation error (400) | Inline error messages on form fields |
| Not found (404) | Toast notification + clear detail panel |
| Version conflict (409) | Toast: "Modified by another user. Refresh to see changes." |
| Duplicate (409) | Inline error: "An item with this ID already exists" |
| Sync not configured (503) | Sync tab shows "Not configured" state with setup instructions |
| Sync push failure | Report with per-item error details |
| Network error | Toast: "Connection error. Check API server." |

---

## 9. Phasing

### Phase A: Core CRUD (this implementation)
- New `ontology.ts` API service
- Enhanced tree nav with categories, create/delete buttons, sync status dots
- Term/category/glossary inline editing
- Create modals for glossary, category, term
- Delete with confirmation
- Relationship management (synonym, related, definition link)
- Sync panel (status, push, history)

### Phase B: Polish (future)
- Export modal with format-specific options
- Drag-and-drop category reordering
- Bulk term import (CSV/YAML upload)
- Approval workflow UI (approve/reject buttons for pending terms)
- Keyboard-driven navigation in tree

---

## 10. Acceptance Criteria

1. User can create a glossary with ID, display name, and description
2. User can create categories (nested up to 3 levels) within a glossary
3. User can create terms with required definition, optional abbreviation/overview/category
4. User can edit any field on a glossary, category, or term inline
5. User can delete glossaries, categories, and terms with confirmation
6. User can add/remove synonym relationships between terms
7. User can add/remove related-term relationships
8. User can link/unlink terms to data assets
9. Tree nav shows categories nested under glossaries, terms nested under categories
10. Sync status dots visible on each term/category
11. Sync tab shows status summary, push button, and run history
12. Push to Dataplex works through the UI with real-time feedback
13. Validation errors display inline on form fields
14. Version conflicts handled gracefully with user notification
