# End-to-End Tests for ContextEngine

This directory contains comprehensive end-to-end tests that validate the complete extraction pipeline and graph traversal strategy using real BigQuery, dbt, and Neo4j instances.

## Overview

The E2E test suite validates:
- **Full workflow**: Complete extraction from source to graph
- **BigQuery extraction**: Dataset, table, view, column metadata
- **dbt extraction**: Models, sources, lineage, tests
- **Cross-extractor linkage**: Entity resolution and SAME_AS relationships
- **Error handling**: Graceful failure handling
- **Performance**: Extraction speed benchmarks
- **Graph Traversal Strategy**: Entry points, algorithms, context generation

## Graph Traversal Tests

The traversal test suite (`test_*_e2e.py` files) validates:

| File | Purpose |
|------|---------|
| `conftest_traversal.py` | Fixtures and demo data loading |
| `test_traversal_e2e.py` | Entry points, algorithms, paths |
| `test_fast_api_e2e.py` | Fast API endpoints + performance (<200ms) |
| `test_deep_api_e2e.py` | Deep API context generation (<5s) |
| `test_embedding_e2e.py` | Embedding similarity search |
| `test_learning_e2e.py` | Adaptive learning system |
| `test_explainability_e2e.py` | Explanation quality |
| `test_business_questions_e2e.py` | 63 business questions validation |

### Running Traversal Tests

```bash
# All traversal tests
pytest tests/e2e/test_*_e2e.py -v -m e2e

# Fast API performance
pytest tests/e2e/test_fast_api_e2e.py -v -m performance

# Business questions
pytest tests/e2e/test_business_questions_e2e.py -v
```

### Traversal Test Success Criteria

| Category | Metric | Target |
|----------|--------|--------|
| Disambiguation | Correct ambiguity detection | >85% |
| Path Discovery | Correct multi-hop paths | >80% |
| Role Context | Correct role-based defaults | >90% |
| Fast API Latency | p99 response time | <200ms |
| Deep API Latency | p99 response time | <5s |

## Prerequisites

### Required Infrastructure

1. **Neo4j Database**
   - Run Neo4j Desktop manually (not Docker)
   - Create or select a database and start it
   - Default connection: `bolt://localhost:7687`

2. **Google Cloud Platform Access**
   - GCP project with BigQuery enabled
   - Service account key OR Application Default Credentials
   - Permissions: BigQuery Data Editor, BigQuery Job User

3. **dbt Test Project**
   - Located in `tests/fixtures/dbt/test_project/`
   - Must be compiled (`dbt compile`) and documented (`dbt docs generate`)

### Environment Setup

1. **Create .env.test** from template:
   ```bash
   cp .env.test.example .env.test
   ```

2. **Configure .env.test**:
   ```bash
   # Neo4j
   NEO4J_URI=bolt://localhost:7687
   NEO4J_USER=neo4j
   NEO4J_PASSWORD=your_password
   NEO4J_DATABASE=test_kg

   # GCP
   GCP_PROJECT_ID=your-test-project
   TEST_SERVICE_ACCOUNT_KEY=/path/to/service-account-key.json

   # dbt (defaults to tests/fixtures/dbt/test_project)
   TEST_DBT_PROJECT_DIR=./tests/fixtures/dbt/test_project

   # Test settings
   LOG_LEVEL=DEBUG
   SKIP_GCP_TESTS=false
   TEST_DATA_ROW_COUNT=20
   ```

3. **Set up BigQuery test data**:
   ```bash
   python demo/scripts/setup_test_data.py --project-id your-test-project
   ```

4. **Set up dbt test project**:
   ```bash
   cd tests/fixtures/dbt/test_project
   ./setup.sh
   # Or manually:
   # - Configure profiles.yml
   # - Run: dbt compile && dbt run && dbt docs generate
   ```

5. **Install test dependencies**:
   ```bash
   pip install pytest pytest-cov python-dotenv neo4j google-cloud-bigquery
   ```

## Running Tests

### Run All E2E Tests

```bash
# From project root
pytest tests/e2e/ -v

# With coverage
pytest tests/e2e/ -v --cov=context_engine --cov-report=html
```

### Run Specific Test Categories

```bash
# Full workflow tests only
pytest tests/e2e/test_full_extraction_workflow.py -v

# BigQuery extraction tests
pytest tests/e2e/test_bigquery_extraction.py -v

# dbt extraction tests
pytest tests/e2e/test_dbt_extraction.py -v

# Cross-extractor linkage tests
pytest tests/e2e/test_cross_extractor_linkage.py -v

# Error handling tests
pytest tests/e2e/test_error_handling.py -v
```

### Run by Marker

```bash
# Run all E2E tests
pytest -m e2e -v

# Run only GCP tests
pytest -m requires_gcp -v

# Skip GCP tests (use mocks)
pytest -m "e2e and not requires_gcp" -v

# Run only performance tests
pytest -m performance -v

# Skip slow tests
pytest -m "not slow" -v
```

### Run Specific Tests

```bash
# Single test
pytest tests/e2e/test_full_extraction_workflow.py::TestFullExtractionWorkflow::test_bigquery_extraction_workflow -v

# Test class
pytest tests/e2e/test_bigquery_extraction.py::TestBigQueryExtraction -v
```

## Test Structure

### Test Files

```
tests/e2e/
├── __init__.py
├── conftest.py                          # Pytest fixtures
├── pytest.ini                           # Pytest configuration
├── README.md                            # This file
├── test_full_extraction_workflow.py     # Complete pipeline tests
├── test_bigquery_extraction.py          # BigQuery data quality tests
├── test_dbt_extraction.py               # dbt data quality tests
├── test_cross_extractor_linkage.py      # Entity resolution tests
└── test_error_handling.py               # Error scenario tests
```

### Fixtures (conftest.py)

Available pytest fixtures:

**Configuration**:
- `load_test_env`: Loads .env.test automatically
- `test_config`: Test configuration dictionary

**Neo4j**:
- `neo4j_driver`: Session-scoped Neo4j driver (connection pool)
- `neo4j_storage`: Function-scoped storage with auto-cleanup
- `neo4j_session`: Direct Cypher query access
- `neo4j_query_helpers`: Helper class for common queries

**BigQuery**:
- `bigquery_client`: Session-scoped BigQuery client
- `bigquery_test_data`: Automatic test data setup/cleanup
- `bigquery_query_helper`: Simple query execution

**dbt**:
- `dbt_project_dir`: Path to dbt test project
- `dbt_artifacts`: Validated paths to manifest.json, catalog.json

## Test Data

### BigQuery Test Data (demo/scripts/setup_test_data.py)

The `TestDataManager` creates:

**Datasets** (2):
- `test_analytics`: Business data
- `test_raw`: Event/log data

**Tables** (6):
- `test_analytics.customers` (20 rows) - Contains PII for detection testing
- `test_analytics.orders` (40 rows) - References customers and products
- `test_analytics.products` (15 rows) - Product catalog
- `test_analytics.customer_orders` (view) - Joins 3 tables (tests view lineage)
- `test_raw.events` (100 rows) - Partitioned + clustered (tests metadata extraction)
- `test_raw.logs` (60 rows) - Application logs

**Expected Extraction Results**:
- Entities: ~75-100 (2 datasets, 5 tables, 1 view, ~40 columns)
- Relationships: ~150-200 (HAS_COLUMN ~40, CONTAINS ~5, DERIVED_FROM ~3)

### dbt Test Project (tests/fixtures/dbt/test_project)

The custom dbt project includes:

**Sources** (3):
- test_analytics.customers
- test_analytics.orders
- test_analytics.products

**Staging Models** (3 views):
- stg_customers
- stg_orders
- stg_products

**Marts Models** (2 tables):
- customer_metrics (aggregated customer KPIs)
- order_summary (denormalized orders with 3-way join)

**Expected Extraction Results**:
- Sources: 3
- Models: 5
- Columns: ~30-40
- Tests: ~10
- Total entities: ~50-60
- Total relationships: ~45-55

## Performance Targets

Defined in .env.test:
- BigQuery extraction: <60 seconds
- dbt extraction: <60 seconds
- Total extraction: <120 seconds
- Minimum entities: 75
- Minimum relationships: 150

## Troubleshooting

### Tests Fail with "Neo4j connection refused"

**Solution**: Start Neo4j Desktop
- Open Neo4j Desktop application
- Start your database instance
- Verify connection at `bolt://localhost:7687`

### Tests Fail with "GCP_PROJECT_ID not set"

**Solution**: Configure .env.test
```bash
cp .env.test.example .env.test
# Edit .env.test with your GCP project ID
```

### Tests Fail with "manifest.json not found"

**Solution**: Compile dbt project
```bash
cd tests/fixtures/dbt/test_project
dbt compile
dbt docs generate
```

### Tests Fail with "Table not found: test_analytics.customers"

**Solution**: Create BigQuery test data
```bash
python demo/scripts/setup_test_data.py --project-id your-gcp-project
```

### Tests are Very Slow

**Options**:
1. Skip GCP tests: `export SKIP_GCP_TESTS=true`
2. Use smaller row count: `export TEST_DATA_ROW_COUNT=5`
3. Skip slow tests: `pytest -m "not slow"`

### Permission Denied Errors from BigQuery

**Solution**: Verify service account has required roles:
- BigQuery Data Editor
- BigQuery Job User

Or use Application Default Credentials:
```bash
gcloud auth application-default login
# Set USE_ADC=true in .env.test
```

## CI/CD Integration

### GitHub Actions Example

```yaml
name: E2E Tests

on: [push, pull_request]

jobs:
  e2e:
    runs-on: ubuntu-latest

    services:
      neo4j:
        image: neo4j:5.10
        env:
          NEO4J_AUTH: neo4j/test_password
        ports:
          - 7687:7687

    steps:
      - uses: actions/checkout@v3

      - name: Set up Python
        uses: actions/setup-python@v4
        with:
          python-version: '3.11'

      - name: Install dependencies
        run: |
          pip install -r requirements.txt
          pip install pytest pytest-cov

      - name: Configure test environment
        run: |
          cp .env.test.example .env.test
          # Set GCP credentials from secrets

      - name: Run E2E tests
        run: pytest tests/e2e/ -v --cov=context_engine
        env:
          NEO4J_PASSWORD: test_password
          SKIP_GCP_TESTS: ${{ secrets.GCP_PROJECT_ID == '' }}
```

## Documentation

- **Technical Specification**: `docs/tdd/E2E_TESTING_TDD.md`
- **Risk Analysis**: `docs/tdd/E2E_TESTING_CRITICAL_ANALYSIS.md`
- **dbt Project**: `tests/fixtures/dbt/test_project/README.md`
- **Test Data Manager**: `demo/scripts/setup_test_data.py`

## Contributing

When adding new E2E tests:

1. **Follow naming convention**: `test_<feature>.py`
2. **Use appropriate markers**: `@pytest.mark.e2e`, `@pytest.mark.requires_gcp`, etc.
3. **Use fixtures**: Don't create connections manually
4. **Clean up**: Use function-scoped fixtures for automatic cleanup
5. **Document**: Add docstrings explaining what is tested
6. **Assert clearly**: Use descriptive assertion messages
7. **Update this README**: If adding new test categories

## Support

For issues or questions:
- Check troubleshooting section above
- Review test output and logs
- Check fixture setup in conftest.py
- Verify .env.test configuration
- Review technical docs in docs/tdd/
