# Seeds Directory

This directory contains seed CSV files that simulate the raw data layer for the ecommerce analytics project. Seeds are loaded into BigQuery using `dbt seed` command.

## Data Overview

| Seed File | Records | Description |
|-----------|---------|-------------|
| raw_customers.csv | 15 | Customer master data with demographics |
| raw_products.csv | 20 | Product catalog with pricing |
| raw_orders.csv | 35 | Order headers with totals |
| raw_order_items.csv | 52 | Order line items |
| raw_marketing_campaigns.csv | 10 | Marketing campaign definitions |
| raw_marketing_events.csv | 68 | Marketing interaction events |
| raw_payments.csv | 36 | Payment transactions |
| raw_customer_segments.csv | 12 | Customer segment definitions |

## Data Relationships

```
raw_customers ─────┬───── raw_orders ───── raw_order_items ───── raw_products
                   │           │
                   │           └───── raw_payments
                   │
                   └───── raw_marketing_events ───── raw_marketing_campaigns

raw_customer_segments (lookup table)
```

## Loading Seeds

```bash
# Load all seeds to BigQuery
dbt seed

# Load specific seed
dbt seed --select raw_customers

# Load with full refresh (recreate tables)
dbt seed --full-refresh
```

## Date Ranges

The sample data covers the period from January 2023 to June 2024:
- Customer registrations: Jan 2023 - Mar 2024
- Orders: Jan 2024 - Jun 2024
- Marketing campaigns: Jan 2024 - Aug 2024 (planned)

## Notes

- All timestamps are in UTC
- Currency values are in USD
- PII fields (email, phone) contain synthetic data
- Customer IDs 1-15, Order IDs 1001-1035
