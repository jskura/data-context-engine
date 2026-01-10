# Parallel Implementation Guide

This document enables multiple Claude instances to work on different tasks simultaneously. Each section is self-contained with all context needed.

---

## Quick Reference: Task Dependencies

```
                    ┌─────────────────────────────────────────────────────┐
                    │           PHASE 1: DATA INFRASTRUCTURE              │
                    │  (Start immediately - all 3 can run in parallel)    │
                    └─────────────────────────────────────────────────────┘
                              │              │              │
                    ┌─────────┴───┐    ┌─────┴─────┐    ┌───┴─────────┐
                    │ 1A: BigQuery│    │ 1B: dbt   │    │1C: Dataplex │
                    │   Datasets  │    │  Project  │    │  Glossary   │
                    └─────────────┘    └───────────┘    └─────────────┘
                              │              │              │
                              └──────────────┼──────────────┘
                                             ▼
                              ┌──────────────────────────────┐
                              │  1D: Run Extractors & Verify │
                              │     (needs 1A, 1B, 1C)       │
                              └──────────────────────────────┘
                                             │
                    ┌────────────────────────┼────────────────────────┐
                    │                        │                        │
                    ▼                        ▼                        ▼
          ┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
          │ 2A: Similarity  │    │ 2B: Path Finder │    │ 2C: Layer Class │
          │    Service      │    │    Service      │    │    Service      │
          └─────────────────┘    └─────────────────┘    └─────────────────┘
                    │                        │                        │
                    └────────────────────────┼────────────────────────┘
                                             ▼
                              ┌──────────────────────────────┐
                              │  3: NL2SQL Context Generator │
                              │     (needs 2A, 2B, 2C)       │
                              └──────────────────────────────┘
                                             │
          ┌──────────────────┬───────────────┼───────────────┬──────────────────┐
          ▼                  ▼               ▼               ▼                  │
┌─────────────────┐ ┌─────────────────┐ ┌─────────────────┐ ┌─────────────────┐ │
│ 4A: Landing Page│ │ 4B: NL2SQL Demo │ │ 4C: Similarity  │ │ 4D: Layer Demo  │ │
│    Enhancement  │ │      Page       │ │   Demo Page     │ │      Page       │ │
└─────────────────┘ └─────────────────┘ └─────────────────┘ └─────────────────┘ │
          │                  │               │               │                  │
          └──────────────────┴───────────────┼───────────────┴──────────────────┘
                                             ▼
                              ┌──────────────────────────────┐
                              │   5: Polish, Test, Document  │
                              └──────────────────────────────┘
```

---

## How to Use This Guide

1. **Pick a task** from the available tasks below (marked AVAILABLE)
2. **Copy the prompt** for that task into a new Claude instance
3. **Run the task** - each prompt is self-contained
4. **Mark complete** when done by updating the status in this file
5. **Move to next** available task

### Task Status Legend
- `AVAILABLE` - Ready to start, no dependencies blocking
- `IN_PROGRESS` - Someone is working on it
- `BLOCKED` - Waiting for dependencies
- `COMPLETE` - Done

---

## Current Task Status

| Task | Status | Dependencies | Assignee |
|------|--------|--------------|----------|
| 1A: BigQuery Datasets | COMPLETE | None | Claude |
| 1B: dbt Project | COMPLETE | None | Claude |
| 1C: Dataplex Glossary | COMPLETE | None | Claude |
| 1D: Run Extractors | COMPLETE | 1A, 1B, 1C | Claude |
| 2A: Similarity Service | AVAILABLE | 1D | - |
| 2B: Path Finder Service | AVAILABLE | 1D | - |
| 2C: Layer Classification | AVAILABLE | 1D | - |
| 3: NL2SQL Context API | BLOCKED | 2A, 2B, 2C | - |
| 4A: Landing Page | BLOCKED | 3 | - |
| 4B: NL2SQL Demo Page | BLOCKED | 3 | - |
| 4C: Similarity Demo | BLOCKED | 3 | - |
| 4D: Layer Demo Page | BLOCKED | 3 | - |
| 5: Polish & Test | BLOCKED | 4A-4D | - |

---

# PHASE 1 TASKS (Start Now - Parallel)

---

## Task 1A: BigQuery Demo Datasets

**Status:** COMPLETE
**Dependencies:** None
**TDD Reference:** `docs/tdd/DEMO_DATA_INFRASTRUCTURE_TDD.md` (Section 2.1-2.3)
**Estimated Effort:** 8-12 hours

### Prompt for Claude Instance

```
I'm working on the ContextEngine project at C:\Projects\ContextEngine

Your task is to implement Task 1A: BigQuery Demo Datasets from the parallel implementation guide.

**Objective:** Create realistic demo data in BigQuery that our extractors can harvest.

**Read these files first:**
1. docs/tdd/DEMO_DATA_INFRASTRUCTURE_TDD.md - Sections 2.1-2.3 for schema details
2. docs/DEMO_USE_CASES.md - To understand what queries we need to support
3. knowledge_extraction/extractors/bigquery/ - To understand what the extractor expects

**Deliverables:**
1. Python script: `scripts/demo_data/create_bigquery_demo.py`
   - Uses Faker library to generate realistic data
   - Creates dataset: `demo_raw`
   - Creates tables: customers (10K), orders (100K), order_items (300K), products (500), payments (120K), subscriptions (8K)
   - Adds column descriptions and labels
   - Includes data quality (some nulls, edge cases)

2. SQL file: `scripts/demo_data/bigquery_schema.sql`
   - DDL statements for all tables
   - Column descriptions as comments

3. Configuration: `scripts/demo_data/bigquery_config.yaml`
   - Project ID placeholder
   - Dataset names
   - Data generation parameters

**Technical Requirements:**
- Use google-cloud-bigquery library
- Support dry-run mode (generates CSVs locally without BQ access)
- Include realistic relationships (FK constraints conceptually)
- Add business-meaningful descriptions to columns

**Test your work:**
- Run in dry-run mode to generate local CSVs
- Verify row counts and data quality
- Ensure column descriptions are populated

When complete, update docs/PARALLEL_IMPLEMENTATION_GUIDE.md to mark Task 1A as COMPLETE.
```

### Expected Output Files
```
scripts/demo_data/
├── __init__.py
├── create_bigquery_demo.py    # Main script
├── bigquery_schema.sql        # DDL statements
├── bigquery_config.yaml       # Configuration
├── generators/
│   ├── __init__.py
│   ├── customers.py           # Customer data generator
│   ├── orders.py              # Orders data generator
│   ├── products.py            # Products data generator
│   └── subscriptions.py       # Subscriptions generator
└── README.md                  # Usage instructions
```

---

## Task 1B: dbt Demo Project

**Status:** COMPLETE
**Dependencies:** None (can use mock sources initially)
**TDD Reference:** `docs/tdd/DEMO_DATA_INFRASTRUCTURE_TDD.md` (Section 2.4-2.6)
**Estimated Effort:** 10-15 hours

### Prompt for Claude Instance

```
I'm working on the ContextEngine project at C:\Projects\ContextEngine

Your task is to implement Task 1B: dbt Demo Project from the parallel implementation guide.

**Objective:** Create a complete dbt project that transforms raw data into analytics-ready models.

**Read these files first:**
1. docs/tdd/DEMO_DATA_INFRASTRUCTURE_TDD.md - Sections 2.4-2.6 for model details
2. docs/DEMO_USE_CASES.md - To understand analytics needs
3. knowledge_extraction/extractors/dbt/ - To understand what the extractor expects
4. tests/fixtures/dbt/ - Existing dbt test fixtures for reference

**Deliverables:**
1. Complete dbt project: `demo_analytics/`

   Structure:
   ```
   demo_analytics/
   ├── dbt_project.yml
   ├── profiles.yml.example
   ├── packages.yml
   ├── models/
   │   ├── staging/
   │   │   ├── _stg_sources.yml      # Source definitions
   │   │   ├── _stg_models.yml       # Model configs
   │   │   ├── stg_customers.sql
   │   │   ├── stg_orders.sql
   │   │   ├── stg_order_items.sql
   │   │   ├── stg_products.sql
   │   │   ├── stg_payments.sql
   │   │   └── stg_subscriptions.sql
   │   ├── intermediate/
   │   │   ├── _int_models.yml
   │   │   ├── int_customer_orders.sql
   │   │   ├── int_daily_revenue.sql
   │   │   └── int_customer_lifetime.sql
   │   └── marts/
   │       ├── core/
   │       │   ├── _core_models.yml
   │       │   ├── dim_customers.sql
   │       │   ├── dim_products.sql
   │       │   ├── dim_dates.sql
   │       │   └── fct_orders.sql
   │       └── finance/
   │           ├── _finance_models.yml
   │           ├── fct_revenue.sql
   │           ├── fct_customer_ltv.sql
   │           └── fct_churn.sql
   ├── metrics/
   │   └── _metrics.yml             # dbt metrics definitions
   ├── tests/
   │   └── generic/
   ├── macros/
   │   └── generate_schema_name.sql
   └── seeds/
       └── date_dim.csv
   ```

**Technical Requirements:**
- Comprehensive documentation in YAML files (descriptions for all models/columns)
- Data tests (unique, not_null, relationships)
- Use dbt best practices (staging → intermediate → marts)
- Include at least 4 metrics: monthly_revenue, customer_ltv, churn_rate, mrr
- Add tags for categorization

**Test your work:**
- Run `dbt compile` (doesn't need BQ connection)
- Verify manifest.json is generated correctly
- Check that our dbt extractor can parse it

When complete, update docs/PARALLEL_IMPLEMENTATION_GUIDE.md to mark Task 1B as COMPLETE.
```

### Expected Output Files
```
demo_analytics/
├── dbt_project.yml
├── profiles.yml.example
├── packages.yml
├── models/
│   ├── staging/           # 6 staging models + YAML docs
│   ├── intermediate/      # 3 intermediate models + YAML docs
│   └── marts/
│       ├── core/          # 4 dimension/fact models
│       └── finance/       # 3 financial models
├── metrics/
│   └── _metrics.yml       # 4+ metrics definitions
├── tests/
├── macros/
├── seeds/
└── README.md
```

---

## Task 1C: Dataplex Glossary Configuration

**Status:** COMPLETE
**Dependencies:** None
**TDD Reference:** `docs/tdd/DEMO_DATA_INFRASTRUCTURE_TDD.md` (Section 2.7-2.8)
**Estimated Effort:** 4-6 hours

### Prompt for Claude Instance

```
I'm working on the ContextEngine project at C:\Projects\ContextEngine

Your task is to implement Task 1C: Dataplex Glossary Configuration from the parallel implementation guide.

**Objective:** Create Dataplex glossary definitions that can be loaded into GCP or used as mock data.

**Read these files first:**
1. docs/tdd/DEMO_DATA_INFRASTRUCTURE_TDD.md - Sections 2.7-2.8 for glossary details
2. docs/DEMO_USE_CASES.md - Business terms to define
3. knowledge_extraction/extractors/dataplex/ - To understand extractor expectations

**Deliverables:**
1. Glossary definitions: `scripts/demo_data/dataplex/`
   ```
   scripts/demo_data/dataplex/
   ├── glossary_config.yaml          # Main configuration
   ├── categories/
   │   ├── finance_terms.yaml        # Revenue, MRR, ARR, LTV, etc.
   │   ├── customer_terms.yaml       # Churn, NPS, Active Users, etc.
   │   └── product_terms.yaml        # Conversion, Usage, etc.
   ├── term_relationships.yaml       # Synonyms, related terms
   └── column_mappings.yaml          # Links to BigQuery columns
   ```

2. Each term should include:
   - Name and display name
   - Description (business definition)
   - Formula/calculation (if metric)
   - Synonyms (alternative names)
   - Related terms
   - Linked columns (BigQuery references)
   - Data steward (mock)
   - Examples

3. Loader script: `scripts/demo_data/load_dataplex_glossary.py`
   - Can load to actual Dataplex (with GCP credentials)
   - Can generate mock JSON for testing without GCP

**Technical Requirements:**
- At least 25 business terms across 3 categories
- Include formulas for calculated metrics (SQL expressions)
- Cross-reference terms (e.g., "Churn" relates to "Customer Lifetime Value")
- Map terms to specific BigQuery columns from Task 1A

**Business Terms to Include:**

Finance Category:
- Revenue (Total, Monthly, Annual)
- MRR (Monthly Recurring Revenue)
- ARR (Annual Recurring Revenue)
- LTV/CLV (Customer Lifetime Value)
- ARPU (Average Revenue Per User)
- Gross Margin

Customer Category:
- Churn Rate
- Retention Rate
- NPS (Net Promoter Score)
- Active Users (DAU, MAU)
- Customer Segment
- Customer Cohort

Product Category:
- Conversion Rate
- Usage Frequency
- Feature Adoption
- Time to Value

**Test your work:**
- Validate YAML syntax
- Run loader in mock mode
- Verify our Dataplex extractor can parse the output

When complete, update docs/PARALLEL_IMPLEMENTATION_GUIDE.md to mark Task 1C as COMPLETE.
```

### Expected Output Files
```
scripts/demo_data/dataplex/
├── glossary_config.yaml
├── categories/
│   ├── finance_terms.yaml      # 10+ finance terms
│   ├── customer_terms.yaml     # 8+ customer terms
│   └── product_terms.yaml      # 6+ product terms
├── term_relationships.yaml
├── column_mappings.yaml
├── load_dataplex_glossary.py
└── README.md
```

---

## Task 1D: Run Extractors & Verify Graph

**Status:** COMPLETE
**Dependencies:** Tasks 1A, 1B, 1C must be COMPLETE
**TDD Reference:** `docs/tdd/DEMO_DATA_INFRASTRUCTURE_TDD.md` (Section 3)
**Estimated Effort:** 4-6 hours

### Prompt for Claude Instance

```
I'm working on the ContextEngine project at C:\Projects\ContextEngine

Your task is to implement Task 1D: Run Extractors & Verify Graph from the parallel implementation guide.

**Prerequisites:** Tasks 1A, 1B, 1C must be complete.

**Objective:** Run all extractors against the demo data and verify the graph is populated correctly.

**Read these files first:**
1. scripts/demo_data/ - All demo data scripts from Tasks 1A-1C
2. knowledge_extraction/extractors/ - All extractor implementations
3. plugins.yaml - Plugin configuration
4. docs/tdd/DEMO_DATA_INFRASTRUCTURE_TDD.md - Section 3 for verification criteria

**Deliverables:**
1. Updated `plugins.yaml` with demo source configurations
2. Extraction script: `scripts/run_demo_extraction.py`
   - Orchestrates all extractors
   - Handles errors gracefully
   - Reports extraction statistics
3. Verification script: `scripts/verify_demo_graph.py`
   - Counts entities by type
   - Validates relationships exist
   - Checks cross-references (BQ tables → dbt models → glossary terms)
   - Generates report

**Verification Criteria:**
- Entity counts match expectations (from TDD)
- Cross-layer relationships exist:
  - BigQuery tables → dbt staging models (TRANSFORMS)
  - dbt models → mart models (DERIVES_FROM)
  - Glossary terms → columns (DEFINES)
- At least 500 total entities
- At least 1000 relationships
- All 4 layers represented (Physical, Logical, Semantic, Business)

**Test your work:**
- Run extraction in test mode (local/mock data if no GCP)
- Run verification and check report
- Query Neo4j directly to spot-check

When complete, update docs/PARALLEL_IMPLEMENTATION_GUIDE.md to mark Task 1D as COMPLETE.
```

---

# PHASE 2 TASKS (After Phase 1D)

---

## Task 2A: Entity Similarity Service

**Status:** BLOCKED (needs 1D)
**Dependencies:** Task 1D must be COMPLETE
**TDD Reference:** `docs/tdd/ENTITY_SIMILARITY_ENGINE_TDD.md`
**Estimated Effort:** 12-16 hours

### Prompt for Claude Instance

```
I'm working on the ContextEngine project at C:\Projects\ContextEngine

Your task is to implement Task 2A: Entity Similarity Service from the parallel implementation guide.

**Prerequisites:** Task 1D must be complete (graph populated with demo data).

**Objective:** Build a service that finds structurally similar entities in the knowledge graph.

**Read these files first:**
1. docs/tdd/ENTITY_SIMILARITY_ENGINE_TDD.md - Complete TDD
2. knowledge_extraction/api/ - Existing API structure
3. knowledge_extraction/storage/neo4j_adapter.py - Graph access patterns

**Deliverables:**
1. Similarity module: `knowledge_extraction/similarity/`
   ```
   knowledge_extraction/similarity/
   ├── __init__.py
   ├── engine.py           # Main SimilarityEngine class
   ├── algorithms.py       # Similarity algorithms (Jaccard, fuzzy, etc.)
   ├── cache.py            # Similarity cache (Redis or in-memory)
   └── models.py           # Pydantic models for similarity results
   ```

2. API router: `knowledge_extraction/api/routers/similarity.py`
   - GET /api/v1/entities/{id}/similar
   - POST /api/v1/similarity/compare
   - GET /api/v1/similarity/duplicates

3. Tests: `tests/unit/test_similarity_engine.py`

**Technical Requirements:**
- Jaccard similarity for column overlap (threshold: 0.3)
- Fuzzy name matching (Levenshtein, threshold: 0.7)
- Schema structure comparison
- Composite scoring with configurable weights
- Results cached for performance
- Create SIMILAR_TO relationships in Neo4j

**Test your work:**
- Unit tests pass
- API endpoints return expected results
- Similar entities found in demo data

When complete, update docs/PARALLEL_IMPLEMENTATION_GUIDE.md to mark Task 2A as COMPLETE.
```

### Expected Output Files
```
knowledge_extraction/similarity/
├── __init__.py
├── engine.py
├── algorithms.py
├── cache.py
└── models.py

knowledge_extraction/api/routers/similarity.py

tests/unit/test_similarity_engine.py
```

---

## Task 2B: Query Path Finder Service

**Status:** BLOCKED (needs 1D)
**Dependencies:** Task 1D must be COMPLETE
**TDD Reference:** `docs/tdd/QUERY_PATH_DISCOVERY_TDD.md`
**Estimated Effort:** 12-16 hours

### Prompt for Claude Instance

```
I'm working on the ContextEngine project at C:\Projects\ContextEngine

Your task is to implement Task 2B: Query Path Finder Service from the parallel implementation guide.

**Prerequisites:** Task 1D must be complete (graph populated with demo data).

**Objective:** Build a service that finds optimal paths between entities for query construction.

**Read these files first:**
1. docs/tdd/QUERY_PATH_DISCOVERY_TDD.md - Complete TDD
2. knowledge_extraction/api/ - Existing API structure
3. knowledge_extraction/storage/neo4j_adapter.py - Graph access patterns

**Deliverables:**
1. Path finder module: `knowledge_extraction/pathfinder/`
   ```
   knowledge_extraction/pathfinder/
   ├── __init__.py
   ├── engine.py           # Main PathFinderEngine class
   ├── algorithms.py       # BFS, Dijkstra, all paths
   ├── scoring.py          # Path scoring (hops, quality, usage)
   └── models.py           # Pydantic models for path results
   ```

2. API router: `knowledge_extraction/api/routers/paths.py`
   - GET /api/v1/paths?from={id}&to={id}
   - GET /api/v1/paths/{id}/reachable
   - POST /api/v1/paths/recommend

3. Tests: `tests/unit/test_pathfinder_engine.py`

**Technical Requirements:**
- Shortest path (BFS for unweighted, Dijkstra for weighted)
- All paths up to N hops (configurable, default 5)
- Path scoring: hops (40%), quality (25%), freshness (15%), usage (15%), tests (5%)
- Reachability analysis (what can I reach in N hops?)
- Multi-table join recommendations

**Test your work:**
- Unit tests pass
- API endpoints return expected results
- Paths found between demo data entities

When complete, update docs/PARALLEL_IMPLEMENTATION_GUIDE.md to mark Task 2B as COMPLETE.
```

### Expected Output Files
```
knowledge_extraction/pathfinder/
├── __init__.py
├── engine.py
├── algorithms.py
├── scoring.py
└── models.py

knowledge_extraction/api/routers/paths.py

tests/unit/test_pathfinder_engine.py
```

---

## Task 2C: Layer Classification Service

**Status:** BLOCKED (needs 1D)
**Dependencies:** Task 1D must be COMPLETE
**TDD Reference:** `docs/tdd/LAYER_OVERVIEW_DASHBOARD_TDD.md` (Sections 2-3)
**Estimated Effort:** 8-10 hours

### Prompt for Claude Instance

```
I'm working on the ContextEngine project at C:\Projects\ContextEngine

Your task is to implement Task 2C: Layer Classification Service from the parallel implementation guide.

**Prerequisites:** Task 1D must be complete (graph populated with demo data).

**Objective:** Build a service that classifies entities into the four-layer architecture and provides layer metrics.

**Read these files first:**
1. docs/tdd/LAYER_OVERVIEW_DASHBOARD_TDD.md - Sections 2-3
2. docs/DEMO_USE_CASES.md - Four-layer architecture explanation
3. knowledge_extraction/api/ - Existing API structure

**Deliverables:**
1. Layers module: `knowledge_extraction/layers/`
   ```
   knowledge_extraction/layers/
   ├── __init__.py
   ├── classifier.py       # Entity layer classification
   ├── metrics.py          # Layer health metrics
   └── models.py           # Pydantic models
   ```

2. API router: `knowledge_extraction/api/routers/layers.py`
   - GET /api/v1/layers/overview
   - GET /api/v1/layers/{layer}/entities
   - GET /api/v1/layers/connections
   - GET /api/v1/layers/health

3. Tests: `tests/unit/test_layer_classification.py`

**Four-Layer Architecture:**
```
Business Layer    → Glossary terms, business definitions
Semantic Layer    → dbt metrics, LookML explores, semantic models
Logical Layer     → dbt models, views, transformations
Physical Layer    → BigQuery tables, columns, raw data
```

**Classification Rules:**
- Physical: entity_type in [BigQueryTable, BigQueryColumn, BigQueryDataset]
- Logical: entity_type in [DbtModel, DbtSource, DataformTable]
- Semantic: entity_type in [DbtMetric, LookMLExplore, SemanticModel]
- Business: entity_type in [GlossaryTerm, BusinessDefinition, DataProduct]

**Layer Metrics:**
- Entity count per layer
- Relationship count (intra-layer, cross-layer)
- Coverage (% entities with cross-layer links)
- Health score per layer

**Test your work:**
- Unit tests pass
- API endpoints return expected results
- All demo entities classified correctly

When complete, update docs/PARALLEL_IMPLEMENTATION_GUIDE.md to mark Task 2C as COMPLETE.
```

### Expected Output Files
```
knowledge_extraction/layers/
├── __init__.py
├── classifier.py
├── metrics.py
└── models.py

knowledge_extraction/api/routers/layers.py

tests/unit/test_layer_classification.py
```

---

# PHASE 3 TASK

---

## Task 3: NL2SQL Context Generator API

**Status:** BLOCKED (needs 2A, 2B, 2C)
**Dependencies:** Tasks 2A, 2B, 2C must be COMPLETE
**TDD Reference:** `docs/tdd/NL2SQL_CONTEXT_API_TDD.md`
**Estimated Effort:** 20-25 hours

### Prompt for Claude Instance

```
I'm working on the ContextEngine project at C:\Projects\ContextEngine

Your task is to implement Task 3: NL2SQL Context Generator API from the parallel implementation guide.

**Prerequisites:** Tasks 2A, 2B, 2C must be complete.

**Objective:** Build the CORE feature - generating context packages for LLM query generation.

**Read these files first:**
1. docs/tdd/NL2SQL_CONTEXT_API_TDD.md - Complete TDD (this is the main reference)
2. knowledge_extraction/similarity/ - From Task 2A
3. knowledge_extraction/pathfinder/ - From Task 2B
4. knowledge_extraction/layers/ - From Task 2C

**Deliverables:**
1. Context module: `knowledge_extraction/context/`
   ```
   knowledge_extraction/context/
   ├── __init__.py
   ├── generator.py        # Main ContextGenerator class
   ├── traversal.py        # Graph traversal strategies
   ├── extraction.py       # Concept extraction from questions
   ├── packaging.py        # ContextPackage builder
   ├── formatters/
   │   ├── __init__.py
   │   ├── google_ca.py    # Google Conversational Analytics format
   │   ├── openai.py       # OpenAI function calling format
   │   └── anthropic.py    # Anthropic tool use format
   └── models.py           # Pydantic models (ContextPackage, etc.)
   ```

2. API router: `knowledge_extraction/api/routers/context.py`
   - POST /api/v1/context/generate
   - GET /api/v1/context/terms/{term}
   - POST /api/v1/context/sql/validate
   - GET /api/v1/context/examples

3. Tests: `tests/unit/test_context_generator.py`

**The 7-Step Traversal Process:**
1. Parse question → extract business concepts
2. Match concepts to glossary terms (Business Layer)
3. Find semantic definitions (Semantic Layer)
4. Resolve to logical models (Logical Layer)
5. Map to physical columns (Physical Layer)
6. Discover join paths between tables
7. Package context for LLM consumption

**ContextPackage Schema:**
- question: Original question
- confidence: Overall confidence score
- business_concepts: Extracted concepts with mappings
- semantic_mappings: Glossary terms to SQL
- recommended_tables: Ranked table recommendations
- join_paths: Optimal paths with conditions
- example_queries: Similar historical queries
- prompt_context: Pre-formatted LLM prompt

**Test your work:**
- Unit tests pass
- API endpoints return expected results
- Example question "What are our top customers by revenue?" generates valid context

When complete, update docs/PARALLEL_IMPLEMENTATION_GUIDE.md to mark Task 3 as COMPLETE.
```

### Expected Output Files
```
knowledge_extraction/context/
├── __init__.py
├── generator.py
├── traversal.py
├── extraction.py
├── packaging.py
├── formatters/
│   ├── __init__.py
│   ├── google_ca.py
│   ├── openai.py
│   └── anthropic.py
└── models.py

knowledge_extraction/api/routers/context.py

tests/unit/test_context_generator.py
```

---

# PHASE 4 TASKS (After Phase 3 - All Parallel)

---

## Task 4A: Enhance Main Landing Page

**Status:** BLOCKED (needs 3)
**Dependencies:** Task 3 must be COMPLETE
**TDD Reference:** `docs/tdd/INTERACTIVE_LANDING_PAGES_TDD.md` (Section 2.1)
**Estimated Effort:** 8-10 hours

### Prompt for Claude Instance

```
I'm working on the ContextEngine project at C:\Projects\ContextEngine

Your task is to implement Task 4A: Enhance Main Landing Page from the parallel implementation guide.

**Prerequisites:** Task 3 must be complete (APIs available).

**Objective:** Enhance the main landing page with layer visualization and feature showcases.

**Read these files first:**
1. docs/tdd/INTERACTIVE_LANDING_PAGES_TDD.md - Section 2.1
2. browser/index.html - Current landing page
3. docs/DEMO_USE_CASES.md - Use cases to showcase

**Deliverables:**
1. Enhanced `browser/index.html`:
   - Hero section with animated knowledge graph
   - Four-layer architecture visualization (interactive)
   - Feature cards with hover effects
   - Live statistics from API
   - Demo teaser sections linking to other demo pages
   - Smooth scroll animations

**Technical Requirements:**
- Single-file HTML (Alpine.js, Tailwind CSS, Vis.js)
- GSAP for animations (add CDN)
- Responsive design (mobile-friendly)
- Fast loading (lazy load heavy components)
- API integration for live stats

**Design Elements:**
- Gradient backgrounds
- Glass-morphism cards
- Animated graph nodes
- Smooth transitions
- Professional color palette

**Test your work:**
- Page loads without errors
- Animations are smooth
- API data displays correctly
- Responsive on different screen sizes

When complete, update docs/PARALLEL_IMPLEMENTATION_GUIDE.md to mark Task 4A as COMPLETE.
```

---

## Task 4B: NL2SQL Demo Page

**Status:** BLOCKED (needs 3)
**Dependencies:** Task 3 must be COMPLETE
**TDD Reference:** `docs/tdd/INTERACTIVE_LANDING_PAGES_TDD.md` (Section 2.2)
**Estimated Effort:** 12-15 hours

### Prompt for Claude Instance

```
I'm working on the ContextEngine project at C:\Projects\ContextEngine

Your task is to implement Task 4B: NL2SQL Demo Page from the parallel implementation guide.

**Prerequisites:** Task 3 must be complete (Context API available).

**Objective:** Create an interactive demo showing NL2SQL context generation with graph traversal visualization.

**Read these files first:**
1. docs/tdd/INTERACTIVE_LANDING_PAGES_TDD.md - Section 2.2
2. docs/tdd/NL2SQL_CONTEXT_API_TDD.md - API to call
3. browser/index.html - Design patterns to follow

**Deliverables:**
1. New page: `browser/demo-nl2sql.html`
   - Question input with autocomplete suggestions
   - "Generate Context" button
   - Animated graph traversal visualization
   - Step-by-step concept extraction display
   - Generated SQL with syntax highlighting
   - Context package viewer (expandable JSON)
   - Pre-built example questions

**Interactive Flow:**
1. User types question (or selects example)
2. Click "Generate Context"
3. Show animated traversal:
   - Question appears at top
   - Concepts extracted (highlight in graph)
   - Traverse Business → Semantic → Logical → Physical
   - Highlight each layer as traversed
   - Show join paths discovered
4. Display results:
   - Recommended tables
   - SQL snippet
   - Confidence score
   - Full context package

**Technical Requirements:**
- Single-file HTML
- Vis.js for graph visualization
- GSAP for step-by-step animation
- Prism.js for SQL syntax highlighting
- API calls to /api/v1/context/generate

**Test your work:**
- Page loads without errors
- Example questions work
- Graph animation is smooth
- API integration works

When complete, update docs/PARALLEL_IMPLEMENTATION_GUIDE.md to mark Task 4B as COMPLETE.
```

---

## Task 4C: Similarity Demo Page

**Status:** BLOCKED (needs 3)
**Dependencies:** Task 3 must be COMPLETE (or 2A minimum)
**TDD Reference:** `docs/tdd/INTERACTIVE_LANDING_PAGES_TDD.md` (Section 2.3)
**Estimated Effort:** 8-10 hours

### Prompt for Claude Instance

```
I'm working on the ContextEngine project at C:\Projects\ContextEngine

Your task is to implement Task 4C: Similarity Demo Page from the parallel implementation guide.

**Prerequisites:** Task 2A (Similarity Service) must be complete.

**Objective:** Create an interactive demo for exploring entity similarity.

**Read these files first:**
1. docs/tdd/INTERACTIVE_LANDING_PAGES_TDD.md - Section 2.3
2. docs/tdd/ENTITY_SIMILARITY_ENGINE_TDD.md - API to call
3. browser/index.html - Design patterns to follow

**Deliverables:**
1. New page: `browser/demo-similarity.html`
   - Entity search/selector
   - Similar entities grid with similarity scores
   - Column comparison matrix (side-by-side)
   - Relationship visualization
   - Duplicate detection panel

**Interactive Features:**
1. Search for an entity
2. Display similar entities as cards with scores
3. Click to compare two entities side-by-side
4. Visualize shared columns/relationships
5. Highlight potential duplicates

**Technical Requirements:**
- Single-file HTML
- API calls to /api/v1/entities/{id}/similar
- Visual comparison matrix
- Sortable results by similarity score

**Test your work:**
- Page loads without errors
- Entity search works
- Similar entities display with scores
- Comparison view works

When complete, update docs/PARALLEL_IMPLEMENTATION_GUIDE.md to mark Task 4C as COMPLETE.
```

---

## Task 4D: Layer Overview Demo Page

**Status:** BLOCKED (needs 3)
**Dependencies:** Task 3 must be COMPLETE (or 2C minimum)
**TDD Reference:** `docs/tdd/LAYER_OVERVIEW_DASHBOARD_TDD.md` (Section 4)
**Estimated Effort:** 10-12 hours

### Prompt for Claude Instance

```
I'm working on the ContextEngine project at C:\Projects\ContextEngine

Your task is to implement Task 4D: Layer Overview Demo Page from the parallel implementation guide.

**Prerequisites:** Task 2C (Layer Classification) must be complete.

**Objective:** Create a visual dashboard showing the four-layer architecture with drill-down capabilities.

**Read these files first:**
1. docs/tdd/LAYER_OVERVIEW_DASHBOARD_TDD.md - Section 4
2. docs/tdd/INTERACTIVE_LANDING_PAGES_TDD.md - Section 2.4
3. browser/index.html - Design patterns to follow

**Deliverables:**
1. New page: `browser/demo-layers.html`
   - Vertical four-layer visualization
   - Entity counts per layer
   - Cross-layer connection animations
   - Click-through to layer details
   - Health metrics dashboard
   - Entity explorer per layer

**Visual Design:**
```
+------------------------------------------+
|          BUSINESS LAYER                   |
|   [Glossary Terms] [Definitions]          |
|          25 entities | Health: 85%        |
+------------------------------------------+
              ↓ (connections)
+------------------------------------------+
|          SEMANTIC LAYER                   |
|   [dbt Metrics] [Explores]                |
|          42 entities | Health: 92%        |
+------------------------------------------+
              ↓ (connections)
+------------------------------------------+
|          LOGICAL LAYER                    |
|   [dbt Models] [Views]                    |
|          156 entities | Health: 88%       |
+------------------------------------------+
              ↓ (connections)
+------------------------------------------+
|          PHYSICAL LAYER                   |
|   [Tables] [Columns]                      |
|          312 entities | Health: 95%       |
+------------------------------------------+
```

**Interactive Features:**
1. Click layer to expand/see entities
2. Hover connections to see relationship details
3. Filter by entity type
4. Drill down to entity details
5. Health metrics explanation on hover

**Technical Requirements:**
- Single-file HTML
- API calls to /api/v1/layers/*
- Animated connections (GSAP or CSS)
- Responsive layout

**Test your work:**
- Page loads without errors
- Layer data displays correctly
- Drill-down works
- Animations are smooth

When complete, update docs/PARALLEL_IMPLEMENTATION_GUIDE.md to mark Task 4D as COMPLETE.
```

---

# PHASE 5 TASK

---

## Task 5: Polish, Testing & Documentation

**Status:** BLOCKED (needs 4A, 4B, 4C, 4D)
**Dependencies:** All Phase 4 tasks must be COMPLETE
**TDD Reference:** `docs/IMPLEMENTATION_ROADMAP.md` (Phase 5)
**Estimated Effort:** 15-20 hours

### Prompt for Claude Instance

```
I'm working on the ContextEngine project at C:\Projects\ContextEngine

Your task is to implement Task 5: Polish, Testing & Documentation from the parallel implementation guide.

**Prerequisites:** All Phase 4 tasks must be complete.

**Objective:** Final polish, comprehensive testing, and documentation.

**Deliverables:**

1. **Performance Optimization**
   - Pre-compute similarity scores for common entities
   - Add caching layer for frequent API calls
   - Optimize Neo4j queries with proper indexes
   - Lazy load UI components
   - Minify CSS/JS in production

2. **Testing**
   - Integration tests for all new APIs
   - E2E tests for demo page flows
   - Performance benchmarks
   - Load testing (target: 100 concurrent users)

3. **Documentation**
   - API documentation (OpenAPI spec update)
   - Demo walkthrough script (15-minute presentation)
   - User guide for interactive demos
   - Architecture diagrams (updated)

4. **Deployment**
   - Update docker-compose.yml
   - Add health checks
   - Environment configuration docs
   - Deployment checklist

**Test your work:**
- All tests pass
- Demo walkthrough is smooth
- Performance targets met (API < 200ms, page load < 2s)
- Documentation is complete

When complete, update docs/PARALLEL_IMPLEMENTATION_GUIDE.md to mark Task 5 as COMPLETE.
```

---

# Appendix: Quick Commands

## Starting a Task

1. Open new Claude instance
2. Copy the prompt for your task
3. Update this file: Change task status to `IN_PROGRESS` and add your name
4. Paste prompt and begin work

## Completing a Task

1. Ensure all deliverables are created
2. Run tests to verify
3. Commit your changes:
   ```bash
   git add .
   git commit -m "feat: Complete Task [X] - [brief description]"
   ```
4. Update this file: Change task status to `COMPLETE`
5. Check if any blocked tasks are now unblocked

## Checking Dependencies

Before starting a blocked task, verify dependencies:
```bash
# Check if previous task files exist
ls knowledge_extraction/similarity/  # For Task 2A dependency
ls knowledge_extraction/pathfinder/  # For Task 2B dependency
ls knowledge_extraction/layers/      # For Task 2C dependency
ls knowledge_extraction/context/     # For Task 3 dependency
```

## Running the Demo Server

```bash
cd C:\Projects\ContextEngine
python browser/serve.py
# Browser: http://localhost:3000
# API: http://localhost:8000
```

---

*Document created: 2026-01-10*
*Last updated: 2026-01-10*
