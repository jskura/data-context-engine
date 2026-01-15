# Talk to My Data Model - Technical Design Document

**Status**: Requirements Complete - Ready for Implementation
**Created**: 2026-01-15
**Priority**: Medium (complements Phase 17)
**Estimated Effort**: 50-70 hours (5 sub-phases)
**Dependencies**: Knowledge Graph, Graph API, LLM Integration, Phase 17 UI

---

## 0. Requirements Interview Results (2026-01-15)

### Key Decisions Made

| # | Decision Area | Choice | Rationale |
|---|---------------|--------|-----------|
| 1 | **Phase 17 Handoff** | Explicit prompt | Ask "Would you like to query this data?" before switching modes |
| 2 | **Stale Metadata** | Admit gaps + confidence scores | Show freshness indicators and extraction timestamps |
| 3 | **Lineage Depth** | Full path to source | Trace all the way to raw/source tables automatically |
| 4 | **Proactivity** | End of response | Answer first, then "Related: This table has known issues..." |
| 5 | **Visualizations** | AUTO for all graphs | Multiple relationship types exist - always render visually |
| 6 | **Role Adaptation** | Offer both levels | Summary + expandable "Technical details" section |
| 7 | **Conflicting Definitions** | Ask for clarification | "'Revenue' has 3 meanings - which context?" |
| 8 | **Context Memory** | Full memory | Connect to things mentioned earlier in conversation |
| 9 | **Impact Scope** | Graph only | All dependencies (dashboards, reports) should be IN the graph |
| 10 | **Ownership Info** | From graph | Whatever owner information we have extracted |
| 11 | **Governance Info** | From graph | Whatever is tagged (PII, retention, etc.) |
| 12 | **Not Found** | Simple message | "I couldn't find X in the knowledge graph" |
| 13 | **Ambiguity** | Best guess + alternatives | Show default interpretation upfront, mention others |
| 14 | **Verbosity** | Concise bullets | Minimal prose, structured lists |
| 15 | **Citations** | Always cite | Every fact links back to source (dbt), (glossary), etc. |
| 16 | **Follow-ups** | Always 2-3 | Suggest follow-up questions after every answer |
| 17 | **Transform Logic** | Always show | "fct_orders aggregates from stg_orders using SUM(amount)" |
| 18 | **Design Intent** | Surface documentation | Pull from dbt docs, column descriptions |
| 19 | **Relationship Strength** | Scores + visuals | Solid/dashed lines AND confidence percentages |
| 20 | **Scope Filtering** | Always global | Search entire graph, no domain filters |
| 21 | **Column Context** | Full context | Table, siblings, data type, stats, sample values |
| 22 | **Comparisons** | Diffs + explanation | Side-by-side differences with narrative |
| 23 | **Path Finding** | Categorized paths | Group by type: direct FK, through fact, through lineage |
| 24 | **Social Proof** | Show popular questions | "Others often ask about this table: ..." |
| 25 | **Slow Queries** | Stream partial | Show results as they come, indicate "still searching..." |
| 26 | **Bookmarks** | No persistence | Conversation history IS the record |
| 27 | **Cycles** | Detect and warn | Show cycle explicitly with warning icon |
| 28 | **UI Integration** | Embedded panel | Chat slides in from side of existing graph browser |
| 29 | **Negation Queries** | Full support | "What tables DON'T have customer data?" |
| 30 | **Unmappable** | Explain limitation | "I can answer questions about schema, lineage..." |
| 31 | **Meta-temporal** | Yes, if tracked | Show extraction timestamps, change history |
| 32 | **Tone** | Professional concise | Direct, factual, minimal personality |
| 33 | **Graph Stats** | Dashboard-like | Support counts, rankings, health metrics |
| 34 | **Statements** | Acknowledge + verify | Check against graph, offer to flag discrepancies |
| 35 | **Feedback** | Learn from it | Store corrections, improve future answers |
| 36 | **Onboarding** | Suggested starting points | "New here? Try asking about: core entities..." |
| 37 | **Multi-device** | Synced | Continue any conversation from any device |
| 38 | **Large Results** | Paginate | Show first 20, offer "show more" |
| 39 | **NL Filtering** | Full NL | Parse any filter combination from natural language |
| 40 | **History Sharing** | Unified with Phase 17 | One conversation can span both modes seamlessly |

### Design Principles (Derived from Decisions)

1. **Graph is truth**: All information comes from the knowledge graph - single source
2. **Visual by default**: Automatically render graph visualizations for relationships
3. **Full transparency**: Always cite sources, show confidence, explain lineage
4. **Unified experience**: Seamless with Phase 17, shared history, embedded UI
5. **Progressive disclosure**: Concise bullets first, expandable technical details
6. **Learning system**: Remember corrections, show popular questions, improve over time

---

## 1. Executive Summary

### 1.1 Vision Statement

"Talk to My Data Model" is a conversational interface for exploring **metadata** - schemas, relationships, lineage, and business definitions. Unlike Phase 17 which queries actual data, this system helps users understand the data model itself through natural dialogue with automatic graph visualization.

### 1.2 Key Differentiators from Phase 17

| Aspect | Phase 17: Talk to My Data | Phase 19: Talk to My Data Model |
|--------|---------------------------|----------------------------------|
| **Purpose** | Query actual data | Explore metadata/schema |
| **Output** | SQL + query results | Explanations + graph visualizations |
| **Example** | "Top customers by revenue?" | "What tables contain customer data?" |
| **Complexity** | High (SQL generation risk) | Medium (graph traversal) |
| **Risk** | Wrong data returned | Wrong explanation given |
| **Visualization** | Charts of data | Graph diagrams of relationships |

### 1.3 Target User Personas

**Primary: Data Engineer (Jamie)**
- Building new models, needs to understand existing schema
- Wants to prevent duplicate model creation
- Asks about lineage, dependencies, transformations
- Values technical accuracy and full context

**Secondary: Data Analyst (Taylor)**
- Learning the data model for the first time
- Asks "What tables have X?" and "How do these connect?"
- Needs plain-language explanations of business terms
- Wants to understand data quality and trustworthiness

**Tertiary: Data Steward (Morgan)**
- Responsible for data governance
- Asks about ownership, PII, compliance tags
- Needs impact analysis for changes
- Wants to verify documentation accuracy

---

## 2. Core Capabilities

### 2.1 Conversational Interaction Model

```
User: "What tables contain customer data?"

System: Found 12 tables with customer-related data (dbt metadata):

         Core tables:
         • dim_customers - Primary customer dimension (dbt)
         • fct_customer_orders - Customer order facts (dbt)
         • stg_customers - Staging from Salesforce (BigQuery)

         [GRAPH: Shows 12 nodes with relationship edges]

         Others often ask:
         • "How does dim_customers get populated?"
         • "What joins to dim_customers?"
         • "What's the difference between dim_customers and stg_customers?"

User: "Show me the lineage for dim_customers"

System: Complete lineage for dim_customers:

         [GRAPH: Full DAG from source to dim_customers]

         Path: raw_salesforce.accounts
               → stg_customers (FILTERED: active only)
               → int_customers_enriched (JOINED: with support tickets)
               → dim_customers (AGGREGATED: lifetime metrics)

         Transformations at each step:
         • stg_customers: Filters WHERE is_active = true (dbt)
         • int_customers_enriched: LEFT JOIN with stg_support_tickets (dbt)
         • dim_customers: Adds calculated fields: lifetime_value, tenure_days (dbt)

         ⚠️ Note: raw_salesforce.accounts was last extracted 6 hours ago.

         Related: dim_customers has 3 downstream dependents.
         Want to see what uses this table?
```

### 2.2 Capability Categories

#### 2.2.1 Schema Discovery
- Find tables/columns by name, description, or content type
- Full NL filtering ("customer tables created by analytics team")
- Negative queries ("tables WITHOUT customer data")
- Full column context (siblings, types, stats)

#### 2.2.2 Lineage Exploration
- Full path to source automatically
- Transformation logic at each step
- Cycle detection with explicit warnings
- Confidence scoring on relationships

#### 2.2.3 Relationship Understanding
- Path finding with categorization (FK, fact, lineage)
- Comparison support ("difference between X and Y")
- Visual graph rendering for all relationship types
- Relationship strength via scores and visual styling

#### 2.2.4 Business Term Clarification
- Surface documentation from dbt/glossary
- Handle conflicting definitions via clarification
- Map business terms to physical assets
- Show popular questions others have asked

#### 2.2.5 Impact Analysis
- Downstream dependency discovery (from graph)
- Ownership information
- Governance tags (PII, retention, compliance)
- Change impact assessment

#### 2.2.6 Graph Statistics
- Aggregate questions ("How many tables?")
- Rankings ("Most connected entity")
- Health metrics and coverage stats

---

## 3. System Architecture

### 3.1 High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                       Talk to My Data Model Service                              │
├─────────────────────────────────────────────────────────────────────────────────┤
│                                                                                  │
│  ┌──────────────┐     ┌──────────────┐     ┌──────────────┐     ┌────────────┐ │
│  │   Question   │     │    Graph     │     │   Response   │     │   Visual   │ │
│  │   Parser     │────▶│   Traverser  │────▶│  Formatter   │────▶│  Renderer  │ │
│  └──────────────┘     └──────────────┘     └──────────────┘     └────────────┘ │
│         │                    │                    │                    │        │
│         │                    │                    │                    │        │
│         ▼                    ▼                    ▼                    ▼        │
│  ┌──────────────┐     ┌──────────────┐     ┌──────────────┐     ┌────────────┐ │
│  │     LLM      │     │  Knowledge   │     │   Memory     │     │   vis.js   │ │
│  │   (Gemini)   │     │    Graph     │     │   Store      │     │   Graphs   │ │
│  └──────────────┘     └──────────────┘     └──────────────┘     └────────────┘ │
│                                                                                  │
├─────────────────────────────────────────────────────────────────────────────────┤
│                           Integration Layer                                      │
│                                                                                  │
│  ┌────────────┐  ┌────────────┐  ┌────────────┐  ┌────────────┐  ┌───────────┐ │
│  │  Phase 17  │  │  Feedback  │  │  Popular   │  │  Freshness │  │  Graph    │ │
│  │  Handoff   │  │  Learning  │  │  Questions │  │  Tracker   │  │  Browser  │ │
│  └────────────┘  └────────────┘  └────────────┘  └────────────┘  └───────────┘ │
│                                                                                  │
└─────────────────────────────────────────────────────────────────────────────────┘
```

### 3.2 Core Components

#### 3.2.1 Question Parser
**Responsibility**: Parse natural language into graph query intent

```python
class QuestionParser:
    """Parse metadata questions into structured intents."""

    async def parse(
        self,
        question: str,
        conversation_context: List[Turn]
    ) -> MetadataIntent:
        """
        Parse question into one of:
        - SCHEMA_DISCOVERY: "What tables have X?"
        - LINEAGE_QUERY: "How does X get populated?"
        - RELATIONSHIP_QUERY: "What joins to X?"
        - COMPARISON: "Difference between X and Y"
        - PATH_FINDING: "How do X and Y connect?"
        - IMPACT_ANALYSIS: "What breaks if I change X?"
        - DEFINITION_LOOKUP: "What does X mean?"
        - GRAPH_STATS: "How many tables?"
        - NEGATION: "What doesn't have X?"
        """
        pass

    async def extract_entities(
        self,
        question: str
    ) -> List[EntityReference]:
        """Extract table/column/term references from question."""
        pass
```

#### 3.2.2 Graph Traverser
**Responsibility**: Execute graph queries based on intent

```python
class GraphTraverser:
    """Execute graph traversals for metadata queries."""

    async def traverse(
        self,
        intent: MetadataIntent,
        entities: List[EntityReference]
    ) -> AsyncIterator[TraversalResult]:
        """
        Stream traversal results as they're found.
        Supports partial results for slow queries.
        """
        pass

    async def find_lineage(
        self,
        entity_id: str,
        direction: Literal["upstream", "downstream", "both"]
    ) -> LineageResult:
        """
        Trace full lineage path to source.
        Detects cycles and includes transformation logic.
        """
        pass

    async def find_paths(
        self,
        source: str,
        target: str
    ) -> CategorizedPaths:
        """
        Find all paths between entities.
        Categorize by: direct FK, through fact, through lineage.
        """
        pass

    async def compute_stats(
        self,
        stat_type: str
    ) -> GraphStatistics:
        """Compute aggregate graph statistics."""
        pass
```

#### 3.2.3 Response Formatter
**Responsibility**: Format graph results into natural language

```python
class ResponseFormatter:
    """Format graph results as conversational responses."""

    async def format(
        self,
        results: TraversalResult,
        intent: MetadataIntent,
        detail_level: Literal["summary", "full"]
    ) -> FormattedResponse:
        """
        Format response with:
        - Concise bullet points (summary)
        - Expandable technical details
        - Source citations (dbt), (glossary), etc.
        - Confidence scores where applicable
        - Related insights at end
        - 2-3 follow-up suggestions
        """
        pass

    async def format_comparison(
        self,
        entity_a: EntityDetails,
        entity_b: EntityDetails
    ) -> ComparisonResponse:
        """Format side-by-side comparison with diffs highlighted."""
        pass
```

#### 3.2.4 Visual Renderer
**Responsibility**: Generate graph visualizations

```python
class VisualRenderer:
    """Generate vis.js graph visualizations."""

    async def render_graph(
        self,
        nodes: List[GraphNode],
        edges: List[GraphEdge]
    ) -> VisualizationData:
        """
        Render graph with:
        - Solid lines for certain relationships
        - Dashed lines for inferred relationships
        - Confidence % labels on edges
        - Node styling by type (table, column, etc.)
        - Cycle highlighting with warning icons
        """
        pass

    async def render_lineage_dag(
        self,
        lineage: LineageResult
    ) -> VisualizationData:
        """Render lineage as directed acyclic graph."""
        pass
```

### 3.3 Data Flow

```
User Question
     │
     ▼
┌─────────────────────┐
│ Question Parser     │
│ - Intent detection  │
│ - Entity extraction │
│ - Context merge     │
└─────────────────────┘
     │
     ▼
┌─────────────────────┐         ┌───────────────────┐
│ Ambiguity Check     │────────▶│ Clarification     │
│ - Multiple meanings?│         │ (ask user)        │
│ - Best guess +      │◀────────│                   │
│   alternatives      │         └───────────────────┘
└─────────────────────┘
     │
     ▼
┌─────────────────────┐
│ Graph Traverser     │─────────┐
│ - Execute query     │         │ Stream partial
│ - Detect cycles     │         │ results
│ - Compute stats     │         ▼
└─────────────────────┘    [UI updates]
     │
     ▼
┌─────────────────────┐
│ Response Formatter  │
│ - Concise bullets   │
│ - Source citations  │
│ - Confidence scores │
└─────────────────────┘
     │
     ▼
┌─────────────────────┐
│ Visual Renderer     │
│ - AUTO graph render │
│ - Strength styling  │
│ - Cycle warnings    │
└─────────────────────┘
     │
     ▼
┌─────────────────────┐
│ Response Assembly   │
│ - Main answer       │
│ - Graph visual      │
│ - Related insights  │
│ - Popular questions │
│ - 2-3 follow-ups    │
└─────────────────────┘
     │
     ▼
┌─────────────────────┐
│ Memory Update       │
│ - Store in Neo4j    │
│ - Learn from        │
│   corrections       │
│ - Sync multi-device │
└─────────────────────┘
     │
     ▼
Response to User
```

---

## 4. Question Types & Response Patterns

### 4.1 Schema Discovery

**Pattern**: "What/Which/Find" questions about existence

```
User: "What tables contain revenue data?"

System: Found 8 tables with revenue-related data:

         Fact tables:
         • fct_revenue - Daily revenue by product (dbt)
         • fct_orders - Order-level revenue (dbt)

         Dimension tables:
         • dim_products - Product pricing info (dbt)

         Staging:
         • stg_stripe_invoices - Raw invoice data (BigQuery)

         [GRAPH: 8 nodes with relationships]

         Confidence: High (exact match on column names/descriptions)

         Others often ask:
         • "How is net revenue calculated?"
         • "What's the difference between fct_revenue and fct_orders?"
```

### 4.2 Lineage Exploration

**Pattern**: "How/Where/Trace" questions about data flow

```
User: "How does dim_customers get its data?"

System: Lineage for dim_customers (full path to source):

         [GRAPH: DAG showing complete lineage]

         Source → Target path:

         1. raw_salesforce.accounts (BigQuery)
            ↓ EXACT_COPY
         2. stg_salesforce_accounts (dbt)
            ↓ FILTERED: WHERE is_deleted = false
         3. stg_customers (dbt)
            ↓ JOINED: LEFT JOIN stg_support_tickets ON customer_id
         4. int_customers_enriched (dbt)
            ↓ AGGREGATED: SUM(order_total), COUNT(orders)
         5. dim_customers (dbt)

         Transformation details:
         • Step 3: Adds support_ticket_count column
         • Step 5: Calculates lifetime_value, customer_tenure_days

         ⚠️ Freshness: stg_salesforce_accounts extracted 4 hours ago

         Related: This table has 6 downstream dependents.
```

### 4.3 Relationship Understanding

**Pattern**: "What joins/connects/relates" questions

```
User: "How do orders and customers relate?"

System: Paths between orders and customers:

         [GRAPH: Shows all connection paths]

         Direct FK paths:
         • fct_orders.customer_id → dim_customers.customer_id (95% confidence)

         Through fact tables:
         • fct_orders → fct_customer_lifetime → dim_customers

         Through lineage:
         • fct_orders ← stg_orders ← raw_orders
           dim_customers ← stg_customers ← raw_salesforce
           (Share common source: raw_salesforce)

         Recommended join:
         fct_orders.customer_id = dim_customers.customer_id (dbt)

         You might also ask:
         • "What other tables join to dim_customers?"
         • "Show me the grain of fct_orders"
```

### 4.4 Comparison

**Pattern**: "Difference/Compare" questions

```
User: "What's the difference between fct_orders and fct_order_items?"

System: Comparison: fct_orders vs fct_order_items

         | Aspect      | fct_orders        | fct_order_items      |
         |-------------|-------------------|----------------------|
         | Grain       | One row per order | One row per line item|
         | Row count   | 1.2M              | 4.8M                 |
         | Primary key | order_id          | order_item_id        |
         | Owner       | analytics-team    | analytics-team       |

         Key differences:
         • fct_order_items has product_id, quantity, unit_price
         • fct_orders has order_total (aggregated)
         • fct_order_items ROLLS UP to fct_orders

         [GRAPH: Shows relationship between the two]

         Use fct_orders for: Order-level analysis
         Use fct_order_items for: Product-level analysis

         Source: (dbt model descriptions)
```

### 4.5 Impact Analysis

**Pattern**: "What breaks/depends/uses" questions

```
User: "What would break if I change dim_customers.customer_id?"

System: Impact analysis for dim_customers.customer_id:

         [GRAPH: Downstream dependency tree]

         Direct dependents (6):
         • fct_orders (FK reference) - analytics-team
         • fct_customer_lifetime (FK reference) - analytics-team
         • rpt_customer_summary (uses column) - bi-team
         • dashboard_customer_360 (Looker) - sales-ops
         • alert_churn_risk (scheduled query) - data-eng
         • export_customer_list (Dataform) - marketing

         Indirect dependents (12):
         • [Expand to see full tree]

         Owners to notify:
         • analytics-team (3 assets)
         • bi-team (1 asset)
         • sales-ops (1 asset)

         ⚠️ HIGH IMPACT: This column is referenced by 18 downstream assets.

         Related: Want to see the full dependency graph?
```

### 4.6 Definition Lookup

**Pattern**: "What does X mean" questions

```
User: "What does 'active customer' mean in our data?"

System: "Active Customer" has 2 definitions in the glossary:

         1. Sales definition (Dataplex Glossary):
            "Customer with at least one order in the last 90 days"
            Used in: dim_customers.is_active, rpt_sales_dashboard

         2. Product definition (dbt docs):
            "Customer with login activity in the last 30 days"
            Used in: dim_product_users.is_active

         Which context are you working in?
         [Sales] [Product]

         Related: The distinction matters for churn calculations.
```

### 4.7 Negation Queries

**Pattern**: "What doesn't/isn't/without" questions

```
User: "Which tables don't have an owner assigned?"

System: Tables without owner metadata (23 of 156 total):

         Staging tables (15):
         • stg_legacy_orders - unknown origin
         • stg_temp_migration - likely deprecated
         • [+13 more]

         Raw tables (8):
         • raw_manual_uploads - ad-hoc data
         • raw_one_time_import - migration artifact
         • [+6 more]

         [GRAPH: Orphan nodes highlighted]

         Suggestion: These may be candidates for cleanup or ownership assignment.

         Related: 85% of your tables have owners assigned.
```

### 4.8 Graph Statistics

**Pattern**: "How many/most/least" aggregate questions

```
User: "What's our most connected table?"

System: Graph connectivity analysis:

         Most connected (by edge count):
         1. dim_customers - 47 edges (15 incoming, 32 outgoing)
         2. fct_orders - 38 edges (12 incoming, 26 outgoing)
         3. dim_products - 31 edges (8 incoming, 23 outgoing)

         [GRAPH: Top 10 most connected, sized by edge count]

         Statistics:
         • Total tables: 156
         • Total relationships: 892
         • Average edges per table: 5.7
         • Orphan tables (0 edges): 3

         dim_customers is a hub table - changes here have wide impact.
```

---

## 5. Memory & Personalization

### 5.1 Memory Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                      MEMORY ARCHITECTURE                         │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  SESSION MEMORY (ephemeral)                                      │
│  ├── Current conversation turns                                  │
│  ├── Referenced entities (for "that table" resolution)          │
│  ├── Active comparisons                                          │
│  └── Pending clarifications                                      │
│                                                                  │
│  USER MEMORY (persistent - synced across devices)                │
│  ├── Preferred detail level (summary vs technical)               │
│  ├── Term disambiguation history                                 │
│  ├── Feedback corrections (learned facts)                        │
│  ├── Exploration history                                         │
│  └── Role/department context                                     │
│                                                                  │
│  ORGANIZATIONAL MEMORY (shared)                                  │
│  ├── Popular questions per entity                                │
│  ├── Common clarifications                                       │
│  ├── Known issues/warnings                                       │
│  └── Correction history (community knowledge)                    │
│                                                                  │
│  UNIFIED WITH PHASE 17                                           │
│  ├── Shared conversation history                                 │
│  ├── Seamless mode switching                                     │
│  └── Context carries across modes                                │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

### 5.2 Context Memory Examples

**Full memory across conversation:**
```
Turn 1 - User: "Tell me about dim_customers"
Turn 2 - User: "What feeds into it?"
         System: [understands "it" = dim_customers from Turn 1]
Turn 3 - User: "Compare that to dim_users"
         System: [understands "that" = dim_customers]
Turn 4 - User: "The first one - who owns it?"
         System: [resolves "first one" = dim_customers from comparison]
```

### 5.3 Learning from Feedback

```python
@dataclass
class FeedbackCorrection:
    """User correction that improves future answers."""

    entity_id: str
    correction_type: str  # "wrong_owner", "outdated_description", "missing_tag"
    original_value: str
    corrected_value: str
    user_id: str
    timestamp: datetime
    confidence: float = 0.8  # Starts uncertain, increases with confirmations

    # Applied to future answers once confidence > 0.9
```

**Example flow:**
```
User: "dim_customers is actually owned by the analytics team, not data-eng"

System: Thanks for the correction! I've noted that dim_customers
        is owned by analytics-team.

        Would you like me to apply this to future answers?
        [Yes, remember this] [No, just this once]

User: [Yes]

System: Got it. I'll show analytics-team as the owner for dim_customers.
        (Note: The graph metadata still shows data-eng - this is a
        local correction until the source is updated.)
```

---

## 6. UI Integration

### 6.1 Embedded Panel Design

```
┌─────────────────────────────────────────────────────────────────────────┐
│  Knowledge Graph Browser                              [Chat ▶] [?]      │
├─────────────────────────────────────────────────────────────────────────┤
│                                                    │                    │
│                                                    │ ┌────────────────┐│
│                                                    │ │ Talk to Model  ││
│                                                    │ ├────────────────┤│
│           Main Graph Visualization                 │ │                ││
│                                                    │ │ You: What      ││
│               (vis.js canvas)                      │ │ tables have    ││
│                                                    │ │ customer data? ││
│                                                    │ │                ││
│                                                    │ │ [Response...]  ││
│                                                    │ │                ││
│                                                    │ │ [Mini graph]   ││
│                                                    │ │                ││
│                                                    │ │ ────────────── ││
│                                                    │ │ Ask about the  ││
│                                                    │ │ data model...  ││
│                                                    │ └────────────────┘│
│                                                    │                    │
└─────────────────────────────────────────────────────────────────────────┘
```

### 6.2 Panel States

**Collapsed (default):**
- Small [Chat] button in toolbar
- Expands on click

**Expanded:**
- 30% width panel slides in from right
- Main graph view adjusts
- Mini graphs render inline in chat

**Full screen:**
- Optional expand to full screen for complex graphs
- "Pop out" visualization to main canvas

### 6.3 Phase 17 Handoff

```
User: "What tables have revenue data?"

System: Found 8 tables with revenue data...
        [Shows results]

        Would you like to query the actual revenue?
        [Query Revenue Data →]

User: [Clicks button]

System: Switching to data query mode...

        Context carried over:
        • Tables: fct_revenue, fct_orders
        • You were exploring: revenue data

        What would you like to know about the revenue?
```

---

## 7. API Specification

### 7.1 Endpoints

#### Send Model Question
```
POST /api/v1/model/conversations/{conversation_id}/messages
```
```json
{
  "message": "What tables contain customer data?",
  "context": {
    "mode": "model",  // vs "data" for Phase 17
    "detail_level": "summary"  // or "full"
  }
}
```

Response:
```json
{
  "response": {
    "type": "schema_discovery",
    "content": {
      "summary": "Found 12 tables with customer-related data",
      "entities": [
        {
          "id": "dim_customers",
          "name": "dim_customers",
          "type": "table",
          "source": "dbt",
          "confidence": 0.95
        }
      ],
      "technical_details": "...",  // Expandable
      "citations": [
        {"text": "Primary customer dimension", "source": "dbt"}
      ]
    },
    "visualization": {
      "nodes": [...],
      "edges": [...],
      "layout": "force-directed"
    },
    "related_insights": [
      "dim_customers has 3 quality issues"
    ],
    "popular_questions": [
      "How does dim_customers get populated?",
      "What joins to dim_customers?"
    ],
    "follow_ups": [
      "Show lineage for dim_customers",
      "What's the difference between dim_customers and stg_customers?",
      "Who owns the customer data?"
    ]
  },
  "freshness": {
    "last_extraction": "2026-01-15T10:30:00Z",
    "confidence": 0.92
  },
  "can_query_data": true,
  "phase17_context": {
    "relevant_tables": ["dim_customers", "fct_customer_orders"],
    "suggested_question": "Show me top customers by lifetime value"
  }
}
```

#### Get Graph Statistics
```
GET /api/v1/model/stats
```

Response:
```json
{
  "total_tables": 156,
  "total_columns": 2847,
  "total_relationships": 892,
  "avg_edges_per_node": 5.7,
  "most_connected": [
    {"id": "dim_customers", "edge_count": 47}
  ],
  "orphan_nodes": 3,
  "coverage": {
    "with_descriptions": 0.82,
    "with_owners": 0.85,
    "with_tags": 0.67
  }
}
```

#### Submit Feedback
```
POST /api/v1/model/feedback
```
```json
{
  "entity_id": "dim_customers",
  "correction_type": "wrong_owner",
  "original_value": "data-eng",
  "corrected_value": "analytics-team",
  "persist": true
}
```

### 7.2 WebSocket for Streaming

```
WS /api/v1/model/conversations/{id}/stream
```

Messages:
```json
// Client → Server
{"type": "question", "content": "Show full lineage for dim_customers"}

// Server → Client (streaming)
{"type": "status", "content": "Traversing upstream lineage..."}
{"type": "partial", "nodes_found": 3, "content": "Found 3 upstream tables..."}
{"type": "partial", "nodes_found": 5, "content": "Found 5 upstream tables..."}
{"type": "complete", "response": {...}}
```

---

## 8. Implementation Phases

### Phase 19.1: Foundation (15 hours)

**Deliverables:**
- Chat panel component (embedded in graph browser)
- Question parser (intent detection + entity extraction)
- Basic graph traversal for schema discovery
- Simple response formatting (bullets + citations)
- Integration with existing Graph API

**Files to create:**
```
nl2sql_service/model/
├── __init__.py
├── service.py          # Main orchestration
├── parser.py           # Question parsing + intent detection
├── traverser.py        # Graph query execution
└── formatter.py        # Response formatting

browser/
├── chat-model-panel.js # Embedded chat panel component
```

**Tests:** 25+ unit tests

### Phase 19.2: Lineage & Visualization (15 hours)

**Deliverables:**
- Full lineage traversal (upstream/downstream)
- Transformation logic extraction
- Cycle detection with warnings
- AUTO graph visualization (vis.js)
- Confidence scoring on relationships

**Tests:** 20+ tests (lineage paths, cycles, rendering)

### Phase 19.3: Advanced Queries (10 hours)

**Deliverables:**
- Comparison support ("difference between X and Y")
- Path finding with categorization
- Negation queries ("tables without X")
- Graph statistics queries
- Pagination for large results (20 items)

**Tests:** 20+ tests

### Phase 19.4: Memory & Learning (15 hours)

**Deliverables:**
- Conversation memory (full context)
- User preference persistence
- Feedback correction system
- Popular questions tracking
- Multi-device sync (Neo4j-based)
- Phase 17 unified history

**Tests:** 20+ tests

### Phase 19.5: Polish & Integration (10 hours)

**Deliverables:**
- Phase 17 handoff (explicit prompt)
- Onboarding flow ("New here? Try...")
- Response streaming for slow queries
- Error handling improvements
- Performance optimization

**Tests:** 10+ integration tests

---

## 9. Success Metrics

| Metric | Target |
|--------|--------|
| Question understanding accuracy | >90% |
| Graph traversal latency (p95) | <3 seconds |
| Visualization render time | <500ms |
| User satisfaction | >80% |
| Popular questions clicked | >20% |
| Phase 17 handoff conversion | >30% |
| Feedback submissions per week | 5+ |

---

## 10. Dependencies

### Required (Phase 17):
- Conversation memory architecture (reuse)
- WebSocket streaming infrastructure (reuse)
- Neo4j conversation storage (reuse)
- LLM integration (Gemini) (reuse)

### Required (Existing):
- Knowledge Graph with extracted metadata
- Graph API endpoints
- vis.js visualization library
- Graph browser UI

### New:
- Question parser for metadata intents
- Graph traversal strategies
- Response formatter with citations

---

## 11. Risks & Mitigations

| Risk | Impact | Mitigation |
|------|--------|------------|
| Complex lineage graphs too slow | High | Stream partial results, default max depth 10 hops |
| LLM misunderstands intent | Medium | Best guess + alternatives pattern |
| Graph data gaps | Medium | Admit gaps explicitly + freshness scores |
| Too many results | Low | Pagination (20 items per page) |
| Cycles in lineage | Low | Detect and warn explicitly |
| Large graph visualizations unreadable | Medium | Auto-simplify >30 nodes, offer "open full view" |
| Conflicting feedback corrections | Low | Most recent wins, show correction history |
| Empty graph state | Low | Onboarding message: "No metadata extracted yet" |
| LLM rate limiting | Medium | 10 questions/min, 100/hour per user |
| Phase 17 schema drift | Low | Version conversation schema, migration path |

---

## 12. Operational Limits & Constraints

| Limit | Value | Rationale |
|-------|-------|-----------|
| **Max visualization nodes** | 30 | Beyond this, graph becomes unreadable |
| **Max lineage depth** | 10 hops | Performance vs completeness tradeoff |
| **Pagination size** | 20 items | Readable in chat panel |
| **Rate limit (per minute)** | 10 questions | Prevent LLM cost runaway |
| **Rate limit (per hour)** | 100 questions | Daily budget protection |
| **Popular question threshold** | 3 unique users | Prevents single-user skew |
| **Feedback confidence threshold** | 0.9 | Requires 3 confirmations to auto-apply |
| **Streaming interval** | 500ms | Balance responsiveness vs overhead |
| **Conversation retention** | Forever | Per Phase 17 decision (full history) |

---

## 13. Resolved Questions

| Question | Resolution | Rationale |
|----------|------------|-----------|
| **Retention** | Forever | Matches Phase 17, conversation IS the record |
| **Feedback approval** | No admin required | User corrections apply immediately, but with confidence scoring (3 confirmations to become "trusted") |
| **Popular questions threshold** | 3 unique users | Prevents single user from skewing; shows genuine interest |
| **Graph size limits** | 30 nodes inline, full view for larger | Keeps chat panel readable |
| **Feedback conflicts** | Most recent wins | Show correction history for transparency |
| **Empty graph handling** | Onboarding message | "No metadata extracted yet. Run extraction first." |

---

## 14. Remaining Open Questions

1. **Visualization clustering**: For 30+ nodes, should we auto-cluster by domain or just truncate?
2. **Correction attribution**: Show who made corrections or keep anonymous?
3. **Cross-org learning**: If deployed multi-tenant, should learnings be isolated?

---

**Document Status**: Requirements Complete - Ready for Implementation
**Author**: Claude
**Created**: 2026-01-15
**Estimated Effort**: 50-70 hours across 5 phases
