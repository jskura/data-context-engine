# Consumer Migration to Projected Context — TDD

**Author:** Claude Code + JSK
**Date:** 2026-03-03
**PRD:** `docs/design/CONSUMER_PROJECTION_MIGRATION_PRD.md`

---

## 1. Files to Modify

| # | File | Change |
|---|------|--------|
| 1 | `ca_service/clients/graph_client.py` | Add `components` param to `generate_context()` |
| 2 | `ca_service/context/builder.py` | Rewrite `build_inline_context()` to read from `projected` |
| 3 | `nl2sql_service/api/dependencies.py` | Add `components` param to `generate_context()` |
| 4 | `nl2sql_service/api/routers/traverse.py` | Rewrite `_traverse_via_graph_api()` to read from `projected` |
| 5 | `tests/unit/ca_service/test_builder_projection.py` | NEW — CA Service migration tests |
| 6 | `tests/unit/nl2sql/test_traverse_projection.py` | NEW — NL2SQL migration tests |

---

## 2. Detailed Changes

### 2.1 CA Service GraphAPIClient (`ca_service/clients/graph_client.py`)

**Current** (lines 104-116):
```python
async def generate_context(self, question: str, user_role: Optional[str] = None) -> dict:
    payload: dict = {"question": question}
    if user_role:
        payload["user_role"] = user_role
    resp = await self.client.post("/api/v1/deep/context/generate", json=payload)
    resp.raise_for_status()
    return resp.json()
```

**Change**: Add `components` parameter:
```python
async def generate_context(
    self,
    question: str,
    user_role: Optional[str] = None,
    components: Optional[dict] = None,
) -> dict:
    payload: dict = {"question": question}
    if user_role:
        payload["user_role"] = user_role
    if components:
        payload["components"] = components
    resp = await self.client.post("/api/v1/deep/context/generate", json=payload)
    resp.raise_for_status()
    return resp.json()
```

### 2.2 CA Service Builder (`ca_service/context/builder.py`)

**Replace `build_inline_context()` lines 216-297** with:

```python
async def build_inline_context(
    self,
    question: str,
    role: Optional[str] = None,
) -> "tuple":
    # Request physical projection from Graph API
    components = {
        "tables": {"layer": "physical"},
        "glossary": {"grounded": True},
    }
    response = await self.graph.generate_context(
        question=question, user_role=role, components=components,
    )

    projected = response.get("projected")

    # Read tables from projected section (already physical, FQN-decomposed)
    tables = []
    if projected and projected.get("tables"):
        for pt in projected["tables"]:
            columns = []
            for col in pt.get("columns", []):
                columns.append({
                    "name": col.get("name", ""),
                    "description": col.get("description", ""),
                })
            tables.append({
                "project_id": pt.get("project_id", self.bq_project),
                "dataset_id": pt.get("dataset_id", ""),
                "table_id": pt.get("table_id", pt.get("name", "")),
                "name": pt.get("table_id", pt.get("name", "")),
                "description": pt.get("description", ""),
                "columns": columns,
                "tags": pt.get("tags", []),
                "synonyms": [],
            })

    # Read glossary from projected section
    glossary = []
    if projected and projected.get("glossary"):
        for mapping in projected["glossary"]:
            gt = mapping.get("glossary_term", {})
            if gt:
                glossary.append({
                    "term": gt.get("term_name", ""),
                    "definition": gt.get("definition", ""),
                    "synonyms": [],
                })

    # Fallback: if no tables found, build a full snapshot
    if not tables:
        logger.warning("No tables from projection; falling back to full snapshot")
        snapshot = await self.build_snapshot(role=role)
        return self.build_ca_context(snapshot), snapshot

    examples = example_query_provider.get_example_queries(self.bq_project)

    snapshot = ContextSnapshot(
        tables=tables,
        glossary=glossary,
        relationships=[],
        example_queries=examples,
        system_instruction=_build_system_instruction(tables, glossary, [], role),
        role=role,
        stats={
            "table_count": len(tables),
            "column_count": sum(len(t.get("columns", [])) for t in tables),
            "glossary_term_count": len(glossary),
            "relationship_count": 0,
            "example_query_count": len(examples),
        },
    )
    return self.build_ca_context(snapshot), snapshot
```

**Key changes:**
- Sends `components` in request
- Reads from `projected["tables"]` — no canonical_id parsing
- Reads from `projected["glossary"]` — same as before but source is pre-filtered
- Fallback to `build_snapshot()` unchanged
- `project_id` comes from projected FQN decomposition, falls back to `self.bq_project`

### 2.3 NL2SQL GraphAPIClient (`nl2sql_service/api/dependencies.py`)

**Current** (lines 135-167):
```python
async def generate_context(self, question, user_id=None, user_role=None, user_department=None):
```

**Change**: Add `components` parameter:
```python
async def generate_context(
    self,
    question: str,
    user_id: str = None,
    user_role: str = None,
    user_department: str = None,
    components: dict = None,
) -> dict:
    await self._ensure_client()
    payload = {"question": question}
    if user_id:
        payload["user_id"] = user_id
    if user_role:
        payload["user_role"] = user_role
    if user_department:
        payload["user_department"] = user_department
    if components:
        payload["components"] = components

    response = await self._client.post(
        "/api/v1/deep/context/generate", json=payload,
    )
    response.raise_for_status()
    return response.json()
```

### 2.4 NL2SQL Traverse Router (`nl2sql_service/api/routers/traverse.py`)

**Replace the table/join mapping section** of `_traverse_via_graph_api()`:

```python
async def _traverse_via_graph_api(
    request: TraverseRequest,
    graph_client: GraphAPIClient,
) -> tuple[TraversalPath, List[FoundTable], List[JoinPath]]:
    # Request physical projection
    components = {
        "tables": {"layer": "physical"},
        "joins": {"physical_only": True, "max_paths": 5},
    }
    try:
        ctx = await graph_client.generate_context(
            question=request.question,
            user_role=request.user_role,
            components=components,
        )
    except Exception as exc:
        return _empty_traversal(f"Graph API unavailable: {exc}"), [], []

    pkg = ctx.get("context_package", {})
    projected = ctx.get("projected", {})
    business_concepts = pkg.get("business_concepts", [])
    semantic_mappings = pkg.get("semantic_mappings", [])
    metadata = pkg.get("metadata", {})

    # Map projected tables → FoundTable
    # projected.tables already physical, FQN-decomposed, deduplicated
    proj_tables = projected.get("tables", []) if projected else []
    raw_tables = pkg.get("recommended_tables", [])

    # Use projected tables if available, else fall back to old parsing
    if proj_tables:
        tables_found = _tables_from_projected(proj_tables)
    else:
        tables_found = _tables_from_context_package(raw_tables)

    # Map projected joins → JoinPath
    proj_joins = projected.get("joins", []) if projected else []
    raw_joins = pkg.get("join_paths", [])

    if proj_joins:
        join_paths = _joins_from_projected(proj_joins)
    else:
        join_paths = _joins_from_context_package(raw_joins, {t.name for t in tables_found})

    # Build traversal trace (from context_package — not projected)
    # ... (unchanged trace-building code from lines 214-274)
```

**New helper functions:**

```python
def _tables_from_projected(proj_tables: list) -> List[FoundTable]:
    """Build FoundTable list from projected physical tables."""
    tables: List[FoundTable] = []
    seen: set[str] = set()

    for pt in proj_tables[:6]:
        name = pt.get("table_id", pt.get("name", ""))
        if not name or name in seen:
            continue
        seen.add(name)

        tables.append(FoundTable(
            id=pt.get("canonical_id", ""),
            name=name,
            full_name=pt.get("fqn", name),
            relevance_score=min(float(pt.get("relevance_score", 0.5)), 1.0),
            reason=pt.get("relevance_reason") or "Graph traversal match",
            columns=[c.get("name") for c in pt.get("columns", []) if c.get("name")],
            layer="physical",
        ))
    return tables


def _joins_from_projected(proj_joins: list) -> List[JoinPath]:
    """Build JoinPath list from projected physical joins."""
    join_paths: List[JoinPath] = []

    for jp in proj_joins[:5]:
        tables = jp.get("tables", [])
        if len(tables) < 2:
            continue

        # Use table_names if available, else extract from table IDs
        t_names = jp.get("table_names", [])
        left = t_names[0] if len(t_names) >= 2 else tables[0].split(".")[-1]
        right = t_names[1] if len(t_names) >= 2 else tables[-1].split(".")[-1]

        conditions = jp.get("conditions", [])
        if not conditions:
            continue

        cond = conditions[0]
        left_col = cond.get("left_column_name") or cond.get("left_column", "id")
        right_col = cond.get("right_column_name") or cond.get("right_column", "id")
        join_type = cond.get("join_type", "INNER")
        confidence = jp.get("path_confidence") or cond.get("confidence", 0.8)

        join_paths.append(JoinPath(
            tables=[left, right],
            condition=f"{left}.{left_col} = {right}.{right_col}",
            type=join_type,
            confidence=float(confidence),
        ))
    return join_paths
```

**Fallback functions** (preserve existing logic for when `projected` is absent):

```python
def _tables_from_context_package(raw_tables: list) -> List[FoundTable]:
    """Legacy: Build FoundTable from context_package.recommended_tables."""
    # (existing lines 138-174 extracted into this function)

def _joins_from_context_package(raw_joins: list, selected_names: set) -> List[JoinPath]:
    """Legacy: Build JoinPath from context_package.join_paths."""
    # (existing lines 178-211 extracted into this function)
```

---

## 3. Test Specifications

### 3.1 `tests/unit/ca_service/test_builder_projection.py`

```python
# Test 1: build_inline_context reads from projected.tables
# Mock graph_client.generate_context to return response with projected section
# Verify: tables have correct project_id, dataset_id, table_id from projected
# Verify: no canonical_id parsing is done (no "bigquery:" prefix handling)

# Test 2: build_inline_context reads glossary from projected.glossary
# Mock: projected.glossary has 2 grounded entries
# Verify: snapshot.glossary has 2 entries with correct term/definition

# Test 3: Fallback when projected is None
# Mock: response has context_package but projected=None
# Verify: falls back to build_snapshot()

# Test 4: Fallback when projected.tables is empty
# Mock: projected exists but tables=[]
# Verify: falls back to build_snapshot()

# Test 5: components dict is sent in request
# Mock graph_client, verify generate_context was called with components={...}
```

### 3.2 `tests/unit/nl2sql/test_traverse_projection.py`

```python
# Test 1: _traverse_via_graph_api uses projected.tables
# Mock graph_client.generate_context with projected tables
# Verify: FoundTable objects have correct fqn, layer="physical"

# Test 2: _traverse_via_graph_api uses projected.joins
# Mock: projected.joins has 3 entries
# Verify: JoinPath objects built from projected joins

# Test 3: Fallback to context_package when projected absent
# Mock: response without projected key
# Verify: falls back to old canonical_id parsing (existing behavior)

# Test 4: TraversalPath trace still reads from context_package
# Mock: full response with both projected and context_package
# Verify: traversal_path.steps reference business_concepts from pkg

# Test 5: components dict is sent in request
# Mock graph_client, verify generate_context called with components
```

---

## 4. Data Flow (After Migration)

```
Client request
    ↓
Graph API: POST /deep/context/generate
    ↓ { question, user_role, components: { tables: { layer: "physical" }, ... } }
    ↓
Context Generator (7-step pipeline — unchanged)
    ↓
ComponentProjector.project() → projected section
    ↓
Response: { context_package: {...}, projected: { tables: [...], joins: [...], ... } }
    ↓
CA Service:  reads projected.tables → BigQueryTableReference objects
NL2SQL:      reads projected.tables → FoundTable objects
             reads projected.joins → JoinPath objects
             reads context_package.business_concepts → TraversalStep trace
```

---

## 5. Backward Compatibility

- **GraphAPIClients**: `components` defaults to `None` — existing callers unaffected
- **Fallback**: Both consumers check `projected is not None` and fall back to existing parsing
- **API**: `components=None` in request → `projected=null` in response — identical to today
- **No schema changes** in NL2SQL `TraverseResponse` or CA Service `ContextSnapshot`
