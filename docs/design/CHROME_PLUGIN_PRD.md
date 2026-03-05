# Chrome Plugin PRD: Graph-Powered SQL Assistant for BigQuery Console

**Status:** V1 Implemented (2026-03-05)
**Author:** Data Context Engine Team
**Date:** 2026-02-25
**GitHub Issue:** [#31](https://github.com/jskura/data-context-engine/issues/31)
**Implementation:** `chrome-plugin/` directory — see `chrome-plugin/README.md`

---

## 1. Problem Statement

Data analysts working in the BigQuery Console lack real-time guidance about their organization's data landscape. They face three recurring friction points:

1. **"Which table should I use?"** -- Multiple tables may contain similar data (raw vs. curated, staging vs. mart). Analysts guess or ask colleagues.
2. **"How do I join these tables?"** -- Join keys aren't always obvious. Naming conventions vary across datasets. Wrong joins produce silent data quality issues.
3. **"What metrics exist for this concept?"** -- Business terms like "revenue" or "churn" may map to different calculations depending on context. Analysts reinvent metrics instead of reusing governed definitions.

The Data Context Engine already solves these problems through its knowledge graph -- 417+ entities, 900+ relationships, glossary terms, lineage, confidence scores, and personalization. But this intelligence is locked behind API calls and the Graph Explorer UI. It needs to meet analysts **where they work**: inside the BigQuery Console.

## 2. Solution Overview

A Chrome extension that renders a **persistent side panel** alongside the BigQuery SQL editor. As the analyst writes SQL, the plugin parses the query in real-time and surfaces:

- **Table suggestions** ranked by relevance, quality, and the user's role
- **Join recommendations** with exact key conditions and confidence scores
- **Metric/dimension suggestions** from the glossary with governed SQL expressions
- **Data quality warnings** (freshness, test failures, PII flags)
- **Lineage context** showing where data flows from/to

All powered by the existing Graph API (`/fast/*` for <100ms responses, `/deep/*` for rich context).

### Why a Chrome Plugin?

| Alternative | Why not |
|------------|---------|
| VS Code extension | Analysts use BigQuery Console, not VS Code for SQL |
| Standalone web app | Already exists (Graph Explorer UI) -- but requires context switching |
| BigQuery Connected Sheets | No SQL editing context |
| Bookmarklet | Can't maintain persistent state or side panel |

A Chrome side panel is the **lowest-friction integration** -- no BigQuery API changes needed, works with existing auth, updates in real-time.

## 3. Target Users

| Role | Primary Need | Personalization Behavior |
|------|-------------|------------------------|
| **Data Analyst** (Sales/Marketing/Finance) | Find the right table, correct metric definition | Role-specific table ranking, domain-filtered glossary |
| **Data Engineer** | Validate join paths, check lineage, assess quality | Show lineage depth, quality scores, upstream dependencies |
| **Analytics Engineer** | Discover existing models before creating new ones | Highlight dbt models, show materialization type, test coverage |
| **Executive / Business User** | Understand what metrics mean | Simplified view, business terms over technical names |

Personalization uses the existing 6-role system (Sales, Marketing, Finance, Engineering, Data, Executive) via the `user_role` parameter on all API calls.

## 4. User Experience

### 4.1 Installation & Setup

1. User installs extension (sideloaded or Chrome Web Store)
2. Extension options page: configure Graph API URL (default: `http://localhost:8000`)
3. Select role from dropdown (Sales, Marketing, Finance, Engineering, Data, Executive)
4. Optional: enter user ID for personalized learning (query history, feedback)
5. Extension icon appears in Chrome toolbar; side panel toggle

### 4.2 Side Panel Layout

```
+------------------------------------------+----------------------------+
|  BigQuery Console (SQL Editor)           |  Data Context Panel        |
|                                          |                            |
|  SELECT                                  |  [Role: Sales v] [Search]  |
|    c.name,                               |                            |
|    SUM(o.amount) as total_revenue        |  --- ACTIVE TABLES ---     |
|  FROM `project.dataset.customers` c      |  customers          0.95   |
|  JOIN `project.dataset.orders` o         |    12 cols | 1.2M rows    |
|    ON c.id = o.customer_id               |    Quality: 94% | Fresh    |
|  WHERE o.created_at > '2025-01-01'       |  orders             0.92   |
|  GROUP BY c.name                         |    8 cols | 5.4M rows     |
|                                          |    Quality: 91% | Fresh    |
|                                          |                            |
|                                          |  --- SUGGESTED JOINS ---   |
|                                          |  + products                |
|                                          |    orders.product_id =     |
|                                          |    products.id             |
|                                          |    Confidence: 0.95 (FK)   |
|                                          |  + subscriptions           |
|                                          |    customers.id =          |
|                                          |    subscriptions.cust_id   |
|                                          |    Confidence: 0.87 (usage)|
|                                          |                            |
|                                          |  --- METRICS ---           |
|                                          |  "total_revenue"           |
|                                          |  = SUM(orders.amount)      |
|                                          |  Governed | Finance domain |
|                                          |                            |
|                                          |  "churn_rate" (related)    |
|                                          |  Role boost: +0.85 (Sales) |
|                                          |                            |
|                                          |  --- WARNINGS ---          |
|                                          |  ! orders: PII detected    |
|                                          |    (customer_email)        |
|                                          |  i customers: last updated |
|                                          |    2 hours ago             |
+------------------------------------------+----------------------------+
```

### 4.3 Interaction Flows

#### Flow 1: Table Discovery (Empty Editor)

```
Analyst opens BigQuery Console
    |
Side panel shows:
    - "Start typing or search for tables..."
    - [Search box] -- calls GET /fast/search?q={input}&user_role={role}
    - Recently used tables (from personalization profile)
    - Recommended tables for role
    |
Analyst types "SELECT * FROM" or clicks search
    |
Plugin shows ranked table suggestions
    - Each card: name, description, row count, quality score, relevance
    - Click to insert fully-qualified table name into editor
```

#### Flow 2: Join Suggestion (Table Selected)

```
Analyst has written: SELECT ... FROM `project.dataset.orders` o
    |
Plugin detects "orders" table in query
    |
Calls GET /fast/tables/{orders_id}/joins
    |
Side panel shows "Suggested Joins" section:
    - customers (confidence: 0.95, source: foreign_key)
      "orders.customer_id = customers.id"
      [Insert JOIN] button
    - products (confidence: 0.90, source: foreign_key)
      "orders.product_id = products.id"
      [Insert JOIN] button
    - subscriptions (confidence: 0.72, source: usage_pattern)
      "orders.customer_id = subscriptions.customer_id"
      [Insert JOIN] button -- dimmer, lower confidence
    |
Analyst clicks [Insert JOIN]
    |
Plugin inserts: JOIN `project.dataset.customers` c ON o.customer_id = c.id
```

#### Flow 3: Metric Resolution (Business Term)

```
Analyst types: SUM(amount) -- or selects "revenue" in search
    |
Plugin calls GET /fast/terms/resolve?term=revenue&role=sales
    |
Side panel shows "Metrics" section:
    - "Revenue" (governed definition)
      = SUM(orders.amount) WHERE status = 'completed'
      Domain: Finance | Confidence: 1.0
      [Copy SQL]
    - "Gross Revenue" (alternative)
      = SUM(orders.amount)  -- no status filter
      Confidence: 0.85
    - "Net Revenue" (alternative)
      = SUM(orders.amount) - SUM(refunds.amount)
      Confidence: 0.80
      Needs: refunds table (not in query)
    |
Analyst clicks [Copy SQL] on governed definition
    |
Clipboard: SUM(orders.amount) -- ready to paste
```

#### Flow 4: Deep Context (On Demand)

```
Analyst clicks [Deep Dive] on a table card
    |
Plugin calls POST /deep/context/generate
    {
        "question": "Tell me about the orders table",
        "user_role": "sales",
        "max_tables": 5
    }
    |
Expanded panel shows:
    - Full column list with roles (dimension/measure/key)
    - Lineage: stg_orders -> int_orders_enriched -> fct_orders -> orders
    - Related glossary terms
    - Example queries from the knowledge graph
    - Quality details: test pass rate, freshness, null rates
```

#### Flow 5: Natural Language Query (Power Feature)

```
Analyst types a question in the search box:
    "What tables have customer churn data?"
    |
Plugin calls POST /deep/context/generate
    {
        "question": "customer churn data",
        "user_role": "sales",
        "max_tables": 10,
        "enable_embeddings": true
    }
    |
Side panel shows ranked results:
    - fct_churn_events (relevance: 0.95, embedding match)
    - dim_customers (relevance: 0.82, has churn_date column)
    - mart_customer_health (relevance: 0.78, usage pattern)
    |
Each result shows discovery source badge:
    [keyword] [embedding] [hybrid]
```

### 4.4 Feedback Loop

The plugin supports the existing usage-based learning system:

- **Implicit signals**: Which suggestions the analyst clicks, which tables they actually use
- **Explicit feedback**: Thumbs up/down on suggestions, "This join is wrong" reporting
- **Learning API**: `POST /api/v1/learning/feedback` with entity_id, signal_type, context

Over time, suggestions improve per-user based on their actual query patterns.

## 5. Technical Architecture

### 5.1 Extension Components

```
chrome-plugin/
  manifest.json              # Manifest V3, permissions, side panel config
  background/
    service-worker.js        # API client, query debouncing, caching
  sidepanel/
    index.html               # Side panel entry point
    App.tsx                   # React root (same stack as Graph Explorer UI)
    components/
      TableCard.tsx           # Table suggestion card
      JoinSuggestion.tsx      # Join recommendation with insert button
      MetricCard.tsx          # Glossary term / metric display
      ColumnList.tsx          # Expandable column list with roles
      QualityBadge.tsx        # Quality score indicator
      WarningBanner.tsx       # PII, freshness, quality warnings
      SearchBox.tsx           # Unified search input
      RoleSelector.tsx        # Role picker (reuse from Graph Explorer)
      DeepDivePanel.tsx       # Expanded context view
      FeedbackButtons.tsx     # Thumbs up/down for learning
    hooks/
      useQueryParser.ts       # Parse SQL to extract table/column refs
      useGraphAPI.ts          # API client hook with caching
      useDebounce.ts          # Debounce query changes
    api/
      client.ts              # Axios client pointing to Graph API
      fast.ts                # /fast/* endpoint wrappers
      deep.ts                # /deep/* endpoint wrappers
      personalization.ts     # Profile & feedback endpoints
  content/
    bigquery-observer.js     # MutationObserver on BQ editor, extract SQL text
    sql-injector.js          # Insert SQL snippets into BQ editor (CodeMirror API)
  options/
    index.html               # Settings page (API URL, role, user ID)
  assets/
    icons/                   # Extension icons (16, 48, 128px)
```

### 5.2 Key Technical Decisions

| Decision | Choice | Rationale |
|----------|--------|-----------|
| **Manifest version** | V3 | Required for Chrome Web Store; side panel API is V3-only |
| **UI framework** | React + Tailwind | Same stack as Graph Explorer UI; share component patterns |
| **API connection** | Direct to Graph API | Simplest path; CORS header on Graph API (`Access-Control-Allow-Origin`) |
| **SQL parsing** | Lightweight regex + tree-sitter-sql WASM | Extract table names, aliases, join conditions from partial SQL |
| **Query debounce** | 300ms after last keystroke | Balance responsiveness vs. API load |
| **Caching** | Service worker cache, 5-min TTL | Table metadata rarely changes mid-session |
| **BQ editor integration** | MutationObserver on CodeMirror DOM | BQ Console uses CodeMirror; observe `.cm-content` changes |
| **SQL injection** | CodeMirror `dispatch` API | Programmatically insert text at cursor position |

### 5.3 API Integration Map

```
User types SQL
    |
content/bigquery-observer.js
    |-- MutationObserver on .cm-content
    |-- Extracts current SQL text
    |-- Sends to service worker via chrome.runtime.sendMessage
    |
background/service-worker.js
    |-- Debounces (300ms)
    |-- Parses SQL: extract table refs, aliases, columns
    |-- Determines what changed since last parse
    |
    |-- For each NEW table detected:
    |     GET /api/v1/fast/tables/search?q={table_name}
    |     GET /api/v1/fast/tables/{table_id}/joins
    |     GET /api/v1/fast/columns/suggest?context={table_id}
    |
    |-- For search queries:
    |     GET /api/v1/fast/search?q={query}&user_role={role}
    |
    |-- For deep context (on demand):
    |     POST /api/v1/deep/context/generate
    |
    |-- Aggregates responses
    |-- Sends to side panel via chrome.runtime.sendMessage
    |
sidepanel/App.tsx
    |-- Renders table cards, join suggestions, metrics
    |-- User clicks [Insert JOIN]
    |-- Sends insertion request to content script
    |
content/sql-injector.js
    |-- Receives text + position
    |-- Uses CodeMirror dispatch to insert at cursor
```

### 5.4 Graph API Changes Required

Minimal changes to the existing Graph API:

| Change | Scope | Effort |
|--------|-------|--------|
| **CORS headers** | Add `Access-Control-Allow-Origin: *` (or extension origin) to FastAPI middleware | Trivial |
| **Rate limiting** | Optional: per-user rate limit to prevent runaway polling | Low |
| **Batch endpoint** | Optional: `POST /fast/batch` to combine table search + joins + columns in one call | Medium |

The batch endpoint is optional but recommended for performance -- it would reduce 3 sequential calls to 1 round-trip when a new table is detected.

### 5.5 Authentication (Future)

For internal use: no auth needed (localhost or VPN-accessible API).

For Chrome Web Store distribution:
- OAuth2 flow with Google identity (reuse BQ Console session)
- API key stored in `chrome.storage.sync`
- Graph API validates token / API key

## 6. Personalization Deep Dive

The plugin leverages the full personalization stack:

### 6.1 Role-Based Ranking

Every API call includes `user_role`. The graph's `RoleScorer` reranks results:

| If role is... | Boost tables/terms in... | Demote... |
|--------------|--------------------------|-----------|
| Sales | CRM, pipeline, revenue, quotas | Infrastructure, raw logs |
| Marketing | Campaigns, attribution, funnel | Billing internals |
| Finance | Billing, revenue recognition, MRR | Product telemetry |
| Engineering | Raw tables, infrastructure metrics | Curated business views |
| Data | All equally (no bias) | Nothing |
| Executive | KPI marts, summary tables | Raw/staging tables |

### 6.2 Learned Preferences

Via `user_id`, the plugin taps into usage-based learning:

- **Concept affinities**: If this user always resolves "revenue" to `fct_mrr.net_mrr`, that mapping strengthens
- **Table preferences**: Frequently-used tables rank higher in suggestions
- **Co-occurrence patterns**: If this user always joins `orders` with `customers`, that join gets boosted
- **Adaptive weights**: The system balances name matching, domain matching, and user preference based on feedback volume

### 6.3 Feedback Integration

```
Analyst sees suggestion: "Join with products table"
    |-- Clicks [Insert] -> positive signal (implicit)
    |-- Clicks [Not relevant] -> negative signal (explicit)
    |-- Ignores it -> weak negative signal (implicit, after N ignores)
    |
POST /api/v1/learning/feedback
    {
        "user_id": "analyst42",
        "entity_id": "bigquery:project.dataset.products",
        "signal_type": "join_suggestion_accepted",  // or "rejected"
        "context": {
            "source_table": "orders",
            "query_fragment": "SELECT ... FROM orders"
        }
    }
```

## 7. Scope & Phasing

### Phase 1: Core Panel (MVP) -- 2 weeks

**Goal:** Working side panel that shows table context for the current query.

| Feature | API Used | Priority |
|---------|----------|----------|
| BigQuery editor SQL extraction | Content script (no API) | P0 |
| Table detection from SQL | Local SQL parsing | P0 |
| Table metadata display (name, description, row count, quality) | `GET /fast/tables/search` | P0 |
| Join suggestions for detected tables | `GET /fast/tables/{id}/joins` | P0 |
| Click-to-insert JOIN clause | Content script injection | P0 |
| Role selector in panel header | Local state (sent as param) | P0 |
| Extension options page (API URL, role) | `chrome.storage` | P0 |
| CORS support on Graph API | FastAPI middleware | P0 |

**Deliverable:** Analyst can open BQ Console, see a side panel that detects tables in their SQL, shows joinable tables with conditions, and inserts JOINs on click.

### Phase 2: Search & Metrics -- 1 week

| Feature | API Used | Priority |
|---------|----------|----------|
| Search box for tables, terms, columns | `GET /fast/search` | P1 |
| Glossary term resolution | `GET /fast/terms/resolve` | P1 |
| Metric display with governed SQL | Term resolution response | P1 |
| Column suggestions with roles | `GET /fast/columns/suggest` | P1 |
| Copy-to-clipboard for SQL expressions | Local | P1 |

**Deliverable:** Analyst can search for business terms, see governed metric definitions, and discover columns.

### Phase 3: Deep Context & Quality -- 1 week

| Feature | API Used | Priority |
|---------|----------|----------|
| Deep dive panel (expanded table view) | `POST /deep/context/generate` | P2 |
| Lineage visualization (simplified) | Traversal response | P2 |
| Quality warnings (freshness, PII, nulls) | Quality info in context | P2 |
| Example queries from knowledge graph | Context package examples | P2 |
| Natural language table search | `POST /deep/context/generate` with embeddings | P2 |

**Deliverable:** Analyst can deep-dive into any table to see lineage, quality, examples, and can ask natural language questions about data.

### Phase 4: Personalization & Learning -- 1 week

| Feature | API Used | Priority |
|---------|----------|----------|
| User ID configuration | `chrome.storage` | P3 |
| Implicit feedback (click tracking) | `POST /learning/feedback` | P3 |
| Explicit feedback (thumbs up/down) | `POST /learning/feedback` | P3 |
| Personalized ranking (learned preferences) | User profile in API calls | P3 |
| "Recently used" / "Favorites" section | `GET /personalization/profile` | P3 |

**Deliverable:** Suggestions improve over time based on the analyst's actual usage patterns.

### Phase 5: Polish & Distribution -- 1 week

| Feature | Priority |
|---------|----------|
| Keyboard shortcuts (Ctrl+Shift+K for search) | P3 |
| Dark mode (match BQ Console theme) | P3 |
| Offline indicator (API unreachable) | P3 |
| Manifest V3 compliance audit | P3 |
| Chrome Web Store listing (if desired) | P3 |
| Privacy policy & permissions review | P3 |

## 8. SQL Parsing Strategy

The plugin needs to extract structured information from partial, in-progress SQL. This is inherently messy -- the SQL is often syntactically invalid while being typed.

### 8.1 What We Parse

| Element | Example | Detection Method |
|---------|---------|-----------------|
| Table references | `` `project.dataset.table` `` | Regex: after FROM/JOIN keywords, backtick-delimited |
| Table aliases | `customers c`, `orders AS o` | Regex: identifier after table ref |
| Join conditions | `ON c.id = o.customer_id` | Regex: after ON keyword |
| Column references | `c.name`, `SUM(o.amount)` | Regex: `alias.column` pattern |
| Business terms | `revenue`, `churn` | Match against glossary term list (cached) |

### 8.2 Parsing Approach

**Phase 1:** Regex-based parser (fast, handles 80% of cases)
```typescript
// Extract table references
const TABLE_PATTERN = /(?:FROM|JOIN)\s+`?([a-zA-Z0-9_.-]+)`?\s*(?:AS\s+)?([a-zA-Z_]\w*)?/gi;

// Extract business terms (matched against cached glossary)
const words = sql.split(/\s+/);
const matches = words.filter(w => glossaryTerms.has(w.toLowerCase()));
```

**Phase 2 (optional):** tree-sitter-sql compiled to WASM for proper AST parsing. Handles subqueries, CTEs, window functions. Only needed if regex approach proves insufficient.

## 9. Performance Requirements

| Metric | Target | Mechanism |
|--------|--------|-----------|
| Panel update after keystroke | < 500ms | 300ms debounce + <100ms API call + render |
| Table search response | < 100ms | `/fast/tables/search` (indexed) |
| Join suggestion response | < 150ms | `/fast/tables/{id}/joins` (graph traversal) |
| Deep context generation | < 2s | `/deep/context/generate` (on-demand only) |
| Memory footprint | < 50MB | React side panel + small cache |
| Cache hit ratio | > 60% | 5-min TTL, LRU eviction |

### 9.1 Caching Strategy

```
Layer 1: In-memory (service worker)
    - Table metadata: 5 min TTL
    - Join suggestions: 5 min TTL
    - Glossary terms: 30 min TTL (rarely changes)
    - User profile: 10 min TTL

Layer 2: chrome.storage.local
    - Last-used tables (persist across sessions)
    - User preferences (role, API URL)
    - Glossary term list (for offline matching)
```

## 10. Security & Privacy

| Concern | Mitigation |
|---------|------------|
| SQL queries sent to Graph API | API runs internally (localhost/VPN); no query content stored server-side |
| PII in column suggestions | PII flags already in graph; plugin shows warnings, not PII values |
| Extension permissions | Minimal: `sidePanel`, `storage`, `activeTab` (only BQ Console URL pattern) |
| API key exposure | Stored in `chrome.storage.sync` (encrypted by Chrome); not in source |
| CORS | Restrict `Access-Control-Allow-Origin` to extension origin in production |

### 10.1 Manifest Permissions

```json
{
  "permissions": ["sidePanel", "storage", "activeTab"],
  "host_permissions": ["https://console.cloud.google.com/*"],
  "content_scripts": [{
    "matches": ["https://console.cloud.google.com/bigquery*"],
    "js": ["content/bigquery-observer.js"]
  }]
}
```

Narrow host permissions: only activates on BigQuery Console pages.

## 11. Success Metrics

| Metric | Target (3 months post-launch) | Measurement |
|--------|-------------------------------|-------------|
| Daily active users | 5+ analysts using regularly | Extension analytics |
| Join suggestions accepted | > 40% click-through rate | Feedback API signals |
| Time to first JOIN | 50% reduction vs. baseline | User interviews |
| Metric reuse rate | > 60% of metrics come from governed glossary | Feedback tracking |
| Wrong-join incidents | 30% reduction | Data quality ticket tracking |
| Suggestion accuracy | > 80% of shown suggestions are relevant | Thumbs up/down ratio |

## 12. Risks & Mitigations

| Risk | Likelihood | Impact | Mitigation |
|------|-----------|--------|------------|
| BigQuery Console DOM changes break observer | Medium | High | Version-pinned selectors; fallback to `document.querySelectorAll`; E2E tests |
| CodeMirror API not accessible from content script | Low | High | Alternative: clipboard-based insertion; or use `execCommand('insertText')` |
| Graph API latency too high for real-time UX | Low | Medium | Aggressive caching; `/fast` endpoints already <100ms; batch endpoint |
| SQL parsing errors on complex queries | Medium | Low | Graceful degradation -- show search UI if parsing fails; improve parser iteratively |
| Chrome extension review rejection | Low | Medium | Strict Manifest V3 compliance; minimal permissions; privacy policy |
| User doesn't notice the side panel | Medium | Medium | Onboarding tooltip; keyboard shortcut; extension badge with suggestion count |

## 13. Out of Scope (for now)

- **Other SQL editors** (Looker, DBeaver, Hex, etc.) -- focus on BigQuery Console first
- **Query execution** -- plugin suggests and assists, does not run queries
- **AI-generated SQL** -- the NL2SQL pipeline exists but is a separate product; this plugin is about metadata-assisted SQL writing
- **Schema modification suggestions** -- read-only; no DDL recommendations
- **Real-time collaboration** -- single-user experience initially

## 14. Deep Dive: Previously Open Questions

### 14.1 BigQuery Console Editor Technology & SQL Injection Strategy

**Status:** Strong evidence for CodeMirror; runtime probe will confirm version.

#### Evidence: BigQuery Console uses CodeMirror

The [Khan/bigquery-json-extension](https://github.com/Khan/bigquery-json-extension) Chrome extension (open-source, production-tested) confirms the BigQuery editor is **CodeMirror**. Its source code (`js/bq_regex.js`) uses:

```javascript
// Hook into CodeMirror at initialization
window.CodeMirror.defineInitHook(registerCmInstance);

// Read SQL from the editor
var query = cmInstance.getValue();

// Write SQL back to the editor
cmInstance.setValue(expandedQuery);

// Access syntax-highlighted tokens
jQuery('.cm-keyword')   // SQL keywords (SELECT, FROM, JOIN)
jQuery('.cm-variable')  // Variables and identifiers

// Add custom syntax highlighting overlay
cmInstance.addOverlay(cmMode);
```

This is the **CodeMirror 5** API. The extension targeted the old `bigquery.cloud.google.com` domain.

#### Current state: likely CodeMirror 5 or 6

The modern BQ Console (`console.cloud.google.com/bigquery`) may have:
1. **Kept CodeMirror 5** -- most likely; Google tends to keep working infrastructure
2. **Upgraded to CodeMirror 6** -- possible; a [CodeMirror 6 SQL dialect for BigQuery](https://discuss.codemirror.net/t/codemirror-sql-a-codemirror-extension-for-sql-linting-hover-completions-and-more/9515/1) exists in the ecosystem
3. **Wrapped CM in `cfc-` components** -- confirmed that BQ Console uses Google's Cloud Foundation Components (`cfc-panel`, etc.) for the UI shell, but the editor itself is likely still CM underneath

The [BigQuery Toolbox](https://github.com/SebastianArcq/bigquery-toolbox/) extension (current, works on `console.cloud.google.com`) confirms the `cfc-panel` component system for panels but does not interact with the editor text.

#### Integration strategy (informed by evidence)

**Primary path: CodeMirror API (high confidence)**

```javascript
// Phase 1 probe script (~20 lines, runs once to confirm)
function probeEditor() {
    // Check for CM5
    if (window.CodeMirror) {
        console.log('CM5 detected');
        // Use: CodeMirror.defineInitHook, cm.getValue(), cm.setValue()
        return 'cm5';
    }
    // Check for CM6
    const cmEditor = document.querySelector('.cm-editor');
    if (cmEditor) {
        console.log('CM6 detected');
        // Use: EditorView from element, view.state.doc.toString(), view.dispatch()
        return 'cm6';
    }
    // Check for Monaco
    if (window.monaco) {
        console.log('Monaco detected');
        return 'monaco';
    }
    return 'unknown';
}
```

**Reading SQL (by editor version):**

| Editor | Read API | Confidence |
|--------|----------|------------|
| CodeMirror 5 | `cmInstance.getValue()` | Proven (Khan extension) |
| CodeMirror 6 | `view.state.doc.toString()` | Standard CM6 API |
| Either CM | `document.querySelector('.cm-content, .CodeMirror-code')?.textContent` | Fallback |

**Writing SQL (by editor version):**

| Editor | Write API | Preserves undo? |
|--------|-----------|-----------------|
| CodeMirror 5 | `cmInstance.replaceRange(text, cursor)` | Yes |
| CodeMirror 6 | `view.dispatch({ changes: { from: pos, insert: text } })` | Yes |
| Either CM | `document.execCommand('insertText', false, text)` | Yes |
| Any editor | `navigator.clipboard.writeText(text)` + toast | N/A (clipboard) |

**Three-tier fallback strategy (handles any editor):**

```
Tier 1: Native CodeMirror API (best -- high confidence this will work)
    - CM5: window.CodeMirror.defineInitHook() to capture instance
    - CM6: document.querySelector('.cm-editor') + EditorView access
    - Read: getValue() / state.doc.toString()
    - Write: replaceRange() / dispatch({ changes })
    - Preserves undo, syntax highlighting, and cursor position

Tier 2: DOM-level text manipulation (good)
    - Find the focused contenteditable element
    - Use document.execCommand('insertText', false, sqlText)
    - Works across all contenteditable editors (both CM versions use contenteditable)
    - Preserves undo history (unlike direct textContent mutation)
    - Known to work from Chrome content scripts

Tier 3: Clipboard-based insertion (fallback)
    - Copy SQL to clipboard via navigator.clipboard.writeText()
    - Show toast: "SQL copied -- paste with Ctrl+V"
    - Works universally but adds one user action
    - Acceptable UX for longer snippets (JOIN clauses, metric expressions)
```

**Observing SQL changes (reading the editor in real-time):**

| Approach | Pros | Cons | Recommended? |
|----------|------|------|-------------|
| CM5: `cmInstance.on('change', cb)` | Native event; exact change data | Requires CM instance capture | Yes (primary) |
| CM6: `EditorView.updateListener` extension | Native event; structured updates | Requires injecting extension | Yes (primary) |
| `MutationObserver` on `.cm-content` / `.CodeMirror-code` | Works without CM instance; catches all changes | High event volume; debounce needed | Yes (fallback) |
| `input` event on editor element | Low overhead; natural debounce | May miss paste/autocomplete | Supplement only |

**Recommendation:** Capture the CodeMirror instance at init (CM5: `defineInitHook`; CM6: DOM traversal) and use native change events. Fall back to `MutationObserver` with 300ms debounce if instance capture fails.

**Action item for Phase 1:** Run the 20-line probe script in the real BQ Console (via DevTools or content script) to confirm CM version, then lock in the API surface. This is a 10-minute task that de-risks the entire editor integration.

### 14.2 Batch API Endpoint: Build Now or Optimize Later?

**Decision: Build `POST /fast/batch` during Phase 1 -- before the plugin ships.**

**Analysis of the sequential approach:**

When the plugin detects a new table in the SQL, it needs three pieces of data:

```
Sequential (3 round-trips):
    GET /fast/tables/search?q=customers        ~100ms
    GET /fast/tables/{id}/joins                 ~150ms  (waits for table_id from #1)
    GET /fast/columns/suggest?context={id}      ~100ms  (waits for table_id from #1)
    ───────────────────────────────────────────────────
    Total: ~350ms (serial, call 2+3 depend on call 1)
    Note: calls 2 and 3 CAN run in parallel after call 1 resolves
```

```
With parallel fetch after search:
    GET /fast/tables/search?q=customers        ~100ms
    ┌── GET /fast/tables/{id}/joins            ~150ms ──┐
    └── GET /fast/columns/suggest              ~100ms ──┘  (parallel)
    ───────────────────────────────────────────────────
    Total: ~250ms (2 round-trips)
```

```
With batch endpoint (1 round-trip):
    POST /fast/batch { table: "customers", include_joins: true, include_columns: true }
    Server-side: asyncio.gather(search, joins, columns)
    ───────────────────────────────────────────────────
    Total: ~170ms (1 round-trip, server-side parallelism)
```

**Why build it now:**

1. **The codebase already has the pattern.** `context/generator.py` already uses `asyncio.gather()` for parallel graph traversal + embedding search. The batch endpoint follows the exact same pattern.
2. **CORS is already configured.** FastAPI app at `knowledge_extraction/api/main.py:196-203` has full CORS middleware with configurable origins, POST support, and credential handling. Adding the Chrome extension origin is a one-line env var change.
3. **~100 lines of code.** The endpoint delegates to existing service functions -- it's just an aggregator.
4. **Network matters more than compute.** Over VPN or from a remote Graph API, each round-trip adds 20-50ms of network overhead. Batching eliminates 2 of 3 round-trips.
5. **Plugin code gets simpler.** One `fetch()` call instead of a `Promise.all` chain with error handling for partial failures.

**Proposed endpoint:**

```python
# POST /api/v1/fast/batch
class BatchRequest(BaseModel):
    table_name: str                           # Required: table to look up
    include_joins: bool = True                # Include join suggestions
    include_columns: bool = True              # Include column suggestions
    user_role: Optional[str] = None           # For personalization
    limit_joins: int = 10
    limit_columns: int = 20

class BatchResponse(BaseModel):
    table: TableSearchResponse                # Table search results
    joins: Optional[JoinDiscoveryResponse]    # Join suggestions (if requested)
    columns: Optional[ColumnSuggestResponse]  # Column suggestions (if requested)
    took_ms: int                              # Total time

# Implementation: ~100 lines
async def fast_batch(request: BatchRequest):
    # Step 1: Search for the table
    table_result = await table_search(request.table_name)
    if not table_result.results:
        return BatchResponse(table=table_result, took_ms=...)

    table_id = table_result.results[0].entity_id

    # Step 2: Parallel fetch joins + columns
    joins_task = join_discovery(table_id) if request.include_joins else None
    columns_task = column_suggest(table_id) if request.include_columns else None

    results = await asyncio.gather(
        *[t for t in [joins_task, columns_task] if t is not None],
        return_exceptions=True
    )
    # Step 3: Assemble response
    return BatchResponse(table=table_result, joins=..., columns=..., took_ms=...)
```

### 14.3 Offline Mode: Tiered Degradation Strategy

**Decision: Yes, support offline mode with graceful degradation across three tiers.**

The plugin should remain useful even when the Graph API is temporarily unreachable (VPN disconnect, API restart, network blip). This doesn't mean full offline capability -- it means caching enough to cover the 90% case.

**Tiered degradation model:**

```
┌─────────────────────────────────────────────────────────────┐
│ Tier 1: ONLINE (API available)                              │
│   Full functionality. All suggestions live from graph.      │
│   Cache responses in service worker (stale-while-revalidate)│
├─────────────────────────────────────────────────────────────┤
│ Tier 2: STALE (API unreachable, cache warm)                 │
│   Serve cached responses. Show "Last updated: 5 min ago"    │
│   badge. Search still works against cached glossary +       │
│   table list. No deep context or similarity search.         │
├─────────────────────────────────────────────────────────────┤
│ Tier 3: COLD OFFLINE (API unreachable, cache empty)         │
│   Show "Connect to Graph API" prompt.                       │
│   Local SQL parsing still works (table extraction).         │
│   If glossary was synced, show cached term definitions.     │
│   No join suggestions, no column data.                      │
└─────────────────────────────────────────────────────────────┘
```

**What to cache and where:**

| Data | Storage | TTL | Size (est.) | Rationale |
|------|---------|-----|-------------|-----------|
| Glossary terms (full list) | `chrome.storage.local` | 24 hours | ~50KB for 200 terms | Rarely changes; enables offline term matching |
| Table catalog (names + descriptions) | `chrome.storage.local` | 24 hours | ~100KB for 400 tables | Enables offline search by name |
| Recent join suggestions (per table) | Service worker cache | 30 min | ~2KB per table | Most valuable for repeated queries |
| Recent column suggestions (per table) | Service worker cache | 30 min | ~5KB per table | Users often query the same tables |
| User profile (role, preferences) | `chrome.storage.sync` | Session | ~2KB | Syncs across Chrome profiles |
| Deep context responses | Service worker cache | 10 min | ~20KB each | Only for recently viewed tables |
| API health status | In-memory | 30 sec | Negligible | Heartbeat check: `GET /api/v1/health` |

**Total local storage footprint:** ~200KB baseline + ~7KB per actively-used table. Well within Chrome's 10MB `storage.local` quota.

**Cache strategy per data type:**

| Data | Strategy | Reference |
|------|----------|-----------|
| Glossary terms | **Cache-first, background revalidate** -- serve cached instantly, refresh in background. Terms change infrequently. | [Workbox stale-while-revalidate](https://developer.chrome.com/docs/workbox/caching-strategies-overview) |
| Table metadata | **Cache-first, background revalidate** -- same rationale. Table list changes slowly. | |
| Join suggestions | **Network-first, cache fallback** -- joins may update as graph densifies. Prefer fresh data. | |
| Deep context | **Network-only with cache save** -- too dynamic to serve stale. Cache for offline fallback only. | |
| Health check | **Network-only** -- 30-second heartbeat, no caching. | |

**Sync mechanism for glossary and table catalog:**

```typescript
// On extension startup + every 24 hours
async function syncStaticData() {
    try {
        const [glossary, tables] = await Promise.all([
            fetch(`${API_URL}/api/v1/fast/terms/list`),     // All glossary terms
            fetch(`${API_URL}/api/v1/fast/tables/list`),     // All table names + descriptions
        ]);
        await chrome.storage.local.set({
            glossary: await glossary.json(),
            tables: await tables.json(),
            lastSync: Date.now(),
        });
    } catch (e) {
        // API unreachable -- keep existing cached data
        console.warn('Static data sync failed, using cached data');
    }
}
```

**Note:** The Graph API doesn't currently have `/fast/terms/list` or `/fast/tables/list` endpoints (list-all without search query). These would be simple additions (~20 lines each) that return the full glossary and table catalog for offline caching.

**UX indicators:**

| State | Badge | Panel header |
|-------|-------|-------------|
| Online | Green dot | "Data Context" |
| Stale (cached) | Yellow dot | "Data Context (cached 5m ago)" |
| Offline | Red dot | "Data Context (offline)" |

### 14.4 Multi-Tab Support: Per-Tab State with Shared Cache

**Decision: Per-tab state, shared cache.**

The Chrome Side Panel API natively supports this model. Each BQ Console tab gets its own panel instance with independent state, while the service worker manages a single shared cache.

**How it works with Chrome's Side Panel API:**

The [Side Panel API](https://developer.chrome.com/docs/extensions/reference/api/sidePanel) has built-in tab awareness:

```typescript
// Register side panel to only show on BigQuery Console tabs
chrome.sidePanel.setOptions({
    tabId: tabId,
    path: 'sidepanel/index.html',
    enabled: true
});
```

Key behaviors from the [Chrome docs](https://developer.chrome.com/docs/extensions/reference/api/sidePanel):
- "If the same path is set for this tabId and the default tabId, then the panel for this tabId will be a **different instance**"
- "When a user temporarily switches to a tab where the side panel is not enabled, the side panel will be **hidden**. It will automatically show again when the user switches to a tab where it was previously open."
- `onOpened` (Chrome 141+) and `onClosed` (Chrome 142+) events fire with `tabId` for lifecycle tracking

**Architecture:**

```
┌─────────────────────────────────────────────────────┐
│                Service Worker (shared)               │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐ │
│  │ API Cache    │  │ Rate Limiter│  │ SQL Parser   │ │
│  │ (all tabs)   │  │ (global)    │  │ (stateless)  │ │
│  └─────────────┘  └─────────────┘  └─────────────┘ │
│                        │                             │
│         ┌──────────────┼──────────────┐              │
│         ▼              ▼              ▼              │
│  ┌─────────────┐ ┌─────────────┐ ┌─────────────┐   │
│  │ Tab 1 state │ │ Tab 2 state │ │ Tab 3 state │   │
│  │ - SQL text  │ │ - SQL text  │ │ - SQL text  │   │
│  │ - Tables    │ │ - Tables    │ │ - Tables    │   │
│  │ - Joins     │ │ - Joins     │ │ - Joins     │   │
│  └─────────────┘ └─────────────┘ └─────────────┘   │
└─────────────────────────────────────────────────────┘
         │                │               │
         ▼                ▼               ▼
┌─────────────┐  ┌─────────────┐  ┌─────────────┐
│ BQ Tab 1    │  │ BQ Tab 2    │  │ BQ Tab 3    │
│ Side Panel 1│  │ Side Panel 2│  │ Side Panel 3│
│ (own React) │  │ (own React) │  │ (own React) │
└─────────────┘  └─────────────┘  └─────────────┘
```

**What is per-tab (independent):**
- Current SQL text and parsed table references
- Suggested joins and columns (specific to this query)
- Panel scroll position, expanded/collapsed sections
- Deep context responses for tables in this query

**What is shared (service worker):**
- API response cache (keyed by request params, not tab)
- Glossary and table catalog (offline sync data)
- User role and preferences
- Rate limiter state (prevent API flooding from many tabs)
- Feedback queue (batched writes to learning API)

**Communication pattern:**

```typescript
// Content script → Service worker (include tabId)
chrome.runtime.sendMessage({
    type: 'SQL_CHANGED',
    tabId: tabId,
    sql: currentSQL
});

// Service worker → Side panel (route by tabId)
chrome.runtime.sendMessage({
    type: 'SUGGESTIONS_UPDATED',
    tabId: tabId,
    data: { tables, joins, columns }
});

// Side panel filters messages for its own tabId
chrome.runtime.onMessage.addListener((msg) => {
    if (msg.type === 'SUGGESTIONS_UPDATED' && msg.tabId === myTabId) {
        setSuggestions(msg.data);
    }
});
```

**Why per-tab state matters:**
- Analysts often have multiple BQ tabs with different queries (e.g., exploring customers in tab 1, building a revenue report in tab 2)
- Switching tabs should show the right suggestions for that tab's query immediately (from per-tab state), not re-parse and re-fetch
- Shared cache means if both tabs use the `orders` table, the join suggestions are fetched once and served to both

## 15. Dependencies

| Dependency | Status | Owner |
|-----------|--------|-------|
| Graph API running and accessible | Done | Platform team |
| CORS headers on Graph API | Needed (trivial) | Platform team |
| Populated knowledge graph (tables, joins, glossary) | Done (417+ entities, 900+ relationships) | Data team |
| Chrome developer account | Needed for Web Store | Team lead |
| BigQuery Console access for testing | Assumed available | All analysts |

## Appendix A: API Endpoint Reference

| Endpoint | Method | Use Case | Latency |
|----------|--------|----------|---------|
| `/api/v1/fast/tables/search?q=` | GET | Autocomplete table names | <100ms |
| `/api/v1/fast/tables/{id}/joins` | GET | Join key suggestions | <150ms |
| `/api/v1/fast/columns/suggest?context=` | GET | Column autocomplete | <100ms |
| `/api/v1/fast/terms/resolve?term=` | GET | Business term resolution | <100ms |
| `/api/v1/fast/search?q=&user_role=` | GET | Unified search | <150ms |
| `/api/v1/deep/context/generate` | POST | Rich context (on demand) | ~1-2s |
| `/api/v1/deep/traverse/full` | POST | Full graph traversal | ~300ms |
| `/api/v1/deep/similarity/search` | POST | Semantic similarity | ~200ms |
| `/api/v1/personalization/profile/{id}` | GET | User preferences | <100ms |
| `/api/v1/learning/feedback` | POST | Record feedback signals | <50ms |

## Appendix B: Competitive Landscape

| Tool | What it does | How we differ |
|------|-------------|---------------|
| **Atlan** browser extension | Table-level metadata sidebar | We add join suggestions, metric resolution, personalization |
| **BigQuery autocomplete** | Native table/column autocomplete | No business context, no join suggestions, no quality signals |
| **dbt Explorer** | Model documentation browser | No real-time SQL integration, no personalization |
| **Monte Carlo** | Data observability | Quality-focused, no SQL assistance |
| **Metaplane** | Column-level observability | No join or metric suggestions |

Our differentiator: **graph-powered, personalized, real-time SQL assistance** -- not just metadata lookup, but intelligent suggestions based on the full knowledge graph with confidence scores and role-based ranking.
