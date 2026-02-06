# Demo Data Operations Manual

Step-by-step instructions for generating, loading, and using all demo data sets in the Data Context Engine project.

---

## Table of Contents

1. [Quick Start Guide](#1-quick-start-guide)
2. [BigQuery Demo Data](#2-bigquery-demo-data)
3. [dbt Projects](#3-dbt-projects)
4. [Test Fixtures](#4-test-fixtures)
5. [Demo Analytics Project](#5-demo-analytics-project)
6. [Troubleshooting](#6-troubleshooting)
7. [Common Workflows](#7-common-workflows)

---

## 1. Quick Start Guide

### Prerequisites

```bash
# Python 3.9+
python --version

# Required packages
pip install pandas faker pyyaml

# For BigQuery (optional)
pip install google-cloud-bigquery

# For dbt projects
pip install dbt-core dbt-bigquery
```

### Choose Your Scenario

| I want to... | Use this | Command |
|--------------|----------|---------|
| Quick local testing | E-commerce dbt seeds | `cd demo/dbt_projects/ecommerce_analytics && dbt seed` |
| Generate demo CSVs | BigQuery generator | `python demo/scripts/demo/data/create_bigquery_demo.py --dry-run` |
| Run unit tests | Test fixtures | `pytest tests/unit/` |
| Full BigQuery demo | Generator + load | `python demo/scripts/demo/data/create_bigquery_demo.py` |
| Test NL2SQL | Ontology fixtures | `pytest tests/unit/disambiguation/` |

---

## 2. BigQuery Demo Data

### 2.1 Generate CSV Files (No GCP Required)

The fastest way to get demo data locally:

```bash
cd /path/to/data-context-engine

# Default configuration (530K+ rows)
python demo/scripts/demo/data/create_bigquery_demo.py --dry-run

# Smaller dataset for quick testing
python demo/scripts/demo/data/create_bigquery_demo.py --dry-run \
    --customers 100 \
    --orders 500 \
    --products 50

# Custom output directory
python demo/scripts/demo/data/create_bigquery_demo.py --dry-run \
    --output-dir ./my_demo_data

# With verification
python demo/scripts/demo/data/create_bigquery_demo.py --dry-run --verify
```

**Output location:** `output/demo/data/` (default)

**Generated files:**
- `customers.csv`
- `products.csv`
- `orders.csv`
- `order_items.csv`
- `payments.csv`
- `subscriptions.csv`

### 2.2 Load to BigQuery

```bash
# Set GCP project
export GCP_PROJECT=your-project-id

# Authenticate
gcloud auth application-default login

# Generate and load
python demo/scripts/demo/data/create_bigquery_demo.py --project-id $GCP_PROJECT

# Or use configuration file
python demo/scripts/demo/data/create_bigquery_demo.py
```

### 2.3 Configuration Options

Edit `demo/scripts/demo/data/bigquery_config.yaml`:

```yaml
gcp:
  project_id: "${GCP_PROJECT:-context-engine-demo}"
  location: "US"

data_generation:
  row_counts:
    customers: 10000      # Reduce for faster testing
    products: 500
    orders: 100000
    order_items: 300000
    payments: 120000
    subscriptions: 8000

  # Control null percentages for realistic data
  data_quality:
    null_percentages:
      customer_company_name: 0.40
      order_promo_code: 0.80
```

### 2.4 Verify Generated Data

```bash
# Run verification
python demo/scripts/demo/data/create_bigquery_demo.py --dry-run --verify

# Check output
ls -la output/demo/data/
wc -l output/demo/data/*.csv
```

### 2.5 Clean Up BigQuery Data

```bash
# Delete demo dataset
bq rm -r -f $GCP_PROJECT:demo_raw

# Or using gcloud
gcloud alpha bq datasets delete demo_raw --project=$GCP_PROJECT --quiet
```

---

## 3. dbt Projects

### 3.1 E-commerce Analytics (Recommended)

The most comprehensive dbt project with 256 rows of seed data:

```bash
cd demo/dbt_projects/ecommerce_analytics

# Configure profiles.yml with your BigQuery credentials
# Or use the provided profiles.yml with environment variables

# Install dependencies
dbt deps

# Load seed data to BigQuery
dbt seed

# Build all models
dbt run

# Run tests
dbt test

# Generate and serve documentation
dbt docs generate
dbt docs serve
```

**Seed data files:**
| File | Rows |
|------|------|
| raw_customers.csv | 15 |
| raw_products.csv | 20 |
| raw_orders.csv | 35 |
| raw_order_items.csv | 52 |
| raw_payments.csv | 36 |
| raw_marketing_campaigns.csv | 10 |
| raw_marketing_events.csv | 68 |
| raw_customer_segments.csv | 12 |

### 3.2 Run Specific Layers

```bash
# Staging only
dbt run --select staging.*

# Specific mart
dbt run --select +marts.core.*

# Full refresh (recreate tables)
dbt run --full-refresh

# Run with specific target
dbt run --target dev
```

### 3.3 Jaffle Shop (Tutorial Project)

Classic dbt tutorial for learning:

```bash
cd demo/dbt_projects/jaffle_shop
dbt seed
dbt run
dbt test
```

### 3.4 Sales Analytics

Sales reporting project:

```bash
cd demo/dbt_projects/sales_analytics
dbt seed
dbt run
```

---

## 4. Test Fixtures

### 4.1 Using Test Fixtures in pytest

```python
# In your test file
import pytest
from pathlib import Path

# Access dbt test project
@pytest.fixture(scope="session")
def dbt_project_dir():
    """Path to dbt test project."""
    return Path(__file__).parent / "fixtures" / "dbt" / "test_project"

def test_dbt_extraction(dbt_project_dir):
    from knowledge_extraction.extractors.dbt import DbtExtractor
    extractor = DbtExtractor(project_dir=str(dbt_project_dir))
    models = list(extractor.extract_models())
    assert len(models) == 5  # Known count

# Access ontology fixtures
def test_ontology():
    import json
    fixtures_dir = Path("tests/fixtures/ontology")

    with open(fixtures_dir / "glossary_terms.json") as f:
        terms = json.load(f)

    assert len(terms) >= 30
```

### 4.2 Loading JSON Fixtures

```python
import json
from pathlib import Path

# Test scenarios
scenarios_dir = Path("tests/fixtures/test_scenarios")

# Load disambiguation scenarios
with open(scenarios_dir / "disambiguation_scenarios.json") as f:
    disambiguation_tests = json.load(f)

for test in disambiguation_tests:
    query = test["query"]
    expected = test["expected_resolution"]
    # Run your test...

# Load ontology terms
ontology_dir = Path("tests/fixtures/ontology")
with open(ontology_dir / "glossary_terms.json") as f:
    terms = json.load(f)

with open(ontology_dir / "synonym_mappings.json") as f:
    synonyms = json.load(f)
```

### 4.3 Using conftest.py Fixtures

```python
# tests/conftest.py provides common fixtures

def test_with_bigquery_client(bigquery_client):
    """Uses the bigquery_client fixture from conftest."""
    result = bigquery_client.query("SELECT 1")
    assert result is not None

def test_with_test_config(test_config):
    """Uses the test_config fixture."""
    assert test_config["gcp_project_id"] is not None
```

### 4.4 Running Specific Test Categories

```bash
# All unit tests
pytest tests/unit/

# E2E tests (requires GCP)
pytest tests/e2e/

# Specific extractor tests
pytest tests/unit/extractors/test_dbt_extractor.py

# Tests using ontology fixtures
pytest tests/unit/disambiguation/

# Run with verbose output
pytest -v tests/unit/

# Run with coverage
pytest --cov=knowledge_extraction tests/
```

---

## 5. Demo Analytics Project

### 5.1 Setup Demo Analytics

The `demo/analytics/` project transforms BigQuery demo data:

```bash
# First, generate and load BigQuery demo data
python demo/scripts/demo/data/create_bigquery_demo.py --project-id $GCP_PROJECT

# Then run the demo analytics project
cd demo_analytics
dbt deps
dbt run
```

### 5.2 Project Structure

```
demo/analytics/
├── seeds/
│   └── date_dim.csv          # Date dimension
├── models/
│   ├── staging/              # Clean demo_raw.* tables
│   ├── intermediate/         # Business logic
│   └── marts/                # Final analytics
└── dbt_project.yml
```

### 5.3 Data Flow

```
demo_raw.customers    →  stg_customers    →  dim_customers
demo_raw.orders       →  stg_orders       →  fct_orders
demo_raw.products     →  stg_products     →  dim_products
demo_raw.payments     →  stg_payments     →  (joined to fct_orders)
demo_raw.subscriptions→  stg_subscriptions→  fct_subscriptions
```

---

## 6. Troubleshooting

### 6.1 Common Issues

#### BigQuery Authentication Failed

```bash
# Re-authenticate
gcloud auth application-default login

# Verify project
gcloud config get-value project

# Set project explicitly
export GCP_PROJECT=your-project-id
```

#### dbt Profile Not Found

```bash
# Check profiles location
dbt debug

# Create profiles.yml in ~/.dbt/ or use --profiles-dir
dbt run --profiles-dir ./profiles
```

#### Test Fixtures Not Found

```python
# Use absolute paths
from pathlib import Path
fixtures_dir = Path(__file__).parent.parent / "fixtures"

# Or set PYTHONPATH
export PYTHONPATH=$PYTHONPATH:/path/to/data-context-engine
```

#### Memory Issues with Large Datasets

```bash
# Use smaller row counts
python demo/scripts/demo/data/create_bigquery_demo.py --dry-run \
    --customers 1000 \
    --orders 5000

# Or generate in batches (edit bigquery_config.yaml)
```

### 6.2 Verification Commands

```bash
# Check generated CSV files
wc -l output/demo/data/*.csv

# Verify dbt project
cd demo/dbt_projects/ecommerce_analytics
dbt debug

# Check BigQuery tables
bq ls $GCP_PROJECT:demo_raw

# Run fixture tests
pytest tests/fixtures/ -v
```

---

## 7. Common Workflows

### 7.1 New Developer Setup

```bash
# 1. Clone repository
git clone <repository-url>
cd data-context-engine

# 2. Install dependencies
pip install -e .
pip install -r requirements-dev.txt

# 3. Generate local demo data
python demo/scripts/demo/data/create_bigquery_demo.py --dry-run --customers 100

# 4. Run tests to verify setup
pytest tests/unit/ -v

# 5. (Optional) Load to BigQuery
export GCP_PROJECT=your-project-id
python demo/scripts/demo/data/create_bigquery_demo.py
```

### 7.2 Running Full E2E Demo

```bash
# 1. Generate and load BigQuery demo data
export GCP_PROJECT=your-project-id
python demo/scripts/demo/data/create_bigquery_demo.py

# 2. Run demo analytics transformations
cd demo_analytics
dbt seed && dbt run && dbt test

# 3. Run knowledge extraction
python examples/full_pipeline_example.py

# 4. Verify graph
python demo/scripts/verify_demo_graph.py
```

### 7.3 Testing a New Extractor

```bash
# 1. Use test fixtures for development
pytest tests/unit/extractors/test_your_extractor.py -v

# 2. Test with e-commerce dbt project
cd demo/dbt_projects/ecommerce_analytics
dbt seed

# 3. Run extractor against test data
python examples/dbt_extractor_example.py
```

### 7.4 Modifying Demo Data

```bash
# 1. Edit generator configuration
vim demo/scripts/demo/data/bigquery_config.yaml

# 2. Or modify generator code
vim demo/scripts/demo/data/generators/customers.py

# 3. Regenerate and verify
python demo/scripts/demo/data/create_bigquery_demo.py --dry-run --verify

# 4. Load updated data
python demo/scripts/demo/data/create_bigquery_demo.py
```

### 7.5 Adding New Test Fixtures

```python
# 1. Create fixture file in appropriate directory
# tests/fixtures/your_category/new_fixture.json

# 2. Add conftest.py fixture if needed
@pytest.fixture
def new_fixture():
    with open("tests/fixtures/your_category/new_fixture.json") as f:
        return json.load(f)

# 3. Document in tests/fixtures/README.md
```

---

## Quick Reference Card

```bash
# ================================
# DEMO DATA QUICK COMMANDS
# ================================

# Generate CSV files locally
python demo/scripts/demo/data/create_bigquery_demo.py --dry-run

# Small dataset
python demo/scripts/demo/data/create_bigquery_demo.py --dry-run --customers 100

# Load to BigQuery
python demo/scripts/demo/data/create_bigquery_demo.py

# ================================
# DBT PROJECTS
# ================================

# E-commerce project
cd demo/dbt_projects/ecommerce_analytics && dbt seed && dbt run

# Jaffle shop
cd demo/dbt_projects/jaffle_shop && dbt seed && dbt run

# ================================
# TESTS
# ================================

# All unit tests
pytest tests/unit/

# With coverage
pytest --cov=knowledge_extraction tests/

# Specific fixtures
pytest tests/unit/extractors/ -v

# ================================
# VERIFICATION
# ================================

# Check CSVs
wc -l output/demo/data/*.csv

# Check BigQuery
bq ls $GCP_PROJECT:demo_raw

# Verify dbt
dbt debug
```

---

**Last Updated:** 2025-01-28
