# SQL Assistant API - Critical Analysis

**Document**: Critical Analysis of SQL_ASSISTANT_API_TDD.md
**Date**: 2026-01-29
**Status**: Complete
**Purpose**: Identify risks, gaps, and potential issues before implementation

---

## Executive Summary

This analysis examines the SQL Assistant API TDD for architectural concerns, missing edge cases, performance implications, and integration challenges. The TDD is **generally sound** but has several areas requiring attention before implementation.

**Overall Assessment:** PROCEED WITH MODIFICATIONS

**Key Findings:**
- 3 High-risk issues requiring TDD updates
- 5 Medium-risk issues requiring implementation attention
- 4 Low-risk issues to monitor

---

## Update: Ontology Editor Integration (2026-01-29)

After reviewing the parallel Ontology Editor work, the following has been addressed in TDD v1.1:

### Impact Analysis

The new Ontology Editor module (`knowledge_extraction/ontology/`) provides:
- `OntologyTerm` with `id`, `display_name`, `description`
- `DEFINES` relationships linking terms to physical columns
- `SYNONYM_OF` and `RELATED_TO` relationships

**However, it does NOT provide:**
- `sql_expression` - Not part of OntologyTerm model
- `preferred_by_roles` - Not part of OntologyTerm model

### Resolution

TDD v1.1 adds `OntologyGlossaryAdapter` (Section 5.6) that:
1. Queries OntologyTerm from Ontology API
2. Follows DEFINES relationships to get table/column mappings
3. Infers SQL expressions from column data type
4. Looks up role preferences from ROLE_PREFERENCES config

**No changes required to Ontology Editor module** - the adapter pattern allows SQL Assistant to work with existing Ontology data model.

---

## 1. High-Risk Issues

### 1.1 Data Dependency Risk: "Assume Data Exists" is Fragile

**Issue:**
The TDD assumes (A-1 through A-6) that rich metadata exists in the graph:
- `row_count` on tables
- PII tags on columns
- Glossary terms with SQL expressions
- Foreign key relationships
- Usage statistics
- Role preferences

**Risk:** If any of these are missing, major features silently fail or return empty results. Users will see a broken experience with no explanation.

**Impact:** HIGH - Core features non-functional without data

**Recommended Mitigation:**
1. Add validation endpoints to check data prerequisites
2. Return explicit warnings when data is missing (not just empty results)
3. Create a "data readiness" check in the orchestrator:

```python
async def check_data_readiness(self) -> DataReadinessReport:
    """Check if required data exists for SQL Assistant features."""
    return DataReadinessReport(
        tables_with_stats=await self._check_table_stats_coverage(),
        columns_with_pii_tags=await self._check_pii_tag_coverage(),
        glossary_term_count=await self._check_glossary_coverage(),
        foreign_keys_count=await self._check_fk_coverage(),
        usage_data_available=await self._check_usage_data()
    )
```

4. Add a `/api/v1/sql-assistant/health/data` endpoint to surface this

**TDD Update Required:** YES - Add data validation section

---

### 1.2 Performance: Parallel Execution May Cause N+1 Graph Queries

**Issue:**
The orchestrator runs 5 analysis components in parallel. Each component makes its own graph queries:
- Table scorer: search_tables, get_role_preferences, get_co_occurrence
- Join finder: get_join_paths (per table pair)
- Security checker: get_table_columns (per table)
- Perf analyzer: get_table_stats (per table)
- Disambiguator: get_term_interpretations (per term)

For a query with 3 tables and 2 ambiguous terms, this could be 15+ graph queries.

**Risk:** Response time exceeds 500ms target under realistic conditions

**Impact:** HIGH - Poor user experience, timeout errors

**Recommended Mitigation:**
1. **Batch graph queries:** Create a single "context fetch" that gets all needed data upfront:

```python
async def fetch_context(self, tables: List[str], terms: List[str]) -> SqlAssistantContext:
    """Single query to fetch all context needed for analysis."""
    # Single Cypher query with UNION or multiple OPTIONAL MATCHes
    return await self._graph_client.get_sql_assistant_context(
        table_names=tables,
        glossary_terms=terms,
        include_stats=True,
        include_pii=True,
        include_relationships=True
    )
```

2. **Add caching layer:** Cache table metadata, glossary terms (5-minute TTL as specified)

3. **Profile actual performance:** Add timing to each component, log P95/P99

**TDD Update Required:** YES - Add batched query strategy

---

### 1.3 SQL Parsing: Incomplete SQL Handling is Under-Specified

**Issue:**
The demos send incomplete SQL (user is still typing). The TDD shows `_parse_partial()` but:
- Regex fallback is fragile
- No cursor context analysis
- No handling of mid-token cursor position (e.g., `SELECT * FROM cust|`)

**Risk:** Suggestions are wrong or missing during active typing

**Impact:** HIGH - This is the primary use case

**Recommended Mitigation:**
1. **Define cursor context types explicitly:**

```python
class CursorContext(Enum):
    AFTER_SELECT = "after_select"        # SELECT |
    AFTER_FROM = "after_from"            # FROM |
    IN_TABLE_NAME = "in_table_name"      # FROM cust|
    AFTER_TABLE_ALIAS = "after_alias"    # FROM customers c |
    AFTER_JOIN = "after_join"            # JOIN |
    IN_JOIN_ON = "in_join_on"            # ON |
    AFTER_COLUMN_DOT = "after_dot"       # c.|
    IN_WHERE = "in_where"                # WHERE |
    UNKNOWN = "unknown"
```

2. **Add dedicated cursor context analyzer:**

```python
def analyze_cursor_context(sql: str, cursor_pos: int) -> CursorContext:
    """Determine what kind of completion the user likely needs."""
    before_cursor = sql[:cursor_pos]
    # ... pattern matching logic
```

3. **Test with 20+ incomplete SQL scenarios**

**TDD Update Required:** YES - Add cursor context section

---

## 2. Medium-Risk Issues

### 2.1 Role Preferences: Hardcoded in Code vs. Configurable

**Issue:**
`ROLE_PREFERENCES` dict in disambiguator is hardcoded:
```python
ROLE_PREFERENCES = {
    "SALES": {"revenue": "gross_revenue", ...},
    ...
}
```

**Risk:**
- Cannot customize per organization
- Requires code change to add roles
- No audit trail for preference changes

**Impact:** MEDIUM - Limits flexibility, but works for MVP

**Recommended Mitigation:**
1. Store role preferences in graph as configuration entities
2. Add admin API to manage preferences
3. Cache preferences with invalidation on change

**Defer to Phase 2:** This can be hardcoded for MVP, then externalized

---

### 2.2 Join Suggestions: Only Direct Joins, Not Multi-Hop

**Issue:**
`JoinFinderService` only finds direct joins between tables. Real queries often need intermediate tables:
```sql
-- User asks to join orders and products
-- But needs order_items as intermediate
orders -> order_items -> products
```

**Risk:** Missing join suggestions for common patterns

**Impact:** MEDIUM - Reduces usefulness for complex queries

**Recommended Mitigation:**
1. Integrate with existing `/paths/recommend` endpoint
2. Support up to 2-hop join paths
3. Clearly indicate when intermediate table is needed:

```json
{
  "join_type": "indirect",
  "path": ["orders", "order_items", "products"],
  "snippet": "JOIN order_items oi ON o.id = oi.order_id JOIN products p ON oi.product_id = p.id"
}
```

**TDD Update:** Add multi-hop join support to Gap 3

---

### 2.3 Security: No Authorization Check for Table Access

**Issue:**
The API returns table suggestions and column info without checking if the user has access to those tables.

**Risk:** Information disclosure - users learn about tables/columns they shouldn't see

**Impact:** MEDIUM - Security concern in multi-tenant environments

**Recommended Mitigation:**
1. Pass user identity to graph queries
2. Filter results based on user's access grants
3. Or: Document this as out-of-scope for MVP (single-tenant assumption)

**Decision Required:** Is multi-tenant access control in scope?

---

### 2.4 Testing: No Load Testing Strategy Specified

**Issue:**
TDD mentions "Load test with 100 requests" but doesn't specify:
- Concurrent users pattern
- Request mix (simple vs complex SQL)
- Sustained vs burst traffic
- How to simulate realistic graph data

**Impact:** MEDIUM - May miss performance issues

**Recommended Mitigation:**
Add load testing specification:
```
Tool: locust or k6
Scenarios:
  1. Burst: 100 concurrent users, 10 seconds
  2. Sustained: 50 concurrent users, 5 minutes
  3. Realistic: Ramping 0->100 users over 2 minutes
Request Mix:
  - 60% simple (1 table, no ambiguity)
  - 30% medium (2-3 tables, 1 ambiguous term)
  - 10% complex (4+ tables, multiple ambiguities)
```

---

### 2.5 Demo Integration: Breaking Change Risk

**Issue:**
The demos currently use client-side mock data. Switching to real APIs could:
- Change response format (even slightly) breaking UI
- Introduce latency users don't expect
- Return different/fewer results than mocks

**Impact:** MEDIUM - Demo regression

**Recommended Mitigation:**
1. Create API response adapter in demo that normalizes format
2. Add loading states for API latency
3. Keep mock fallback for offline/demo mode
4. Test demo thoroughly with real API

---

## 3. Low-Risk Issues

### 3.1 sqlglot Dialect Limitations

**Issue:**
sqlglot may not handle all BigQuery-specific syntax perfectly (STRUCT, ARRAY, UNNEST, etc.)

**Impact:** LOW - Affects advanced queries only

**Mitigation:** Document known limitations, add fallback for unparseable SQL

---

### 3.2 LLM Disambiguation Latency Variability

**Issue:**
Gemini response time varies (500ms - 3s). When `use_llm=true`, response time is unpredictable.

**Impact:** LOW - Optional feature, user explicitly enables

**Mitigation:** Add timeout, return rule-based result on timeout

---

### 3.3 Error Message Quality

**Issue:**
TDD defines error codes but not user-friendly messages. "GRAPH_ERROR" isn't helpful.

**Impact:** LOW - Debugging difficulty

**Mitigation:** Add detailed error messages in implementation, not TDD

---

### 3.4 API Versioning Strategy

**Issue:**
TDD doesn't address how API will evolve (breaking changes, deprecation)

**Impact:** LOW - Can address when needed

**Mitigation:** Follow existing `/api/v1/` pattern, add v2 when breaking changes needed

---

## 4. Missing Edge Cases

### 4.1 SQL Edge Cases Not Addressed

| Case | Current Handling | Recommendation |
|------|------------------|----------------|
| Empty SQL | Not specified | Return empty analysis, no suggestions |
| SQL > 100KB | Documented as constraint | Return error early, before parsing |
| SQL with comments | Not specified | Strip comments before parsing |
| Multiple statements | Not specified | Analyze first statement only, warn about others |
| Non-SELECT queries | Not specified | Support INSERT/UPDATE/DELETE analysis |
| Parameterized SQL (`?`, `@param`) | Not specified | Treat as placeholders, don't error |

### 4.2 Concurrency Edge Cases

| Case | Risk | Recommendation |
|------|------|----------------|
| Session role changed mid-request | Low | Use role at request start |
| Graph data changed during analysis | Low | Accept eventual consistency |
| Multiple parallel requests same session | Low | Stateless analysis, no conflict |

---

## 5. Recommendations Summary

### Must Fix Before Implementation (High Risk)

1. **Add data readiness validation** - Don't silently fail when metadata missing
2. **Design batched graph queries** - Avoid N+1 query problem
3. **Specify cursor context handling** - Core to typing experience

### Should Fix (Medium Risk)

4. **Document role preferences storage strategy** - Hardcoded OK for MVP
5. **Add multi-hop join support** - Important for real queries
6. **Clarify authorization scope** - Security decision needed
7. **Add load testing specification** - Ensure performance targets met
8. **Plan demo integration carefully** - Avoid regression

### Nice to Have (Low Risk)

9. Document sqlglot limitations
10. Add LLM timeout handling
11. Improve error messages
12. Document API versioning approach

---

## 6. Revised Risk Assessment

After analysis, the implementation risk profile:

| Risk Category | Before Analysis | After Mitigation |
|---------------|-----------------|------------------|
| Data Dependencies | HIGH | MEDIUM (with validation) |
| Performance | HIGH | LOW (with batching) |
| SQL Parsing | HIGH | LOW (with cursor context) |
| Security | MEDIUM | LOW (with documentation) |
| Testing | MEDIUM | LOW (with load test spec) |
| Integration | MEDIUM | LOW (with careful planning) |

**Overall Project Risk:** MEDIUM (down from HIGH)

---

## 7. Conclusion

The SQL Assistant API TDD is a solid foundation but requires three key updates:

1. **Data readiness validation layer**
2. **Batched graph query strategy**
3. **Cursor context specification**

With these additions, the implementation should proceed smoothly. The remaining medium and low-risk items can be addressed during implementation or deferred to subsequent phases.

**Recommendation:** Update TDD with high-risk mitigations, then proceed to implementation.

---

*End of Critical Analysis*
