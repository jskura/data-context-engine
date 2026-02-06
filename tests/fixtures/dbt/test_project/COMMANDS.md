# dbt Commands Reference

Quick reference for common dbt commands in this test project.

## Setup Commands

### Install dbt
```bash
pip install dbt-bigquery>=1.5.0
```

### Configure profiles
```bash
# Copy example profiles
cp profiles.yml.example ~/.dbt/profiles.yml

# Edit with your values
# - Update project: "your-gcp-project-id"
# - Update keyfile: "/path/to/key.json"

# Or set environment variable
export DBT_PROFILES_DIR=$(pwd)
```

### Verify connection
```bash
dbt debug
# Should show: "All checks passed!"
```

## Development Commands

### Compile models (generates manifest.json)
```bash
dbt compile

# Generated: target/manifest.json
# Contains: Full project graph, dependencies, tests
```

### Run models (creates tables/views in BigQuery)
```bash
# Run all models
dbt run

# Run specific model
dbt run --select stg_customers

# Run models and descendants
dbt run --select stg_customers+

# Run models and ancestors
dbt run --select +customer_metrics
```

### Test models
```bash
# Run all tests
dbt test

# Test specific model
dbt test --select stg_customers

# Test specific column
dbt test --select stg_customers,column:customer_id
```

### Generate documentation (creates catalog.json)
```bash
dbt docs generate

# Generated: target/catalog.json
# Contains: Table and column metadata from BigQuery

# Serve documentation locally
dbt docs serve
# Opens browser to http://localhost:8080
```

## Useful Commands

### Show project graph
```bash
dbt ls
# Lists all models, sources, tests

dbt ls --select staging
# Lists only staging models
```

### Show compiled SQL
```bash
dbt show --select stg_customers
# Shows what SQL will be executed
```

### Clean generated files
```bash
dbt clean
# Removes target/ and dbt_packages/ directories
```

### Install packages
```bash
dbt deps
# Installs packages from packages.yml
# (We don't use packages, so this is a no-op)
```

## Model-Specific Commands

### Staging Models
```bash
# Run all staging models
dbt run --select staging

# Test all staging models
dbt test --select staging
```

### Marts Models
```bash
# Run all marts models
dbt run --select marts

# Run marts that depend on staging
dbt run --select staging+ --exclude staging
```

### Incremental Builds
```bash
# Full refresh (rebuild all tables)
dbt run --full-refresh

# Only changed models (uses state)
dbt run --select state:modified --state ./target
```

## Testing Commands

### Run specific test types
```bash
# Only uniqueness tests
dbt test --select test_type:unique

# Only not_null tests
dbt test --select test_type:not_null

# Only relationship tests
dbt test --select test_type:relationships

# Only custom tests
dbt test --select test_type:generic
```

### Run tests by tag
```bash
dbt test --select tag:staging
dbt test --select tag:data_quality
```

## Debugging Commands

### Show logs
```bash
# View recent logs
cat logs/dbt.log

# Follow logs in real-time
tail -f logs/dbt.log
```

### Show compiled queries
```bash
# See what SQL dbt generated
cat target/compiled/context_engine_test/models/marts/customer_metrics.sql
```

### Validate project configuration
```bash
dbt parse
# Parses dbt_project.yml and model files
# Reports any configuration errors
```

## Environment Variables

Useful environment variables for this project:

```bash
# Use profiles.yml from current directory
export DBT_PROFILES_DIR=$(pwd)

# Override GCP project
export GCP_PROJECT_ID=my-test-project

# Override service account key
export TEST_SERVICE_ACCOUNT_KEY=/path/to/key.json

# Enable debug logging
export DBT_LOG_LEVEL=debug

# Disable version checking
export DBT_VERSION_CHECK=false
```

## Typical Workflow

### Initial setup
```bash
# 1. Create test data in BigQuery
python ../../../../demo/scripts/setup_test_data.py \
    --project-id context-engine-test

# 2. Configure dbt profiles
cp profiles.yml.example ~/.dbt/profiles.yml
# Edit with your values

# 3. Test connection
dbt debug

# 4. Compile and run
dbt compile
dbt run
dbt docs generate
```

### After making changes
```bash
# 1. Recompile
dbt compile

# 2. Run changed models
dbt run --select state:modified

# 3. Test
dbt test --select state:modified

# 4. Regenerate docs
dbt docs generate
```

### For E2E testing
```bash
# Generate fresh artifacts
dbt clean
dbt compile
dbt run
dbt docs generate

# Now run Python E2E tests
pytest tests/e2e/test_dbt_extraction.py -v
```

## Artifacts Location

All generated artifacts are in `target/`:

```
target/
├── manifest.json       # Full project graph (used by DbtExtractor)
├── catalog.json        # Column metadata from BigQuery
├── run_results.json    # Results of last 'dbt run'
├── test_results.json   # Results of last 'dbt test'
├── compiled/           # Compiled SQL for all models
│   └── context_engine_test/
│       └── models/
│           ├── staging/
│           └── marts/
└── run/                # Actual SQL that was executed
    └── context_engine_test/
        └── models/
            ├── staging/
            └── marts/
```

## Common Issues

### "Could not find profile named 'test_project'"
**Solution**: Copy profiles.yml.example to ~/.dbt/profiles.yml and edit

### "Permission denied" on BigQuery
**Solution**: Verify service account has BigQuery Admin or Data Editor role

### "Table not found: test_analytics.customers"
**Solution**: Run `python demo/scripts/setup_test_data.py` to create source tables

### "Database Error in model stg_customers"
**Solution**: Check that GCP_PROJECT_ID in profiles.yml matches actual project

## Additional Resources

- dbt Documentation: https://docs.getdbt.com/
- dbt-bigquery Plugin: https://docs.getdbt.com/reference/warehouse-setups/bigquery-setup
- dbt Jinja Reference: https://docs.getdbt.com/reference/dbt-jinja-functions
