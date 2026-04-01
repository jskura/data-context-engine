# Context Search — Product Requirements Document

**Status:** Draft — Pending Review
**Date:** 2026-04-01
**Author:** Claude Code
**Supersedes:** CONTEXT_PACKAGE_EVAL_PRD, CONTEXT_RECALL_IMPROVEMENT_PRD, CONTEXT_ASSEMBLY_CALIBRATION_PRD, CONCEPT_EXTRACTION_STRATEGIES_PRD (pipeline-specific sections)
**Preserves:** GRAPH_TRAVERSAL_PRD (entry points, pathfinding, embedding engine — all reused as agent tools)

---

## Resolved Design Decisions

| Decision | Resolution | Rationale |
|----------|-----------|-----------|
| Naming | **Context Search** | API: `/deep/context-search`, package: `context_search/`, UI: "Context Search" page |
| Coexistence with legacy | **Full replacement** | Legacy pipeline deprecated and eventually deleted. No permanent coexistence. |
| Output format | **Hybrid** | Free-form reasoning during tool calls; structured JSON (ADK `output_schema`) for final response |
| Tool binding | **HTTP to REST API** | Tools call Graph API via HTTP (configurable base URL, default `localhost:8000`). Decoupled — agent could run as separate service. |
| Agent priming | **System prompt only** | No eval examples baked in. Eval set stays independent benchmark. |
| Legacy fields (example_queries, etc.) | **Add dedicated tools** | Tools like `get_example_queries`, `get_sql_guidance` so the agent can fetch them when relevant |
| UI observability | **Full transparency** | Show all tool calls, arguments, and results in the UI as they happen |
| Model choice | **Per-request override** | Default gemini-2.5-flash; API accepts optional `model` parameter for pro on complex questions |
| Consumer migration | **Big bang rename** | All consumers updated in one PR. `/deep/context/generate` → `/deep/context-search` |
| Streaming | **SSE streaming** | Endpoint streams tool call events via Server-Sent Events for real-time UI updates |
| API base URL | **Configurable** | `graph_api_base_url` in config, defaults to `http://localhost:8000` |
| Column depth in search | **Columns in search results** | `search_tables` returns top columns inline — fewer tool calls needed |
| UI approach | **Replace Context page** | Context page becomes Context Search. Pipeline viewer replaced entirely. |
| Eval set | **Reuse existing 40 questions** | Same `context_questions.yaml` for direct apples-to-apples comparison with legacy |

---

## 1. Executive Summary

The current Context Package Builder is a fixed 7-step pipeline (concept extraction → glossary → semantic → logical → physical → joins → packaging) that transforms natural language questions into structured context packages for LLM consumption. After extensive optimization, it has reached a composite score ceiling of **0.875** (measured by the Context Package Eval framework).

The architectural problem is fundamental: a hardcoded algorithm cannot adapt to query complexity. Simple questions waste time running all 7 steps. Complex questions need graph operations the pipeline doesn't include. Edge cases (vague queries, multi-domain questions, ambiguous terms) require reasoning that pattern-matching can't achieve.

**Context Search replaces the fixed pipeline with an LLM agent** (fast Gemini model via Google ADK) that dynamically queries the same underlying graph primitives. The agent decides which graph operations to run, in what order, and when it has enough information — the same way an experienced data analyst would navigate a data catalog.

### What Changes

| Component | Before | After |
|-----------|--------|-------|
| Orchestration | Fixed 7-step algorithm | LLM agent with tool calls |
| Concept extraction | 3 strategies (regex/embedding/llm_hybrid) | Agent understands concepts natively |
| Graph traversal | Top-down layer-by-layer | Agent queries graph freely via tools |
| Table selection | Score-based cutoff (noise_cut, gap_cut) | Agent selects with reasoning |
| Join discovery | Post-hoc pattern matching | Agent explicitly asks for joins |
| Column marking | Rule-based (7 rules) | Agent selects relevant columns |
| API endpoint | `POST /deep/context/generate` | `POST /deep/context-search` |
| UI page | Context (8-step pipeline viewer) | Context Search (agent trace viewer with SSE streaming) |

### What Stays the Same

| Component | Why |
|-----------|-----|
| Neo4j graph + all relationships | Agent queries the same graph |
| `DualEmbeddingEngine` | Exposed via HTTP tool (`find_similar_entities`) |
| `PathDiscoveryEngine` | Exposed via HTTP tool (`find_graph_path`) |
| Fast search endpoints | Exposed via HTTP tools (`search_tables`, `search_entities`) |
| Glossary/ontology data | Exposed via HTTP tools (`resolve_business_term`, `browse_glossary`) |
| JOINED_ON relationships | Exposed via `discover_joins` tool |
| Eval framework + question set | Same 40 questions for direct comparison |

---

## 2. Problem Statement

### 2.1 Why the Fixed Pipeline Has a Ceiling

The context assembly pipeline was designed as a sequential, deterministic process. Each step runs exactly once, in a fixed order, with hardcoded thresholds. This architecture creates several structural limitations:

**1. Fixed search strategy regardless of query complexity.**

A question like "Show me customers" needs 1 table lookup. "What is the revenue impact of churn on enterprise accounts by region this quarter" needs glossary resolution, semantic model traversal, multi-table discovery, and join path exploration. The pipeline runs the same 7 steps for both.

**2. No backtracking or iteration.**

If Step 3 (semantic discovery) finds a table that should inform Step 2 (glossary matching), there's no way to re-run Step 2. The pipeline is strictly forward-only. We've worked around this with post-hoc injection steps (bridge tables, name-match injection, reverse traversal) but each workaround adds complexity and introduces new edge cases.

**3. Scoring heuristics that can't reason.**

Table prioritization uses numeric thresholds (`noise_cut=0.60`, `gap_cut=0.82`, `relative_to_top=0.85`). Column marking uses 7 sequential rules. These work for average cases but fail on edge cases. For example, CPE-27 ("How are we performing?") can't find `fct_usage` because the vague question produces no strong concept matches, and the scoring heuristics have no way to infer that a DATA-role user asking "how are we performing" likely wants usage/engagement data.

**4. Concept extraction as a bottleneck.**

The entire pipeline is seeded by concepts extracted in Step 1. If concept extraction misses a term, everything downstream misses it. We built three extraction strategies (regex, embedding, llm_hybrid) to address this, but the fundamental bottleneck remains: the pipeline can only find what it looks for.

**5. Optimization ceiling verified empirically.**

After implementing join re-discovery (Step 6.13), confidence floor calibration, and measure-sort improvements, the composite score sits at **0.875**. Further improvements require fundamental architectural changes — the kind an agent naturally provides.

### 2.2 What an Agent Can Do Differently

An LLM agent with graph tools can:

- **Adapt search depth to query complexity.** Simple questions → 2-3 tool calls. Complex questions → 10-15 tool calls with iterative refinement.
- **Backtrack and iterate.** If initial keyword search finds too few tables, try semantic search. If too many, narrow with business term resolution.
- **Reason about relevance.** Instead of numeric thresholds, the agent can explain *why* a table is relevant and make judgment calls about ambiguous cases.
- **Handle vague queries.** When given "How are we performing?", the agent can reason about role context and make informed guesses about what data to surface.
- **Decompose compound questions.** "Revenue by customer segment with churn risk" naturally decomposes into three sub-searches that the agent can run independently.

### 2.3 Why ADK (Agent Development Kit)

Google ADK provides:

- **Tool-calling agents** with structured function definitions
- **Fast Gemini models** (gemini-2.5-flash) optimized for tool use — ~200ms per turn
- **Built-in session management** and execution tracing
- **Vertex AI integration** — uses the same ADC auth already configured for this project
- **Python-native** — tools are plain `async def` functions, no schema boilerplate
- **`output_schema` support** — constrained structured JSON generation for final response

The existing MCP tools in `kg_context_server.py` (6 tools: generate_context, resolve_business_term, browse_glossary, suggest_columns, traverse_graph, get_concept_resolutions) demonstrate that the graph primitives are already factored into discrete, tool-shaped operations.

---

## 3. Agent Architecture

### 3.1 High-Level Design

```
                    ┌──────────────────────────────────────────────┐
                    │              API Layer                        │
                    │  POST /deep/context-search (SSE streaming)   │
                    └──────────────┬───────────────────────────────┘
                                   │
                    ┌──────────────▼───────────────────────────────┐
                    │         ContextSearchRunner                   │
                    │  • Creates ADK Agent per request              │
                    │  • Injects user_role into system prompt       │
                    │  • Streams tool call events via SSE           │
                    │  • Executes with timeout                      │
                    │  • Returns structured JSON result             │
                    └──────────────┬───────────────────────────────┘
                                   │
                    ┌──────────────▼───────────────────────────────┐
                    │         ADK Agent (gemini-2.5-flash default)  │
                    │  • System instruction with search strategy    │
                    │  • Temperature: 0.1 (deterministic)           │
                    │  • Per-request model override (optional)      │
                    │  • Hybrid output: free reasoning + JSON final │
                    └──────────────┬───────────────────────────────┘
                                   │
     ┌──────────┬─────────┬────────┼────────┬──────────┬───────────┐
     │          │         │        │        │          │           │
  ┌──▼───┐ ┌───▼───┐ ┌───▼──┐ ┌──▼───┐ ┌──▼────┐ ┌───▼───┐ ┌────▼────┐
  │search│ │find   │ │resol-│ │disco-│ │find  │ │browse │ │get     │
  │tables│ │similar│ │ve    │ │ver   │ │graph │ │gloss-│ │example │
  │      │ │       │ │term  │ │joins │ │path  │ │ary   │ │queries │
  └──┬───┘ └───┬───┘ └──┬───┘ └──┬───┘ └──┬───┘ └──┬────┘ └────┬───┘
     │         │        │        │        │        │           │
     └─────────┴────────┴────────┴────────┴────────┴───────────┘
                                 │
                    ┌────────────▼────────────────────┐
                    │   HTTP calls to Graph API       │
                    │   Base URL: configurable         │
                    │   Default: http://localhost:8000  │
                    └────────────┬────────────────────┘
                                 │
                    ┌────────────▼────────────────────┐
                    │   Graph API (port 8000)          │
                    │   18 REST routers + Neo4j        │
                    └─────────────────────────────────┘
```

### 3.2 Agent Tool Catalog

The agent has access to 10 tools, each calling the Graph API via HTTP:

| # | Tool | Description | Graph API Endpoint | Typical Latency |
|---|------|-------------|-------------------|-----------------|
| 1 | `search_tables(query, limit)` | Keyword search for tables; returns top columns inline | `GET /fast/tables/search` | <60ms |
| 2 | `search_entities(query, entity_types, limit)` | Broad entity search across all types | `GET /fast/search` | <60ms |
| 3 | `find_similar_entities(text, entity_types, limit)` | Semantic/embedding search | `GET /embeddings/search` | 60-160ms |
| 4 | `resolve_business_term(term, role)` | Business term → definition + physical mapping | `GET /fast/terms/resolve` | <60ms |
| 5 | `get_table_columns(table_name)` | Full column schema for a table | `GET /fast/columns/suggest` | <60ms |
| 6 | `discover_joins(table_names)` | Join paths between tables (FK + JOINED_ON) | `GET /fast/tables/{id}/joins` | <110ms |
| 7 | `find_graph_path(source, target, max_hops)` | Shortest path between any two entities | `GET /paths/find` | <110ms |
| 8 | `browse_glossary(query)` | Search glossary terms and definitions | `GET /glossary/search` | <60ms |
| 9 | `get_example_queries(table_ids)` | Example SQL queries involving specified tables | `GET /deep/examples` | <60ms |
| 10 | `get_sql_guidance(table_ids)` | SQL guidance: metric expressions, common patterns | `GET /deep/sql-guidance` | <60ms |

**Design decision: HTTP to REST API, not direct Python.**

Tools call the Graph API via HTTP (`httpx.AsyncClient`) to existing REST endpoints. This decouples the agent from the API process — the agent could run as a separate service in the future. The configurable `graph_api_base_url` (default `http://localhost:8000`) allows deployment flexibility. The ~5-10ms HTTP overhead per call is acceptable given the 200ms LLM turn latency.

**Design decision: Columns inline with search results.**

The `search_tables` tool returns key columns (primary keys, foreign keys, top columns by usage) alongside each table result. This reduces the number of tool calls — the agent doesn't need a separate `get_table_columns` call for every table. The agent can still call `get_table_columns` for full column detail when needed.

### 3.3 Agent System Prompt

The system instruction teaches the agent a general search strategy:

1. **Understand** — identify business concepts, entities, and metrics in the question
2. **Search broadly** — keyword search first, then semantic search if needed
3. **Resolve terms** — look up business term definitions and mappings
4. **Get details** — inspect column schemas for candidate tables
5. **Connect** — discover join paths between recommended tables
6. **Explore** — use graph paths for indirect relationships
7. **Enrich** — fetch example queries and SQL guidance for recommended tables

The prompt also includes:
- Role-specific guidance (injected dynamically based on `user_role` parameter)
- Structured JSON output format via ADK `output_schema`
- Constraints (3-7 tables target, prefer fact tables for metrics, include dimension tables for filtering)

**No few-shot examples.** The agent operates purely from its system prompt and tool results. The eval question set remains an independent benchmark.

### 3.4 Output Format

The agent produces a `ContextSearchResult` via ADK `output_schema` (structured JSON):

```python
@dataclass
class ContextSearchResult:
    question: str
    tables: List[SearchTable]          # entity_id, name, description, columns, reasoning
    joins: List[SearchJoin]            # from_table, to_table, condition, confidence
    concepts: List[SearchConcept]      # concept, resolved_entity_id, definition
    example_queries: List[ExampleQuery]  # SQL examples relevant to the question
    sql_guidance: Dict[str, Any]       # metric expressions, common patterns
    confidence: float                  # 0.0-1.0 overall confidence
    reasoning: str                     # Agent's explanation of search strategy
    tool_calls: List[ToolCallRecord]   # Full trace of tool calls made (populated by runner)
    processing_time_ms: float          # (populated by runner)
    model_used: str                    # (populated by runner)
    error: Optional[str]
```

The hybrid approach: during execution, the agent reasons freely in natural language while calling tools. For the **final response**, ADK's `output_schema` constrains the output to the `ContextSearchResult` JSON schema, ensuring reliable parsing without regex.

### 3.5 SSE Streaming

The endpoint streams events as the agent executes:

```
event: tool_call
data: {"tool": "search_tables", "args": {"query": "customers"}, "timestamp": 1234567890}

event: tool_result
data: {"tool": "search_tables", "result": {"tables": [...]}, "duration_ms": 12}

event: reasoning
data: {"text": "Found dim_customers. Now looking for revenue tables..."}

event: tool_call
data: {"tool": "resolve_business_term", "args": {"term": "revenue"}}

...

event: result
data: {"success": true, "result": {...}}
```

The UI consumes these events to show progressive agent execution in real-time.

---

## 4. API Design

### 4.1 New Endpoint

```
POST /api/v1/deep/context-search
```

**Request:**
```json
{
  "question": "What are our top customers by revenue this quarter?",
  "user_role": "sales",
  "max_tables": 10,
  "timeout": 30.0,
  "model": "gemini-2.5-flash",
  "stream": true
}
```

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `question` | string (3-2000 chars) | required | Natural language question |
| `user_role` | string | null | Personalization role |
| `max_tables` | int (1-50) | 10 | Maximum tables |
| `timeout` | float (1-120) | 30.0 | Agent timeout in seconds |
| `model` | string | `"gemini-2.5-flash"` | LLM model override (e.g. `"gemini-2.5-pro"` for complex questions) |
| `stream` | bool | false | Enable SSE streaming of tool call events |

**Response (non-streaming):**
```json
{
  "success": true,
  "result": {
    "question": "What are our top customers by revenue this quarter?",
    "tables": [
      {
        "entity_id": "bigquery:project.dataset.dim_customers",
        "name": "dim_customers",
        "description": "Customer dimension table",
        "columns": [
          {"name": "customer_id", "data_type": "INT64", "is_key": true},
          {"name": "customer_name", "data_type": "STRING"}
        ],
        "relevance_reasoning": "Primary customer dimension for grouping",
        "confidence": 0.95
      }
    ],
    "joins": [
      {
        "from_table": "dim_customers",
        "to_table": "fct_orders",
        "join_condition": "dim_customers.customer_id = fct_orders.customer_id",
        "confidence": 0.9,
        "source": "query_history"
      }
    ],
    "concepts": [
      {
        "concept": "revenue",
        "resolved_entity_id": "glossary:revenue",
        "definition": "Total revenue from completed orders",
        "confidence": 0.95
      }
    ],
    "example_queries": [
      {
        "sql": "SELECT c.customer_name, SUM(o.amount) as revenue FROM dim_customers c JOIN fct_orders o ON c.customer_id = o.customer_id GROUP BY 1 ORDER BY 2 DESC",
        "description": "Top customers by total order revenue"
      }
    ],
    "sql_guidance": {
      "total_revenue": "SUM(amount)",
      "quarter_filter": "WHERE order_date >= DATE_TRUNC(CURRENT_DATE(), QUARTER)"
    },
    "confidence": 0.88,
    "reasoning": "Found dim_customers via keyword search, fct_orders via semantic search for 'revenue'. Resolved 'revenue' glossary term. Join discovered via JOINED_ON relationship.",
    "tool_calls": [
      {"tool_name": "search_tables", "arguments": {"query": "customers"}, "duration_ms": 12},
      {"tool_name": "find_similar_entities", "arguments": {"text": "revenue"}, "duration_ms": 95},
      {"tool_name": "resolve_business_term", "arguments": {"term": "revenue"}, "duration_ms": 8},
      {"tool_name": "discover_joins", "arguments": {"table_names": "dim_customers,fct_orders"}, "duration_ms": 22}
    ],
    "processing_time_ms": 2340,
    "model_used": "gemini-2.5-flash"
  },
  "processing_time_ms": 2345,
  "error": null
}
```

### 4.2 Consumer Migration (Big Bang)

All consumers update in a single PR:

| Consumer | File | Change |
|----------|------|--------|
| NL2SQL Service | `nl2sql_service/api/dependencies.py` | `POST /deep/context/generate` → `POST /deep/context-search` |
| CA Service | `ca_service/clients/graph_client.py` | Same endpoint change |
| Chrome Plugin | `chrome-plugin/src/background/api-client.ts` | Same endpoint change |
| MCP Server | `knowledge_extraction/mcp/kg_context_server.py` | `generate_context` tool calls Context Search via HTTP |
| MCP NL2SQL | `knowledge_extraction/mcp/kg_nl2sql_server.py` | Follows MCP update |
| UI Context page | `ui/src/pages/Context.tsx` | Replaced entirely with Context Search page |
| Eval runner | `knowledge_extraction/eval/context/runner.py` | Updated endpoint |

**No adapter layer.** Since this is a full replacement with a big bang migration, consumers adopt the new `ContextSearchResult` response shape directly. No `ContextPackage` compatibility shim is needed.

The old endpoint (`POST /deep/context/generate`) and the old pipeline code (`knowledge_extraction/context/generator.py`, `traversal.py`, `packaging.py`, `extraction.py`, `extraction_strategies/`) are deleted in the same PR.

---

## 5. Performance Targets

| Metric | Target | Rationale |
|--------|--------|-----------|
| P50 latency | <3s | Agent makes ~5 tool calls at ~60ms each + 2-3 LLM turns at ~200ms each |
| P95 latency | <8s | Complex questions with 10+ tool calls |
| P99 latency | <15s | Edge cases with many semantic searches |
| Timeout | 30s (configurable) | Hard cutoff — return partial results |
| Tool calls per query (avg) | 5-8 | Efficient search strategy |
| Tool calls per query (max) | 25 | Agent instruction limits |
| Composite eval score | >=0.875 | Match or beat current pipeline |
| Table F1 | >=0.85 (current: 0.83) | Agent should improve table selection |
| Concept F1 | >=0.89 (current: 0.89) | Maintain — agent understands concepts natively |
| Column F1 | >=0.60 (current: 0.59) | Modest improvement expected |
| Join coverage | >=0.91 (current: 0.91) | Maintain — same JOINED_ON data available |
| Cost per query | <$0.005 | gemini-2.5-flash pricing |

### 5.1 Latency Budget

```
User request arrives                    0ms
├── Parse request, create agent        ~5ms
├── LLM Turn 1: Understand question    ~200ms
│   └── HTTP tool calls: search_tables,
│       resolve_business_term          ~120ms (incl HTTP overhead)
├── LLM Turn 2: Expand search         ~200ms
│   └── HTTP tool calls: find_similar,
│       discover_joins                 ~180ms
├── LLM Turn 3: Enrich                ~200ms
│   └── HTTP tool calls: get_example_queries,
│       get_sql_guidance               ~120ms
├── LLM Turn 4: Final structured JSON  ~300ms
├── Validate response                  ~5ms
└── Return to caller                   ~5ms
                              Total: ~1,400ms (simple)
                                      ~3,500ms (complex)
```

---

## 6. Agent Behavior Specification

### 6.1 Simple Question: "Show me customers"

Expected agent behavior:
1. `search_tables("customers")` → finds `dim_customers` with inline columns
2. Return result with 1 table, high confidence

Tool calls: 1. Latency: ~500ms.

### 6.2 Medium Question: "What is our ARR by customer segment?"

Expected agent behavior:
1. `resolve_business_term("ARR")` → finds glossary: "Annual Recurring Revenue. Always use fct_arr"
2. `search_tables("arr")` → finds `fct_arr` with columns inline
3. `search_tables("customer segment")` → finds `dim_customers` with columns inline
4. `discover_joins("fct_arr,dim_customers")` → finds join on `customer_id`
5. `get_example_queries("fct_arr,dim_customers")` → relevant SQL examples
6. Return 2 tables with join, high confidence

Tool calls: 5. Latency: ~2s.

This addresses the exact failure mode documented in CONTEXT_ASSEMBLY_CALIBRATION_PRD — the agent reads the glossary definition "Always use fct_arr" and prioritizes it, instead of relying on numeric scoring that accidentally drops `fct_arr`.

### 6.3 Hard Question: "How are we performing?" (DATA role)

Expected agent behavior:
1. `browse_glossary("performance")` → finds related terms
2. Agent reasons: vague question + DATA role → likely wants usage/engagement data
3. `search_tables("usage")` → finds `fct_usage`, `fct_feature_adoption`
4. `search_tables("engagement")` → finds `rpt_product_engagement`
5. `find_similar_entities("performance metrics", "table")` → finds additional tables
6. `discover_joins(...)` for connections
7. Return 3-5 tables with moderate confidence + explanation of interpretation

Tool calls: 6-10. Latency: ~4s.

This addresses CPE-27 (composite=0.000 in current pipeline) — the agent can reason about role context and infer intent from vague queries.

### 6.4 Expert Question: "Revenue impact of churn on enterprise accounts by region"

Expected agent behavior:
1. `resolve_business_term("revenue")` → finds revenue definition
2. `resolve_business_term("churn")` → finds churn definition + mapped tables
3. `search_tables("enterprise accounts")` → finds `dim_accounts`, `dim_customers`
4. `search_tables("region")` → finds regional dimension tables
5. `find_similar_entities("revenue impact churn")` → semantic expansion
6. `discover_joins(...)` for all table pairs
7. `find_graph_path("glossary:churn", "glossary:revenue")` → understands relationship
8. `get_example_queries(...)` + `get_sql_guidance(...)` for enrichment
9. Return 5-7 tables with full join graph

Tool calls: 10-16. Latency: ~5s.

---

## 7. Configuration

```python
@dataclass
class ContextSearchConfig:
    model: str = "gemini-2.5-flash"         # Default model, overridable per-request
    max_tool_calls: int = 25
    timeout_seconds: float = 30.0
    temperature: float = 0.1                 # Low temp for deterministic tool selection
    max_tables: int = 10
    min_confidence: float = 0.3
    graph_api_base_url: str = "http://localhost:8000"  # Configurable Graph API URL
    app_name: str = "context_search"
    agent_name: str = "context_search_agent"
```

Configuration is set at service startup. `model`, `timeout`, and `max_tables` are overridable per-request.

---

## 8. Evaluation Strategy

### 8.1 Direct Comparison

Run both engines against the same 40-question eval set (`context_questions.yaml`):

```bash
# Legacy pipeline (before deletion)
python3 scripts/context_eval.py run --engine legacy

# Context Search agent
python3 scripts/context_eval.py run --engine context_search

# Compare
python3 scripts/context_eval.py compare --run1 <legacy_id> --run2 <context_search_id>
```

### 8.2 Scoring

The existing composite score formula applies identically:

| Metric | Weight |
|--------|--------|
| concept_extraction | 0.15 |
| table_selection | 0.25 |
| column_relevance | 0.15 |
| join_coverage | 0.15 |
| semantic_coverage | 0.10 |
| disambiguation | 0.10 |
| confidence_calibration | 0.10 |

### 8.3 Additional Agent-Specific Metrics

| Metric | Description | Target |
|--------|-------------|--------|
| Tool call efficiency | Avg tool calls per question | <10 |
| Tool call diversity | Unique tools used per question | >=3 |
| Latency per tool call | Mean HTTP tool execution time | <110ms |
| Agent reasoning quality | Manual review of reasoning text | Subjective |
| Cost per query | LLM token cost | <$0.005 |
| Timeout rate | % of queries hitting timeout | <5% |

### 8.4 Regression Detection

A Context Search result is a **regression** if:
- Composite score drops >0.02 vs legacy for any question
- A table that was correctly found by legacy is missed by Context Search
- Latency exceeds 10x the legacy time for the same question

### 8.5 Acceptance Criteria

Context Search can replace the legacy pipeline when:
1. Mean composite score >= 0.875 (current legacy score)
2. No regressions >0.05 on any individual question
3. P95 latency < 10s
4. Timeout rate < 5%
5. Cost per query < $0.01

---

## 9. Reusability Analysis

### 9.1 Deleted — Agent Makes Obsolete (~8,400 lines)

| File | Lines | Why Obsolete |
|------|-------|-------------|
| `context/extraction.py` | 717 | `RegexConceptExtractor` + `ConceptExtractor` orchestrator — agent extracts concepts natively via LLM reasoning. All 43 regex patterns, 18 abbreviation expansions, and the 3-strategy fallback chain are replaced. |
| `context/extraction_strategies/` | 950 | All 3 strategies (`regex`, `embedding`, `llm_hybrid`), vocabulary manager, calibration — agent replaces all concept extraction. No regex fallback. |
| `context/generator.py` | 2,194 | 7-step orchestrator with reranking, bridge injection, name-match injection — the agent IS the orchestrator. |
| `context/traversal.py` | 2,832 | Layer-by-layer traversal, table scoring heuristics (`_query_tables_by_concepts`), column classification (`_classify_columns`), join discovery (`_discover_observed_joins`) — agent does this dynamically via tools. Two Cypher queries extracted as tools (see 9.2). |
| `context/packaging.py` | 1,175 | Table prioritization (`noise_cut`, `gap_cut`, `relative_to_top`), column marking (7 rules), `PromptFormatter` — agent selects tables with reasoning, not numeric thresholds. |
| `context/projector.py` | 416 | Component projection for legacy consumers — consumers adopt new response shape directly in big bang migration. |
| `context/projection_models.py` | 95 | `ComponentSelection` model — no longer needed. |

### 9.2 Extracted as Tools (Cypher queries reused, Python wrappers rewritten)

| Source | Lines | Reuse |
|--------|-------|-------|
| `traversal.py:2710-2800` — `ExampleQueryFinder.find_similar_queries()` | ~90 | The Cypher query that finds `ExampleQuery` nodes by `table_ids` and `concept keywords`. Extracted into a new `GET /deep/examples` endpoint, exposed as `get_example_queries` tool. |
| `traversal.py:2272-2415` — `_discover_observed_joins()` | ~143 | The SAME_AS-aware Cypher that finds `JOINED_ON` relationships between table columns. Enhances the existing `GET /fast/tables/{id}/joins` endpoint or becomes a new `discover_joins` endpoint. |

### 9.3 Partially Reused

| Component | File | Lines | Reuse |
|-----------|------|-------|-------|
| **Data model enums** | `context/models.py` | 682 | `ConfidenceLevel`, `ColumnRole`, `IntentType`, `ConceptType` — useful in new `ContextSearchResult` models. Dataclasses like `JoinCondition`, `ExampleQuery`, `ColumnInfo` adapted. `ContextPackage`, `ContextGenerateRequest/Response`, `BusinessConcept` replaced. |
| **Subgraph extractor** | `context/subgraph.py` | 284 | Renders graph triples for LLM prompts. Could become a tool (`get_subgraph`) if the agent needs to see graph structure beyond what `find_graph_path` provides. **Decision deferred** — add if eval shows need. |

### 9.4 Unchanged — Graph Primitives (become tools)

| Component | File | Role |
|-----------|------|------|
| Fast search endpoints | `api/routers/fast.py` | `search_tables`, `terms/resolve`, `columns/suggest`, `tables/{id}/joins` — tools call these via HTTP |
| `DualEmbeddingEngine` | `embeddings/dual_engine.py` | `find_similar_by_text()` → `find_similar_entities` tool |
| `PathDiscoveryEngine` | `pathfinder/algorithms.py` | `find_paths()` → `find_graph_path` tool |
| Glossary search | `api/routers/glossary.py` | → `browse_glossary` tool |
| Neo4j storage | `storage/neo4j_adapter.py` | Unchanged — all tools ultimately query Neo4j |

### 9.5 Regex Confirmation

**All regex-based concept extraction is deleted.** No fallback, no patterns, no abbreviation lists. The LLM agent handles all concept understanding natively — including abbreviations (MRR, ARR, ARPU), paraphrases ("how are we performing"), compound concepts ("revenue impact of churn"), and role-based disambiguation. This eliminates 43 compiled patterns, 18 abbreviation expansions, and the entire `extraction_strategies/` subpackage.

---

## 10. Rollout Plan

### Phase 1: Build Agent Core
- Create `knowledge_extraction/context_search/` package
- Implement 10 ADK tools calling Graph API via HTTP
- Build `ContextSearchRunner` with SSE streaming, timeout, and error handling
- Add `POST /deep/context-search` endpoint (SSE + non-streaming modes)

### Phase 2: Evaluate
- Run eval against 40-question set
- Compare against legacy pipeline (last run before deletion)
- Identify regressions and tune agent prompt
- Iterate on tool implementations if needed
- Document findings

### Phase 3: Big Bang Migration
- Update all consumers to use `/deep/context-search` in a single PR
- Delete legacy pipeline code (`context/generator.py`, `traversal.py`, `packaging.py`, `extraction.py`, `extraction_strategies/`)
- Delete old endpoint (`POST /deep/context/generate`)
- Replace Context UI page with Context Search page (agent trace viewer)

### Phase 4: Polish
- Tune agent prompt based on production usage
- Optimize tool implementations
- Add the `relate_terms` tool if eval shows agent struggles with term→table resolution

---

## 11. Risks and Mitigations

| Risk | Impact | Likelihood | Mitigation |
|------|--------|-----------|------------|
| Agent makes too many tool calls | High latency, high cost | Medium | `max_tool_calls=25` limit in config; agent instruction to be efficient |
| Agent hallucinates table names | Wrong results | Low | Tools return only real data; agent can't invent entities |
| Vertex AI rate limiting | Timeouts | Low | Single fast model call per request; well within quotas |
| Non-deterministic results | Eval inconsistency | Medium | Low temperature (0.1); accept some variance as tradeoff for adaptability |
| Gemini model changes break behavior | Regression | Low | Pin model version in config; eval catches regressions |
| Agent loops (calls same tool repeatedly) | Timeout | Low | ADK has built-in loop detection; max_tool_calls enforced |
| Big bang migration breaks consumers | Downtime | Medium | Run eval first; test all consumers in staging; single coordinated PR |
| HTTP tool overhead | Higher latency vs direct calls | Low | ~5-10ms per call; negligible vs 200ms LLM turn time |

---

## 12. Dependencies

| Dependency | Version | Purpose |
|------------|---------|---------|
| `google-adk` | >=1.0 | Agent framework |
| `google-genai` | >=1.0 | Gemini model client (Vertex AI) |
| `httpx` | >=0.24 | Async HTTP client for tool→API calls |
| Vertex AI ADC | — | Authentication (already configured) |
| `gemini-2.5-flash` | — | Default fast tool-calling model |
| `gemini-2.5-pro` | — | Optional per-request model for complex questions |

---

## 13. Open Questions

1. **Should the agent have memory across requests?** ADK supports session state. A user asking follow-up questions could benefit from the agent remembering previous search results. **Recommendation:** Defer — each request is independent for now.

2. **Should we add a `relate_terms` tool?** The existing MCP tool (`kg_lineage_server.py:relate_terms`) finds logical-to-physical paths. It could help the agent bridge glossary terms to tables. **Recommendation:** Add if eval shows the agent struggles with term→table resolution.

3. **New Graph API endpoints needed?** Tools 9-10 (`get_example_queries`, `get_sql_guidance`) may need new dedicated endpoints if the existing deep router doesn't expose these independently. **Action:** Verify during TDD phase.
