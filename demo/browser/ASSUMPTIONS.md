# Demo Data Model Assumptions

This document details the data model assumptions that all Context Engine demos depend on.

## Business Domain

All demos simulate a **SaaS B2B (Business-to-Business Software-as-a-Service)** company with:

- Subscription-based revenue model
- Multiple customer segments (SMB, Enterprise, Startup)
- Product usage tracking
- Customer support operations
- Multi-role analytics (Finance, Sales, Product, Operations)

## Core Data Model

### Entity-Relationship Diagram

```
                     ┌─────────────────┐
                     │    products     │
                     │ ─────────────── │
                     │ product_id (PK) │
                     │ name            │
                     │ category        │
                     │ price           │
                     │ cost            │
                     │ margin_percent  │
                     └────────┬────────┘
                              │
                              │ 1:M
                              ▼
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   customers     │    │     orders      │    │  subscriptions  │
│ ─────────────── │    │ ─────────────── │    │ ─────────────── │
│ customer_id(PK) │◄───│ customer_id(FK) │    │ customer_id(FK) │
│ email (PII)     │    │ order_id (PK)   │    │subscription_id  │
│ name (PII)      │    │ product_id (FK) │    │ mrr             │
│ segment         │    │ gross_amount    │    │ arr             │
│ industry        │    │ net_amount      │    │ plan_name       │
│ region          │    │ order_date      │    │ status          │
│ lifetime_value  │    │ status          │    │ start_date      │
└────────┬────────┘    └─────────────────┘    └─────────────────┘
         │                                              │
         │ 1:M                                          │
         ▼                                              ▼
┌─────────────────┐                          ┌─────────────────┐
│  user_activity  │                          │ support_tickets │
│ ─────────────── │                          │ ─────────────── │
│ event_id (PK)   │                          │ ticket_id (PK)  │
│ customer_id(FK) │                          │ customer_id(FK) │
│ user_id         │                          │ priority        │
│ event_type      │                          │ status          │
│ feature_name    │                          │ csat_score      │
│ event_timestamp │                          │ created_at      │
│ (2.4M rows!)    │                          │ resolved_at     │
└─────────────────┘                          └─────────────────┘
```

## Table Specifications

### customers

| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| customer_id | STRING | PK | Format: `cust_XXX` |
| email | STRING | PII | Used for PII detection demos |
| name | STRING | PII | Used for PII detection demos |
| segment | STRING | - | Values: SMB, Enterprise, Startup |
| industry | STRING | - | Values: Tech, Finance, Healthcare, Retail |
| region | STRING | - | Values: NA, EMEA, APAC, LATAM |
| acquisition_date | DATE | - | Customer since date |
| acquisition_channel | STRING | - | Values: Organic, Paid, Referral, Partner |
| lifetime_value | FLOAT64 | - | Calculated CLV |
| created_at | TIMESTAMP | - | Record creation |

**Demo Assumptions:**
- ~15,420 customer records
- 4 hours freshness (updated regularly)
- 95% quality score
- 342 queries/week (popular table)

### orders

| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| order_id | STRING | PK | Format: `ord_XXX` |
| customer_id | STRING | FK → customers | |
| product_id | STRING | FK → products | |
| order_date | DATE | - | Transaction date |
| gross_amount | FLOAT64 | - | Before discounts |
| discount_amount | FLOAT64 | - | Discount applied |
| net_amount | FLOAT64 | - | After discounts |
| status | STRING | - | pending/completed/cancelled |
| quantity | INT64 | - | Units ordered |
| created_at | TIMESTAMP | - | Record creation |

**Demo Assumptions:**
- ~128,750 order records
- 1 hour freshness (near real-time)
- 98% quality score
- 891 queries/week (most queried)

### subscriptions

| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| subscription_id | STRING | PK | Format: `sub_XXX` |
| customer_id | STRING | FK → customers | |
| plan_name | STRING | - | Free/Pro/Enterprise |
| mrr | FLOAT64 | - | Monthly Recurring Revenue |
| arr | FLOAT64 | - | Annual Recurring Revenue (MRR × 12) |
| start_date | DATE | - | Subscription start |
| end_date | DATE | Nullable | NULL if active |
| status | STRING | - | active/churned/paused |
| billing_cycle | STRING | - | monthly/annual |

**Demo Assumptions:**
- ~8,420 subscription records
- 6 hours freshness
- 96% quality score
- 423 queries/week
- Key table for SaaS metrics

### user_activity

| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| event_id | STRING | PK | Format: `evt_XXX` |
| user_id | STRING | - | Individual user |
| customer_id | STRING | FK → customers | Parent organization |
| event_type | STRING | - | login/feature_use/etc |
| event_timestamp | TIMESTAMP | - | When event occurred |
| feature_name | STRING | - | Feature being used |
| session_id | STRING | - | Session identifier |
| duration_seconds | INT64 | - | Duration of activity |

**Demo Assumptions:**
- ~2,450,000 records (LARGE TABLE)
- 30 minutes freshness (streaming-like)
- 92% quality score
- 267 queries/week
- **Performance warnings triggered due to size**

### support_tickets

| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| ticket_id | STRING | PK | Format: `tkt_XXX` |
| customer_id | STRING | FK → customers | |
| subject | STRING | - | Ticket subject |
| priority | STRING | - | low/medium/high/urgent |
| status | STRING | - | open/in_progress/resolved |
| created_at | TIMESTAMP | - | Ticket creation |
| resolved_at | TIMESTAMP | Nullable | Resolution time |
| first_response_minutes | INT64 | - | Time to first response |
| csat_score | INT64 | - | 1-5 satisfaction rating |

**Demo Assumptions:**
- ~45,200 ticket records
- 2 hours freshness
- 94% quality score
- 189 queries/week

### products

| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| product_id | STRING | PK | Format: `prod_XXX` |
| name | STRING | - | Product name |
| category | STRING | - | Product category |
| subcategory | STRING | - | Product subcategory |
| price | FLOAT64 | - | List price |
| cost | FLOAT64 | - | Unit cost |
| margin_percent | FLOAT64 | - | Gross margin % |
| is_active | BOOLEAN | - | Currently sold |

**Demo Assumptions:**
- ~1,250 product records
- 24 hours freshness (catalog updates)
- 99% quality score
- 156 queries/week

## Foreign Key Relationships

| Relationship | Confidence | Join Type | Notes |
|--------------|------------|-----------|-------|
| orders.customer_id → customers.customer_id | 99% | INNER | Primary relationship |
| orders.product_id → products.product_id | 99% | INNER | Product lookup |
| subscriptions.customer_id → customers.customer_id | 99% | INNER | Subscription ownership |
| user_activity.customer_id → customers.customer_id | 95% | LEFT | May have orphan events |
| support_tickets.customer_id → customers.customer_id | 98% | INNER | Support relationship |

## dbt Transformation Layer

The demos assume a dbt project with these models:

### Staging Layer
| Model | Materialization | Source |
|-------|----------------|--------|
| stg_customers | view | customers |
| stg_orders | view | orders |

### Mart Layer
| Model | Materialization | Upstream |
|-------|----------------|----------|
| dim_customers | table | stg_customers + subscriptions |
| fct_revenue | table | stg_orders + stg_customers |
| fct_arr | table | subscriptions + dim_customers |

## Semantic Layer Metrics

| Metric | Type | Expression | Filter |
|--------|------|------------|--------|
| Total Revenue | SUM | `SUM(net_amount)` | `status = 'completed'` |
| ARR | SUM | `SUM(arr)` | `status = 'active'` |
| Customer Count | COUNT_DISTINCT | `COUNT(DISTINCT customer_id)` | None |
| Avg Order Value | AVERAGE | `AVG(net_amount)` | `status = 'completed'` |

## Business Glossary Assumptions

### Ambiguous Term: "revenue"

| Interpretation | Used By | Table.Column | SQL Expression |
|----------------|---------|--------------|----------------|
| Gross Revenue | - | orders.gross_amount | `SUM(gross_amount)` |
| Net Revenue | - | orders.net_amount | `SUM(net_amount)` |
| Recognized Revenue | Finance | fct_revenue.recognized_amount | `SUM(recognized_amount)` |
| ARR | Sales | subscriptions.arr | `SUM(arr)` |
| MRR | Sales | subscriptions.mrr | `SUM(mrr)` |

### Ambiguous Term: "customer"

| Interpretation | Used By | Table.Column | SQL Expression |
|----------------|---------|--------------|----------------|
| Billing Account | Finance, Ops | customers.customer_id | `COUNT(DISTINCT customer_id)` |
| Organization | Sales | customers.customer_id | `COUNT(DISTINCT customer_id)` |
| User | Product | user_activity.user_id | `COUNT(DISTINCT user_id)` |
| Active Subscriber | Sales, Finance | subscriptions.customer_id | `COUNT(DISTINCT CASE WHEN status='active' THEN customer_id END)` |

### Ambiguous Term: "active"

| Interpretation | Used By | Table | SQL Expression |
|----------------|---------|-------|----------------|
| Has Active Subscription | Sales, Finance | subscriptions | `status = 'active'` |
| Recent Login (30d) | Product | user_activity | `MAX(event_timestamp) >= CURRENT_DATE - 30` |
| Recent Purchase (90d) | Sales | orders | `MAX(order_date) >= CURRENT_DATE - 90` |

## Role Assumptions

### Finance Role
- **Focus:** GAAP compliance, reporting accuracy
- **Default "revenue":** Recognized Revenue
- **Default "customer":** Billing Account
- **Preferred metrics:** ARR, MRR, gross_margin, net_margin, burn_rate
- **Time period:** Fiscal quarter

### Sales Role
- **Focus:** Pipeline, bookings, territory performance
- **Default "revenue":** ARR
- **Default "customer":** Organization
- **Preferred metrics:** ARR, bookings, pipeline, win_rate, ACV
- **Time period:** Calendar quarter

### Product Role
- **Focus:** Usage, engagement, feature adoption
- **Default "customer":** User
- **Default "active":** Recent Login (30 days)
- **Preferred metrics:** DAU, MAU, retention, feature_adoption
- **Time period:** Week

### Operations Role
- **Focus:** Support efficiency, customer satisfaction
- **Default "customer":** Billing Account
- **Preferred metrics:** CSAT, NPS, resolution_time, ticket_volume
- **Time period:** Month

## Performance Assumptions

### Query Thresholds
| Table | Row Threshold | Warning Triggered |
|-------|--------------|-------------------|
| user_activity | >100,000 rows | "Large table scan detected" |
| orders | >50,000 rows | "Consider adding date filter" |
| support_tickets | >10,000 rows | "Consider filtering by status" |

### PII Detection
| Table | PII Columns | Action |
|-------|-------------|--------|
| customers | email, name | Warning with mask suggestion |

### Suggested Fix for PII
```sql
-- Instead of: SELECT email FROM customers
-- Suggest: SELECT HASH(email) AS email_masked FROM customers
```

## Graph Relationship Assumptions

### Edge Types

| Type | Meaning | Example |
|------|---------|---------|
| TRANSFORMED | Direct data transformation | customers → stg_customers |
| AGGREGATED | Summarization/aggregation | stg_orders → fct_revenue |
| JOINED | Tables combined via join | stg_customers → fct_revenue |
| IMPLEMENTS | Metric implemented by model | fct_revenue → Total Revenue |
| MATERIALIZES | Business term mapped to metric | Total Revenue → "Revenue" term |
| QUERIED_TOGETHER | Usage pattern from query logs | fct_revenue → user_activity (85%) |

### Graph Density
- **Nodes:** 19 (6 physical + 5 logical + 4 semantic + 4 business)
- **Edges:** 27+ relationships
- **Average edges per node:** ~3 (target is 15+ in production)

## Confidence Score Assumptions

All confidence scores follow this scale:

| Range | Meaning | Color |
|-------|---------|-------|
| 95-100% | Very high confidence | Green |
| 80-94% | High confidence | Blue |
| 60-79% | Medium confidence | Yellow |
| <60% | Low confidence | Red |

---

## Validation Rules

When modifying mock data or creating new demos, ensure:

1. **Foreign keys are valid** - All FK references point to existing records
2. **PII is flagged** - email and name columns have `isPII: true`
3. **Row counts are realistic** - Maintain relative proportions
4. **Timestamps are recent** - Use dates within the last quarter
5. **Status values are consistent** - Use defined enum values
6. **Role defaults align** - Each role has sensible defaults for all ambiguous terms

---

*These assumptions enable consistent demonstration of the Context Engine's capabilities across all demos.*
