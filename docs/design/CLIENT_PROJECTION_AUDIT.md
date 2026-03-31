# Client & Demo Projection Audit

**Date:** 2026-03-03
**Context:** After implementing Component-Selectable Context Projection (Phase 1) and migrating the two primary consumers (CA Service Builder, NL2SQL Traverse Router), this document audits ALL remaining API consumers to determine if any need updates.

## Key Design Principle

The `projected` field is **additive** — it sits alongside the unchanged `context_package` in the `ContextGenerationResponse`. No existing field was modified or removed. Consumers that don't send `components` get `projected: null` and identical behavior to before.

## Consumer Inventory

### Category 1: Already Migrated (2 files)
These consumers now send `components` and read from `projected`:

| File | Change |
|------|--------|
| `ca_service/context/builder.py` | Sends `components={tables, glossary}`, reads `projected.tables` + `projected.glossary` |
| `nl2sql_service/api/routers/traverse.py` | Sends `components={tables, joins}`, reads `projected.tables` + `projected.joins` |

### Category 2: Need Minor Updates (2 files)

#### `ui/src/api/types.ts` — Add TypeScript types
- **Current:** `ContextGenerationRequest` and `ContextGenerationResponse` interfaces lack `components` and `projected` fields
- **Impact:** TypeScript consumers can't pass `components` or read `projected` without `as any` casts
- **Change:** Add `components?` to request, add `projected?` to response, add `ComponentSelection` + sub-types
- **Risk:** None — all fields are optional, existing code unaffected

#### `knowledge_extraction/mcp/kg_context_server.py` — Add `components` parameter
- **Current:** `generate_context` MCP tool has 6 parameters but not `components`
- **Impact:** MCP clients (Claude Desktop, etc.) cannot request projected context
- **Change:** Add optional `components` JSON string parameter, parse and forward to API
- **Risk:** None — parameter is optional with default `None`

### Category 3: No Changes Needed (58+ files)

#### UI API Layer (3 files)
| File | Why No Change |
|------|---------------|
| `ui/src/api/deep.ts` | Simple pass-through: `client.post('/deep/context/generate', request)`. Once types are updated (Category 2), it automatically supports `components` in the request and `projected` in the response. No code change needed. |
| `ui/src/api/nl2sql.ts` | Calls NL2SQL service (`/nl2sql/*` endpoints), not Graph API directly. NL2SQL `TraverseResponse` shape is unchanged. |
| `ui/src/api/client.ts` | Generic axios client, not endpoint-specific. |

#### UI Context Page (1 file)
| File | Why No Change |
|------|---------------|
| `ui/src/pages/Context.tsx` | Visualizes the full `context_package` for the Context Assembly Visualizer — renders all 8 pipeline steps, tables, glossary, joins, etc. This is a **diagnostic/visualization** tool where showing the full unfiltered package is correct. Does not need projected data. |

#### Demo Browser Files (13 files)
| File | API Target | Why No Change |
|------|-----------|---------------|
| `demo/browser/demo-nl2sql.html` | ~~Deleted~~ | Was calling deprecated `/context/generate` endpoint. Superseded by `demo-nl2sql-v2.html` and React `DemoNl2Sql.tsx`. |
| `demo/browser/demo-nl2sql-v2.html` | NL2SQL `:8001/api/v1/nl2sql/*` | Calls NL2SQL pipeline endpoints. Reads `context_package` from NL2SQL `/context` response (different from Graph API response). Not affected. |
| `demo/browser/chat.html` | NL2SQL `:8001/api/v1/nl2sql/chat/*` | Chat/WebSocket interface. No context generation calls. |
| `demo/browser/demo-nl2sql-walkthrough.html` | Static walkthrough | Displays pre-built content. No live API calls to context generation. |
| `demo/browser/demo-sql-assistant-walkthrough.html` | ~~Deleted~~ | Was walkthrough for deleted SQL Assistant demo. Superseded by React `DemoSqlAssistant.tsx`. |
| `demo/browser/demo-layers.html` | Graph API `:8000/api/v1/layers/*` | Layer visualization. Does not call context generation. |
| `demo/browser/demo-lineage.html` | Graph API `:8000/api/v1/lineage/*` | Lineage visualization. Does not call context generation. |
| `demo/browser/demo-lineage-v2.html` | Graph API `:8000/api/v1/lineage/*` | Same. |
| `demo/browser/demo-similarity.html` | Graph API `:8000/api/v1/similarity/*` | Similarity visualization. Does not call context generation. |
| `demo/browser/demo-sql-assistant.html` | ~~Deleted~~ | Was calling non-existent `/query` endpoint. Superseded by React `DemoSqlAssistant.tsx`. |
| `demo/browser/demos.html` | Graph API `:8000/api/v1/health` | Demo hub. Only calls health endpoint. |
| `demo/browser/index.html` | Graph API `:8000/api/v1/*` | Overview page. Does not call context generation. |
| `demo/browser/sql-assistant/assistant.js` | Graph API `:8000/api/v1/query` | SQL assistant module. Does not call context generation. |

#### GraphAPIClient Wrappers (2 files)
| File | Why No Change |
|------|---------------|
| `ca_service/clients/graph_client.py` | Already migrated — supports `components` parameter. |
| `nl2sql_service/api/dependencies.py` | Already migrated — supports `components` parameter. |

#### NL2SQL Routers (5 files)
| File | Why No Change |
|------|---------------|
| `nl2sql_service/api/routers/context.py` | Receives tables/joins from traverse step, assembles NL2SQL context package (different format). Does not call Graph API context generation. |
| `nl2sql_service/api/routers/generate.py` | Takes context package from previous step, sends to LLM. Pass-through. |
| `nl2sql_service/api/routers/validate.py` | SQL validation. No context generation involvement. |
| `nl2sql_service/api/routers/parse.py` | NL parsing. No context generation involvement. |
| `nl2sql_service/api/routers/chat.py` | Chat interface. Uses NL2SQL pipeline, not Graph API directly. |

#### MCP Servers (4 files)
| File | Why No Change |
|------|---------------|
| `knowledge_extraction/mcp/kg_context_server.py` | **Needs update** (see Category 2 above) |
| `knowledge_extraction/mcp/kg_explore_server.py` | Entity/relationship CRUD. No context generation. |
| `knowledge_extraction/mcp/kg_search_server.py` | Search tools. No context generation. |
| `knowledge_extraction/mcp/kg_graph_server.py` | Graph traversal/paths. No context generation. |

#### Eval Scripts (4 files)
| File | Why No Change |
|------|---------------|
| `scripts/context_eval.py` | Calls `ContextEvalRunner` which uses `ContextEvalEvaluator` — these run the full context pipeline via internal Python calls, not the HTTP API. The eval framework scores the `context_package` contents. Adding projection awareness is a Phase 2 enhancement, not a compatibility fix. |
| `scripts/eval_loop.py` | Eval orchestrator. Same reasoning as above. |
| `scripts/run_context_eval.sh` | Shell wrapper for `context_eval.py`. |
| `scripts/run_eval_loop.sh` | Shell wrapper for `eval_loop.py`. |

#### Other Scripts (3+ files)
| File | Why No Change |
|------|---------------|
| `scripts/daily_intelligence.sh` | Pipeline orchestrator (resolve, discover, enrich). No context generation. |
| `scripts/deploy_platform.sh` | Deployment script. No context generation. |
| `scripts/load_demo_data.sh` | Data loading. No context generation. |

## Implementation Plan

### Change 1: `ui/src/api/types.ts` — Add projection types

Add TypeScript interfaces matching the Pydantic models:
- `TableSelection`, `JoinSelection`, `MetricSelection`, `GlossarySelection`, `ComponentSelection`
- Add `components?: ComponentSelection` to `ContextGenerationRequest`
- Add `projected?: ProjectedContext` to `ContextGenerationResponse`
- Add `ProjectedTable`, `ProjectedJoin`, `ProjectedGlossary`, `ProjectedContext` for the response

### Change 2: `knowledge_extraction/mcp/kg_context_server.py` — Add components parameter

Add an optional `components` parameter (JSON string) to the `generate_context` tool:
```python
components: str | None = None  # JSON string, e.g. '{"tables": {"layer": "physical"}}'
```
Parse with `json.loads()`, validate basic structure, forward in the API payload.

## Summary

| Category | Count | Action |
|----------|-------|--------|
| Already migrated | 2 | Done |
| Need minor updates | 2 | Implement below |
| No changes needed | 58+ | Verified |

**Total risk: Minimal.** Both changes add optional fields with no impact on existing behavior.
