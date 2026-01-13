# NL2SQL Pipeline Guide

This document explains how the Natural Language to SQL (NL2SQL) service works, walking through each of the 5 pipeline phases in detail.

## Overview

The NL2SQL service converts natural language questions into SQL queries through a transparent, multi-stage pipeline. Each stage has a dedicated API endpoint, allowing full visibility into the transformation process.

```
┌─────────┐    ┌──────────┐    ┌─────────┐    ┌──────────┐    ┌──────────┐
│  Parse  │───▶│ Traverse │───▶│ Context │───▶│ Generate │───▶│ Validate │
└─────────┘    └──────────┘    └─────────┘    └──────────┘    └──────────┘
   Step 1         Step 2         Step 3         Step 4          Step 5
```

**Service URL:** `http://localhost:8001`

---

## Phase 1: Parse (`/api/v1/nl2sql/parse`)

### Purpose
Extract business concepts, detect intent, and identify ambiguities from the natural language question.

### What Happens

1. **Concept Extraction**: The system analyzes the question to find:
   - **METRIC** concepts (e.g., "revenue", "count", "total")
   - **ENTITY** concepts (e.g., "customers", "products", "orders")
   - **TEMPORAL** concepts (e.g., "this quarter", "last 30 days", "2024")
   - **FILTER** concepts (e.g., "active", "premium", "US region")
   - **RANKING** concepts (e.g., "top 10", "highest", "best performing")
   - **AGGREGATE** concepts (e.g., "total", "average", "by category")

2. **Intent Detection**: Classifies the overall query intent:
   - `AGGREGATE_RANK`: Top N by metric (e.g., "top customers by revenue")
   - `TREND_ANALYSIS`: Time series analysis (e.g., "monthly revenue trend")
   - `EXPLORATION`: General data exploration
   - `COMPARISON`: Comparing entities or time periods
   - `LOOKUP`: Finding specific records

3. **Ambiguity Detection**: Identifies concepts that could have multiple meanings:
   - Multiple metrics with similar names (gross_revenue vs net_revenue)
   - Business terms with different interpretations
   - Time periods that need clarification

4. **Clarification Flow**: If ambiguities are found:
   - Returns `status: CLARIFICATION_NEEDED`
   - Provides options for the user to choose
   - Supports up to 3 rounds of clarification

### Example

**Input:**
```json
{
  "question": "What are our top 10 customers by revenue this quarter?",
  "session_id": "abc-123"
}
```

**Output:**
```json
{
  "request_id": "uuid-here",
  "status": "success",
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
  "ambiguities": []
}
```

### Key File
`nl2sql_service/api/routers/parse.py`

---

## Phase 2: Traverse (`/api/v1/nl2sql/traverse`)

### Purpose
Navigate the 4-layer knowledge graph to find relevant database tables and relationships.

### The 4-Layer Architecture

The knowledge graph organizes data assets in 4 hierarchical layers:

```
┌─────────────────────────────────────────────────────────────┐
│  Layer 1: BUSINESS LAYER                                    │
│  Glossary terms, business definitions, KPIs                 │
│  Example: "revenue", "customer", "active user"              │
├─────────────────────────────────────────────────────────────┤
│  Layer 2: SEMANTIC LAYER                                    │
│  Metrics, dimensions, semantic models                       │
│  Example: metric:total_revenue, dimension:customer_segment  │
├─────────────────────────────────────────────────────────────┤
│  Layer 3: LOGICAL LAYER                                     │
│  dbt models, transformations, views                         │
│  Example: model:fct_orders, model:dim_customers             │
├─────────────────────────────────────────────────────────────┤
│  Layer 4: PHYSICAL LAYER                                    │
│  Actual database tables, columns, schemas                   │
│  Example: bigquery:project.analytics.fct_orders             │
└─────────────────────────────────────────────────────────────┘
```

### What Happens

1. **Glossary Matching**: Concepts from Phase 1 are matched against business glossary terms
   - Exact matches: "revenue" → `term:revenue`
   - Synonym matches: "sales" → `term:revenue` (via synonym mapping)
   - Fuzzy matches: "rev" → `term:revenue` (similarity scoring)

2. **Semantic Navigation**: Traverse from business terms to semantic definitions
   - `term:revenue` → `metric:total_revenue` (via DEFINES relationship)
   - `term:customer` → `dimension:customer_id` (via APPLIES_TO relationship)

3. **Logical Resolution**: Map semantic concepts to logical models
   - `metric:total_revenue` → `model:fct_orders` (via MATERIALIZES relationship)

4. **Physical Mapping**: Resolve to actual database tables
   - `model:fct_orders` → `bigquery:project.analytics.fct_orders`

5. **Join Path Discovery**: Find how tables connect
   - Uses the PathDiscoveryEngine to find optimal join paths
   - Considers relationship types (1:1, 1:N, N:N)
   - Scores paths by confidence and performance

### Traversal Strategies

- **SEMANTIC_FIRST** (default): Start from business terms, navigate down
- **PHYSICAL_FIRST**: Start from table patterns, navigate up
- **HYBRID**: Combine both approaches for best coverage

### Example

**Input:**
```json
{
  "request_id": "uuid-from-parse",
  "concepts": [
    {"text": "customers", "type": "ENTITY"},
    {"text": "revenue", "type": "METRIC"}
  ],
  "strategy": "SEMANTIC_FIRST"
}
```

**Output:**
```json
{
  "request_id": "uuid",
  "traversal_path": {
    "steps": [
      {
        "step": 1,
        "layer": "business",
        "action": "Match glossary terms",
        "matches": [
          {"term": "revenue", "glossary_id": "term:revenue", "confidence": 0.95}
        ]
      },
      {
        "step": 2,
        "layer": "semantic",
        "action": "Navigate to metrics",
        "matches": [
          {"from": "term:revenue", "to": "metric:total_revenue"}
        ]
      }
    ]
  },
  "tables_found": [
    {
      "id": "bigquery:project.analytics.fct_orders",
      "name": "fct_orders",
      "relevance_score": 0.92
    }
  ],
  "join_paths": [
    {
      "tables": ["fct_orders", "dim_customers"],
      "condition": "fct_orders.customer_id = dim_customers.customer_id"
    }
  ]
}
```

### Key File
`nl2sql_service/api/routers/traverse.py`

---

## Phase 3: Context (`/api/v1/nl2sql/context`)

### Purpose
Assemble a rich context package with all the information the LLM needs to generate accurate SQL.

### What Happens

1. **Schema Context Assembly**: Gathers detailed schema information
   - Table names and descriptions
   - Column names, types, and descriptions
   - Primary keys and foreign keys
   - Partition keys and clustering columns
   - Sample values for understanding data patterns

2. **Semantic Context Building**: Adds business meaning
   - Metric definitions with SQL expressions
   - Dimension hierarchies
   - Business term mappings
   - Column-to-concept relationships

3. **Temporal Context**: Resolves time-based references
   - "this quarter" → `2026-01-01` to `2026-03-31`
   - "last 30 days" → calculated date range
   - Current date for relative calculations

4. **Sample Queries**: Provides examples for few-shot learning
   - Similar questions with known-good SQL
   - Helps LLM understand patterns

5. **Relationship Documentation**: Documents how tables connect
   - Join conditions
   - Cardinality (1:1, 1:N, N:N)
   - Recommended join types

### Context Package Structure

```json
{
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
            "description": "Net revenue in USD",
            "sample_values": [125.50, 89.99, 1250.00]
          }
        ],
        "partition_key": "order_date"
      }
    ],
    "relationships": [
      {
        "from": "fct_orders.customer_id",
        "to": "dim_customers.customer_id",
        "type": "MANY_TO_ONE"
      }
    ]
  },
  "semantic": {
    "metrics": [
      {"name": "Total Revenue", "expression": "SUM(revenue)"}
    ],
    "business_terms": [
      {"term": "revenue", "synonyms": ["sales", "income"]}
    ]
  },
  "temporal": {
    "current_date": "2026-01-13",
    "current_quarter": "Q1 2026",
    "quarter_start": "2026-01-01",
    "quarter_end": "2026-03-31"
  },
  "samples": {
    "queries": [
      {"question": "Top products by revenue", "sql": "SELECT..."}
    ]
  }
}
```

### Key File
`nl2sql_service/api/routers/context.py`

---

## Phase 4: Generate (`/api/v1/nl2sql/generate`)

### Purpose
Generate SQL using Google Gemini with a multi-turn refinement approach.

### The Multi-Turn Process

The system uses a **draft → critique → refine** approach for higher quality SQL:

```
┌─────────────────────────────────────────────────────────────┐
│  Turn 1: DRAFT                                              │
│  "Generate SQL for: [question] using [context]"             │
│  → LLM produces initial SQL                                 │
├─────────────────────────────────────────────────────────────┤
│  Turn 2: CRITIQUE (if confidence < 95%)                     │
│  "Review this SQL for issues: missing filters, incorrect    │
│   joins, performance concerns, edge cases"                  │
│  → LLM identifies potential problems                        │
├─────────────────────────────────────────────────────────────┤
│  Turn 3: REFINE (if issues found)                           │
│  "Apply fixes and generate improved SQL"                    │
│  → LLM produces final, refined SQL                          │
└─────────────────────────────────────────────────────────────┘
```

### What Happens

1. **System Prompt Building**: Constructs a detailed prompt with:
   - Schema context (tables, columns, types)
   - Semantic context (metrics, dimensions, business terms)
   - Temporal context (date ranges, current period)
   - Example queries for pattern learning

2. **Draft Generation (Turn 1)**:
   - Sends question + context to Gemini
   - Receives initial SQL with explanation
   - Extracts confidence score

3. **Self-Critique (Turn 2)** - if confidence < 95%:
   - Asks Gemini to review for issues:
     - Correctness: Does it answer the question?
     - Completeness: All filters, joins, aggregations?
     - Performance: Partition filters, expensive operations?
     - Edge cases: NULL handling, empty results?

4. **Refinement (Turn 3)** - if issues found:
   - Gemini applies fixes
   - Generates improved SQL
   - Updates confidence score

5. **Full Trace Capture**: Records every turn for transparency
   - All prompts sent to LLM
   - All responses received
   - Token counts for cost tracking

### LLM Configuration

```python
model: "gemini-3-flash-preview"  # Fast, efficient model
temperature: 0.1                  # Low for deterministic SQL
max_output_tokens: 4096          # Enough for complex queries
top_p: 0.95
```

### Example Output

```json
{
  "request_id": "uuid",
  "sql": "WITH customer_revenue AS (...) SELECT ...",
  "explanation": "This query:\n1. Joins orders with customers\n2. Filters to Q1 2026\n3. Aggregates by customer\n4. Returns top 10",
  "confidence": 0.89,
  "llm_trace": {
    "model": "gemini-3-flash-preview",
    "turns": [
      {"turn": 1, "role": "user", "content": "[prompt]", "tokens": 2450},
      {"turn": 2, "role": "assistant", "content": "[draft SQL]", "tokens": 380},
      {"turn": 3, "role": "user", "content": "[critique prompt]", "tokens": 120},
      {"turn": 4, "role": "assistant", "content": "[identified issues]", "tokens": 95},
      {"turn": 5, "role": "user", "content": "[refine prompt]", "tokens": 80},
      {"turn": 6, "role": "assistant", "content": "[final SQL]", "tokens": 420}
    ],
    "total_tokens": 3545,
    "time_ms": 8420
  }
}
```

### Mock Fallback

If Gemini is unavailable, the system falls back to pattern-based mock SQL:
- Recognizes common patterns (top N, trends, product analysis)
- Generates reasonable SQL templates
- Clearly marked as mock with lower confidence

### Key Files
- `nl2sql_service/api/routers/generate.py` - API endpoint
- `nl2sql_service/clients/gemini_client.py` - Gemini integration

---

## Phase 5: Validate (`/api/v1/nl2sql/validate`)

### Purpose
Dry-run the SQL against BigQuery to validate syntax, check permissions, and estimate costs.

### What Happens

1. **Syntax Validation**: Parses SQL for syntax errors
   - Identifies exact error location
   - Provides helpful error messages

2. **Table/Column Existence**: Checks that all referenced objects exist
   - Tables in the correct project/dataset
   - Columns with correct names and types

3. **Permission Verification**: Ensures the service account has access
   - Read permissions on all tables
   - Project-level access

4. **Execution Plan Analysis**: BigQuery's query plan without execution
   - Stages of execution (READ, FILTER, JOIN, AGGREGATE, SORT)
   - Estimated rows at each stage
   - Estimated bytes processed

5. **Cost Estimation**: Calculates estimated query cost
   - Bytes processed → bytes billed → USD cost
   - Based on BigQuery's $5/TB pricing

6. **Optimization Suggestions**: Provides actionable recommendations
   - Add partition filters
   - Avoid SELECT *
   - Add LIMIT clause
   - Consider CTEs for complex joins

### Example

**Input:**
```json
{
  "request_id": "uuid-from-generate",
  "sql": "SELECT customer_name, SUM(revenue) FROM ...",
  "project_id": "my-gcp-project"
}
```

**Output:**
```json
{
  "request_id": "uuid",
  "status": "success",
  "validation": {
    "syntax_valid": true,
    "tables_exist": true,
    "columns_exist": true,
    "permissions_ok": true,
    "errors": []
  },
  "execution_plan": {
    "estimated_bytes_processed": 125000000,
    "estimated_bytes_billed": 125000000,
    "estimated_cost_usd": 0.625,
    "stages": [
      {"stage": 1, "operation": "READ", "table": "fct_orders", "rows_estimated": 15000000},
      {"stage": 2, "operation": "FILTER", "predicate": "order_date BETWEEN...", "rows_estimated": 3000000},
      {"stage": 3, "operation": "JOIN", "type": "HASH", "rows_estimated": 3000000},
      {"stage": 4, "operation": "AGGREGATE", "function": "SUM", "groups_estimated": 450000},
      {"stage": 5, "operation": "SORT + LIMIT", "rows_output": 10}
    ]
  },
  "warnings": [],
  "suggestions": [
    "Add partition filter on order_date for better performance"
  ]
}
```

### Key File
`nl2sql_service/api/routers/validate.py`

---

## Full Pipeline Example

### Question
"What are our top 10 customers by revenue this quarter?"

### Phase 1: Parse
```
Concepts: [RANKING: "top 10", ENTITY: "customers", METRIC: "revenue", TEMPORAL: "this quarter"]
Intent: AGGREGATE_RANK (confidence: 0.88)
```

### Phase 2: Traverse
```
Path: "revenue" → term:revenue → metric:total_revenue → model:fct_orders → bigquery:analytics.fct_orders
      "customers" → term:customer → dimension:customer → model:dim_customers → bigquery:analytics.dim_customers
Join: fct_orders.customer_id = dim_customers.customer_id
```

### Phase 3: Context
```
Schema: fct_orders (order_id, customer_id, revenue, order_date), dim_customers (customer_id, customer_name, region)
Temporal: Q1 2026 = 2026-01-01 to 2026-03-31
Metrics: total_revenue = SUM(revenue)
```

### Phase 4: Generate
```sql
WITH customer_revenue AS (
    SELECT
        dc.customer_name,
        SUM(fo.revenue) as total_revenue
    FROM `project.analytics.fct_orders` fo
    JOIN `project.analytics.dim_customers` dc
        ON fo.customer_id = dc.customer_id
    WHERE fo.order_date BETWEEN '2026-01-01' AND '2026-03-31'
    GROUP BY 1
)
SELECT *
FROM customer_revenue
ORDER BY total_revenue DESC
LIMIT 10
```

### Phase 5: Validate
```
Syntax: Valid
Tables: All exist
Cost: ~$0.62 (125 MB processed)
Suggestions: Consider adding customer segment for richer analysis
```

---

## Session Management

The NL2SQL service maintains session state for:

1. **Conversation Context**: Previous questions in the session
2. **Resolved Clarifications**: Ambiguity resolutions to reuse
3. **Table Context**: Recently referenced tables for continuity
4. **Filter Inheritance**: Filters to carry forward (e.g., "same region")

Sessions are stored in Neo4j for persistence and learning.

---

## Configuration

### Environment Variables

```bash
# GCP Configuration
GOOGLE_API_KEY=your-api-key     # For Gemini API
GCP_PROJECT=your-project        # For BigQuery

# Service Configuration
NL2SQL_PORT=8001
GRAPH_API_URL=http://localhost:8000

# Neo4j (for session storage)
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=your-password
```

### Starting the Service

```bash
# From project root
cd nl2sql_service
python -m main

# Or with uvicorn
uvicorn nl2sql_service.main:app --host 0.0.0.0 --port 8001
```

---

## Demo Interface

Access the demo UI at: `http://localhost:8001/demo-nl2sql`

Features:
- Full pipeline visualization
- Step-by-step transparency
- LLM trace viewer
- Cost estimation display
- Feedback collection

---

## Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                              NL2SQL Microservice (Port 8001)                     │
├─────────────────────────────────────────────────────────────────────────────────┤
│                                                                                  │
│   ┌─────────┐     ┌──────────┐     ┌─────────┐     ┌──────────┐     ┌─────────┐ │
│   │  Parse  │────▶│ Traverse │────▶│ Context │────▶│ Generate │────▶│Validate │ │
│   │         │     │          │     │         │     │          │     │         │ │
│   │ Extract │     │ Navigate │     │ Package │     │ LLM Call │     │ Dry-run │ │
│   │ Concepts│     │  Graph   │     │ Context │     │ Multi-   │     │ BigQuery│ │
│   │         │     │          │     │         │     │  turn    │     │         │ │
│   └────┬────┘     └────┬─────┘     └────┬────┘     └────┬─────┘     └────┬────┘ │
│        │               │                │               │                │      │
│        ▼               ▼                ▼               ▼                ▼      │
│   ┌────────────────────────────────────────────────────────────────────────────┐│
│   │                        Session Manager (Neo4j)                              ││
│   │            Conversation history, user profiles, query memory                ││
│   └────────────────────────────────────────────────────────────────────────────┘│
│                                                                                  │
└──────────────────────────────────┬───────────────────────────────────────────────┘
                                   │
           ┌───────────────────────┼───────────────────────┐
           │                       │                       │
           ▼                       ▼                       ▼
   ┌───────────────┐      ┌───────────────┐       ┌───────────────┐
   │  Knowledge    │      │    Google     │       │   BigQuery    │
   │  Graph API    │      │    Gemini     │       │   (Dry-run)   │
   │  (Port 8000)  │      │    API        │       │               │
   │               │      │               │       │               │
   │  - Schema     │      │  - SQL Gen    │       │  - Validate   │
   │  - Glossary   │      │  - Critique   │       │  - Cost Est   │
   │  - Lineage    │      │  - Refine     │       │  - Plan       │
   └───────────────┘      └───────────────┘       └───────────────┘
```

---

*Last Updated: 2026-01-13*
