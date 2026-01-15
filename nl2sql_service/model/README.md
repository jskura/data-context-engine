# Talk to My Data Model - Phase 19

Conversational interface for exploring **metadata** (schemas, relationships, lineage) - distinct from Phase 17 which queries **actual data**.

## Overview

This module provides a natural language interface for asking questions about the data model itself:

- "What tables contain customer data?"
- "Where does dim_customers come from?"
- "What joins to fct_orders?"
- "What's the difference between customers_v1 and customers_v2?"

## Architecture

```
nl2sql_service/model/
├── __init__.py       # Module exports
├── models.py         # Data models (intents, results, messages)
├── parser.py         # Question → ParsedIntent
├── traverser.py      # ParsedIntent → Graph queries
├── formatter.py      # GraphResult → Natural language
├── service.py        # Main orchestration
└── README.md         # This file
```

## Components

### Parser (`parser.py`)

Parses natural language questions into structured intents:

```python
from nl2sql_service.model import parse_question

result = parse_question("What tables contain customer data?")
# ParsedIntent(
#     intent=ModelIntent.SCHEMA_DISCOVERY,
#     confidence=0.9,
#     entities=[EntityReference(name="customer", type=TABLE)]
# )
```

**Supported Intents:**
- `SCHEMA_DISCOVERY` - "What tables have X?"
- `LINEAGE_QUERY` - "Where does X come from?"
- `RELATIONSHIP_QUERY` - "What joins to X?"
- `COMPARISON` - "Difference between X and Y"
- `IMPACT_ANALYSIS` - "What breaks if I change X?"
- `DEFINITION_LOOKUP` - "What is X?"
- `GRAPH_STATS` - "How many tables?"
- `OWNER_LOOKUP` - "Who owns X?"
- `NEGATION` - "What doesn't have X?"

### Traverser (`traverser.py`)

Executes graph queries based on parsed intent:

```python
from nl2sql_service.model import GraphTraverser

traverser = GraphTraverser(storage)
result = await traverser.find_entities(
    search_terms=["customer"],
    entity_type=EntityType.TABLE
)
```

### Formatter (`formatter.py`)

Formats graph results as natural language:

```python
from nl2sql_service.model import ResponseFormatter

formatter = ResponseFormatter()
message = await formatter.format_response(
    intent=parsed_intent,
    result=graph_result,
    detail_level="summary"
)
```

### Service (`service.py`)

Main orchestration combining parser, traverser, and formatter:

```python
from nl2sql_service.model import get_model_chat_service

service = get_model_chat_service()
await service.initialize()

response = await service.process_message(
    ModelChatRequest(message="What tables contain customer data?")
)
```

## API Endpoints

All endpoints are under `/api/v1/nl2sql/model/`:

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/chat` | POST | Send question, get response |
| `/chat/stream` | POST | SSE streaming response |
| `/chat/ws` | WebSocket | Real-time streaming |
| `/stats` | GET | Graph statistics |

### Example Request

```bash
curl -X POST http://localhost:8001/api/v1/nl2sql/model/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "What tables contain customer data?"}'
```

### Example Response

```json
{
  "conversation_id": "mconv_abc123",
  "message": {
    "id": "mmsg_xyz789",
    "role": "assistant",
    "type": "graph_result",
    "content": "Found 3 tables with customer-related data:\n\n- dim_customers (dbt) - Primary customer dimension\n- fct_customer_orders (dbt) - Customer order facts\n- raw_customers (BigQuery) - Source customer data",
    "suggestions": [
      "Show lineage for dim_customers",
      "What joins to dim_customers?",
      "Who owns the customer tables?"
    ]
  },
  "can_query_data": true,
  "phase17_context": {
    "relevant_tables": ["dim_customers", "fct_customer_orders"]
  }
}
```

## Design Principles

1. **Graph is truth** - All information comes from the knowledge graph
2. **Visual by default** - AUTO render graph visualizations
3. **Full transparency** - Always cite sources, show confidence
4. **Concise bullets** - Minimal prose, structured lists
5. **Always suggest** - 2-3 follow-up questions

## Operational Limits

| Limit | Value |
|-------|-------|
| Max visualization nodes | 30 |
| Max lineage depth | 10 hops |
| Pagination | 20 items |
| Rate limit | 10/min, 100/hour |

## Phase 17 Integration

When users ask questions that suggest they want to query **actual data**, the service provides handoff context:

```json
{
  "can_query_data": true,
  "phase17_context": {
    "relevant_tables": ["dim_customers"],
    "suggested_question": "Show me top customers by revenue"
  }
}
```

## Learning System (`learning.py`)

Tracks user interactions for personalization:

```python
from nl2sql_service.model import get_model_learning_manager, FeedbackType

manager = get_model_learning_manager()
await manager.initialize()

# Track a question
await manager.track_question(
    question="Show lineage for dim_customers",
    entity_type="table",
    entity_ids=["table_1"],
    intent="lineage_query"
)

# Record feedback
await manager.record_feedback(
    conversation_id="conv_123",
    message_id="msg_456",
    feedback_type=FeedbackType.THUMBS_UP,
    entity_ids=["table_1"]
)

# Get popular questions for entity type
questions = manager.get_popular_questions("table", limit=5)
```

**Features:**
- Popular question tracking by entity type
- Feedback recording (thumbs up/down, suggestion clicks)
- Related entity discovery through co-occurrence
- Question pattern generalization

## Tests

Run tests with:

```bash
pytest nl2sql_service/tests/model/ -v
```

139 tests covering models, parser, service, traverser, and learning.
