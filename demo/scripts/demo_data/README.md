# BigQuery Demo Data Generator

> **See also:** [demo/data/README.md](../../demo/data/README.md) for the consolidated demo data hub with links to all data sets, and [DEMO_DATA_OPERATIONS_MANUAL.md](../../demo/data/DEMO_DATA_OPERATIONS_MANUAL.md) for complete usage instructions.

This directory contains scripts and configuration for generating realistic demo data in BigQuery that the Knowledge Graph extractors can harvest for demonstrations.

## Overview

The demo data simulates an e-commerce/SaaS company with:
- **10,000 customers** with segments, industries, and ARR
- **500 products** across multiple categories
- **100,000 orders** with realistic statuses and channels
- **300,000 order items** linking orders to products
- **120,000 payments** with various methods and statuses
- **8,000 subscriptions** for MRR/ARR calculations

## Quick Start

### Dry-Run Mode (No BigQuery Access Required)

Generate CSV files locally to preview the data:

```bash
cd C:\Projects\ContextEngine
python demo/scripts/demo/data/create_bigquery_demo.py --dry-run

# Custom row counts for faster testing
python demo/scripts/demo/data/create_bigquery_demo.py --dry-run --customers 100 --orders 500
```

Output files will be saved to `output/demo/data/`.

### Load to BigQuery

```bash
# Set your GCP project
export GCP_PROJECT=your-project-id

# Run with BigQuery loading
python demo/scripts/demo/data/create_bigquery_demo.py --project-id $GCP_PROJECT

# Or use the configuration file
python demo/scripts/demo/data/create_bigquery_demo.py
```

## Directory Structure

```
demo/scripts/demo/data/
├── README.md                    # This file
├── __init__.py                  # Package init
├── create_bigquery_demo.py      # Main orchestration script
├── bigquery_config.yaml         # Configuration file
├── bigquery_schema.sql          # DDL statements for all tables
├── generators/
│   ├── __init__.py              # Generator exports
│   ├── customers.py             # Customer data generator
│   ├── products.py              # Product catalog generator
│   ├── orders.py                # Orders, order items, payments
│   └── subscriptions.py         # Subscription data generator
├── dataplex/                    # Task 1C: Glossary definitions (pending)
├── run_demo_extraction.py       # Task 1D: Extraction orchestrator (pending)
└── verify_demo_graph.py         # Task 1D: Graph verification (pending)
```

## Configuration

The `bigquery_config.yaml` file controls:

### GCP Settings
```yaml
gcp:
  project_id: "${GCP_PROJECT:-context-engine-demo}"
  location: "US"
```

### Row Counts
```yaml
data_generation:
  row_counts:
    customers: 10000
    products: 500
    orders: 100000
    order_items: 300000
    payments: 120000
    subscriptions: 8000
```

### Data Quality
Control intentional data quality issues for realistic demos:
```yaml
data_quality:
  null_percentages:
    customer_company_name: 0.40  # 40% null (Consumer segment)
    customer_referral_code: 0.70
    order_promo_code: 0.80
```

### Business Domain Constants
Customize segments, regions, categories, etc.:
```yaml
constants:
  regions: ["NA", "EMEA", "APAC", "LATAM"]
  customer_segments:
    - name: "Enterprise"
      weight: 5
      arr_min: 100000
      arr_max: 1000000
```

## Tables Created

### demo_raw.customers
Customer master data from CRM system.

| Column | Type | Description |
|--------|------|-------------|
| customer_id | STRING | Unique identifier (UUID) |
| email | STRING | Email address (PII) |
| first_name | STRING | First name (PII) |
| last_name | STRING | Last name (PII) |
| region | STRING | Geographic region |
| segment | STRING | Enterprise, Mid-Market, SMB, Consumer |
| industry | STRING | Industry vertical |
| arr_amount | NUMERIC | Annual Recurring Revenue |
| is_active | BOOL | Account status |

### demo_raw.orders
E-commerce order transactions.

| Column | Type | Description |
|--------|------|-------------|
| order_id | STRING | Unique order identifier |
| customer_id | STRING | FK to customers |
| order_date | DATE | Date order placed |
| net_amount | NUMERIC | Final amount after discounts |
| status | STRING | pending, processing, shipped, delivered, cancelled, refunded |
| channel | STRING | web, mobile_app, phone, in_store, partner |

### demo_raw.order_items
Order line items linking orders to products.

| Column | Type | Description |
|--------|------|-------------|
| item_id | STRING | Unique line item identifier |
| order_id | STRING | FK to orders |
| product_id | STRING | FK to products |
| quantity | INT64 | Quantity ordered |
| unit_price | NUMERIC | Price per unit |
| line_total | NUMERIC | quantity * unit_price |

### demo_raw.products
Product catalog.

| Column | Type | Description |
|--------|------|-------------|
| product_id | STRING | SKU identifier |
| product_name | STRING | Display name |
| category_name | STRING | Electronics, Software, Services, Hardware |
| price | NUMERIC | List price |
| is_active | BOOL | Availability status |

### demo_raw.payments
Payment transactions.

| Column | Type | Description |
|--------|------|-------------|
| payment_id | STRING | Unique payment identifier |
| order_id | STRING | FK to orders |
| amount | NUMERIC | Payment amount |
| status | STRING | pending, captured, failed, refunded |
| processor | STRING | stripe, paypal, square, adyen |

### demo_raw.subscriptions
SaaS subscription data for MRR/ARR calculations.

| Column | Type | Description |
|--------|------|-------------|
| subscription_id | STRING | Unique subscription identifier |
| customer_id | STRING | FK to customers |
| plan_name | STRING | Starter, Professional, Enterprise, Ultimate |
| mrr | NUMERIC | Monthly Recurring Revenue |
| arr | NUMERIC | Annual Recurring Revenue |
| status | STRING | active, cancelled, paused, trial, churned |

## Usage Examples

### Verify Data Quality

```bash
python demo/scripts/demo/data/create_bigquery_demo.py --dry-run --verify
```

### Custom Output Directory

```bash
python demo/scripts/demo/data/create_bigquery_demo.py --dry-run --output-dir ./my_demo_data
```

### Generate Smaller Dataset for Testing

```bash
python demo/scripts/demo/data/create_bigquery_demo.py --dry-run \
    --customers 100 \
    --orders 500 \
    --products 50
```

### Use Custom Configuration

```bash
python demo/scripts/demo/data/create_bigquery_demo.py --config ./my_config.yaml --dry-run
```

## Dependencies

Required Python packages:
```
pandas>=1.5.0
faker>=18.0.0
PyYAML>=6.0
google-cloud-bigquery>=3.0.0  # Only for BigQuery loading
```

Install with:
```bash
pip install pandas faker pyyaml
pip install google-cloud-bigquery  # Optional, for BigQuery loading
```

## Data Relationships

```
┌─────────────┐
│  customers  │
└──────┬──────┘
       │
       ├────────────────┬────────────────┐
       ▼                ▼                ▼
┌──────────────┐ ┌──────────────┐ ┌──────────────────┐
│    orders    │ │subscriptions │ │     payments     │
└──────┬───────┘ └──────────────┘ └────────┬─────────┘
       │                                    │
       ├─────────────────────────────────────
       ▼
┌──────────────┐
│ order_items  │
└──────┬───────┘
       │
       ▼
┌──────────────┐
│   products   │
└──────────────┘
```

## Integration with Knowledge Graph

After generating demo data, run the extractors:

```bash
# Run BigQuery extractor
python -m knowledge_extraction.extractors.bigquery.extractor \
    --project-id $GCP_PROJECT \
    --dataset demo_raw

# Verify graph population
python demo/scripts/verify_demo_graph.py
```

## Implementation Status

| Task | Description | Status |
|------|-------------|--------|
| 1A | BigQuery Demo Datasets | **COMPLETE** |
| 1B | dbt Demo Project (in `demo/analytics/`) | Pending |
| 1C | Dataplex Glossary | Pending |
| 1D | Run Extractors & Verify | Blocked (needs 1A, 1B, 1C) |

See `docs/PARALLEL_IMPLEMENTATION_GUIDE.md` for detailed implementation instructions.

## Troubleshooting

### Permission Denied
Ensure you have the required IAM roles:
- `roles/bigquery.dataEditor`
- `roles/bigquery.jobUser`

### Table Already Exists
The script uses `WRITE_TRUNCATE` to replace existing data. This is intentional for repeatable demos.

### Memory Issues with Large Datasets
Use batch generation or reduce row counts:
```bash
python demo/scripts/demo/data/create_bigquery_demo.py --dry-run --customers 1000
```

## Cost Estimates

| Resource | Usage | Monthly Cost |
|----------|-------|--------------|
| BigQuery Storage | ~500 MB | ~$0.01 |
| BigQuery Queries | ~1 GB/month | ~$0.005 |
| **Total** | | **< $1/month** |

## Cleanup

To remove demo data:

```bash
# Delete BigQuery dataset
bq rm -r -f $GCP_PROJECT:demo_raw

# Or use gcloud
gcloud alpha bq datasets delete demo_raw --project=$GCP_PROJECT --quiet
```

## Related Documentation

- `docs/tdd/DEMO_DATA_INFRASTRUCTURE_TDD.md` - Full technical design
- `docs/DEMO_USE_CASES.md` - Use cases this data supports
- `docs/PARALLEL_IMPLEMENTATION_GUIDE.md` - Implementation instructions
