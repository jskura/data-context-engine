# Conversational Analytics Context Service — Product Requirements Document

**Version**: 1.0
**Date**: 2026-02-17
**Status:** Implemented (Phases 26.1–26.5 shipped: `ca_service/`, Chat UI, eval loop) — feature-frozen per CLAUDE.md guardrail
**Phase**: 26
**Author**: Phase 26 Planning Session

---

## 1. Executive Summary

Google Cloud's **Conversational Analytics API** (`geminidataanalytics.googleapis.com`) is a managed NL2SQL service that creates AI-powered data agents capable of answering natural language questions against BigQuery (and other data sources). It handles SQL generation, query execution, chart rendering, and multi-turn conversation — all powered by Gemini.

The API accepts **structured context** — table descriptions, column descriptions, synonyms, tags, example question/SQL pairs, join relationships, and glossary terms — that dramatically improve agent accuracy. Our knowledge graph already contains all of this metadata: 417 entities, 900+ relationships, glossary terms, confidence scores, lineage, and cross-system links.

**This PRD defines a new service — the Conversational Analytics Context Service (CACS)** — a middleware that sits between clients and the CA API. It:

1. **Reads the knowledge graph** to assemble rich structured context (table/column descriptions, synonyms, relationships, glossary, example queries)
2. **Creates and manages CA API data agents** pre-loaded with this context
3. **Proxies chat requests** to the CA API, optionally injecting per-request inline context based on user role or question specifics
4. **Streams responses** back to clients (text, SQL, data, charts, reasoning traces)
5. **Feeds results into the eval framework** (Phase 23 extension) for quality measurement

The key insight: **Google manages the NL2SQL engine; we manage the context quality.** The knowledge graph becomes the structured context provider, and the eval loop measures how well that context helps the CA API produce correct answers.

---

## 2. Problem Statement

### 2.1 Custom NL2SQL Is Frozen but Still the Default

The existing `nl2sql_service/` (port 8001) implements a custom 5-stage NL2SQL pipeline using Vertex AI Gemini. It works, but it's frozen — no new features. Google's managed Conversational Analytics API offers a production-grade alternative with chart generation, BQML support, multi-turn conversations, and continuous improvement from Google's side.

### 2.2 The CA API Needs Context to Be Accurate

Out-of-the-box, the CA API knows nothing about business semantics. It sees raw BigQuery table schemas. Without context:
- "Revenue" could mean `arr_monthly.revenue`, `subscription_events.mrr`, or `payment_transactions.amount`
- Column `cust_id` has no description explaining it's a Salesforce-originated identifier
- Join paths between tables are unknown
- Business terms like "churn" or "OMPF" are undefined

The knowledge graph solves all of these problems. It has table descriptions, column descriptions, glossary terms with definitions and synonyms, lineage-derived join paths, confidence-scored relationships, and role-specific prioritization.

### 2.3 No Way to Measure CA API Quality

There is no eval infrastructure for the CA API. We cannot answer:
- "Does the CA API with graph context produce better SQL than without?"
- "Which question categories does the CA API handle well vs. poorly?"
- "Does adding example queries improve accuracy for revenue disambiguation?"

### 2.4 No Programmatic Access to CA API Agents

The CA API agents created in the BigQuery console are not connected to the knowledge graph. There's no automated pipeline to:
1. Extract structured context from the graph
2. Create/update CA API agents with that context
3. Keep agents in sync as the graph evolves

---

## 3. Target Audience

| Audience | Need |
|----------|------|
| **Demo stakeholders** | See the knowledge graph's value proposition: better NL2SQL through better context |
| **Data analysts** | Ask natural language questions and get accurate, contextualized answers |
| **Platform developers** | Extend the graph's utility beyond direct API consumers |
| **Eval/quality engineers** | Measure and improve context quality through systematic evaluation |

---

## 4. Architecture Overview

### 4.1 System Context

```
┌──────────────────────────────────────────────────────────────────────────────┐
│                           UI (port 5173)                                      │
│  ┌────────────────────────────────────────────────────────────────────────┐  │
│  │  Existing 10 pages  │  NEW: /chat page (CA API chat interface)        │  │
│  └────────────────────────┬───────────────────────────────────────────────┘  │
└───────────────────────────┼──────────────────────────────────────────────────┘
                            │ HTTP/SSE
                            ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│          NEW: Conversational Analytics Context Service (port 8002)            │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌────────────┐  ┌────────────┐  │
│  │  Agents  │  │  Chat    │  │ Context  │  │  Eval      │  │  Health    │  │
│  │  Router  │  │  Router  │  │ Builder  │  │  Router    │  │  Router    │  │
│  └────┬─────┘  └────┬─────┘  └────┬─────┘  └─────┬──────┘  └─────┬──────┘  │
│       │              │             │               │               │         │
│  ┌────┴──────────────┴─────────────┴───────────────┴───────────────┴──────┐  │
│  │                     CA API Client (Python SDK)                          │  │
│  │              google-cloud-geminidataanalytics v1beta                    │  │
│  └────────────────────────────┬───────────────────────────────────────────┘  │
│                               │                                              │
│  ┌────────────────────────────┴───────────────────────────────────────────┐  │
│  │                     Graph API Client (httpx)                            │  │
│  │              → http://localhost:8000 (existing Graph API)               │  │
│  └────────────────────────────────────────────────────────────────────────┘  │
└──────────────────────────────────────────────────────────────────────────────┘
         │                                     │
         ▼                                     ▼
┌─────────────────────┐              ┌──────────────────────┐
│  Google Cloud CA API │              │  Graph API (8000)     │
│  geminidataanalytics │              │  → Neo4j knowledge    │
│  .googleapis.com     │              │    graph (417 entities│
│                      │              │    900+ relationships)│
│  • Agent CRUD        │              │                       │
│  • Chat streaming    │              │  • /search            │
│  • SQL generation    │              │  • /entities          │
│  • Chart rendering   │              │  • /deep/context      │
│  • BQML functions    │              │  • /export/cytoscape  │
└─────────────────────┘              │  • /glossary          │
                                     └──────────────────────┘
```

### 4.2 Service Boundaries

| Service | Port | Responsibility |
|---------|------|----------------|
| **Graph API** | 8000 | Knowledge graph CRUD, context assembly, eval storage |
| **NL2SQL Service** | 8001 | Custom NL2SQL pipeline (frozen, existing) |
| **CA Context Service** (NEW) | 8002 | CA API proxy with graph context enrichment |
| **UI** | 5173 | React frontend (existing + new chat page) |

### 4.3 Key Principle: Graph API as Context Source

The CA Context Service does NOT access Neo4j directly. It calls the Graph API (port 8000) to:
- Fetch entity metadata (table descriptions, column descriptions)
- Resolve glossary terms (definitions, synonyms)
- Discover relationships and join paths
- Get personalized context per role
- Retrieve example queries from eval history

This preserves the existing architecture where the Graph API is the single source of truth.

---

## 5. Core Features

### 5.1 Context Builder — Graph-to-CA-API Context Translation

The heart of the service. Translates knowledge graph metadata into the CA API's structured context format.

**Inputs** (from Graph API):
- Entity metadata: `table` and `column` entities with descriptions, tags, layer assignments
- Glossary terms: business definitions with synonyms
- Relationships: join paths, lineage links, SAME_AS connections
- Personalization: role-specific table priorities and scoring
- Example queries: curated question/SQL pairs (from eval feedback or manual curation)

**Outputs** (CA API structured context format):

```python
# Table-level context
BigQueryTableReference(
    project_id="jsk-dataplex-demo-380508",
    dataset_id="analytics",
    table_id="arr_monthly",
    schema=Schema(
        description="Monthly ARR (Annual Recurring Revenue) snapshots...",
        synonyms=["revenue", "ARR", "recurring revenue"],
        tags=["finance", "revenue", "monthly"],
        fields=[
            Field(name="arr_value", description="...", synonyms=["revenue"]),
            Field(name="customer_id", description="...", tags=["PII"]),
        ]
    )
)

# Example queries
ExampleQuery(
    natural_language_question="What is our total ARR this month?",
    sql_query="SELECT SUM(arr_value) FROM `project.dataset.arr_monthly` WHERE ..."
)

# System instruction (YAML)
system_instruction = """
system_instruction: >-
  You are a data analyst for a SaaS analytics platform.
  Always use arr_monthly for revenue questions unless the user
  specifically asks about individual transactions.
relationships:
  - relationship:
      - name: arr_to_customers
      - description: Links ARR records to customer dimension
      - relationship_type: many-to-one
      - join_type: left
      - left_table: analytics.arr_monthly
      - right_table: analytics.dim_customers
      - relationship_columns:
          - left_column: customer_id
          - right_column: id
glossaries:
  - glossary:
      - term: ARR
      - description: Annual Recurring Revenue - the annualized value of active subscriptions
      - synonyms: 'annual recurring revenue, recurring revenue, subscription revenue'
  - glossary:
      - term: churn
      - description: Customer cancellation or non-renewal of subscription
      - synonyms: 'attrition, cancellation, lost customer'
"""
```

**Context Builder Pipeline**:

1. **Discover tables** — Query Graph API for all `table` entities in the target BigQuery project/dataset
2. **Enrich tables** — For each table, fetch column entities, descriptions, tags, synonyms from the graph
3. **Resolve glossary** — Fetch all glossary terms and their definitions/synonyms
4. **Map relationships** — Fetch join paths and SAME_AS links between tables, translate to CA API relationship YAML
5. **Inject examples** — Pull curated example question/SQL pairs (from eval corpus or manual curation)
6. **Apply role filter** (optional) — For inline context, filter/prioritize based on user role
7. **Assemble** — Combine into `geminidataanalytics.Context` object (published or inline)

### 5.2 Agent Management

CRUD operations for CA API data agents, with knowledge graph context baked in.

**Endpoints**:

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/api/v1/agents` | Create a new CA API agent with graph context |
| `GET` | `/api/v1/agents` | List all managed agents |
| `GET` | `/api/v1/agents/{agent_id}` | Get agent details + context snapshot |
| `PATCH` | `/api/v1/agents/{agent_id}` | Update agent (re-sync context from graph) |
| `DELETE` | `/api/v1/agents/{agent_id}` | Delete agent |
| `POST` | `/api/v1/agents/{agent_id}/sync` | Re-sync agent's structured context from current graph state |

**Agent creation request**:

```json
{
  "agent_id": "saas-analytics-agent",
  "display_name": "SaaS Analytics Agent",
  "description": "Answers questions about SaaS revenue, churn, and customer metrics",
  "bigquery_project": "jsk-dataplex-demo-380508",
  "datasets": ["analytics"],
  "role": "FINANCE",
  "include_glossary": true,
  "include_example_queries": true,
  "include_relationships": true,
  "system_instruction_override": null
}
```

The service will:
1. Call the Context Builder to assemble structured context from the graph
2. Create a `DataAgent` via the CA API Python SDK
3. Store the agent metadata locally (agent_id → CA API resource name mapping, context snapshot, creation timestamp)

### 5.3 Chat Proxy

Proxies chat requests to the CA API, with optional per-request context injection.

**Endpoints**:

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/api/v1/chat` | Stateless chat with agent reference |
| `POST` | `/api/v1/chat/stream` | SSE streaming chat |
| `POST` | `/api/v1/conversations` | Create persistent conversation |
| `GET` | `/api/v1/conversations/{id}` | Get conversation details |
| `GET` | `/api/v1/conversations/{id}/messages` | List conversation messages |
| `DELETE` | `/api/v1/conversations/{id}` | Delete conversation |

**Chat request**:

```json
{
  "agent_id": "saas-analytics-agent",
  "question": "What is our monthly churn rate by customer segment?",
  "role": "FINANCE",
  "conversation_id": null,
  "inline_context_mode": "role_personalized"
}
```

**`inline_context_mode` options**:
- `none` — Use only the agent's published context (fastest)
- `role_personalized` — Inject role-specific table priorities and glossary via inline context
- `question_aware` — Run the Context Builder dynamically for this specific question (most accurate, higher latency)

**Chat response** (SSE stream):

```
event: thought
data: {"text": "I'll query the subscription_events table to calculate churn rate..."}

event: sql
data: {"sql": "SELECT segment, COUNT(CASE WHEN event_type='churn'...", "explanation": "..."}

event: data
data: {"columns": ["segment", "churn_rate"], "rows": [...]}

event: chart
data: {"chart_type": "bar", "image_base64": "..."}

event: done
data: {"message_id": "msg-123", "total_time_ms": 2340}
```

### 5.4 Eval Framework Extension (Phase 23)

Extend the existing eval framework (`knowledge_extraction/eval/`) with a new `CONVERSATIONAL_ANALYTICS` eval type.

**New enum value**:

```python
class EvalType(str, Enum):
    NL2SQL = "nl2sql"
    GRAPH_TRAVERSAL = "graph_traversal"
    CONTEXT_ASSEMBLY = "context_assembly"
    NL2METADATA = "nl2metadata"
    CONVERSATIONAL_ANALYTICS = "conversational_analytics"  # NEW
```

**New eval result model** (extends `EvalRunResult`):

```python
class CAEvalRunResult(EvalRunResult):
    """Result for a CA API evaluation run."""
    eval_type: EvalType = EvalType.CONVERSATIONAL_ANALYTICS

    # CA API specific fields
    agent_id: str
    context_mode: str  # "published_only", "role_personalized", "question_aware"
    ca_sql: Optional[str] = None
    ca_explanation: Optional[str] = None
    ca_reasoning_steps: list[str] = Field(default_factory=list)
    ca_tables_used: list[str] = Field(default_factory=list)
    ca_response_type: str = "text"  # text, data, chart, error

    # Context quality metrics
    context_tables_provided: int = 0
    context_columns_described: int = 0
    context_glossary_terms: int = 0
    context_example_queries: int = 0
    context_relationships: int = 0

    # Comparison (optional, if also running custom NL2SQL)
    custom_nl2sql_sql: Optional[str] = None
    custom_nl2sql_match: Optional[bool] = None
```

**Eval runner for CA API**:

```python
class CAEvalRunner:
    """Runs evaluation against the CA Context Service."""

    async def run_single(self, question: EvalQuestion, role: PersonaRole, agent_id: str) -> CAEvalRunResult:
        """Run one question through the CA API and evaluate."""
        # 1. Send question to CA Context Service /api/v1/chat
        # 2. Collect streamed response (SQL, data, reasoning)
        # 3. Score: table match, SQL validity, response completeness
        # 4. Return CAEvalRunResult
```

**Eval loop extension** (`scripts/eval_loop.py`):

```bash
# Run CA API eval
python scripts/eval_loop.py run \
  --type conversational_analytics \
  --agent-id saas-analytics-agent \
  --context-mode role_personalized \
  --concurrency 2 \
  --output-dir reports/eval

# Compare CA API vs custom NL2SQL
python scripts/eval_loop.py compare \
  --type-a nl2sql \
  --type-b conversational_analytics \
  --output-dir reports/eval
```

**Metrics tracked**:

| Metric | Description |
|--------|-------------|
| `success_rate` | % of questions that returned SQL + results |
| `table_match_rate` | % where CA API selected correct tables |
| `validation_pass_rate` | % where generated SQL passes BQ dry-run |
| `avg_confidence` | Mean response confidence |
| `avg_latency_ms` | Mean end-to-end response time |
| `reasoning_step_count` | Avg number of THOUGHT messages per response |
| `chart_generation_rate` | % of responses that included charts |
| `context_utilization` | % of provided context that appeared in reasoning |
| `disambiguation_correct` | % where ambiguous terms resolved correctly |
| `by_category` | All metrics broken down by question category |
| `by_role` | All metrics broken down by persona role |
| `by_context_mode` | All metrics broken down by context injection mode |

**Same 63 business questions**: The eval uses the existing question set from `demo/data/BUSINESS_QUESTIONS.md`, parsed by the existing `QuestionLoader`. This enables direct comparison between the custom NL2SQL pipeline and the CA API.

### 5.5 Health & Diagnostics

**Endpoints**:

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/api/v1/health` | Service health (CA API connectivity, Graph API connectivity, agent status) |
| `GET` | `/api/v1/agents/{id}/context-snapshot` | View the structured context currently loaded in an agent |
| `GET` | `/api/v1/agents/{id}/context-diff` | Show diff between agent's current context and latest graph state |

---

## 6. Chat UI Page

A new page in the existing `ui/` React application at route `/chat`.

### 6.1 Components

| Component | Description |
|-----------|-------------|
| `ChatPage` | Main page component with agent selector + conversation area |
| `AgentSelector` | Dropdown to pick from managed agents (fetched from `/api/v1/agents`) |
| `ChatThread` | Message list with user questions and agent responses |
| `ChatMessage` | Single message bubble — handles text, SQL, data tables, and chart images |
| `ChatInput` | Text input with send button and role selector |
| `ReasoningPanel` | Collapsible panel showing THOUGHT messages (agent's reasoning trace) |
| `ContextInspector` | Side panel showing what structured context was sent for this request |
| `SQLViewer` | Syntax-highlighted SQL block with copy button |
| `DataTable` | Simple table for rendering query result rows |

### 6.2 Features

- **Agent selection**: Pick which managed agent to chat with
- **Role selector**: Choose persona role (affects inline context if `role_personalized` mode)
- **Multi-turn conversation**: Persistent conversation with follow-up questions
- **Streaming responses**: SSE for real-time text, SQL, data, chart delivery
- **Reasoning transparency**: Show/hide the agent's THOUGHT messages
- **Context inspection**: View what structured context was injected (tables, glossary, relationships)
- **SQL display**: Syntax-highlighted SQL with copy-to-clipboard
- **Data display**: Render query results as a table
- **Chart display**: Render chart images from the CA API
- **Comparison mode** (stretch): Side-by-side with custom NL2SQL pipeline results

### 6.3 API Integration

The chat page calls the CA Context Service (port 8002), not the CA API directly. The proxy handles context injection and response normalization.

```typescript
// ui/src/api/conversationalAnalytics.ts
const CA_BASE = '/ca-api';  // proxied to localhost:8002

export async function* streamChat(request: ChatRequest): AsyncGenerator<ChatEvent> {
  const response = await fetch(`${CA_BASE}/api/v1/chat/stream`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(request),
  });
  // SSE stream parsing
}

export async function listAgents(): Promise<Agent[]> { ... }
export async function createAgent(config: AgentConfig): Promise<Agent> { ... }
export async function syncAgent(agentId: string): Promise<void> { ... }
```

---

## 7. Data Flow

### 7.1 Agent Creation Flow

```
User/Script
    │
    ▼
POST /api/v1/agents
    │
    ▼
Context Builder
    ├─→ GET graph-api:8000/api/v1/search?entity_type=table
    ├─→ GET graph-api:8000/api/v1/entities/{id}  (per table)
    ├─→ GET graph-api:8000/api/v1/context/terms/lookup
    ├─→ GET graph-api:8000/api/v1/export/cytoscape  (for relationships)
    │
    ▼
Assemble geminidataanalytics.Context
    │
    ▼
CA API SDK: data_agent_client.create_data_agent_sync(...)
    │
    ▼
Store agent mapping (local SQLite or config file)
    │
    ▼
Return agent details to caller
```

### 7.2 Chat Flow

```
User (UI or API)
    │
    ▼
POST /api/v1/chat/stream
    │
    ├── [if inline_context_mode == "role_personalized"]
    │       ├─→ GET graph-api:8000/api/v1/search?role=FINANCE
    │       └─→ Build inline_context with role-prioritized tables
    │
    ├── [if inline_context_mode == "question_aware"]
    │       ├─→ POST graph-api:8000/api/v1/deep/context/generate
    │       └─→ Build inline_context from full context package
    │
    ▼
CA API SDK: data_chat_client.chat(request=ChatRequest(...))
    │
    ▼
Stream Message objects back to client via SSE
    ├── THOUGHT messages → event: thought
    ├── text messages    → event: text
    ├── data messages    → event: data
    ├── chart messages   → event: chart
    └── final            → event: done
```

### 7.3 Eval Flow

```
scripts/eval_loop.py run --type conversational_analytics
    │
    ▼
Load 63 questions from BUSINESS_QUESTIONS.md
    │
    ▼
For each (question, role):
    ├─→ POST ca-service:8002/api/v1/chat
    ├─→ Collect: SQL, tables_used, response_type, latency
    ├─→ Score: table_match, sql_valid, disambiguation
    └─→ CAEvalRunResult
    │
    ▼
Aggregate → CAEvalReport
    │
    ▼
Store in Neo4j eval database
    │
    ▼
Generate JSON + Markdown reports
```

---

## 8. Configuration

### 8.1 Environment Variables

```bash
# Google Cloud
GOOGLE_CLOUD_PROJECT=jsk-dataplex-demo-380508
VERTEX_AI_LOCATION=us-central1

# CA API
CA_API_LOCATION=global                    # CA API operates globally
CA_API_DEFAULT_AGENT_ID=saas-analytics    # Default agent for chat

# Graph API connection
GRAPH_API_URL=http://localhost:8000
GRAPH_API_TIMEOUT=30

# Service
CACS_HOST=0.0.0.0
CACS_PORT=8002
CACS_LOG_LEVEL=INFO

# BigQuery target
BQ_PROJECT=jsk-dataplex-demo-380508
BQ_DATASETS=analytics                    # Comma-separated dataset list
```

### 8.2 Required GCP APIs

```bash
gcloud services enable geminidataanalytics.googleapis.com --project=$GOOGLE_CLOUD_PROJECT
gcloud services enable cloudaicompanion.googleapis.com --project=$GOOGLE_CLOUD_PROJECT
gcloud services enable bigquery.googleapis.com --project=$GOOGLE_CLOUD_PROJECT
```

### 8.3 Authentication

Uses Application Default Credentials (ADC), same as existing services:
```bash
gcloud auth application-default login
```

---

## 9. Project Structure

```
ca_service/                              # NEW top-level package
├── __init__.py
├── main.py                              # FastAPI app, port 8002
├── config.py                            # Settings (env vars, defaults)
├── api/
│   ├── __init__.py
│   ├── routers/
│   │   ├── __init__.py
│   │   ├── agents.py                    # Agent CRUD endpoints
│   │   ├── chat.py                      # Chat + streaming endpoints
│   │   ├── conversations.py             # Conversation management
│   │   ├── eval.py                      # Eval-specific endpoints
│   │   └── health.py                    # Health check
│   └── dependencies.py                  # CA API clients, Graph API client
├── context/
│   ├── __init__.py
│   ├── builder.py                       # Context Builder pipeline
│   ├── table_enricher.py                # Table/column metadata from graph
│   ├── glossary_resolver.py             # Glossary term extraction
│   ├── relationship_mapper.py           # Join path → YAML relationships
│   ├── example_query_provider.py        # Example Q/SQL pairs
│   └── role_filter.py                   # Role-based context prioritization
├── agents/
│   ├── __init__.py
│   ├── manager.py                       # Agent lifecycle (create/sync/delete)
│   └── store.py                         # Local agent metadata storage
├── chat/
│   ├── __init__.py
│   ├── proxy.py                         # Chat proxy with SSE streaming
│   └── response_parser.py              # Parse CA API Message stream
├── eval/
│   ├── __init__.py
│   ├── runner.py                        # CAEvalRunner
│   ├── models.py                        # CAEvalRunResult
│   └── scorer.py                        # CA-specific scoring logic
└── clients/
    ├── __init__.py
    ├── ca_client.py                     # google-cloud-geminidataanalytics wrapper
    └── graph_client.py                  # Graph API httpx client

scripts/
├── start_ca_service.sh                  # Start/stop CA Context Service
└── eval_loop.py                         # Extended with --type conversational_analytics

ui/src/
├── pages/
│   └── Chat.tsx                         # NEW: Chat page
├── components/
│   └── chat/                            # NEW: Chat components
│       ├── AgentSelector.tsx
│       ├── ChatThread.tsx
│       ├── ChatMessage.tsx
│       ├── ChatInput.tsx
│       ├── ReasoningPanel.tsx
│       ├── ContextInspector.tsx
│       ├── SQLViewer.tsx
│       └── DataTable.tsx
└── api/
    └── conversationalAnalytics.ts       # NEW: CA service API client
```

---

## 10. Implementation Phases

### Phase 26.1 — Foundation + Context Builder

**Goal**: Service skeleton, CA API client, Context Builder pipeline.

- FastAPI app on port 8002 with health endpoint
- CA API Python SDK integration (`google-cloud-geminidataanalytics`)
- Graph API client (httpx, same pattern as nl2sql_service)
- Context Builder: graph → `geminidataanalytics.Context` translation
  - Table/column metadata enrichment
  - Glossary term resolution
  - Relationship mapping to YAML
  - Example query injection
- Tests: Context Builder unit tests with mocked Graph API responses

### Phase 26.2 — Agent Management + Chat Proxy

**Goal**: Full agent CRUD and chat proxy with streaming.

- Agent creation with Context Builder context
- Agent sync (re-pull context from graph)
- Chat proxy: stateless and stateful modes
- SSE streaming response parser
- Inline context injection (role_personalized, question_aware modes)
- Tests: Agent lifecycle tests, chat proxy integration tests

### Phase 26.3 — Eval Framework Extension

**Goal**: CA API eval type in Phase 23 framework.

- `CONVERSATIONAL_ANALYTICS` eval type in models
- `CAEvalRunner` — runs questions through CA service
- `CAEvalScorer` — table match, SQL validity, response quality
- Eval loop CLI extension (`--type conversational_analytics`)
- Neo4j eval storage for CA results
- JSON/Markdown report generation with CA-specific metrics
- Tests: Eval runner tests, scorer tests

### Phase 26.4 — Chat UI Page

**Goal**: React chat page in existing UI.

- `/chat` route with agent selector
- Chat components (thread, message, input, SQL viewer, data table)
- SSE streaming integration
- Reasoning panel (THOUGHT messages)
- Context inspector panel
- Role selector integration
- Tests: Component tests with vitest + testing-library

### Phase 26.5 — Polish + Comparison Mode

**Goal**: Production readiness, comparison tooling.

- Context diff endpoint (agent context vs current graph state)
- A/B comparison in eval (CA API vs custom NL2SQL on same questions)
- Eval comparison report (side-by-side metrics)
- Start script (`scripts/start_ca_service.sh`)
- Configuration documentation
- End-to-end integration tests

---

## 11. Dependencies

### Python Packages (NEW)

```
google-cloud-geminidataanalytics>=0.1.0   # CA API Python SDK (v1beta)
fastapi>=0.115.0                           # Already in project
uvicorn>=0.34.0                            # Already in project
httpx>=0.28.0                              # Already in project
pydantic>=2.10.0                           # Already in project
sse-starlette>=2.0.0                       # SSE support for FastAPI
```

### NPM Packages (UI)

No new UI dependencies expected. The existing stack (React 19, Tailwind, Axios) is sufficient.

### GCP Services

- Conversational Analytics API (`geminidataanalytics.googleapis.com`)
- Cloud AI Companion API (`cloudaicompanion.googleapis.com`)
- BigQuery API (`bigquery.googleapis.com`)
- Application Default Credentials

### Internal Dependencies

- Graph API running on port 8000
- Neo4j running (for eval storage)
- Knowledge graph populated with table/column entities

---

## 12. Risks & Mitigations

| Risk | Impact | Mitigation |
|------|--------|------------|
| CA API is in Preview (pre-GA) | API changes, no SLA | Pin SDK version, abstract CA API calls behind our own client wrapper |
| CA API rate limits / `429 Resource Exhausted` | Eval loop slowdown | Implement retry with exponential backoff, limit eval concurrency to 2 |
| CA API location is `global` only | No data residency | Acceptable for demo; document for production consideration |
| Structured context size limits | Large graphs may exceed context capacity | Paginate/prioritize tables by confidence score; cap at top-N tables per agent |
| CA API Python support is v1beta | Breaking SDK changes | Pin to specific version, add integration test that verifies SDK compatibility |
| Graph API must be running | Service dependency | Health check validates Graph API connectivity; graceful degradation returns error |
| Language support is English only | International users | Document limitation; all demo data is English |

---

## 13. Success Criteria

| Metric | Target |
|--------|--------|
| Agent creation from graph context | Automated, < 30s including context assembly |
| Chat response with graph context | Streaming, all message types (text, SQL, data, chart) |
| Table match rate (eval) | >= 70% on the 63 business questions |
| SQL validity rate (eval) | >= 80% pass BQ dry-run validation |
| Context utilization | >= 60% of provided glossary/table context referenced in reasoning |
| Eval parity | CA API eval uses same questions, categories, roles as existing NL2SQL eval |
| UI functional | Chat page works end-to-end with agent selection, streaming, and result display |

---

## 14. Non-Goals

- **Replacing the custom NL2SQL service** — The existing `nl2sql_service/` remains as-is (frozen). This is a new, parallel service.
- **Production deployment** — This is a demo-grade service. No multi-tenancy, no auth beyond GCP ADC, no horizontal scaling.
- **Looker/Database sources** — Initial scope is BigQuery only. Looker and database sources can be added later.
- **BQML functions** — The CA API supports `AI_FORECAST`, `AI.DETECT_ANOMALIES`, etc. These are available but not specifically tested or evaluated in the initial scope.
- **Long-term conversation memory** — The CA API doesn't support cross-session memory. Each conversation is independent.

---

## 15. References

- [Conversational Analytics API Overview](https://docs.cloud.google.com/gemini/docs/conversational-analytics-api/overview)
- [CA API REST Reference](https://docs.cloud.google.com/gemini/docs/conversational-analytics-api/reference/rest)
- [Conversational Analytics in BigQuery](https://docs.cloud.google.com/bigquery/docs/conversational-analytics)
- [Structured Context for BigQuery](https://docs.cloud.google.com/gemini/docs/conversational-analytics-api/data-agent-authored-context-bq)
- [Build Agent with Python SDK](https://docs.cloud.google.com/gemini/docs/conversational-analytics-api/build-agent-sdk)
- [System Instructions Guide](https://docs.cloud.google.com/gemini/docs/conversational-analytics-api/data-agent-system-instructions)
- [CA API Key Concepts](https://docs.cloud.google.com/gemini/docs/conversational-analytics-api/key-concepts)
- [CA API Release Notes](https://docs.cloud.google.com/gemini/docs/conversational-analytics-api/release-notes)
- [CA API Codelab (BigQuery)](https://codelabs.developers.google.com/ca-api-bigquery)
- [CA API FAQ](https://docs.cloud.google.com/gemini/docs/conversational-analytics-api/frequently-asked-questions)
- [Existing Eval Framework](../design/BENCHMARKING_PRD.md)
- [Business Questions](../../demo/data/BUSINESS_QUESTIONS.md)
