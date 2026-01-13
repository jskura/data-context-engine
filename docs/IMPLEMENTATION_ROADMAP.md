# Demo Implementation Roadmap

This document outlines the phased implementation plan for the Knowledge Graph demo use cases.

---

## Overview

```
+===========================================================================+
|                    IMPLEMENTATION PHASES                                   |
+===========================================================================+

Phase 1          Phase 2          Phase 3          Phase 4          Phase 5
Demo Data   -->  Core APIs   -->  NL2SQL      -->  Landing     -->  Polish
Infrastructure   & Backend       Context          Pages            & Deploy

[Week 1-2]       [Week 3-4]       [Week 5]         [Week 6-7]       [Week 8]
```

---

## Phase 1: Demo Data Infrastructure

**Goal**: Create real data in source systems that extractors can harvest

### 1.1 BigQuery Demo Dataset

**Tasks**:
- [ ] Create GCP project for demo (or use existing)
- [ ] Create BigQuery dataset: `demo_raw`
- [ ] Create tables with synthetic data:
  - [ ] `customers` (10K rows)
  - [ ] `orders` (100K rows)
  - [ ] `order_items` (300K rows)
  - [ ] `products` (500 rows)
  - [ ] `payments` (120K rows)
  - [ ] `subscriptions` (8K rows)
- [ ] Add column descriptions and labels
- [ ] Enable query logging for co-occurrence patterns

**Data Generation Approach**:
```python
# Use Faker library for realistic data
from faker import Faker
import random

fake = Faker()

# Generate customers
customers = [
    {
        'customer_id': f'cust_{i:06d}',
        'email': fake.email(),
        'name': fake.name(),
        'region': random.choice(['NA', 'EMEA', 'APAC', 'LATAM']),
        'segment': random.choice(['Enterprise', 'SMB', 'Startup']),
        'created_at': fake.date_time_between('-3y', 'now'),
        'arr_amount': random.randint(1000, 500000)
    }
    for i in range(10000)
]
```

### 1.2 dbt Demo Project

**Tasks**:
- [ ] Create dbt project: `demo_analytics`
- [ ] Configure BigQuery connection
- [ ] Build staging models:
  - [ ] `stg_customers`
  - [ ] `stg_orders`
  - [ ] `stg_order_items`
  - [ ] `stg_products`
  - [ ] `stg_payments`
  - [ ] `stg_subscriptions`
- [ ] Build intermediate models:
  - [ ] `int_customer_orders`
  - [ ] `int_daily_revenue`
  - [ ] `int_customer_lifetime`
- [ ] Build dimension models:
  - [ ] `dim_customers`
  - [ ] `dim_products`
  - [ ] `dim_dates`
- [ ] Build fact models:
  - [ ] `fct_orders`
  - [ ] `fct_revenue`
  - [ ] `fct_customer_churn`
  - [ ] `fct_customer_ltv`
- [ ] Add dbt metrics:
  - [ ] `monthly_revenue`
  - [ ] `customer_ltv`
  - [ ] `churn_rate`
  - [ ] `mrr`
- [ ] Add comprehensive documentation
- [ ] Add data tests

**Project Structure**:
```
demo_analytics/
├── dbt_project.yml
├── profiles.yml
├── models/
│   ├── staging/
│   │   ├── _stg_sources.yml
│   │   ├── stg_customers.sql
│   │   └── ...
│   ├── intermediate/
│   │   ├── int_customer_orders.sql
│   │   └── ...
│   ├── marts/
│   │   ├── core/
│   │   │   ├── dim_customers.sql
│   │   │   └── fct_orders.sql
│   │   └── finance/
│   │       ├── fct_revenue.sql
│   │       └── fct_customer_ltv.sql
│   └── metrics/
│       └── _metrics.yml
├── tests/
└── macros/
```

### 1.3 Dataplex Glossary

**Tasks**:
- [ ] Create Dataplex glossary in GCP
- [ ] Define business term categories:
  - [ ] Finance (Revenue, MRR, ARR, LTV)
  - [ ] Customer (Churn, NPS, Active Users)
  - [ ] Product (Conversion, Usage)
- [ ] Link terms to BigQuery tables/columns
- [ ] Add synonyms and related terms
- [ ] Add formulas/calculation definitions

### 1.4 Semantic Layer Definitions

**Tasks**:
- [ ] Create YAML-based semantic definitions
- [ ] Define dimensions and measures
- [ ] Link to dbt models
- [ ] Store in `semantic_layer/` directory

**Example Structure**:
```yaml
# semantic_layer/explores/customer_analytics.yml
explore:
  name: customer_analytics
  description: Customer behavior and lifetime value analysis
  base_table: dim_customers

  dimensions:
    - name: customer_segment
      sql: ${TABLE}.segment
      description: Customer tier (Enterprise, SMB, Startup)

    - name: region
      sql: ${TABLE}.region
      description: Geographic region

  measures:
    - name: total_customers
      sql: COUNT(DISTINCT ${TABLE}.customer_id)

    - name: total_ltv
      sql: SUM(${TABLE}.lifetime_value)

  joins:
    - table: fct_orders
      relationship: one_to_many
      on: ${TABLE}.customer_id = fct_orders.customer_id
```

### 1.5 Run Extractors

**Tasks**:
- [ ] Configure plugins.yaml for demo sources
- [ ] Run BigQuery extractor
- [ ] Run dbt extractor
- [ ] Run Dataplex extractors
- [ ] Verify entities in Neo4j
- [ ] Verify relationships and cross-references

---

## Phase 2: Core APIs & Backend

**Goal**: Build the API endpoints for similarity, paths, and layers

### 2.1 Entity Similarity Service

**Files to Create**:
```
knowledge_extraction/
├── similarity/
│   ├── __init__.py
│   ├── engine.py           # Main similarity engine
│   ├── algorithms.py       # Similarity algorithms
│   ├── cache.py            # Caching layer
│   └── models.py           # Data models
└── api/
    └── routers/
        └── similarity.py   # API endpoints
```

**API Endpoints**:
- `GET /api/v1/entities/{id}/similar?limit=10&min_score=0.5`
- `POST /api/v1/similarity/compare` (body: {entity_a, entity_b})
- `GET /api/v1/similarity/duplicates?threshold=0.9`

### 2.2 Path Finder Service

**Files to Create**:
```
knowledge_extraction/
├── pathfinder/
│   ├── __init__.py
│   ├── engine.py           # Path finding engine
│   ├── algorithms.py       # Graph algorithms
│   ├── scoring.py          # Path scoring
│   └── models.py           # Data models
└── api/
    └── routers/
        └── paths.py        # API endpoints
```

**API Endpoints**:
- `GET /api/v1/paths?from={id}&to={id}&max_hops=5`
- `GET /api/v1/paths/{id}/reachable?hops=3`
- `POST /api/v1/paths/recommend` (body: {tables: [...], goal: "..."})

### 2.3 Layer Classification Service

**Files to Create**:
```
knowledge_extraction/
├── layers/
│   ├── __init__.py
│   ├── classifier.py       # Entity layer classification
│   ├── metrics.py          # Layer health metrics
│   └── models.py           # Data models
└── api/
    └── routers/
        └── layers.py       # API endpoints
```

**API Endpoints**:
- `GET /api/v1/layers/overview`
- `GET /api/v1/layers/{layer}/entities?limit=50`
- `GET /api/v1/layers/connections`
- `GET /api/v1/layers/health`

### 2.4 Update Existing API

**Modifications**:
- Add similarity scores to entity responses
- Add layer classification to entity responses
- Add path information to lineage responses

---

## Phase 3: NL2SQL Context API

**Goal**: Build the context generation engine for LLM integration

### 3.1 Context Generator Service

**Files to Create**:
```
knowledge_extraction/
├── context/
│   ├── __init__.py
│   ├── generator.py        # Main context generator
│   ├── traversal.py        # Graph traversal logic
│   ├── extraction.py       # Concept extraction
│   ├── packaging.py        # Context package builder
│   └── models.py           # Data models
└── api/
    └── routers/
        └── context.py      # API endpoints
```

**API Endpoints**:
- `POST /api/v1/context/generate` (body: {question: "..."})
- `GET /api/v1/context/terms/{term}`
- `POST /api/v1/context/sql/validate` (body: {sql: "...", tables: [...]})
- `GET /api/v1/context/examples?topic={topic}`

### 3.2 Context Package Schema

```python
@dataclass
class ContextPackage:
    question: str
    confidence: float

    business_concepts: List[BusinessConcept]
    semantic_mappings: List[SemanticMapping]
    recommended_tables: List[TableRecommendation]
    join_paths: List[JoinPath]
    example_queries: List[ExampleQuery]

    # For LLM consumption
    prompt_context: str

    # Metadata
    traversal_depth: int
    entities_considered: int
    processing_time_ms: float
```

### 3.3 Integration Formats

- Google Conversational Analytics format
- OpenAI function calling format
- Anthropic tool use format
- Generic JSON format

---

## Phase 4: Interactive Landing Pages

**Goal**: Create visually stunning demo pages

### 4.1 Enhanced Main Landing Page

**Updates to `browser/index.html`**:
- [ ] Add layer visualization section
- [ ] Add NL2SQL demo teaser
- [ ] Improve graph animations
- [ ] Add feature cards with hover effects
- [ ] Add testimonial/use case cards

### 4.2 NL2SQL Demo Page

**Create `browser/demo-nl2sql.html`**:
- [ ] Question input with suggestions
- [ ] Animated graph traversal visualization
- [ ] Step-by-step concept extraction display
- [ ] Generated SQL with syntax highlighting
- [ ] Context package viewer
- [ ] Try with different questions

### 4.3 Similarity Demo Page

**Create `browser/demo-similarity.html`**:
- [ ] Entity selector
- [ ] Similar entities grid with scores
- [ ] Column comparison matrix
- [ ] Relationship visualization
- [ ] Recommendation panel

### 4.4 Lineage & Impact Demo Page

**Create `browser/demo-lineage.html`**:
- [ ] Entity/column selector
- [ ] Animated downstream ripple effect
- [ ] Impact summary panel
- [ ] Affected dashboards/queries list
- [ ] Risk assessment

### 4.5 Four-Layer Navigator

**Create `browser/demo-layers.html`**:
- [ ] Vertical layer visualization
- [ ] Click-through navigation
- [ ] Cross-layer connection animation
- [ ] Health metrics per layer
- [ ] Entity counts and coverage

### 4.6 Design System

**Create `browser/styles/design-system.css`**:
- [ ] Consistent color palette
- [ ] Typography scale
- [ ] Component styles
- [ ] Animation classes
- [ ] Responsive breakpoints

---

## Phase 5: Polish & Deploy

**Goal**: Production readiness and documentation

### 5.1 Performance Optimization

- [ ] Pre-compute similarity scores
- [ ] Cache frequent queries
- [ ] Optimize Neo4j indexes
- [ ] Lazy load UI components
- [ ] Minify assets

### 5.2 Testing

- [ ] Unit tests for new services
- [ ] Integration tests for APIs
- [ ] E2E tests for UI flows
- [ ] Performance benchmarks
- [ ] Load testing

### 5.3 Documentation

- [ ] API documentation (OpenAPI)
- [ ] Demo script for presentations
- [ ] User guide for interactive demos
- [ ] Architecture diagrams
- [ ] Video walkthroughs

### 5.4 Deployment

- [ ] Docker images updated
- [ ] docker-compose.yml updated
- [ ] Environment configuration
- [ ] Health checks
- [ ] Monitoring setup

---

## Parallel Workstreams

```
Week 1-2:
├── Stream A: BigQuery data creation
├── Stream B: dbt project development
└── Stream C: Dataplex glossary setup

Week 3-4:
├── Stream A: Similarity service
├── Stream B: Path finder service
└── Stream C: Layer classification

Week 5:
├── Stream A: Context generator
├── Stream B: API integration
└── Stream C: Testing

Week 6-7:
├── Stream A: Main landing page
├── Stream B: NL2SQL demo page
├── Stream C: Similarity demo page
└── Stream D: Lineage demo page

Week 8:
├── Stream A: Performance optimization
├── Stream B: Documentation
└── Stream C: Final testing
```

---

## Dependencies Graph

```
BigQuery Data ─────┐
                   │
dbt Project ───────┼──> Extractors ──> Neo4j Graph ──┐
                   │                                  │
Dataplex Glossary ─┘                                  │
                                                      │
                                                      v
Similarity Service <────────────────────────────> Path Finder
        │                                              │
        └──────────────> Layer Service <───────────────┘
                              │
                              v
                      Context Generator
                              │
                              v
                      Landing Pages
```

---

## Success Metrics

| Metric | Target |
|--------|--------|
| Demo data entities | >1,000 |
| Cross-layer relationships | >500 |
| API response time | <200ms |
| Similarity accuracy | >85% |
| Path finding accuracy | >90% |
| Page load time | <2s |
| Demo walkthrough time | <15 min |

---

## Risk Mitigation

| Risk | Mitigation |
|------|------------|
| GCP access delays | Use local mock data first |
| Complex graph algorithms | Start with simple heuristics |
| UI complexity | Iterate from simple to complex |
| Integration issues | Test incrementally |
| Performance problems | Profile early, optimize often |

---

---

## Phase 6: Rich Test Dataset & Ontology

**Goal**: Create comprehensive test fixtures for validating NL2SQL disambiguation

### 6.1 Ambiguous Business Terms

**Tasks**:
- [ ] Define 20+ ambiguous terms (revenue, customer, churn, etc.)
- [ ] Create disambiguation options for each term
- [ ] Document expected clarification flows
- [ ] Add to glossary fixtures

**Ambiguity Categories**:
- Financial: revenue (gross/net/arr), cost (cogs/cac/opex), margin
- Customer: customer (account/org/user), active (login/subscription/purchase)
- Temporal: quarter (calendar/fiscal), month (previous/rolling/mtd)

### 6.2 Rich Ontology Structure

**Tasks**:
- [ ] Build 3+ level hierarchy (Domain → Category → Term → Variant)
- [ ] Create 100+ synonym mappings
- [ ] Define cross-domain relationships
- [ ] Document hierarchy in fixtures

### 6.3 Enterprise dbt Test Project

**Tasks**:
- [ ] Create 50+ dbt model test project
- [ ] Include 5 domains (CRM, Billing, Product, Support, Marketing)
- [ ] Add non-obvious naming patterns
- [ ] Create deep lineage (6+ hops)
- [ ] Add semantic layer definitions

### 6.4 Test Scenario Documentation

**Tasks**:
- [ ] Document 30+ disambiguation test cases
- [ ] Create synonym resolution tests
- [ ] Add hierarchy navigation tests
- [ ] Include cross-domain tests

**See**: `docs/tdd/RICH_TEST_DATASET_TDD.md` for full specification

---

## Phase 7: Talk to My Data (Conversational Interface)

**Goal**: Build conversational AI interface for business users to explore data

### 7.1 Core Capabilities

- **Multi-turn Conversations**: Context-aware dialogue about data
- **Memory & Personalization**: Remember preferences, learn from corrections
- **Proactive Intelligence**: Surface anomalies, suggest insights
- **Data Actions**: Create reports, set alerts, export data

### 7.2 Key Components

- [ ] Conversation Manager (multi-turn orchestration)
- [ ] Context Builder (comprehensive context assembly)
- [ ] Response Generator (natural language + visualizations)
- [ ] Memory Store (session + user + organizational memory)
- [ ] Insight Suggester (proactive recommendations)

### 7.3 Interface Types

- Chat interface with cards and visualizations
- Suggested follow-up questions
- Inline charts and data summaries
- Action buttons (drill-down, export, alert)

**See**: `docs/tdd/TALK_TO_MY_DATA_TDD.md` for full specification

**Status**: Requirements interview needed to finalize scope

---

## Updated Timeline Overview

```
Phase 1-5:   Foundation & Demo Infrastructure     [Existing]
Phase 6:     Rich Test Dataset & Ontology         [NEW - 30-40 hours]
Phase 7:     Talk to My Data                      [NEW - TBD after interview]
```

---

*Document created: 2026-01-10*
*Last updated: 2026-01-13*
