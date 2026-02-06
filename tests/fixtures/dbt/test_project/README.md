# ContextEngine dbt Test Project

This is a minimal dbt project specifically designed for testing the DbtExtractor plugin.

## Purpose

This project provides a controlled, stable test environment that:
- Has known model counts and relationships (for validation)
- Uses the BigQuery test data created by `demo/scripts/setup_test_data.py`
- Will not change due to upstream dependencies (unlike jaffle_shop)
- Covers key dbt features we need to extract:
  - Source definitions
  - Staging models (views)
  - Mart models (tables)
  - Column-level lineage
  - Model tests
  - Documentation

## Project Structure

```
test_project/
├── dbt_project.yml          # Project configuration
├── profiles.yml             # BigQuery connection profile
├── models/
│   ├── sources.yml          # Source definitions for BigQuery tables
│   ├── staging/             # Staging layer (views)
│   │   ├── _staging.yml     # Model documentation and tests
│   │   ├── stg_customers.sql
│   │   ├── stg_orders.sql
│   │   └── stg_products.sql
│   └── marts/               # Marts layer (tables)
│       ├── _marts.yml       # Model documentation and tests
│       ├── customer_metrics.sql
│       └── order_summary.sql
└── tests/
    └── assert_positive_values.sql  # Custom generic test

```

## Data Flow

```
BigQuery Sources              dbt Staging                dbt Marts
================              ===========                =========
test_analytics.customers  →   stg_customers          →   customer_metrics
test_analytics.orders     →   stg_orders             →   order_summary
test_analytics.products   →   stg_products           →   (joined in marts)
```

## Expected Extraction Results

After running DbtExtractor on this project, we expect:

### Entities
- **Sources**: 3 (customers, orders, products)
- **Models**: 5 (3 staging + 2 marts)
- **Columns**: ~30-40 (depends on model definitions)
- **Tests**: ~10 (unique, not_null, relationships, custom)

### Relationships
- **DEPENDS_ON**: ~5 (model → source/model dependencies)
- **HAS_COLUMN**: ~30-40 (model → column relationships)
- **HAS_TEST**: ~10 (model/column → test relationships)

### Total Expected
- **Entities**: ~50-60
- **Relationships**: ~45-55

## Usage

### 1. Set Up Environment

```bash
# Install dbt-bigquery
pip install dbt-bigquery

# Copy and configure profiles
cp profiles.yml.example ~/.dbt/profiles.yml
# Edit ~/.dbt/profiles.yml with your GCP project ID and credentials
```

### 2. Create Test Data in BigQuery

```bash
# This must be run BEFORE dbt commands
python demo/scripts/setup_test_data.py --project-id your-gcp-project
```

### 3. Run dbt Commands

```bash
cd tests/fixtures/dbt/test_project

# Install dependencies (if any)
dbt deps

# Compile models (generates manifest.json)
dbt compile

# Run models (creates tables/views in BigQuery)
dbt run

# Test models
dbt test

# Generate documentation (creates catalog.json)
dbt docs generate
```

### 4. Generated Artifacts

After running dbt commands, these files are created in `target/`:
- `manifest.json` - Complete project graph (used by DbtExtractor)
- `catalog.json` - Column metadata (used by DbtExtractor)
- `run_results.json` - Test and run results

## Configuration

### profiles.yml

Uses environment variables from `.env.test`:
```yaml
test_project:
  target: test
  outputs:
    test:
      type: bigquery
      method: service-account
      project: "{{ env_var('GCP_PROJECT_ID') }}"
      dataset: dbt_test_models
      keyfile: "{{ env_var('TEST_SERVICE_ACCOUNT_KEY') }}"
```

### dbt_project.yml

Key settings:
- Staging models: Materialized as views
- Mart models: Materialized as tables
- All models tagged appropriately
- Column-level tests enabled

## Maintenance

This project is intentionally minimal and should remain stable:
- **DO NOT** add dependencies on external dbt packages (like dbt-utils)
- **DO NOT** use complex macros or Jinja (keep it simple)
- **DO** keep model count low (5-10 models max)
- **DO** ensure models have clear lineage relationships

## Version Compatibility

Designed for:
- dbt-core >= 1.5.0
- dbt-bigquery >= 1.5.0
- Python >= 3.9

## Related Files

- `demo/scripts/setup_test_data.py` - Creates BigQuery source tables
- `config/test_config.yaml` - DbtExtractor configuration
- `tests/e2e/test_dbt_extraction.py` - E2E tests for this project
