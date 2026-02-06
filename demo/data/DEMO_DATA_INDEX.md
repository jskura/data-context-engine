# Demo Data Index

Complete inventory of all demo, test, and sample data sets in the Data Context Engine project.

---

## Table of Contents

1. [BigQuery Demo Data Generators](#1-bigquery-demo-data-generators)
2. [dbt Projects with Seed Data](#2-dbt-projects-with-seed-data)
3. [Test Fixtures](#3-test-fixtures)
4. [Demo Analytics Project](#4-demo-analytics-project)
5. [Example Scripts](#5-example-scripts)
6. [Business Questions](#6-business-questions)
7. [Summary Statistics](#7-summary-statistics)

---

## 1. BigQuery Demo Data Generators

**Location:** `demo/scripts/demo/data/`

### 1.1 Core Generators

| File | Description | Output |
|------|-------------|--------|
| `generators/customers.py` | Customer data with segments, ARR, demographics | 10,000 rows |
| `generators/products.py` | Product catalog with categories, pricing | 500 rows |
| `generators/orders.py` | Orders, order_items, payments | 100K + 300K + 120K rows |
| `generators/subscriptions.py` | SaaS subscriptions for MRR/ARR | 8,000 rows |
| `generators/bridge.py` | Relationship bridge tables | Variable |
| `generators/lookup.py` | Lookup/dimension tables | Variable |
| `generators/red_herrings.py` | Intentional data quality issues | N/A |
| `generators/support.py` | Support tickets and interactions | Variable |

### 1.2 Configuration Files

| File | Description |
|------|-------------|
| `bigquery_config.yaml` | Row counts, GCP settings, business constants |
| `bigquery_schema.sql` | DDL statements for all tables (15.2 KB) |
| `create_bigquery_demo.py` | Main orchestration script |
| `generate_complex_demo.py` | Complex scenario generation |

### 1.3 Table Schema Reference

#### demo_raw.customers
| Column | Type | Description |
|--------|------|-------------|
| customer_id | STRING | UUID primary key |
| email | STRING | Customer email (PII) |
| first_name | STRING | First name (PII) |
| last_name | STRING | Last name (PII) |
| region | STRING | NA, EMEA, APAC, LATAM |
| segment | STRING | Enterprise, Mid-Market, SMB, Consumer |
| industry | STRING | Industry vertical |
| arr_amount | NUMERIC | Annual Recurring Revenue |
| is_active | BOOL | Account status |
| created_at | TIMESTAMP | Creation timestamp |

#### demo_raw.products
| Column | Type | Description |
|--------|------|-------------|
| product_id | STRING | SKU identifier |
| product_name | STRING | Display name |
| category_name | STRING | Electronics, Software, Services, Hardware |
| price | NUMERIC | List price |
| cost | NUMERIC | Unit cost |
| is_active | BOOL | Availability status |

#### demo_raw.orders
| Column | Type | Description |
|--------|------|-------------|
| order_id | STRING | Order identifier |
| customer_id | STRING | FK to customers |
| order_date | DATE | Order placement date |
| gross_amount | NUMERIC | Pre-discount amount |
| discount_amount | NUMERIC | Discount applied |
| net_amount | NUMERIC | Final amount |
| status | STRING | pending, processing, shipped, delivered, cancelled, refunded |
| channel | STRING | web, mobile_app, phone, in_store, partner |

#### demo_raw.order_items
| Column | Type | Description |
|--------|------|-------------|
| item_id | STRING | Line item identifier |
| order_id | STRING | FK to orders |
| product_id | STRING | FK to products |
| quantity | INT64 | Quantity ordered |
| unit_price | NUMERIC | Price per unit |
| line_total | NUMERIC | quantity * unit_price |

#### demo_raw.payments
| Column | Type | Description |
|--------|------|-------------|
| payment_id | STRING | Payment identifier |
| order_id | STRING | FK to orders |
| amount | NUMERIC | Payment amount |
| status | STRING | pending, captured, failed, refunded |
| processor | STRING | stripe, paypal, square, adyen |
| payment_date | TIMESTAMP | Transaction timestamp |

#### demo_raw.subscriptions
| Column | Type | Description |
|--------|------|-------------|
| subscription_id | STRING | Subscription identifier |
| customer_id | STRING | FK to customers |
| plan_name | STRING | Starter, Professional, Enterprise, Ultimate |
| mrr | NUMERIC | Monthly Recurring Revenue |
| arr | NUMERIC | Annual Recurring Revenue |
| status | STRING | active, cancelled, paused, trial, churned |
| started_at | DATE | Subscription start |
| ended_at | DATE | Subscription end (nullable) |

### 1.4 Dataplex Glossary Data

**Location:** `demo/scripts/demo/data/dataplex/`

| File | Description |
|------|-------------|
| `glossary_config.yaml` | Glossary structure definition |
| `categories/finance_terms.yaml` | Financial terminology (~30 terms) |
| `categories/customer_terms.yaml` | Customer terminology (~25 terms) |
| `categories/product_terms.yaml` | Product terminology (~20 terms) |
| `column_mappings.yaml` | Column to glossary term mappings |
| `term_relationships.yaml` | Term relationship definitions |

---

## 2. dbt Projects with Seed Data

**Location:** `demo/dbt_projects/`

### 2.1 E-commerce Analytics Project

**Path:** `demo/dbt_projects/ecommerce_analytics/`

#### Seed Files (256 total rows)

| File | Rows | Columns | Description |
|------|------|---------|-------------|
| `raw_customers.csv` | 15 | 8 | Customer demographics and segments |
| `raw_products.csv` | 20 | 7 | Product catalog |
| `raw_orders.csv` | 35 | 8 | Order headers |
| `raw_order_items.csv` | 52 | 6 | Order line items |
| `raw_payments.csv` | 36 | 6 | Payment transactions |
| `raw_marketing_campaigns.csv` | 10 | 8 | Campaign definitions |
| `raw_marketing_events.csv` | 68 | 7 | Marketing interactions |
| `raw_customer_segments.csv` | 12 | 5 | Segment lookups |

#### Models (12 total)

| Layer | Models | Description |
|-------|--------|-------------|
| Staging | 7 | Source-aligned cleaning |
| Intermediate | 2 | Business logic layer |
| Marts/Core | 3 | Dimensional models (dim_customers, dim_products, fct_orders) |
| Marts/Marketing | 1 | Campaign performance |
| Marts/Finance | 1 | Daily revenue |

### 2.2 Jaffle Shop Project

**Path:** `demo/dbt_projects/jaffle_shop/`

Classic dbt tutorial project:

| Seed | Rows | Description |
|------|------|-------------|
| `raw_customers.csv` | 100 | Customer records |
| `raw_orders.csv` | ~100 | Order records |
| `raw_payments.csv` | ~100 | Payment records |

### 2.3 Sales Analytics Project

**Path:** `demo/dbt_projects/sales_analytics/`

Sales reporting project with models, snapshots, and tests.

---

## 3. Test Fixtures

**Location:** `tests/fixtures/`

### 3.1 dbt Fixtures

**Path:** `tests/fixtures/dbt/`

#### Test Project (`test_project/`)
Minimal dbt project for testing:
- 3 staging models
- 2 mart models
- 3 sources (customers: 20 rows, orders: 40 rows, products: 15 rows)
- ~35 columns, ~10 tests

#### Modern SaaS Analytics (`modern_saas_analytics/`)
Complete project with packages:
- dbt_utils, dbt_date, dbt_expectations, codegen
- 80+ CSV files for integration testing
- Semantic manifest for metrics

#### Artifact Files
| File | Description |
|------|-------------|
| `catalog.json` | dbt column metadata |
| `manifest_v7.json` | dbt project graph (v7 format) |
| `run_results.json` | Test execution results |
| `dbt_project.yml` | Project configuration |

### 3.2 Ontology Fixtures

**Path:** `tests/fixtures/ontology/`

Business term definitions for NL2SQL testing:

| File | Size | Content |
|------|------|---------|
| `glossary_terms.json` | 44.8 KB | 30+ business term definitions |
| `hierarchy.json` | 17.3 KB | Term hierarchies and relationships |
| `role_defaults.json` | 16.9 KB | Role-specific interpretations |
| `synonym_mappings.json` | 28.8 KB | Synonyms and abbreviations |

Python modules with extended fixtures:
- `glossary_terms.py` + `glossary_terms_continued.py` (~67 KB)
- `hierarchy.py` (~34 KB)
- `role_defaults.py` (~29 KB)
- `synonyms.py` (~19 KB)

### 3.3 Test Scenarios

**Path:** `tests/fixtures/test_scenarios/`

70+ structured test cases:

| File | Cases | Description |
|------|-------|-------------|
| `disambiguation_scenarios.json` | 20 | NL2SQL disambiguation |
| `synonym_resolution_tests.json` | 15 | Synonym resolution |
| `role_based_tests.json` | 10 | Role-based defaults |
| `preference_memory_tests.json` | 10 | User preference memory |
| `cross_domain_join_tests.json` | 10 | Multi-domain joins |
| `type2_scd_temporal_tests.json` | 5 | Temporal SCD logic |

### 3.4 Confidence Scoring Fixtures

**Path:** `tests/fixtures/confidence_scoring/`

| File | Description |
|------|-------------|
| `scorer.py` | Main 4-component weighted algorithm |
| `ontology_scorer.py` | Ontology match scoring (40% weight) |
| `history_scorer.py` | User history scoring (30% weight) |
| `context_scorer.py` | Contextual fit scoring (20% weight) |
| `role_scorer.py` | Role-based scoring (10% weight) |

### 3.5 Dataplex Fixtures

**Path:** `tests/fixtures/dataplex/`

| File | Description |
|------|-------------|
| `conftest.py` | pytest fixtures for Dataplex testing |
| `mock_entries.json` | Mock Dataplex catalog entries |
| `mock_entry_groups.json` | Mock entry group definitions |

### 3.6 Dataform Fixtures

**Path:** `tests/fixtures/dataform/`

| File | Description |
|------|-------------|
| `sample_compilation_result.json` | Dataform SQLX compilation output |

### 3.7 Lineage Fixtures

**Path:** `tests/fixtures/lineage_fixtures.py`

Python module containing:
- Sample lineage graphs
- SQL test cases with expected lineage
- Foreign key relationships for join discovery

---

## 4. Demo Analytics Project

**Location:** `demo/analytics/`

Complete dbt project for full-scale demos:

### Seeds
| File | Description |
|------|-------------|
| `date_dim.csv` | Date dimension with holiday calendar |

### Models
| Layer | Description |
|-------|-------------|
| Staging | Cleans demo_raw.* tables |
| Intermediate | Business logic transformations |
| Marts | Consumption-ready analytics |

### Data Sources (References BigQuery)
| Table | Expected Rows |
|-------|---------------|
| demo_raw.customers | ~10,000 |
| demo_raw.orders | ~100,000 |
| demo_raw.order_items | ~300,000 |
| demo_raw.products | ~500 |
| demo_raw.payments | ~120,000 |
| demo_raw.subscriptions | ~8,000 |

---

## 5. Example Scripts

**Location:** `examples/`

| File | Size | Description |
|------|------|-------------|
| `api_client_example.py` | 18.3 KB | Graph Exploration REST API usage |
| `bigquery_extractor_example.py` | 14.5 KB | BigQuery metadata extraction |
| `dbt_extractor_example.py` | 15.6 KB | dbt project extraction |
| `dataform_extractor_example.py` | 8.3 KB | Dataform repository extraction |
| `entity_resolution_example.py` | 16.3 KB | Entity linking strategies |
| `full_pipeline_example.py` | 16.2 KB | End-to-end pipeline demo |
| `relationship_discovery_example.py` | 19.2 KB | Implicit relationship discovery |

---

## 6. Business Questions

**Location:** `demo/data/BUSINESS_QUESTIONS.md`

63 ambiguous business questions designed to test Knowledge Graph capabilities:

| Category | Count | Challenge Type |
|----------|-------|----------------|
| Term Disambiguation | 15 | Same word, different metrics |
| Multi-Hop Joins | 12 | Non-obvious 3-4 table paths |
| Role-Dependent | 10 | Context changes meaning |
| Temporal Ambiguity | 8 | Time range interpretation |
| Cross-Domain | 10 | Bridging business areas |
| Aggregation Ambiguity | 8 | Granularity decisions |

### Example Questions by Category

**Term Disambiguation:**
- "What was our revenue last quarter?" → Gross? Net? ARR? MRR?
- "How many customers do we have?" → Total? Active? Paying? Subscribed?
- "What's our churn rate?" → Logo churn? Revenue churn? Gross? Net?

**Multi-Hop Joins:**
- "Which products have the highest payment failure rates?" → products → order_items → orders → payments
- "What product categories do Enterprise customers buy most?" → customers → orders → order_items → products
- "Do hardware buyers renew subscriptions at higher rates?" → 2 paths from customers, comparison

**Role-Dependent:**
- "What's our conversion rate?" → Sales (lead→customer), Product (trial→paid), Marketing (click→order)
- "Show me top performers" → Sales (reps), Product (features), Finance (products by margin)

**Complexity Distribution:**
- Low: 15%
- Medium: 35%
- High: 35%
- Very High: 15%

---

## 7. Summary Statistics

### By Data Volume

| Category | Files | Total Rows | Size |
|----------|-------|------------|------|
| BigQuery Demo (generated) | 6 tables | ~530,000 | ~50 MB |
| dbt Seeds (CSV) | 20+ files | ~400 | ~90 KB |
| Test Fixtures (JSON/YAML) | 20+ files | N/A | ~350 KB |
| Ontology Fixtures | 12 files | 30+ terms | ~250 KB |
| Test Scenarios | 6 files | 70 cases | ~100 KB |

### By Purpose

| Purpose | Location | Best For |
|---------|----------|----------|
| Full-scale demos | `demo/scripts/demo/data/` | BigQuery demos, presentations |
| Quick testing | `demo/dbt_projects/ecommerce_analytics/seeds/` | Local development |
| Unit tests | `tests/fixtures/` | Automated testing |
| NL2SQL testing | `tests/fixtures/ontology/` | Disambiguation, synonyms |
| E2E validation | `tests/fixtures/test_scenarios/` | Integration testing |
| dbt extractor | `tests/fixtures/dbt/test_project/` | Extractor development |

### Data Relationships

All datasets share a common e-commerce domain model:

```
customers ─┬── orders ─── order_items ─── products
           │
           ├── subscriptions
           │
           └── payments (via orders)
```

This consistency enables:
- Testing across different data scales
- Validating lineage extraction
- Comparing transformation logic
- End-to-end pipeline testing

---

## File Quick Reference

### Frequently Used Files

```
# Main demo data generator
demo/scripts/demo/data/create_bigquery_demo.py

# E-commerce dbt project
demo/dbt_projects/ecommerce_analytics/dbt_project.yml
demo/dbt_projects/ecommerce_analytics/seeds/*.csv

# Test fixtures
tests/fixtures/dbt/test_project/
tests/fixtures/ontology/*.json
tests/fixtures/test_scenarios/*.json

# Configuration
demo/scripts/demo/data/bigquery_config.yaml
config/test_config.yaml
.env.test
```

### Configuration Files

```
# BigQuery demo configuration
demo/scripts/demo/data/bigquery_config.yaml

# Test environment
.env.test
.env.test.example

# Plugin configuration
config/plugins_demo.yaml
config/test_config.yaml
```

---

**Last Updated:** 2025-01-28
**Total Data Files:** 100+
**Total Data Volume:** ~1.5 MB (source) + ~50 MB (generated)
