# Consumer Migration to Projected Context — PRD

**Author:** Claude Code + JSK
**Date:** 2026-03-03
**Status:** Draft
**Depends on:** `SQL_READY_CONTEXT_PRD.md` Phase 1 (implemented, merged `e01bf3a`)

---

## 1. Problem Statement

Phase 1 of component-selectable context projection is live. The `POST /deep/context/generate` endpoint now accepts a `components` field and returns a `projected` section with physical-layer-resolved tables, collapsed join paths, and grounded glossary. E2E tests confirm **89% join path reduction** (91 → 10) and correct SAME_AS resolution.

However, two consumers still parse `context_package` manually with fragile, duplicated logic:

| Consumer | File | Lines of parsing | Bugs |
|----------|------|------------------|------|
| **CA Service** | `ca_service/context/builder.py:199-297` | ~80 | Silent drops on non-BQ entities, empty `dataset_id` → 500 errors |
| **NL2SQL Traverse** | `nl2sql_service/api/routers/traverse.py:109-276` | ~50 | Falls back to logical tables when physical absent, no SAME_AS resolution |

Both consumers need to:
1. Send `components` in their request to the Graph API
2. Read from `projected` instead of manually parsing `context_package`
3. Remove the fragile canonical_id parsing code

---

## 2. Scope

### In Scope
- **CA Service Builder** (`build_inline_context`): Switch to `projected.tables` for table discovery
- **NL2SQL Traverse Router** (`_traverse_via_graph_api`): Switch to `projected.tables` and `projected.joins`
- **Both GraphAPIClients**: Add `components` parameter to `generate_context()`
- Unit tests for both migrations

### Out of Scope
- UI changes (renders full `context_package` — no migration needed)
- Eval runners (read all tables for scoring — no filtering needed)
- MCP server (pass-through — optional future enhancement)
- Phase 2 projection features (enrichment, metric binding, column roles)

---

## 3. Consumer Analysis

### 3.1 CA Service Builder — `build_inline_context()`

**Current behavior** (lines 216-297):
1. Calls `graph_client.generate_context(question, user_role)` — no `components`
2. Extracts `context_package.recommended_tables`
3. For each table:
   - Checks `canonical_id.startswith("bigquery:")`
   - Splits `canonical_id[len("bigquery:"):]` by `.` to extract `dataset_id`, `table_id`
   - Handles 2-part vs 3-part FQN heuristic
   - Silently skips anything without a valid `dataset_id`
4. Extracts glossary from `semantic_mappings`
5. Discards join paths entirely (`relationships=[]`)
6. Falls back to full `build_snapshot()` if no tables found

**After migration**:
1. Calls `graph_client.generate_context(question, user_role, components=SQL_COMPONENTS)`
2. Reads `response["projected"]["tables"]` — already has `project_id`, `dataset_id`, `table_id`, `fqn`
3. Reads `response["projected"]["glossary"]` — already grounded
4. No canonical_id parsing needed
5. Fallback unchanged

**What's eliminated:**
- 25 lines of canonical_id parsing (lines 226-243)
- The 2-part vs 3-part FQN heuristic
- The `startswith("bigquery:")` filter
- The silent skip of non-BQ entities

### 3.2 NL2SQL Traverse Router — `_traverse_via_graph_api()`

**Current behavior** (lines 109-276):
1. Calls `graph_client.generate_context(question, user_role)` — no `components`
2. Separates `raw_tables` into `physical` (bigquery:) and `logical` (dbt_model:)
3. Prefers physical, falls back to logical
4. Strips canonical_id prefix to get `full_name`
5. Builds `FoundTable` objects with manual `layer` assignment
6. Filters join_paths to only include tables in `selected_names`
7. Deduplicates joins by sorted table pair
8. Builds `TraversalPath` trace from `business_concepts` and `semantic_mappings`

**After migration**:
1. Calls `graph_client.generate_context(question, user_role, components=TRAVERSE_COMPONENTS)`
2. Reads `response["projected"]["tables"]` — already physical, with `fqn` for `full_name`
3. Reads `response["projected"]["joins"]` — already physical-only, deduplicated, capped
4. Still reads `context_package.business_concepts` and `context_package.semantic_mappings` for trace (these are not projected)

**What's eliminated:**
- ~15 lines of bigquery:/dbt_model: prefix splitting (lines 138-161)
- ~10 lines of join path filtering/dedup (lines 178-211) — projector already does this
- The "prefer physical, fallback to logical" heuristic

**What stays:**
- TraversalPath/TraversalStep building from `business_concepts` and `semantic_mappings` (lines 214-274)
- These fields come from `context_package`, not `projected`

### 3.3 GraphAPIClients

Both clients need a `components` parameter:

**CA Service** (`ca_service/clients/graph_client.py:104-116`):
```python
async def generate_context(self, question, user_role=None):
    payload = {"question": question}
    if user_role:
        payload["user_role"] = user_role
    resp = await self.client.post("/api/v1/deep/context/generate", json=payload)
```

**NL2SQL** (`nl2sql_service/api/dependencies.py:135-167`):
```python
async def generate_context(self, question, user_id=None, user_role=None, user_department=None):
    payload = {"question": question}
    # ... adds user fields
    response = await self._client.post("/api/v1/deep/context/generate", json=payload)
```

Both need: `if components: payload["components"] = components`

---

## 4. Component Presets

Define standard component presets to avoid repeating selection dicts:

```python
# For SQL consumers (CA Service, NL2SQL)
SQL_COMPONENTS = {
    "tables": {"layer": "physical"},
    "joins": {"physical_only": True, "max_paths": 10},
    "glossary": {"grounded": True},
}
```

The NL2SQL traverse router wants the same physical tables and joins, but also needs the unprojected `context_package` for trace building — which is always returned regardless of `components`.

---

## 5. Migration Strategy

### Step 1: Update GraphAPIClients
Add optional `components: dict = None` to both `generate_context()` methods. When set, include in request payload. This is backward-compatible — existing callers don't pass it.

### Step 2: Migrate CA Service Builder
- Update `build_inline_context()` to pass `components=SQL_COMPONENTS`
- Read from `response["projected"]["tables"]` and `response["projected"]["glossary"]`
- Remove canonical_id parsing block
- Keep fallback to `build_snapshot()` (unchanged)

### Step 3: Migrate NL2SQL Traverse Router
- Update `_traverse_via_graph_api()` to pass `components=TRAVERSE_COMPONENTS`
- Read physical tables from `response["projected"]["tables"]` with pre-decomposed FQN
- Read joins from `response["projected"]["joins"]` (already filtered and deduplicated)
- Keep `context_package` reading for `business_concepts`/`semantic_mappings` trace

### Step 4: Tests
- Unit tests with mocked Graph API responses that include `projected` section
- Verify no canonical_id parsing in the migrated code paths

---

## 6. Risk Assessment

| Risk | Likelihood | Impact | Mitigation |
|------|-----------|--------|------------|
| `projected` is None (Graph API down/old version) | Low | High | Check `projected is not None`, fall back to existing parsing |
| Empty `projected.tables` for valid questions | Low | Medium | Keep existing fallback to `build_snapshot()` (CA) or empty results (NL2SQL) |
| Schema mismatch between `projected` and consumer expectations | Low | Medium | Unit tests with exact response shapes |

---

## 7. Success Metrics

| Metric | Before | After |
|--------|--------|-------|
| CA Service canonical_id parsing lines | ~25 | 0 |
| NL2SQL prefix splitting lines | ~15 | 0 |
| NL2SQL join filtering lines | ~10 | 0 |
| CA Service 500 errors from non-BQ entities | Possible | Impossible |
| NL2SQL logical-table fallback triggers | Occasional | Never (projector resolves via SAME_AS) |
