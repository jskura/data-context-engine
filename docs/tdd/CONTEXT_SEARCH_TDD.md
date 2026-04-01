# Context Search — Technical Design Document

**Component**: Context Search (ADK Agent replacing Context Package Builder)
**PRD**: `docs/design/SUPER_SEARCH_PRD.md`
**Author**: Claude Code
**Date**: 2026-04-01
**Status**: Draft
**Version**: 1.0
**Depends on**: Google ADK (`google-adk`), Graph API (port 8000), Vertex AI ADC

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Architecture Overview](#2-architecture-overview)
3. [Module Structure & File Inventory](#3-module-structure--file-inventory)
4. [Data Models](#4-data-models)
5. [Implementation: ADK Tools](#5-implementation-adk-tools)
6. [Implementation: Agent Definition](#6-implementation-agent-definition)
7. [Implementation: Runner & SSE Streaming](#7-implementation-runner--sse-streaming)
8. [Implementation: API Endpoint](#8-implementation-api-endpoint)
9. [Implementation: New Graph API Endpoints](#9-implementation-new-graph-api-endpoints)
10. [Consumer Migration](#10-consumer-migration)
11. [Legacy Code Deletion](#11-legacy-code-deletion)
12. [UI Changes](#12-ui-changes)
13. [Eval Framework Updates](#13-eval-framework-updates)
14. [Configuration](#14-configuration)
15. [Error Handling & Timeouts](#15-error-handling--timeouts)
16. [Testing Strategy](#16-testing-strategy)
17. [Implementation Sequence](#17-implementation-sequence)
18. [Risk Assessment](#18-risk-assessment)

---

## 1. Executive Summary

### 1.1 What We Are Building

An ADK agent (`context_search/`) that replaces the fixed 7-step context package builder. The agent uses `gemini-2.5-flash` (per-request overridable) to dynamically orchestrate 10 HTTP tools that query the existing Graph API. Results stream to the UI via SSE. All consumers migrate in a single big-bang PR.

### 1.2 Key Design Decisions (from PRD)

| Decision | Resolution |
|----------|-----------|
| Naming | `context_search` — API: `/deep/context-search` |
| Tool binding | HTTP to REST API (configurable base URL) |
| Output format | Two-agent pipeline — Agent 1 (tools, free reasoning) → Agent 2 (output_schema, structured JSON) |
| Model | Per-request override (default `gemini-2.5-flash`) |
| Streaming | SSE for tool call events |
| Migration | Big bang — all consumers + legacy deletion in one PR |
| Regex | Fully deleted — agent handles all concept extraction |
| Observability | Full transparency — all tool calls visible in UI |

### 1.3 Scope Boundaries

**In scope:**
- New `knowledge_extraction/context_search/` package (7 files)
- New API endpoint `POST /deep/context-search` with SSE support
- Two new Graph API endpoints (`GET /deep/examples`, `GET /deep/sql-guidance`)
- Consumer migration (6 consumers)
- Legacy code deletion (`context/generator.py`, `traversal.py`, `packaging.py`, `extraction.py`, `extraction_strategies/`, `projector.py`, `projection_models.py`)
- UI page replacement (`Context` → `Context Search`)
- Eval framework dual-engine support

**Out of scope:**
- Changes to graph primitives (fast.py, embeddings, pathfinder, glossary)
- Agent session memory across requests
- `relate_terms` tool (deferred pending eval)
- `get_subgraph` tool (deferred pending eval)

---

## 2. Architecture Overview

### 2.1 Component Diagram

```
┌──────────────────────────────────────────────────────────────────┐
│                     API Layer (deep.py)                           │
│  POST /deep/context-search                                       │
│  ├── Non-streaming: returns ContextSearchResponse JSON           │
│  └── Streaming (stream=true): SSE events + final result          │
└──────────────────┬───────────────────────────────────────────────┘
                   │
┌──────────────────▼───────────────────────────────────────────────┐
│               ContextSearchRunner                                │
│  ├── Creates fresh ADK Agents per request (stateless)            │
│  ├── Creates httpx.AsyncClient per run (closed after)            │
│  ├── Injects user_role into system prompt                        │
│  ├── Uses Task + Queue pattern for timeout                       │
│  ├── Streams events via async generator (SSE mode)               │
│  └── Two-agent pipeline:                                         │
│       Agent 1 (search) → Agent 2 (formatter)                    │
└──────────────────┬───────────────────────────────────────────────┘
                   │
          ┌────────┴────────┐
          │                 │
┌─────────▼──────────┐  ┌──▼──────────────────────────────────────┐
│  Agent 1: Search   │  │  Agent 2: Formatter                     │
│  model: per-request│  │  model: always gemini-2.5-flash         │
│  tools: 10 HTTP    │  │  tools: none                            │
│  output_schema: ∅  │  │  output_schema: ContextSearchResultSchema│
│  (free reasoning)  │  │  (structured JSON only)                 │
└─────────┬──────────┘  └─────────────────────────────────────────┘
          │
  ┌───────┼───────┐
  │       │       │
┌─▼──┐ ┌─▼──┐ ┌─▼──┐   (10 tools, all via HTTP)
│ T1 │ │ T2 │ │ TN │
└─┬──┘ └─┬──┘ └─┬──┘
  │      │      │
┌─▼──────▼──────▼──────────────────────────────────────────────────┐
│              httpx.AsyncClient (per-runner, closed after run)     │
│              Base URL: configurable (default localhost:8000)      │
└──────────────────────────┬───────────────────────────────────────┘
                           │
┌──────────────────────────▼───────────────────────────────────────┐
│              Graph API (port 8000)                                │
│              18 REST routers + Neo4j                             │
└──────────────────────────────────────────────────────────────────┘
```

### 2.2 Two-Agent Pipeline

ADK's `output_schema` disables tool use. To get structured output from a tool-using agent, we use a two-agent pipeline:

- **Agent 1 (Search Agent)**: Has 10 HTTP tools, no `output_schema`. Freely reasons and calls tools. Produces a text summary of findings.
- **Agent 2 (Formatter Agent)**: Has `output_schema=ContextSearchResultSchema`, no tools. Takes Agent 1's text output and formats it into the structured JSON response.

Agent 2 always uses `gemini-2.5-flash` regardless of Agent 1's model (its job is simple formatting).

### 2.3 Request Flow

```
1. Client → POST /deep/context-search {question, user_role, model, stream}
2. deep.py → ContextSearchRunner.run(question, user_role, model, timeout)
3. Runner → creates httpx.AsyncClient (per-run lifecycle)
4. Runner → create_search_agent(config, user_role, model)
5. Runner → spawns asyncio.Task for agent execution
6. Runner → consumes events from asyncio.Queue (with timeout)
7. Agent 1 → LLM Turn 1: reads question, decides first tools
8. Agent 1 → Tool calls (HTTP to Graph API) → results back to agent
9. Agent 1 → LLM Turn 2-N: iterates based on results
10. Agent 1 → Final text response with findings
11. Runner → create_formatter_agent(config) [model: gemini-2.5-flash]
12. Agent 2 → Takes Agent 1's text, returns structured JSON via output_schema
13. Runner → ContextSearchResult + tool_calls metadata
14. Runner → closes httpx.AsyncClient
15. deep.py → ContextSearchResponse to client

If stream=true:
  Steps 7-10 emit SSE events (tool_call, tool_result, reasoning)
  Step 12 emits final result event
```

---

## 3. Module Structure & File Inventory

### 3.1 New Files

```
knowledge_extraction/context_search/
├── __init__.py              # Package exports
├── agent.py                 # Search Agent definition + system prompt
├── formatter.py             # Formatter Agent (output_schema, no tools)
├── config.py                # ContextSearchConfig dataclass
├── models.py                # ContextSearchResult, SearchTable, SearchJoin, etc.
├── runner.py                # ContextSearchRunner (two-agent pipeline, SSE, timeout)
├── tools.py                 # 10 HTTP tool functions (receive httpx client)
└── output_schema.py         # Pydantic model for ADK output_schema
```

### 3.2 Modified Files

| File | Change |
|------|--------|
| `api/routers/deep.py` | Add `POST /deep/context-search` endpoint, add `GET /deep/examples`, add `GET /deep/sql-guidance`. Remove `POST /context/generate` and all its dependencies. |
| `api/routers/__init__.py` | Update router imports if needed |
| `nl2sql_service/api/dependencies.py` | Switch to `/deep/context-search` |
| `ca_service/clients/graph_client.py` | Switch to `/deep/context-search` |
| `chrome-plugin/src/background/api-client.ts` | Switch to `/deep/context-search` |
| `knowledge_extraction/mcp/kg_context_server.py` | `generate_context` tool calls `/deep/context-search` via HTTP |
| `knowledge_extraction/mcp/kg_nl2sql_server.py` | Update if it references old endpoint directly |
| `knowledge_extraction/eval/context/runner.py` | Point to `/deep/context-search` |
| `knowledge_extraction/eval/context/deterministic_evaluator.py` | Adapt to `ContextSearchResult` shape |
| `scripts/context_eval.py` | Update endpoint |
| `ui/src/pages/Context.tsx` | Replace with Context Search page |
| `ui/src/api/deep.ts` | Replace `generateContext()` with `contextSearch()` |
| `ui/src/components/context/*.tsx` | Replace pipeline components with agent trace components |

### 3.3 Deleted Files

| File | Lines | Reason |
|------|-------|--------|
| `context/generator.py` | 2,194 | Replaced by agent |
| `context/traversal.py` | 2,832 | Replaced by agent + tools |
| `context/packaging.py` | 1,175 | Replaced by agent |
| `context/extraction.py` | 717 | Replaced by agent (no regex) |
| `context/projector.py` | 416 | No component projection needed |
| `context/projection_models.py` | 95 | No component projection needed |
| `context/extraction_strategies/__init__.py` | 25 | Regex deleted |
| `context/extraction_strategies/base.py` | 52 | Regex deleted |
| `context/extraction_strategies/calibration.py` | 50 | Regex deleted |
| `context/extraction_strategies/config.py` | 80 | Regex deleted |
| `context/extraction_strategies/embedding_strategy.py` | 359 | Regex deleted |
| `context/extraction_strategies/llm_hybrid_strategy.py` | 338 | Regex deleted |
| `context/extraction_strategies/regex_strategy.py` | 46 | Regex deleted |
| `context/extraction_strategies/vocabulary.py` | 375 | Regex deleted |
| **Total** | **~8,754** | |

### 3.4 Preserved Files

| File | Reason |
|------|--------|
| `context/models.py` | Enums (`ConfidenceLevel`, `ColumnRole`, etc.) reused. Dataclasses adapted or replaced. |
| `context/subgraph.py` | May become a tool later. Not deleted yet. |
| `context/__init__.py` | Updated to export new package |
| `context/formatters/` | Preserved if used elsewhere |

---

## 4. Data Models

### 4.1 ContextSearchResult (output_schema)

```python
# context_search/output_schema.py
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any


class SearchColumnSchema(BaseModel):
    name: str
    data_type: Optional[str] = None
    description: Optional[str] = None
    is_key: bool = False
    relevance: Optional[str] = None  # Why this column matters


class SearchTableSchema(BaseModel):
    entity_id: str
    name: str
    description: Optional[str] = None
    dataset: Optional[str] = None
    columns: List[SearchColumnSchema] = Field(default_factory=list)
    relevance_reasoning: str = ""  # Why this table was selected
    confidence: float = 0.0


class SearchJoinSchema(BaseModel):
    from_table: str
    to_table: str
    join_condition: str  # e.g. "dim_customers.customer_id = fct_orders.customer_id"
    confidence: float = 0.0
    source: str = "agent"  # foreign_key, query_history, inferred


class SearchConceptSchema(BaseModel):
    concept: str
    resolved_entity_id: Optional[str] = None
    resolved_name: Optional[str] = None
    definition: Optional[str] = None
    confidence: float = 0.0


class ExampleQuerySchema(BaseModel):
    natural_language: str
    sql: str
    tables_used: List[str] = Field(default_factory=list)


class ContextSearchResultSchema(BaseModel):
    """Schema for ADK output_schema — constrains agent's final response."""
    tables: List[SearchTableSchema]
    joins: List[SearchJoinSchema] = Field(default_factory=list)
    concepts: List[SearchConceptSchema] = Field(default_factory=list)
    example_queries: List[ExampleQuerySchema] = Field(default_factory=list)
    sql_guidance: Dict[str, str] = Field(default_factory=dict)
    confidence: float = Field(ge=0.0, le=1.0)
    reasoning: str = ""
```

This Pydantic `BaseModel` is passed directly to Agent 2 (Formatter Agent) via `Agent(output_schema=ContextSearchResultSchema)`. ADK accepts Pydantic classes natively and validates the output via `model_validate_json()`. Agent 1 (Search Agent) does NOT use this schema — it reasons freely with tools and produces unstructured text.

### 4.2 ContextSearchResult (internal dataclass)

```python
# context_search/models.py
@dataclass
class ContextSearchResult:
    """Full result including runner-populated metadata."""
    question: str
    tables: List[SearchTable]
    joins: List[SearchJoin]
    concepts: List[SearchConcept]
    example_queries: List[ExampleQuery]
    sql_guidance: Dict[str, str]
    confidence: float
    reasoning: str
    tool_calls: List[ToolCallRecord]  # Populated by runner, not agent
    processing_time_ms: float         # Populated by runner
    model_used: str                   # Populated by runner
    error: Optional[str] = None
```

### 4.3 API Models

```python
# In context_search/models.py
class ContextSearchRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=2000)
    user_role: Optional[str] = None
    max_tables: int = Field(default=10, ge=1, le=50)
    timeout: Optional[float] = Field(default=None, ge=1.0, le=120.0)
    model: Optional[str] = None  # Override default model
    stream: bool = False          # Enable SSE streaming

class ContextSearchResponse(BaseModel):
    success: bool
    result: Optional[Dict[str, Any]] = None
    processing_time_ms: float = 0.0
    error: Optional[str] = None
```

### 4.4 SSE Event Types

```python
class SSEEventType(str, Enum):
    TOOL_CALL = "tool_call"       # Agent is calling a tool
    TOOL_RESULT = "tool_result"   # Tool returned a result
    REASONING = "reasoning"       # Agent's intermediate reasoning text
    RESULT = "result"             # Final structured result
    ERROR = "error"               # Error occurred

@dataclass
class SSEEvent:
    event_type: SSEEventType
    data: Dict[str, Any]
    timestamp: float
```

---

## 5. Implementation: ADK Tools

### 5.1 HTTP Client Setup

The httpx client is created per-runner invocation and passed to tool functions. No module-level singleton — clean lifecycle, no connection leaks.

```python
# context_search/tools.py
import httpx
import logging

logger = logging.getLogger(__name__)

# Tools receive the client as a closure variable, not a global.
# The runner creates the client and binds it when registering tools.
# See Section 7 for how the runner injects the client.

def create_tools(client: httpx.AsyncClient) -> list:
    """Create tool functions bound to a specific httpx client."""
    # Each tool function below is defined inside this factory
    # so it closes over `client`. See individual tools below.
    ...  # Full implementations follow in 5.2
```

### 5.2 Tool Functions

Each tool is an `async def` that calls the Graph API via HTTP and returns a dict. ADK auto-discovers the function signature and docstring for the tool schema.

**Tool 1: search_tables**
```python
async def search_tables(query: str, limit: int = 10) -> dict:
    """Search for database tables by keyword. Returns matching tables
    with names, descriptions, key columns, and confidence scores.

    Args:
        query: Search keyword (e.g. "customers", "revenue", "orders")
        limit: Maximum results (default 10)
    """
    # client is closed over from create_tools()
    resp = await client.get("/fast/tables/search", params={"q": query, "limit": limit})
    resp.raise_for_status()
    return resp.json()
```

**Tool 2: search_entities**
```python
async def search_entities(
    query: str,
    entity_types: str | None = None,
    limit: int = 10,
) -> dict:
    """Search across all entity types (tables, columns, glossary terms, metrics).
    Broader than search_tables.

    Args:
        query: Search keyword
        entity_types: Comma-separated types to filter (e.g. "glossary_term,metric")
        limit: Maximum results (default 10)
    """
    # client is closed over from create_tools()
    params: dict = {"q": query, "limit": limit}
    if entity_types:
        params["entity_types"] = entity_types.split(",")
    resp = await client.get("/fast/search", params=params)
    resp.raise_for_status()
    return resp.json()
```

**Tool 3: find_similar_entities**
```python
async def find_similar_entities(
    text: str,
    entity_types: str | None = None,
    limit: int = 10,
) -> dict:
    """Find entities semantically similar to the given text using vector
    embeddings. Use when keyword search misses results — embeddings catch
    synonyms (e.g. "income" finds "revenue").

    Args:
        text: Natural language text to find similar entities for
        entity_types: Comma-separated types (e.g. "table,glossary_term")
        limit: Maximum results (default 10)
    """
    # client is closed over from create_tools()
    params: dict = {"q": text, "limit": limit, "mode": "semantic"}
    if entity_types:
        params["entity_types"] = entity_types.split(",")
    resp = await client.get("/embeddings/search", params=params)
    resp.raise_for_status()
    return resp.json()
```

**Tool 4: resolve_business_term**
```python
async def resolve_business_term(term: str, role: str | None = None) -> dict:
    """Resolve a business term to its glossary definition, SQL expression,
    and mapped physical tables. Supports role-based disambiguation.

    Args:
        term: Business term (e.g. "revenue", "churn rate", "MRR")
        role: User role for disambiguation (sales/marketing/finance/engineering/data/executive)
    """
    # client is closed over from create_tools()
    params: dict = {"term": term}
    if role:
        params["role"] = role
    resp = await client.get("/fast/terms/resolve", params=params)
    resp.raise_for_status()
    return resp.json()
```

**Tool 5: get_table_columns**
```python
async def get_table_columns(table_id: str, keyword: str | None = None) -> dict:
    """Get all columns for a specific table, including data types and descriptions.
    Use after finding relevant tables to understand their full schema.

    Args:
        table_id: Table entity ID or name
        keyword: Optional keyword to filter columns
    """
    # client is closed over from create_tools()
    params: dict = {"context": table_id, "limit": 50}
    if keyword:
        params["filter_keyword"] = keyword
    resp = await client.get("/fast/columns/suggest", params=params)
    resp.raise_for_status()
    return resp.json()
```

**Tool 6: discover_joins**
```python
async def discover_joins(table_id: str, limit: int = 10) -> dict:
    """Discover tables that can be joined with the specified table.
    Finds foreign key relationships and historical query patterns.

    Args:
        table_id: Table entity ID to find joins for
        limit: Maximum joins to return (default 10)
    """
    # client is closed over from create_tools()
    resp = await client.get(
        f"/fast/tables/{table_id}/joins",
        params={"limit": limit},
    )
    resp.raise_for_status()
    return resp.json()
```

**Tool 7: find_graph_path**
```python
async def find_graph_path(
    source_id: str,
    target_id: str,
    max_hops: int = 4,
) -> dict:
    """Find the shortest path between two entities in the knowledge graph.
    Use to discover indirect relationships between entities.

    Args:
        source_id: Source entity ID
        target_id: Target entity ID
        max_hops: Maximum path length (default 4)
    """
    # client is closed over from create_tools()
    resp = await client.get(
        "/paths/find",
        params={
            "source_id": source_id,
            "target_id": target_id,
            "max_hops": max_hops,
        },
    )
    resp.raise_for_status()
    return resp.json()
```

**Tool 8: browse_glossary**
```python
async def browse_glossary(query: str) -> dict:
    """Search the business glossary for terms, definitions, and synonyms.

    Args:
        query: Search text (e.g. "revenue", "customer lifetime")
    """
    # client is closed over from create_tools()
    resp = await client.get("/glossary/search", params={"q": query})
    resp.raise_for_status()
    return resp.json()
```

**Tool 9: get_example_queries** (new endpoint needed — see Section 9)
```python
async def get_example_queries(table_ids: str, limit: int = 5) -> dict:
    """Get example SQL queries that use the specified tables.
    Useful for showing the user how these tables are typically queried.

    Args:
        table_ids: Comma-separated table entity IDs
        limit: Maximum examples (default 5)
    """
    # client is closed over from create_tools()
    resp = await client.get(
        "/deep/examples",
        params={"table_ids": table_ids, "limit": limit},
    )
    resp.raise_for_status()
    return resp.json()
```

**Tool 10: get_sql_guidance** (new endpoint needed — see Section 9)
```python
async def get_sql_guidance(table_ids: str) -> dict:
    """Get SQL guidance for the specified tables: metric expressions,
    common WHERE patterns, recommended aggregations.

    Args:
        table_ids: Comma-separated table entity IDs
    """
    # client is closed over from create_tools()
    resp = await client.get(
        "/deep/sql-guidance",
        params={"table_ids": table_ids},
    )
    resp.raise_for_status()
    return resp.json()
```

### 5.3 Tool Registry

```python
ALL_TOOLS = [
    search_tables,
    search_entities,
    find_similar_entities,
    resolve_business_term,
    get_table_columns,
    discover_joins,
    find_graph_path,
    browse_glossary,
    get_example_queries,
    get_sql_guidance,
]
```

---

## 6. Implementation: Agent Definition

### 6.1 System Prompt

```python
# context_search/agent.py

SYSTEM_INSTRUCTION = """\
You are Context Search, a knowledge graph search agent. Your job is to find
the most relevant database tables, columns, join paths, and business context
for a user's natural language question about their data.

## Your approach

1. **Understand the question** — identify business concepts, entities, metrics,
   dimensions, filters, and temporal references.
2. **Search broadly first** — use `search_tables` and `browse_glossary` to find
   keyword matches. Try `find_similar_entities` for semantic matches when
   keywords miss.
3. **Resolve business terms** — use `resolve_business_term` for domain-specific
   terms (e.g., "MRR", "churn", "revenue") to find definitions and mapped tables.
4. **Get column details** — use `get_table_columns` for full schema when you
   need to verify a table has the right columns.
5. **Discover joins** — once you have 2+ tables, call `discover_joins` to find
   how they connect.
6. **Use graph paths** — if you need to understand how two entities relate but
   they're not directly connected, use `find_graph_path`.
7. **Enrich with examples** — call `get_example_queries` and `get_sql_guidance`
   for the final table set.

## Rules

- Return ONLY tables genuinely relevant to answering the question.
- Prefer fact/transaction tables for metrics or aggregations.
- Include dimension tables when joins are needed for filtering or grouping.
- When a business term is ambiguous, note the ambiguity and pick the most
  likely interpretation given the user's role.
- Aim for 3-7 tables — enough for a complete answer but not noisy.
- Always discover joins between your recommended tables.
- If a glossary term says "always use X" or "do not use Y", follow that guidance.
- Be efficient — don't call the same tool twice with the same arguments.
"""
```

### 6.2 Search Agent Factory

```python
from google.adk.agents import Agent
from google.genai import types as genai_types
from .config import ContextSearchConfig


def create_search_agent(
    config: ContextSearchConfig,
    tools: list,
    user_role: str | None = None,
    model_override: str | None = None,
) -> Agent:
    """Create Agent 1 (Search Agent) — has tools, no output_schema."""
    instruction = SYSTEM_INSTRUCTION
    if user_role:
        instruction += f"\n\n## User Role\nThe user's role is **{user_role}**. "
        instruction += (
            "Prioritize tables and metrics relevant to this role. "
            "When resolving ambiguous terms, prefer interpretations "
            "aligned with this role's domain."
        )

    instruction += """

## Final Output Format

When you have gathered enough information, write a comprehensive text summary
of your findings. Include ALL of the following in your final message:
- Every table you recommend (with entity_id, name, dataset, description)
- For each table: relevant columns with data types
- Join conditions between tables
- Business concepts you resolved (with definitions and mapped entities)
- Example queries if found
- SQL guidance (metric expressions, aggregation patterns)
- Your confidence level (0.0 to 1.0)
- Your reasoning for the overall search strategy

Be thorough — this text will be formatted into structured JSON by a downstream process.
"""

    model = model_override or config.model

    return Agent(
        name=config.agent_name,
        model=model,
        instruction=instruction,
        tools=tools,
        generate_content_config=genai_types.GenerateContentConfig(
            temperature=config.temperature,
        ),
    )
```

### 6.3 Formatter Agent

```python
# context_search/formatter.py
from google.adk.agents import Agent
from google.genai import types as genai_types
from .output_schema import ContextSearchResultSchema


FORMATTER_INSTRUCTION = """\
You are a JSON formatter. You receive a detailed text summary of a knowledge
graph search and must extract ALL information into the structured JSON schema.

Rules:
- Extract EVERY table, column, join, concept, example query mentioned in the text
- Preserve entity IDs, confidence scores, and reasoning exactly as stated
- If a field is not mentioned, use appropriate defaults (empty list, 0.0, "")
- Do NOT invent information not present in the input text
- Do NOT omit information that IS present in the input text
"""


def create_formatter_agent() -> Agent:
    """Create Agent 2 (Formatter) — no tools, has output_schema.
    Always uses gemini-2.5-flash regardless of search agent model."""
    return Agent(
        name="context_search_formatter",
        model="gemini-2.5-flash",
        instruction=FORMATTER_INSTRUCTION,
        output_schema=ContextSearchResultSchema,
        generate_content_config=genai_types.GenerateContentConfig(
            temperature=0.0,  # Deterministic formatting
        ),
    )
```

---

## 7. Implementation: Runner & SSE Streaming

### 7.1 ContextSearchRunner

Uses Task + Queue pattern for timeout, two-agent pipeline, and per-runner httpx client.

```python
# context_search/runner.py
import asyncio
import json
import logging
import time
from typing import AsyncGenerator

import httpx
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types as genai_types

from .agent import create_search_agent
from .formatter import create_formatter_agent
from .config import ContextSearchConfig
from .models import ContextSearchResult, ToolCallRecord, SSEEvent, SSEEventType
from .tools import create_tools

logger = logging.getLogger(__name__)


class ContextSearchRunner:
    def __init__(self, config: ContextSearchConfig | None = None):
        self._config = config or ContextSearchConfig()

    async def run(
        self,
        question: str,
        user_role: str | None = None,
        max_tables: int = 10,
        model: str | None = None,
        timeout: float | None = None,
    ) -> ContextSearchResult:
        """Run two-agent pipeline, return final result."""
        tool_calls = []
        result = None
        async for event in self.run_stream(question, user_role, max_tables, model, timeout):
            if event.event_type == SSEEventType.TOOL_CALL:
                tool_calls.append(ToolCallRecord(
                    tool_name=event.data.get("tool", ""),
                    arguments=event.data.get("args", {}),
                ))
            elif event.event_type == SSEEventType.TOOL_RESULT:
                if tool_calls:
                    tool_calls[-1].duration_ms = event.data.get("duration_ms", 0)
            elif event.event_type == SSEEventType.RESULT:
                result = event.data.get("result")
            elif event.event_type == SSEEventType.ERROR:
                return ContextSearchResult(
                    question=question,
                    error=event.data.get("error"),
                    tool_calls=tool_calls,
                    model_used=model or self._config.model,
                    processing_time_ms=event.data.get("elapsed_ms", 0),
                )
        if result is None:
            return ContextSearchResult(
                question=question,
                error="Agent produced no result",
                tool_calls=tool_calls,
                model_used=model or self._config.model,
            )
        return result

    async def run_stream(
        self,
        question: str,
        user_role: str | None = None,
        max_tables: int = 10,
        model: str | None = None,
        timeout: float | None = None,
    ) -> AsyncGenerator[SSEEvent, None]:
        """Run two-agent pipeline with SSE streaming via Task + Queue."""
        start_ns = time.monotonic_ns()
        timeout = timeout or self._config.timeout_seconds
        queue: asyncio.Queue[SSEEvent | None] = asyncio.Queue()

        # Per-runner httpx client — closed after run
        async with httpx.AsyncClient(
            base_url=self._config.graph_api_base_url,
            timeout=10.0,
        ) as http_client:
            tools = create_tools(http_client)

            # --- Phase 1: Search Agent (has tools, no output_schema) ---
            search_agent = create_search_agent(
                self._config, tools, user_role, model,
            )
            session_service = InMemorySessionService()
            search_runner = Runner(
                agent=search_agent,
                app_name=self._config.app_name,
                session_service=session_service,
            )
            session = await session_service.create_session(
                app_name=self._config.app_name,
                user_id="context_search_user",
            )

            prompt = question
            if max_tables != 10:
                prompt += f"\n\n(Limit to at most {max_tables} tables.)"

            user_msg = genai_types.Content(
                role="user",
                parts=[genai_types.Part(text=prompt)],
            )

            # Spawn agent execution as a Task, emit events to Queue
            search_text = ""

            async def _run_search():
                nonlocal search_text
                try:
                    async for event in search_runner.run_async(
                        user_id="context_search_user",
                        session_id=session.id,
                        new_message=user_msg,
                    ):
                        # Emit tool call events
                        if event.actions and event.actions.tool_calls:
                            for tc in event.actions.tool_calls:
                                await queue.put(SSEEvent(
                                    event_type=SSEEventType.TOOL_CALL,
                                    data={
                                        "tool": tc.name if hasattr(tc, 'name') else str(tc),
                                        "args": tc.args if hasattr(tc, 'args') else {},
                                    },
                                    timestamp=time.time(),
                                ))

                        # Emit tool results
                        if event.actions and event.actions.tool_results:
                            for tr in event.actions.tool_results:
                                await queue.put(SSEEvent(
                                    event_type=SSEEventType.TOOL_RESULT,
                                    data={
                                        "tool": tr.tool_name if hasattr(tr, 'tool_name') else "",
                                        "duration_ms": 0,
                                    },
                                    timestamp=time.time(),
                                ))

                        # Capture agent's text output
                        if event.content and event.content.parts:
                            for part in event.content.parts:
                                if hasattr(part, 'text') and part.text:
                                    search_text += part.text
                                    await queue.put(SSEEvent(
                                        event_type=SSEEventType.REASONING,
                                        data={"text": part.text},
                                        timestamp=time.time(),
                                    ))
                except Exception as e:
                    await queue.put(SSEEvent(
                        event_type=SSEEventType.ERROR,
                        data={"error": str(e), "elapsed_ms": _elapsed_ms(start_ns)},
                        timestamp=time.time(),
                    ))
                finally:
                    await queue.put(None)  # Sentinel: search phase done

            task = asyncio.create_task(_run_search())

            # Consume events from queue with timeout
            try:
                while True:
                    event = await asyncio.wait_for(queue.get(), timeout=timeout)
                    if event is None:
                        break  # Search phase complete
                    yield event
                    if event.event_type == SSEEventType.ERROR:
                        return
            except asyncio.TimeoutError:
                task.cancel()
                yield SSEEvent(
                    event_type=SSEEventType.ERROR,
                    data={"error": f"Agent timed out after {timeout}s",
                          "elapsed_ms": _elapsed_ms(start_ns)},
                    timestamp=time.time(),
                )
                return

            if not search_text:
                yield SSEEvent(
                    event_type=SSEEventType.ERROR,
                    data={"error": "Search agent produced no text",
                          "elapsed_ms": _elapsed_ms(start_ns)},
                    timestamp=time.time(),
                )
                return

            # --- Phase 2: Formatter Agent (output_schema, no tools) ---
            formatter_agent = create_formatter_agent()
            formatter_runner = Runner(
                agent=formatter_agent,
                app_name="context_search_formatter",
                session_service=session_service,
            )
            formatter_session = await session_service.create_session(
                app_name="context_search_formatter",
                user_id="formatter_user",
            )

            formatter_msg = genai_types.Content(
                role="user",
                parts=[genai_types.Part(text=search_text)],
            )

            structured_output = None
            async for event in formatter_runner.run_async(
                user_id="formatter_user",
                session_id=formatter_session.id,
                new_message=formatter_msg,
            ):
                if event.content and event.content.parts:
                    for part in event.content.parts:
                        if hasattr(part, 'text') and part.text:
                            structured_output = part.text

            # Parse formatter output
            elapsed_ms = _elapsed_ms(start_ns)
            if structured_output:
                try:
                    result = ContextSearchResult.from_json(
                        structured_output,
                        question=question,
                        model_used=model or self._config.model,
                        processing_time_ms=elapsed_ms,
                    )
                    yield SSEEvent(
                        event_type=SSEEventType.RESULT,
                        data={"result": result.to_dict()},
                        timestamp=time.time(),
                    )
                except Exception as e:
                    yield SSEEvent(
                        event_type=SSEEventType.ERROR,
                        data={"error": f"Failed to parse formatter output: {e}",
                              "elapsed_ms": elapsed_ms},
                        timestamp=time.time(),
                    )
            else:
                yield SSEEvent(
                    event_type=SSEEventType.ERROR,
                    data={"error": "Formatter agent produced no output",
                          "elapsed_ms": elapsed_ms},
                    timestamp=time.time(),
                )


def _elapsed_ms(start_ns: int) -> float:
    return (time.monotonic_ns() - start_ns) // 1_000_000
```

**Key design points:**
- **Task + Queue**: Search agent runs in an `asyncio.Task`, emits `SSEEvent`s to an `asyncio.Queue`. Consumer calls `queue.get()` with `wait_for()` for timeout.
- **Per-runner httpx**: Client created in `async with` block, closed after both agents finish.
- **Two-phase execution**: Phase 1 (search) streams events to UI. Phase 2 (formatter) runs silently, emits final result.
- **Timeout**: Applies to search phase only. Formatter phase is fast (single LLM call, no tools).

Note: The exact ADK event structure (`event.actions.tool_calls`, etc.) will be refined during implementation based on the actual ADK API. The pseudocode above shows the pattern.

---

## 8. Implementation: API Endpoint

### 8.1 Non-Streaming Endpoint

```python
# In api/routers/deep.py

@router.post(
    "/context-search",
    response_model=ContextSearchResponse,
    summary="Context Search — agentic graph search",
)
async def context_search(
    request: ContextSearchRequest = Body(...),
    runner: ContextSearchRunner = Depends(get_context_search_runner),
) -> ContextSearchResponse:
    if request.stream:
        return StreamingResponse(
            _stream_events(runner, request),
            media_type="text/event-stream",
        )

    result = await runner.run(
        question=request.question,
        user_role=request.user_role,
        max_tables=request.max_tables,
        model=request.model,
        timeout=request.timeout,
    )
    return ContextSearchResponse(
        success=result.error is None,
        result=result.to_dict(),
        processing_time_ms=result.processing_time_ms,
        error=result.error,
    )


async def _stream_events(runner, request):
    async for event in runner.run_stream(
        question=request.question,
        user_role=request.user_role,
        max_tables=request.max_tables,
        model=request.model,
        timeout=request.timeout,
    ):
        yield f"event: {event.event_type.value}\ndata: {json.dumps(event.data)}\n\n"
```

### 8.2 Dependency Injection

```python
def get_context_search_runner() -> ContextSearchRunner:
    config = ContextSearchConfig()
    return ContextSearchRunner(config)
```

---

## 9. Implementation: New Graph API Endpoints

Two new endpoints extracted from the legacy pipeline's Cypher queries.

### 9.1 GET /deep/examples

Extracted from `ExampleQueryFinder.find_similar_queries()` in `traversal.py:2733-2800`.

```python
@router.get("/examples", summary="Find example queries for tables")
async def get_examples(
    table_ids: str = Query(..., description="Comma-separated table IDs"),
    limit: int = Query(default=5, ge=1, le=20),
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
) -> Dict[str, Any]:
    ids = [t.strip() for t in table_ids.split(",")]
    query = """
    MATCH (e:ExampleQuery)
    WHERE any(table IN e.tables_used WHERE table IN $table_ids)
    RETURN e.natural_language as natural_language,
           e.sql as sql,
           e.tables_used as tables_used,
           e.verified as verified,
           e.success_rate as success_rate
    ORDER BY CASE WHEN e.verified THEN 1 ELSE 2 END,
             e.success_rate DESC
    LIMIT $limit
    """
    results = storage.query(query, {"table_ids": ids, "limit": limit})
    return {"examples": results, "total": len(results)}
```

### 9.2 GET /deep/sql-guidance

Extracted from semantic mapping logic in `traversal.py` and `packaging.py`.

```python
@router.get("/sql-guidance", summary="Get SQL guidance for tables")
async def get_sql_guidance(
    table_ids: str = Query(..., description="Comma-separated table IDs"),
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
) -> Dict[str, Any]:
    ids = [t.strip() for t in table_ids.split(",")]
    # Find metrics/measures associated with these tables
    query = """
    MATCH (t:Entity)-[:HAS_MEASURE|HAS_DIMENSION|USES_MEASURE*1..2]->(m:Entity)
    WHERE (t.canonical_id IN $table_ids OR t.name IN $table_ids)
      AND m.type IN ['metric', 'dbt_metric', 'dbt_measure']
    RETURN m.name as metric_name,
           m.sql_expression as sql_expression,
           m.description as description,
           t.name as source_table
    LIMIT 20
    """
    results = storage.query(query, {"table_ids": ids})
    guidance = {}
    for r in results:
        if r.get("sql_expression"):
            guidance[r["metric_name"]] = r["sql_expression"]
    return {"guidance": guidance, "metrics": results}
```

---

## 10. Consumer Migration

### 10.1 Big Bang Changes

All changes happen in a single PR. Each consumer switches from `POST /deep/context/generate` to `POST /deep/context-search`.

**NL2SQL Service** (`nl2sql_service/api/dependencies.py`):
- Change endpoint URL
- Adapt response parsing from `ContextPackage` shape to `ContextSearchResult` shape

**CA Service** (`ca_service/clients/graph_client.py`):
- Change endpoint URL
- Adapt `generate_context()` method to parse new response shape

**Chrome Plugin** (`chrome-plugin/src/background/api-client.ts`):
- Change endpoint URL in `generateContext()` function
- Update TypeScript types for new response shape

**MCP Server** (`knowledge_extraction/mcp/kg_context_server.py`):
- `generate_context` MCP tool now calls `/deep/context-search` via HTTP
- Update docstring to describe agent-based search

**Eval Runner** (`knowledge_extraction/eval/context/runner.py`):
- Point to `/deep/context-search`
- Adapt result parsing for deterministic evaluator

---

## 11. Legacy Code Deletion

### 11.1 Files Deleted

All files listed in Section 3.3 (8,754 lines). Delete in the same PR as the consumer migration.

### 11.2 Import Cleanup

- `context/__init__.py`: Remove exports of `ContextGenerator`, `ContextGeneratorConfig`, `ConceptExtractor`, `GraphTraverser`, etc.
- `api/routers/deep.py`: Remove `ContextGenerator` import and `POST /context/generate` endpoint
- Any test files that test deleted code

### 11.3 context/models.py Cleanup

Keep: `ConfidenceLevel`, `ColumnRole`, `IntentType`, `ConceptType`, `JoinCondition`, `ExampleQuery`
Remove: `ContextPackage`, `ContextGenerateRequest`, `ContextGenerateResponse`, `BusinessConcept`, `SemanticMapping`, `DiscoverySource`, `MatchType`, `GlossaryTermMatch`, `TraversalResult`, `UserContext`, `MeasureInfo`, `SavedQueryInfo`

Or: if too many other files reference these models, keep `models.py` intact and mark removed classes as deprecated.

---

## 12. UI Changes

### 12.1 Context Page → Context Search Page

Replace `ui/src/pages/Context.tsx` with a new Context Search page that shows:

1. **Search input** — question text + role selector + model selector
2. **Agent trace** — real-time SSE stream of tool calls (tool name, args, result summary, duration)
3. **Results panel** — tables, columns, joins, concepts, examples, confidence
4. **Reasoning** — agent's explanation of its search strategy

### 12.2 Components to Replace

| Old Component | New Component | Purpose |
|---------------|--------------|---------|
| `PackageBuilder.tsx` | `AgentTracePanel.tsx` | Shows tool calls as they happen |
| `StageTimeline.tsx` | `ToolCallTimeline.tsx` | Dynamic timeline of tool calls (not fixed 8 steps) |
| `StageDetailPanel.tsx` | `ToolResultInspector.tsx` | Expandable view of tool results |
| `TokenBudgetBar.tsx` | (removed) | No token budget concept in agent search |

### 12.3 API Client

```typescript
// ui/src/api/deep.ts
export async function contextSearch(
  params: ContextSearchRequest
): Promise<ContextSearchResponse> {
  const { data } = await api.post('/deep/context-search', params);
  return data;
}

export function contextSearchStream(
  params: ContextSearchRequest
): EventSource {
  // SSE streaming implementation
  return new EventSource(`/api/v1/deep/context-search?stream=true&...`);
}
```

---

## 13. Eval Framework Updates

### 13.1 Runner Changes

`knowledge_extraction/eval/context/runner.py`:
- Call `POST /deep/context-search` instead of `POST /deep/context/generate`
- Parse `ContextSearchResult` response shape

### 13.2 Deterministic Evaluator Adaptation

`knowledge_extraction/eval/context/deterministic_evaluator.py`:
- Map `ContextSearchResult.tables` → table IDs for F1 calculation
- Map `ContextSearchResult.concepts` → concept names for concept F1
- Map `ContextSearchResult.tables[].columns` → column names for column F1
- Map `ContextSearchResult.joins` → join pairs for join coverage
- Use `ContextSearchResult.confidence` for calibration score

### 13.3 Scripts

`scripts/context_eval.py`:
- Update `--engine` flag: only `context_search` (legacy removed)
- Before deleting legacy, run one final legacy eval run and save as baseline

---

## 14. Configuration

```python
# context_search/config.py
@dataclass
class ContextSearchConfig:
    model: str = "gemini-2.5-flash"
    max_tool_calls: int = 25
    timeout_seconds: float = 30.0
    temperature: float = 0.1
    max_tables: int = 10
    min_confidence: float = 0.3
    graph_api_base_url: str = "http://localhost:8000/api/v1"
    app_name: str = "context_search"
    agent_name: str = "context_search_agent"
```

Environment variable overrides:
- `CONTEXT_SEARCH_MODEL` → `config.model`
- `CONTEXT_SEARCH_TIMEOUT` → `config.timeout_seconds`
- `GRAPH_API_BASE_URL` → `config.graph_api_base_url`

---

## 15. Error Handling & Timeouts

### 15.1 Tool-Level Errors

Each HTTP tool call wraps `httpx` calls with error handling. The client is injected by the runner (not a global):
```python
try:
    resp = await client.get(...)
    resp.raise_for_status()
    return resp.json()
except httpx.HTTPStatusError as e:
    return {"error": f"API returned {e.response.status_code}", "detail": str(e)}
except httpx.ConnectError:
    return {"error": "Graph API unreachable"}
```

The agent sees the error dict and can decide to retry with different parameters or skip.

### 15.2 Agent-Level Timeout

`asyncio.wait_for(timeout=config.timeout_seconds)` around the entire agent execution. On timeout, return partial results (whatever the agent has collected so far) with `error = "Agent timed out"`.

### 15.3 Model Errors

If the Gemini model returns an error (rate limit, auth failure), the runner catches it and returns `ContextSearchResult(error=...)`. No fallback to regex or legacy pipeline.

---

## 16. Testing Strategy

### 16.1 Unit Tests

| Test | File | What |
|------|------|------|
| Tool HTTP calls | `tests/unit/test_context_search_tools.py` | Mock httpx, verify correct endpoints called with correct params |
| Agent creation | `tests/unit/test_context_search_agent.py` | Verify agent has correct tools, model, instruction |
| Output schema | `tests/unit/test_context_search_schema.py` | Verify ContextSearchResultSchema validates correctly |
| Config | `tests/unit/test_context_search_config.py` | Verify env var overrides, defaults |
| SSE events | `tests/unit/test_context_search_sse.py` | Verify SSE event serialization |

### 16.2 Integration Tests

| Test | File | What |
|------|------|------|
| End-to-end agent | `tests/integration/test_context_search_e2e.py` | Run agent against live Graph API + Neo4j, verify structured result |
| API endpoint | `tests/integration/test_context_search_api.py` | POST to `/deep/context-search`, verify response shape |
| SSE streaming | `tests/integration/test_context_search_stream.py` | POST with `stream=true`, verify SSE events |
| New endpoints | `tests/integration/test_deep_examples.py` | GET `/deep/examples` and `/deep/sql-guidance` |

### 16.3 Eval Tests

| Test | What |
|------|------|
| 40-question eval | Run full eval suite, compare with legacy baseline |
| Per-question regression | Flag any question with >0.05 composite drop |
| Latency check | Verify P95 < 10s |

---

## 17. Implementation Sequence

### Step 1: Package + Config + Models (no external deps)
- Create `context_search/` directory
- Write `config.py`, `models.py`, `output_schema.py`, `__init__.py`
- Write unit tests for models and config

### Step 2: Tools (requires Graph API running)
- Write `tools.py` with all 10 HTTP tool functions
- Write unit tests with mocked httpx
- Write integration tests against live Graph API

### Step 3: New Graph API Endpoints
- Add `GET /deep/examples` and `GET /deep/sql-guidance` to `deep.py`
- Write integration tests

### Step 4: Two-Agent Pipeline + Runner
- Write `agent.py` with search agent system prompt and factory
- Write `formatter.py` with formatter agent (output_schema, no tools)
- Write `runner.py` with Task+Queue pattern, two-phase execution, SSE streaming
- Write unit tests (mock ADK Runner for both agents)
- Write integration test (live two-agent execution)

### Step 5: API Endpoint
- Add `POST /deep/context-search` to `deep.py`
- Wire up SSE streaming
- Write API integration tests

### Step 6: Eval
- Run 40-question eval against Context Search
- Compare with legacy baseline (run legacy eval first and save)
- Tune agent prompt if needed

### Step 7: Big Bang Migration PR
- Update all 6 consumers
- Delete legacy code (8,754 lines)
- Replace UI Context page
- Update eval framework
- Run full test suite

---

## 18. Risk Assessment

| Risk | Impact | Likelihood | Mitigation |
|------|--------|-----------|------------|
| ADK API changes between versions | Build breaks | Low | Pin `google-adk` version in requirements |
| Formatter agent misses fields from search text | Incomplete results | Low | Formatter uses temperature=0.0 + explicit instructions; validated by Pydantic |
| Two-agent pipeline adds latency | Slower than single agent | Low | Formatter call is fast (~1s, no tools); search agent is the bottleneck |
| Vertex AI auth fails in CI | Tests break | Medium | Mock ADK runner in unit tests; integration tests require Vertex AI |
| Big bang migration breaks consumers | Downtime | Medium | Run all consumer tests before merging; staged rollout if needed |
| Agent prompt produces poor results | Low eval scores | Medium | Iterate on prompt in Step 6; have 5+ prompt versions ready |
| SSE streaming complex to implement | Delayed delivery | Low | Start with non-streaming; add SSE after core works |
| httpx connection pool exhaustion | Tool timeouts | Low | Set `max_connections` on AsyncClient; close client after each run |
