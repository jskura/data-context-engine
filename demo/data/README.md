# Demo Data Directory

This is the **consolidated hub** for all demo, test, and sample data sets in the Data Context Engine project.

## Quick Navigation

| Data Type | Location | Description | Rows |
|-----------|----------|-------------|------|
| **BigQuery Demo** | [`demo/scripts/demo/data/`](../demo/scripts/demo/data/) | Large-scale e-commerce data generator | ~500K |
| **dbt Projects** | [`demo/dbt_projects/`](../demo/dbt_projects/) | Multiple dbt projects with seed data | ~400 |
| **Test Fixtures** | [`tests/fixtures/`](../tests/fixtures/) | Unit and integration test data | ~100 |
| **Demo Analytics** | [`demo/analytics/`](../demo/analytics/) | Full dbt analytics project | ~500K (refs) |

## Complete Index

See **[DEMO_DATA_INDEX.md](./DEMO_DATA_INDEX.md)** for detailed inventory of all data sets.

## Operations Manual

See **[DEMO_DATA_OPERATIONS_MANUAL.md](./DEMO_DATA_OPERATIONS_MANUAL.md)** for instructions on:
- Generating demo data
- Running dbt projects
- Using test fixtures
- Customizing data sets

## Business Questions for Testing

See **[BUSINESS_QUESTIONS.md](./BUSINESS_QUESTIONS.md)** for 63 ambiguous business questions designed to test:
- **Term Disambiguation** - Same word, multiple valid interpretations (e.g., "revenue" = gross, net, ARR, MRR?)
- **Multi-Hop Joins** - Non-obvious paths through 3-4 tables (e.g., products → order_items → orders → payments)
- **Role-Dependent Context** - Same question, different answers based on who's asking
- **Temporal Ambiguity** - Date range interpretation (calendar vs. fiscal, complete vs. current period)
- **Cross-Domain Analysis** - Questions spanning Finance, Product, Marketing domains
- **Aggregation Decisions** - Unclear granularity (by customer, by segment, by time period?)

These questions demonstrate why a Knowledge Graph is essential for NL2SQL - naive table-to-schema mapping fails on these real-world queries.

## Data Set Overview

### 1. BigQuery Demo Data (Primary)

**Location:** `demo/scripts/demo/data/`

The main demo data generator for BigQuery. Creates a realistic e-commerce/SaaS dataset:

| Table | Rows | Description |
|-------|------|-------------|
| customers | 10,000 | Customer master data with segments and ARR |
| products | 500 | Product catalog |
| orders | 100,000 | Order transactions |
| order_items | 300,000 | Order line items |
| payments | 120,000 | Payment records |
| subscriptions | 8,000 | SaaS subscriptions |

**Quick Start:**
```bash
# Generate CSV files locally (no BigQuery needed)
python demo/scripts/demo/data/create_bigquery_demo.py --dry-run

# Smaller dataset for quick testing
python demo/scripts/demo/data/create_bigquery_demo.py --dry-run --customers 100 --orders 500
```

### 2. dbt Projects

**Location:** `demo/dbt_projects/`

Three dbt projects with embedded seed data:

| Project | Purpose | Seeds | Models |
|---------|---------|-------|--------|
| `ecommerce_analytics/` | Full e-commerce analytics | 8 CSVs (256 rows) | 12 models |
| `jaffle_shop/` | Classic dbt tutorial | 3 CSVs (~200 rows) | 5 models |
| `sales_analytics/` | Sales reporting | Multiple | 8+ models |

**Quick Start:**
```bash
cd demo/dbt_projects/ecommerce_analytics
dbt seed  # Load seed data
dbt run   # Build models
dbt test  # Run tests
```

### 3. Test Fixtures

**Location:** `tests/fixtures/`

Structured test data for unit and integration tests:

| Fixture Type | Files | Use Case |
|--------------|-------|----------|
| `dbt/` | Project files, manifests | DbtExtractor testing |
| `dataplex/` | Mock API responses | DataplexExtractor testing |
| `dataform/` | Compilation results | DataformExtractor testing |
| `ontology/` | Business terms, synonyms | NL2SQL disambiguation |
| `test_scenarios/` | 70+ test cases | End-to-end validation |
| `confidence_scoring/` | Scoring fixtures | Confidence algorithm testing |

### 4. Demo Analytics Project

**Location:** `demo/analytics/`

A complete dbt project designed to work with the BigQuery demo data:
- Staging, intermediate, and mart layers
- Date dimension with holiday calendar
- References `demo_raw` BigQuery dataset

## Data Relationships

```
┌─────────────────────────────────────────────────────────────────┐
│                     DATA FLOW ARCHITECTURE                       │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  ┌─────────────────────┐      ┌─────────────────────────────┐  │
│  │ demo/scripts/demo/data/  │      │       demo/dbt_projects/         │  │
│  │  (Data Generators)  │      │  (Seeds + Transformations)  │  │
│  │                     │      │                             │  │
│  │  - customers.py     │      │  ┌─────────────────────┐   │  │
│  │  - products.py      │      │  │ ecommerce_analytics │   │  │
│  │  - orders.py        ├─────►│  │ - raw_customers.csv │   │  │
│  │  - subscriptions.py │      │  │ - raw_orders.csv    │   │  │
│  │                     │      │  │ - etc.              │   │  │
│  └──────────┬──────────┘      │  └─────────────────────┘   │  │
│             │                  │                             │  │
│             ▼                  │  ┌─────────────────────┐   │  │
│  ┌─────────────────────┐      │  │    jaffle_shop      │   │  │
│  │   BigQuery Tables   │      │  │ (Tutorial Project)   │   │  │
│  │    (demo_raw.*)     │      │  └─────────────────────┘   │  │
│  └──────────┬──────────┘      │                             │  │
│             │                  │  ┌─────────────────────┐   │  │
│             ▼                  │  │  sales_analytics    │   │  │
│  ┌─────────────────────┐      │  │ (Reporting Project)  │   │  │
│  │   demo/analytics/   │      │  └─────────────────────┘   │  │
│  │  (dbt transforms)   │      └─────────────────────────────┘  │
│  └─────────────────────┘                                        │
│                                                                  │
│  ┌─────────────────────────────────────────────────────────┐   │
│  │                    tests/fixtures/                       │   │
│  │                                                          │   │
│  │  ┌─────────┐  ┌──────────┐  ┌────────────┐  ┌────────┐ │   │
│  │  │  dbt/   │  │ ontology │  │test_scenari│  │dataplex│ │   │
│  │  │fixtures │  │  terms   │  │    os      │  │  mocks │ │   │
│  │  └─────────┘  └──────────┘  └────────────┘  └────────┘ │   │
│  └─────────────────────────────────────────────────────────┘   │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

## Choosing the Right Data Set

| Scenario | Recommended Data Set |
|----------|---------------------|
| Quick local testing | `demo/dbt_projects/ecommerce_analytics/seeds/` |
| Full BigQuery demo | `demo/scripts/demo/data/` generators |
| Unit tests | `tests/fixtures/` |
| NL2SQL testing | `tests/fixtures/ontology/` + `tests/fixtures/test_scenarios/` |
| dbt extractor testing | `tests/fixtures/dbt/test_project/` |
| End-to-end demos | `demo/analytics/` + BigQuery demo data |

## Related Documentation

- [DEMO_DATA_INDEX.md](./DEMO_DATA_INDEX.md) - Complete inventory of all data
- [DEMO_DATA_OPERATIONS_MANUAL.md](./DEMO_DATA_OPERATIONS_MANUAL.md) - Usage instructions
- [demo/scripts/demo/data/README.md](../demo/scripts/demo/data/README.md) - BigQuery generator details
- [tests/fixtures/README.md](../tests/fixtures/README.md) - Test fixtures guide
- [demo/dbt_projects/ecommerce_analytics/README.md](../demo/dbt_projects/ecommerce_analytics/README.md) - E-commerce project

## Quick Commands Reference

```bash
# Generate BigQuery demo data (local CSV)
python demo/scripts/demo/data/create_bigquery_demo.py --dry-run

# Run e-commerce dbt project
cd demo/dbt_projects/ecommerce_analytics && dbt seed && dbt run

# Run all tests with fixtures
pytest tests/

# Run specific fixture tests
pytest tests/unit/extractors/test_dbt_extractor.py
```
