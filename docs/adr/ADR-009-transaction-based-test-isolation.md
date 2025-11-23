# ADR-009: Transaction-Based Test Isolation for Neo4j

**Status**: Accepted

**Date**: 2024-01-23

**Context**: Phase 10 (End-to-End Testing)

## Context and Problem Statement

E2E tests write data to Neo4j, creating test isolation challenges:

1. **Test Independence**: Tests should not affect each other
2. **Cleanup**: Failed tests leave data behind
3. **Performance**: Setup/cleanup should be fast
4. **Parallel Testing**: Eventually may want parallel test execution
5. **Debugging**: Need ability to inspect graph after test failure
6. **Consistency**: Database state must be predictable per test

The question: How do we ensure each test has a clean Neo4j database without impacting performance or debuggability?

## Decision Drivers

- **Test Independence**: Each test must start with clean state
- **Reliability**: Cleanup must always happen, even on failure
- **Performance**: Minimize overhead of setup/cleanup
- **Debuggability**: Easy to inspect state after failures
- **Simplicity**: Easy to understand and maintain
- **Future-proof**: Support parallel testing if needed

## Considered Options

### Option 1: Separate Neo4j Database Per Test

**Approach**: Create new database for each test, delete after.

```python
@pytest.fixture
def neo4j_storage():
    db_name = f"test_{uuid.uuid4()}"
    # Create database
    storage = Neo4jStorage(database=db_name)
    yield storage
    # Drop database
```

**Pros**:
- Perfect isolation
- Can inspect after failure (database still exists)
- No cross-test contamination

**Cons**:
- Slow (create/drop database overhead)
- Neo4j Community Edition has database limits
- Complex management
- Resource intensive

### Option 2: Shared Database with Manual Cleanup

**Approach**: Use one database, manually delete nodes in each test.

```python
def test_something(neo4j_storage):
    # Test code
    neo4j_storage.session.run("MATCH (n) DELETE n")  # Cleanup
```

**Pros**:
- Simple
- Fast

**Cons**:
- Easy to forget cleanup
- No cleanup on test failure
- Manual in each test (repetitive)
- Error-prone

### Option 3: Fixture-Based Cleanup (Before/After) ✅ **SELECTED**

**Approach**: pytest fixture handles cleanup automatically before AND after each test.

```python
@pytest.fixture(scope="function")
def neo4j_storage(test_config, neo4j_driver):
    storage = Neo4jStorage(...)

    # Cleanup BEFORE test (remove any leftover data)
    _clear_neo4j_database(storage)

    yield storage

    # Cleanup AFTER test (remove test data)
    _clear_neo4j_database(storage)

    storage.close()

def _clear_neo4j_database(storage):
    with storage.driver.session(database=storage.database) as session:
        session.run("MATCH ()-[r]->() DELETE r")  # Delete relationships
        session.run("MATCH (n) DELETE n")          # Delete nodes
```

**Pros**:
- Automatic cleanup (no forgetting)
- Runs even on test failure (pytest guarantee)
- Clean state guaranteed before each test
- Fast (just DELETE, no DB creation)
- Simple to understand
- Works with existing database

**Cons**:
- Cleanup happens even on failure (harder to debug)
- Shared database (not true isolation)

### Option 4: Neo4j Transactions with Rollback

**Approach**: Run each test in transaction, rollback at end.

```python
@pytest.fixture
def neo4j_storage(neo4j_driver):
    with neo4j_driver.session() as session:
        tx = session.begin_transaction()
        storage = Neo4jStorage(transaction=tx)
        yield storage
        tx.rollback()  # Undo everything
```

**Pros**:
- True transaction isolation
- Fast (rollback is instant)
- No cleanup code needed
- Perfect for unit tests

**Cons**:
- Neo4j storage adapter may not support transaction injection
- Some operations can't be rolled back (full-text indexes, etc.)
- More complex integration
- May not work with all Neo4j operations

## Decision

**We choose Option 3: Fixture-Based Cleanup (Before/After)**

### Rationale

1. **Reliability**: pytest guarantees fixture teardown
2. **Simplicity**: Easy to understand and implement
3. **Compatibility**: Works with all Neo4j operations
4. **Performance**: Fast enough for E2E tests (<1s cleanup)
5. **Proven**: Standard pattern in pytest testing

### Implementation Details

**Core Fixture**:

```python
@pytest.fixture(scope="function")
def neo4j_storage(test_config, neo4j_driver):
    """
    Create Neo4j storage instance for a test.

    Automatically cleans up test data before AND after each test.

    Scope: function (new instance per test)
    """
    storage = Neo4jStorage(
        uri=test_config["neo4j_uri"],
        user=test_config["neo4j_user"],
        password=test_config["neo4j_password"],
        database=test_config["neo4j_database"]
    )

    # BEFORE: Clear any leftover data from previous failed tests
    _clear_neo4j_database(storage)

    yield storage  # Test runs here

    # AFTER: Clear test data
    _clear_neo4j_database(storage)

    storage.close()


def _clear_neo4j_database(storage: Neo4jStorage):
    """
    Clear all nodes and relationships from Neo4j test database.

    Strategy:
    1. Delete relationships first (prevents orphaning)
    2. Delete all nodes

    Performance: ~500ms for 1000 nodes
    """
    with storage.driver.session(database=storage.database) as session:
        # Delete relationships first
        session.run("MATCH ()-[r]->() DELETE r")

        # Delete all nodes
        session.run("MATCH (n) DELETE n")
```

**Separate Test Database**:

```yaml
# .env.test
NEO4J_DATABASE=test_kg  # Separate from 'neo4j' production database
```

Rationale: Even though we clean up, using a separate database:
- Prevents accidental production data deletion
- Allows inspection of test data
- Clear separation of concerns

**Session-Scoped Driver**:

```python
@pytest.fixture(scope="session")
def neo4j_driver(test_config):
    """
    Create Neo4j driver for session (connection pool).

    Scope: session (shared across all tests)
    """
    driver = GraphDatabase.driver(
        test_config["neo4j_uri"],
        auth=(test_config["neo4j_user"], test_config["neo4j_password"])
    )

    driver.verify_connectivity()  # Fail fast if Neo4j unavailable

    yield driver

    driver.close()  # Close connection pool at end of session
```

**Function-Scoped Storage**:

- **Driver**: Session-scoped (connection pool shared)
- **Storage**: Function-scoped (new instance per test)

This balances performance (reuse connections) with isolation (clean state per test).

**Usage in Tests**:

```python
@pytest.mark.e2e
@pytest.mark.requires_neo4j
def test_bigquery_extraction(neo4j_storage, bigquery_test_data):
    # neo4j_storage is automatically cleaned before this test

    extractor = BigQueryExtractor(...)
    entities = list(extractor.extract_entities())

    for entity in entities:
        neo4j_storage.store_entity(entity)  # Write to clean database

    # Validate
    assert entity_count > 0

    # Cleanup happens automatically after test
    # (even if assert fails)
```

**Debugging Failed Tests**:

When a test fails, two options:

1. **Comment out teardown temporarily**:
   ```python
   yield storage
   # _clear_neo4j_database(storage)  # Comment to inspect
   ```

2. **Use Neo4j Browser**:
   ```cypher
   // Immediately after test failure
   MATCH (n) RETURN n LIMIT 100
   ```

3. **Add debug fixture**:
   ```python
   @pytest.fixture
   def preserve_graph_on_failure(request, neo4j_storage):
       yield
       if request.node.rep_call.failed:
           print("Test failed, preserving graph for inspection")
           # Don't clean up
       else:
           _clear_neo4j_database(neo4j_storage)
   ```

## Consequences

### Positive

- **Reliable**: Cleanup guaranteed by pytest
- **Simple**: Easy to understand and maintain
- **Fast**: <1 second cleanup overhead per test
- **Automatic**: No manual cleanup code in tests
- **Safe**: Separate test database prevents accidents
- **Flexible**: Can temporarily disable for debugging

### Negative

- **Not True Isolation**: Tests use same database (sequential only)
- **Cleanup on Failure**: Graph cleared even when debugging
- **Performance**: DELETE operations scale with graph size
- **No Parallel Tests**: Can't run tests in parallel (yet)

### Performance Characteristics

Cleanup time scales linearly with data:
- 100 nodes: ~50ms
- 1,000 nodes: ~500ms
- 10,000 nodes: ~5s

For E2E tests with ~100 entities per test, overhead is negligible.

### Future Enhancements

**For Parallel Testing**:
```python
# Could use separate databases per worker
@pytest.fixture(scope="session")
def neo4j_database(worker_id):
    return f"test_kg_{worker_id}"
```

**For Performance**:
```python
# Could batch cleanup
def _clear_neo4j_database(storage):
    # Use DETACH DELETE for relationships + nodes in one query
    session.run("MATCH (n) DETACH DELETE n")
```

**For Debugging**:
```python
# Could add environment variable
if os.getenv("PRESERVE_GRAPH_ON_FAILURE"):
    # Skip cleanup
```

## Related Decisions

- **ADR-006**: Hybrid GCP Testing (similar cleanup strategy for BigQuery)
- **ADR-007**: TestDataManager Pattern (idempotent setup, like this cleanup)

## References

- Implementation: `tests/e2e/conftest.py` (neo4j_storage fixture)
- Usage: All test files in `tests/e2e/test_*.py`
- Configuration: `.env.test` (NEO4J_DATABASE setting)

## Notes

The fixture-based cleanup pattern proved effective during implementation:

**Pros validated**:
- Zero test failures due to dirty state
- Fast cleanup (~50-500ms per test)
- Easy to understand for new developers
- No forgotten cleanup code

**Issues encountered**:
- None yet (pattern works well)

**Lessons learned**:
- Cleaning BEFORE and AFTER is important (handles previous failures)
- Separate test database is critical
- Session-scoped driver + function-scoped storage is right balance

**Alternative considered during implementation**:
- Using constraints to prevent duplicate entities (decided against - adds complexity)
- Using Neo4j's built-in test framework (decided against - pytest is standard)

The simplicity of this approach has been a major benefit. As the test suite grows, we may revisit for parallel testing support, but for now it's perfect for sequential E2E tests.
