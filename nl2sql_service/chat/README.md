# Talk to My Data - Chat Module

**Phase 17 Complete** - Conversational interface for natural language data exploration.

## Overview

The chat module provides a conversational interface for exploring data through natural language. It integrates with the NL2SQL pipeline to generate SQL queries and provides real-time streaming responses with intelligent memory, context awareness, and role-based learning.

## Features

### Core Features (Phase 17.1)
- **Conversation Management**: Create, list, resume, and fork conversations
- **Streaming Responses**: Real-time updates via WebSocket and SSE
- **SQL Transparency**: Always shows generated SQL with confidence scores
- **Clarification Questions**: Asks for clarification when uncertain (<60% confidence)
- **Proactive Suggestions**: Follow-up suggestions at end of responses (non-intrusive)
- **Neo4j Persistence**: Full conversation history stored for resume capability

### Memory & Context Features (Phase 17.2)
- **3-Layer Memory Architecture**: Session, User, and Organization memory layers
- **Implicit Filter Carry-over**: "Show me more details" carries forward filters
- **Term Preference Learning**: Learns user's preferred interpretations
- **Temporal Context Detection**: Parses "this quarter", "last month", etc.
- **Role-aware Defaults**: Different defaults based on user role
- **Query Pattern Learning**: Tracks frequently asked patterns
- **Conversation Summarization**: Summarizes long conversations for context

### Learning & Personalization (Phase 17.3)
- **Role-based Learning**: Corrections apply to similar roles
- **Learning Propagation**: When Sales Manager A clarifies "revenue", Sales Manager B benefits
- **Confidence Progression**: More confirmations = higher confidence (0.7 → 0.95)
- **Token Budget Tracking**: Warns when context is 80%+ full
- **Feedback Integration**: Thumbs up/down and corrections improve the system
- **Personalized Defaults**: Combines user, role, and org preferences

### Collaboration & Voice (Phase 17.4)
- **Shareable Links**: Generate secure, optionally expiring share links
- **Permission Levels**: View-only, view-and-fork, or full access
- **Share Analytics**: Track view counts and unique viewers
- **Link Revocation**: Revoke share links at any time
- **Voice Input**: Browser-based speech recognition via Web Speech API
- **Conversation Forking**: Create "what-if" exploration branches

### Polish & Integration (Phase 17.5)
- **Message Feedback**: Thumbs up/down on individual responses
- **Feedback Learning**: Feedback integrates with learning system
- **Enhanced API Docs**: Comprehensive OpenAPI documentation
- **Production Ready**: Error handling and graceful degradation

### Design Principles (from Requirements Interview)
1. **Honesty over polish**: Admit uncertainty, show SQL, cite sources
2. **User sovereignty**: Personal preferences win over org defaults
3. **Non-intrusive intelligence**: Insights after answers, never interrupt
4. **Role-aware defaults**: Adapt interpretation based on user role
5. **Read-only safety**: Never modify data

## Components

### Models (`models.py`)
- `Message` - Individual chat message with role, type, content
- `Conversation` - Full conversation thread with history
- `SQLResult` - SQL query result with confidence and trace
- `Clarification` - Clarification request when uncertain
- `StreamChunk` - Streaming response chunk

### Service (`service.py`)
- `ChatService` - Core service managing conversations
- Conversation CRUD operations
- Message processing with NL2SQL pipeline integration
- Streaming response generation
- Neo4j persistence
- Memory and context integration

### Memory (`memory.py`) - Phase 17.2
- `SessionMemory` - Ephemeral, tracks current conversation context
- `UserMemory` - Persistent preferences, term disambiguation, patterns
- `OrganizationMemory` - Shared knowledge across users
- `MemoryManager` - Orchestrates all memory layers

### Context (`context.py`) - Phase 17.2
- `TemporalContext` - Time-related context (quarters, months, YTD)
- `RoleContext` - Role-based defaults for metrics and segments
- `ConversationContext` - Full assembled context for prompts
- `ContextBuilder` - Builds context from multiple sources
- `ConversationSummarizer` - Summarizes long conversations

### Learning (`learning.py`) - Phase 17.3
- `RoleLearning` - Learning shared across users with same role
- `LearningResult` - Result of checking if term is learned
- `TokenBudget` - Token budget tracking with warnings
- `LearningManager` - Orchestrates learning and personalization

### Collaboration (`collaboration.py`) - Phase 17.4
- `ShareLink` - Secure, expiring share link model
- `SharePermission` - VIEW_ONLY, VIEW_WITH_FORK, FULL_ACCESS
- `CollaborationManager` - Manages share links and access

### Router (`api/routers/chat.py`)
- `POST /chat` - Send message (non-streaming)
- `POST /chat/stream` - Send message with SSE streaming
- `WebSocket /chat/ws` - Real-time streaming chat
- `GET /chat/conversations` - List conversations
- `GET /chat/conversations/{id}` - Get conversation details
- `POST /chat/conversations/{id}/fork` - Fork conversation
- `POST /chat/conversations/{id}/share` - Create share link
- `POST /chat/conversations/{id}/feedback` - Submit message feedback
- `GET /chat/shared/{share_id}` - Access shared conversation
- `GET /chat/conversations/{id}/shares` - List share links
- `DELETE /chat/shares/{share_id}` - Revoke share link

## API Endpoints

### Send Message (Non-Streaming)
```bash
curl -X POST http://localhost:8001/api/v1/nl2sql/chat \
  -H "Content-Type: application/json" \
  -d '{
    "message": "What are our top 10 customers by revenue?",
    "user_role": "sales_manager"
  }'
```

### Send Message (Streaming)
```bash
curl -N http://localhost:8001/api/v1/nl2sql/chat/stream \
  -H "Content-Type: application/json" \
  -d '{
    "message": "What are our top 10 customers by revenue?",
    "conversation_id": "conv_abc123"
  }'
```

### WebSocket Chat
```javascript
const ws = new WebSocket('ws://localhost:8001/api/v1/nl2sql/chat/ws');

ws.onmessage = (event) => {
    const chunk = JSON.parse(event.data);
    console.log(chunk.type, chunk.content);
};

ws.send(JSON.stringify({
    message: "What are our top customers?",
    user_role: "sales_manager"
}));
```

## Stream Chunk Types

| Type | Description |
|------|-------------|
| `thinking` | Processing status (e.g., "Finding relevant tables...") |
| `sql_draft` | Draft SQL being refined |
| `sql_final` | Final SQL with confidence |
| `explanation` | Natural language explanation |
| `suggestion` | Follow-up suggestion |
| `error` | Error during processing |
| `done` | Stream complete with message ID |

## UI Demo

Access the chat interface at: `http://localhost:8001/chat`

Features:
- Sidebar with conversation history
- Real-time streaming responses
- SQL syntax highlighting
- Confidence badges
- Copy SQL button
- Fork conversations
- Clarification option buttons

## Testing

```bash
# Run chat module tests
pytest nl2sql_service/tests/chat/ -v

# 151 tests covering:
# - Message creation and serialization
# - Conversation management
# - Chat service operations
# - Streaming functionality
# - Memory management (Phase 17.2)
# - Context building (Phase 17.2)
# - Role-based learning (Phase 17.3)
# - Sharing and collaboration (Phase 17.4)
```

## Memory Architecture (Phase 17.2)

### 3-Layer Memory Hierarchy

```
┌────────────────────────────────────────────────────────────────┐
│                    Memory Priority (User Sovereignty)           │
│                                                                 │
│   Session Memory (Highest)                                      │
│   ├─ Current conversation context                               │
│   ├─ Active filters (carry-forward)                             │
│   ├─ Referenced tables                                          │
│   └─ Temporal context                                           │
│                                                                 │
│   User Memory (Medium)                                          │
│   ├─ Term preferences ("revenue" → "net_revenue")               │
│   ├─ Default time periods                                       │
│   ├─ Frequently asked patterns                                  │
│   └─ Excluded segments                                          │
│                                                                 │
│   Organization Memory (Lowest)                                  │
│   ├─ Business term definitions                                  │
│   ├─ Popular queries across org                                 │
│   └─ Data quality warnings                                      │
└────────────────────────────────────────────────────────────────┘
```

### Implicit Filter Carry-over

When a user says "show me more details", filters from the previous query are automatically carried forward:

```python
# Carry-over phrases that trigger implicit filters:
"more details", "drill down", "break down", "tell me more",
"show more", "expand on", "same", "those", "that"
```

### Role-Based Defaults

| Role | Default Metrics | Default Segments |
|------|----------------|------------------|
| Sales | revenue, deals, pipeline, win_rate | region, rep, stage |
| Finance | revenue, mrr, arr, cash_flow | segment, product |
| Marketing | leads, conversions, cac, campaigns | channel, campaign |
| Product | usage, engagement, retention, nps | feature, cohort |
| Executive | revenue, growth, churn, efficiency | business_unit, region |

## Configuration

```python
# Confidence threshold for clarification
CONFIDENCE_THRESHOLD = 0.60

# Maximum clarification rounds
MAX_CLARIFICATION_ROUNDS = 3

# Context window size
CONTEXT_WINDOW_MESSAGES = 10
```

## Dependencies

- FastAPI with WebSocket support
- Pydantic for data models
- Neo4j for persistence (optional, degrades gracefully)
- Existing NL2SQL pipeline components
