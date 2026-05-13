# SQL Assistant: Reactive Real-Time Redesign

**Status:** Archived — outside strategic focus (see CLAUDE.md guardrail)
**Date:** 2026-02-09
**Author:** Claude Code
**Scope:** UI-only redesign of `ui/src/pages/DemoSqlAssistant.tsx` and child components

---

## 1. Problem Statement

The current SQL Assistant is a **post-factum analysis tool**: the user writes SQL, clicks "Analyze," and reviews results hidden across 5 tabs. This creates three friction points:

1. **Delayed feedback** -- Recommendations arrive only after an explicit action, not while thinking.
2. **Hidden insights** -- Tabbed layout means 4 of 5 recommendation categories are invisible at any time. Users miss security warnings because they're looking at the Tables tab.
3. **No typing assistance** -- The editor offers syntax highlighting but no schema-aware autocomplete. Users must already know table and column names.

The SQL Assistant should feel like a **co-pilot that reacts as you type**, not a linter you run after the fact.

---

## 2. Design Goals

| # | Goal | Measure |
|---|------|---------|
| G1 | Recommendations appear within 500ms of the user pausing | Debounce timer + API p95 latency |
| G2 | All recommendation categories visible simultaneously | Zero tabs; stacked vertical layout |
| G3 | Schema autocomplete for tables and columns | Popup appears on `FROM`, `JOIN`, `.` triggers |
| G4 | Click-to-expand cards with explicit Apply button; double-click as optional shortcut | Interaction tracking via reasoning events |
| G5 | Applied recommendations produce valid, runnable SQL with preview before commit | All insertions go through a query rewrite engine with undo support |

---

## 3. Architecture Overview

```
+-----------------------------------------------------+
|                   SQL Assistant Page                  |
+----------------------------+------------------------+
|                            |                        |
|   SQL Editor (left)        |  Recommendation        |
|   - Schema autocomplete    |  Stack (right)         |
|   - Inline warnings        |  - Tables section      |
|   - Cursor-aware context   |  - Joins section       |
|                            |  - Security section    |
|                            |  - Performance section |
|                            |  - Terms section       |
+----------------------------+------------------------+
         |                             ^
         |  (debounced onChange)        |  (stacked, all visible)
         v                             |
    ReactiveAnalysisEngine ------> RecommendationStack
         |
         |  POST /sql-assistant/analyze
         v
    Backend (unchanged)
```

### 3.1 Key Principle: Backend Unchanged

All changes are **UI-only**. The existing `/sql-assistant/analyze` endpoint already supports:
- Selective component inclusion (`include` array)
- Cursor position (`cursor_position` field)
- Role-based personalization (`user_role`)
- Individual endpoints for lightweight calls (`/suggest/tables`, `/suggest/joins`)

No backend modifications are required for Phase 1.

---

## 4. Feature Specifications

### 4.1 Reactive Analysis Engine

**Current:** User clicks "Analyze" button to trigger a single full analysis call.

**New:** Analysis fires automatically on every SQL change, debounced to avoid API flooding.

#### Behavior

1. User types or edits SQL.
2. After **300ms of inactivity** (debounce), the `ReactiveAnalysisEngine` fires.
3. The engine calls `POST /sql-assistant/analyze` with all components enabled.
4. While a request is in-flight, new keystrokes **cancel the pending request** (via `AbortController`) and restart the debounce timer.
5. A subtle loading indicator (thin progress bar or pulsing dot) shows analysis is in progress. No full-screen spinner.
6. Results stream into the `RecommendationStack` as they arrive.

#### Debounce Strategy

```
Keystroke → reset 300ms timer
           → if timer fires:
               → abort any in-flight request
               → fire new /analyze request
               → on response: update RecommendationStack
```

**Why 300ms?** Fast enough to feel reactive (under the 500ms target including network round-trip), slow enough to avoid flooding the API during rapid typing. Hardcoded as a constant (not user-configurable in Phase 1). Concurrency model: **cancel-and-replace** -- only 1 in-flight request at a time. New keystrokes abort the pending request via `AbortController`.

#### Tiered Analysis (Latency Mitigation)

Backend p95 latency under reactive load is unknown. The orchestrator runs 5 components in parallel against Neo4j -- under load this could push total time past 1 second. To mitigate:

**Fast tier (300ms debounce):** `tables` + `joins` only. These are the most immediately actionable and typically the fastest backend operations.

**Full tier (800ms debounce):** All 5 components (`tables`, `joins`, `security`, `performance`, `disambiguation`). Fires only when the user pauses for longer. Results from the fast tier persist while the full tier is loading.

**Stale-while-revalidate:** Previous results always remain visible while new analysis is in-flight. The user never sees a blank panel.

This two-tier approach means the most useful suggestions (tables and joins) appear within ~500ms, while heavier analysis (security scanning, performance analysis, disambiguation) arrives shortly after.

#### Error Handling

- Network errors: show a small inline toast, keep the last successful results visible.
- API errors: display inline, do not clear previous recommendations.
- Timeout (>3s): cancel and show "Analysis timed out" badge. 3 seconds is the hard limit -- if analysis takes longer, something is wrong.

### 4.2 Stacked Recommendation Layout

**Current:** 5 tabs (Tables, Joins, Security, Performance, Terms) -- only one visible at a time.

**New:** All categories stacked vertically in a scrollable right panel, always visible.

#### Layout Structure

```
+------------------------------------------+
| RECOMMENDATION PANEL (right column)      |
|                                          |
| [!] Security Warnings (2)         [^]   |  <- collapsible, red accent
| +--------------------------------------+ |
| | PII: email column exposed            | |
| | PII: phone column exposed            | |
| +--------------------------------------+ |
|                                          |
| [+] Table Suggestions (3)         [^]   |  <- collapsible, blue accent
| +--------------------------------------+ |
| | fct_mrr (0.92)              [Add]    | |
| | dim_customers (0.85)        [Add]    | |
| | dim_accounts (0.71)         [Add]    | |
| +--------------------------------------+ |
|                                          |
| [~] Join Paths (1)               [^]   |  <- collapsible, purple accent
| +--------------------------------------+ |
| | fct_mrr → dim_customers (FK)         | |
| +--------------------------------------+ |
|                                          |
| [⚡] Performance (1)              [^]   |  <- collapsible, amber accent
| +--------------------------------------+ |
| | Full scan on fct_mrr (1.2M rows)     | |
| +--------------------------------------+ |
|                                          |
| [?] Term Disambiguation (1)      [^]   |  <- collapsible, teal accent
| +--------------------------------------+ |
| | "revenue" → 3 interpretations        | |
| +--------------------------------------+ |
+------------------------------------------+
```

#### Section Ordering (Priority-Based)

Sections are ordered by **urgency**, not alphabetically:

1. **Security Warnings** (red) -- always first if present; safety is non-negotiable
2. **Table Suggestions** (blue) -- most frequently actionable
3. **Join Paths** (purple) -- relevant when tables are already referenced
4. **Performance Warnings** (amber) -- important but not blocking
5. **Term Disambiguation** (teal) -- contextual, less urgent

Empty sections are **hidden entirely** (not shown as "No results"). This keeps the panel clean.

#### Collapse/Expand Behavior

- Each section has a collapse chevron on the right.
- Sections **default to expanded** when they have results.
- Users can collapse sections they don't care about; state persists for the session (React state, not localStorage).
- When a section goes from 0 to N results (new recommendations appear), it **auto-expands with a subtle border-left highlight pulse** (CSS `@keyframes`, 1 cycle, 0.5s) to draw attention. No slide-in animations -- they cause layout shift.

#### Component Filtering (Replacing AnalysisControls)

The old `AnalysisControls` component let users disable specific analysis categories. Collapsing a section in the new layout hides it visually but the backend still runs all components. For a future power-user optimization, a small settings gear icon in the panel header can let users disable specific components from the `include` array. Not needed for Phase 1 -- collapse/expand covers the use case.

### 4.3 Schema-Aware Autocomplete

**Current:** No autocomplete. The editor is a plain textarea with syntax highlighting.

**New:** Context-aware autocomplete popup that suggests tables and columns from the knowledge graph.

#### Trigger Points

| Trigger | What appears | Source |
|---------|-------------|--------|
| After `FROM ` | Table name suggestions | `/suggest/tables` with empty SQL fragment |
| After `JOIN ` | Table name suggestions | `/suggest/tables` filtered by co-occurrence |
| After `tablename.` | Column suggestions for that table | Cached schema from previous `/analyze` response |
| After `ON ` (in JOIN context) | Join condition suggestions | `/suggest/joins` for the two tables |
| Partial table/column name | Filtered list matching prefix | Client-side filter on cached schema |

#### Autocomplete UI

```
+-------------------------------------------+
|  SELECT c.|                               |
|         +----------------------------+    |
|         | customer_id    INT64       |    |
|         | name           STRING      |    |
|         | segment        STRING      |    |
|         | created_at     TIMESTAMP   |    |
|         | email          STRING [PII]|    |
|         +----------------------------+    |
+-------------------------------------------+
```

- **Popup** appears below the cursor, max 8 items visible, scrollable.
- Each item shows: `column_name`, `data_type`, and optional badges (`[PII]`, `[FK]`, `[PARTITION]`).
- **Keyboard navigation**: Arrow keys to navigate, Tab or Enter to accept, Escape to dismiss.
- **Fuzzy matching**: Typing `cust` matches `customer_id`, `customer_name`, etc.
- Popup dismisses on: Escape, clicking outside, or typing a space/comma/parenthesis.

#### Popup Positioning (Caret Tracking)

Accurate caret pixel positioning in a `<textarea>` is notoriously fragile across browsers and zoom levels. The popup must appear "near" the cursor, not necessarily pixel-perfect.

**Primary approach**: Use the `textarea-caret` npm package (~2KB). It creates a mirror `<div>` with identical font metrics and reads pixel offsets. Battle-tested in production by many projects.

**Fallback approach**: If caret tracking proves unreliable, position the popup at a **fixed location** relative to the editor (directly below the current line's baseline). Less precise but 100% reliable. The key insight: autocomplete doesn't need pixel-perfect positioning -- it just needs to be near the cursor.

#### Schema Cache

- On first analysis response, cache all table schemas returned in `table_suggestions[].relevant_columns`.
- On accepting a table suggestion, fetch full column list if not already cached.
- Cache is keyed by table name, cleared on session reset.
- Separate lightweight API call: `POST /sql-assistant/suggest/tables` with empty SQL to pre-populate the cache on page load.

### 4.4 Actionable Recommendations

**Current:** "Add" button next to table/join suggestions. Security warnings have "Apply" button.

**New:** Click-to-expand cards with explicit Apply buttons. Double-click on the card body as an optional keyboard-power-user shortcut.

#### Why Button-First, Not Double-Click-First

Double-click is unreliable on touch devices and trackpads. The 300ms gap between single and double-click events forces React to delay the expand action, creating a perceptible lag on every single click. Every modern IDE (VS Code, IntelliJ, DataGrip) uses explicit buttons for actions, not double-click. Double-click is retained as a **convenience shortcut** for keyboard-heavy users, but the `[Add]`/`[Apply]` button is the **canonical apply mechanism**.

#### Interaction Model

| Action | Behavior |
|--------|----------|
| **Single click** on card body | Expands/collapses the recommendation card in-place |
| **Click `[Add]`/`[Apply]` button** | Primary apply action -- shows preview, then applies to SQL |
| **Double-click** on card body | Shortcut for the Apply button (convenience, not primary) |

#### Expanded Card (Single Click)

When a recommendation card is clicked once, it expands in-place to show full details **and a preview of the SQL change**. The preview shows what the query will look like after applying, so the user can verify before committing.

**Table Suggestion (expanded):**
```
+--------------------------------------------------+
| fct_mrr                              0.92  [Add] |
|                                                  |
| Why: Name match, co-queried with dim_customers   |
|                                                  |
| Columns:                                         |
|   customer_id  INT64     (FK → dim_customers)    |
|   mrr_amount   FLOAT64                           |
|   period_start DATE      (PARTITION)             |
|   period_end   DATE                              |
|   is_active    BOOLEAN                           |
|   ... +12 more                                   |
|                                                  |
| Usage: 847 queries/month  |  Quality: 0.94      |
| Tags: FINANCE, REVENUE, CORE_METRIC             |
+--------------------------------------------------+
```

**Security Warning (expanded with preview diff):**
```
+--------------------------------------------------+
| [!] PII: email column exposed           [Apply]  |
|                                                   |
| Table: fct_customer_health                        |
| Column: email (PII_EMAIL)                         |
| Severity: HIGH                                    |
|                                                   |
| This column contains personally identifiable      |
| email addresses. Consider masking or filtering.   |
|                                                   |
| Preview:                                          |
|  - SELECT email FROM fct_customer_health          |
|  + SELECT REGEXP_REPLACE(email,                   |
|  +   r'(.).*@', r'\1***@') AS email              |
|  +   FROM fct_customer_health                     |
+--------------------------------------------------+
```

**Join Path (expanded):**
```
+--------------------------------------------------+
| fct_mrr → dim_customers         0.95 FK   [Add]  |
|                                                   |
| JOIN dim_customers c                              |
|   ON fct_mrr.customer_id = c.customer_id          |
|                                                   |
| Source: Foreign key relationship                   |
| Path: fct_mrr.customer_id → dim_customers.id      |
| Cardinality: many-to-one                          |
+--------------------------------------------------+
```

#### Apply Behavior

Clicking the `[Add]`/`[Apply]` button triggers the Query Rewrite Engine (section 4.5). The specific behavior per type:

| Type | Apply action |
|------|-------------|
| **Table** | Inserts `FROM table` or `JOIN table` at appropriate position |
| **Join** | Inserts full `JOIN ... ON ...` clause after the relevant FROM/JOIN |
| **Security** | Replaces the column reference with the auto-fix expression |
| **Performance** | Inserts a `WHERE` filter or replaces `SELECT *` (where applicable) |
| **Term** | Replaces the ambiguous term with the selected interpretation's SQL expression |

After applying, the recommendation card shows a brief "Applied" checkmark animation, then becomes muted/disabled for 5 seconds (to prevent the re-analysis from immediately resurfacing the same suggestion).

#### Applied Item Suppression

When a recommendation is applied, its entity ID is tracked in a `Set<string>` with a 5-second TTL. While suppressed, if re-analysis returns the same entity, it is filtered out of the recommendation stack. This prevents the jarring UX of an applied suggestion reappearing immediately after the SQL changes.

### 4.5 Query Rewrite Engine (Client-Side)

A client-side module that intelligently inserts recommendations into the SQL query without breaking syntax.

#### Rewrite Rules

**Rule 1: Table Insertion**
```
Input:  "SELECT * FROM fct_mrr"
Action: Accept table suggestion "dim_customers"
Output: "SELECT * FROM fct_mrr\nJOIN dim_customers"
```
- If no `FROM` clause exists, insert `FROM table`.
- If `FROM` exists, insert `JOIN table` after the last `FROM`/`JOIN` clause.
- If the table already appears in the query, no-op (show toast: "Table already in query").

**Rule 2: Join Insertion**
```
Input:  "SELECT * FROM fct_mrr\nJOIN dim_customers"
Action: Accept join suggestion (fct_mrr → dim_customers via customer_id)
Output: "SELECT * FROM fct_mrr\nJOIN dim_customers ON fct_mrr.customer_id = dim_customers.customer_id"
```
- Find the JOIN clause for the right table.
- If it has no `ON` condition, append the condition.
- If it already has an `ON` condition, append with `AND`.

**Rule 3: Column Security Fix**
```
Input:  "SELECT email FROM fct_customer_health"
Action: Apply security fix for "email"
Output: "SELECT REGEXP_REPLACE(email, r'(.).*@', r'\\1***@') AS email FROM fct_customer_health"
```
- Replace the column reference with the auto-fix SQL.
- Preserve alias if one exists.
- If no auto-fix available, no-op.

**Rule 4: Performance Fix**
```
Input:  "SELECT * FROM fct_mrr"
Action: Apply "avoid SELECT *" suggestion
Output: "SELECT customer_id, mrr_amount, period_start FROM fct_mrr"
```
- Replace `*` with the table's most commonly used columns (from schema cache).

**Rule 5: Term Replacement**
```
Input:  "SELECT revenue FROM ..."
Action: Accept "revenue = SUM(mrr_amount)" interpretation
Output: "SELECT SUM(mrr_amount) AS revenue FROM ..."
```
- Replace the ambiguous term inline with the selected interpretation's SQL expression.
- Add alias with original term name for readability.

#### Preview Before Apply

Every rewrite function has a **preview mode** that returns the proposed new SQL without modifying state. The expanded card shows the preview diff (old line struck through, new line highlighted) so the user can verify before committing. This is critical because the regex-based rewriter can produce incorrect SQL in edge cases (see Known Limitations below).

#### Undo Support

The textarea's native Ctrl+Z undo stack is replaced on each `setState`, so it doesn't work across programmatic rewrites. The page maintains an explicit **undo history** (`string[]`) that records the SQL before each rewrite. Ctrl+Z pops the most recent entry. This gives whole-rewrite-level undo (not character-level), which matches user expectations when an action button modified their query.

#### Known Limitations (Flat Query Only)

The rewriter operates on raw strings with regex. SQL is not a regular language. The following patterns **will produce incorrect results**:

1. **Subqueries**: `SELECT * FROM (SELECT * FROM foo WHERE 1=1) sub WHERE bar` -- `findLastFromJoinEnd` will match the inner `WHERE`, not the outer one.
2. **CTEs**: `WITH cte AS (SELECT ... WHERE ...) SELECT * FROM cte` -- inner keywords confuse position detection.
3. **String literals containing keywords**: `WHERE name = 'FROM WHERE'` -- regex doesn't exclude quoted strings.

**Phase 1 accepts these limitations.** The target is flat, single-level queries (which represent the vast majority of analyst SQL). The preview step catches cases where the rewriter produces something wrong -- the user simply doesn't click Apply.

**Future improvement (Phase 2+)**: Use the backend's `SqlParseResult` (which returns `IncompleteClause` with exact `position` fields) to identify insertion points instead of regex. The backend already has a proper SQL parser -- the frontend should leverage it.

#### Rewrite Safety

- All rewrites operate on the raw SQL string.
- Before applying, validate the rewrite wouldn't duplicate existing content.
- After applying, **re-trigger the reactive analysis** (debounced) so recommendations update.

### 4.6 Inline Editor Annotations

In addition to the recommendation panel, the editor itself shows lightweight inline signals.

#### Annotation Types

| Annotation | Visual | Trigger |
|-----------|--------|---------|
| **PII Warning** | Red wavy underline on column name | Security warning with severity HIGH |
| **Unknown Table** | Orange dashed underline | Table not found in knowledge graph |
| **Ambiguous Term** | Teal dotted underline | Term has multiple interpretations |

Annotations are **hover-only** -- hovering shows a tooltip with the details. Clicking the annotation scrolls the recommendation panel to the relevant card.

This is a **Phase 2 enhancement** -- not required for initial launch but mentioned here for completeness.

---

## 5. Interaction Flow (End-to-End)

### Scenario: User writes a revenue query

```
1. User opens SQL Assistant page
   → Schema cache pre-populates (silent background call)
   → Recommendation panel shows empty state: "Start typing to see suggestions"

2. User types: "SELECT "
   → Debounce timer starts (300ms)
   → Timer fires → /analyze called with "SELECT "
   → Response: no meaningful recommendations yet
   → Panel stays in empty state

3. User types: "SUM(revenue), "
   → Fast-tier debounce (300ms) fires → /analyze with tables+joins
   → Full-tier debounce (800ms) fires → /analyze with all components
   → Response: disambiguation for "revenue" (3 interpretations)
   → Terms section appears with 3 options
   → User clicks "Net MRR" → card expands showing preview diff
   → User clicks [Apply] → "revenue" replaced with "SUM(mrr_amount) AS revenue"
   → Pre-rewrite SQL pushed onto undo stack
   → Reactive analysis re-triggers

4. User types: "FROM "
   → Autocomplete popup appears with table suggestions
   → User types "fct" → popup filters to "fct_mrr", "fct_customer_health", ...
   → User presses Tab on "fct_mrr" → "fct_mrr" inserted
   → Popup dismisses

5. SQL is now: "SELECT SUM(mrr_amount) AS revenue FROM fct_mrr"
   → Analysis returns:
     - Tables: dim_customers (0.92), dim_accounts (0.85)
     - Joins: fct_mrr → dim_customers via customer_id (FK, 0.95)
     - Performance: "Consider adding WHERE period_start filter (partition key)"
   → All three sections appear stacked in the panel

6. User clicks the join suggestion → card expands with preview
   → User clicks [Add] → SQL becomes: "SELECT SUM(mrr_amount) AS revenue FROM fct_mrr\nJOIN dim_customers ON fct_mrr.customer_id = dim_customers.customer_id"
   → Join card shows "Applied" checkmark, suppressed for 5s
   → Analysis re-triggers, join section updates

7. User continues building the query with full assistance...
```

---

## 6. Component Architecture

### New Components

| Component | Location | Responsibility |
|-----------|----------|---------------|
| `ReactiveAnalysisEngine` | `ui/src/hooks/useReactiveAnalysis.ts` | Debounced analysis, abort control, caching |
| `RecommendationStack` | `ui/src/components/demos/sql-assistant/RecommendationStack.tsx` | Stacked vertical layout for all categories |
| `RecommendationCard` (per type) | `ui/src/components/demos/sql-assistant/cards/*.tsx` | Expandable card with preview diff and Apply button |
| `SchemaAutocomplete` | `ui/src/components/demos/sql-assistant/SchemaAutocomplete.tsx` | Popup overlay with keyboard nav |
| `QueryRewriter` | `ui/src/lib/queryRewriter.ts` | SQL rewrite rules (pure functions, no React) |
| `SchemaCache` | `ui/src/lib/schemaCache.ts` | In-memory table/column cache |

### Modified Components

| Component | Changes |
|-----------|---------|
| `DemoSqlAssistant.tsx` | Remove tabs, "Analyze" button, `AnalysisControls`. Wire up reactive engine. |
| `SqlEditor.tsx` | Add autocomplete popup integration, cursor position tracking, inline annotations (Phase 2). |

### Removed Components

| Component | Reason |
|-----------|--------|
| `AnalysisControls.tsx` | No more manual "Analyze" button; analysis is automatic. Component checkboxes replaced by section collapse in the stack. |

### Existing Components (Reused)

| Component | Changes |
|-----------|---------|
| `TableSuggestions.tsx` | Logic moves to `cards/TableCard.tsx`; add expand/collapse, preview diff, Apply button. |
| `JoinSuggestions.tsx` | Logic moves to `cards/JoinCard.tsx`; same pattern. |
| `SecurityWarnings.tsx` | Logic moves to `cards/SecurityCard.tsx`; add before/after preview diff. |
| `PerformanceWarnings.tsx` | Logic moves to `cards/PerformanceCard.tsx`; add Apply where applicable. |
| `DisambiguationPanel.tsx` | Logic moves to `cards/TermCard.tsx`; interpretation selection triggers rewrite. |

---

## 7. API Usage Pattern

### Current (Click-to-Analyze)

```
User clicks "Analyze"
  → 1 POST /sql-assistant/analyze (all components)
  → Wait for response
  → Display in tabs
```

### New (Reactive)

```
User types (debounced 300ms)
  → 1 POST /sql-assistant/analyze (all components)
  → Display in stacked panel

User triggers autocomplete (FROM/JOIN/. context)
  → 1 POST /sql-assistant/suggest/tables (lightweight)
  → Display in popup

User accepts autocomplete
  → Update SQL → debounce → full analyze again
```

**API call volume estimate:** ~2-4 calls per minute during active typing (debounce prevents flooding). Comparable to modern IDE language servers.

---

## 8. Non-Goals (Explicitly Out of Scope)

1. **Backend changes** -- All existing endpoints are sufficient.
2. **WebSocket/SSE streaming** -- HTTP with debounce is sufficient for 500ms target. Can revisit if latency proves problematic.
3. **Monaco/CodeMirror migration** -- The custom editor is sufficient. Autocomplete can be overlaid without replacing the editor.
4. **Multi-cursor editing** -- Single cursor only.
5. **SQL formatting/beautification** -- Out of scope; users control their own formatting.
6. **Saved queries / history** -- Separate feature, not part of this redesign.

---

## 9. Success Criteria

| Metric | Target |
|--------|--------|
| Fast-tier (tables+joins) from keystroke to visible | < 500ms (p95) |
| Full-tier (all 5 components) from keystroke to visible | < 1200ms (p95) |
| Recommendation visibility (no hidden tabs) | 100% of categories visible simultaneously |
| Autocomplete trigger accuracy | Table/column suggestions appear at correct cursor contexts |
| Apply success rate | > 95% of Apply button clicks produce valid SQL (verified by preview) |
| User interaction increase | > 50% more recommendation accepts vs. current (tracked via reasoning events) |

---

## 10. Rollout Plan

### Phase 1: Core Reactivity (This PRD)
- Reactive analysis engine (tiered debounce + abort)
- Stacked recommendation layout (replace tabs)
- Click-to-expand cards with explicit Apply buttons + preview diff
- Query rewrite engine with undo stack
- Applied item suppression (5s TTL)

### Phase 2: Schema Autocomplete
- Autocomplete popup in SQL editor
- Schema cache with background pre-population
- Keyboard navigation in popup
- Fuzzy matching

### Phase 3: Inline Annotations
- PII underlines in editor
- Unknown table warnings
- Ambiguous term indicators
- Click-to-scroll linking between editor and recommendation panel

---

## 11. Resolved Decisions (from Critical Analysis)

| # | Question | Decision | Rationale |
|---|----------|----------|-----------|
| 1 | Debounce timing configurable? | **No.** Hardcode 300ms (fast tier) / 800ms (full tier). | Avoid premature complexity. Revisit if user feedback indicates it's wrong. |
| 2 | Max concurrent requests? | **1 (cancel-and-replace)** via `AbortController`. | Simplest model. Only the most recent SQL matters. Avoids out-of-order response bugs. |
| 3 | Recommendation animations? | **Subtle border-left highlight pulse** (CSS `@keyframes`, 1 cycle, 0.5s). No slide-in. | Slide-in causes layout shift which disrupts reading. |
| 4 | Section collapse persistence? | **Session-only** (React state). | No localStorage. Keep it simple. If a settings panel is added later, move prefs there. |
| 5 | Apply undo granularity? | **Whole rewrite as single undo unit.** Explicit undo stack (`string[]`), Ctrl+Z pops. | Textarea native undo breaks on `setState`. Whole-rewrite undo matches user mental model. |
| 6 | Double-click as primary apply? | **No.** Explicit `[Add]`/`[Apply]` button is primary. Double-click retained as convenience shortcut only. | Unreliable on trackpads/touch. 300ms single/double ambiguity adds lag. IDEs use buttons. |
| 7 | Autocomplete popup positioning? | **`textarea-caret` npm package**, falling back to fixed position below editor line. | Mirror-div technique is brittle alone. Package is battle-tested. Fixed position is 100% reliable fallback. |
