# NL2SQL Pipeline Streamlining — Product Requirements Document

**Status:** Implemented
**Date:** 2026-04-02
**Author:** Claude Code
**Supersedes:** NL2SQL disambiguation flow, 5-phase pipeline design
**Depends on:** SUPER_SEARCH_PRD (Context Search agent — implemented)

---

## 1. Problem Statement

The NL2SQL pipeline has three structural problems:

1. **Fake disambiguation blocks user flow.** The parse phase uses hardcoded ambiguity dictionaries (`AMBIGUOUS_METRICS`, `AMBIGUOUS_ENTITIES`, `AMBIGUOUS_TEMPORAL`) and a confidence scorer imported from `tests/fixtures/`. This produces modal dialogs asking users to click through options that don't map to real graph data. Up to 3 rounds of clicking before any SQL is generated.

2. **Context assembly is mock data.** The `context.py` router returns hardcoded column metadata and example queries for `fct_orders`, `dim_customers`, `dim_products`. The `traverse.py` router calls the legacy `/deep/context/generate` pipeline which has a known ceiling of 0.875 composite score.

3. **Too many phases.** The 5-phase stepper (Parse → Traverse → Context → Generate → Validate) with Step mode exposes plumbing to end users. Validate often fails without BigQuery access.

## 2. Solution

### 2.1 Remove Disambiguation

Delete all hardcoded ambiguity definitions, confidence scoring imports from test fixtures, the `/parse/clarify` endpoint, and multi-round clarification logic. The parse phase always returns `SUCCESS`.

Rationale: The Context Search agent (Super Search) handles concept resolution natively via its `resolve_business_term` and `browse_glossary` tools. Hardcoded disambiguation adds no value over agent-based resolution.

### 2.2 Replace Traverse + Context with Context Search

The NL2SQL pipeline calls `POST /api/v1/deep/context-search` (the already-implemented Super Search agent) instead of the legacy `/deep/context/generate`. This provides:

- Adaptive search depth based on query complexity
- Real graph-driven table discovery with reasoning
- Join path discovery via `discover_joins` tool
- Business term resolution via `resolve_business_term` tool
- Example queries and SQL guidance via dedicated tools

### 2.3 Simplify to 3-Phase Pipeline

| Phase | What it does |
|-------|-------------|
| **Parse** | Extract concepts + detect intent (pattern matching, no disambiguation) |
| **Context Search** | Call Super Search agent → get tables, joins, columns, concepts, examples |
| **Generate** | Send context to Gemini for multi-turn SQL generation |

Validate phase removed (BigQuery dry-run rarely available). Step mode removed.

### 2.4 Region Configuration

Change BigQuery execution region default from `US` (multi-region) to `us-central1` to match data location.

## 3. Changes

### Backend

| File | Change |
|------|--------|
| `nl2sql_service/api/routers/parse.py` | Remove all disambiguation logic, always return SUCCESS |
| `nl2sql_service/api/dependencies.py` | Add `context_search()` method to `GraphAPIClient` |
| `nl2sql_service/api/routers/pipeline.py` | Call `context_search()` instead of `generate_context()` |
| `nl2sql_service/config.py` | Change BigQuery default location to `us-central1` |

### Frontend

| File | Change |
|------|--------|
| `ui/src/pages/DemoNl2Sql.tsx` | 3-phase pipeline, remove Step mode, remove ClarificationDialog |
| `ui/src/api/nl2sql.ts` | Remove `submitClarification`, `traverseGraph`, `assembleContext`, `validateSql`. Add `contextSearch()`. |
| `ui/src/api/types.ts` | Add `ContextSearchResponse` type, simplify `ParseResponse` |

### Preserved (no changes)

- `nl2sql_service/api/routers/generate.py` — still receives context and generates SQL
- `nl2sql_service/api/routers/validate.py` — endpoint kept but not called from UI pipeline
- `nl2sql_service/api/routers/traverse.py` — endpoint kept but not called from UI pipeline
- `nl2sql_service/api/routers/context.py` — endpoint kept but not called from UI pipeline

## 4. Non-Goals

- Not rewriting the generate phase (Gemini multi-turn works well)
- Not deleting old endpoints (traverse, context, validate still available for direct API use)
- Not modifying Super Search agent (already production-ready)
