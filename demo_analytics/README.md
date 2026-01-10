# Demo Analytics dbt Project

A complete dbt project for e-commerce/SaaS analytics demonstrating the full power of the Knowledge Graph platform.

## Overview

This project transforms raw operational data into analytics-ready models following dbt best practices:

- **Staging Layer**: Views that clean and standardize raw source data
- **Intermediate Layer**: Ephemeral models for complex business logic
- **Marts Layer**: Tables optimized for analytics consumption

## Project Structure

```
demo_analytics/
├── dbt_project.yml         # Project configuration
├── profiles.yml.example    # Example profiles (copy to ~/.dbt/)
├── packages.yml            # dbt package dependencies
├── models/
│   ├── staging/           # Raw data standardization (views)
│   │   ├── _stg_sources.yml      # Source definitions
│   │   ├── _stg_models.yml       # Model documentation
│   │   ├── stg_customers.sql
│   │   ├── stg_orders.sql
│   │   ├── stg_order_items.sql
│   │   ├── stg_products.sql
│   │   ├── stg_payments.sql
│   │   └── stg_subscriptions.sql
│   ├── intermediate/      # Business logic (ephemeral)
│   │   ├── _int_models.yml
│   │   ├── int_customer_orders.sql
│   │   ├── int_daily_revenue.sql
│   │   └── int_customer_lifetime.sql
│   ├── marts/
│   │   ├── core/          # Core dimensions & facts
│   │   │   ├── _core_models.yml
│   │   │   ├── dim_customers.sql
│   │   │   ├── dim_products.sql
│   │   │   ├── dim_dates.sql
│   │   │   └── fct_orders.sql
│   │   └── finance/       # Finance-specific models
│   │       ├── _finance_models.yml
│   │       ├── fct_revenue.sql
│   │       ├── fct_customer_ltv.sql
│   │       └── fct_churn.sql
│   └── metrics/
│       └── _metrics.yml   # Semantic layer definitions
├── macros/
│   ├── generate_schema_name.sql
│   └── calculate_churn_rate.sql
├── seeds/
│   └── date_dim.csv       # Holiday calendar
└── tests/
    ├── generic/
    │   └── test_positive_values.sql
    ├── assert_customer_arr_positive.sql
    └── assert_order_amounts_valid.sql
```

## Data Sources

This project sources data from the `demo_raw` dataset in BigQuery:

| Table | Description | Row Count |
|-------|-------------|-----------|
| customers | Customer master data from CRM | ~10,000 |
| orders | E-commerce order transactions | ~100,000 |
| order_items | Order line items | ~300,000 |
| products | Product catalog | ~500 |
| payments | Payment transactions | ~120,000 |
| subscriptions | SaaS subscription data | ~8,000 |

## Key Models

### Dimensions

- **dim_customers**: Customer dimension with profile, order, and subscription metrics
- **dim_products**: Product catalog with pricing and categorization
- **dim_dates**: Date dimension for time-based analysis

### Facts

- **fct_orders**: Order transactions with dimension keys
- **fct_revenue**: Daily revenue aggregations
- **fct_customer_ltv**: Customer Lifetime Value calculations
- **fct_churn**: Cohort-based churn analysis

## Metrics

The project defines several key business metrics:

| Metric | Description | Glossary Term |
|--------|-------------|---------------|
| monthly_revenue | Total monthly revenue | Revenue |
| customer_lifetime_value | Average CLV | Customer Lifetime Value |
| total_mrr | Monthly Recurring Revenue | MRR |
| total_arr | Annual Recurring Revenue | ARR |
| average_order_value | Average order value | AOV |

## Setup

### Prerequisites

- Python 3.9+
- dbt-core >= 1.5.0
- dbt-bigquery >= 1.5.0
- Google Cloud SDK (gcloud)

### Installation

1. **Install dbt**:
   ```bash
   pip install dbt-core dbt-bigquery
   ```

2. **Configure profiles**:
   ```bash
   cp profiles.yml.example ~/.dbt/profiles.yml
   # Edit ~/.dbt/profiles.yml with your GCP project
   ```

3. **Install packages**:
   ```bash
   cd demo_analytics
   dbt deps
   ```

4. **Verify setup**:
   ```bash
   dbt debug
   ```

## Usage

### Compile Models

Check SQL syntax without running:

```bash
dbt compile
```

### Run Models

Execute all models:

```bash
dbt run
```

Run specific models:

```bash
# Run staging layer only
dbt run --select staging

# Run a specific model and its dependencies
dbt run --select +dim_customers

# Run finance models only
dbt run --select marts.finance
```

### Run Tests

```bash
# Run all tests
dbt test

# Run tests for specific models
dbt test --select dim_customers
```

### Generate Documentation

```bash
dbt docs generate
dbt docs serve
```

## Lineage

```
Sources (demo_raw)          Staging              Intermediate              Marts
─────────────────          ───────              ────────────              ─────

customers ─────────> stg_customers ──┬──> int_customer_orders ──┬──> dim_customers
                                    │                           │
orders ────────────> stg_orders ────┤──> int_daily_revenue ────┼──> fct_orders
                                    │                           │
order_items ───────> stg_order_items┘                          │
                                                               │
products ──────────> stg_products ─────────────────────────────┼──> dim_products
                                                               │
payments ──────────> stg_payments ─────────────────────────────┼──> fct_revenue
                                                               │
subscriptions ─────> stg_subscriptions ─> int_customer_lifetime┴──> fct_customer_ltv
                                                                   fct_churn
```

## Knowledge Graph Integration

This dbt project is designed to work with the ContextEngine Knowledge Graph:

### Extractor Compatibility

The dbt extractor will harvest:
- Model definitions and descriptions
- Column-level documentation
- Source-to-model lineage
- Model-to-model dependencies
- Test definitions
- Metric definitions

### Entity Types Created

| dbt Artifact | Graph Entity Type |
|--------------|-------------------|
| Source | SOURCE |
| Model | DBT_MODEL |
| Column | COLUMN |
| Test | DBT_TEST |
| Metric | SEMANTIC_MEASURE |

### Glossary Integration

Models and columns include `meta.glossary_term` references that link to Dataplex glossary terms:
- MRR (Monthly Recurring Revenue)
- ARR (Annual Recurring Revenue)
- CLV (Customer Lifetime Value)
- Churn Rate
- Revenue

## Demo Use Cases

This project supports the following Knowledge Graph demonstrations:

1. **NL2SQL Context Traversal**: Business term → Metric → Model → Source → Table
2. **Entity Similarity**: Find similar customer-related models
3. **Impact Analysis**: Trace downstream effects of source changes
4. **Duplicate Prevention**: Identify similar revenue models

## Development

### Adding New Models

1. Create model in appropriate layer
2. Add documentation in `_*_models.yml`
3. Add tests (at minimum: unique, not_null on keys)
4. Run and verify

### Testing

```bash
# Run all tests
dbt test

# Run with verbose output
dbt test --debug

# Test specific model
dbt test --select stg_customers
```

## Contributing

See the main ContextEngine CONTRIBUTING.md for guidelines.

## License

Part of the ContextEngine Knowledge Graph Platform.
