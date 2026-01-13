# NL2SQL Microservice - Technical Design Document

**Component**: NL2SQL Transparent SQL Generation Microservice
**Author**: Knowledge Extraction Team
**Date**: 2026-01-13
**Status**: Implementation In Progress
**Version**: 1.0
**Phase**: 14+ (Intelligence Layer - NL2SQL)

---

## Executive Summary

Build a **transparent, intelligent NL2SQL system** that truly understands the data model and learns over time. The system uses Google Gemini via GCP ADC, stores audit trails in the Knowledge Graph, and operates as a separate microservice calling the existing Graph API.

**Core Principles:**
- Full transparency: every step visible (parsing → traversal → LLM prompts → SQL)
- Intelligence first: understand business context, not just match keywords
- Learning system: improves with every query via behavioral graph
- Governance: only query documented entities (graph-only)

---

## Requirements Summary

| Category | Decision |
|----------|----------|
| **LLM** | Google Gemini via GCP ADC, multi-turn (draft→critique→refine) |
| **Transparency** | Full audit trail including raw LLM prompts, stored in Neo4j |
| **User Control** | View only (observe, no mid-flow intervention) |
| **SQL** | Advanced complexity (CTEs, window functions), dry-run with execution plan |
| **Ambiguity** | Ask clarifying questions (2-3 rounds max) |
| **Memory** | Full (session + user profile + org patterns) |
| **Graph Role** | Context provider - semantic-first hybrid traversal |
| **Data Scope** | Graph-only (governance) + cross-project BigQuery joins |
| **Confidence** | Refuse gracefully when not confident |
| **Proactive** | Learn & predict follow-up suggestions |
| **Vocabulary** | Glossary + descriptions + inferred synonyms (extend graph) |
| **Success** | Answer accuracy (did SQL return what user wanted?) |
| **API** | Separate microservice, 5 pipeline endpoints |
| **Storage** | Behavioral graph (query→query similarity, user patterns) |
| **Performance** | 10-30 seconds acceptable (thoroughness > speed) |
| **Frontend** | New demo page |

---

## Existing Infrastructure (What We Build On)

### Already Implemented:
```
knowledge_extraction/context/
├── generator.py      # ContextGenerator - orchestrates 7-step process
├── extraction.py     # ConceptExtractor - pattern-based NL parsing
├── traversal.py      # GraphTraverser - 4-layer traversal
├── packaging.py      # ContextPackager - formats for LLM
├── models.py         # Data models for context
└── formatters/       # Google CA, OpenAI, Anthropic formats
```

### Existing API Endpoints:
- `POST /api/v1/context/generate` - Returns context package
- `POST /api/v1/context/terms/lookup` - Glossary lookup
- `POST /api/v1/context/sql/validate` - SQL validation (mock)

### Graph Infrastructure:
- Neo4j adapter with batch operations, retry logic
- PathDiscoveryEngine for join path discovery
- 24 entity types, 20+ relationship types
- Repository/Service pattern for queries

---

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────────┐
│                        NL2SQL Microservice                               │
│                    (nl2sql_service/ - port 8001)                         │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                          │
│  ┌──────────┐   ┌──────────┐   ┌──────────┐   ┌──────────┐   ┌────────┐│
│  │  Parse   │──▶│ Traverse │──▶│ Context  │──▶│ Generate │──▶│Validate││
│  │ /parse   │   │/traverse │   │ /context │   │/generate │   │/validate│
│  └──────────┘   └──────────┘   └──────────┘   └──────────┘   └────────┘│
│       │              │              │              │              │      │
│       ▼              ▼              ▼              ▼              ▼      │
│  ┌─────────────────────────────────────────────────────────────────────┐│
│  │                    Session & Memory Manager                          ││
│  │         (conversation context, user profile, org patterns)           ││
│  └─────────────────────────────────────────────────────────────────────┘│
│                                    │                                     │
└────────────────────────────────────┼─────────────────────────────────────┘
                                     │
            ┌────────────────────────┼────────────────────────┐
            │                        │                        │
            ▼                        ▼                        ▼
    ┌──────────────┐        ┌──────────────┐        ┌──────────────┐
    │  Knowledge   │        │   Google     │        │   BigQuery   │
    │  Graph API   │        │   Gemini     │        │   (Dry-run)  │
    │ (port 8000)  │        │   (GCP ADC)  │        │              │
    └──────────────┘        └──────────────┘        └──────────────┘
```

---

## Pipeline Endpoints (5 Stages)

### 1. POST `/api/v1/nl2sql/parse`
**Purpose:** Extract business concepts from natural language

**Input:**
```json
{
  "question": "What are our top 10 customers by revenue this quarter?",
  "session_id": "optional-uuid",
  "user_id": "optional-user-id"
}
```

**Output:**
```json
{
  "request_id": "uuid",
  "concepts": [
    {"text": "top 10", "type": "RANKING", "confidence": 0.95},
    {"text": "customers", "type": "ENTITY", "confidence": 0.92},
    {"text": "revenue", "type": "METRIC", "confidence": 0.98},
    {"text": "this quarter", "type": "TEMPORAL", "confidence": 0.90}
  ],
  "intent": {
    "type": "AGGREGATE_RANK",
    "confidence": 0.88
  },
  "ambiguities": [
    {
      "concept": "revenue",
      "options": ["total_revenue", "net_revenue", "gross_revenue"],
      "clarification_needed": true
    }
  ],
  "session_context": {
    "previous_tables": ["dim_customers"],
    "filters_applied": ["region = 'US'"]
  }
}
```

**Processing:**
1. Use existing ConceptExtractor for initial pattern matching
2. Call Gemini to enhance/validate extraction
3. Check user profile for preferred interpretations
4. Detect ambiguities requiring clarification

---

### 2. POST `/api/v1/nl2sql/traverse`
**Purpose:** Navigate knowledge graph to find relevant entities

**Input:**
```json
{
  "request_id": "uuid-from-parse",
  "concepts": [...],
  "strategy": "SEMANTIC_FIRST"
}
```

**Output:**
```json
{
  "request_id": "uuid",
  "traversal_path": {
    "algorithm": "BFS with semantic weighting",
    "steps": [
      {
        "step": 1,
        "action": "Match glossary terms",
        "input": ["revenue", "customers"],
        "matches": [
          {"term": "revenue", "glossary_id": "term:revenue", "confidence": 0.95, "type": "EXACT"},
          {"term": "customers", "glossary_id": "term:customer", "confidence": 0.88, "type": "SYNONYM"}
        ]
      },
      {
        "step": 2,
        "action": "Traverse to semantic layer",
        "from": ["term:revenue", "term:customer"],
        "to": ["metric:total_revenue", "dimension:customer_id"],
        "relationships": ["DEFINES", "APPLIES_TO"]
      },
      {
        "step": 3,
        "action": "Resolve to logical models",
        "from": ["metric:total_revenue"],
        "to": ["model:fct_orders", "model:dim_customers"],
        "relationships": ["MATERIALIZES"]
      },
      {
        "step": 4,
        "action": "Map to physical tables",
        "from": ["model:fct_orders", "model:dim_customers"],
        "to": ["table:analytics.fct_orders", "table:analytics.dim_customers"],
        "relationships": ["SOURCES_FROM"]
      }
    ],
    "statistics": {
      "nodes_visited": 24,
      "edges_traversed": 31,
      "max_depth": 4,
      "time_ms": 145
    }
  },
  "tables_found": [
    {
      "id": "bigquery:project.analytics.fct_orders",
      "name": "fct_orders",
      "relevance_score": 0.92,
      "reason": "Contains revenue metric",
      "columns": ["order_id", "customer_id", "revenue", "order_date"]
    },
    {
      "id": "bigquery:project.analytics.dim_customers",
      "name": "dim_customers",
      "relevance_score": 0.87,
      "reason": "Customer dimension table",
      "columns": ["customer_id", "customer_name", "region", "segment"]
    }
  ],
  "join_paths": [
    {
      "tables": ["fct_orders", "dim_customers"],
      "condition": "fct_orders.customer_id = dim_customers.customer_id",
      "type": "INNER",
      "confidence": 0.95
    }
  ]
}
```

---

### 3. POST `/api/v1/nl2sql/context`
**Purpose:** Assemble rich context package for LLM

**Input:**
```json
{
  "request_id": "uuid-from-traverse",
  "tables": [...],
  "join_paths": [...],
  "user_preferences": {
    "sql_style": "readable",
    "include_comments": true
  }
}
```

**Output:**
```json
{
  "request_id": "uuid",
  "context_package": {
    "schema": {
      "tables": [
        {
          "name": "fct_orders",
          "full_name": "project.analytics.fct_orders",
          "description": "Fact table containing all order transactions",
          "columns": [
            {
              "name": "revenue",
              "type": "FLOAT64",
              "description": "Net revenue in USD after discounts",
              "business_term": "revenue",
              "sample_values": [125.50, 89.99, 1250.00]
            }
          ],
          "row_count": 15000000,
          "partition_key": "order_date"
        }
      ],
      "relationships": [
        {
          "from": "fct_orders.customer_id",
          "to": "dim_customers.customer_id",
          "type": "MANY_TO_ONE",
          "cardinality": "15M:500K"
        }
      ]
    },
    "semantic": {
      "metrics": [
        {
          "name": "Total Revenue",
          "expression": "SUM(revenue)",
          "description": "Sum of net revenue across orders"
        }
      ],
      "dimensions": [
        {
          "name": "Customer",
          "table": "dim_customers",
          "key_column": "customer_id",
          "display_column": "customer_name"
        }
      ],
      "business_terms": [
        {
          "term": "revenue",
          "definition": "Net revenue after discounts and returns",
          "synonyms": ["sales", "income"],
          "related_columns": ["fct_orders.revenue"]
        }
      ]
    },
    "temporal": {
      "current_quarter": "Q1 2026",
      "quarter_start": "2026-01-01",
      "quarter_end": "2026-03-31"
    },
    "examples": [
      {
        "question": "Top products by revenue",
        "sql": "SELECT product_name, SUM(revenue) FROM fct_orders GROUP BY 1 ORDER BY 2 DESC LIMIT 10"
      }
    ]
  }
}
```

---

### 4. POST `/api/v1/nl2sql/generate`
**Purpose:** Generate SQL using Gemini with multi-turn refinement

**Input:**
```json
{
  "request_id": "uuid-from-context",
  "question": "What are our top 10 customers by revenue this quarter?",
  "context_package": {...}
}
```

**Output:**
```json
{
  "request_id": "uuid",
  "sql": "WITH customer_revenue AS (\n  SELECT \n    dc.customer_name,\n    SUM(fo.revenue) as total_revenue\n  FROM `project.analytics.fct_orders` fo\n  JOIN `project.analytics.dim_customers` dc\n    ON fo.customer_id = dc.customer_id\n  WHERE fo.order_date BETWEEN '2026-01-01' AND '2026-03-31'\n  GROUP BY 1\n)\nSELECT *\nFROM customer_revenue\nORDER BY total_revenue DESC\nLIMIT 10",
  "explanation": "This query:\n1. Joins orders with customers on customer_id\n2. Filters to current quarter (Q1 2026)\n3. Aggregates revenue by customer\n4. Returns top 10 by total revenue",
  "confidence": 0.89,
  "alternatives": [
    {
      "description": "Include customer segment breakdown",
      "sql": "...",
      "trade_off": "More detail but slower"
    }
  ],
  "llm_trace": {
    "model": "gemini-3-flash-preview",
    "turns": [
      {
        "turn": 1,
        "role": "user",
        "content": "[System prompt + context + question]",
        "tokens": 2450
      },
      {
        "turn": 2,
        "role": "assistant",
        "content": "[Draft SQL + reasoning]",
        "tokens": 380
      },
      {
        "turn": 3,
        "role": "user",
        "content": "[Critique prompt: check for issues]",
        "tokens": 120
      },
      {
        "turn": 4,
        "role": "assistant",
        "content": "[Identified: missing quarter filter]",
        "tokens": 95
      },
      {
        "turn": 5,
        "role": "user",
        "content": "[Refinement prompt]",
        "tokens": 80
      },
      {
        "turn": 6,
        "role": "assistant",
        "content": "[Final SQL]",
        "tokens": 420
      }
    ],
    "total_tokens": 3545,
    "time_ms": 8420
  }
}
```

---

### 5. POST `/api/v1/nl2sql/validate`
**Purpose:** Dry-run SQL against BigQuery, return execution plan

**Input:**
```json
{
  "request_id": "uuid-from-generate",
  "sql": "SELECT ...",
  "project_id": "my-gcp-project"
}
```

**Output:**
```json
{
  "request_id": "uuid",
  "validation": {
    "syntax_valid": true,
    "tables_exist": true,
    "columns_exist": true,
    "permissions_ok": true
  },
  "execution_plan": {
    "estimated_bytes_processed": 125000000,
    "estimated_bytes_billed": 125000000,
    "estimated_cost_usd": 0.625,
    "stages": [
      {
        "stage": 1,
        "operation": "READ",
        "table": "fct_orders",
        "rows_estimated": 15000000,
        "bytes_estimated": 100000000
      },
      {
        "stage": 2,
        "operation": "FILTER",
        "predicate": "order_date BETWEEN ...",
        "rows_estimated": 3000000
      },
      {
        "stage": 3,
        "operation": "JOIN",
        "type": "HASH",
        "tables": ["fct_orders", "dim_customers"],
        "rows_estimated": 3000000
      },
      {
        "stage": 4,
        "operation": "AGGREGATE",
        "function": "SUM",
        "groups_estimated": 450000
      },
      {
        "stage": 5,
        "operation": "SORT + LIMIT",
        "rows_output": 10
      }
    ]
  },
  "warnings": [],
  "suggestions": [
    "Consider adding partition filter on order_date for better performance"
  ]
}
```

---

## Behavioral Graph Storage

### New Entity Types:
```
NL2SQL_QUERY       # A natural language query
NL2SQL_SESSION     # A conversation session
NL2SQL_FEEDBACK    # User feedback (thumbs up/down)
USER_PROFILE       # User preferences and patterns
```

### New Relationship Types:
```
ASKED_BY           # Query → User
IN_SESSION         # Query → Session
REFERENCES         # Query → Tables used
SIMILAR_TO         # Query → Query (similarity)
FOLLOWED_BY        # Query → Query (temporal sequence)
REFINED_FROM       # Query → Query (clarification chain)
HAS_FEEDBACK       # Query → Feedback
PREFERS            # User → Tables/Columns/Patterns
```

### Example Query Node:
```cypher
CREATE (q:Entity:NL2SQLQuery {
  id: "query:uuid",
  entity_type: "nl2sql_query",
  question: "What are our top customers by revenue?",
  generated_sql: "SELECT ...",
  confidence: 0.89,
  execution_time_ms: 12500,
  feedback_score: 1,  // thumbs up
  created_at: datetime(),
  session_id: "session:uuid",
  user_id: "user:123"
})

// Relationships
CREATE (q)-[:REFERENCES {relevance: 0.92}]->(table:fct_orders)
CREATE (q)-[:REFERENCES {relevance: 0.87}]->(table:dim_customers)
CREATE (q)-[:ASKED_BY]->(user:User {id: "user:123"})
CREATE (q)-[:IN_SESSION]->(session:Session)
CREATE (q)-[:SIMILAR_TO {similarity: 0.85}]->(prevQuery)
```

---

## Clarifying Questions Flow

When ambiguity detected:

```json
// Response from /parse with clarification needed
{
  "status": "CLARIFICATION_NEEDED",
  "clarification": {
    "question": "Which type of revenue did you mean?",
    "options": [
      {"value": "net_revenue", "label": "Net Revenue", "description": "After discounts and returns"},
      {"value": "gross_revenue", "label": "Gross Revenue", "description": "Before any deductions"},
      {"value": "recurring_revenue", "label": "Recurring Revenue", "description": "Subscription-based only"}
    ],
    "round": 1,
    "max_rounds": 3
  }
}
```

User responds, re-submit to `/parse` with clarification:
```json
{
  "question": "What are our top customers by revenue?",
  "clarifications": [
    {"concept": "revenue", "resolved_to": "net_revenue"}
  ],
  "session_id": "uuid"
}
```

---

## Session Memory Implementation

### Session Context:
```python
@dataclass
class SessionContext:
    session_id: str
    user_id: Optional[str]
    queries: List[QueryRecord]  # History of queries in session
    active_filters: Dict[str, Any]  # Filters to carry forward
    referenced_tables: Set[str]  # Tables mentioned
    clarifications: List[Clarification]  # Resolved ambiguities
    created_at: datetime
    last_activity: datetime
```

### User Profile:
```python
@dataclass
class UserProfile:
    user_id: str
    preferred_tables: List[str]  # Most used tables
    default_filters: Dict[str, Any]  # Always apply these
    vocabulary: Dict[str, str]  # Personal term mappings
    sql_style: str  # "readable" | "compact" | "performant"
    complexity_level: str  # "simple" | "intermediate" | "advanced"
    query_history_summary: Dict  # Aggregated patterns
```

---

## Project Structure

```
nl2sql_service/                    # New microservice
├── main.py                        # FastAPI app entry
├── config.py                      # Service configuration
├── api/
│   ├── __init__.py
│   ├── routers/
│   │   ├── parse.py              # /parse endpoint
│   │   ├── traverse.py           # /traverse endpoint
│   │   ├── context.py            # /context endpoint
│   │   ├── generate.py           # /generate endpoint
│   │   ├── validate.py           # /validate endpoint
│   │   └── session.py            # Session management
│   ├── models/
│   │   ├── requests.py           # Request schemas
│   │   ├── responses.py          # Response schemas
│   │   └── internal.py           # Internal DTOs
│   └── dependencies.py           # DI setup
├── core/
│   ├── parser/
│   │   ├── concept_extractor.py  # Enhanced with Gemini
│   │   ├── intent_detector.py    # Query intent classification
│   │   └── ambiguity_detector.py # Clarification logic
│   ├── traverser/
│   │   ├── semantic_traverser.py # Semantic-first traversal
│   │   ├── schema_traverser.py   # Schema-based fallback
│   │   └── hybrid_traverser.py   # Combined strategy
│   ├── generator/
│   │   ├── prompt_builder.py     # LLM prompt construction
│   │   ├── gemini_client.py      # Gemini API wrapper
│   │   └── sql_generator.py      # Multi-turn generation
│   └── validator/
│       ├── bigquery_validator.py # Dry-run with BQ
│       └── plan_analyzer.py      # Execution plan parsing
├── memory/
│   ├── session_manager.py        # Session state
│   ├── user_profile.py           # User preferences
│   └── behavioral_store.py       # Graph storage for queries
├── clients/
│   ├── graph_api_client.py       # Calls existing Graph API
│   ├── gemini_client.py          # Google Gemini client
│   └── bigquery_client.py        # BigQuery dry-run
└── tests/
    ├── unit/
    ├── integration/
    └── e2e/

browser/
├── demo-nl2sql-v2.html           # New demo page
```

---

## Implementation Phases

### Phase 1: Core Pipeline (Week 1-2)
1. Set up nl2sql_service FastAPI skeleton
2. Implement `/parse` with enhanced ConceptExtractor
3. Implement `/traverse` calling existing Graph API
4. Implement `/context` using existing ContextPackager
5. Basic integration tests

### Phase 2: Gemini Integration (Week 2-3)
1. Gemini client with GCP ADC authentication
2. Prompt builder for multi-turn generation
3. Implement `/generate` with draft→critique→refine
4. Token tracking and LLM trace storage

### Phase 3: Validation & Dry-Run (Week 3)
1. BigQuery client for dry-run queries
2. Execution plan parsing
3. Implement `/validate` endpoint
4. Cost estimation display

### Phase 4: Memory & Learning (Week 4)
1. Session manager implementation
2. User profile storage and retrieval
3. Behavioral graph storage (queries as entities)
4. Query similarity detection

### Phase 5: Clarifying Questions (Week 4-5)
1. Ambiguity detection logic
2. Clarification question generation
3. Multi-round conversation handling
4. Session state for clarifications

### Phase 6: Frontend & Demo (Week 5)
1. Build demo-nl2sql-v2.html
2. Full transparency UI (step-by-step visualization)
3. LLM trace viewer
4. Feedback collection UI

### Phase 7: Learning & Optimization (Week 6)
1. Synonym learning from feedback
2. Proactive suggestion engine
3. Performance optimization
4. Documentation and deployment

---

## Key Files to Modify/Create

### New Files:
- `nl2sql_service/` - Entire new microservice
- `browser/demo-nl2sql-v2.html` - New frontend

### Existing Files to Extend:
- `knowledge_extraction/core/models.py` - Add NL2SQL entity types
- `knowledge_extraction/context/` - Enhance for new requirements
- `docker-compose.yml` - Add nl2sql_service

---

## Verification Plan

### Unit Tests:
- ConceptExtractor with various query types
- Gemini prompt construction
- Session state management
- Behavioral graph storage

### Integration Tests:
- Full pipeline: parse → traverse → context → generate → validate
- Graph API client calls
- Gemini API calls (with mocks for CI)
- BigQuery dry-run (with test project)

### E2E Tests:
- Complete user journey through demo UI
- Clarification question flow
- Session memory persistence
- Feedback collection

### Manual Testing:
```bash
# Start services
docker-compose up -d neo4j
python -m knowledge_extraction.api.main &  # Port 8000
python -m nl2sql_service.main &            # Port 8001

# Test parse
curl -X POST http://localhost:8001/api/v1/nl2sql/parse \
  -H "Content-Type: application/json" \
  -d '{"question": "Top customers by revenue this quarter"}'

# Test full pipeline
curl -X POST http://localhost:8001/api/v1/nl2sql/generate \
  -H "Content-Type: application/json" \
  -d '{"question": "...", "full_pipeline": true}'

# Open demo
open http://localhost:8001/demo-nl2sql-v2.html
```

---

## Dependencies

### Python Packages:
```
google-cloud-aiplatform>=1.40.0  # Gemini API
google-cloud-bigquery>=3.0.0     # Dry-run validation
httpx>=0.25.0                    # Async HTTP client
redis>=5.0.0                     # Session storage (optional)
```

### Environment Variables:
```
# GCP (uses ADC - no API key needed)
GOOGLE_CLOUD_PROJECT=your-project

# Service URLs
GRAPH_API_URL=http://localhost:8000
NL2SQL_PORT=8001

# Neo4j (for behavioral graph)
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=...
```

---

## Success Metrics

1. **Answer Accuracy**: >80% of generated SQL returns data user actually wanted
2. **Parse Accuracy**: >90% of concepts correctly extracted
3. **User Satisfaction**: >70% thumbs-up rating
4. **Response Time**: <30 seconds for full pipeline
5. **Learning Effect**: Measurable improvement over time via behavioral graph

---

## Resolved Decisions

| Question | Decision |
|----------|----------|
| Session/Profile Persistence | **Neo4j Only** - Store everything in the knowledge graph for consistency |
| Data Retention | **Indefinite** - Keep all query history forever for maximum learning |
| Rate Limiting | **No Limits** - Trust GCP quotas, no application-level throttling |
| Gemini Error Handling | Graceful degradation with cached responses and clear error messages |

---

## Risks & Mitigations

| Risk | Mitigation |
|------|------------|
| Gemini API downtime | Cache successful prompts, show "LLM unavailable" gracefully |
| Slow response times | Show progress indicators, stream partial results |
| Incorrect SQL generation | Dry-run validation, confidence scores, refuse when uncertain |
| Neo4j query volume | Batch writes, async processing for behavioral graph |
| Cold start (no history) | Bootstrap with example queries, sensible defaults |

---

## Related Documents

- [NL2SQL Context API TDD](./NL2SQL_CONTEXT_API_TDD.md) - Context generation details
- [LLM Integration TDD](./LLM_INTEGRATION_TDD.md) - LLM integration patterns

---

*Created: 2026-01-13*
*Status: Implementation In Progress*
