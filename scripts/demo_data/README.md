# Demo Data Scripts

This directory contains scripts for creating and managing demo data across different systems.

## Overview

These scripts create realistic demo data that our extractors can harvest, building a complete knowledge graph across all four layers.

## Directory Structure (After Implementation)

```
demo_data/
├── README.md                      # This file
├── create_bigquery_demo.py        # Task 1A: BigQuery data generator
├── bigquery_schema.sql            # Task 1A: DDL statements
├── bigquery_config.yaml           # Task 1A: Configuration
├── generators/                    # Task 1A: Data generators
│   ├── __init__.py
│   ├── customers.py
│   ├── orders.py
│   ├── products.py
│   └── subscriptions.py
├── dataplex/                      # Task 1C: Glossary definitions
│   ├── glossary_config.yaml
│   ├── categories/
│   │   ├── finance_terms.yaml
│   │   ├── customer_terms.yaml
│   │   └── product_terms.yaml
│   ├── term_relationships.yaml
│   ├── column_mappings.yaml
│   └── load_dataplex_glossary.py
├── run_demo_extraction.py         # Task 1D: Extraction orchestrator
└── verify_demo_graph.py           # Task 1D: Graph verification
```

## Implementation Tasks

See `docs/PARALLEL_IMPLEMENTATION_GUIDE.md` for detailed implementation instructions.

| Task | Description | Status |
|------|-------------|--------|
| 1A | BigQuery Demo Datasets | Pending |
| 1B | dbt Demo Project (in `demo_analytics/`) | Pending |
| 1C | Dataplex Glossary | Pending |
| 1D | Run Extractors & Verify | Pending |

## Usage

### Dry Run (No GCP Required)

```bash
# Generate demo data locally as CSVs
python create_bigquery_demo.py --dry-run

# Generate mock Dataplex glossary
python dataplex/load_dataplex_glossary.py --mock
```

### With GCP

```bash
# Set credentials
export GOOGLE_APPLICATION_CREDENTIALS=/path/to/service-account.json

# Create BigQuery datasets
python create_bigquery_demo.py --project-id=your-project

# Load Dataplex glossary
python dataplex/load_dataplex_glossary.py --project-id=your-project
```

## Data Relationships

```
BigQuery Tables (Physical)
    ↑ extracts
BigQuery Extractor
    ↓ creates
Neo4j: BigQueryTable, BigQueryColumn nodes
    ↓ links to
dbt Models (Logical) via TRANSFORMS relationships
    ↓ links to
Glossary Terms (Business) via DEFINES relationships
```

## Related Documentation

- `docs/tdd/DEMO_DATA_INFRASTRUCTURE_TDD.md` - Full technical design
- `docs/DEMO_USE_CASES.md` - Use cases this data supports
- `docs/PARALLEL_IMPLEMENTATION_GUIDE.md` - Implementation instructions
