# Test Fixtures

> **See also:** [demo/data/README.md](../../demo/data/README.md) for the consolidated demo data hub with links to all data sets, and [DEMO_DATA_INDEX.md](../../demo/data/DEMO_DATA_INDEX.md) for a complete inventory of all test data.

This directory contains reusable test data, test projects, and fixtures for ContextEngine tests.

## Directory Structure

```
fixtures/
├── README.md                  # This file
├── __init__.py
├── dbt/                       # dbt test project and fixtures
│   ├── README.md             # dbt fixtures documentation
│   └── test_project/         # Custom dbt test project
│       ├── README.md         # Project documentation
│       ├── dbt_project.yml
│       ├── models/           # dbt models
│       └── sources.yml
├── dataform/                  # Dataform test fixtures
├── dataplex/                  # Dataplex test fixtures
└── lineage_fixtures.py        # Shared lineage test data
```

## Fixture Categories

### dbt Fixtures (`dbt/`)

**Purpose**: Custom dbt test project for testing DbtExtractor

**Contents**:
- Minimal dbt project with 5 models (3 staging + 2 marts)
- BigQuery-native configuration
- Sources referencing BigQuery test data
- Complete lineage for testing

**Documentation**: See `dbt/README.md` for detailed documentation

**Usage**:
```python
@pytest.fixture(scope="session")
def dbt_project_dir():
    """Path to dbt test project."""
    return Path(__file__).parent / "fixtures" / "dbt" / "test_project"

def test_dbt_extraction(dbt_project_dir):
    extractor = DbtExtractor(project_dir=str(dbt_project_dir))
    models = list(extractor.extract_models())
    assert len(models) == 5
```

**Why Custom Project**:
- Avoids version drift (jaffle_shop updates break tests)
- Full control over schema and lineage
- BigQuery-native (not DuckDB)
- Minimal complexity for targeted testing

See **ADR-008** for decision rationale.

### Dataform Fixtures (`dataform/`)

**Purpose**: Test data for Dataform extractor testing

**Status**: To be implemented

**Planned Contents**:
- Minimal Dataform project
- SQLX definitions
- Assertions and dependencies
- BigQuery configuration

### Dataplex Fixtures (`dataplex/`)

**Purpose**: Test data for Dataplex Catalog extractor testing

**Contents**:
- Mock Dataplex API responses
- Sample catalog entries
- Test lake/zone configurations

**Usage**:
```python
# Load mock Dataplex responses
from tests.fixtures.dataplex import mock_catalog_entries

def test_dataplex_extraction(mock_dataplex_client):
    extractor = DataplexExtractor(client=mock_dataplex_client)
    entries = list(extractor.extract_entries())
    assert len(entries) > 0
```

### Lineage Fixtures (`lineage_fixtures.py`)

**Purpose**: Shared lineage test data used across multiple test files

**Contents**:
```python
# tests/fixtures/lineage_fixtures.py

# Sample lineage graph for testing
SAMPLE_LINEAGE = {
    "nodes": [
        {"id": "table1", "type": "Table", "name": "customers"},
        {"id": "table2", "type": "Table", "name": "orders"},
        {"id": "view1", "type": "View", "name": "customer_orders"},
    ],
    "edges": [
        {"from": "table1", "to": "view1", "type": "USED_BY"},
        {"from": "table2", "to": "view1", "type": "USED_BY"},
    ]
}

# Sample SQL with known lineage
LINEAGE_SQL_CASES = [
    {
        "sql": "SELECT * FROM customers c JOIN orders o ON c.id = o.customer_id",
        "expected_sources": ["customers", "orders"],
        "expected_joins": [("customers", "orders")]
    },
    # ... more cases
]
```

**Usage**:
```python
from tests.fixtures.lineage_fixtures import SAMPLE_LINEAGE, LINEAGE_SQL_CASES

def test_lineage_parsing():
    for case in LINEAGE_SQL_CASES:
        result = parse_sql_lineage(case["sql"])
        assert result.sources == case["expected_sources"]
```

## Fixture Design Principles

### 1. Idempotency

Fixtures should be safe to run multiple times:

```python
# Good: Idempotent setup
@pytest.fixture(scope="session")
def bigquery_test_data(bigquery_client):
    """Setup test data (idempotent)."""
    # Cleanup first (safe even if doesn't exist)
    cleanup_test_datasets(bigquery_client)

    # Create fresh test data
    setup_test_datasets(bigquery_client)

    yield

    # Cleanup after (idempotent)
    cleanup_test_datasets(bigquery_client)

# Bad: Assumes clean state
@pytest.fixture(scope="session")
def bigquery_test_data(bigquery_client):
    """Setup test data."""
    # Assumes datasets don't exist - fails on retry
    create_datasets(bigquery_client)  # Fails if exists
```

### 2. Known Counts

Test data should have predictable, known counts for validation:

```python
# Good: Known counts
@pytest.fixture(scope="session")
def bigquery_test_data():
    """Setup BigQuery test data with known counts."""
    counts = setup_test_data(project_id="test", row_count=20)

    # Returns known counts
    assert counts.datasets == 2
    assert counts.tables == 5
    assert counts.columns == 40

    yield counts  # Tests can validate against these counts

# Tests can assert exact counts
def test_extraction(bigquery_test_data):
    entities = extract_bigquery_entities()
    assert len(entities) == bigquery_test_data.total_entities
```

### 3. Appropriate Scoping

Choose fixture scope based on setup cost and state requirements:

**Session Scope**: Expensive, shared resources
```python
@pytest.fixture(scope="session")
def bigquery_client():
    """BigQuery client (shared across all tests)."""
    return bigquery.Client()

@pytest.fixture(scope="session")
def bigquery_test_data(bigquery_client):
    """Test data (setup once, used by all tests)."""
    setup_test_data(bigquery_client)
    yield
    cleanup_test_data(bigquery_client)
```

**Function Scope**: Test isolation, clean state
```python
@pytest.fixture(scope="function")
def neo4j_storage(neo4j_driver):
    """Neo4j storage (fresh for each test)."""
    storage = Neo4jStorage(driver=neo4j_driver)

    # Clear before test
    storage.clear()

    yield storage

    # Clear after test
    storage.clear()
    storage.close()
```

### 4. Lazy Loading

Skip expensive setup when tests are filtered out:

```python
# Good: Lazy loading with skip
@pytest.fixture(scope="session")
def bigquery_test_data(test_config):
    """Setup BigQuery test data (skips if GCP tests disabled)."""
    if test_config.get("skip_gcp_tests"):
        pytest.skip("GCP tests disabled (SKIP_GCP_TESTS=true)")

    # Only runs if GCP tests are enabled
    return setup_test_data()

# Bad: Always runs setup
@pytest.fixture(scope="session")
def bigquery_test_data():
    """Setup BigQuery test data."""
    # Runs even for unit tests that don't need it
    return setup_test_data()
```

### 5. Clear Cleanup

Always clean up resources, even on failure:

```python
# Good: Cleanup in finally/yield
@pytest.fixture
def temp_file():
    """Temporary file with guaranteed cleanup."""
    file_path = create_temp_file()

    yield file_path

    # Cleanup always runs (even on test failure)
    if os.path.exists(file_path):
        os.remove(file_path)

# Also good: Context manager for automatic cleanup
@pytest.fixture
def database_connection():
    """Database connection with automatic close."""
    conn = create_connection()
    try:
        yield conn
    finally:
        conn.close()  # Guaranteed cleanup
```

## Common Fixtures (conftest.py)

### Configuration Fixtures

```python
@pytest.fixture(scope="session", autouse=True)
def load_test_env():
    """Load test environment variables from .env.test."""
    from dotenv import load_dotenv
    load_dotenv(".env.test")

@pytest.fixture(scope="session")
def test_config():
    """Test configuration dictionary."""
    return {
        "gcp_project_id": os.getenv("GCP_PROJECT_ID"),
        "neo4j_uri": os.getenv("NEO4J_URI"),
        "skip_gcp_tests": os.getenv("SKIP_GCP_TESTS", "false").lower() == "true",
        # ... more config
    }
```

### Client Fixtures

```python
@pytest.fixture(scope="session")
def bigquery_client(test_config):
    """BigQuery client for testing."""
    if test_config["skip_gcp_tests"]:
        pytest.skip("GCP tests disabled")

    return bigquery.Client(project=test_config["gcp_project_id"])

@pytest.fixture(scope="session")
def neo4j_driver(test_config):
    """Neo4j driver for testing."""
    driver = GraphDatabase.driver(
        test_config["neo4j_uri"],
        auth=(test_config["neo4j_user"], test_config["neo4j_password"])
    )
    yield driver
    driver.close()
```

### Storage Fixtures

```python
@pytest.fixture(scope="function")
def neo4j_storage(test_config, neo4j_driver):
    """Neo4j storage with automatic cleanup."""
    storage = Neo4jStorage(
        driver=neo4j_driver,
        database=test_config["neo4j_database"]
    )

    # Clear before test
    _clear_neo4j_database(storage)

    yield storage

    # Clear after test
    _clear_neo4j_database(storage)
    storage.close()

def _clear_neo4j_database(storage: Neo4jStorage):
    """Clear all data from Neo4j test database."""
    with storage.driver.session(database=storage.database) as session:
        session.run("MATCH ()-[r]->() DELETE r")
        session.run("MATCH (n) DELETE n")
```

### Test Data Fixtures

```python
@pytest.fixture(scope="session")
def bigquery_test_data(bigquery_client, test_config):
    """Setup BigQuery test data with known counts."""
    if test_config["skip_gcp_tests"]:
        pytest.skip("GCP tests disabled")

    from scripts.setup_test_data import setup_test_data, cleanup_test_data

    # Idempotent setup
    counts = setup_test_data(
        project_id=test_config["gcp_project_id"],
        row_count=20
    )

    yield counts

    # Cleanup (optional - keep for debugging)
    # cleanup_test_data(project_id=test_config["gcp_project_id"])
```

### Helper Fixtures

```python
@pytest.fixture(scope="session")
def neo4j_query_helpers(test_config):
    """Helper class for Neo4j query assertions."""
    return Neo4jQueryHelpers(
        uri=test_config["neo4j_uri"],
        user=test_config["neo4j_user"],
        password=test_config["neo4j_password"],
        database=test_config["neo4j_database"]
    )

@pytest.fixture(scope="function")
def bigquery_query_helper(bigquery_client):
    """Helper for BigQuery queries."""
    return BigQueryQueryHelper(client=bigquery_client)
```

## Fixture Usage Patterns

### Basic Usage

```python
def test_something(fixture_name):
    """Test using a fixture."""
    # fixture_name is automatically injected by pytest
    result = do_something_with(fixture_name)
    assert result.is_valid()
```

### Fixture Composition

```python
@pytest.fixture
def complex_fixture(simple_fixture1, simple_fixture2):
    """Compose multiple fixtures."""
    return ComplexThing(simple_fixture1, simple_fixture2)

def test_with_composed_fixture(complex_fixture):
    """Test using composed fixture."""
    assert complex_fixture.works()
```

### Parametrized Fixtures

```python
@pytest.fixture(params=["mysql", "postgres", "sqlite"])
def database_connection(request):
    """Test with multiple database backends."""
    db_type = request.param
    conn = create_connection(db_type)
    yield conn
    conn.close()

def test_with_multiple_databases(database_connection):
    """Runs 3 times (once per database type)."""
    assert database_connection.execute("SELECT 1")
```

### Conditional Fixtures

```python
@pytest.fixture
def expensive_resource(test_config):
    """Only create if needed."""
    if test_config.get("use_expensive_resource"):
        return create_expensive_resource()
    else:
        return mock_resource()
```

## Best Practices

### DO

✅ **Use session scope for expensive resources**:
```python
@pytest.fixture(scope="session")
def bigquery_client():
    return bigquery.Client()
```

✅ **Use function scope for test isolation**:
```python
@pytest.fixture(scope="function")
def clean_database():
    db = Database()
    db.clear()
    yield db
    db.clear()
```

✅ **Document fixtures with docstrings**:
```python
@pytest.fixture
def bigquery_test_data():
    """Setup BigQuery test data.

    Creates 2 datasets with 6 tables containing ~200 rows.

    Yields:
        TestDataCounts: Object with dataset/table/column counts

    Cleanup:
        Datasets are preserved for debugging (manual cleanup)
    """
```

✅ **Return known counts for validation**:
```python
@pytest.fixture
def test_data():
    counts = setup_data()
    assert counts.entities == 48  # Known count
    yield counts
```

✅ **Make fixtures idempotent**:
```python
@pytest.fixture
def test_data():
    cleanup()  # Safe even if nothing to clean
    setup()
    yield
    cleanup()  # Safe to run again
```

### DON'T

❌ **Don't share mutable state across tests**:
```python
# Bad: Shared list modified by tests
@pytest.fixture(scope="session")
def shared_list():
    return []  # Tests will interfere with each other
```

❌ **Don't use session scope for stateful fixtures**:
```python
# Bad: Database state shared across tests
@pytest.fixture(scope="session")
def database():
    return Database()  # State pollution between tests
```

❌ **Don't hardcode paths or credentials**:
```python
# Bad: Hardcoded
@pytest.fixture
def config():
    return {"uri": "bolt://localhost:7687"}  # Should use env vars
```

❌ **Don't skip cleanup**:
```python
# Bad: Leaves data behind
@pytest.fixture
def test_file():
    file = create_temp_file()
    yield file
    # Missing cleanup - file left on disk
```

## Creating New Fixtures

### Template

```python
@pytest.fixture(scope="function")  # or "session"
def my_fixture(dependency1, dependency2):
    """Brief description.

    Longer description of what this fixture provides and how to use it.

    Args:
        dependency1: Description of dependency
        dependency2: Description of dependency

    Yields:
        MyType: Description of what's yielded

    Example:
        def test_something(my_fixture):
            result = my_fixture.do_something()
            assert result
    """
    # Setup
    resource = create_resource(dependency1, dependency2)

    # Pre-test cleanup (if needed)
    resource.clear()

    yield resource

    # Post-test cleanup
    resource.clear()
    resource.close()
```

### Checklist

Before adding a new fixture:

- [ ] Chosen appropriate scope (session vs function)
- [ ] Added comprehensive docstring
- [ ] Implemented cleanup (teardown)
- [ ] Made idempotent (safe to run multiple times)
- [ ] Used environment variables for configuration
- [ ] Tested fixture in isolation
- [ ] Added example usage in docstring
- [ ] Considered dependencies (other fixtures needed)
- [ ] Added type hints (if using typed fixtures)

## Fixture Organization

### File Structure

```python
# tests/conftest.py (root level)
# - Session-scoped fixtures used across all test types
# - Configuration fixtures
# - Client fixtures

# tests/e2e/conftest.py
# - E2E-specific fixtures
# - Integration fixtures
# - Test data setup

# tests/unit/conftest.py (if needed)
# - Unit test specific mocks
# - Simple fixtures
```

### Fixture Discovery

pytest discovers fixtures in:
1. The test file itself
2. conftest.py in the same directory
3. conftest.py in parent directories (up to project root)

**Tip**: Place fixtures as close as possible to where they're used.

## Related Documentation

- **Test README**: `../README.md` (overall test documentation)
- **E2E Tests**: `../e2e/README.md` (E2E testing guide)
- **dbt Fixtures**: `dbt/README.md` (dbt test project documentation)
- **Test Data Setup**: `../../demo/scripts/README.md` (setup_test_data.py)
- **ADR-010**: pytest Fixture Architecture decision

## Tools

### List All Fixtures

```bash
# Show all available fixtures
pytest --fixtures

# Show fixtures with verbose output
pytest --fixtures -v

# Show fixtures for specific test file
pytest tests/e2e/test_bigquery_extraction.py --fixtures
```

### Debug Fixture Setup

```bash
# Show fixture setup/teardown
pytest --setup-show tests/e2e/test_bigquery_extraction.py

# Show fixture calls
pytest -v --setup-plan tests/e2e/
```

---

**Last Updated**: 2024-01-23
**Fixture Count**: 15+ fixtures across unit/integration/e2e tests

