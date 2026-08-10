# PRD: LLM-Driven NL2Metadata Agent

**Status:** Implemented (all 4 phases, including `POST /api/v1/nl2metadata/ask`)
**Author:** Claude Code
**Date:** 2026-04-07
**Updated:** 2026-08-10

---

## 1. Problem Statement

The NL2Metadata eval runner (`knowledge_extraction/eval/nl2metadata/runner.py`) uses a rigid, category-based routing strategy with naive stop-word search term extraction. This produces a 63.5% success rate with systemic failures:

| Deficiency | Impact |
|-----------|--------|
| Single-word stop-word extraction | ~15 of 31 failures — destroys multi-concept queries |
| Column queries search columns as table names | 0% success (7/7 fail) |
| Path-finding requires pre-annotated entity pairs | 14% success (6/7 fail) |
| No prefix/pattern/categorical search | Schema discovery at 41% |
| No counting, filtering, or attribute queries | Entire question classes impossible |
| No negation support | "Tables without X" unsupported |
| Hardcoded confidence values | Depresses composite scores |

Beyond eval, the runner represents what users would experience asking metadata questions. A rigid strategy-per-category approach cannot generalize to arbitrary questions.

## 2. Proposed Solution

Replace the rigid category→strategy routing with an **LLM-driven metadata agent** that:

1. **Understands the question** via LLM — extracts intent, entities, filters, expected output shape
2. **Plans and executes API calls** — selects from a catalog of Graph API tools
3. **Synthesizes results** — interprets API responses into structured metadata answers

### Architecture: Reuse the Context Search ADK Pattern

The `knowledge_extraction/context_search/` module already implements exactly this pattern:
- `create_search_agent()` builds an ADK agent with tools and structured output
- `create_tools(httpx_client)` creates async tool functions that call Graph API endpoints
- `ContextSearchRunner` orchestrates execution with streaming + tool call tracking

The NL2Metadata agent follows the same pattern with a different tool set and instruction tuned for metadata questions.

## 3. Decisions

Resolved via stakeholder interview (2026-04-23):

| Decision | Choice | Rationale |
|----------|--------|-----------|
| **Cypher endpoint** | Yes — read-only `POST /query/cypher` | Maximum agent flexibility for counting, filtering, property queries. Read-only enforcement (reject CREATE/DELETE/SET/MERGE/REMOVE). |
| **Scope** | Production-grade from start | Build in `knowledge_extraction/nl2metadata/` as a reusable module with API endpoint. Not buried in eval/. |
| **Fallback** | No fallback — return ERROR | Clean failure. Honest results. Simpler code. |
| **Question expansion** | Ship agent first, expand later | Validate approach on existing 85 questions before adding new capability questions. |

## 4. Agent Design

### 4.1 Module Structure

```
knowledge_extraction/nl2metadata/
├── __init__.py
├── agent.py          # ADK agent definition + instruction
├── config.py         # NL2MetadataConfig (model, timeouts, Graph API URL)
├── output_schema.py  # Structured output schema for the agent
├── tools.py          # Tool functions (Graph API + Cypher)
└── runner.py         # NL2MetadataAgentRunner — thin orchestrator
```

The eval module (`knowledge_extraction/eval/nl2metadata/`) updates its `NL2MetadataRunner` to delegate to the new production agent.

### 4.2 Instruction

The agent receives:
- The user's natural language metadata question
- A system instruction explaining it should answer questions about a data catalog / knowledge graph
- Available tools with descriptions
- Output schema requiring structured response (entities found, answer text, confidence)

The instruction emphasizes:
- Always resolve entity names before calling relationship/lineage/path tools
- For column questions, search for the table first, then inspect its columns
- For counting/filtering, prefer the Cypher tool over client-side filtering
- Report confidence honestly — 0.9+ only when the answer is definitive

### 4.3 Tool Catalog

16 tools sourced from existing Graph API endpoints + 1 new Cypher tool:

| Tool | Endpoint | Use Case |
|------|----------|----------|
| `search_entities(query, entity_types?, limit?)` | GET /fast/search | General entity discovery |
| `search_tables(query, limit?)` | GET /fast/tables/search | Table-specific search |
| `find_similar_entities(text, entity_types?, limit?)` | POST /similarity/search | Semantic/embedding search |
| `get_entity_detail(entity_id)` | GET /entities/{id} | Any attribute of a node |
| `get_entity_relationships(entity_id)` | GET /entities/{id}/relationships | Relationships of a node |
| `get_table_columns(table_id, keyword?)` | GET /fast/columns/suggest | Column discovery |
| `discover_joins(table_id, limit?)` | GET /fast/tables/{id}/joins | Join relationships |
| `find_path(source_id, target_id, max_hops?)` | GET /paths (shortest) | Path between entities |
| `get_upstream_lineage(entity_id, max_hops?)` | GET /lineage/{id}/upstream | Upstream lineage |
| `get_downstream_lineage(entity_id, max_hops?)` | GET /lineage/{id}/downstream | Downstream lineage |
| `resolve_term(term, role?)` | GET /fast/terms/resolve | Business term → definition |
| `search_glossary(query)` | GET /glossary/search | Glossary search |
| `get_graph_health()` | GET /graph/health | Graph statistics |
| `list_entities(entity_type?, limit?, offset?)` | GET /entities/ | Browse/count entities |
| `advanced_search(query, filters?)` | POST /search/advanced | Filtered search |
| `get_reachable(entity_id, max_hops?, direction?, limit?)` | GET /paths/{id}/reachable | Reachability queries |
| **`run_cypher(query, params?)`** | **POST /query/cypher** | **Complex counting, filtering, property queries** |

### 4.4 Cypher Endpoint Design

New endpoint: `POST /query/cypher`

```python
# Request
{ "query": "MATCH (t:table) RETURN count(t) AS total", "params": {} }

# Response
{ "results": [{"total": 417}], "columns": ["total"], "row_count": 1 }
```

**Security guardrails:**
- **Read-only enforcement**: Reject queries containing `CREATE`, `DELETE`, `SET`, `MERGE`, `REMOVE`, `DROP`, `DETACH` (case-insensitive, parsed before execution)
- **Row limit**: Max 1000 rows per query (configurable)
- **Timeout**: 10-second query timeout
- **No schema mutations**: Block any `db.` admin procedures
- Router: `knowledge_extraction/api/routers/cypher.py`

### 4.5 Output Schema

```python
@dataclass
class NL2MetadataAgentResult:
    # What the agent found
    entity_names: list[str]
    entity_ids: list[str]
    answer_text: str           # Natural language answer

    # Metadata
    intent_detected: str       # Category the agent inferred
    confidence: float          # Agent's self-assessed confidence
    tool_calls: list[str]      # Which tools were used
    has_definition: bool
    has_lineage: bool
    has_path: bool
    has_stats: bool

    # For eval scoring
    status: str                # SUCCESS / NOT_FOUND / ERROR
```

### 4.6 LLM Selection

Gemini 2.5 Flash — fast, cheap, good at tool use. Same model used by Context Search agent. Configurable via `model_override` parameter.

### 4.7 Error Handling

No fallback. If the LLM call fails, times out, or returns an unparseable response, the runner returns `status="ERROR"` with the error message. This gives honest eval results and surfaces model issues immediately.

## 5. Integration with Eval Framework

### 5.1 Runner Changes

The eval `NL2MetadataRunner` delegates to the production agent:

```
Before:  question → _extract_search_term() → category routing → hardcoded API calls
After:   question → NL2MetadataAgent → LLM tool selection → API calls → structured result
```

The eval runner becomes a thin wrapper that:
1. Instantiates the agent with an httpx client
2. Calls `agent.answer(question_text)` for each question
3. Maps `NL2MetadataAgentResult` → `NL2MetadataResult` for eval scoring

### 5.2 Eval Scoring

The existing evaluator and composite score formula remain unchanged:
- 30% entity_recall
- 20% entity_precision
- 15% intent_correct
- 10% response_type_correct
- 10% has_citations
- 10% confidence_calibrated
- 5% latency_within_sla

### 5.3 Question Set

The existing 85 questions remain unchanged for this scope. Future expansion (attribute, counting, filtering questions) deferred to a follow-up after validating the agent on the current set.

## 6. New Capabilities Unlocked

| Capability | How |
|-----------|-----|
| **Attribute queries** | Agent calls `get_entity_detail()` and reads any property |
| **Counting** | Agent uses `run_cypher("MATCH (t:table) RETURN count(t)")` |
| **Filtered search** | Agent uses `run_cypher()` with WHERE clauses on any property |
| **Column-aware search** | Agent understands "column" in question → calls `get_table_columns()` |
| **Multi-hop reasoning** | Agent chains: search → get detail → follow relationship → get detail |
| **Abstract concept resolution** | Agent resolves "customer lifetime value" via glossary before searching tables |
| **Negation** | Agent uses `run_cypher()` with `WHERE NOT EXISTS` or `WHERE x IS NULL` |
| **Flexible path finding** | Agent extracts entity names from question text, resolves via search, then calls `find_path()` |
| **Property discovery** | Agent calls `get_entity_detail()` for timestamps, descriptions, tags, etc. |

## 7. Implementation Plan

### Phase 1: Cypher Endpoint
1. Create `knowledge_extraction/api/routers/cypher.py` — read-only Cypher query endpoint with security guardrails
2. Register router in `main.py`
3. Tests for read-only enforcement and row limits

### Phase 2: Agent Core
4. Create `knowledge_extraction/nl2metadata/__init__.py`
5. Create `knowledge_extraction/nl2metadata/tools.py` — tool functions following `context_search/tools.py` pattern
6. Create `knowledge_extraction/nl2metadata/agent.py` — ADK agent definition with instruction and output schema
7. Create `knowledge_extraction/nl2metadata/runner.py` — thin orchestrator

### Phase 3: Eval Integration
8. Update `knowledge_extraction/eval/nl2metadata/runner.py` to delegate to the new agent
9. Run eval, compare against baseline (63.5% success / 67.9% composite)
10. Tune agent instruction based on failure analysis

### Phase 4: API Exposure ✅
11. `POST /api/v1/nl2metadata/ask` endpoint (`knowledge_extraction/api/routers/nl2metadata.py`)
12. Returns structured answer + tool call trace; multi-turn follow-ups supported via `conversation_id`

## 8. Success Criteria

| Metric | Current | Target |
|--------|---------|--------|
| Success rate | 63.5% | >85% |
| Composite score | 67.9% | >80% |
| schema_discovery success | 41% | >75% |
| column_context success | 0% | >70% |
| path_finding success | 14% | >70% |
| Error rate | 0% | <5% |
| Avg latency | 48ms | <2000ms |
