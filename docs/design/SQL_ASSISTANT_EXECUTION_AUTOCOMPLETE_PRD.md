# SQL Assistant: SQL Execution & Live Autocomplete

**Status:** Archived — outside strategic focus (see CLAUDE.md guardrail)
**Date:** 2026-03-31
**Author:** Claude Code
**Scope:** Backend execution endpoint + UI enhancements to SQL Assistant demo
**Parent PRD:** `docs/design/SQL_ASSISTANT_REACTIVE_PRD.md`

---

## 1. Problem Statement

The SQL Assistant currently helps users **write** SQL through reactive analysis, schema autocomplete, and recommendation cards. But two significant gaps remain:

1. **No execution capability** — Users write SQL in the editor but cannot run it. They must copy the query to BigQuery Console or another tool to see results. This breaks the feedback loop.
2. **Autocomplete is cache-dependent** — Table and column suggestions only appear after an analysis response populates the `SchemaCache`. On a fresh page load with an empty cache, autocomplete has nothing to suggest. Users must already know table names to start writing.

---

## 2. Design Goals

| # | Goal | Measure |
|---|------|---------|
| G1 | Execute SQL directly from the editor | Run button + Ctrl+Enter shortcut, results table below editor |
| G2 | Live table autocomplete from Graph API | All table names available immediately on page load via `/fast/tables/list` |
| G3 | Live column autocomplete from Graph API | Columns fetched on demand from `/fast/tables/search` + graph relationships |
| G4 | Cursor-following inline suggestions | Dropdown appears below cursor position, Tab to accept |
| G5 | Execution safety guards | Row limit (1000), timeout (30s), cost estimation before run |

---

## 3. Feature Specifications

### 3.1 SQL Execution

#### Backend: `POST /api/v1/nl2sql/execute`

A new endpoint on the NL2SQL service that executes SQL against BigQuery and returns results.

**Request:**
```json
{
  "sql": "SELECT segment, COUNT(*) FROM dim_customers GROUP BY 1",
  "project_id": "optional-override",
  "max_rows": 1000,
  "timeout_seconds": 30
}
```

**Response:**
```json
{
  "status": "success",
  "columns": [
    { "name": "segment", "type": "STRING" },
    { "name": "f0_", "type": "INT64" }
  ],
  "rows": [
    ["Enterprise", 142],
    ["SMB", 891],
    ["Mid-Market", 367]
  ],
  "total_rows": 3,
  "truncated": false,
  "bytes_processed": 1048576,
  "estimated_cost_usd": 0.000005,
  "execution_time_ms": 245,
  "warnings": []
}
```

**Error response:**
```json
{
  "status": "error",
  "error": "Syntax error in SQL query at [1:15]",
  "error_type": "SYNTAX"
}
```

**Safety guards:**
- `max_rows` capped at 1000 (server enforced, configurable)
- `timeout_seconds` capped at 30s
- Only SELECT statements allowed (no INSERT/UPDATE/DELETE/DROP/CREATE)
- Dry-run first to estimate cost; reject if > $1.00 estimated cost
- Read-only: query runs with `dry_run=False` but only SELECT is permitted

#### Frontend: Run Button & Results Panel

**Run button:**
- Green "Run" button (play icon) in the editor toolbar area
- Keyboard shortcut: Ctrl+Enter (Cmd+Enter on Mac)
- Disabled while executing (shows spinner)
- Shows execution time after completion

**Results panel:**
- Appears below the editor when results are available
- Scrollable data table with column headers and typed values
- Shows metadata: rows returned, bytes processed, execution time, estimated cost
- Error display: red banner with error message and error location
- Collapsible — can be dismissed to focus on the editor
- Empty state: "Press Ctrl+Enter to run your query"

### 3.2 Live Autocomplete from Graph API

#### Table Name Suggestions

**On page mount**, fetch all table names from `GET /api/v1/fast/tables/list`. This endpoint returns all tables in the knowledge graph with names and descriptions. Store in `SchemaCache` as the baseline.

**Trigger:** When cursor is after `FROM ` or `JOIN ` keywords:
- Show all tables filtered by partial input
- Match by prefix and contains (e.g., "cust" matches "dim_customers")
- Show table description as secondary text

#### Column Name Suggestions

**Trigger:** When cursor is after `alias.` or `tablename.`:
1. Resolve alias to table name using detected tables in the current SQL
2. Look up table in cache; if columns not cached, fetch from `GET /api/v1/fast/tables/search?q={tableName}` followed by column lookup
3. Show columns with data type badges and PII indicators

**Also trigger in SELECT clause:** When cursor is in the SELECT list and tables are referenced in FROM/JOIN, suggest columns from all referenced tables (prefixed with table alias).

#### Autocomplete Dropdown UX

```
SELECT c.|
         +--------------------------------+
         | customer_id    INT64           |  <- highlighted (selected)
         | name           STRING          |
         | segment        STRING          |
         | created_at     TIMESTAMP       |
         | email          STRING    [PII] |
         +--------------------------------+
```

- Appears directly below cursor position (using `textarea-caret` for positioning)
- Max 8 items visible, scrollable
- Arrow keys to navigate, **Tab** to accept, Escape to dismiss
- Fuzzy filtering: typing narrows the list
- Click on item also accepts
- Dismisses on: Escape, space, comma, parenthesis, clicking outside

### 3.3 SELECT-Context Column Suggestions

In addition to dot-triggered column suggestions, the autocomplete should also trigger when:
- Cursor is in the SELECT clause (after SELECT keyword, before FROM)
- At least one table is referenced in the query
- User starts typing a column name

This suggests columns from all tables currently in the FROM/JOIN clauses, prefixed with the table alias if multiple tables are present.

---

## 4. Architecture

```
+---------------------------------------------------+
|              SQL Assistant Page                     |
+----------------------------+----------------------+
|                            |                      |
|  SQL Editor (left)         |  Recommendations     |
|  +--------------------+   |  (right, unchanged)  |
|  | [Run ▶] Ctrl+Enter |   |                      |
|  | SQL textarea with  |   |                      |
|  | autocomplete popup |   |                      |
|  +--------------------+   |                      |
|                            |                      |
|  Results Table (below)     |                      |
|  +--------------------+   |                      |
|  | col1 | col2 | col3 |   |                      |
|  | val  | val  | val  |   |                      |
|  | 245ms | 1MB | $0   |   |                      |
|  +--------------------+   |                      |
+----------------------------+----------------------+
```

### API Calls

| Action | Endpoint | When |
|--------|----------|------|
| Prefetch tables | `GET /fast/tables/list` | Page mount (once) |
| Table search | `GET /fast/tables/search?q=...` | Autocomplete filter (debounced) |
| Column suggest | `GET /fast/columns/suggest?context=...` | Dot-trigger or SELECT context |
| Execute SQL | `POST /nl2sql/execute` | Run button or Ctrl+Enter |

---

## 5. Non-Goals

1. **Query history / saved queries** — Separate feature
2. **Result export (CSV/JSON)** — Future enhancement
3. **DML execution** — SELECT only; no mutations
4. **Multi-statement execution** — Single statement only
5. **Result pagination** — 1000 row cap is sufficient for demo

---

## 6. Success Criteria

| Metric | Target |
|--------|--------|
| Table autocomplete available on fresh page load | 100% (prefetched from API) |
| Column autocomplete on dot-trigger | < 200ms to show suggestions |
| SQL execution round-trip | < 5s for typical demo queries |
| Autocomplete acceptance via Tab | Works reliably in all browsers |
