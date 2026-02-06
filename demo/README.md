# Demo Resources

All demo data, visualizations, analytics projects, and supporting scripts are consolidated here.

## Directory Structure

| Directory | Description |
|-----------|-------------|
| `analytics/` | dbt analytics project (staging, intermediate, marts models, metrics) |
| `browser/` | Interactive HTML demos and visualizations (NL2SQL, lineage, similarity, etc.) |
| `data/` | Demo data documentation, indexes, business questions, and sample outputs |
| `dbt_projects/` | Example dbt projects: `ecommerce_analytics`, `jaffle_shop`, `sales_analytics` |
| `docs/` | Demo-specific documentation (walkthroughs, use cases, issues, ADRs) |
| `scripts/` | Data generation scripts, extraction orchestration, and verification tools |

## Quick Start

```bash
# Generate demo data (dry run, no GCP required)
python demo/scripts/demo_data/create_bigquery_demo.py --dry-run

# Run demo extraction (mock mode)
python demo/scripts/run_demo_extraction.py --mock

# Verify the graph
python demo/scripts/verify_demo_graph.py --verbose

# Start the browser demo
python demo/browser/serve.py
```

## Key Documentation

- [Demo Data Hub](data/README.md) - Consolidated index of all demo datasets
- [Demo Data Index](data/DEMO_DATA_INDEX.md) - Complete inventory of data files
- [Operations Manual](data/DEMO_DATA_OPERATIONS_MANUAL.md) - Step-by-step usage instructions
- [Business Questions](data/BUSINESS_QUESTIONS.md) - 63 test questions for NL2SQL
- [Demo Walkthrough](docs/DEMO_WALKTHROUGH.md) - End-to-end demo guide
- [Browser Demos](browser/README.md) - Interactive visualization demos
- [Scripts Guide](scripts/README.md) - Script usage and configuration
