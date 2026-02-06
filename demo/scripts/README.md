# ContextEngine Scripts

This directory contains utility scripts for managing test data, development tasks, and operations.

## Scripts Overview

### setup_test_data.py

**Purpose**: Manage BigQuery test data for E2E testing

**Description**:
Idempotent script that creates and manages test datasets and tables in BigQuery. Used by E2E tests to ensure consistent, known test data.

**Usage**:
```bash
# Setup test data
python demo/scripts/setup_test_data.py --project-id your-gcp-project

# With custom row count
python demo/scripts/setup_test_data.py --project-id your-gcp-project --row-count 50

# Cleanup test data
python demo/scripts/setup_test_data.py --project-id your-gcp-project --cleanup

# Using service account
python demo/scripts/setup_test_data.py \
    --project-id your-gcp-project \
    --credentials /path/to/service-account-key.json
```

**What It Creates**:

**Datasets** (2):
- `test_analytics`: Business/analytics data
- `test_raw`: Raw event/log data

**Tables** (6):
```
test_analytics.customers (20 rows)
├── customer_id INTEGER REQUIRED
├── customer_name STRING REQUIRED
├── email STRING (PII)
├── signup_date DATE
├── country STRING
├── total_orders INTEGER
└── lifetime_value FLOAT64

test_analytics.orders (40 rows)
├── order_id INTEGER REQUIRED
├── customer_id INTEGER REQUIRED (FK)
├── order_date DATE
├── amount FLOAT64
├── status STRING
└── product_id INTEGER (FK)

test_analytics.products (15 rows)
├── product_id INTEGER REQUIRED
├── product_name STRING REQUIRED
├── category STRING
├── price FLOAT64
└── in_stock BOOLEAN

test_analytics.customer_orders (view)
└── Joins customers, orders, products

test_raw.events (100 rows)
├── event_id STRING REQUIRED
├── user_id INTEGER
├── event_type STRING
├── event_timestamp TIMESTAMP REQUIRED
├── event_data JSON
├── Partitioning: DAY on event_timestamp
└── Clustering: user_id, event_type

test_raw.logs (60 rows)
├── log_id STRING REQUIRED
├── timestamp TIMESTAMP
├── level STRING
├── message STRING
└── source STRING
```

**Features**:
- **Idempotent**: Safe to run multiple times
- **Known Counts**: Returns exact entity/relationship counts
- **Cleanup**: Removes all test data
- **Validation**: Verifies setup succeeded
- **CLI and Programmatic**: Use from command line or Python

**Configuration**:
```bash
# Environment variables (from .env.test)
GCP_PROJECT_ID=your-test-project
TEST_SERVICE_ACCOUNT_KEY=/path/to/key.json  # Optional
TEST_DATA_ROW_COUNT=20  # Default
```

**Returns**:
```python
TestDataCounts(
    datasets=2,
    tables=5,
    views=1,
    columns=40,
    total_entities=48,
    expected_relationships=48
)
```

**Implementation Details**:
- Uses `google-cloud-bigquery` Python client
- Creates data with `insert_rows_json()` for speed
- Deletes datasets with `delete_contents=True` for idempotency
- Wait 2 seconds after deletion for propagation

**Related Documentation**:
- ADR-007: TestDataManager Pattern
- E2E Testing TDD: Section 4 (Test Data)
- Usage: `tests/e2e/conftest.py` (bigquery_test_data fixture)

**Common Issues**:

**Permission Denied**:
```bash
# Solution: Verify service account has roles
# - BigQuery Data Editor
# - BigQuery Job User
```

**Dataset Already Exists**:
```bash
# Solution: Script is idempotent, just re-run
python demo/scripts/setup_test_data.py --project-id PROJECT_ID
```

**Invalid Project ID**:
```bash
# Solution: Use correct GCP project ID
gcloud projects list
python demo/scripts/setup_test_data.py --project-id CORRECT_ID
```

## Adding New Scripts

### Script Template

```python
"""
Script Purpose: Brief description

This script [what it does and why].

Usage:
    python scripts/script_name.py [args]

Example:
    python scripts/script_name.py --input data.csv

Requirements:
    - List dependencies
    - List prerequisites
"""

import argparse
from pathlib import Path


def main():
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Script description"
    )
    parser.add_argument(
        "--input",
        required=True,
        help="Input file path"
    )

    args = parser.parse_args()

    # Script logic here

    return 0


if __name__ == "__main__":
    exit(main())
```

### Script Guidelines

**DO**:
- ✅ Add comprehensive docstring
- ✅ Use argparse for CLI interface
- ✅ Provide usage examples
- ✅ Return appropriate exit codes (0=success, 1=error)
- ✅ Print clear progress/error messages
- ✅ Support environment variables when appropriate
- ✅ Make idempotent when possible

**DON'T**:
- ❌ Hardcode paths or credentials
- ❌ Assume working directory
- ❌ Use print() without context
- ❌ Silently fail
- ❌ Leave resources uncleaned

### Testing Scripts

Scripts should be testable:

```python
# In script
def setup_test_data(project_id, row_count):
    """Setup logic (testable)."""
    # ... implementation

def main():
    """CLI entry point (thin wrapper)."""
    args = parse_args()
    setup_test_data(args.project_id, args.row_count)

# In tests
def test_setup_test_data():
    counts = setup_test_data("test-project", 5)
    assert counts.datasets == 2
```

---

### run_demo_extraction.py

**Purpose**: Orchestrate demo data extraction from all configured sources

**Description**:
Runs all enabled extractors (BigQuery, dbt, Dataplex Glossary) against demo data and populates the Neo4j knowledge graph. Supports mock mode for testing without GCP credentials.

**Usage**:
```bash
# Run with real GCP credentials
python demo/scripts/run_demo_extraction.py

# Run with custom config
python demo/scripts/run_demo_extraction.py --config config/plugins_demo.yaml

# Run in mock mode (no GCP required)
python demo/scripts/run_demo_extraction.py --mock

# Run specific extractors only
python demo/scripts/run_demo_extraction.py --extractors bigquery,dbt

# Dry run (don't persist to Neo4j)
python demo/scripts/run_demo_extraction.py --dry-run

# Verbose output
python demo/scripts/run_demo_extraction.py --verbose
```

**Features**:
- **Mock Mode**: Generate realistic test data without GCP credentials
- **Dry Run**: Test extraction without persisting to Neo4j
- **Selective Extraction**: Run only specific extractors
- **Error Handling**: Continues extraction even if one plugin fails
- **Statistics**: Detailed report of extracted entities and relationships

**Configuration**:
```bash
# Environment variables (in .env file)
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=your-password
GCP_PROJECT=your-gcp-project
DBT_PROJECT_DIR=demo/dbt_projects/ecommerce_analytics

# Or use config file
python demo/scripts/run_demo_extraction.py --config config/plugins_demo.yaml
```

**Output**:
- Entity counts by type
- Relationship counts by type
- Duration and timing statistics
- Error and warning reports

---

### verify_demo_graph.py

**Purpose**: Verify the knowledge graph was populated correctly

**Description**:
Runs verification checks against the Neo4j graph to ensure demo data extraction was successful. Checks entity counts, relationship counts, cross-layer connections, and data quality.

**Usage**:
```bash
# Basic verification
python demo/scripts/verify_demo_graph.py

# Verbose output with all details
python demo/scripts/verify_demo_graph.py --verbose

# Generate JSON report
python demo/scripts/verify_demo_graph.py --output report.json

# Check against specific expected counts
python demo/scripts/verify_demo_graph.py --config config/plugins_demo.yaml

# Quick health check
python demo/scripts/verify_demo_graph.py --quick
```

**Verification Checks**:
- **Entity Counts**: Minimum entities by type (datasets, tables, columns, dbt models, glossary terms)
- **Relationship Counts**: Key relationship types exist (CONTAINS, HAS_COLUMN, DEPENDS_ON, SOURCES_FROM)
- **Layer Coverage**: Physical, Logical, and Business layers have entities
- **Cross-Layer Connections**:
  - BigQuery tables linked to dbt models
  - dbt model dependencies exist
  - Glossary terms applied to assets
- **Lineage Depth**: Lineage reaches at least 3 hops
- **Data Quality**: 90%+ entities have names, <10% orphaned entities

**Expected Counts** (from TDD):
- Total Entities: >= 500
- Total Relationships: >= 1000
- Datasets: 2
- Tables: 6
- Columns: ~80
- dbt Models: ~15
- dbt Sources: 6
- Glossary Terms: ~20

**Output**:
```
DEMO GRAPH VERIFICATION REPORT
==============================
Total Entities:      523
Total Relationships: 1047
Checks Passed:       12/12
Overall Status:      PASS

LAYER STATISTICS
----------------
PHYSICAL LAYER:
  Total Entities: 88
  Health Score:   100%

LOGICAL LAYER:
  Total Entities: 41
  Health Score:   100%

BUSINESS LAYER:
  Total Entities: 18
  Health Score:   100%
```

---

## Future Scripts

Potential scripts to add:

### Data Management
- `export_graph.py`: Export Neo4j graph to file
- `import_graph.py`: Import graph from file
- `snapshot_test_data.py`: Create test data snapshots

### Development
- `generate_test_fixtures.py`: Generate test fixtures
- `validate_config.py`: Validate configuration files
- `check_dependencies.py`: Check external dependencies

### Operations
- `health_check.py`: Check system health
- `migrate_data.py`: Migrate data between versions
- `backup_graph.py`: Backup Neo4j database

## Script Dependencies

Scripts may require additional dependencies:

```bash
# Core dependencies (in requirements.txt)
google-cloud-bigquery>=3.0.0
python-dotenv>=1.0.0

# For new scripts, add to requirements.txt
pip install new-dependency
# Then: echo "new-dependency>=version" >> requirements.txt
```

## Running Scripts in CI/CD

### GitHub Actions Example

```yaml
- name: Setup test data
  run: |
    python demo/scripts/setup_test_data.py \
      --project-id ${{ secrets.GCP_PROJECT_ID }} \
      --credentials ${{ secrets.GCP_SA_KEY }}
  env:
    GCP_PROJECT_ID: ${{ secrets.GCP_PROJECT_ID }}
```

### Docker Example

```dockerfile
# Copy scripts
COPY scripts/ /app/scripts/

# Run script
RUN python /app/demo/scripts/setup_test_data.py --project-id $GCP_PROJECT_ID
```

## Troubleshooting

### Script Fails with "Module not found"

```bash
# Solution: Install dependencies
pip install -r requirements.txt

# Or run from project root
cd /path/to/ContextEngine
python demo/scripts/setup_test_data.py ...
```

### Script Fails with "Permission denied"

```bash
# Solution: Check file permissions
chmod +x demo/scripts/setup_test_data.py

# Or run with python explicitly
python demo/scripts/setup_test_data.py ...
```

### Script Times Out

```bash
# Solution: Increase timeout or reduce data
python demo/scripts/setup_test_data.py --row-count 10  # Smaller dataset
```

## Related Documentation

- **E2E Testing**: `../tests/e2e/README.md`
- **Configuration**: `../config/README.md`
- **ADRs**: `../docs/adr/`

---

**Last Updated**: 2026-01-13
**Script Count**: 3 (setup_test_data.py, run_demo_extraction.py, verify_demo_graph.py)
