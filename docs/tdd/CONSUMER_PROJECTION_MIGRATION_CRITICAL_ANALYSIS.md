# Consumer Migration — Critical Analysis

**Date:** 2026-03-03
**Reviewing:** `CONSUMER_PROJECTION_MIGRATION_PRD.md` + `CONSUMER_PROJECTION_MIGRATION_TDD.md`

---

## 1. Issues Found

### 1.1 CA Builder: `project_id` source mismatch (MEDIUM)

**Problem:** The current CA builder always uses `self.bq_project` as `project_id`. The TDD reads `pt.get("project_id", self.bq_project)` from the projected table. If the graph has tables from multiple GCP projects (possible in multi-project setups), the projected `project_id` might differ from `self.bq_project`, which could break CA API table references if the CA connection is scoped to a single project.

**Decision:** Keep the projected `project_id` as source of truth — it comes directly from the FQN decomposition and is therefore always correct. The `self.bq_project` fallback only applies if the projected entry somehow lacks `project_id`, which can't happen with valid BQ FQNs. This is actually an improvement — currently the builder hardcodes `self.bq_project` even when the canonical_id has a different project. **No change needed.**

### 1.2 NL2SQL Traverse: `table_names` vs `tables` in projected joins (LOW)

**Problem:** The projector stores table IDs in `tables` (canonical_ids like `bigquery:p.d.t`), but the existing NL2SQL JoinPath uses short names (e.g., `dim_customers`). The TDD's `_joins_from_projected()` tries `table_names` first (which may not exist in projected joins), then falls back to extracting the last segment from the canonical_id.

**Decision:** The projector doesn't copy `table_names` from the original join paths. We should extract short names from the FQN (`tables[-1].split(".")[-1]` from the projected table canonical_id). This is handled in the TDD's fallback. **Acceptable — but document this in the helper.**

### 1.3 Missing: `relevance_reason` not in projected tables (LOW)

**Problem:** NL2SQL `FoundTable` requires `reason` (from `table_data.get("relevance_reason")`). The projector copies `relevance_score` but not `relevance_reason` from the context_package tables.

**Decision:** The projector carries over `relevance_score` and `name` but not `relevance_reason`. The NL2SQL fallback already defaults to `"Graph traversal match"`. For projected tables, we'll use the same default. **No projector change needed.**

### 1.4 Missing: `tags` not in projected tables (LOW)

**Problem:** CA Builder reads `pt.get("tags", [])`, but the projector doesn't include `tags` in projected tables.

**Decision:** Tags are not critical for the CA API table reference — they're used in the Schema object's optional `tags` field. This was already empty in most cases. The builder will get `[]` from the projected table. **Acceptable for Phase 1.**

### 1.5 Trace building robustness (LOW)

**Problem:** The TDD shows trace building still reading `business_concepts` and `semantic_mappings` from `context_package`. If a future version removes `context_package` when `components` is present, the trace breaks.

**Decision:** The plan (SQL_READY_CONTEXT_PRD.md §3.5) explicitly states `context_package` is always returned alongside `projected`. This is safe. **No change needed.**

---

## 2. Risks Not Covered in PRD

### 2.1 Network latency from projection (NEGLIGIBLE)

The projector adds a single Cypher query for SAME_AS resolution. E2E tests show this is <50ms additional. The join filtering/dedup is pure in-memory. **No concern.**

### 2.2 Concurrent migration risk (LOW)

Both consumers are in separate services. They can be migrated independently. Each has a fallback path. **No coordination needed.**

---

## 3. Conclusion

The design is sound. Two minor notes for implementation:
1. In `_joins_from_projected()`: extract short table names from the last segment of the FQN, don't rely on `table_names` existing
2. Default `relevance_reason` to `"Graph traversal match"` in projected table mapping

No PRD or TDD revisions needed. Proceed to implementation.
