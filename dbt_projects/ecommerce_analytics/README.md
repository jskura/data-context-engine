# E-commerce Analytics dbt Project

> **See also:** [demo_data/README.md](../../demo_data/README.md) for the consolidated demo data hub with links to all data sets.

A comprehensive dbt project demonstrating best practices for e-commerce data modeling on BigQuery.

## Project Overview

This project transforms raw e-commerce data through a medallion architecture:
- **Staging**: Clean and standardize raw data
- **Intermediate**: Business logic and enrichment
- **Marts**: Consumption-ready dimensional models

## Architecture

```
seeds/                      # Raw data (CSV seed files)
├── raw_customers.csv
├── raw_products.csv
├── raw_orders.csv
├── raw_order_items.csv
├── raw_marketing_campaigns.csv
├── raw_marketing_events.csv
├── raw_payments.csv
└── raw_customer_segments.csv

models/
├── staging/               # Source-aligned cleaning
│   ├── stg_customers.sql
│   ├── stg_products.sql
│   ├── stg_orders.sql
│   ├── stg_order_items.sql
│   ├── stg_payments.sql
│   ├── stg_marketing_campaigns.sql
│   └── stg_marketing_events.sql
├── intermediate/          # Business logic layer
│   ├── int_order_items_enriched.sql
│   └── int_customer_orders.sql
└── marts/                 # Consumption layer
    ├── core/             # Core dimensional models
    │   ├── dim_customers.sql
    │   ├── dim_products.sql
    │   └── fct_orders.sql
    ├── marketing/        # Marketing analytics
    │   └── mkt_campaign_performance.sql
    └── finance/          # Financial reporting
        └── fin_daily_revenue.sql
```

## Key Features

### Comprehensive Documentation
- All models have detailed descriptions
- Business use cases documented
- Data quality notes included
- Column-level documentation

### Data Quality Tests
- Primary key uniqueness
- Not null constraints
- Accepted values validation
- Referential integrity (relationships)

### Performance Optimization
- Partitioning by date fields
- Clustering on high-cardinality columns
- Materialization strategies per model type

## Getting Started

### Prerequisites
- dbt Core 1.6+
- Google Cloud SDK
- BigQuery access

### Setup

1. **Configure BigQuery credentials**
   ```bash
   export GOOGLE_APPLICATION_CREDENTIALS=/path/to/credentials.json
   ```

2. **Install dependencies**
   ```bash
   dbt deps
   ```

3. **Load seed data**
   ```bash
   dbt seed
   ```

4. **Run models**
   ```bash
   dbt run
   ```

5. **Test models**
   ```bash
   dbt test
   ```

6. **Generate documentation**
   ```bash
   dbt docs generate
   dbt docs serve
   ```

## Models Overview

### Core Marts

| Model | Type | Description |
|-------|------|-------------|
| dim_customers | Dimension | Customer attributes with lifetime metrics |
| dim_products | Dimension | Product catalog with performance tiers |
| fct_orders | Fact | Order-level transactional data |

### Marketing Marts

| Model | Type | Description |
|-------|------|-------------|
| mkt_campaign_performance | Summary | Campaign ROI and attribution metrics |

### Finance Marts

| Model | Type | Description |
|-------|------|-------------|
| fin_daily_revenue | Summary | Daily financial aggregations |

## Variables

Configure in `dbt_project.yml`:

| Variable | Default | Description |
|----------|---------|-------------|
| high_value_customer_threshold | 500 | Revenue threshold for high-value flag |

## Tags

| Tag | Usage |
|-----|-------|
| staging | Staging layer models |
| intermediate | Business logic models |
| core | Core dimensional models |
| marketing | Marketing analytics |
| finance | Financial reporting |
| dim | Dimension tables |
| fact | Fact tables |

## Development

### Running specific layers
```bash
# Staging only
dbt run --select staging.*

# Core marts
dbt run --select +marts.core.*

# Full refresh
dbt run --full-refresh
```

### Testing
```bash
# All tests
dbt test

# Specific model tests
dbt test --select dim_customers
```

## License

This is a sample project for educational purposes.
