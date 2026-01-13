# NL2SQL Service

A transparent, intelligent Natural Language to SQL generation service.

## Overview

This microservice converts natural language questions into SQL queries using:
- **Knowledge Graph** for understanding data model context
- **Google Gemini** for intelligent SQL generation with multi-turn refinement
- **BigQuery** for SQL validation via dry-run

## Architecture

```
┌──────────────────────────────────────────────────────────────┐
│                     NL2SQL Service (port 8001)                │
├──────────────────────────────────────────────────────────────┤
│  /parse → /traverse → /context → /generate → /validate       │
│     │         │           │          │           │           │
│     └─────────┴───────────┴──────────┴───────────┴───────────│
│                    Session & Memory Manager                   │
└──────────────────────────────────────────────────────────────┘
         │                    │                    │
         ▼                    ▼                    ▼
   Knowledge Graph       Google Gemini        BigQuery
   API (port 8000)       (GCP ADC)           (Dry-run)
```

## Quick Start

### Prerequisites

1. Knowledge Graph API running on port 8000
2. GCP authentication configured (gcloud auth application-default login)
3. Python 3.11+

### Running the Service

```bash
# From project root
cd ContextEngine

# Install dependencies (if not already done)
pip install -e .

# Start the service
python -m nl2sql_service.main

# Or with uvicorn for development
uvicorn nl2sql_service.main:app --host 0.0.0.0 --port 8001 --reload
```

### Environment Variables

```bash
# Required
GOOGLE_CLOUD_PROJECT=your-gcp-project

# Optional (with defaults)
NL2SQL_PORT=8001
GRAPH_API_URL=http://localhost:8000
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=your-password
GEMINI_MODEL=gemini-1.5-pro
```

## API Endpoints

### Pipeline Stages

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/v1/nl2sql/parse` | POST | Extract concepts from natural language |
| `/api/v1/nl2sql/traverse` | POST | Find relevant tables in knowledge graph |
| `/api/v1/nl2sql/context` | POST | Build context package for LLM |
| `/api/v1/nl2sql/generate` | POST | Generate SQL with Gemini |
| `/api/v1/nl2sql/validate` | POST | Validate SQL with BigQuery dry-run |

### Unified Pipeline

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/v1/nl2sql/pipeline` | POST | Run full pipeline in one call |

### Session & Feedback

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/v1/nl2sql/session/create` | POST | Create new session |
| `/api/v1/nl2sql/session/{id}` | GET | Get session info |
| `/api/v1/nl2sql/feedback` | POST | Submit query feedback |

## Usage Examples

### Full Pipeline

```bash
curl -X POST http://localhost:8001/api/v1/nl2sql/pipeline \
  -H "Content-Type: application/json" \
  -d '{
    "question": "What are our top 10 customers by revenue this quarter?",
    "validate_sql": true,
    "include_trace": true
  }'
```

### Individual Stages

```bash
# Step 1: Parse
curl -X POST http://localhost:8001/api/v1/nl2sql/parse \
  -d '{"question": "Top customers by revenue"}'

# Step 2: Traverse (using request_id from parse)
curl -X POST http://localhost:8001/api/v1/nl2sql/traverse \
  -d '{"request_id": "req_xxx", "concepts": [...], "strategy": "SEMANTIC_FIRST"}'

# ... and so on
```

## Key Features

### Full Transparency

Every step of the pipeline is visible:
- Concepts extracted from the question
- Graph traversal path with all steps
- LLM prompt and response trace
- Execution plan from BigQuery

### Clarifying Questions

When a query is ambiguous:
```json
{
  "status": "CLARIFICATION_NEEDED",
  "clarification": {
    "question": "Which type of revenue did you mean?",
    "options": [
      {"value": "net_revenue", "label": "Net Revenue"},
      {"value": "gross_revenue", "label": "Gross Revenue"}
    ]
  }
}
```

### Session Memory

Sessions track:
- Previous queries
- Tables referenced
- Filters applied
- Clarifications resolved

### User Profiles

Learns from usage:
- Preferred tables
- Default filters
- SQL style preference
- Common patterns

### Feedback Loop

```bash
curl -X POST http://localhost:8001/api/v1/nl2sql/feedback \
  -d '{
    "request_id": "req_xxx",
    "score": 1,
    "comment": "Perfect query!"
  }'
```

## Project Structure

```
nl2sql_service/
├── main.py                 # FastAPI application
├── config.py               # Configuration
├── api/
│   ├── routers/           # API endpoints
│   │   ├── parse.py       # /parse
│   │   ├── traverse.py    # /traverse
│   │   ├── context.py     # /context
│   │   ├── generate.py    # /generate
│   │   ├── validate.py    # /validate
│   │   ├── pipeline.py    # /pipeline
│   │   ├── session.py     # /session/*
│   │   └── feedback.py    # /feedback
│   ├── models/            # Pydantic schemas
│   │   ├── requests.py
│   │   └── responses.py
│   └── dependencies.py    # Dependency injection
├── core/
│   ├── parser/            # Concept extraction
│   ├── traverser/         # Graph traversal
│   ├── generator/         # SQL generation
│   └── validator/         # SQL validation
├── memory/                # Session & behavioral storage
└── clients/               # External service clients
```

## Development Status

### Implemented
- [x] FastAPI skeleton with all endpoints
- [x] Request/Response models
- [x] Basic concept extraction (pattern matching)
- [x] Mock traversal with demo data
- [x] Mock context package generation
- [x] Mock SQL generation
- [x] Basic SQL validation
- [x] Session management stubs
- [x] Feedback collection stubs

### TODO
- [ ] Integrate with real Knowledge Graph API
- [ ] Implement Gemini multi-turn generation
- [ ] Implement BigQuery dry-run validation
- [ ] Implement behavioral graph storage in Neo4j
- [ ] Build demo-nl2sql-v2.html frontend
- [ ] Add comprehensive tests

## API Documentation

When the service is running:
- Swagger UI: http://localhost:8001/docs
- ReDoc: http://localhost:8001/redoc

## Related Documentation

- [NL2SQL TDD](../.claude/plans/virtual-exploring-spark.md) - Full technical design
- [Implementation Plan](../IMPLEMENTATION_PLAN.md) - Phase 15 details
- [Knowledge Graph API](../knowledge_extraction/api/README.md) - Graph API docs
