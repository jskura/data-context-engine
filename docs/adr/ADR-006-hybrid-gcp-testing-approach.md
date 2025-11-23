# ADR-006: Hybrid GCP Testing Approach for E2E Tests

**Status**: Accepted

**Date**: 2024-01-23

**Context**: Phase 10 (End-to-End Testing)

## Context and Problem Statement

End-to-End tests need to validate BigQuery extraction with real data, but this creates challenges:

1. **GCP Dependency**: Tests require active GCP project with BigQuery access
2. **Cost Concerns**: Running tests frequently could incur significant BigQuery costs
3. **Offline Development**: Developers without GCP access cannot run full test suite
4. **CI/CD Complexity**: CI pipelines need GCP credentials and test projects
5. **Test Speed**: Network calls to GCP slow down test execution
6. **Data Consistency**: Test data can drift if not managed properly

The question: How do we validate BigQuery extraction thoroughly while maintaining developer productivity and controlling costs?

## Decision Drivers

- **Test Coverage**: Must validate actual BigQuery API behavior, not just mocks
- **Developer Experience**: Local development should be possible without GCP
- **CI/CD Efficiency**: Automated tests should run quickly and cheaply
- **Test Reliability**: Tests should be deterministic and not flaky
- **Maintainability**: Test infrastructure should be simple to maintain

## Considered Options

### Option 1: Real GCP Only

**Approach**: All tests use real BigQuery, no mocks.

**Pros**:
- Highest confidence in test results
- Tests actual API behavior and edge cases
- No mock maintenance burden
- Catches real-world issues

**Cons**:
- Requires GCP credentials for all developers
- Cannot run tests offline
- Incurs GCP costs on every test run
- Slow test execution (network latency)
- Requires test project setup for each developer
- Blocks development without GCP access

### Option 2: Mocks Only

**Approach**: All tests use mocked BigQuery responses.

**Pros**:
- Fast test execution
- No GCP dependency
- No costs
- Works offline
- Easy CI/CD setup

**Cons**:
- Lower confidence (mocks may not match reality)
- Mocks require maintenance as API changes
- May miss real-world edge cases
- API behavior changes not caught
- Less valuable for E2E validation

### Option 3: Hybrid Approach (Real + Mocks) ✅ **SELECTED**

**Approach**:
- **Primary E2E tests** use real GCP (marked with `@pytest.mark.requires_gcp`)
- **CI/CD tests** use mocks or skip GCP tests
- **Local development** supports both modes via `SKIP_GCP_TESTS` flag
- **Test data** managed by idempotent TestDataManager

**Implementation**:
```python
@pytest.mark.e2e
@pytest.mark.requires_gcp
def test_bigquery_extraction(bigquery_test_data):
    # Uses real BigQuery
    pass

# In conftest.py:
@pytest.fixture(scope="session")
def bigquery_client(test_config):
    if test_config["skip_gcp_tests"]:
        pytest.skip("GCP tests disabled (SKIP_GCP_TESTS=true)")
    # ... real client
```

**Pros**:
- High confidence when running full suite
- Developers can work offline with partial tests
- CI/CD can choose mode based on environment
- Costs controlled (only run full suite when needed)
- Test data is managed and consistent
- Flexible for different workflows

**Cons**:
- More complex setup (two modes to maintain)
- Need to manage when to run each mode
- Some tests skipped in offline mode

## Decision

**We choose Option 3: Hybrid Approach (Real GCP + Mocks)**

### Rationale

1. **Best of Both Worlds**: Real validation when needed, speed when not
2. **Developer Flexibility**: Work offline, test online
3. **Cost Control**: Run full suite only on main branch or releases
4. **CI/CD Efficiency**: Fast feedback loop with mocks, thorough validation on demand

### Implementation Strategy

**Test Organization**:
```
tests/e2e/
├── test_full_extraction_workflow.py      # Requires GCP
├── test_bigquery_extraction.py           # Requires GCP
├── test_dbt_extraction.py                # No GCP needed
├── test_cross_extractor_linkage.py       # Requires GCP
└── test_error_handling.py                # Mixed (some tests need GCP)
```

**Markers**:
- `@pytest.mark.e2e` - All E2E tests
- `@pytest.mark.requires_gcp` - Tests that need real BigQuery
- `@pytest.mark.requires_neo4j` - Tests that need Neo4j
- `@pytest.mark.requires_dbt` - Tests that need dbt artifacts

**Usage Modes**:

1. **Full Suite** (Pre-merge, releases):
   ```bash
   # Requires GCP credentials
   pytest tests/e2e/ -v
   ```

2. **Offline Mode** (Local development):
   ```bash
   export SKIP_GCP_TESTS=true
   pytest tests/e2e/ -v
   # Skips ~40% of tests but validates dbt extraction, fixtures, etc.
   ```

3. **CI/CD Fast Mode**:
   ```bash
   pytest -m "e2e and not requires_gcp" -v
   # Runs only tests that don't need GCP
   ```

4. **GCP-Only Tests**:
   ```bash
   pytest -m requires_gcp -v
   # Runs only BigQuery-dependent tests
   ```

## Consequences

### Positive

- **Flexibility**: Developers choose test depth based on needs
- **Cost Efficiency**: Full validation only when necessary
- **Fast Feedback**: Quick tests for most changes
- **Offline Capable**: Work on plane/train/offline
- **CI/CD Options**: Fast PR checks, thorough merge checks
- **Clear Separation**: Markers clearly indicate dependencies

### Negative

- **Partial Coverage**: Offline mode skips some tests
- **Two Maintenance Paths**: Need to ensure both modes work
- **Documentation Burden**: Must explain when to use which mode
- **Initial Setup**: Developers need to understand the system

### Risks and Mitigations

**Risk**: Developers only run offline mode, miss GCP issues
**Mitigation**:
- CI/CD runs full suite on main branch
- Pre-merge checklist includes "Run full E2E suite"
- Documentation emphasizes importance of full suite before major changes

**Risk**: GCP tests become flaky due to network/quota issues
**Mitigation**:
- Retry logic with exponential backoff
- Clear error messages distinguishing transient vs permanent failures
- Separate performance tests from correctness tests

**Risk**: Test data setup becomes complex or slow
**Mitigation**:
- TestDataManager creates data once per session (session-scoped fixture)
- Idempotent setup allows re-running without cleanup
- Known entity counts for quick validation

## Related Decisions

- **ADR-007**: TestDataManager Pattern (manages GCP test data)
- **ADR-009**: Transaction-Based Test Isolation (Neo4j cleanup strategy)

## References

- E2E Testing TDD: `docs/tdd/E2E_TESTING_TDD.md`
- Critical Analysis: `docs/tdd/E2E_TESTING_CRITICAL_ANALYSIS.md`
- Test Configuration: `.env.test.example`
- Fixtures: `tests/e2e/conftest.py`

## Notes

This decision was made after analyzing the trade-offs in E2E_TESTING_CRITICAL_ANALYSIS.md. The hybrid approach was deemed MEDIUM RISK with recommendation to PROCEED, balancing thorough validation with practical development needs.

The approach may evolve as we gain experience:
- Consider adding more mock coverage for common scenarios
- May add separate "smoke tests" (fast, mocked) vs "integration tests" (slow, real)
- Could implement recording/playback of GCP responses for deterministic replay
