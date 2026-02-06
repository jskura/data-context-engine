# dbt Test Fixtures

This directory contains dbt-related test fixtures for testing the DbtExtractor plugin.

## Directory Structure

```
dbt/
├── README.md                  # This file
└── test_project/              # Custom dbt test project
    ├── README.md             # Test project documentation
    ├── dbt_project.yml       # dbt project configuration
    ├── profiles.yml          # BigQuery connection profile
    ├── models/               # dbt models
    │   ├── sources.yml       # Source definitions
    │   ├── staging/          # Staging models (views)
    │   └── marts/            # Mart models (tables)
    └── target/               # Generated artifacts (gitignored)
        ├── manifest.json     # Project graph
        └── catalog.json      # Column metadata
```

## Test Project Overview

### Purpose

The custom dbt test project (`test_project/`) provides a **controlled, stable environment** for testing the DbtExtractor plugin.

**Key Features**:
- ✅ **Known counts**: 5 models, 3 sources, ~10 tests for validation
- ✅ **No external dependencies**: No dbt packages (no version drift)
- ✅ **BigQuery-native**: Uses real BigQuery test data
- ✅ **Complete lineage**: Source → Staging → Mart flow
- ✅ **Minimal complexity**: Simple SQL for targeted testing

### Why Custom Project?

We created our own dbt test project instead of using `jaffle_shop` or other existing projects. See **ADR-008** for the full decision rationale:

**Problems with jaffle_shop**:
- ❌ Version drift (updates break tests)
- ❌ DuckDB-based (we need BigQuery)
- ❌ External dependencies (dbt-utils, etc.)
- ❌ Over-complexity for our testing needs

**Benefits of Custom Project**:
- ✅ Full control over schema and lineage
- ✅ Stable (we control when it changes)
- ✅ Targeted testing (only features we need)
- ✅ BigQuery-native (matches production usage)

## Data Flow

The test project implements a classic **Source → Staging → Mart** architecture:

```
┌─────────────────────────────────────────────────────────────────┐
│ BigQuery Sources (created by setup_test_data.py)               │
├─────────────────────────────────────────────────────────────────┤
│ test_analytics.customers (20 rows)                              │
│ test_analytics.orders (40 rows)                                 │
│ test_analytics.products (15 rows)                               │
└────────────────┬────────────────────────────────────────────────┘
                 │
                 │ source() references
                 ▼
┌─────────────────────────────────────────────────────────────────┐
│ Staging Models (views)                                          │
├─────────────────────────────────────────────────────────────────┤
│ stg_customers    ← SELECT * FROM {{ source(...) }}              │
│ stg_orders       ← SELECT * FROM {{ source(...) }}              │
│ stg_products     ← SELECT * FROM {{ source(...) }}              │
└────────────────┬────────────────────────────────────────────────┘
                 │
                 │ ref() references
                 ▼
┌─────────────────────────────────────────────────────────────────┐
│ Mart Models (tables)                                            │
├─────────────────────────────────────────────────────────────────┤
│ customer_metrics ← Joins stg_customers + stg_orders             │
│ order_summary    ← Joins stg_orders + stg_products              │
└─────────────────────────────────────────────────────────────────┘
```

## Expected Extraction Results

When DbtExtractor processes `test_project/`, we expect specific, known counts:

### Entities

| Entity Type | Count | Examples |
|-------------|-------|----------|
| **Source** | 3 | customers, orders, products |
| **Model** | 5 | 3 staging + 2 marts |
| **Column** | ~35 | All columns from models |
| **Test** | ~10 | unique, not_null, relationships |

**Total Entities**: ~50-55

### Relationships

| Relationship Type | Count | Examples |
|-------------------|-------|----------|
| **DEPENDS_ON** | 5 | model → source, model → model |
| **HAS_COLUMN** | ~35 | model → column |
| **HAS_TEST** | ~10 | model/column → test |

**Total Relationships**: ~50

### Validation Example

```python
def test_dbt_extraction(dbt_project_dir, neo4j_storage):
    """E2E test with known counts."""
    extractor = DbtExtractor(project_dir=str(dbt_project_dir))

    # Extract and store
    entities = list(extractor.extract_entities())
    neo4j_storage.store_entities(entities)

    # Validate known counts
    assert neo4j_storage.count_nodes("DbtSource") == 3
    assert neo4j_storage.count_nodes("DbtModel") == 5
    assert neo4j_storage.count_relationships("DEPENDS_ON") == 5
```

## Usage in Tests

### Fixture Setup

The test project is exposed via pytest fixtures:

```python
# In tests/e2e/conftest.py
@pytest.fixture(scope="session")
def dbt_project_dir():
    """Path to dbt test project."""
    project_dir = Path(__file__).parent.parent / "fixtures" / "dbt" / "test_project"
    assert project_dir.exists(), f"dbt test project not found: {project_dir}"
    return project_dir

@pytest.fixture(scope="session")
def dbt_artifacts(dbt_project_dir):
    """Validate dbt artifacts exist."""
    manifest_path = dbt_project_dir / "target" / "manifest.json"
    catalog_path = dbt_project_dir / "target" / "catalog.json"

    assert manifest_path.exists(), "manifest.json not found (run 'dbt compile')"
    assert catalog_path.exists(), "catalog.json not found (run 'dbt docs generate')"

    return {
        "manifest": str(manifest_path),
        "catalog": str(catalog_path),
    }
```

### Test Example

```python
@pytest.mark.e2e
@pytest.mark.requires_dbt
def test_dbt_extractor(dbt_project_dir, dbt_artifacts, neo4j_storage):
    """Test DbtExtractor with test project."""
    # Configure extractor
    config = {
        "project_dir": str(dbt_project_dir),
        "manifest_path": dbt_artifacts["manifest"],
        "catalog_path": dbt_artifacts["catalog"],
    }

    # Extract
    extractor = DbtExtractor(**config)
    entities = list(extractor.extract_entities())
    relationships = list(extractor.extract_relationships())

    # Store
    neo4j_storage.store_entities(entities)
    neo4j_storage.store_relationships(relationships)

    # Validate (known counts)
    assert neo4j_storage.count_nodes("DbtSource") == 3
    assert neo4j_storage.count_nodes("DbtModel") == 5
    assert len(entities) >= 50  # ~50-55 entities
```

## Prerequisites

### 1. Install dbt-bigquery

```bash
pip install dbt-bigquery
```

### 2. Configure dbt Profile

The test project uses environment variables from `.env.test`:

```yaml
# ~/.dbt/profiles.yml or test_project/profiles.yml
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

### 3. Create BigQuery Test Data

The dbt models depend on BigQuery test data:

```bash
# Create source tables in BigQuery
python demo/scripts/setup_test_data.py --project-id your-gcp-project
```

This creates:
- `test_analytics.customers`
- `test_analytics.orders`
- `test_analytics.products`

Which are referenced by the dbt sources.

### 4. Compile dbt Project

```bash
cd tests/fixtures/dbt/test_project

# Compile (generates manifest.json)
dbt compile

# Generate docs (generates catalog.json)
dbt docs generate
```

The generated artifacts (`target/manifest.json` and `target/catalog.json`) are used by DbtExtractor.

## Running dbt Commands

### Compile Models

```bash
cd tests/fixtures/dbt/test_project
dbt compile
```

**Output**: `target/manifest.json` (project graph)

**Use Case**: Required before running DbtExtractor tests

### Run Models

```bash
dbt run
```

**Output**: Creates views/tables in BigQuery `dbt_test_models` dataset

**Use Case**: Optional - for manual testing/validation

### Test Models

```bash
dbt test
```

**Output**: Runs all dbt tests

**Use Case**: Validates the test project itself

### Generate Documentation

```bash
dbt docs generate
```

**Output**: `target/catalog.json` (column metadata)

**Use Case**: Required for full DbtExtractor testing

### Clean Generated Files

```bash
dbt clean
```

**Output**: Removes `target/` and `dbt_packages/` directories

**Use Case**: Fresh start or troubleshooting

## Model Details

### Staging Models (Views)

**Location**: `models/staging/`

**Materialization**: Views

**Purpose**: Clean, standardized interface to source data

**Models**:
1. **stg_customers.sql**
   ```sql
   SELECT
       customer_id,
       customer_name,
       email,
       signup_date,
       country,
       total_orders,
       lifetime_value
   FROM {{ source('test_analytics', 'customers') }}
   ```

2. **stg_orders.sql**
   ```sql
   SELECT
       order_id,
       customer_id,
       order_date,
       amount,
       status,
       product_id
   FROM {{ source('test_analytics', 'orders') }}
   ```

3. **stg_products.sql**
   ```sql
   SELECT
       product_id,
       product_name,
       category,
       price,
       in_stock
   FROM {{ source('test_analytics', 'products') }}
   ```

### Mart Models (Tables)

**Location**: `models/marts/`

**Materialization**: Tables

**Purpose**: Business-ready analytics tables

**Models**:
1. **customer_metrics.sql**
   ```sql
   SELECT
       c.customer_id,
       c.customer_name,
       c.country,
       COUNT(o.order_id) as order_count,
       SUM(o.amount) as total_spent,
       MAX(o.order_date) as last_order_date
   FROM {{ ref('stg_customers') }} c
   LEFT JOIN {{ ref('stg_orders') }} o ON c.customer_id = o.customer_id
   GROUP BY 1, 2, 3
   ```

2. **order_summary.sql**
   ```sql
   SELECT
       o.order_id,
       o.order_date,
       o.amount,
       o.status,
       p.product_name,
       p.category
   FROM {{ ref('stg_orders') }} o
   LEFT JOIN {{ ref('stg_products') }} p ON o.product_id = p.product_id
   ```

## Testing Strategy

### Unit Tests (DbtExtractor Logic)

Test the extractor's ability to parse dbt artifacts:

```python
def test_parse_manifest(dbt_artifacts):
    """Unit test: Parse manifest.json."""
    parser = DbtManifestParser(dbt_artifacts["manifest"])
    models = parser.extract_models()
    assert len(models) == 5
```

### Integration Tests (Extractor → Storage)

Test the flow from dbt artifacts to graph storage:

```python
def test_dbt_to_storage(dbt_project_dir, neo4j_storage):
    """Integration test: dbt → storage."""
    extractor = DbtExtractor(project_dir=str(dbt_project_dir))
    entities = list(extractor.extract_entities())

    neo4j_storage.store_entities(entities)
    assert neo4j_storage.count_nodes("DbtModel") == 5
```

### E2E Tests (Full Workflow)

Test the complete dbt extraction workflow:

```python
@pytest.mark.e2e
@pytest.mark.requires_dbt
def test_full_dbt_workflow(dbt_project_dir, neo4j_storage):
    """E2E test: Full dbt extraction workflow."""
    # Extract
    extractor = DbtExtractor(project_dir=str(dbt_project_dir))
    entities = list(extractor.extract_entities())
    relationships = list(extractor.extract_relationships())

    # Store
    neo4j_storage.store_entities(entities)
    neo4j_storage.store_relationships(relationships)

    # Validate lineage
    result = neo4j_storage.query("""
        MATCH (source:DbtSource)-[:USED_BY]->(model:DbtModel)
        RETURN count(*) as lineage_count
    """)
    assert result[0]["lineage_count"] >= 3
```

## Maintenance Guidelines

### DO

✅ **Keep models simple**: No complex Jinja, macros, or packages

✅ **Maintain known counts**: Update tests when adding/removing models

✅ **Document changes**: Update this README when changing structure

✅ **Test locally**: Run `dbt compile` and `dbt test` after changes

✅ **Preserve stability**: This is test infrastructure, not production code

### DON'T

❌ **Don't add dbt packages**: No dependencies on external packages

❌ **Don't use complex Jinja**: Keep models simple and readable

❌ **Don't change frequently**: Stability is more important than features

❌ **Don't mirror production**: This is for testing, not real analytics

❌ **Don't add too many models**: Keep it minimal (5-10 models max)

## Troubleshooting

### "manifest.json not found"

```bash
# Solution: Compile the project
cd tests/fixtures/dbt/test_project
dbt compile
```

### "Source 'test_analytics.customers' not found"

```bash
# Solution: Create BigQuery test data first
python demo/scripts/setup_test_data.py --project-id your-gcp-project
```

### "dbt command not found"

```bash
# Solution: Install dbt-bigquery
pip install dbt-bigquery

# Or install from requirements
pip install -r requirements.txt
```

### "Authentication failed" (BigQuery)

```bash
# Solution 1: Check credentials file
echo $GOOGLE_APPLICATION_CREDENTIALS
cat $GOOGLE_APPLICATION_CREDENTIALS  # Should be valid JSON

# Solution 2: Use gcloud auth
gcloud auth application-default login

# Solution 3: Check profiles.yml
cat ~/.dbt/profiles.yml  # Verify project ID and keyfile path
```

### "Test failures"

```bash
# Run dbt tests to see what's failing
cd tests/fixtures/dbt/test_project
dbt test --debug

# Check model compilation
dbt compile --debug
```

## Version Compatibility

**dbt Versions**:
- Designed for dbt-core >= 1.5.0
- Compatible with dbt-bigquery >= 1.5.0

**Python Versions**:
- Python >= 3.9

**BigQuery**:
- Any version (uses standard SQL)

## Related Documentation

- **Test Project README**: `test_project/README.md` (detailed project documentation)
- **E2E Tests**: `../../e2e/README.md` (E2E testing guide)
- **Test Data Setup**: `../../../demo/scripts/README.md` (setup_test_data.py)
- **ADR-008**: Custom dbt Test Project (decision rationale)
- **Fixtures README**: `../README.md` (fixtures overview)

---

**Last Updated**: 2024-01-23
**Models**: 5 (3 staging + 2 marts)
**Sources**: 3 (customers, orders, products)

