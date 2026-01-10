# Knowledge Graph Demo Use Cases

This document outlines key demonstration scenarios for the Knowledge Graph platform, showcasing how the graph enables intelligent data discovery, NL2SQL context generation, and cross-layer navigation.

---

## Visual Overview: The Four-Layer Architecture

```
+===========================================================================+
|                        BUSINESS LAYER                                      |
|   "What business questions can I answer?"                                  |
+---------------------------------------------------------------------------+
|                                                                           |
|   [Customer Lifetime Value]  [Revenue]  [Churn Rate]  [NPS Score]        |
|   [Active Users]  [Conversion Rate]  [Average Order Value]               |
|                                                                           |
|   Glossary Terms | KPIs | Business Questions | Domain Concepts            |
|                                                                           |
+===========================================================================+
          |                    |                    |
          | IMPLEMENTS         | DEFINES            | MEASURES
          v                    v                    v
+===========================================================================+
|                        SEMANTIC LAYER                                      |
|   "How is this concept calculated?"                                        |
+---------------------------------------------------------------------------+
|                                                                           |
|   [Looker Explores]     [dbt Metrics]      [Cube.js Measures]            |
|   [Malloy Queries]      [LookML Views]     [Semantic Models]             |
|                                                                           |
|   Dimensions | Measures | Filters | Drill Paths | Relationships          |
|                                                                           |
+===========================================================================+
          |                    |                    |
          | MATERIALIZES       | REFERENCES         | AGGREGATES
          v                    v                    v
+===========================================================================+
|                        LOGICAL LAYER                                       |
|   "What transformations create this?"                                      |
+---------------------------------------------------------------------------+
|                                                                           |
|   [dbt Models]          [Dataform Tables]    [SQL Views]                 |
|   [Staging Models]      [Intermediate]       [Marts]                     |
|                                                                           |
|   stg_ -> int_ -> dim_ / fct_ transformation chains                      |
|   Tests | Documentation | Lineage | Dependencies                          |
|                                                                           |
+===========================================================================+
          |                    |                    |
          | SOURCES            | READS              | DERIVES_FROM
          v                    v                    v
+===========================================================================+
|                        PHYSICAL LAYER                                      |
|   "Where does the raw data live?"                                          |
+---------------------------------------------------------------------------+
|                                                                           |
|   [BigQuery Tables]     [Snowflake Tables]   [PostgreSQL]                |
|   [Parquet Files]       [API Endpoints]      [Streaming]                 |
|                                                                           |
|   Columns | Data Types | Partitions | Clusters | Statistics              |
|   Row Counts | Freshness | PII Flags | Access Controls                   |
|                                                                           |
+===========================================================================+
```

### Cross-Layer Relationship Types

| From Layer | To Layer | Relationship Types |
|------------|----------|-------------------|
| Business → Semantic | `IMPLEMENTS`, `DEFINES`, `MEASURES`, `CALCULATED_BY` |
| Semantic → Logical | `MATERIALIZES`, `REFERENCES`, `AGGREGATES`, `FILTERS` |
| Logical → Physical | `SOURCES`, `READS`, `DERIVES_FROM`, `JOINS` |
| Cross-layer | `SIMILAR_TO`, `USED_WITH`, `PREFERRED_OVER`, `SUBSTITUTABLE_FOR` |

---

## Use Case 1: NL2SQL Context Traversal

### Scenario
**Business Question**: "What is our customer lifetime value by region for enterprise customers?"

### Graph Traversal Visualization

```
BUSINESS QUESTION
"Customer lifetime value by region for enterprise customers"
    |
    | (NLP extracts concepts)
    v
+-------------------+     +-------------------+     +-------------------+
| GLOSSARY TERM     |     | GLOSSARY TERM     |     | GLOSSARY TERM     |
| Customer Lifetime |     | Region            |     | Enterprise        |
| Value (CLV)       |     |                   |     | Customer          |
+-------------------+     +-------------------+     +-------------------+
    |                         |                         |
    | IMPLEMENTED_BY          | IMPLEMENTED_BY          | IMPLEMENTED_BY
    v                         v                         v
+-------------------+     +-------------------+     +-------------------+
| LOOKER MEASURE    |     | LOOKER DIMENSION  |     | LOOKER DIMENSION  |
| total_clv         |     | customer_region   |     | customer_segment  |
| SUM(clv_amount)   |     | ${dim_customers.  |     | CASE WHEN arr >   |
|                   |     |   region}         |     | 100k THEN 'ENT'   |
+-------------------+     +-------------------+     +-------------------+
    |                         |                         |
    | REFERENCES              | REFERENCES              | REFERENCES
    v                         v                         v
+-------------------+     +-------------------+     +-------------------+
| DBT MODEL         |     | DBT MODEL         |     | DBT MODEL         |
| fct_customer_     |     | dim_customers     |     | dim_customers     |
| revenue           |     |                   |     |                   |
+-------------------+     +-------------------+     +-------------------+
    |                         |                         |
    | DEPENDS_ON              | DEPENDS_ON              |
    v                         v                         |
+-------------------+     +-------------------+         |
| DBT MODEL         |     | DBT MODEL         |<--------+
| stg_payments      |     | stg_customers     |
+-------------------+     +-------------------+
    |                         |
    | SOURCES                 | SOURCES
    v                         v
+-------------------+     +-------------------+
| BIGQUERY TABLE    |     | BIGQUERY TABLE    |
| raw.stripe.       |     | raw.salesforce.   |
| payments          |     | accounts          |
+-------------------+     +-------------------+
    |                         |
    | COLUMNS                 | COLUMNS
    v                         v
+-----------------------------------------------------------------------+
| PHYSICAL COLUMNS                                                       |
+-----------------------------------------------------------------------+
| payments.amount (NUMERIC) | payments.customer_id (STRING)             |
| accounts.region (STRING)  | accounts.arr_amount (NUMERIC)             |
| accounts.account_id (STRING) | accounts.created_at (TIMESTAMP)        |
+-----------------------------------------------------------------------+
```

### Generated Context Package for LLM

```json
{
  "business_concepts": [
    {
      "term": "Customer Lifetime Value",
      "definition": "Total revenue attributed to a customer over their relationship",
      "calculation": "SUM(payments) where status = 'completed'",
      "common_filters": ["date_range", "customer_segment"],
      "related_terms": ["ARR", "Revenue", "MRR"]
    }
  ],
  "semantic_mappings": [
    {
      "concept": "Customer Lifetime Value",
      "measure": "total_clv",
      "sql": "SUM(fct_customer_revenue.clv_amount)",
      "source_model": "fct_customer_revenue"
    },
    {
      "concept": "Region",
      "dimension": "customer_region",
      "sql": "dim_customers.region",
      "valid_values": ["NA", "EMEA", "APAC", "LATAM"]
    },
    {
      "concept": "Enterprise Customer",
      "dimension": "customer_segment",
      "sql": "CASE WHEN arr_amount > 100000 THEN 'Enterprise' ELSE 'SMB' END",
      "filter": "customer_segment = 'Enterprise'"
    }
  ],
  "recommended_tables": [
    {
      "table": "fct_customer_revenue",
      "relevance": 0.95,
      "columns": ["customer_id", "clv_amount", "first_payment_date"],
      "join_key": "customer_id"
    },
    {
      "table": "dim_customers",
      "relevance": 0.92,
      "columns": ["customer_id", "region", "segment", "arr_amount"],
      "join_key": "customer_id"
    }
  ],
  "join_path": {
    "from": "fct_customer_revenue",
    "to": "dim_customers",
    "via": "customer_id",
    "confidence": 0.98
  },
  "suggested_sql": "SELECT region, SUM(clv_amount) as total_clv FROM fct_customer_revenue f JOIN dim_customers d ON f.customer_id = d.customer_id WHERE d.segment = 'Enterprise' GROUP BY region"
}
```

### Value Proposition
- **Without Graph**: LLM guesses table names, misses joins, wrong columns
- **With Graph**: Precise context, correct calculations, proven join paths

---

## Use Case 2: Entity Similarity Discovery

### Scenario
"I need customer data - what tables are available and how are they related?"

### Graph Query Result

```
Search: "customer"
    |
    v
+------------------+     SIMILAR_TO (92%)      +------------------+
| dim_customers    |<------------------------->| customer_master  |
| (dbt model)      |                           | (legacy view)    |
| 45 columns       |                           | 52 columns       |
| Updated: hourly  |                           | Updated: daily   |
+------------------+                           +------------------+
    |                                               |
    | SIMILAR_TO (85%)                              | SAME_AS
    v                                               v
+------------------+                           +------------------+
| stg_customers    |                           | crm.accounts     |
| (staging)        |                           | (Salesforce)     |
| 12 columns       |                           | Source of truth  |
+------------------+                           +------------------+
    |
    | VERSIONED_FROM
    v
+------------------+
| customer_        |
| snapshots        |
| (Type 2 SCD)     |
+------------------+
```

### Similarity Details Panel

```
Comparing: dim_customers vs customer_master

Column Overlap Analysis:
+-------------------+-------------------+------------+
| dim_customers     | customer_master   | Match Type |
+-------------------+-------------------+------------+
| customer_id       | cust_id           | RENAMED    |
| email             | email_address     | RENAMED    |
| created_at        | created_at        | EXACT      |
| region            | sales_region      | RENAMED    |
| lifetime_value    | ltv               | RENAMED    |
| segment           | customer_tier     | SEMANTIC   |
| --                | legacy_flag       | MISSING    |
| is_active         | --                | MISSING    |
+-------------------+-------------------+------------+

Recommendation:
- Use dim_customers (more recent, tested, documented)
- customer_master is DEPRECATED, migrate queries
```

---

## Use Case 3: Query Path Discovery

### Scenario
"How do I connect orders to product categories?"

### Multi-Path Analysis

```
START: fct_orders                    END: dim_product_categories
    |                                              ^
    |                                              |
    +------ PATH A (Recommended) ------------------+
    |       Hops: 2 | Quality: 94% | Usage: High   |
    |                                              |
    +-> order_items --(product_id)--> dim_products --(category_id)--> END

    +------ PATH B (Alternative) ------------------+
    |       Hops: 3 | Quality: 78% | Usage: Low    |
    |                                              |
    +-> order_items --> product_skus --> sku_categories --> END
                        ^
                        | WARNING: stale (7 days)

    +------ PATH C (Legacy) -----------------------+
            Hops: 1 | Quality: 45% | DEPRECATED

    +-> legacy_order_products --(direct join)--> END
        ^
        | WARNING: No tests, undocumented
```

### Path Recommendation Output

```json
{
  "recommended_path": {
    "route": ["fct_orders", "order_items", "dim_products", "dim_product_categories"],
    "joins": [
      {"from": "fct_orders.order_id", "to": "order_items.order_id"},
      {"from": "order_items.product_id", "to": "dim_products.product_id"},
      {"from": "dim_products.category_id", "to": "dim_product_categories.category_id"}
    ],
    "confidence": 0.94,
    "reasons": [
      "Most frequently used path (89% of queries)",
      "All tables have passing tests",
      "Fresh data (<1 hour latency)",
      "Documented join keys"
    ]
  },
  "alternatives": [...],
  "warnings": [
    "PATH C uses deprecated table - migration recommended"
  ]
}
```

---

## Use Case 4: Impact Analysis

### Scenario
"What happens if I rename the email column in raw.customers?"

### Downstream Impact Tree

```
raw.customers.email (PROPOSED CHANGE: rename to email_address)
|
+-- DIRECT REFERENCES (4)
|   |
|   +-- stg_customers.email
|   |   +-- dim_customers.email
|   |   |   +-- Looker: customer_email dimension
|   |   |   +-- 3 scheduled queries
|   |   |   +-- marketing_dashboard (Looker)
|   |   |
|   |   +-- fct_user_activity.user_email
|   |       +-- activity_report (Tableau)
|   |
|   +-- email_validation_model.raw_email
|       +-- data_quality_dashboard
|
+-- INDIRECT REFERENCES (12)
|   |
|   +-- customer_360_view (joins on customer_id, uses email downstream)
|   +-- marketing_segments (filters on email domain)
|   +-- ... 10 more
|
+-- IMPACT SUMMARY
    |
    +-- Models affected: 16
    +-- Dashboards affected: 4
    +-- Scheduled queries: 7
    +-- Estimated fix time: 2-4 hours
    +-- Risk level: MEDIUM
```

---

## Use Case 5: "Users Like You" Recommendations

### Scenario
User is querying fct_orders - show contextual recommendations

### Co-occurrence Based Suggestions

```
You're working with: fct_orders

+------------------------------------------------------------------+
|  FREQUENTLY USED TOGETHER                                         |
+------------------------------------------------------------------+
|                                                                   |
|  dim_customers .............. 94% of fct_orders queries          |
|  [=================================================]              |
|  "Almost always joined for customer context"                      |
|                                                                   |
|  dim_products ............... 87% of fct_orders queries          |
|  [=============================================]                  |
|  "Product details for order analysis"                             |
|                                                                   |
|  date_spine ................. 76% of fct_orders queries          |
|  [========================================]                       |
|  "Date dimension for time-series analysis"                        |
|                                                                   |
|  fct_returns ................ 34% of fct_orders queries          |
|  [=================]                                              |
|  "Often joined for net revenue calculations"                      |
|                                                                   |
+------------------------------------------------------------------+

+------------------------------------------------------------------+
|  COMMON QUERY PATTERNS                                            |
+------------------------------------------------------------------+
|                                                                   |
|  Pattern: "Daily order summary"                                   |
|  Tables: fct_orders + date_spine                                  |
|  Typical aggregations: COUNT(*), SUM(order_total)                 |
|  Typical filters: last 30 days                                    |
|  [View example query]                                             |
|                                                                   |
|  Pattern: "Customer order history"                                |
|  Tables: fct_orders + dim_customers                               |
|  Typical aggregations: COUNT(*), SUM(order_total) per customer   |
|  Typical filters: customer_id = ?                                 |
|  [View example query]                                             |
|                                                                   |
+------------------------------------------------------------------+
```

---

## Use Case 6: Duplicate Model Prevention

### Scenario
Data engineer is about to create a new "monthly_revenue" model

### Pre-creation Check

```
+------------------------------------------------------------------+
|  DUPLICATE CHECK                                                  |
|  Proposed model: monthly_revenue                                  |
+------------------------------------------------------------------+

Analyzing your model definition...

SIMILAR MODELS FOUND:

+------------------------------------------------------------------+
| fct_revenue_monthly                              94% MATCH        |
+------------------------------------------------------------------+
| Owner: Finance Analytics Team                                     |
| Created: 2024-03-15 | Updated: Daily                             |
| Tests: 12 passing | Documentation: Complete                       |
|                                                                   |
| Column comparison:                                                |
|   Your model              fct_revenue_monthly                     |
|   -----------             -------------------                     |
|   month                   revenue_month        SAME               |
|   total_revenue           total_revenue        EXACT              |
|   order_count             order_count          EXACT              |
|   region                  --                   MISSING            |
|                                                                   |
| RECOMMENDATION: Extend fct_revenue_monthly with region dimension  |
| Contact: @finance-analytics in #data-models                       |
+------------------------------------------------------------------+

+------------------------------------------------------------------+
| revenue_by_month_legacy                          78% MATCH        |
+------------------------------------------------------------------+
| Owner: Unknown (no owner assigned)                                |
| Created: 2022-01-10 | Updated: Unknown                           |
| Tests: None | Documentation: None                                 |
| STATUS: DEPRECATED - Do not use                                   |
+------------------------------------------------------------------+

+------------------------------------------------------------------+
|  OPTIONS                                                          |
+------------------------------------------------------------------+
|  [ ] Use existing fct_revenue_monthly (recommended)               |
|  [ ] Extend fct_revenue_monthly with additional columns           |
|  [ ] Create new model anyway (requires justification)             |
|  [ ] Schedule meeting with Finance Analytics team                 |
+------------------------------------------------------------------+
```

---

## Use Case 7: Business Term to SQL Translation

### Scenario
Business user asks: "Show me churn rate"

### Traversal from Business Term to SQL

```
GLOSSARY TERM: "Churn Rate"
|
+-- Definition: "Percentage of customers who cancelled in a period"
+-- Formula: (Churned Customers / Total Customers at Start) * 100
+-- Owner: Customer Success Team
+-- Related terms: [Retention Rate, Customer Lifetime, MRR Churn]
|
+-- IMPLEMENTED BY:
    |
    +-- Looker Measure: churn_rate
    |   |
    |   +-- LookML Definition:
    |       measure: churn_rate {
    |         type: number
    |         sql: ${churned_customers} / NULLIF(${starting_customers}, 0) * 100
    |         value_format: "0.00\%"
    |       }
    |
    +-- dbt Metric: monthly_churn_rate
        |
        +-- Metric Definition:
            metrics:
              - name: monthly_churn_rate
                calculation: "churned_count / starting_count * 100"
                time_grains: [month]
                dimensions: [segment, region]
        |
        +-- Underlying Model: fct_customer_churn
            |
            +-- SQL Logic:
                SELECT
                  date_month,
                  COUNT(CASE WHEN churned THEN 1 END) as churned_count,
                  COUNT(*) as starting_count
                FROM {{ ref('dim_customers') }}
                WHERE is_active_start_of_month = true
                GROUP BY date_month
            |
            +-- Source Tables:
                +-- dim_customers (customer status)
                +-- stg_subscriptions (subscription events)
                    |
                    +-- Physical: raw.stripe.subscriptions
                        +-- Columns: customer_id, status, cancelled_at
```

### Generated SQL with Context

```sql
-- Business Term: Churn Rate
-- Definition: Percentage of customers who cancelled in a period
-- Source: Glossary > Customer Success > Churn Rate
-- Confidence: 98%

SELECT
  date_trunc('month', analysis_date) as month,
  ROUND(
    COUNT(CASE WHEN churned_this_month THEN 1 END) * 100.0 /
    NULLIF(COUNT(*), 0),
    2
  ) as churn_rate_pct
FROM analytics.fct_customer_churn
WHERE analysis_date >= DATE_SUB(CURRENT_DATE(), INTERVAL 12 MONTH)
GROUP BY 1
ORDER BY 1 DESC;

-- Alternative calculations available:
-- 1. Logo churn (by customer count) - shown above
-- 2. Revenue churn (by MRR) - use fct_mrr_movements
-- 3. Gross churn vs Net churn - see glossary for definitions
```

---

## Use Case 8: Layer Overview Dashboard

### Visual Dashboard Concept

```
+===========================================================================+
|                     KNOWLEDGE GRAPH OVERVIEW                               |
+===========================================================================+

LAYER HEALTH DASHBOARD
+------------------+------------------+------------------+------------------+
|   BUSINESS       |    SEMANTIC      |    LOGICAL       |   PHYSICAL       |
|   LAYER          |    LAYER         |    LAYER         |   LAYER          |
+------------------+------------------+------------------+------------------+
|                  |                  |                  |                  |
|   47 Terms       |   124 Measures   |   342 Models     |   89 Tables      |
|   12 KPIs        |   89 Dimensions  |   67 Sources     |   1,247 Columns  |
|                  |   15 Explores    |   23 Seeds       |                  |
|                  |                  |                  |                  |
|   [=========]    |   [==========]   |   [===========]  |   [==========]   |
|   94% Defined    |   87% Mapped     |   98% Tested     |   76% Documented |
|                  |                  |                  |                  |
+------------------+------------------+------------------+------------------+

CROSS-LAYER CONNECTIONS
+------------------+------------------+------------------+------------------+
|   Business →     |   Semantic →     |   Logical →      |   Physical →     |
|   Semantic       |   Logical        |   Physical       |   Business       |
+------------------+------------------+------------------+------------------+
|                  |                  |                  |                  |
|   156 links      |   487 links      |   892 links      |   23 links       |
|   [IMPLEMENTS]   |   [REFERENCES]   |   [SOURCES]      |   [TAGGED_WITH]  |
|   [DEFINES]      |   [MATERIALIZES] |   [READS]        |   [CLASSIFIED]   |
|                  |                  |                  |                  |
|   Coverage: 89%  |   Coverage: 94%  |   Coverage: 100% |   Coverage: 45%  |
|                  |                  |                  |                  |
+------------------+------------------+------------------+------------------+

QUICK ACTIONS
+------------------------------------------------------------------+
| [Search Business Terms]  [Find Similar Tables]  [Trace Lineage]  |
| [Path Finder]  [Impact Analysis]  [Quality Report]               |
+------------------------------------------------------------------+
```

---

## Use Case Summary Table

| # | Use Case | User Persona | Key Value | Graph Traversal |
|---|----------|--------------|-----------|-----------------|
| 1 | NL2SQL Context | Data Analyst | Accurate query generation | Business → Semantic → Logical → Physical |
| 2 | Entity Similarity | Data Engineer | Prevent duplicates | Cross-layer SIMILAR_TO |
| 3 | Query Path Discovery | Analyst | Optimal joins | Logical layer paths |
| 4 | Impact Analysis | Data Engineer | Safe changes | Downstream traversal |
| 5 | User Recommendations | Any | Faster discovery | Co-occurrence patterns |
| 6 | Duplicate Prevention | Data Engineer | Cost savings | Similarity matching |
| 7 | Term to SQL | Business User | Self-service | Business → Physical |
| 8 | Layer Overview | Data Leader | Governance visibility | All layers |

---

## Implementation Priority

### Phase 1: Foundation (Current)
- [x] Entity extraction (BigQuery, dbt, Dataplex)
- [x] Basic graph visualization
- [x] Entity explorer
- [x] Lineage traversal

### Phase 2: Similarity & Paths
- [ ] Entity similarity scoring
- [ ] "Find Similar" button on entities
- [ ] Query path finder
- [ ] Path comparison view

### Phase 3: NL2SQL Context
- [ ] Business term → SQL traversal
- [ ] Context package generation API
- [ ] LLM integration endpoint
- [ ] Example query suggestions

### Phase 4: Intelligence Layer
- [ ] Co-occurrence tracking
- [ ] Usage-based recommendations
- [ ] Duplicate detection alerts
- [ ] Impact analysis visualization

### Phase 5: Dashboard & Governance
- [ ] Layer overview dashboard
- [ ] Coverage metrics
- [ ] Quality scores per layer
- [ ] Cross-layer health monitoring

---

*Document created: 2026-01-10*
*Last updated: 2026-01-10*
