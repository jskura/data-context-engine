# Data Context Engine: Engineering Proposal

## A Knowledge Graph Platform for Intelligent Data Context Generation

**Document Type:** Engineering Leadership Proposal
**Version:** 1.0
**Date:** February 2026
**Status:** Proposal for Approval

---

## Executive Summary

We propose building a **Data Context Engine** — an intelligent platform that fundamentally transforms how organizations interact with their data infrastructure. Unlike traditional metadata catalogs that merely store information *about* data, this system dynamically generates context *for* data queries, enabling natural language to data (NL2Data) capabilities with deep personalization.

**The Core Problem:** Organizations have massive data infrastructures, but finding the right tables, understanding relationships, and generating accurate queries remains manual and error-prone. Data teams duplicate work unknowingly, analysts struggle to find the right sources, and NL2SQL systems fail without rich context about business semantics.

**Our Solution:** A knowledge graph-based platform that:
1. Extracts knowledge from all data infrastructure components (schemas, models, documentation, query logs)
2. Builds a dense graph of relationships between data assets
3. Dynamically assembles personalized context for any data question
4. Powers intelligent recommendations and NL2SQL generation

**Expected Impact:**
- 50-70% reduction in time finding and understanding data
- Prevention of duplicate model development (estimated 60% of new models already exist)
- 50% improvement in NL2SQL generation accuracy through rich context
- Network effects where every interaction makes the system smarter

---

## Strategic Rationale

### Why This, Why Now?

**1. The LLM Opportunity**
Large language models have made NL2SQL possible, but they fail without proper context. Current systems provide raw schema information — our platform provides *semantic context* optimized for LLM understanding, including business meanings, usage patterns, and relationship narratives.

**2. The Data Sprawl Problem**
Organizations now have thousands of tables, hundreds of dbt models, and dozens of semantic layers. Without intelligent navigation, this abundance becomes a liability — data exists but is undiscoverable.

**3. The Personalization Gap**
The same question "What are our top products?" means different things to Sales (revenue in their region), Marketing (engagement across channels), and Finance (gross margin). Current tools can't adapt to who is asking.

**4. The Integration with Google Conversational Analytics**
Google's Conversational Analytics API requires rich context packages. We can become the intelligent layer that prepares this context, positioning us at the center of conversational BI architectures.

---

## The Core Capability: Dynamic Context Generation

### What Makes This Different

Traditional metadata tools are **static catalogs** — they store information and let users search. Our platform is a **context generation engine** — it assembles relevant context dynamically for each query.

```
Traditional: User asks question → User searches catalog → User interprets results → User writes query

Our Approach: User asks question → System understands context → System assembles virtual model → System generates query
```

### The Dynamic Assembly Process

When a user asks "What are our top performing products?":

1. **Question Understanding** — Parse intent, extract entities, identify query pattern (aggregation, comparison, trend)

2. **User Context Injection** — Apply role-based defaults (Sales sees revenue, Marketing sees engagement), historical patterns (always excludes test data), learned preferences (prefers 30-day windows)

3. **Graph Traversal** — Find relevant tables through semantic relationships, usage patterns, and lineage connections

4. **Virtual Model Assembly** — Create on-the-fly semantic model with correct joins, metrics, and filters

5. **Query Generation** — Produce optimized SQL with confidence scores and alternatives

This happens in under 200ms, with confidence scoring at each step.

---

## The Knowledge Graph: Our Core Asset

### Why a Graph?

**Dense Relationships Enable Intelligence**
Traditional metadata systems have 2-3 relationships per table (schema containment, basic lineage). Our graph targets 15+ relationships per asset, enabling:

- Multiple paths to answer the same question
- Confidence-scored recommendations
- Discovery of non-obvious connections
- Usage-pattern-based optimization

**The "Web" Mental Model**
Imagine data assets as a web where every node can reach every other through multiple paths. Path selection is intelligent — based on usage patterns, data quality, and user preferences. The web gets denser over time through discovered relationships.

### Relationship Taxonomy

We define 20+ relationship types across six categories:

**Direct Lineage (6 types):** EXACT_COPY, TRANSFORMED, AGGREGATED, FILTERED, JOINED, UNIONED
— Tracks how data flows with transformation awareness

**Indirect Lineage (3 types):** DERIVED_THROUGH, INFLUENCED_BY, PARTIALLY_DERIVED
— Captures soft dependencies and multi-hop connections

**Semantic (3 types):** IMPLEMENTS, MATERIALIZES, VERSIONED_FROM
— Links physical assets to business concepts

**Usage-Based (4 types):** QUERIED_TOGETHER, FOLLOWS_PATTERN, SUBSTITUTABLE_FOR, PREFERRED_OVER
— Learned from actual query behavior

**Business (5 types):** IMPLEMENTS_CONCEPT, CONTRADICTS, DEPENDS_ON_CONTEXT, TEMPORAL_EVOLUTION, STATISTICAL_CORRELATION
— Captures business rules and discovered patterns

**Cross-Domain (3 types):** ENRICHES, VALIDATES, EXPLAINS_VARIANCE
— Connects data across organizational silos

### Graph Density Creates Value

Each relationship type enables new capabilities:

| Relationship | Capability Enabled |
|--------------|-------------------|
| QUERIED_TOGETHER | Suggest related tables when one is selected |
| PREFERRED_OVER | Recommend better alternatives automatically |
| SUBSTITUTABLE_FOR | Offer fallback options when primary is unavailable |
| EXPLAINS_VARIANCE | Provide insight into metric changes |
| STATISTICAL_CORRELATION | Discover non-obvious data connections |

---

## Deep Personalization Architecture

### The "Especially in Context" Principle

Every response is fundamentally reinterpreted based on who is asking. This isn't filtering — it's conceptual transformation.

**Same Question, Different Answers:**

| User | "Top Products" Returns |
|------|----------------------|
| Sales Manager (Northeast) | Products by revenue, filtered to Northeast region |
| Marketing Analyst (Global) | Products by engagement across all channels |
| Finance Director | Products by gross margin, company-wide |
| Supply Chain Lead | Products by inventory turnover rate |

### Four Layers of Personalization

**1. Identity Context**
- Role (Sales, Marketing, Finance, Engineering)
- Team/Department
- Geographic scope
- Access permissions and data visibility

**2. Historical Context**
- Previous queries and their patterns
- Frequently accessed tables and columns
- Typical filters applied (always excludes test data)
- Preferred aggregation levels (daily vs monthly)

**3. Behavioral Context**
- Query complexity preference (simple vs detailed)
- Performance vs accuracy tradeoffs
- Exploration vs reporting patterns
- Time-of-day patterns (month-end reporting)

**4. Learned Context**
- Implicit filters (always uses active customers)
- Default time ranges (prefers last 30 days)
- Preferred join paths (through specific dimensions)
- Typical drill-down sequences

### Privacy-Aware Implementation

Personalization is opt-in with full transparency:
- Users see what's being tracked
- Team-level aggregation by default (not individual tracking)
- Users can reset or delete their history
- GDPR/CCPA compliant from day one

---

## Accurate Context: The Technical Foundation

### Why Context Accuracy Matters

NL2SQL systems fail not because of SQL generation — they fail because of incorrect context selection. Our platform solves this through:

**1. Multi-Source Entity Resolution**
Same table appears in BigQuery schema, dbt model, and Looker view. We resolve these to a single entity with merged properties:

```
BigQuery: dataset.customers (row_count: 1M, last_updated: 2 hours ago)
dbt: stg_customers (description: "Staging layer for customer data")
Looker: customer_view (business_name: "Customer Master")

→ Unified Entity: customers
   - Technical: row_count=1M, freshness=2hr
   - Semantic: "Staging layer for customer data"
   - Business: "Customer Master"
```

**2. Transformation-Aware Tag Inheritance**
Tags don't just propagate — they transform intelligently:

| Transformation | Tag Change |
|----------------|------------|
| HASH(email) | PII → PII_ANONYMIZED (still sensitive, not identifiable) |
| COUNT(DISTINCT user_id) | PII → [removed] (individual identity lost) |
| SUM(revenue) by region | SENSITIVE → STATISTICAL (aggregate is less sensitive) |
| LEFT JOIN with any PII table | Any → PII (most restrictive wins) |

**3. Confidence-Scored Relationships**
Every connection has a confidence score enabling explainability:

```
table:customer_metrics DERIVES_FROM table:raw_events
  Confidence: 0.92
  Evidence:
    - SQL parsing: SELECT from raw_events (1.0)
    - dbt lineage: declared dependency (1.0)
    - Query patterns: 85% co-occurrence (0.85)
```

**4. Context Pruning with Relevance Scoring**
Not all context is equally relevant. We score and prune:

- Primary entities (directly mentioned): 1.0
- One-hop related tables: 0.7-0.9
- Two-hop tables: 0.4-0.7
- Three-hop (max): 0.2-0.4

Context is bounded (max 50 nodes) and optimized for LLM token limits.

---

## Primary Use Cases

### UC1: Duplicate Model Prevention (Highest Priority)

**The Problem:** Data teams unknowingly build models that already exist. A customer churn model might exist in three variations across different teams.

**Our Solution:**
1. Search by natural language intent: "I need to build customer churn with monthly cohorts"
2. Find existing models by semantic similarity (not just name matching)
3. Score by schema overlap, transformation similarity, and downstream usage
4. Recommend: extend existing model or collaborate with owning team

**Expected Impact:**
- Prevent 60% of duplicate model creation
- Save 40% of development time per model
- Improve consistency across teams

### UC2: Intelligent Source Table Discovery

**The Problem:** Which of 50 tables with "customer" in the name should I use? What are the tradeoffs?

**Our Solution:**
1. Understand user intent and requirements
2. Evaluate candidates by freshness, completeness, query performance, documentation quality
3. Provide scored recommendations with tradeoffs explicitly stated
4. Suggest optimal join paths to dimension tables

**Expected Impact:**
- 80% of recommended tables used in final implementation
- 50% reduction in time to identify sources
- Improved pipeline reliability through better source selection

### UC3: Personalized Query Context for NL2SQL

**The Problem:** NL2SQL systems lack business context. They know schema but not semantics.

**Our Solution:**
1. Intercept natural language question
2. Assemble context package tailored to user's role and history
3. Include: relevant tables, semantic descriptions, example queries, business rules
4. Provide to NL2SQL system (internal or Google Conversational Analytics)

**Expected Impact:**
- 50% improvement in NL2SQL accuracy
- 80% reduction in follow-up clarifications
- Enable true self-service analytics

### UC4: Automated Classification with Lineage Inheritance

**The Problem:** Manual tagging of thousands of tables doesn't scale. New tables get no classification.

**Our Solution:**
1. Rule-based classification (pattern matching for PII, financial data)
2. Lineage-based inheritance (child tables inherit parent classifications)
3. Similarity-based suggestions (new table similar to classified table)
4. Human validation for critical classifications (PII, compliance)

**Expected Impact:**
- 95% auto-classification accuracy for PII
- 80% reduction in manual classification time
- Complete audit trail for compliance

---

## Technical Architecture

### Three-Layer Design

```
┌─────────────────────────────────────────────────────────────────────┐
│                    LAYER 1: KNOWLEDGE EXTRACTION                     │
│                                                                       │
│   ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────┐      │
│   │BigQuery │ │   dbt   │ │Dataform │ │Dataplex │ │ Query   │  ... │
│   │Extractor│ │Extractor│ │Extractor│ │Extractor│ │  Logs   │      │
│   └────┬────┘ └────┬────┘ └────┬────┘ └────┬────┘ └────┬────┘      │
│        │           │           │           │           │             │
│        └───────────┴─────┬─────┴───────────┴───────────┘             │
│                          │                                            │
│                    ┌─────┴─────┐                                      │
│                    │  Plugin   │                                      │
│                    │  Manager  │                                      │
│                    └─────┬─────┘                                      │
└──────────────────────────┼────────────────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────────────┐
│                    LAYER 2: KNOWLEDGE PROCESSING                     │
│                                                                       │
│   ┌─────────────────┐  ┌─────────────────┐  ┌─────────────────┐    │
│   │     Entity      │  │  Relationship   │  │   Knowledge     │    │
│   │   Resolution    │  │   Discovery     │  │   Enrichment    │    │
│   │     Engine      │  │     Engine      │  │     Engine      │    │
│   └────────┬────────┘  └────────┬────────┘  └────────┬────────┘    │
│            │                    │                    │              │
│            └────────────────────┼────────────────────┘              │
│                                 │                                    │
│                    ┌────────────┴────────────┐                      │
│                    │    Graph Database       │                      │
│                    │   (Neo4j/ArangoDB)      │                      │
│                    └────────────┬────────────┘                      │
└─────────────────────────────────┼───────────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────────┐
│                    LAYER 3: INTELLIGENCE & APIs                      │
│                                                                       │
│   ┌─────────────────┐  ┌─────────────────┐  ┌─────────────────┐    │
│   │    Semantic     │  │    Context      │  │     Query       │    │
│   │     Router      │  │    Builder      │  │   Generator     │    │
│   └─────────────────┘  └─────────────────┘  └─────────────────┘    │
│                                                                       │
│   ┌─────────────────┐  ┌─────────────────┐  ┌─────────────────┐    │
│   │    REST API     │  │  GraphQL API    │  │   Python SDK    │    │
│   └─────────────────┘  └─────────────────┘  └─────────────────┘    │
│                                                                       │
└─────────────────────────────────────────────────────────────────────┘
```

### Plugin-Based Extensibility

Every knowledge source is a plugin implementing a standard interface:

```python
class KnowledgeExtractorPlugin(ABC):
    def validate_connection(self) -> bool
    def extract_entities(self) -> Iterator[ExtractedEntity]
    def extract_relationships(self) -> Iterator[ExtractedRelationship]
    def get_extraction_metadata(self) -> Dict[str, Any]
```

**Benefits:**
- Add new sources without modifying core code
- Parallel development of different extractors
- Independent testing and deployment
- Graceful failure handling

### Graph Storage Abstraction

Abstract interface supports multiple backends:

| Technology | Best For | Tradeoffs |
|------------|----------|-----------|
| Neo4j | Complex traversals, mature tooling | Licensing costs at scale |
| ArangoDB | Multi-model flexibility | Less mature graph features |
| PostgreSQL | Simpler operations, SQL familiarity | Performance at extreme scale |

Decision point: Start with Neo4j for development, evaluate at scale.

---

## Implementation Roadmap

### Phase 1: Foundation (Months 1-6)
**Objective:** Prove value with single use case

- Core plugin architecture and manager
- BigQuery and dbt extractors
- Basic entity resolution (same-name matching)
- Simple graph with 5 relationship types
- Search interface for model discovery
- **Target:** Prevent 3 duplicate models in first 3 months

### Phase 2: Intelligence (Months 7-12)
**Objective:** Add usage-based learning

- Query log analysis and pattern extraction
- Usage-based relationships (QUERIED_TOGETHER)
- Basic recommendations
- Lineage visualization
- Personalization by role (not individual)
- **Target:** 50% of searches return recommended result as #1

### Phase 3: Context Generation (Months 13-18)
**Objective:** Enable NL2SQL support

- Context assembly with relevance scoring
- LLM-optimized documentation generation
- API integration with NL2SQL systems
- Google Conversational Analytics integration
- Confidence scoring throughout
- **Target:** 50% improvement in NL2SQL accuracy for integrated systems

### Phase 4: Scale & Automation (Months 19-24)
**Objective:** Enterprise-grade platform

- Deep personalization (individual learning)
- Automated classification with validation
- Dense graph (15+ edges per node)
- Cross-domain relationship discovery
- Self-service analytics support
- **Target:** 10,000+ active users, 1M+ graph nodes

---

## Risk Assessment & Mitigation

### Technical Risks

| Risk | Probability | Impact | Mitigation |
|------|-------------|--------|------------|
| Graph scalability at density | High | High | Start sparse (5 edges), optimize incrementally |
| Parser complexity for SQL dialects | High | High | Use existing parsers (sqlglot), graceful degradation |
| NL2SQL accuracy expectations | Medium | Critical | Human approval for critical queries, show confidence |
| Context assembly performance | Medium | High | Bound traversal depth, aggressive caching |

### Organizational Risks

| Risk | Probability | Impact | Mitigation |
|------|-------------|--------|------------|
| Cold start (no value until data mass) | High | High | Import existing metadata day 1, quick wins first |
| Low adoption | Medium | High | Focus on data teams first, clear value prop |
| Trust in recommendations | Medium | High | Explainable recommendations, confidence scores |

### What We're Explicitly NOT Building (Phase 1)

- Full NL2SQL generation (only context provision)
- Real-time streaming updates (batch acceptable)
- Complex ML-based classification (rules first)
- End-user facing interfaces (data professionals only)
- Perfect parsing (80% success is acceptable)

---

## Success Criteria

### Year 1 Technical Metrics

| Metric | Target | Rationale |
|--------|--------|-----------|
| Graph nodes | 100,000 | Coverage of core data assets |
| Edges per node | 5-7 | Meaningful density without complexity |
| Query response time | <500ms | Acceptable for interactive use |
| Parsing success rate | 80% | Good enough with manual override |
| Entity resolution accuracy | 90% | High quality merged entities |

### Year 1 Business Metrics

| Metric | Target | Rationale |
|--------|--------|-----------|
| Duplicate models prevented | 20 | Clear ROI demonstration |
| Time saved per search | 50% | Measurable efficiency gain |
| Active users | 50 | Adoption by data team |
| User satisfaction | 80% recommend | Qualitative validation |

### Longer-Term Vision (Year 3+)

| Metric | Target |
|--------|--------|
| Graph nodes | 1,000,000+ |
| Edges per node | 15+ |
| NL2SQL accuracy improvement | 50%+ |
| Self-service analytics enabled | 70% of analysts |
| Automated classification | 95% accuracy |

---

## Resource Requirements

### Team Structure

**Core Platform Team (5-7 engineers):**
- 2 Backend engineers (graph database, API)
- 2 Data engineers (extractors, parsers)
- 1 ML engineer (entity resolution, relationship discovery)
- 1 Frontend engineer (exploration UI)
- 0.5 DevOps (infrastructure, deployment)

**Domain Stewards (fractional across organization):**
- 1 per major data domain
- Own metadata quality and business rules

**Executive Sponsor:**
- VP/Director level champion
- Resolves organizational blockers

### Infrastructure

| Component | Initial | Scale |
|-----------|---------|-------|
| Graph database | Single node | Cluster |
| API servers | 2 instances | Auto-scaling |
| Processing workers | 4 cores | Dynamic scaling |
| Storage | 500GB | Multi-TB |

### Budget Estimate (Year 1)

| Category | Estimate |
|----------|----------|
| Personnel (7 FTE) | $1.4M |
| Infrastructure | $150K |
| Tooling & Services | $50K |
| **Total** | **$1.6M** |

---

## Why We Will Succeed

### Unique Differentiators

1. **Dynamic Context** — Not a static catalog, a context generator
2. **Usage-Driven** — Learns and improves from actual usage
3. **Deeply Personalized** — Different answers for different users
4. **Cross-Domain** — Breaks down data silos
5. **LLM-Optimized** — Built for machine understanding
6. **Confidence-Scored** — Every recommendation is explainable

### Network Effects

The platform becomes exponentially more valuable over time:

- Each new table enriches existing relationships
- Each query teaches the system patterns
- Each user adds personalization insights
- Each classification improves all related assets

**Day 1:** Basic metadata and lineage
**Month 6:** Common patterns emerged
**Year 1:** Personalized recommendations
**Year 2:** Predictive query suggestions

### The Honest Assessment

This is a **3-5 year journey**, not a quick win. We're realistic:

- Parser complexity will consume 50%+ of engineering effort
- Perfect accuracy is impossible — 80% automation is success
- Adoption will be gradual — start with power users
- The first 6 months will show modest results

But the compound value is transformative: a platform that makes every data interaction faster, more accurate, and more intelligent.

---

## Recommendation

**We recommend proceeding with Phase 1 immediately.**

The investment is modest ($1.6M Year 1), the risk is manageable (clear scope, known challenges), and the potential impact is significant (transformed data discovery, enabled NL2SQL, prevented duplicate work).

The alternative — continuing with fragmented metadata tools and manual discovery — means accepting ongoing inefficiency and missing the LLM-powered analytics opportunity.

**Next Steps:**
1. Approve proposal and budget
2. Hire core team (2 months)
3. Begin Phase 1 implementation (Month 3)
4. First value demonstration (Month 6)
5. Go/No-Go decision for Phase 2 (Month 9)

---

## Appendix A: Detailed Use Case Workflows

### UC1.1: Duplicate Model Prevention — Detailed Flow

```yaml
Step 1: Query Initiation
  Input: "I need to build a customer churn model with monthly cohorts"
  System Actions:
    - Extract concepts: [customer, churn, monthly, cohorts]
    - Identify intent: new_model_search

Step 2: Similarity Search
  Graph Traversal:
    - Find all nodes with tags: customer, churn
    - Expand to RELATED_TO edges (depth: 2)
    - Check IMPLEMENTS relationships
    - Analyze transformation logic

Step 3: Ranking Similar Models
  Scoring Factors:
    - Conceptual similarity: 40%
    - Schema overlap: 30%
    - Transformation similarity: 20%
    - Recency and usage: 10%

Step 4: Present Results
  Output:
    Similar model: customer_retention_monthly (85% match)
    Location: analytics/dbt/models/marketing/
    Owner: @data-team
    Key differences: Uses weekly vs monthly grain
    Recommendation: Extend existing model with monthly option
```

### UC3.1: Personalized Query Context — Detailed Flow

```yaml
Question: "What were our top performing products last month?"

For Sales Manager (Northeast Region):
  Context Package:
    Primary Table: sales_fact
    Automatic Filters:
      - region = 'Northeast' (from user profile)
      - date_range = last_month
    Metrics:
      - revenue (role default)
      - units_sold
    Dimensions:
      - product_name, product_category
    Business Rules:
      - Exclude test products
      - Exclude returns

For Finance Director:
  Context Package:
    Primary Table: financial_summary
    Automatic Filters:
      - date_range = last_month
      - all_regions = true
    Metrics:
      - gross_margin (role default)
      - net_revenue
    Dimensions:
      - product_line, cost_center
    Business Rules:
      - Apply revenue recognition rules
      - Include provisions
```

---

## Appendix B: Graph Schema Specification

### Entity Types

| Type | Description | Key Properties |
|------|-------------|----------------|
| Database | Database instance | name, type, connection |
| Schema | Database schema | name, owner |
| Table | Physical table | name, row_count, size |
| View | Database view | name, definition |
| Column | Table column | name, type, nullable |
| dbt_model | dbt model | name, materialization, sql |
| Metric | Business metric | name, formula, owner |
| Term | Business term | name, definition |

### Relationship Types (20+)

**Lineage Category:**
- EXACT_COPY, TRANSFORMED, AGGREGATED, FILTERED, JOINED, UNIONED

**Structural Category:**
- CONTAINS, HAS_COLUMN, REFERENCES

**Semantic Category:**
- IMPLEMENTS, MATERIALIZES, DOCUMENTS

**Usage Category:**
- QUERIED_TOGETHER, PREFERRED_OVER, SUBSTITUTABLE_FOR

**Business Category:**
- IMPLEMENTS_CONCEPT, CONTRADICTS, DEPENDS_ON_CONTEXT

---

## Appendix C: API Specification Summary

### REST Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| /entities/{id} | GET | Get entity by ID |
| /entities/search | POST | Search entities |
| /entities/{id}/relationships | GET | Get relationships |
| /traverse | POST | Graph traversal |
| /paths | POST | Find paths |
| /context | POST | Generate context package |

### Context Generation API (Core Capability)

```http
POST /context/generate

Request:
{
  "question": "What are our top products?",
  "user_id": "user_123",
  "target_system": "google_conversational_analytics"
}

Response:
{
  "context_package": {
    "schema": [...],
    "semantic_layer": {...},
    "sample_queries": [...],
    "business_rules": [...],
    "personalization": {...}
  },
  "confidence": 0.87,
  "alternatives": [...]
}
```

---

*Document prepared for Engineering Leadership review*
*Contact: Data Platform Team*
