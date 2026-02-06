# ADR-007: TestDataManager Pattern for Idempotent Test Data Setup

**Status**: Accepted

**Date**: 2024-01-23

**Context**: Phase 10 (End-to-End Testing)

## Context and Problem Statement

E2E tests require consistent, known test data in BigQuery. The challenges:

1. **Data Consistency**: Tests need predictable entity counts for validation
2. **Idempotency**: Setup must be safe to run multiple times
3. **Cleanup**: Test data should be removable without manual intervention
4. **Setup Cost**: Creating test data is slow, shouldn't happen per test
5. **Debugging**: Failed tests leave data behind, interfering with next run
6. **Documentation**: Test data structure must be well-documented

The question: How do we manage BigQuery test data in a reliable, maintainable way?

## Decision Drivers

- **Idempotency**: Running setup twice should be safe
- **Known Counts**: Tests must know exactly how many entities to expect
- **Performance**: Setup once per session, not per test
- **Cleanup**: Easy to reset environment
- **Maintainability**: Clear, documented data structure
- **Debugging**: Easy to inspect and recreate data

## Considered Options

### Option 1: Manual Test Data Management

**Approach**: Developers manually create BigQuery datasets/tables.

**Pros**:
- Simple initial setup
- No code to maintain
- Direct control

**Cons**:
- Error-prone (manual steps)
- Not idempotent (re-running fails)
- Inconsistent across developers
- No version control
- Hard to update
- Documentation drifts

### Option 2: SQL Scripts

**Approach**: Use SQL scripts to create test data.

**Example**:
```sql
-- setup.sql
DROP TABLE IF EXISTS test_analytics.customers;
CREATE TABLE test_analytics.customers (...);
INSERT INTO test_analytics.customers VALUES (...);
```

**Pros**:
- Version controlled
- Reproducible
- Fast to execute

**Cons**:
- Not idempotent (DROP/CREATE pattern)
- SQL dialect specific
- Hard to parameterize (row counts)
- No validation logic
- Cleanup separate from setup

### Option 3: TestDataManager Class ✅ **SELECTED**

**Approach**: Python class that manages complete test data lifecycle.

**Implementation**:
```python
class TestDataManager:
    def setup_test_environment(self, row_count: int = 20) -> TestDataCounts:
        """Idempotent setup with known counts."""
        self._cleanup_test_datasets()  # Safe to run multiple times
        self._create_dataset("test_analytics", "Analytics test data")
        self._create_dataset("test_raw", "Raw test data")
        self._create_customers_table(row_count)
        self._create_orders_table(row_count * 2)
        # ... more tables
        return self._verify_test_data()  # Returns known counts

    def cleanup_test_environment(self):
        """Remove all test data."""
        self._cleanup_test_datasets()
```

**Pros**:
- Fully idempotent (delete_contents=True, not_found_ok=True)
- Parameterizable (row counts, project ID)
- Returns known entity counts for validation
- CLI and programmatic interfaces
- Verification built-in
- Well-documented code
- Easy to extend
- Version controlled

**Cons**:
- More code to maintain than SQL scripts
- Requires Python BigQuery client

## Decision

**We choose Option 3: TestDataManager Class**

### Rationale

1. **Idempotency**: Critical for reliable testing
2. **Known Counts**: Returns TestDataCounts for validation
3. **Flexibility**: Easy to parameterize and extend
4. **Documentation**: Code documents data structure
5. **Verification**: Built-in validation of setup

### Implementation Details

**TestDataManager Features**:

```python
@dataclass
class TestDataCounts:
    """Expected entity and relationship counts after extraction."""
    datasets: int
    tables: int
    views: int
    columns: int
    total_entities: int
    expected_relationships: int
```

**Key Design Principles**:

1. **Idempotent Cleanup**:
   ```python
   self.client.delete_dataset(
       full_dataset_id,
       delete_contents=True,  # Delete all tables
       not_found_ok=True      # Don't error if missing
   )
   ```

2. **Known Data**:
   - Customers: Exactly 20 rows (configurable)
   - Orders: Exactly 40 rows (2x customers)
   - Products: Exactly 15 rows
   - Events: Exactly 100 rows (5x customers)
   - All with predictable IDs and values

3. **Verification**:
   ```python
   def _verify_test_data(self) -> TestDataCounts:
       # Count actual datasets, tables, columns
       # Calculate expected entity/relationship counts
       return TestDataCounts(...)
   ```

4. **CLI Interface**:
   ```bash
   python demo/scripts/setup_test_data.py --project-id context-engine-test
   python demo/scripts/setup_test_data.py --cleanup
   python demo/scripts/setup_test_data.py --row-count 10
   ```

5. **pytest Integration**:
   ```python
   @pytest.fixture(scope="session")
   def bigquery_test_data(test_config, bigquery_client):
       manager = TestDataManager(...)
       counts = manager.setup_test_environment()
       yield counts  # Tests can use counts for validation
       manager.cleanup_test_environment()  # Cleanup after all tests
   ```

**Test Data Structure**:

```
test_analytics (dataset)
├── customers (table: 20 rows)
│   ├── customer_id (INTEGER, REQUIRED)
│   ├── customer_name (STRING, REQUIRED)
│   ├── email (STRING) ← PII for detection testing
│   ├── signup_date (DATE)
│   ├── country (STRING)
│   ├── total_orders (INTEGER)
│   └── lifetime_value (FLOAT64)
├── orders (table: 40 rows)
│   ├── order_id (INTEGER, REQUIRED)
│   ├── customer_id (INTEGER, REQUIRED) ← FK to customers
│   ├── order_date (DATE)
│   ├── amount (FLOAT64)
│   ├── status (STRING)
│   └── product_id (INTEGER) ← FK to products
├── products (table: 15 rows)
│   ├── product_id (INTEGER, REQUIRED)
│   ├── product_name (STRING, REQUIRED)
│   ├── category (STRING)
│   ├── price (FLOAT64)
│   └── in_stock (BOOLEAN)
└── customer_orders (view)
    └── Joins customers, orders, products

test_raw (dataset)
├── events (table: 100 rows)
│   ├── event_id (STRING, REQUIRED)
│   ├── user_id (INTEGER)
│   ├── event_type (STRING)
│   ├── event_timestamp (TIMESTAMP, REQUIRED) ← Partitioning key
│   ├── event_data (JSON)
│   ├── Partitioning: DAY on event_timestamp
│   └── Clustering: user_id, event_type
└── logs (table: 60 rows)
    ├── log_id (STRING, REQUIRED)
    ├── timestamp (TIMESTAMP)
    ├── level (STRING)
    ├── message (STRING)
    └── source (STRING)
```

**Expected Extraction Counts**:
```python
TestDataCounts(
    datasets=2,
    tables=5,
    views=1,
    columns=40,  # Approximate
    total_entities=48,  # 2 + 5 + 1 + 40
    expected_relationships=48  # HAS_COLUMN ~40 + CONTAINS ~5 + DERIVED_FROM ~3
)
```

## Consequences

### Positive

- **Reliability**: Idempotent setup eliminates "dirty state" issues
- **Validation**: Known counts enable precise assertions
- **Debugging**: Easy to recreate exact test state
- **Documentation**: Code serves as test data specification
- **Extensibility**: Easy to add new tables or modify row counts
- **Testing**: Can test various data scenarios (small, large, edge cases)
- **CI/CD**: Automated setup/cleanup in pipelines

### Negative

- **Maintenance**: Code requires updates as test needs change
- **Complexity**: More complex than SQL scripts
- **Dependency**: Requires BigQuery Python client
- **Setup Time**: ~10-20 seconds to create all test data

### Usage Patterns

**Local Development**:
```bash
# One-time setup
python demo/scripts/setup_test_data.py --project-id my-test-project

# Run tests
pytest tests/e2e/ -v

# Optional cleanup
python demo/scripts/setup_test_data.py --cleanup
```

**CI/CD Pipeline**:
```yaml
- name: Setup test data
  run: python demo/scripts/setup_test_data.py --project-id ${{ secrets.GCP_PROJECT_ID }}

- name: Run E2E tests
  run: pytest tests/e2e/ -v

# Cleanup happens in fixture teardown
```

**pytest Session**:
```python
# Fixture handles setup/cleanup automatically
@pytest.fixture(scope="session")
def bigquery_test_data(test_config, bigquery_client):
    manager = TestDataManager(...)
    counts = manager.setup_test_environment(row_count=20)
    yield counts  # Available to all tests in session
    manager.cleanup_test_environment()  # Runs once at end
```

## Related Decisions

- **ADR-006**: Hybrid GCP Testing Approach (why we need test data management)
- **ADR-008**: Custom dbt Test Project (dbt sources reference this test data)

## References

- Implementation: `demo/scripts/setup_test_data.py`
- Usage: `tests/e2e/conftest.py` (bigquery_test_data fixture)
- Documentation: `tests/e2e/README.md`
- TDD Spec: `docs/tdd/E2E_TESTING_TDD.md` (Section 4: Test Data)

## Notes

The TestDataManager pattern proved essential for reliable E2E testing. Key learnings:

1. **Idempotency is critical**: Failed tests leave data behind; setup must handle this
2. **Known counts enable validation**: Tests can assert exact entity/relationship counts
3. **Verification catches setup issues**: _verify_test_data() ensures setup succeeded
4. **Session scope is right**: Setup once per test session, not per test
5. **CLI is useful**: Developers can recreate test data independently of pytest

Future enhancements could include:
- Snapshot/restore capabilities for faster resets
- Multiple test data profiles (small, medium, large)
- Data generation from templates
- Validation against expected schema
