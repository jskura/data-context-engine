# ContextEngine Tests

This directory contains all tests for the ContextEngine knowledge extraction platform.

## Test Organization

```
tests/
├── __init__.py
├── README.md                  # This file
├── unit/                      # Unit tests (fast, isolated)
├── integration/               # Integration tests (component interactions)
├── api/                       # API tests
├── e2e/                       # End-to-end tests (full workflows)
│   ├── README.md             # Comprehensive E2E testing guide
│   └── test_*.py             # E2E test files
└── fixtures/                  # Test fixtures and test data
    ├── README.md             # Fixtures documentation
    ├── dbt/                  # dbt test project
    ├── dataform/             # Dataform test fixtures
    ├── dataplex/             # Dataplex test fixtures
    └── lineage_fixtures.py   # Shared lineage test data
```

## Test Categories

### Unit Tests (`unit/`)

**Purpose**: Test individual components in isolation

**Characteristics**:
- Fast (<1 second per test)
- No external dependencies
- Mock all I/O operations
- High coverage of edge cases

**When to Add**:
- Testing a single function/method
- Testing business logic
- Testing error handling
- Testing data transformations

**Example**:
```python
# tests/unit/test_entity.py
def test_entity_validation():
    """Unit test for entity validation logic."""
    entity = Entity(type="Table", name="customers")
    assert entity.is_valid()
```

**Running**:
```bash
# Run all unit tests
pytest tests/unit/ -v

# Run with coverage
pytest tests/unit/ --cov=context_engine --cov-report=html
```

### Integration Tests (`integration/`)

**Purpose**: Test interactions between components

**Characteristics**:
- Moderate speed (1-10 seconds per test)
- May use lightweight external services (SQLite, in-memory)
- Tests component boundaries
- Validates interfaces

**When to Add**:
- Testing multiple components together
- Testing database interactions
- Testing API integrations
- Testing plugin interfaces

**Example**:
```python
# tests/integration/test_extractor_storage.py
def test_extractor_to_storage_flow(neo4j_storage):
    """Integration test for extractor → storage flow."""
    extractor = BigQueryExtractor(config)
    entities = list(extractor.extract_entities())
    neo4j_storage.store_entities(entities)
    assert neo4j_storage.count_entities() == len(entities)
```

**Running**:
```bash
# Run all integration tests
pytest tests/integration/ -v

# Run specific integration test
pytest tests/integration/test_extractor_storage.py::test_specific_flow -v
```

### API Tests (`api/`)

**Purpose**: Test API endpoints and contracts

**Characteristics**:
- Tests REST/GraphQL APIs
- Validates request/response formats
- Tests error handling
- Tests authentication/authorization

**When to Add**:
- Adding new API endpoints
- Changing API contracts
- Testing API error responses

**Example**:
```python
# tests/api/test_graph_api.py
def test_query_entities_endpoint(api_client):
    """Test GET /api/entities endpoint."""
    response = api_client.get("/api/entities?type=Table")
    assert response.status_code == 200
    assert "entities" in response.json()
```

**Running**:
```bash
# Run all API tests
pytest tests/api/ -v
```

### End-to-End Tests (`e2e/`)

**Purpose**: Test complete workflows from end to end

**Characteristics**:
- Slow (30-60 seconds per test)
- Use real external services (BigQuery, Neo4j)
- Test full user journeys
- Validate system integration

**When to Add**:
- Testing complete extraction workflows
- Testing multi-step processes
- Validating system behavior
- Regression testing

**Example**:
```python
# tests/e2e/test_bigquery_extraction.py
@pytest.mark.e2e
@pytest.mark.requires_gcp
def test_full_bigquery_to_neo4j_workflow(bigquery_test_data, neo4j_storage):
    """E2E test: BigQuery extraction → Neo4j storage → validation."""
    # Extract from BigQuery
    extractor = BigQueryExtractor(config)
    entities = list(extractor.extract_entities())

    # Store in Neo4j
    neo4j_storage.store_entities(entities)

    # Validate results
    assert neo4j_storage.count_nodes("Dataset") == 2
    assert neo4j_storage.count_nodes("Table") == 5
```

**Documentation**: See `e2e/README.md` for comprehensive E2E testing documentation

**Running**:
```bash
# Run all E2E tests (requires GCP + Neo4j)
pytest tests/e2e/ -v

# Run without GCP tests (offline mode)
SKIP_GCP_TESTS=true pytest tests/e2e/ -v

# Run specific E2E test
pytest tests/e2e/test_bigquery_extraction.py::test_full_workflow -v
```

## Test Fixtures (`fixtures/`)

**Purpose**: Reusable test data and test projects

**Contents**:
- **dbt/**: Custom dbt test project for dbt extractor testing
- **dataform/**: Dataform test configurations
- **dataplex/**: Dataplex test fixtures
- **lineage_fixtures.py**: Shared lineage test data

**Documentation**: See `fixtures/README.md` for detailed fixture documentation

## Testing Philosophy

### Test Pyramid

Follow the test pyramid principle:

```
        /\
       /  \      E2E Tests (Few, Slow, High-value)
      /    \     ├── ~10-20 tests
     /------\    ├── 30-60s each
    /        \   └── Test critical paths
   /   INT    \
  /    TESTS   \ Integration Tests (Some, Medium, Targeted)
 /--------------\├── ~50-100 tests
/                \├── 1-10s each
/   UNIT TESTS   \└── Test component interactions
/------------------\
Unit Tests (Many, Fast, Comprehensive)
├── ~500+ tests
├── <1s each
└── Test all logic paths
```

**Rationale**:
- Many fast unit tests for broad coverage
- Moderate integration tests for interface validation
- Few E2E tests for critical workflows

### Test Independence

**Each test should be independent:**
- No shared state between tests
- Each test can run in isolation
- Order doesn't matter
- Tests can run in parallel

**How We Achieve This**:
```python
@pytest.fixture(scope="function")
def neo4j_storage(test_config, neo4j_driver):
    """Storage with automatic cleanup."""
    storage = Neo4jStorage(...)

    # BEFORE: Clear any leftover data
    _clear_neo4j_database(storage)

    yield storage  # Test runs here

    # AFTER: Clean up test data
    _clear_neo4j_database(storage)
```

### Test Data Management

**Principles**:
- **Idempotent**: Safe to run multiple times
- **Known Counts**: Predictable entity/relationship counts
- **Isolated**: Test data separate from production
- **Versioned**: Test data evolves with code

**Example**:
```python
@pytest.fixture(scope="session")
def bigquery_test_data(bigquery_client, test_config):
    """Setup BigQuery test data with known counts."""
    from scripts.setup_test_data import setup_test_data

    # Idempotent setup
    counts = setup_test_data(
        project_id=test_config["gcp_project_id"],
        row_count=20
    )

    # Returns known counts for validation
    assert counts.datasets == 2
    assert counts.tables == 5

    yield counts

    # Cleanup handled by script
```

## Configuration

### Environment Variables

Tests use environment variables from `.env.test`:

```bash
# .env.test
# Neo4j Configuration
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=your_password
NEO4J_DATABASE=test_kg  # Separate test database

# GCP Configuration
GCP_PROJECT_ID=your-test-project
GOOGLE_APPLICATION_CREDENTIALS=/path/to/test-service-account-key.json

# Test Control
SKIP_GCP_TESTS=false       # Set to true for offline testing
TEST_DATA_ROW_COUNT=20     # Size of test datasets
```

### Test Configuration File

E2E tests use `config/test_config.yaml`:

```yaml
# Test-specific settings
storage:
  type: neo4j
  uri: ${NEO4J_URI}
  database: test_kg  # Separate from production

# Sequential execution for easier debugging
parallel_execution: false
stop_on_error: true
batch_size: 100
log_level: DEBUG
```

See `config/README.md` for configuration documentation.

## Running Tests

### Run All Tests

```bash
# Run all tests (unit + integration + e2e)
pytest tests/ -v

# Run with coverage
pytest tests/ --cov=context_engine --cov-report=html
```

### Run by Category

```bash
# Unit tests only (fast)
pytest tests/unit/ -v

# Integration tests
pytest tests/integration/ -v

# E2E tests (slow, requires services)
pytest tests/e2e/ -v
```

### Run by Marker

```bash
# Run only E2E tests
pytest -m e2e -v

# Run only GCP tests
pytest -m requires_gcp -v

# Run only dbt tests
pytest -m requires_dbt -v

# Skip slow tests
pytest -m "not slow" -v
```

### Run Specific Tests

```bash
# Run specific test file
pytest tests/e2e/test_bigquery_extraction.py -v

# Run specific test function
pytest tests/e2e/test_bigquery_extraction.py::test_full_workflow -v

# Run tests matching pattern
pytest -k "bigquery" -v
```

### Parallel Execution

```bash
# Run tests in parallel (4 workers)
pytest tests/ -n 4

# Note: E2E tests should not run in parallel (use sequential)
pytest tests/e2e/ -v  # Sequential by default
```

## Test Markers

Tests use pytest markers for categorization:

```python
@pytest.mark.e2e                    # End-to-end test
@pytest.mark.requires_gcp           # Requires GCP credentials
@pytest.mark.requires_dbt           # Requires dbt project
@pytest.mark.slow                   # Slow test (>10s)
@pytest.mark.integration            # Integration test
@pytest.mark.unit                   # Unit test
```

**Registered Markers** (in `pytest.ini`):
```ini
[pytest]
markers =
    e2e: End-to-end tests requiring full infrastructure
    requires_gcp: Tests requiring GCP credentials and resources
    requires_dbt: Tests requiring dbt project and artifacts
    slow: Slow-running tests (>10 seconds)
    integration: Integration tests
    unit: Unit tests
```

**Usage**:
```bash
# Run only E2E tests
pytest -m e2e -v

# Skip GCP tests (offline mode)
pytest -m "not requires_gcp" -v

# Run fast tests only
pytest -m "not slow" -v
```

## Test Coverage

### Coverage Targets

**Overall Coverage**: 80%+
- **Unit Tests**: 90%+ line coverage
- **Integration Tests**: 70%+ coverage of integration points
- **E2E Tests**: 100% coverage of critical paths

### Running with Coverage

```bash
# Generate HTML coverage report
pytest tests/ --cov=context_engine --cov-report=html

# View report
open htmlcov/index.html

# Show missing lines
pytest tests/ --cov=context_engine --cov-report=term-missing
```

### Coverage by Component

```bash
# Coverage for specific module
pytest tests/ --cov=context_engine.extractors --cov-report=term-missing

# Coverage for BigQuery extractor
pytest tests/e2e/test_bigquery_extraction.py \
    --cov=context_engine.extractors.bigquery \
    --cov-report=html
```

## Test Data

### BigQuery Test Data

Created by `demo/scripts/setup_test_data.py`:

**Datasets**: 2
- `test_analytics`: Business/analytics data
- `test_raw`: Raw event/log data

**Tables**: 6
- `test_analytics.customers` (20 rows)
- `test_analytics.orders` (40 rows)
- `test_analytics.products` (15 rows)
- `test_analytics.customer_orders` (view)
- `test_raw.events` (100 rows, partitioned)
- `test_raw.logs` (60 rows)

**Expected Extraction**: ~75-100 entities, ~150-200 relationships

See `demo/scripts/README.md` for test data setup documentation.

### dbt Test Project

Located in `tests/fixtures/dbt/test_project/`:

**Models**: 5
- 3 staging models (views)
- 2 mart models (tables)

**Expected Extraction**: ~15-20 entities (models, columns, tests)

See `tests/fixtures/dbt/README.md` for dbt test project documentation.

## CI/CD Integration

### GitHub Actions

```yaml
# .github/workflows/test.yml
name: Tests

on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v2

      # Unit and integration tests (no GCP required)
      - name: Run Unit Tests
        run: pytest tests/unit/ -v

      - name: Run Integration Tests
        run: pytest tests/integration/ -v

      # E2E tests (with GCP credentials)
      - name: Run E2E Tests
        env:
          GCP_PROJECT_ID: ${{ secrets.GCP_PROJECT_ID }}
          GOOGLE_APPLICATION_CREDENTIALS: ${{ secrets.GCP_SA_KEY }}
        run: pytest tests/e2e/ -v
```

### Pre-commit Hooks

```yaml
# .pre-commit-config.yaml
repos:
  - repo: local
    hooks:
      - id: pytest-unit
        name: pytest-unit
        entry: pytest tests/unit/
        language: system
        pass_filenames: false
        always_run: true
```

## Troubleshooting

### Tests Fail with "No module named 'context_engine'"

```bash
# Solution: Install package in editable mode
pip install -e .

# Or set PYTHONPATH
export PYTHONPATH="${PYTHONPATH}:${PWD}"
```

### E2E Tests Fail with GCP Authentication Error

```bash
# Solution 1: Check credentials file
echo $GOOGLE_APPLICATION_CREDENTIALS
cat $GOOGLE_APPLICATION_CREDENTIALS  # Should be valid JSON

# Solution 2: Use gcloud auth
gcloud auth application-default login

# Solution 3: Skip GCP tests
export SKIP_GCP_TESTS=true
pytest tests/e2e/ -v
```

### Neo4j Connection Refused

```bash
# Solution 1: Check Neo4j Desktop is running
# Open Neo4j Desktop and verify your database is started

# Solution 2: Start Neo4j via Desktop
# - Open Neo4j Desktop application
# - Create a new database or select existing one
# - Click "Start" to run the database

# Solution 3: Check connection string
echo $NEO4J_URI  # Should be bolt://localhost:7687
```

**Note**: This project uses Neo4j Desktop (not Docker) for local development.

### Tests Leave Data in Neo4j

```bash
# Solution: Manually clear test database via Neo4j Browser
# 1. Open Neo4j Desktop and click "Open Browser" for your database
# 2. Run this Cypher query to clear all data:
MATCH ()-[r]->() DELETE r;
MATCH (n) DELETE n;

# Or restart with fresh database:
# 1. Stop the database in Neo4j Desktop
# 2. Delete and recreate the database
# 3. Start the database again
```

### dbt Tests Fail with "Project not found"

```bash
# Solution: Check dbt project location
ls tests/fixtures/dbt/test_project/dbt_project.yml

# Should exist. If not, check git status
git status tests/fixtures/dbt/
```

## Best Practices

### Writing Good Tests

**DO**:
- ✅ Test one thing per test
- ✅ Use descriptive test names (`test_bigquery_extraction_with_partitioned_tables`)
- ✅ Include docstrings explaining what's being tested
- ✅ Use fixtures for setup/teardown
- ✅ Assert on specific values, not just "truthy"
- ✅ Test error cases, not just happy paths

**DON'T**:
- ❌ Share state between tests
- ❌ Use sleep() for timing (use proper waiting)
- ❌ Hardcode paths or credentials
- ❌ Leave test data in external services
- ❌ Skip cleanup in finally/teardown
- ❌ Test implementation details (test behavior)

### Test Organization

```python
# Good: Organized by feature
tests/
├── unit/
│   ├── extractors/
│   │   ├── test_bigquery_extractor.py
│   │   └── test_dbt_extractor.py
│   └── storage/
│       └── test_neo4j_storage.py

# Bad: Flat structure
tests/
├── test1.py
├── test2.py
└── test_everything.py
```

### Fixture Design

```python
# Good: Scoped appropriately
@pytest.fixture(scope="session")  # Expensive, shared
def bigquery_client():
    return bigquery.Client()

@pytest.fixture(scope="function")  # Clean state per test
def neo4j_storage():
    storage = Neo4jStorage()
    yield storage
    storage.clear()

# Bad: Everything is session-scoped
@pytest.fixture(scope="session")  # Wrong! Causes test interdependence
def neo4j_storage():
    return Neo4jStorage()
```

## Related Documentation

- **E2E Tests**: `e2e/README.md` (comprehensive E2E testing guide)
- **Test Fixtures**: `fixtures/README.md` (fixtures documentation)
- **Test Configuration**: `../config/README.md` (test_config.yaml)
- **Test Data Setup**: `../demo/scripts/README.md` (setup_test_data.py)
- **TDD**: `../docs/tdd/E2E_TESTING_TDD.md` (Phase 10 specification)
- **ADRs**: `../docs/adr/` (testing architecture decisions)

## Contributing

### Adding New Tests

1. **Determine test type** (unit/integration/e2e)
2. **Create test file** in appropriate directory
3. **Follow naming convention** (`test_*.py`)
4. **Add appropriate markers** (`@pytest.mark.e2e`, etc.)
5. **Use existing fixtures** when possible
6. **Document test purpose** in docstring
7. **Run locally** before committing

### Adding New Fixtures

1. **Add to conftest.py** (in appropriate directory)
2. **Choose appropriate scope** (session/function)
3. **Include cleanup** (teardown logic)
4. **Document parameters** and return values
5. **Add examples** in docstring

### Updating Test Data

1. **Update setup_test_data.py** script
2. **Update expected counts** in test assertions
3. **Update documentation** (demo/scripts/README.md)
4. **Test locally** before committing
5. **Update E2E tests** if schema changes

---

**Last Updated**: 2024-01-23
**Test Count**: 50+ tests across all categories
**Coverage**: 80%+ overall

