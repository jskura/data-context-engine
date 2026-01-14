# ModernSaaS Analytics - dbt Test Project

## Purpose

This is a **comprehensive test dataset** for validating NL2SQL disambiguation capabilities. It simulates a realistic B2B SaaS company's data warehouse with intentional ambiguities, complex lineage, and role-based interpretations.

## Company Profile: ModernSaaS Inc.

**Industry:** B2B SaaS (Project Management Software)
**Scale:**
- 10,000+ customers
- $50M ARR
- 500+ enterprise accounts
- Freemium + Paid tiers (Basic, Pro, Enterprise)

**Product:**
- Core project management platform
- Add-on modules: Time Tracking, Reporting, API Access
- Multi-seat licensing
- Monthly and annual billing

**Data Sources:**
- **Stripe**: Billing and subscription data
- **Salesforce**: CRM, accounts, opportunities
- **Segment**: Product analytics and user behavior
- **Zendesk**: Customer support tickets

## Model Architecture

### Staging Layer (15 models)
Source-aligned transformations with minimal business logic.

**CRM (Salesforce):**
- `stg_sfdc__accounts` - Organization/company data
- `stg_sfdc__contacts` - Individual contacts
- `stg_sfdc__opportunities` - Sales pipeline
- `stg_sfdc__activities` - Sales activities

**Billing (Stripe):**
- `stg_stripe__customers` - Billing entities
- `stg_stripe__subscriptions` - Subscription records
- `stg_stripe__invoices` - Invoices and payments
- `stg_stripe__charges` - Individual charge transactions

**Product (Segment):**
- `stg_segment__identifies` - User identification events
- `stg_segment__tracks` - Event tracking (feature usage)
- `stg_segment__pages` - Page view events
- `stg_segment__users` - User profile properties

**Support (Zendesk):**
- `stg_zendesk__tickets` - Support ticket data
- `stg_zendesk__users` - Support user profiles
- `stg_zendesk__satisfaction` - CSAT survey responses

### Intermediate Layer (12 models)
Business logic transformations and metric calculations.

**Customers:**
- `int_customer__spine` - Master customer list with SCD tracking
- `int_customer__mrr_history` - MRR changes over time
- `int_customer__daily_usage` - Daily usage aggregations
- `int_customer__health_signals` - Churn risk indicators

**Finance:**
- `int_revenue__daily` - Daily revenue rollups
- `int_revenue__cohorts` - Cohort-based revenue analysis
- `int_arr__movements` - ARR changes (new/expansion/churn/contraction)

**Product:**
- `int_feature__adoption` - Feature adoption metrics
- `int_user__activity_daily` - Daily user engagement
- `int_session__facts` - Session-level aggregations

**Support:**
- `int_ticket__metrics` - Ticket SLA calculations
- `int_csat__scores` - CSAT score aggregations

### Marts Layer (23 models)
Business-ready analytics tables optimized for querying.

**Core Dimensions (6 models):**
- `dim_customers` - Customer master with Type 2 SCD
- `dim_users` - User master dimension
- `dim_accounts` - Account (organization) master
- `dim_products` - Product catalog
- `dim_plans` - Subscription plan details
- `dim_dates` - Date dimension table

**Finance (6 models):**
- `fct_revenue` - Gross revenue (daily grain)
- `fct_net_revenue` - Net revenue after adjustments
- `fct_mrr` - Monthly Recurring Revenue
- `fct_arr` - Annual Recurring Revenue
- `fct_revenue_recognition` - GAAP revenue recognition
- `rpt_revenue_waterfall` - Revenue movement explanation

**Customer Success (5 models):**
- `fct_customer_health` - Customer health scores
- `fct_churn` - Logo churn events
- `fct_revenue_churn` - Revenue churn metrics
- `fct_expansion` - Expansion/upsell events
- `rpt_customer_journey` - Customer lifecycle view

**Product (4 models):**
- `fct_usage` - Product usage events
- `fct_feature_usage` - Feature-level usage
- `fct_adoption` - Feature adoption funnel
- `rpt_product_engagement` - Engagement dashboard

**Support (2 models):**
- `fct_tickets` - Support ticket facts
- `rpt_support_metrics` - Support KPI dashboard

## Key Testing Features

### 1. Intentional Ambiguities

**Revenue** has 5 interpretations:
- `fct_revenue.gross_amount` (Gross Revenue)
- `fct_net_revenue.net_amount` (Net Revenue)
- `fct_revenue_recognition.recognized_amount` (Recognized Revenue)
- `fct_mrr.mrr_amount` (Monthly Recurring Revenue)
- `fct_arr.arr_value` (Annual Recurring Revenue)

**Customer** has 4 interpretations:
- `dim_customers` (Billing accounts)
- `dim_accounts` (Organizations)
- `dim_users` (Individual users)
- Filtered: `dim_customers WHERE has_active_subscription` (Active subscribers)

### 2. Type 2 Slowly Changing Dimensions

`dim_customers` tracks historical changes:
- Customer segment (SMB → Enterprise upgrades)
- Plan tier (Basic → Pro → Enterprise)
- Monthly spend tier
- Active/inactive status

Enables point-in-time queries like:
> "What was the customer segment distribution in Q1 2024?"

### 3. Deep Lineage (6+ hops)

Example: "Show me recognized revenue by customer segment"

```
RAW: raw_stripe_invoices
  ↓
STAGING: stg_stripe__invoices
  ↓
STAGING: stg_stripe__charges
  ↓
INTERMEDIATE: int_revenue__daily
  ↓
MART: fct_net_revenue
  ↓
MART: fct_revenue_recognition
  ↓
DIMENSION: dim_customers (Type 2 SCD)
  ↓
RESULT: Revenue by Segment

Total: 7 hops
```

### 4. Cross-Domain Joins

Queries often require joining across domains:
- Finance + Customer: "Revenue by customer segment"
- Customer + Product: "Churn by product usage"
- Finance + Product + Customer: "Customer LTV by engagement level"

### 5. Non-Obvious Naming

Tests if NL2SQL can resolve business terms to technical names:
- "billing accounts" → `dim_customers`
- "companies" → `dim_accounts`
- "monthly revenue" → `fct_mrr`
- "subscription revenue" → `fct_arr`
- "customer cancellations" → `fct_churn`

### 6. Role-Based Defaults

Different departments interpret terms differently:

**Finance asks "revenue":**
- Default: `fct_revenue_recognition.recognized_amount`
- Why: GAAP-compliant for financial reporting

**Sales asks "revenue":**
- Default: `fct_arr.arr_value`
- Why: ARR is the primary sales success metric

**Product asks "revenue":**
- Default: `fct_revenue.gross_amount`
- Why: Top-line impact matters for product decisions

## Project Statistics

- **Total Models:** 50+
- **Staging Models:** 15
- **Intermediate Models:** 12
- **Mart Models:** 23
- **Maximum Lineage Depth:** 7 hops
- **Type 2 SCDs:** 1 (dim_customers)
- **Ambiguous Terms Covered:** 30
- **Test Scenarios:** 60+

## Usage

This project is designed for:
1. **NL2SQL Testing:** Validate disambiguation logic
2. **Lineage Discovery:** Test graph traversal algorithms
3. **Semantic Understanding:** Test business term resolution
4. **Role-Based Context:** Test personalized query interpretation

## Related Documentation

- Full specification: `docs/tdd/PHASE_16_RICH_TEST_DATASET_SPEC.md`
- Ontology definitions: `tests/fixtures/ontology/`
- Test scenarios: `tests/fixtures/test_scenarios/`
