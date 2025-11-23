# ADR-008: Custom dbt Test Project Instead of jaffle_shop

**Status**: Accepted

**Date**: 2024-01-23

**Context**: Phase 10 (End-to-End Testing)

## Context and Problem Statement

E2E tests need a dbt project to validate the DbtExtractor. The challenges:

1. **Stability**: External dependencies can change, breaking tests
2. **Control**: Need specific features to test (staging, marts, lineage, tests)
3. **Simplicity**: Don't need a complex project, just enough to validate extraction
4. **Maintenance**: Must be maintainable long-term
5. **Documentation**: Test project structure must be clear
6. **Version Drift**: Upstream changes could break our tests

The question: Should we use an existing dbt project (like jaffle_shop) or create our own?

## Decision Drivers

- **Stability**: Tests should not break due to upstream changes
- **Test Coverage**: Must test all features we extract (sources, models, lineage, tests)
- **Simplicity**: Minimal complexity, easy to understand
- **Control**: Full control over test scenarios
- **Maintainability**: Easy to modify as extractor evolves
- **Documentation**: Clear purpose and structure

## Considered Options

### Option 1: Use dbt's jaffle_shop

**Approach**: Clone or depend on dbt-labs/jaffle_shop as test data.

**Pros**:
- Pre-built, well-documented
- Real-world-ish example
- Community familiarity
- Less initial work

**Cons**:
- **Version drift risk**: jaffle_shop could change anytime
- **External dependency**: Our tests depend on external repo
- **Complexity**: More models than needed (over-testing)
- **Limited control**: Can't easily add test scenarios
- **DuckDB dependency**: Uses DuckDB, not BigQuery
- **Maintenance burden**: Need to track jaffle_shop updates
- **Git submodule or copy**: Either way is problematic

**Version Drift Example**:
```
# Week 1: Tests pass
jaffle_shop has 5 models

# Week 10: Tests fail
jaffle_shop updated to 8 models with new structure
Our assertions now fail: "Expected 5 models, got 8"
```

### Option 2: Snapshot jaffle_shop

**Approach**: Copy jaffle_shop at a specific version, never update.

**Pros**:
- No version drift
- Full control over copied version
- Can modify as needed

**Cons**:
- Still complex (more than needed)
- Still DuckDB-focused
- Licensing considerations
- Not designed for our specific tests
- Carries unnecessary complexity

### Option 3: Custom Minimal dbt Project ✅ **SELECTED**

**Approach**: Create our own minimal dbt project specifically for testing.

**Design**:
```
test_project/
├── dbt_project.yml          # Minimal config
├── profiles.yml             # BigQuery connection
├── models/
│   ├── sources.yml          # 3 sources (customers, orders, products)
│   ├── staging/             # 3 staging models (views)
│   │   ├── stg_customers.sql
│   │   ├── stg_orders.sql
│   │   └── stg_products.sql
│   └── marts/               # 2 marts models (tables)
│       ├── customer_metrics.sql
│       └── order_summary.sql
└── tests/
    └── assert_positive_values.sql  # Custom test
```

**Characteristics**:
- **Minimal**: 5 models (3 staging + 2 marts)
- **Targeted**: Tests specific extractor features
- **BigQuery-native**: Uses BigQuery test data
- **No dependencies**: No external dbt packages
- **Self-contained**: All code in our repo
- **Documented**: Clear README and comments
- **Stable**: We control all changes

**Pros**:
- **Zero version drift**: We control the code
- **Exactly what we need**: No more, no less
- **Easy to understand**: ~200 lines of SQL total
- **Easy to extend**: Add models for new test scenarios
- **Integrates perfectly**: References BigQuery test data
- **Fast dbt runs**: Minimal models = fast compilation
- **Clear test scenarios**: Each model tests specific features

**Cons**:
- Initial work to create
- We maintain it (but it's small)

## Decision

**We choose Option 3: Custom Minimal dbt Project**

### Rationale

1. **Stability > Convenience**: Version drift risk outweighs initial effort
2. **Test Precision**: Designed exactly for our test needs
3. **Integration**: Seamlessly works with TestDataManager's BigQuery data
4. **Maintainability**: Small, simple, easy to modify
5. **Documentation**: We document it for our purposes

### Implementation Details

**Project Structure**:

**Sources** (3):
```yaml
sources:
  - name: test_analytics
    tables:
      - name: customers  # From TestDataManager
      - name: orders     # From TestDataManager
      - name: products   # From TestDataManager
```

**Staging Models** (3 views):
```sql
-- stg_customers.sql
SELECT
  customer_id,
  customer_name,
  email,  -- PII field
  country,
  upper(country) as country_code,  -- Derived field
  ...
FROM {{ source('test_analytics', 'customers') }}
```

Tests:
- Source dependencies (DEPENDS_ON source)
- Simple transformations
- Column addition (tests HAS_COLUMN)

**Marts Models** (2 tables):
```sql
-- customer_metrics.sql
SELECT
  c.customer_id,
  c.customer_name,
  count(o.order_id) as total_orders,
  sum(o.amount) as total_revenue,
  ...
FROM {{ ref('stg_customers') }} c
LEFT JOIN {{ ref('stg_orders') }} o
  ON c.customer_id = o.customer_id
GROUP BY c.customer_id, c.customer_name
```

Tests:
- Model dependencies (DEPENDS_ON model)
- Multi-table joins
- Aggregations
- Complex business logic

**Model Metadata**:
```yaml
models:
  - name: customer_metrics
    description: "Aggregated customer KPIs"
    columns:
      - name: customer_id
        description: "Unique customer identifier"
        tests:
          - unique
          - not_null
```

Tests:
- Documentation extraction
- Test extraction
- Column metadata

**Key Design Principles**:

1. **No External Dependencies**:
   ```yaml
   # packages.yml
   packages: []  # Intentionally empty
   ```
   Rationale: dbt_utils, dbt-expectations, etc. can change

2. **Simple SQL**:
   - No complex Jinja macros
   - Straightforward transformations
   - Easy to understand

3. **Comprehensive Coverage**:
   - Views and tables (materialization)
   - Sources and models
   - Single-table and multi-table models
   - Column lineage (simple and complex)
   - Tags and descriptions
   - Tests (schema and custom)

4. **Integration with TestDataManager**:
   ```yaml
   sources:
     - name: test_analytics
       database: "{{ env_var('GCP_PROJECT_ID') }}"
       schema: test_analytics  # Created by TestDataManager
   ```

5. **Fast Compilation**:
   - 5 models compile in ~5 seconds
   - Fast feedback loop for testing

**Expected Extraction Results**:

From manifest.json + catalog.json:
```python
{
    "sources": 3,        # customers, orders, products
    "models": 5,         # 3 staging + 2 marts
    "columns": 35,       # ~7 per model average
    "tests": 10,         # unique, not_null, relationships, custom
    "dependencies": 7,   # 3 source deps + 4 model deps
}
```

**Setup Process**:

1. **Create profiles.yml**:
   ```bash
   cp profiles.yml.example ~/.dbt/profiles.yml
   # Edit with GCP credentials
   ```

2. **Compile project**:
   ```bash
   dbt compile  # Generates manifest.json
   ```

3. **Run models** (optional):
   ```bash
   dbt run  # Creates tables/views in BigQuery
   ```

4. **Generate docs**:
   ```bash
   dbt docs generate  # Generates catalog.json
   ```

5. **Use in tests**:
   ```python
   extractor = DbtExtractor(
       manifest_path="target/manifest.json",
       catalog_path="target/catalog.json"
   )
   ```

## Consequences

### Positive

- **Stability**: No version drift, tests never break from upstream
- **Simplicity**: ~200 lines of SQL, easy to understand
- **Control**: Add test scenarios as needed
- **Integration**: Perfect fit with TestDataManager
- **Speed**: Fast dbt compilation/run
- **Documentation**: Serves as example dbt project
- **Maintainability**: Small enough to maintain easily

### Negative

- **Initial Effort**: Had to create from scratch (~4 hours)
- **Maintenance**: We own it (but it's minimal)
- **Not "Real"**: Not a real-world dbt project (but that's ok for tests)

### Risks and Mitigations

**Risk**: Test project diverges from real dbt projects
**Mitigation**:
- Follow dbt best practices
- Use common patterns (staging, marts, sources)
- Review against dbt documentation

**Risk**: Test project doesn't cover all extractor features
**Mitigation**:
- Designed to test key features explicitly
- Easy to extend when adding new extractor capabilities
- Test coverage validated in E2E tests

**Risk**: Becomes unmaintained over time
**Mitigation**:
- Simple enough to maintain easily
- Well-documented (README, comments)
- Version controlled with rest of codebase

## Related Decisions

- **ADR-007**: TestDataManager Pattern (provides BigQuery test data)
- **ADR-006**: Hybrid GCP Testing (why we need dbt artifacts)

## References

- Implementation: `tests/fixtures/dbt/test_project/`
- Documentation: `tests/fixtures/dbt/test_project/README.md`
- Commands: `tests/fixtures/dbt/test_project/COMMANDS.md`
- Setup: `tests/fixtures/dbt/test_project/setup.sh`
- Usage: `tests/e2e/test_dbt_extraction.py`

## Notes

The decision to create a custom dbt project was validated during implementation:

**Pros realized**:
- Setup completed in ~4 hours
- Zero maintenance burden so far
- Perfect integration with BigQuery test data
- Fast dbt compilation (<5 seconds)
- Easy to understand for new developers
- Tests exactly what we need

**Lessons learned**:
- Minimal is better for test projects
- No external dependencies is crucial for stability
- Well-documented test data is as important as code
- Integration between test components (BigQuery + dbt) is key

**Potential future enhancements**:
- Add incremental model (if we support incremental extraction)
- Add snapshot (if we support snapshots)
- Add exposures (if we support exposure extraction)
- Add macros (if we support macro extraction)

But for now, the minimal 5-model project is sufficient and serves its purpose well.
