# Complex Demo Data SQL

This directory contains DDL statements for the complex demo data infrastructure.

## Files

- `create_tables.sql` - DDL for all 21 demo tables

## Table Summary

| Category | Tables | Non-Obvious Names |
|----------|--------|-------------------|
| Raw Transactional | 5 | 0 |
| Subscription | 3 | 1 (tbl_sub_evt) |
| Support | 3 | 1 (tbl_ticket_ev) |
| Bridge/Crossref | 3 | 3 (xref_*) |
| Lookup | 3 | 0 (lkp_* prefix) |
| Red Herrings | 3 | 1 (dm_ltv_calc_v2) |

## Non-Obvious Naming Convention

These tables use abbreviated names to demonstrate graph traversal challenges:

- `tbl_sub_evt` - Subscription events (subscription lifecycle)
- `tbl_ticket_ev` - Ticket events (support ticket lifecycle)
- `xref_p2c` - Product to category mapping
- `xref_cust_seg` - Customer to segment mapping
- `xref_sub_plan` - Subscription plan history
- `dm_ltv_calc_v2` - Deprecated LTV calculation (RED HERRING)

## Red Herring Tables

These tables look similar to production tables but should NOT be used:

1. **dm_ltv_calc_v2** - Deprecated LTV calculation using old formula
2. **tmp_cust_bkup** - Internal customer backup from June 2024
3. **raw_customers_archive** - Archived/deleted customer records

## Usage

```bash
# Apply DDL to BigQuery
bq query --use_legacy_sql=false < create_tables.sql

# Or use the Python generator
python ../generate_complex_demo.py --dry-run
```
