# Complex Demo Data Infrastructure - Technical Design Document

**Status**: Ready for Implementation
**Created**: 2026-01-11
**Phase**: 2.1
**Estimated Effort**: 20-25 hours
**Dependencies**: None (can run in parallel with other Phase 2 tasks)
**Critical Analysis**: See `PHASE_2_REAL_DATA_CRITICAL_ANALYSIS.md`

---

## 1. Overview

### 1.1 Purpose
Create realistic demo data in BigQuery and dbt that features:
- Long path traversals (5+ hops)
- Non-obvious joins through intermediate tables
- Non-obvious naming conventions
- Multiple valid paths between entities
- "Hidden gems" that demonstrate graph intelligence

### 1.2 Current State
- Existing demo data (`demo_raw` dataset) has ~6 tables
- dbt project (`demo/analytics/`) has basic staging → marts pattern
- Paths are mostly 2-3 hops, very direct
- Naming is obvious (customers, orders, products)

### 1.3 Target State
- Extended data model with 15+ tables including intermediate/bridge tables
- Non-obvious naming for ~20% of entities
- 3-5 designed demo scenarios with 5+ hop paths
- Multiple valid paths for ambiguous queries
- "Red herrings" to test disambiguation

### 1.4 Objectives
1. Design a realistic e-commerce + SaaS data model
2. Create intermediate tables that enable long traversals
3. Implement non-obvious naming conventions
4. Document 5 specific demo scenarios with expected paths
5. Include data quality variations for realistic patterns

---

## 2. Requirements

### 2.1 Functional Requirements

| ID | Requirement | Priority |
|----|-------------|----------|
| FR1 | 15+ tables in BigQuery with realistic data | P1 |
| FR2 | At least 3 intermediate/bridge tables | P1 |
| FR3 | 5 demo scenarios with 5+ hop paths | P1 |
| FR4 | Non-obvious naming for 20% of tables | P1 |
| FR5 | Multiple valid paths for at least 2 scenarios | P1 |
| FR6 | dbt models reflecting all layers | P1 |
| FR7 | Cross-domain connections (finance ↔ support) | P2 |
| FR8 | "Red herring" similar-but-different tables | P2 |
| FR9 | Realistic row counts (10K-1M per table) | P1 |
| FR10 | Data quality variations (nulls, edge cases) | P2 |

### 2.2 Demo Scenario Requirements

Each demo scenario must have:
- Clear business question
- Expected traversal path (5+ hops)
- Alternative paths (if any)
- Tables that look relevant but aren't
- Expected SQL output

### 2.3 Naming Convention Requirements

**Obvious (80%)**
- `raw_customers`, `stg_orders`, `dim_products`

**Non-obvious (20%)**
- `tbl_cust_evt_log` (customer events)
- `xref_p2c` (product-to-category cross-reference)
- `dm_ltv_calc_v2` (LTV calculations)
- `int_agg_daily_rev` (aggregated daily revenue)

---

## 3. Data Model Design

### 3.1 Extended Entity Relationship Diagram

```
                                    ┌─────────────────────┐
                                    │  Business Glossary   │
                                    │  (25+ terms)         │
                                    └──────────┬──────────┘
                                               │ DEFINES
                                               ▼
┌─────────────────────────────────────────────────────────────────────────────────────────┐
│                                SEMANTIC LAYER                                            │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐               │
│  │ metric_mrr   │  │ metric_ltv   │  │ metric_churn │  │ metric_nps   │               │
│  └──────────────┘  └──────────────┘  └──────────────┘  └──────────────┘               │
└─────────────────────────────────────────────────────────────────────────────────────────┘
                                               │ MATERIALIZES
                                               ▼
┌─────────────────────────────────────────────────────────────────────────────────────────┐
│                                LOGICAL LAYER (dbt)                                       │
│                                                                                          │
│  MARTS:                                                                                  │
│  ┌───────────────┐  ┌───────────────┐  ┌───────────────┐  ┌───────────────┐            │
│  │ dim_customers │  │ dim_products  │  │ fct_orders    │  │ fct_revenue   │            │
│  └───────┬───────┘  └───────┬───────┘  └───────┬───────┘  └───────┬───────┘            │
│          │                  │                  │                  │                     │
│  INTERMEDIATE:              │                  │                  │                     │
│  ┌───────┴───────┐  ┌───────┴───────┐  ┌───────┴───────┐  ┌───────┴───────┐            │
│  │int_cust_ltv   │  │int_prod_cat   │  │int_order_agg  │  │int_daily_rev  │            │
│  │int_cust_health│  │int_prod_perf  │  │int_refunds    │  │int_sub_mrr    │            │
│  └───────┬───────┘  └───────┬───────┘  └───────┬───────┘  └───────┬───────┘            │
│          │                  │                  │                  │                     │
│  STAGING:                   │                  │                  │                     │
│  ┌───────┴───────┐  ┌───────┴───────┐  ┌───────┴───────┐  ┌───────┴───────┐            │
│  │ stg_customers │  │ stg_products  │  │ stg_orders    │  │stg_subscript  │            │
│  │ stg_cust_attr │  │ stg_categories│  │ stg_order_itm │  │stg_payments   │            │
│  │ stg_cust_evt  │  │ stg_prod_map  │  │ stg_refunds   │  │stg_sub_events │            │
│  └───────┬───────┘  └───────┬───────┘  └───────┬───────┘  └───────┴───────┘            │
└──────────┼──────────────────┼──────────────────┼────────────────────────────────────────┘
           │ TRANSFORMS       │                  │
           ▼                  ▼                  ▼
┌─────────────────────────────────────────────────────────────────────────────────────────┐
│                                PHYSICAL LAYER (BigQuery)                                 │
│                                                                                          │
│  RAW TRANSACTIONAL:                                                                      │
│  ┌──────────────┐ ┌──────────────┐ ┌──────────────┐ ┌──────────────┐                   │
│  │raw_customers │ │raw_orders    │ │raw_products  │ │raw_payments  │                   │
│  └──────────────┘ └──────────────┘ └──────────────┘ └──────────────┘                   │
│                                                                                          │
│  RAW SUBSCRIPTION:                                                                       │
│  ┌──────────────┐ ┌──────────────┐ ┌──────────────┐                                    │
│  │raw_subscript │ │tbl_sub_evt   │ │raw_plans     │  ← Non-obvious naming              │
│  └──────────────┘ └──────────────┘ └──────────────┘                                    │
│                                                                                          │
│  RAW SUPPORT:                                                                           │
│  ┌──────────────┐ ┌──────────────┐ ┌──────────────┐                                    │
│  │raw_tickets   │ │raw_nps_resp  │ │tbl_ticket_ev │  ← Non-obvious naming              │
│  └──────────────┘ └──────────────┘ └──────────────┘                                    │
│                                                                                          │
│  BRIDGE/CROSSREF TABLES:                                                                │
│  ┌──────────────┐ ┌──────────────┐ ┌──────────────┐                                    │
│  │xref_p2c      │ │xref_cust_seg │ │xref_sub_plan │  ← Non-obvious naming              │
│  └──────────────┘ └──────────────┘ └──────────────┘                                    │
│                                                                                          │
│  LOOKUP/DIMENSION:                                                                      │
│  ┌──────────────┐ ┌──────────────┐ ┌──────────────┐                                    │
│  │lkp_categories│ │lkp_countries │ │lkp_segments  │                                    │
│  └──────────────┘ └──────────────┘ └──────────────┘                                    │
│                                                                                          │
│  INTERNAL/CALCULATED (Red Herrings):                                                    │
│  ┌──────────────┐ ┌──────────────┐                                                     │
│  │dm_ltv_calc_v2│ │tmp_cust_bkup │  ← Look similar but deprecated/internal             │
│  └──────────────┘ └──────────────┘                                                     │
└─────────────────────────────────────────────────────────────────────────────────────────┘
```

### 3.2 Table Inventory

#### 3.2.1 Raw Transactional Tables (BigQuery)

| Table | Description | Row Count | Non-Obvious? |
|-------|-------------|-----------|--------------|
| `raw_customers` | Customer master data | 50,000 | No |
| `raw_orders` | Order headers | 500,000 | No |
| `raw_order_items` | Order line items | 1,500,000 | No |
| `raw_products` | Product catalog | 2,000 | No |
| `raw_payments` | Payment transactions | 600,000 | No |

#### 3.2.2 Raw Subscription Tables

| Table | Description | Row Count | Non-Obvious? |
|-------|-------------|-----------|--------------|
| `raw_subscriptions` | Active subscriptions | 30,000 | No |
| `tbl_sub_evt` | Subscription events (start, pause, cancel) | 150,000 | **Yes** |
| `raw_plans` | Subscription plans | 10 | No |

#### 3.2.3 Raw Support Tables

| Table | Description | Row Count | Non-Obvious? |
|-------|-------------|-----------|--------------|
| `raw_tickets` | Support tickets | 100,000 | No |
| `raw_nps_responses` | NPS survey responses | 25,000 | No |
| `tbl_ticket_ev` | Ticket event log | 300,000 | **Yes** |

#### 3.2.4 Bridge/Crossref Tables

| Table | Description | Row Count | Non-Obvious? |
|-------|-------------|-----------|--------------|
| `xref_p2c` | Product to category mapping | 5,000 | **Yes** |
| `xref_cust_seg` | Customer to segment mapping | 50,000 | **Yes** |
| `xref_sub_plan` | Subscription to plan mapping | 30,000 | **Yes** |

#### 3.2.5 Lookup Tables

| Table | Description | Row Count | Non-Obvious? |
|-------|-------------|-----------|--------------|
| `lkp_categories` | Product categories | 50 | No |
| `lkp_countries` | Country codes | 250 | No |
| `lkp_segments` | Customer segments | 10 | No |

#### 3.2.6 Internal/Deprecated (Red Herrings)

| Table | Description | Purpose |
|-------|-------------|---------|
| `dm_ltv_calc_v2` | Old LTV calculation | Looks like active LTV but is deprecated |
| `tmp_cust_bkup` | Customer backup | Looks like customers but is outdated |
| `raw_customers_archive` | Archived customers | Similar name, wrong data |

---

## 4. Demo Scenarios

### 4.1 Scenario 1: "Why is our revenue down?"

**Business Question**: "Why did our revenue decrease in the last quarter?"

**Expected Traversal Path** (6 hops):
```
"revenue" (glossary term)
    ↓ DEFINES
metric_mrr (dbt metric)
    ↓ MATERIALIZES
fct_revenue (dbt mart)
    ↓ DERIVES_FROM
int_daily_rev (dbt intermediate)
    ↓ DERIVES_FROM
stg_payments (dbt staging)
    ↓ TRANSFORMS
raw_payments (BigQuery)
```

**Extended Path for Root Cause** (8 hops):
```
... raw_payments
    ↓ CORRELATES_WITH (discovered from usage)
tbl_sub_evt (subscription events)
    ↓ JOINS_WITH
raw_subscriptions
    ↓ CORRELATES_WITH
raw_tickets (support tickets)
```

**Alternative Path**:
```
"revenue" → fct_orders → stg_orders → raw_orders
```
This path is valid but misses subscription revenue.

**Red Herring**:
- `dm_ltv_calc_v2` contains revenue-related columns but is deprecated

**Expected SQL**:
```sql
SELECT
    DATE_TRUNC(payment_date, QUARTER) as quarter,
    SUM(amount) as total_revenue,
    COUNT(*) as payment_count
FROM `project.demo_raw.raw_payments` p
LEFT JOIN `project.demo_raw.tbl_sub_evt` se
    ON p.subscription_id = se.subscription_id
    AND se.event_type = 'cancellation'
WHERE payment_date >= DATE_SUB(CURRENT_DATE(), INTERVAL 2 QUARTER)
GROUP BY quarter
ORDER BY quarter
```

---

### 4.2 Scenario 2: "Who are our best customers?"

**Business Question**: "Who are our best customers by lifetime value?"

**Expected Traversal Path** (7 hops):
```
"customer lifetime value" (glossary term)
    ↓ DEFINES
metric_ltv (dbt metric)
    ↓ MATERIALIZES
dim_customers (dbt mart)
    ↓ DERIVES_FROM
int_cust_ltv (dbt intermediate)
    ↓ DERIVES_FROM
stg_orders (dbt staging)
    ↓ JOINS_WITH
stg_customers (dbt staging)
    ↓ TRANSFORMS
raw_customers (BigQuery)
```

**Hidden Connection** (requires segment):
```
... dim_customers
    ↓ JOINS_VIA
xref_cust_seg (bridge table)
    ↓ JOINS_WITH
lkp_segments
```
Path to understand customer segment distribution.

**Red Herring**:
- `tmp_cust_bkup` has similar columns but outdated data
- `dm_ltv_calc_v2` appears to have LTV but uses old formula

**Expected SQL**:
```sql
SELECT
    c.customer_id,
    c.name,
    c.email,
    seg.segment_name,
    COALESCE(SUM(o.total_amount), 0) as lifetime_value
FROM `project.demo_raw.raw_customers` c
LEFT JOIN `project.demo_raw.xref_cust_seg` xcs
    ON c.customer_id = xcs.customer_id
LEFT JOIN `project.demo_raw.lkp_segments` seg
    ON xcs.segment_id = seg.segment_id
LEFT JOIN `project.demo_raw.raw_orders` o
    ON c.customer_id = o.customer_id
GROUP BY c.customer_id, c.name, c.email, seg.segment_name
ORDER BY lifetime_value DESC
LIMIT 100
```

---

### 4.3 Scenario 3: "What data do I need for churn prediction?"

**Business Question**: "What data should I use to build a churn prediction model?"

**Expected Traversal Path** (8 hops - complex multi-source):
```
"churn" (glossary term)
    ↓ DEFINES
metric_churn (dbt metric)
    ↓ MATERIALIZES
dim_customers (dbt mart) -- has is_churned flag
    ↓ DERIVES_FROM
int_cust_health (dbt intermediate) -- health score calculation
    ↓ DERIVES_FROM (multiple sources)
stg_subscriptions
    ↓ TRANSFORMS
raw_subscriptions + tbl_sub_evt (joined)
    ↓ CORRELATES_WITH
raw_tickets + tbl_ticket_ev (support correlation)
    ↓ CORRELATES_WITH
raw_nps_responses (satisfaction correlation)
```

**Key Insight**: This scenario requires multiple source tables to be correlated.

**Tables Needed** (discovered through traversal):
1. `raw_subscriptions` - subscription status
2. `tbl_sub_evt` - cancellation events
3. `raw_tickets` - support interaction history
4. `raw_nps_responses` - satisfaction scores
5. `raw_orders` - purchase frequency
6. `raw_payments` - payment behavior

**Expected Context Output**:
```json
{
  "recommended_tables": [
    {"name": "raw_subscriptions", "relevance": 0.95},
    {"name": "tbl_sub_evt", "relevance": 0.92},
    {"name": "raw_tickets", "relevance": 0.85},
    {"name": "raw_nps_responses", "relevance": 0.82},
    {"name": "raw_orders", "relevance": 0.75}
  ],
  "join_paths": [
    {
      "tables": ["raw_subscriptions", "tbl_sub_evt"],
      "condition": "subscription_id",
      "strength": 0.95
    },
    {
      "tables": ["raw_subscriptions", "raw_customers", "raw_tickets"],
      "condition": "customer_id",
      "strength": 0.80
    }
  ]
}
```

---

### 4.4 Scenario 4: "Which products should we promote?"

**Business Question**: "Which products should we promote for the holiday season?"

**Expected Traversal Path** (6 hops):
```
"product performance" (glossary term)
    ↓ DEFINES
dim_products (dbt mart)
    ↓ DERIVES_FROM
int_prod_perf (dbt intermediate) -- performance aggregations
    ↓ DERIVES_FROM
stg_order_items (dbt staging)
    ↓ TRANSFORMS
raw_order_items (BigQuery)
    ↓ JOINS_VIA
xref_p2c (product-category bridge)
    ↓ JOINS_WITH
lkp_categories
```

**Hidden Insight Path**:
```
... lkp_categories
    ↓ CORRELATES_WITH (seasonal patterns)
raw_orders (date dimension)
```

**Red Herring**:
- `raw_products` has basic info but not performance metrics
- Must traverse through order_items for actual sales data

---

### 4.5 Scenario 5: "How is customer satisfaction trending?"

**Business Question**: "How has our NPS changed over the past year?"

**Expected Traversal Path** (5 hops):
```
"NPS" (glossary term)
    ↓ DEFINES
metric_nps (dbt metric)
    ↓ MATERIALIZES
int_cust_health (dbt intermediate)
    ↓ DERIVES_FROM
stg_nps_responses (dbt staging)
    ↓ TRANSFORMS
raw_nps_responses (BigQuery)
```

**Extended Path for Correlation**:
```
... raw_nps_responses
    ↓ CORRELATES_WITH (discovered)
raw_tickets (support ticket correlation)
    ↓ JOINS_VIA
tbl_ticket_ev (resolution time affects NPS)
```

---

## 5. BigQuery Schema DDL

### 5.1 Raw Transactional Tables

```sql
-- raw_customers
CREATE TABLE demo_raw.raw_customers (
    customer_id STRING NOT NULL,
    email STRING,
    name STRING,
    created_at TIMESTAMP,
    country_code STRING,
    is_active BOOL,
    source STRING, -- 'web', 'mobile', 'referral'
    _loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
OPTIONS (
    description = 'Customer master data. Contains all registered customers.',
    labels = [("layer", "physical"), ("domain", "customer")]
);

-- raw_orders
CREATE TABLE demo_raw.raw_orders (
    order_id STRING NOT NULL,
    customer_id STRING,
    order_date TIMESTAMP,
    total_amount NUMERIC,
    currency STRING DEFAULT 'USD',
    status STRING, -- 'pending', 'completed', 'refunded', 'cancelled'
    channel STRING, -- 'web', 'mobile', 'pos'
    _loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
OPTIONS (
    description = 'Order header records. One row per order.',
    labels = [("layer", "physical"), ("domain", "orders")]
);

-- raw_order_items
CREATE TABLE demo_raw.raw_order_items (
    order_item_id STRING NOT NULL,
    order_id STRING NOT NULL,
    product_id STRING NOT NULL,
    quantity INT64,
    unit_price NUMERIC,
    discount_amount NUMERIC DEFAULT 0,
    _loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
OPTIONS (
    description = 'Order line items. Multiple rows per order.',
    labels = [("layer", "physical"), ("domain", "orders")]
);

-- raw_products
CREATE TABLE demo_raw.raw_products (
    product_id STRING NOT NULL,
    name STRING,
    description STRING,
    price NUMERIC,
    cost NUMERIC,
    sku STRING,
    is_active BOOL DEFAULT TRUE,
    created_at TIMESTAMP,
    _loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
OPTIONS (
    description = 'Product catalog. Master list of all products.',
    labels = [("layer", "physical"), ("domain", "product")]
);

-- raw_payments
CREATE TABLE demo_raw.raw_payments (
    payment_id STRING NOT NULL,
    order_id STRING,
    subscription_id STRING, -- NULL for one-time orders
    amount NUMERIC,
    currency STRING DEFAULT 'USD',
    payment_method STRING, -- 'card', 'paypal', 'bank'
    payment_date TIMESTAMP,
    status STRING, -- 'success', 'failed', 'refunded'
    _loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
OPTIONS (
    description = 'Payment transactions. Includes both order and subscription payments.',
    labels = [("layer", "physical"), ("domain", "finance")]
);
```

### 5.2 Subscription Tables (with non-obvious naming)

```sql
-- raw_subscriptions
CREATE TABLE demo_raw.raw_subscriptions (
    subscription_id STRING NOT NULL,
    customer_id STRING NOT NULL,
    plan_id STRING NOT NULL,
    status STRING, -- 'active', 'paused', 'cancelled', 'expired'
    started_at TIMESTAMP,
    current_period_start TIMESTAMP,
    current_period_end TIMESTAMP,
    cancelled_at TIMESTAMP,
    _loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
OPTIONS (
    description = 'Active and historical subscriptions.',
    labels = [("layer", "physical"), ("domain", "subscription")]
);

-- tbl_sub_evt (NON-OBVIOUS NAMING)
CREATE TABLE demo_raw.tbl_sub_evt (
    event_id STRING NOT NULL,
    subscription_id STRING NOT NULL,
    event_type STRING, -- 'created', 'activated', 'paused', 'resumed', 'cancelled', 'expired'
    event_timestamp TIMESTAMP,
    reason STRING, -- for cancellations: 'price', 'unused', 'competitor', 'support'
    _loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
OPTIONS (
    description = 'Subscription lifecycle events. Critical for churn analysis.',
    labels = [("layer", "physical"), ("domain", "subscription"), ("naming", "abbreviated")]
);

-- raw_plans
CREATE TABLE demo_raw.raw_plans (
    plan_id STRING NOT NULL,
    name STRING,
    price_monthly NUMERIC,
    price_annual NUMERIC,
    features ARRAY<STRING>,
    is_active BOOL DEFAULT TRUE,
    _loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
OPTIONS (
    description = 'Subscription plan definitions.',
    labels = [("layer", "physical"), ("domain", "subscription")]
);
```

### 5.3 Support Tables (with non-obvious naming)

```sql
-- raw_tickets
CREATE TABLE demo_raw.raw_tickets (
    ticket_id STRING NOT NULL,
    customer_id STRING NOT NULL,
    subject STRING,
    category STRING, -- 'billing', 'technical', 'general', 'cancellation'
    priority STRING, -- 'low', 'medium', 'high', 'urgent'
    status STRING, -- 'open', 'pending', 'resolved', 'closed'
    created_at TIMESTAMP,
    resolved_at TIMESTAMP,
    satisfaction_rating INT64, -- 1-5
    _loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
OPTIONS (
    description = 'Customer support tickets.',
    labels = [("layer", "physical"), ("domain", "support")]
);

-- tbl_ticket_ev (NON-OBVIOUS NAMING)
CREATE TABLE demo_raw.tbl_ticket_ev (
    event_id STRING NOT NULL,
    ticket_id STRING NOT NULL,
    event_type STRING, -- 'created', 'assigned', 'updated', 'resolved', 'reopened'
    event_timestamp TIMESTAMP,
    agent_id STRING,
    notes STRING,
    _loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
OPTIONS (
    description = 'Ticket event log. Tracks full ticket lifecycle.',
    labels = [("layer", "physical"), ("domain", "support"), ("naming", "abbreviated")]
);

-- raw_nps_responses
CREATE TABLE demo_raw.raw_nps_responses (
    response_id STRING NOT NULL,
    customer_id STRING NOT NULL,
    score INT64, -- 0-10
    feedback STRING,
    survey_date TIMESTAMP,
    _loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
OPTIONS (
    description = 'NPS survey responses. Score 0-10.',
    labels = [("layer", "physical"), ("domain", "support")]
);
```

### 5.4 Bridge/Crossref Tables (NON-OBVIOUS NAMING)

```sql
-- xref_p2c (product to category)
CREATE TABLE demo_raw.xref_p2c (
    product_id STRING NOT NULL,
    category_id STRING NOT NULL,
    is_primary BOOL DEFAULT FALSE,
    _loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
OPTIONS (
    description = 'Product to category mapping. Products can have multiple categories.',
    labels = [("layer", "physical"), ("domain", "product"), ("naming", "abbreviated")]
);

-- xref_cust_seg (customer to segment)
CREATE TABLE demo_raw.xref_cust_seg (
    customer_id STRING NOT NULL,
    segment_id STRING NOT NULL,
    assigned_at TIMESTAMP,
    confidence_score FLOAT64, -- ML model confidence
    _loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
OPTIONS (
    description = 'Customer segment assignments. Updated by ML pipeline.',
    labels = [("layer", "physical"), ("domain", "customer"), ("naming", "abbreviated")]
);

-- xref_sub_plan (subscription plan changes)
CREATE TABLE demo_raw.xref_sub_plan (
    subscription_id STRING NOT NULL,
    plan_id STRING NOT NULL,
    effective_from TIMESTAMP,
    effective_to TIMESTAMP,
    change_reason STRING, -- 'upgrade', 'downgrade', 'initial'
    _loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
OPTIONS (
    description = 'Subscription plan history. Tracks upgrades/downgrades.',
    labels = [("layer", "physical"), ("domain", "subscription"), ("naming", "abbreviated")]
);
```

### 5.5 Lookup Tables

```sql
-- lkp_categories
CREATE TABLE demo_raw.lkp_categories (
    category_id STRING NOT NULL,
    name STRING,
    parent_category_id STRING, -- hierarchical
    level INT64, -- 1=top, 2=mid, 3=leaf
    _loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
OPTIONS (
    description = 'Product category hierarchy.',
    labels = [("layer", "physical"), ("domain", "product")]
);

-- lkp_countries
CREATE TABLE demo_raw.lkp_countries (
    country_code STRING NOT NULL,
    country_name STRING,
    region STRING,
    currency STRING,
    _loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
OPTIONS (
    description = 'Country reference data.',
    labels = [("layer", "physical"), ("domain", "reference")]
);

-- lkp_segments
CREATE TABLE demo_raw.lkp_segments (
    segment_id STRING NOT NULL,
    segment_name STRING,
    description STRING,
    criteria STRING, -- JSON of segment rules
    _loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
OPTIONS (
    description = 'Customer segment definitions.',
    labels = [("layer", "physical"), ("domain", "customer")]
);
```

### 5.6 Red Herring Tables (Deprecated/Internal)

```sql
-- dm_ltv_calc_v2 (RED HERRING - deprecated calculation)
CREATE TABLE demo_raw.dm_ltv_calc_v2 (
    customer_id STRING NOT NULL,
    calculated_ltv NUMERIC,
    calculation_date DATE,
    formula_version STRING DEFAULT 'v2_deprecated',
    _loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
OPTIONS (
    description = 'DEPRECATED: Old LTV calculation. Use int_cust_ltv instead.',
    labels = [("layer", "physical"), ("status", "deprecated"), ("warning", "do_not_use")]
);

-- tmp_cust_bkup (RED HERRING - backup table)
CREATE TABLE demo_raw.tmp_cust_bkup (
    customer_id STRING NOT NULL,
    email STRING,
    name STRING,
    backup_date DATE,
    _loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
OPTIONS (
    description = 'INTERNAL: Customer backup from 2024-06. Not for analysis.',
    labels = [("layer", "physical"), ("status", "internal"), ("warning", "backup_only")]
);

-- raw_customers_archive (RED HERRING - archived data)
CREATE TABLE demo_raw.raw_customers_archive (
    customer_id STRING NOT NULL,
    email STRING,
    name STRING,
    archived_at TIMESTAMP,
    _loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
OPTIONS (
    description = 'Archived customers (deleted accounts). Historical only.',
    labels = [("layer", "physical"), ("status", "archived")]
);
```

---

## 6. dbt Model Structure

### 6.1 Project Structure

```
demo/analytics/
├── dbt_project.yml
├── packages.yml
├── models/
│   ├── staging/
│   │   ├── _stg_sources.yml          # Source definitions
│   │   ├── _stg_schema.yml           # Model docs
│   │   ├── stg_customers.sql
│   │   ├── stg_customer_attributes.sql
│   │   ├── stg_orders.sql
│   │   ├── stg_order_items.sql
│   │   ├── stg_products.sql
│   │   ├── stg_categories.sql
│   │   ├── stg_payments.sql
│   │   ├── stg_subscriptions.sql
│   │   ├── stg_subscription_events.sql  # From tbl_sub_evt
│   │   ├── stg_tickets.sql
│   │   ├── stg_ticket_events.sql        # From tbl_ticket_ev
│   │   └── stg_nps_responses.sql
│   │
│   ├── intermediate/
│   │   ├── _int_schema.yml
│   │   ├── int_customer_ltv.sql
│   │   ├── int_customer_health.sql
│   │   ├── int_product_category.sql     # Uses xref_p2c
│   │   ├── int_product_performance.sql
│   │   ├── int_order_aggregates.sql
│   │   ├── int_refunds.sql
│   │   ├── int_daily_revenue.sql
│   │   └── int_subscription_mrr.sql
│   │
│   └── marts/
│       ├── core/
│       │   ├── _core_schema.yml
│       │   ├── dim_customers.sql
│       │   ├── dim_products.sql
│       │   ├── dim_dates.sql
│       │   └── fct_orders.sql
│       │
│       └── finance/
│           ├── _finance_schema.yml
│           ├── fct_revenue.sql
│           ├── fct_mrr.sql
│           └── fct_churn.sql
│
├── metrics/
│   └── _metrics.yml
│
├── tests/
│   └── generic/
│       └── test_customer_ltv_positive.sql
│
├── macros/
│   └── generate_schema_name.sql
│
└── seeds/
    ├── seed_date_dim.csv
    └── seed_country_codes.csv
```

### 6.2 Key dbt Models

#### int_customer_ltv.sql (Intermediate)
```sql
{{
    config(
        materialized='table',
        description='Customer lifetime value calculation. Aggregates all revenue sources.',
        tags=['finance', 'ltv']
    )
}}

WITH order_revenue AS (
    SELECT
        customer_id,
        SUM(total_amount) as order_ltv,
        COUNT(DISTINCT order_id) as order_count,
        MIN(order_date) as first_order_date,
        MAX(order_date) as last_order_date
    FROM {{ ref('stg_orders') }}
    WHERE status = 'completed'
    GROUP BY customer_id
),

subscription_revenue AS (
    SELECT
        s.customer_id,
        SUM(p.amount) as subscription_ltv,
        COUNT(DISTINCT s.subscription_id) as subscription_count
    FROM {{ ref('stg_subscriptions') }} s
    LEFT JOIN {{ ref('stg_payments') }} p
        ON s.subscription_id = p.subscription_id
    WHERE p.status = 'success'
    GROUP BY s.customer_id
)

SELECT
    COALESCE(o.customer_id, s.customer_id) as customer_id,
    COALESCE(o.order_ltv, 0) + COALESCE(s.subscription_ltv, 0) as total_ltv,
    o.order_ltv,
    s.subscription_ltv,
    o.order_count,
    s.subscription_count,
    o.first_order_date,
    o.last_order_date
FROM order_revenue o
FULL OUTER JOIN subscription_revenue s
    ON o.customer_id = s.customer_id
```

#### int_customer_health.sql (Intermediate)
```sql
{{
    config(
        materialized='table',
        description='Customer health score combining multiple signals.',
        tags=['customer', 'health', 'churn']
    )
}}

WITH nps_latest AS (
    SELECT
        customer_id,
        score as nps_score,
        ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY survey_date DESC) as rn
    FROM {{ ref('stg_nps_responses') }}
),

ticket_stats AS (
    SELECT
        customer_id,
        COUNT(*) as ticket_count_90d,
        AVG(CASE WHEN satisfaction_rating IS NOT NULL THEN satisfaction_rating END) as avg_satisfaction
    FROM {{ ref('stg_tickets') }}
    WHERE created_at >= DATE_SUB(CURRENT_DATE(), INTERVAL 90 DAY)
    GROUP BY customer_id
),

subscription_status AS (
    SELECT
        customer_id,
        MAX(CASE WHEN status = 'active' THEN 1 ELSE 0 END) as has_active_subscription,
        MAX(CASE WHEN event_type = 'cancelled' AND event_timestamp >= DATE_SUB(CURRENT_TIMESTAMP(), INTERVAL 90 DAY) THEN 1 ELSE 0 END) as recent_cancellation
    FROM {{ ref('stg_subscriptions') }} s
    LEFT JOIN {{ ref('stg_subscription_events') }} e USING (subscription_id)
    GROUP BY customer_id
)

SELECT
    c.customer_id,
    n.nps_score,
    t.ticket_count_90d,
    t.avg_satisfaction,
    s.has_active_subscription,
    s.recent_cancellation,
    -- Health score: weighted combination
    ROUND(
        COALESCE(n.nps_score / 10.0 * 0.3, 0.5) +  -- NPS (30%)
        COALESCE(t.avg_satisfaction / 5.0 * 0.3, 0.5) +  -- Support satisfaction (30%)
        CASE WHEN COALESCE(t.ticket_count_90d, 0) > 5 THEN 0 ELSE 0.2 END +  -- Low ticket count (20%)
        CASE WHEN s.has_active_subscription = 1 THEN 0.2 ELSE 0 END  -- Active subscription (20%)
    , 2) as health_score
FROM {{ ref('stg_customers') }} c
LEFT JOIN nps_latest n ON c.customer_id = n.customer_id AND n.rn = 1
LEFT JOIN ticket_stats t ON c.customer_id = t.customer_id
LEFT JOIN subscription_status s ON c.customer_id = s.customer_id
```

---

## 7. Data Generation

### 7.1 Data Generator Script Structure

```python
# demo/scripts/demo/data/generate_complex_demo.py

"""
Generate complex demo data for ContextEngine.

Features:
- Realistic data distributions
- Correlated events (churn → cancellation → support tickets)
- Seasonal patterns in orders
- Customer journey coherence
"""

import random
from datetime import datetime, timedelta
from faker import Faker
from google.cloud import bigquery
import uuid

fake = Faker()

class ComplexDemoDataGenerator:
    """Generate interconnected demo data."""

    def __init__(self, project_id: str, dataset: str = "demo_raw"):
        self.project_id = project_id
        self.dataset = dataset
        self.client = bigquery.Client(project=project_id)

        # Correlation parameters
        self.churn_rate = 0.15
        self.support_ticket_rate = 0.3
        self.nps_response_rate = 0.2

    def generate_all(self, customer_count: int = 50000):
        """Generate all tables with correlations."""
        print("Generating customers...")
        customers = self._generate_customers(customer_count)

        print("Generating products and categories...")
        products, categories = self._generate_products()

        print("Generating orders (with seasonality)...")
        orders, order_items = self._generate_orders(customers, products)

        print("Generating subscriptions (with churn patterns)...")
        subscriptions, sub_events, plans = self._generate_subscriptions(customers)

        print("Generating support tickets (correlated with churn)...")
        tickets, ticket_events = self._generate_tickets(customers, subscriptions)

        print("Generating NPS responses (correlated with support)...")
        nps_responses = self._generate_nps(customers, tickets)

        print("Generating payments...")
        payments = self._generate_payments(orders, subscriptions)

        print("Generating bridge tables...")
        self._generate_bridge_tables(customers, products, categories, subscriptions, plans)

        print("Generating red herring tables...")
        self._generate_red_herrings(customers)

        print("Done!")

    def _generate_customers(self, count: int) -> list:
        """Generate customer records."""
        customers = []
        for i in range(count):
            created_at = fake.date_time_between(start_date="-3y", end_date="now")
            customers.append({
                "customer_id": str(uuid.uuid4()),
                "email": fake.email(),
                "name": fake.name(),
                "created_at": created_at,
                "country_code": random.choice(["US", "UK", "DE", "FR", "CA", "AU"]),
                "is_active": random.random() > self.churn_rate,
                "source": random.choice(["web", "mobile", "referral"])
            })
        return customers

    # ... additional generation methods
```

---

## 8. Testing Strategy

### 8.1 Path Validation Tests

```python
# tests/demo/test_demo_scenarios.py

import pytest
from knowledge_extraction.pathfinder import PathFinderEngine

class TestDemoScenarios:
    """Validate demo scenarios produce expected paths."""

    @pytest.fixture
    def path_finder(self, neo4j_adapter):
        return PathFinderEngine(neo4j_adapter)

    async def test_scenario_1_revenue_path(self, path_finder):
        """Revenue analysis should find path through payments."""
        paths = await path_finder.find_paths(
            from_entity="glossary:revenue",
            to_entity="table:raw_payments",
            max_hops=10
        )

        assert len(paths) >= 1
        assert any(
            "fct_revenue" in p.path_string and
            "int_daily_rev" in p.path_string
            for p in paths
        )

    async def test_scenario_2_customer_ltv_path(self, path_finder):
        """Customer LTV should traverse through intermediate model."""
        paths = await path_finder.find_paths(
            from_entity="glossary:customer_lifetime_value",
            to_entity="table:raw_customers",
            max_hops=10
        )

        assert len(paths) >= 1
        # Should go through int_cust_ltv
        best_path = paths[0]
        assert "int_cust_ltv" in best_path.path_string or "int_customer_ltv" in best_path.path_string

    async def test_scenario_3_churn_multi_source(self, path_finder):
        """Churn analysis should discover multiple data sources."""
        reachable = await path_finder.get_reachable_entities(
            from_entity="glossary:churn",
            max_hops=8,
            entity_types=["BigQueryTable"]
        )

        # Should find multiple sources
        table_names = [e.name for e in reachable]
        assert "raw_subscriptions" in table_names
        assert "tbl_sub_evt" in table_names
        assert "raw_tickets" in table_names

    async def test_red_herring_not_recommended(self, path_finder, context_generator):
        """Deprecated tables should not be recommended."""
        context = await context_generator.generate("Calculate customer LTV")

        recommended_tables = [t["name"] for t in context.recommended_tables]

        # Red herrings should NOT appear
        assert "dm_ltv_calc_v2" not in recommended_tables
        assert "tmp_cust_bkup" not in recommended_tables
```

---

## 9. File Structure

```
demo/scripts/demo/data/
├── __init__.py
├── generate_complex_demo.py      # Main generator
├── config.yaml                   # Generation parameters
├── sql/
│   ├── create_tables.sql         # DDL for all tables
│   ├── create_views.sql          # Any helper views
│   └── seed_lookup.sql           # Seed data for lookups
├── generators/
│   ├── __init__.py
│   ├── customers.py
│   ├── orders.py
│   ├── subscriptions.py
│   ├── support.py
│   └── correlations.py           # Cross-domain correlations
└── README.md

demo/analytics/                   # dbt project
├── dbt_project.yml
├── models/
│   ├── staging/                  # 13 staging models
│   ├── intermediate/             # 9 intermediate models
│   └── marts/                    # 7 mart models
├── metrics/
├── tests/
└── README.md

tests/demo/
├── test_demo_scenarios.py        # Path validation tests
├── test_data_quality.py          # Data generation tests
└── conftest.py
```

---

## 10. Success Criteria

| Metric | Target |
|--------|--------|
| Total BigQuery tables | 18+ |
| Bridge/crossref tables | 3+ |
| Non-obvious named tables | 6+ (20%) |
| Demo scenarios validated | 5 |
| Average path length | 5-7 hops |
| Red herring tables | 3+ |
| dbt models | 29+ |
| Data generation time | < 30 minutes |

---

## 11. Implementation Plan

### Phase 1: BigQuery Schema (8 hours)
- [ ] Create all DDL statements
- [ ] Set up datasets
- [ ] Add table/column descriptions
- [ ] Add labels for layer classification

### Phase 2: Data Generator (10 hours)
- [ ] Implement base generators
- [ ] Add correlation logic
- [ ] Add seasonality patterns
- [ ] Test data quality

### Phase 3: dbt Project (6 hours)
- [ ] Create staging models
- [ ] Create intermediate models
- [ ] Create mart models
- [ ] Add documentation

### Phase 4: Testing & Validation (4 hours)
- [ ] Validate demo scenarios
- [ ] Test path discovery
- [ ] Verify red herring exclusion
- [ ] Performance testing

---

**Document Status**: Ready for Implementation
**Author**: Claude Code
**Created**: 2026-01-11
