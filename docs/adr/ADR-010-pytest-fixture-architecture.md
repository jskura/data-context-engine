# ADR-010: pytest Fixture Architecture for E2E Tests

**Status**: Accepted

**Date**: 2024-01-23

**Context**: Phase 10 (End-to-End Testing)

## Context and Problem Statement

E2E tests require complex setup:
- Neo4j database connection and cleanup
- BigQuery client and test data
- dbt artifacts (manifest.json, catalog.json)
- Test configuration from environment
- Helper functions for validation queries

The challenges:
1. **Setup Complexity**: Multiple infrastructure components
2. **Scope Management**: Some resources per-session, others per-test
3. **Dependency Chain**: Fixtures depend on other fixtures
4. **Resource Cleanup**: Must cleanup in correct order
5. **Code Reuse**: Avoid duplicating setup code
6. **Testability**: Easy to test individual components

The question: How do we structure pytest fixtures for maximum reusability and clarity?

## Decision Drivers

- **Clarity**: Easy to understand what each fixture provides
- **Reusability**: Share setup across tests without duplication
- **Scope Control**: Right fixture scope for each resource
- **Dependency Management**: Clear fixture dependencies
- **Performance**: Minimize redundant setup
- **Debuggability**: Easy to troubleshoot fixture issues

## Considered Options

### Option 1: Monolithic Setup Fixture

**Approach**: One big fixture that sets up everything.

```python
@pytest.fixture(scope="session")
def test_environment():
    # Setup Neo4j
    neo4j = setup_neo4j()
    # Setup BigQuery
    bigquery = setup_bigquery()
    # Setup dbt
    dbt = setup_dbt()

    yield {
        "neo4j": neo4j,
        "bigquery": bigquery,
        "dbt": dbt
    }

    # Cleanup everything
```

**Pros**:
- Simple (one fixture)
- All-in-one

**Cons**:
- Poor separation of concerns
- Can't use components individually
- Wrong scope for everything
- Hard to test
- Difficult to extend

### Option 2: Flat Fixture Set

**Approach**: Many independent fixtures, no organization.

```python
@pytest.fixture
def neo4j_uri(): ...

@pytest.fixture
def neo4j_user(): ...

@pytest.fixture
def neo4j_password(): ...

@pytest.fixture
def neo4j_driver(): ...

@pytest.fixture
def neo4j_storage(): ...

# 30+ fixtures...
```

**Pros**:
- Independent fixtures
- Easy to add new ones

**Cons**:
- No organization
- Hard to find fixtures
- Unclear dependencies
- No grouping by component

### Option 3: Hierarchical Fixture Architecture ✅ **SELECTED**

**Approach**: Organized hierarchy with clear scopes and dependencies.

```python
# Configuration (session)
load_test_env() → test_config

# Neo4j (session driver, function storage)
test_config → neo4j_driver → neo4j_storage
                           → neo4j_session
                           → neo4j_query_helpers

# BigQuery (session client, session data)
test_config → bigquery_client → bigquery_test_data
                              → bigquery_query_helper

# dbt (session paths, validation)
test_config → dbt_project_dir → dbt_artifacts
```

**Pros**:
- Clear hierarchy
- Appropriate scopes
- Reusable components
- Easy to extend
- Well-documented

**Cons**:
- More initial design work
- Need to understand fixture graph

## Decision

**We choose Option 3: Hierarchical Fixture Architecture**

### Rationale

1. **Separation of Concerns**: Each fixture has single responsibility
2. **Appropriate Scoping**: Session for expensive resources, function for isolation
3. **Composability**: Fixtures build on each other naturally
4. **Testability**: Can test fixtures individually
5. **Maintainability**: Easy to modify one component without affecting others

### Implementation Details

**Fixture Hierarchy**:

```
Session Scope (Setup once, shared across all tests)
├── load_test_env (autouse)          # Loads .env.test
├── test_config                       # Configuration dictionary
├── neo4j_driver                      # Connection pool
├── bigquery_client                   # BigQuery client
├── bigquery_test_data                # Test data (with cleanup)
├── dbt_project_dir                   # Path validation
├── dbt_artifacts                     # Artifact path validation
└── neo4j_query_helpers               # Helper class

Function Scope (New instance per test)
├── neo4j_storage                     # Storage with cleanup
├── neo4j_session                     # Direct session access
├── bigquery_query_helper             # Query helper
├── plugin_config_file                # Temp config file
└── plugin_manager                    # PluginManager instance
```

**Design Principles**:

1. **Session Scope for Expensive Resources**:
   ```python
   @pytest.fixture(scope="session")
   def neo4j_driver(test_config):
       """Connection pool - expensive to create."""
       driver = GraphDatabase.driver(...)
       yield driver
       driver.close()
   ```

2. **Function Scope for Test Isolation**:
   ```python
   @pytest.fixture(scope="function")
   def neo4j_storage(neo4j_driver):
       """Storage with automatic cleanup."""
       storage = Neo4jStorage(...)
       _clear_neo4j_database(storage)
       yield storage
       _clear_neo4j_database(storage)
   ```

3. **Dependency Injection**:
   ```python
   def test_extraction(neo4j_storage, bigquery_test_data):
       # pytest injects both fixtures automatically
       # neo4j_storage depends on neo4j_driver (session)
       # bigquery_test_data depends on bigquery_client (session)
   ```

4. **Lazy Loading**:
   ```python
   @pytest.fixture(scope="session")
   def bigquery_client(test_config):
       if test_config["skip_gcp_tests"]:
           pytest.skip("GCP tests disabled")
       # Only created if GCP tests run
   ```

5. **Validation in Fixtures**:
   ```python
   @pytest.fixture(scope="session")
   def dbt_artifacts(dbt_project_dir):
       manifest = dbt_project_dir / "target" / "manifest.json"
       if not manifest.exists():
           pytest.fail("manifest.json not found...")
       return {"manifest": manifest, ...}
   ```

**Fixture Categories**:

**1. Configuration Fixtures** (session scope):
```python
@pytest.fixture(scope="session", autouse=True)
def load_test_env():
    """Load .env.test automatically for all tests."""
    load_dotenv(".env.test")

@pytest.fixture(scope="session")
def test_config() -> Dict[str, Any]:
    """Get configuration from environment."""
    return {
        "neo4j_uri": os.getenv("NEO4J_URI"),
        "gcp_project_id": os.getenv("GCP_PROJECT_ID"),
        # ... all config
    }
```

**2. Neo4j Fixtures** (mixed scope):
```python
@pytest.fixture(scope="session")
def neo4j_driver(test_config):
    """Connection pool (expensive, shared)."""

@pytest.fixture(scope="function")
def neo4j_storage(neo4j_driver):
    """Storage instance (isolated per test)."""

@pytest.fixture(scope="function")
def neo4j_session(neo4j_driver):
    """Direct session for custom queries."""

@pytest.fixture(scope="session")
def neo4j_query_helpers(neo4j_driver):
    """Helper class with common query methods."""
```

**3. BigQuery Fixtures** (session scope):
```python
@pytest.fixture(scope="session")
def bigquery_client(test_config):
    """BigQuery client (expensive to create)."""

@pytest.fixture(scope="session")
def bigquery_test_data(bigquery_client):
    """Setup test data once, cleanup at end."""

@pytest.fixture(scope="function")
def bigquery_query_helper(bigquery_client):
    """Query helper (lightweight)."""
```

**4. dbt Fixtures** (session scope):
```python
@pytest.fixture(scope="session")
def dbt_project_dir(test_config):
    """Validate project directory exists."""

@pytest.fixture(scope="session")
def dbt_artifacts(dbt_project_dir):
    """Validate and return artifact paths."""
```

**5. Helper Fixtures** (function scope):
```python
@pytest.fixture(scope="function")
def wait_for_condition():
    """Helper for async operations."""

@pytest.fixture(scope="function")
def performance_monitor():
    """Monitor operation timing."""
```

**Fixture Dependency Graph**:

```
                  load_test_env (autouse)
                         ↓
                   test_config
                    ↙     ↓     ↘
          neo4j_driver  bigquery_client  dbt_project_dir
           ↙    ↓    ↘         ↓               ↓
    storage session helpers  test_data    dbt_artifacts
```

**Usage Patterns**:

**Pattern 1: Full Workflow Test**:
```python
def test_combined_extraction(
    neo4j_storage,          # Provides clean Neo4j
    bigquery_test_data,     # Provides BigQuery test data
    dbt_artifacts,          # Provides manifest/catalog paths
    neo4j_query_helpers     # Provides query methods
):
    # All fixtures automatically injected
    # Dependencies resolved automatically
    # Cleanup automatic
```

**Pattern 2: Component Test**:
```python
def test_neo4j_only(neo4j_storage, neo4j_session):
    # Only Neo4j fixtures loaded
    # BigQuery fixtures not created (lazy)
```

**Pattern 3: Helper Access**:
```python
def test_with_helpers(
    neo4j_storage,
    neo4j_query_helpers
):
    # Use helper methods
    count = neo4j_query_helpers.count_nodes("Table")
    assert count > 0
```

## Consequences

### Positive

- **Clarity**: Each fixture has clear purpose
- **Reusability**: Compose fixtures as needed
- **Performance**: Right scope = minimal overhead
- **Isolation**: Function-scoped fixtures ensure clean state
- **Flexibility**: Easy to add new fixtures
- **Testability**: Can test fixtures in isolation
- **Documentation**: Fixture docstrings explain usage

### Negative

- **Learning Curve**: Need to understand fixture graph
- **Dependency Tracking**: Must understand fixture dependencies
- **Debugging**: Fixture chain issues can be tricky

### Performance Impact

**Session-Scoped Fixtures** (created once):
- `neo4j_driver`: ~100ms (connection pool)
- `bigquery_client`: ~200ms (API client)
- `bigquery_test_data`: ~15s (create test data)
- `dbt_artifacts`: ~1ms (path validation)

**Function-Scoped Fixtures** (per test):
- `neo4j_storage`: ~50ms (cleanup + new instance)
- `neo4j_session`: ~10ms (session from pool)
- `plugin_manager`: ~20ms (config load)

**Total Overhead**:
- First test: ~15.5s (includes test data setup)
- Subsequent tests: ~80ms per test (function fixtures only)

### Best Practices

**DO**:
- Use session scope for expensive resources
- Use function scope for isolation
- Document fixture dependencies
- Provide clear docstrings
- Validate inputs in fixtures
- Use descriptive fixture names

**DON'T**:
- Create fixtures that are too complex
- Use module scope (session or function only)
- Depend on fixture execution order (use explicit deps)
- Duplicate setup code across fixtures
- Forget to close resources in teardown

## Related Decisions

- **ADR-009**: Transaction-Based Test Isolation (neo4j_storage fixture)
- **ADR-007**: TestDataManager Pattern (bigquery_test_data fixture)
- **ADR-006**: Hybrid GCP Testing (skip_gcp_tests in fixtures)

## References

- Implementation: `tests/e2e/conftest.py`
- Usage: All test files in `tests/e2e/test_*.py`
- Documentation: `tests/e2e/README.md`
- pytest docs: https://docs.pytest.org/en/stable/fixture.html

## Notes

The fixture architecture evolved during implementation:

**Initial Design** (3 fixtures):
```python
@pytest.fixture
def test_environment():
    # Everything in one fixture
```

**Final Design** (15+ fixtures):
```python
# Organized hierarchy with clear responsibilities
```

**Key Improvements**:
1. Separated session vs function scope
2. Added helper classes (neo4j_query_helpers)
3. Added validation fixtures (dbt_artifacts)
4. Lazy loading for conditional fixtures

**Lessons Learned**:
- Start simple, refactor as patterns emerge
- Session scope is critical for performance
- Helper fixtures greatly improve test readability
- Validation in fixtures prevents cryptic test failures

**Future Enhancements**:
- Add fixtures for mock mode (when GCP unavailable)
- Add fixtures for performance profiling
- Add fixtures for test data variants (small, large, edge cases)
- Consider fixture factories for complex scenarios

The hierarchical architecture has proven highly maintainable and continues to serve well as the test suite grows.
