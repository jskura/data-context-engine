# Demo App Issues & Improvements

Tracked issues and enhancements for the demo applications.

---

## Open Issues

### 1. ~~Lineage Explorer Not Working~~ FIXED (2026-04-01)
**Page:** `demo-lineage.html`
**Status:** Fixed
**Priority:** High

**Description:**
Lineage Explorer demo has multiple issues when searching for an entity:

**Observed Problems:**
1. Graph shows dots but **relationships/edges are not drawn**
2. Tooltips show **"undefined undefined"** - missing name and type
3. **Main/source node appears to be missing** - only related nodes are shown, so edges cannot be drawn properly
4. Without the source node, there's nothing to connect the related nodes to

**Root Cause (Found):**
- CORS blocked requests from demo server (port 8888) to API (port 8000)
- API lineage endpoint returns nodes wrapped as `{entity: {...}, depth, path}` but the demo expected flat nodes with `canonical_id` at top level — validation check failed silently, falling back to empty demo data
- Entity type color mappings used legacy PascalCase types (BigQueryTable, DbtModel) instead of actual API types (table, dbt_model)

**Investigation Required:**
1. Check API response for `/lineage/{id}/upstream`:
   - Does it include the source entity?
   - Are node properties (name, type) populated?
2. Check frontend node mapping:
   - How are nodes being transformed for vis.js?
   - Are edges referencing correct node IDs?

**Expected API Response Structure:**
```json
{
  "source_entity": {
    "id": "bigquery:project.dataset.fct_orders",
    "name": "fct_orders",
    "type": "table"
  },
  "upstream": [
    {
      "id": "bigquery:project.dataset.stg_orders",
      "name": "stg_orders",
      "type": "table",
      "relationship": "DEPENDS_ON"
    }
  ],
  "edges": [
    {"from": "fct_orders_id", "to": "stg_orders_id", "label": "DEPENDS_ON"}
  ]
}
```

**Fix Required:**
1. API must return the source entity in response
2. Ensure all nodes have `name` and `type` properties
3. Frontend must add source node to vis.js dataset
4. Edges must reference correct node IDs

**Fix Applied (2026-04-01):**
1. CORS: Opened `allow_origins=["*"]` in both Graph API and NL2SQL service configs
2. Lineage demo: Unwraps `{entity: {...}, depth, path}` nodes from API response into flat nodes
3. Entity type colors: Updated all demos to map actual API entity types (table, column, dbt_model, catalog_entry, etc.)
4. Lineage-v2 demo: Updated nodeTypeColors mapping for actual API types

---

### 2. NL2SQL Graph Integration
**Page:** `demo-nl2sql.html`
**Status:** Needs Verification
**Priority:** High

**Questions to Verify:**
1. Does NL2SQL actually consume extracted graph information?
2. Is the graph data sent to LLM to construct SQL?
3. Does the query parsing use the graph to understand user intent?

**Expected Behavior:**
- User query should be parsed using graph entities (tables, columns, glossary terms)
- Context package should include relevant graph nodes
- LLM should receive graph context to generate accurate SQL

**Enhancement Needed:**
If query parsing doesn't use graph for intent understanding, it SHOULD:
- Match user terms to glossary terms
- Identify relevant tables/columns from graph
- Use semantic relationships to disambiguate queries

---

### 3. NL2SQL Performance Metrics Missing LLM Statistics
**Page:** `demo-nl2sql.html`
**Status:** Enhancement
**Priority:** Medium

**Description:**
The Performance Metrics section should display LLM-related statistics to help users understand the query generation process.

**Required Metrics:**
- **Token Usage:**
  - Input tokens (prompt size)
  - Output tokens (response size)
  - Total tokens consumed
- **Timing:**
  - Time to first token
  - Total generation time
  - Graph traversal time vs LLM time breakdown
- **Model Information:**
  - Model name/ID used (e.g., `gpt-4`, `claude-3-sonnet`)
  - Model provider
  - Temperature/parameters used

**Example Display:**
```
Performance Metrics
├── Graph Traversal: 45ms
├── LLM Generation: 1.2s
│   ├── Model: gpt-4-turbo
│   ├── Input Tokens: 2,450
│   ├── Output Tokens: 180
│   └── Total Tokens: 2,630
└── Total Time: 1.25s
```

**Implementation Notes:**
- API should return LLM metadata in response
- Frontend should display in collapsible metrics panel
- Consider cost estimation based on token usage

---

### 4. NL2SQL Graph Traversal Needs Explanation & Interactivity
**Page:** `demo-nl2sql.html`
**Status:** Enhancement
**Priority:** High

**Description:**
The Graph Traversal visualization currently doesn't explain the actual traversal algorithm used. It should show real algorithm details, not mock data. Additionally, nodes should be interactive.

**Required Changes:**

**A. Algorithm Explanation (Below Graph)**
Display actual traversal logic used, for example:
```
Traversal Algorithm: Breadth-First Search with Semantic Weighting

Steps Taken:
1. Parsed query → Extracted concepts: ["revenue", "customers", "top"]
2. Matched "revenue" → glossary_term:revenue (confidence: 0.95)
3. Traversed APPLIES_TO → Found 3 linked columns
4. Followed HAS_COLUMN ← to parent tables
5. Ranked tables by relevance score:
   - fct_orders (0.92) - contains revenue metrics
   - dim_customers (0.87) - contains customer data
6. Discovered join path via customer_id foreign key

Nodes Visited: 12 | Edges Traversed: 18 | Max Depth: 4
```

**B. Interactive Nodes**
- **Hover (Tooltip):** Show limited info
  - Entity name
  - Entity type
  - Relevance score

- **Click (Full Metadata Panel):** Show complete details
  - All properties from Neo4j
  - Connected relationships
  - Why this node was included in traversal
  - Confidence/relevance scores

**Implementation Notes:**
- API must return traversal path with explanation
- Each node in response should include full metadata
- Frontend should use vis.js events for hover/click
- Consider animated step-by-step replay of traversal

**Example Node Metadata (on click):**
```json
{
  "id": "bigquery:project.dataset.fct_orders",
  "type": "table",
  "name": "fct_orders",
  "properties": {
    "row_count": 100000,
    "columns": ["order_id", "customer_id", "revenue", ...],
    "description": "Fact table for order transactions"
  },
  "traversal_info": {
    "depth": 2,
    "path": ["glossary:revenue", "column:total_revenue", "table:fct_orders"],
    "relevance_score": 0.92,
    "reason": "Contains 'revenue' column matching query concept"
  }
}
```

---

### 5. ~~Layers Demo Not Interactive~~ FIXED (2026-04-01)
**Page:** `demo-layers.html`
**Status:** Fixed
**Priority:** Medium

**Root Cause (Found):**
- CORS blocked API requests from demo server origin
- `transformApiLayers()` treated `data.layers` as an array but API returns a dict keyed by layer name
- Health endpoint response used `overall_health_score` not `overall_score`
- Orphans endpoint is per-layer (`/layers/{layer}/orphans`), not global (`/layers/orphans`)

**Fix Applied (2026-04-01):**
1. `transformApiLayers()` now handles both dict and array layer formats
2. Merged per-layer health data from `/layers/health` into layer objects
3. Orphans fetched from each layer individually via `Promise.allSettled`
4. Added metadata layer config

---

### 6. ~~Similarity Demo Issues~~ PARTIALLY FIXED (2026-04-01)
**Page:** `demo-similarity.html`
**Status:** CORS fixed, color mapping fixed; similarity results depend on graph density
**Priority:** Medium

**Issue A: Search Suggestions Z-Index** -- Already had z-10, sufficient.

**Issue B: Find Similar Entities Returns No Results** -- CORS was blocking live mode entirely. With CORS fixed, live mode works but similarity results depend on entity type (many entities like `column` have no similar entities by algorithm). Duplicate detection works and returns results.

**Fix Applied (2026-04-01):**
1. CORS opened for demo server origin
2. `getEntityColor()` now maps actual API source_system values (BigQueryExtractor, DbtExtractor) and entity types

---

### 7. Missing Graph Explorer Demo
**Status:** Enhancement
**Priority:** Medium

**Description:**
Need a dedicated Graph Explorer demo page for:
- Interactive graph visualization (vis.js)
- Node/edge exploration
- Filtering by entity type
- Search and highlight
- Zoom/pan controls
- Click to see node details

**Proposed Features:**
- Full-screen graph canvas
- Entity type color legend
- Search bar with autocomplete
- Filter checkboxes by type
- Node click → show properties panel
- Edge click → show relationship details
- Export graph view as image

---

### 8. New Use Case: Talk to My Data Model
**Page:** New demo page needed (`demo-chat.html` or `demo-ask.html`)
**Status:** New Feature
**Priority:** High

**Description:**
Create a conversational interface where users can ask any question about their documented data model. The system uses the knowledge graph to answer questions about tables, columns, relationships, lineage, business terms, and data quality.

**Example Questions:**
- "What tables contain customer information?"
- "How is revenue calculated?"
- "What is the lineage of the fct_orders table?"
- "Which columns are marked as PII?"
- "What business terms are related to 'churn'?"
- "Show me all tables that depend on raw_customers"
- "What's the difference between dim_customers and stg_customers?"
- "Which tables have the most relationships?"
- "Explain the data flow from raw to mart layer"
- "What columns should I join on to connect orders and products?"

**Required Components:**

**A. Chat Interface**
- Clean chat UI with message history
- User input with send button
- Typing indicator while processing
- Markdown rendering for responses
- Code syntax highlighting for SQL/Cypher

**B. Backend Processing**
1. **Query Understanding**: Parse user question, identify intent
2. **Graph Query**: Generate Cypher to retrieve relevant context
3. **LLM Response**: Send context + question to LLM for natural language answer
4. **Source Attribution**: Show which graph nodes informed the answer

**C. Response Types**
- Text explanations with entity references
- Mini visualizations (lineage snippets, relationship diagrams)
- Tables for listing results
- Links to explore entities in detail

**API Endpoint:**
```
POST /api/v1/chat/ask
{
  "question": "What tables contain customer data?",
  "conversation_id": "optional-for-context",
  "include_sources": true
}

Response:
{
  "answer": "There are 3 tables containing customer data:\n\n1. **dim_customers** - Main customer dimension...",
  "sources": [
    {"id": "table:dim_customers", "relevance": 0.95},
    {"id": "table:stg_customers", "relevance": 0.82},
    {"id": "table:raw_customers", "relevance": 0.78}
  ],
  "cypher_used": "MATCH (t:Entity {type: 'table'})...",
  "llm_stats": {
    "model": "gpt-4",
    "tokens": 1250,
    "time_ms": 890
  }
}
```

**Key Differentiator from NL2SQL:**
- NL2SQL: "Generate SQL to answer this business question against the data"
- Talk to Data Model: "Tell me about my data model itself" (metadata questions)

**Implementation Notes:**
- Use RAG pattern: Retrieve from graph → Augment prompt → Generate response
- Cache common questions for performance
- Support follow-up questions with conversation context
- Show confidence scores for answers
- Allow users to upvote/downvote answers for improvement

---

## Completed Issues

### CORS Fix (2026-04-01)
All demo clients were blocked by CORS when served from any port other than 5173 or 3000.
Both Graph API and NL2SQL service now use `allow_origins=["*"]` with `allow_credentials=False`.

### Demo Response Shape Fixes (2026-04-01)
- **index.html**: Entity type color mappings updated for actual API types
- **demo-lineage.html**: Unwraps nested `{entity, depth, path}` lineage nodes
- **demo-lineage-v2.html**: Node type colors updated for API types
- **demo-layers.html**: Handles dict-shaped layers response, per-layer health merge, per-layer orphans
- **demo-similarity.html**: Source system color mappings for API values
- **demos.html**: Trailing slash on health endpoint

---

## Notes

### Testing Demo Apps

To test demos with real data:
```bash
# 1. Ensure data is extracted
python demo/scripts/run_demo_extraction.py

# 2. Start the full stack
python demo/demo/browser/serve.py

# 3. Open demos at http://localhost:3000
```

### API Endpoints Used by Demos

**Graph API (port 8000, prefix `/api/v1`):**

| Demo | Endpoint | Purpose |
|------|----------|---------|
| index.html | `GET /health/` | Connection check |
| index.html | `GET /statistics/` | Graph statistics (entity_counts, relationship_counts) |
| index.html | `GET /entities/?limit=50` | List entities (returns `{entities, total, offset, limit, has_more}`) |
| index.html | `GET /statistics/graph?limit=150` | Graph visualization (returns `{nodes, edges}`) |
| Lineage | `GET /search/?q=...&limit=10` | Entity search (returns `{results: [{entity, score, matched_fields}]}`) |
| Lineage | `GET /lineage/{id}/upstream` | Upstream deps (returns `{nodes: [{entity, depth, path}], relationships}`) |
| Lineage | `GET /lineage/{id}/downstream` | Downstream deps (same shape) |
| Layers | `GET /layers/overview` | Layer overview (returns `{layers: {business: {...}, ...}}` -- dict, not array!) |
| Layers | `GET /layers/health` | Health per layer (returns `{layers: {business: {health_score, ...}}}`) |
| Layers | `GET /layers/{layer}/entities` | Entities by layer |
| Layers | `GET /layers/{layer}/orphans` | Orphaned entities per layer |
| Similarity | `GET /search/?q=...` | Entity search |
| Similarity | `GET /similarity/entities/{id}/similar` | Find similar entities |
| Similarity | `POST /similarity/compare` | Compare two entities |
| Similarity | `GET /similarity/duplicates` | Detect duplicates |

**NL2SQL Service (port 8001, prefix `/api/v1/nl2sql`):**

| Demo | Endpoint | Purpose |
|------|----------|---------|
| chat.html | `POST /chat/stream` | SSE streaming chat |
| chat.html | `GET /chat/conversations` | List conversations |
| chat.html | `WS /chat/ws` | WebSocket streaming |
| NL2SQL v2 | `POST /session/create` | Create session |
| NL2SQL v2 | `POST /pipeline/run` | Run NL2SQL pipeline |

### Browser Console Debugging

Open browser DevTools (F12) and check:
1. Network tab - are API calls succeeding?
2. Console tab - any JavaScript errors?
3. Elements tab - are elements rendering?

---

*Created: 2026-01-13*
*Last Updated: 2026-04-01*

---

## Implementation Plan Reference

All issues above have been consolidated into **Phase 15** of the main implementation plan.

**See**: [IMPLEMENTATION_PLAN.md](../IMPLEMENTATION_PLAN.md#phase-15-demo-app-improvements--new-features)

| Issue Here | Implementation Plan Task |
|------------|-------------------------|
| Issue 1: Lineage Explorer | Task 15.1 |
| Issue 2: NL2SQL Graph Integration | Task 15.2 |
| Issue 3: NL2SQL LLM Statistics | Task 15.3 |
| Issue 4: NL2SQL Graph Traversal | Task 15.4 |
| Issue 5: Layers Demo | Task 15.5 |
| Issue 6: Similarity Demo | Task 15.6 |
| Issue 7: Graph Explorer | Task 15.7 |
| Issue 8: Talk to Data Model | Task 15.8 |
