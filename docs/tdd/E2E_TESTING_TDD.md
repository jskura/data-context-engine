# End-to-End Testing - Technical Design Document

**Component**: Phase 10 - End-to-End Testing
**Author**: Knowledge Extraction Team
**Date**: 2025-01-21
**Status**: Design Phase
**Version**: 1.0

---

## 1. Executive Summary

This document provides the complete technical specification for End-to-End (E2E) testing of the Knowledge Extraction Platform. This testing phase validates that all extractors work together correctly, producing an accurate and complete knowledge graph.

### Key Requirements

1. **Test Environment Setup**: Reproducible test environments (BigQuery, dbt, Neo4j)
2. **Test Data**: Representative sample data covering all entity types and relationships
3. **Full Extraction Workflow**: Test complete pipeline from source → extraction → graph
4. **Data Quality Validation**: Verify completeness, accuracy, and consistency
5. **Cross-Extractor Integration**: Validate relationships between different extractors
6. **Performance Benchmarks**: Measure extraction speed and resource usage
7. **Documentation**: Complete runbook for reproducing tests
8. **Success Criteria**: Clear metrics for production readiness

### Value Proposition

End-to-End testing is **critical** because:
1. **Validates Integration**: Proves all components work together
2. **Catches Edge Cases**: Finds issues only visible with real data
3. **Performance Reality Check**: Real-world speed vs synthetic benchmarks
4. **Production Confidence**: Provides evidence system is ready
5. **Documentation**: Creates operational runbook for deployment

### Testing Scope

**In Scope**:
- ✅ BigQuery Extractor with real/test GCP project
- ✅ dbt Extractor with jaffle_shop or custom project
- ✅ Dataform Extractor (optional - if GCP Dataform available)
- ✅ Neo4j storage with validation queries
- ✅ PluginManager orchestration
- ✅ Cross-extractor entity resolution (SAME_AS relationships)

**Out of Scope** (for now):
- ❌ Dataplex Catalog Extractor (requires Dataplex setup)
- ❌ Dataplex Lineage Extractor (requires Dataplex Data Lineage)
- ❌ Dataplex Glossary Extractor (requires Dataplex Glossary)
- ❌ Production-scale data (millions of tables)
- ❌ Multi-region/distributed testing

---

## 2. Test Environment Architecture

### 2.1 Environment Diagram

```
┌─────────────────────────────────────────────────────────────┐
│                    Test Environment                          │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  Google Cloud Platform (Test Project)                 │  │
│  │  ┌────────────────────────────────────────────────┐  │  │
│  │  │  BigQuery Test Project                          │  │  │
│  │  │  - test_analytics dataset                       │  │  │
│  │  │    ├── customers (table)                        │  │  │
│  │  │    ├── orders (table)                           │  │  │
│  │  │    ├── products (table)                         │  │  │
│  │  │    └── customer_orders (view)                   │  │  │
│  │  │                                                  │  │  │
│  │  │  - test_raw dataset                             │  │  │
│  │  │    ├── events (table)                           │  │  │
│  │  │    └── logs (table)                             │  │  │
│  │  └────────────────────────────────────────────────┘  │  │
│  └──────────────────────────────────────────────────────┘  │
│                                                              │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  dbt Test Project (Local)                            │  │
│  │  ┌────────────────────────────────────────────────┐  │  │
│  │  │  jaffle_shop (dbt Example Project)              │  │  │
│  │  │  models/                                        │  │  │
│  │  │    ├── staging/                                 │  │  │
│  │  │    │   ├── stg_customers.sql                    │  │  │
│  │  │    │   └── stg_orders.sql                       │  │  │
│  │  │    └── marts/                                   │  │  │
│  │  │        ├── customers.sql                        │  │  │
│  │  │        └── orders.sql                           │  │  │
│  │  │                                                  │  │  │
│  │  │  target/                                        │  │  │
│  │  │    ├── manifest.json (generated)                │  │  │
│  │  │    └── catalog.json (generated)                 │  │  │
│  │  └────────────────────────────────────────────────┘  │  │
│  └──────────────────────────────────────────────────────┘  │
│                                                              │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  Knowledge Extraction Platform (Local)               │  │
│  │  ┌────────────────────────────────────────────────┐  │  │
│  │  │  PluginManager                                  │  │  │
│  │  │    ├── BigQueryExtractor                        │  │  │
│  │  │    └── DbtExtractor                             │  │  │
│  │  └────────────────────────────────────────────────┘  │  │
│  └──────────────────────────────────────────────────────┘  │
│                          │                                   │
│                          ▼                                   │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  Neo4j Database (Docker)                             │  │
│  │  - Port: 7687 (bolt)                                 │  │
│  │  - Port: 7474 (browser)                              │  │
│  │  - Database: test_kg                                 │  │
│  └──────────────────────────────────────────────────────┘  │
│                                                              │
└──────────────────────────────────────────────────────────────┘
```

### 2.2 Environment Requirements

#### **Google Cloud Platform**

**Test Project Setup**:
```bash
# Create test project (or use existing)
gcloud projects create context-engine-test --name="Context Engine Test"

# Set default project
gcloud config set project context-engine-test

# Enable BigQuery API
gcloud services enable bigquery.googleapis.com

# Create service account for testing
gcloud iam service-accounts create context-engine-test \
  --display-name="Context Engine Test Service Account"

# Grant BigQuery permissions
gcloud projects add-iam-policy-binding context-engine-test \
  --member="serviceAccount:context-engine-test@context-engine-test.iam.gserviceaccount.com" \
  --role="roles/bigquery.dataViewer"

# Download service account key
gcloud iam service-accounts keys create test-sa-key.json \
  --iam-account=context-engine-test@context-engine-test.iam.gserviceaccount.com
```

**Estimated Costs**:
- BigQuery: ~$0.01/day (minimal storage + queries)
- Total: <$1/month for test environment

#### **Local Development Environment**

**Required Software**:
- Python 3.9+
- Docker & Docker Compose
- Git
- dbt-core (or dbt-bigquery)

**Disk Space**:
- ~500MB for Neo4j Docker image
- ~1GB for test data and logs
- Total: ~2GB

**Network**:
- Outbound internet for GCP API calls
- Docker network for Neo4j

---

## 3. Test Data Specification

### 3.1 BigQuery Test Data

#### **Dataset: test_analytics**

**Table: customers**
```sql
CREATE TABLE `test_analytics.customers` (
  customer_id INT64,
  customer_name STRING,
  email STRING,
  signup_date DATE,
  country STRING,
  total_orders INT64,
  lifetime_value FLOAT64
);

-- Sample data (20 rows)
INSERT INTO `test_analytics.customers` VALUES
  (1, 'Alice Johnson', 'alice@example.com', '2023-01-15', 'USA', 5, 1250.00),
  (2, 'Bob Smith', 'bob@example.com', '2023-02-20', 'Canada', 3, 780.50),
  (3, 'Carol Davis', 'carol@example.com', '2023-03-10', 'UK', 8, 2100.00),
  -- ... 17 more rows
;
```

**Table: orders**
```sql
CREATE TABLE `test_analytics.orders` (
  order_id INT64,
  customer_id INT64,
  order_date DATE,
  amount FLOAT64,
  status STRING,
  product_id INT64
);

-- Sample data (50 rows)
INSERT INTO `test_analytics.orders` VALUES
  (101, 1, '2023-04-01', 250.00, 'completed', 1001),
  (102, 1, '2023-04-15', 180.50, 'completed', 1002),
  (103, 2, '2023-04-20', 420.00, 'completed', 1003),
  -- ... 47 more rows
;
```

**Table: products**
```sql
CREATE TABLE `test_analytics.products` (
  product_id INT64,
  product_name STRING,
  category STRING,
  price FLOAT64,
  in_stock BOOL
);

-- Sample data (15 rows)
INSERT INTO `test_analytics.products` VALUES
  (1001, 'Laptop Pro', 'Electronics', 1299.99, true),
  (1002, 'Wireless Mouse', 'Electronics', 29.99, true),
  (1003, 'Office Chair', 'Furniture', 299.99, true),
  -- ... 12 more rows
;
```

**View: customer_orders**
```sql
CREATE VIEW `test_analytics.customer_orders` AS
SELECT
  c.customer_id,
  c.customer_name,
  c.email,
  o.order_id,
  o.order_date,
  o.amount,
  p.product_name,
  p.category
FROM `test_analytics.customers` c
JOIN `test_analytics.orders` o ON c.customer_id = o.customer_id
JOIN `test_analytics.products` p ON o.product_id = p.product_id;
```

#### **Dataset: test_raw**

**Table: events**
```sql
CREATE TABLE `test_raw.events` (
  event_id STRING,
  user_id INT64,
  event_type STRING,
  event_timestamp TIMESTAMP,
  event_data JSON
)
PARTITION BY DATE(event_timestamp)
CLUSTER BY user_id, event_type;

-- Sample data (100 rows)
```

**Table: logs**
```sql
CREATE TABLE `test_raw.logs` (
  log_id STRING,
  timestamp TIMESTAMP,
  level STRING,
  message STRING,
  source STRING
);

-- Sample data (50 rows)
```

### 3.2 dbt Test Project

**Option 1: Use jaffle_shop** (Recommended)

```bash
# Clone dbt's example project
git clone https://github.com/dbt-labs/jaffle_shop.git test-dbt-project
cd test-dbt-project

# Install dependencies
dbt deps

# Configure profiles.yml to point to test BigQuery
cat > ~/.dbt/profiles.yml << EOF
jaffle_shop:
  target: test
  outputs:
    test:
      type: bigquery
      method: service-account
      project: context-engine-test
      dataset: dbt_test
      keyfile: /path/to/test-sa-key.json
      threads: 4
      timeout_seconds: 300
EOF

# Run dbt to create tables
dbt run

# Generate manifest and catalog
dbt compile
dbt docs generate
```

**jaffle_shop Models**:
- `stg_customers.sql` - Staging layer for customers
- `stg_orders.sql` - Staging layer for orders
- `stg_payments.sql` - Staging layer for payments
- `customers.sql` - Customer-level aggregates
- `orders.sql` - Order-level aggregates

**Option 2: Minimal Custom Project**

```bash
# Create new dbt project
dbt init test_project

# Create simple models
cat > models/staging/stg_customers.sql << EOF
SELECT
  customer_id,
  UPPER(customer_name) as customer_name,
  email
FROM {{ source('test_analytics', 'customers') }}
EOF

cat > models/marts/customer_lifetime_value.sql << EOF
SELECT
  c.customer_id,
  c.customer_name,
  COUNT(o.order_id) as total_orders,
  SUM(o.amount) as lifetime_value
FROM {{ ref('stg_customers') }} c
LEFT JOIN {{ source('test_analytics', 'orders') }} o
  ON c.customer_id = o.customer_id
GROUP BY 1, 2
EOF
```

### 3.3 Expected Entity Counts

After extraction, Neo4j should contain:

| Entity Type | Source | Expected Count | Notes |
|-------------|--------|----------------|-------|
| DATASET | BigQuery | 2 | test_analytics, test_raw |
| TABLE | BigQuery | 5 | customers, orders, products, events, logs |
| VIEW | BigQuery | 1 | customer_orders |
| COLUMN | BigQuery | ~40 | All columns from all tables |
| MODEL | dbt | 5-10 | Depends on jaffle_shop version |
| SOURCE | dbt | 3 | customers, orders, products |
| TEST | dbt | 10-15 | dbt generic tests |
| **TOTAL** | - | **~75-100** | Varies by configuration |

**Relationships Expected**: ~150-200
- HAS_COLUMN: ~40 (tables → columns)
- CONTAINS: ~5 (datasets → tables)
- DERIVED_FROM: ~10 (views → tables)
- DEPENDS_ON: ~20 (dbt models → models/sources)
- SOURCES_FROM: ~5 (dbt models → BigQuery tables)
- HAS_TEST: ~15 (models → tests)
- SAME_AS: ~5 (dbt sources → BigQuery tables)

---

## 4. Test Scenarios and Cases

### 4.1 Test Categories

#### **Category 1: Full Extraction Workflow**

**Test: test_full_extraction_pipeline**
```python
@pytest.mark.e2e
@pytest.mark.slow
def test_full_extraction_pipeline(test_config, neo4j_adapter):
    """
    Test complete extraction workflow: BigQuery + dbt → Neo4j.

    Validates:
    - PluginManager can load configuration
    - Both extractors run successfully
    - Entities are created in Neo4j
    - Relationships are created
    - No critical errors
    """

    # Clear Neo4j database
    neo4j_adapter.execute_query("MATCH (n) DETACH DELETE n", {})

    # Run extraction
    manager = PluginManager.from_yaml(test_config)

    start_time = time.time()
    results = manager.run_all()
    duration = time.time() - start_time

    # Validate results
    assert results is not None
    assert "BigQueryExtractor" in results
    assert "DbtExtractor" in results

    # Check for errors
    for plugin_name, result in results.items():
        assert result.get("status") == "success", \
            f"{plugin_name} failed: {result.get('error')}"

    # Verify entities in Neo4j
    total_entities = neo4j_adapter.execute_query(
        "MATCH (n:Entity) RETURN count(n) as count", {}
    )[0]["count"]

    assert total_entities >= 75, \
        f"Expected at least 75 entities, got {total_entities}"

    # Verify relationships
    total_relationships = neo4j_adapter.execute_query(
        "MATCH ()-[r]->() RETURN count(r) as count", {}
    )[0]["count"]

    assert total_relationships >= 150, \
        f"Expected at least 150 relationships, got {total_relationships}"

    # Performance check
    assert duration < 120, \
        f"Extraction took {duration}s, expected <120s"

    print(f"✅ Full extraction completed in {duration:.2f}s")
    print(f"   - Entities: {total_entities}")
    print(f"   - Relationships: {total_relationships}")
```

#### **Category 2: BigQuery Data Quality**

**Test: test_bigquery_tables_extracted**
```python
@pytest.mark.e2e
def test_bigquery_tables_extracted(neo4j_adapter):
    """Verify all BigQuery tables are extracted."""

    expected_tables = [
        "customers",
        "orders",
        "products",
        "customer_orders",  # view
        "events",
        "logs"
    ]

    for table_name in expected_tables:
        result = neo4j_adapter.execute_query(
            """
            MATCH (t:Entity {source_system: 'bigquery'})
            WHERE toLower(t.name) = $table_name
            RETURN t
            """,
            {"table_name": table_name.lower()}
        )

        assert len(result) > 0, \
            f"BigQuery table '{table_name}' not found in graph"

        entity = result[0]["t"]
        assert entity["entity_type"] in ["table", "view"], \
            f"'{table_name}' has wrong entity_type: {entity['entity_type']}"

**Test: test_bigquery_columns_complete**
```python
@pytest.mark.e2e
def test_bigquery_columns_complete(neo4j_adapter):
    """Verify columns are extracted for all tables."""

    # Get all BigQuery tables
    tables = neo4j_adapter.execute_query(
        """
        MATCH (t:Entity {source_system: 'bigquery', entity_type: 'table'})
        RETURN t.canonical_id as table_id, t.name as table_name
        """,
        {}
    )

    for table in tables:
        # Count columns for this table
        column_count = neo4j_adapter.execute_query(
            """
            MATCH (t:Entity {canonical_id: $table_id})-[:HAS_COLUMN]->(c)
            RETURN count(c) as count
            """,
            {"table_id": table["table_id"]}
        )[0]["count"]

        assert column_count > 0, \
            f"Table '{table['table_name']}' has no columns"

        print(f"  ✅ {table['table_name']}: {column_count} columns")

**Test: test_bigquery_view_dependencies**
```python
@pytest.mark.e2e
def test_bigquery_view_dependencies(neo4j_adapter):
    """Verify views have DERIVED_FROM relationships to source tables."""

    # Find all views
    views = neo4j_adapter.execute_query(
        """
        MATCH (v:Entity {source_system: 'bigquery', entity_type: 'view'})
        RETURN v.canonical_id as view_id, v.name as view_name
        """,
        {}
    )

    assert len(views) >= 1, "No views found (expected customer_orders view)"

    for view in views:
        # Check for DERIVED_FROM relationships
        dependencies = neo4j_adapter.execute_query(
            """
            MATCH (v:Entity {canonical_id: $view_id})-[:DERIVED_FROM]->(t)
            RETURN t.name as table_name
            """,
            {"view_id": view["view_id"]}
        )

        assert len(dependencies) > 0, \
            f"View '{view['view_name']}' has no DERIVED_FROM relationships"

        dep_names = [d["table_name"] for d in dependencies]
        print(f"  ✅ {view['view_name']} depends on: {', '.join(dep_names)}")

**Test: test_bigquery_pii_detection**
```python
@pytest.mark.e2e
def test_bigquery_pii_detection(neo4j_adapter):
    """Verify PII columns are detected and tagged."""

    # Look for email column (should be marked as PII)
    email_columns = neo4j_adapter.execute_query(
        """
        MATCH (c:Entity {source_system: 'bigquery', entity_type: 'column'})
        WHERE toLower(c.name) CONTAINS 'email'
        RETURN c.name as column_name,
               c.has_pii as has_pii,
               c.canonical_id as column_id
        """,
        {}
    )

    assert len(email_columns) > 0, "No email columns found"

    for col in email_columns:
        # Email columns should be marked as PII
        assert col.get("has_pii") == True, \
            f"Email column '{col['column_name']}' not marked as PII"

        print(f"  ✅ {col['column_name']} correctly marked as PII")
```

#### **Category 3: dbt Data Quality**

**Test: test_dbt_models_extracted**
```python
@pytest.mark.e2e
def test_dbt_models_extracted(neo4j_adapter):
    """Verify dbt models are extracted."""

    models = neo4j_adapter.execute_query(
        """
        MATCH (m:Entity {source_system: 'dbt', entity_type: 'model'})
        RETURN count(m) as count
        """,
        {}
    )[0]["count"]

    assert models >= 5, \
        f"Expected at least 5 dbt models, found {models}"

    print(f"  ✅ Found {models} dbt models")

**Test: test_dbt_model_dependencies**
```python
@pytest.mark.e2e
def test_dbt_model_dependencies(neo4j_adapter):
    """Verify dbt model dependencies are correct."""

    # Get all models with dependencies
    models_with_deps = neo4j_adapter.execute_query(
        """
        MATCH (m1:Entity {source_system: 'dbt'})-[:DEPENDS_ON]->(m2)
        RETURN m1.name as model, m2.name as depends_on
        """,
        {}
    )

    assert len(models_with_deps) > 0, \
        "No dbt model dependencies found"

    # Verify specific known dependencies (jaffle_shop)
    # customers model should depend on stg_customers
    customers_deps = neo4j_adapter.execute_query(
        """
        MATCH (m:Entity {source_system: 'dbt'})
        WHERE toLower(m.name) = 'customers'
        MATCH (m)-[:DEPENDS_ON]->(dep)
        RETURN dep.name as depends_on
        """,
        {}
    )

    if len(customers_deps) > 0:
        dep_names = [d["depends_on"] for d in customers_deps]
        assert any("stg" in d.lower() for d in dep_names), \
            f"customers model should depend on staging model, got: {dep_names}"

        print(f"  ✅ customers → {', '.join(dep_names)}")

**Test: test_dbt_tests_linked**
```python
@pytest.mark.e2e
def test_dbt_tests_linked(neo4j_adapter):
    """Verify dbt tests are linked to models."""

    tests = neo4j_adapter.execute_query(
        """
        MATCH (m:Entity {source_system: 'dbt'})-[:HAS_TEST]->(t:Entity {entity_type: 'test'})
        RETURN m.name as model, t.name as test
        """,
        {}
    )

    assert len(tests) >= 5, \
        f"Expected at least 5 model-test relationships, found {len(tests)}"

    for test in tests[:5]:  # Show first 5
        print(f"  ✅ {test['model']} has test: {test['test']}")

**Test: test_dbt_column_lineage**
```python
@pytest.mark.e2e
def test_dbt_column_lineage(neo4j_adapter):
    """Verify column-level lineage is extracted (if configured)."""

    # Check if any column-level lineage exists
    column_lineage = neo4j_adapter.execute_query(
        """
        MATCH (c1:Entity {entity_type: 'column'})-[:DERIVED_FROM]->(c2:Entity {entity_type: 'column'})
        WHERE c1.source_system = 'dbt'
        RETURN count(*) as count
        """,
        {}
    )[0]["count"]

    # Column lineage is optional but recommended
    if column_lineage > 0:
        print(f"  ✅ Found {column_lineage} column-level lineage relationships")
    else:
        print(f"  ⚠️  No column-level lineage found (check extract_column_lineage config)")
```

#### **Category 4: Cross-Extractor Integration**

**Test: test_cross_extractor_same_as**
```python
@pytest.mark.e2e
def test_cross_extractor_same_as(neo4j_adapter):
    """
    Verify SAME_AS relationships link dbt sources to BigQuery tables.

    This is critical for cross-platform lineage.
    """

    same_as_links = neo4j_adapter.execute_query(
        """
        MATCH (dbt:Entity {source_system: 'dbt'})-[:SAME_AS]->(bq:Entity {source_system: 'bigquery'})
        RETURN dbt.name as dbt_name,
               bq.name as bq_name,
               dbt.entity_type as dbt_type,
               bq.entity_type as bq_type
        """,
        {}
    )

    assert len(same_as_links) >= 3, \
        f"Expected at least 3 SAME_AS links, found {len(same_as_links)}"

    for link in same_as_links:
        print(f"  ✅ dbt.{link['dbt_name']} → BigQuery.{link['bq_name']}")

        # Verify entity types make sense
        assert link['bq_type'] in ['table', 'view'], \
            f"BigQuery entity should be table/view, got {link['bq_type']}"

**Test: test_end_to_end_lineage**
```python
@pytest.mark.e2e
def test_end_to_end_lineage(neo4j_adapter):
    """
    Test full lineage path: BigQuery table → dbt source → dbt model.

    This validates the complete data flow.
    """

    # Find a path from BigQuery to dbt model
    paths = neo4j_adapter.execute_query(
        """
        MATCH path = (bq:Entity {source_system: 'bigquery', entity_type: 'table'})
                     -[:SAME_AS|SOURCES_FROM*1..2]-
                     (dbt_model:Entity {source_system: 'dbt', entity_type: 'model'})
        RETURN bq.name as source_table,
               dbt_model.name as target_model,
               length(path) as path_length
        LIMIT 5
        """,
        {}
    )

    assert len(paths) > 0, \
        "No end-to-end lineage paths found from BigQuery to dbt models"

    for path in paths:
        print(f"  ✅ Lineage: BigQuery.{path['source_table']} → "
              f"dbt.{path['target_model']} (hops: {path['path_length']})")

**Test: test_entity_id_uniqueness**
```python
@pytest.mark.e2e
def test_entity_id_uniqueness(neo4j_adapter):
    """Verify all canonical IDs are unique."""

    duplicates = neo4j_adapter.execute_query(
        """
        MATCH (n:Entity)
        WITH n.canonical_id as id, count(*) as count
        WHERE count > 1
        RETURN id, count
        """,
        {}
    )

    assert len(duplicates) == 0, \
        f"Found {len(duplicates)} duplicate canonical IDs: {duplicates}"

    print(f"  ✅ All canonical IDs are unique")

**Test: test_no_orphaned_relationships**
```python
@pytest.mark.e2e
def test_no_orphaned_relationships(neo4j_adapter):
    """Verify all relationships connect to existing entities."""

    # Check for relationships with missing source
    orphaned_sources = neo4j_adapter.execute_query(
        """
        MATCH ()-[r]->()
        WHERE NOT exists((startNode(r)))
        RETURN count(r) as count
        """,
        {}
    )[0]["count"]

    # Check for relationships with missing target
    orphaned_targets = neo4j_adapter.execute_query(
        """
        MATCH ()-[r]->()
        WHERE NOT exists((endNode(r)))
        RETURN count(r) as count
        """,
        {}
    )[0]["count"]

    assert orphaned_sources == 0, \
        f"Found {orphaned_sources} relationships with missing source"
    assert orphaned_targets == 0, \
        f"Found {orphaned_targets} relationships with missing target"

    print(f"  ✅ No orphaned relationships")
```

#### **Category 5: Performance Benchmarks**

**Test: test_extraction_performance**
```python
@pytest.mark.e2e
@pytest.mark.performance
def test_extraction_performance(test_config, neo4j_adapter):
    """Measure extraction performance and validate against targets."""

    # Clear database
    neo4j_adapter.execute_query("MATCH (n) DETACH DELETE n", {})

    manager = PluginManager.from_yaml(test_config)

    # Measure BigQuery extraction
    start = time.time()
    bq_result = manager.run_plugin("BigQueryExtractor")
    bq_duration = time.time() - start

    # Measure dbt extraction
    start = time.time()
    dbt_result = manager.run_plugin("DbtExtractor")
    dbt_duration = time.time() - start

    # Get entity counts
    entity_count = neo4j_adapter.execute_query(
        "MATCH (n:Entity) RETURN count(n) as count", {}
    )[0]["count"]

    # Performance targets
    assert bq_duration < 60, \
        f"BigQuery extraction took {bq_duration:.2f}s, expected <60s"
    assert dbt_duration < 60, \
        f"dbt extraction took {dbt_duration:.2f}s, expected <60s"

    total_duration = bq_duration + dbt_duration
    assert total_duration < 120, \
        f"Total extraction took {total_duration:.2f}s, expected <120s"

    # Throughput
    entities_per_second = entity_count / total_duration

    print(f"\n📊 Performance Metrics:")
    print(f"  BigQuery extraction: {bq_duration:.2f}s")
    print(f"  dbt extraction: {dbt_duration:.2f}s")
    print(f"  Total duration: {total_duration:.2f}s")
    print(f"  Total entities: {entity_count}")
    print(f"  Throughput: {entities_per_second:.1f} entities/sec")

**Test: test_neo4j_query_performance**
```python
@pytest.mark.e2e
@pytest.mark.performance
def test_neo4j_query_performance(neo4j_adapter):
    """Test Neo4j query performance for common operations."""

    queries = {
        "Count all entities": "MATCH (n:Entity) RETURN count(n)",
        "Count by type": "MATCH (n:Entity) RETURN n.entity_type, count(*)",
        "Find table with columns": """
            MATCH (t:Entity {entity_type: 'table'})-[:HAS_COLUMN]->(c)
            RETURN t.name, count(c) as cols
            LIMIT 1
        """,
        "Lineage 3 hops": """
            MATCH (n:Entity {source_system: 'dbt'})
            MATCH path = (n)-[*1..3]->(m)
            RETURN path
            LIMIT 10
        """,
    }

    for query_name, query in queries.items():
        start = time.time()
        result = neo4j_adapter.execute_query(query, {})
        duration = time.time() - start

        # All queries should be <1s
        assert duration < 1.0, \
            f"Query '{query_name}' took {duration:.3f}s, expected <1s"

        print(f"  ✅ {query_name}: {duration*1000:.0f}ms")
```

---

## 5. Manual Validation Queries

### 5.1 Neo4j Browser Query Suite

Create file: `tests/e2e/validation_queries.cypher`

```cypher
// ============================================================================
// OVERVIEW QUERIES
// ============================================================================

// 1. Entity distribution by source system
MATCH (n:Entity)
RETURN n.source_system as Source,
       n.entity_type as Type,
       count(*) as Count
ORDER BY Source, Type;

// 2. Overall statistics
MATCH (n:Entity)
WITH count(n) as total_entities
MATCH ()-[r]->()
WITH total_entities, count(r) as total_relationships
MATCH (n:Entity)
WITH total_entities, total_relationships,
     n.source_system as source, count(*) as count
RETURN total_entities,
       total_relationships,
       collect({source: source, count: count}) as by_source;

// ============================================================================
// BIGQUERY VALIDATION
// ============================================================================

// 3. BigQuery datasets and tables
MATCH (d:Entity {source_system: 'bigquery', entity_type: 'dataset'})
OPTIONAL MATCH (d)-[:CONTAINS]->(t:Entity)
RETURN d.name as Dataset,
       count(t) as Tables,
       collect(t.name)[0..5] as SampleTables;

// 4. BigQuery tables with column counts
MATCH (t:Entity {source_system: 'bigquery'})
WHERE t.entity_type IN ['table', 'view']
OPTIONAL MATCH (t)-[:HAS_COLUMN]->(c)
RETURN t.name as Table,
       t.entity_type as Type,
       count(c) as Columns
ORDER BY t.name;

// 5. BigQuery view dependencies
MATCH (v:Entity {source_system: 'bigquery', entity_type: 'view'})
-[:DERIVED_FROM]->(t:Entity)
RETURN v.name as View,
       collect(t.name) as DependsOn;

// 6. PII columns in BigQuery
MATCH (c:Entity {source_system: 'bigquery', entity_type: 'column'})
WHERE c.has_pii = true
MATCH (t)-[:HAS_COLUMN]->(c)
RETURN t.name as Table,
       collect(c.name) as PIIColumns;

// ============================================================================
// DBT VALIDATION
// ============================================================================

// 7. dbt models and their dependencies
MATCH (m:Entity {source_system: 'dbt', entity_type: 'model'})
OPTIONAL MATCH (m)-[:DEPENDS_ON]->(dep)
RETURN m.name as Model,
       count(dep) as Dependencies,
       collect(dep.name)[0..5] as DependsOn
ORDER BY m.name;

// 8. dbt model lineage (3 levels)
MATCH (m:Entity {source_system: 'dbt', entity_type: 'model'})
WHERE m.name CONTAINS 'customer'
MATCH path = (m)-[:DEPENDS_ON*1..3]->(dep)
RETURN path
LIMIT 20;

// 9. dbt tests by model
MATCH (m:Entity {source_system: 'dbt', entity_type: 'model'})
-[:HAS_TEST]->(t:Entity {entity_type: 'test'})
RETURN m.name as Model,
       count(t) as Tests,
       collect(t.name)[0..3] as SampleTests
ORDER BY Tests DESC;

// 10. dbt sources
MATCH (s:Entity {source_system: 'dbt', entity_type: 'source'})
RETURN s.name as Source,
       s.source_name as SourceName,
       s.table_name as TableName;

// ============================================================================
// CROSS-EXTRACTOR VALIDATION
// ============================================================================

// 11. SAME_AS relationships (dbt → BigQuery)
MATCH (dbt:Entity {source_system: 'dbt'})-[:SAME_AS]->(bq:Entity {source_system: 'bigquery'})
RETURN dbt.name as dbtEntity,
       dbt.entity_type as dbtType,
       bq.name as BigQueryEntity,
       bq.entity_type as BigQueryType;

// 12. End-to-end lineage (BigQuery → dbt)
MATCH path = (bq:Entity {source_system: 'bigquery', entity_type: 'table'})
             -[:SAME_AS|SOURCES_FROM*1..2]-
             (dbt_model:Entity {source_system: 'dbt', entity_type: 'model'})
RETURN bq.name as SourceTable,
       dbt_model.name as TargetModel,
       length(path) as Hops
LIMIT 10;

// 13. Full lineage graph (all paths from a table)
MATCH (root:Entity {source_system: 'bigquery'})
WHERE root.name CONTAINS 'customer'
MATCH path = (root)-[*1..5]->(descendant)
RETURN path
LIMIT 50;

// ============================================================================
// DATA QUALITY CHECKS
// ============================================================================

// 14. Entities without required properties
MATCH (n:Entity)
WHERE n.canonical_id IS NULL
   OR n.entity_type IS NULL
   OR n.source_system IS NULL
RETURN count(n) as InvalidEntities,
       collect(n)[0..5] as Samples;

// 15. Duplicate canonical IDs
MATCH (n:Entity)
WITH n.canonical_id as id, count(*) as count
WHERE count > 1
RETURN id, count
ORDER BY count DESC;

// 16. Relationships with missing nodes
MATCH ()-[r]->()
WHERE NOT exists((startNode(r))) OR NOT exists((endNode(r)))
RETURN count(r) as OrphanedRelationships;

// 17. Relationship type distribution
MATCH ()-[r]->()
RETURN type(r) as RelationshipType,
       count(*) as Count
ORDER BY Count DESC;

// ============================================================================
// PERFORMANCE CHECKS
// ============================================================================

// 18. Largest tables by column count
MATCH (t:Entity)-[:HAS_COLUMN]->(c)
RETURN t.source_system as Source,
       t.name as Table,
       count(c) as Columns
ORDER BY Columns DESC
LIMIT 10;

// 19. Most connected entities (highest degree)
MATCH (n:Entity)
WITH n, size((n)-[]-()) as degree
WHERE degree > 0
RETURN n.source_system as Source,
       n.entity_type as Type,
       n.name as Name,
       degree
ORDER BY degree DESC
LIMIT 10;

// 20. Lineage depth analysis
MATCH (root:Entity {entity_type: 'table'})
WITH root
MATCH path = (root)-[*1..]->(descendant)
WITH root, descendant, length(path) as depth
RETURN root.name as RootTable,
       max(depth) as MaxDepth,
       count(DISTINCT descendant) as DescendantCount
ORDER BY MaxDepth DESC
LIMIT 10;
```

### 5.2 Data Quality Checklist

Create file: `tests/e2e/DATA_QUALITY_CHECKLIST.md`

```markdown
# Data Quality Validation Checklist

## Prerequisites
- [ ] Neo4j is running and accessible
- [ ] Full extraction completed successfully
- [ ] No extraction errors in logs

## BigQuery Entities

### Datasets
- [ ] All expected datasets present (test_analytics, test_raw)
- [ ] Dataset properties complete (location, labels, description)

### Tables
- [ ] All expected tables present (customers, orders, products, events, logs)
- [ ] Table properties complete (row_count, size_bytes, schema)
- [ ] Partitioning information extracted (for events table)
- [ ] Clustering information extracted (for events table)

### Views
- [ ] All views present (customer_orders)
- [ ] View definitions stored
- [ ] DERIVED_FROM relationships correct

### Columns
- [ ] All columns extracted for each table
- [ ] Column data types correct
- [ ] Column descriptions present (if available in BigQuery)
- [ ] PII detection working (email columns marked)

## dbt Entities

### Models
- [ ] All dbt models extracted (5-10 expected)
- [ ] Model types correct (table, view, incremental)
- [ ] Model configurations extracted
- [ ] Model descriptions present

### Dependencies
- [ ] DEPENDS_ON relationships between models
- [ ] SOURCES_FROM relationships to sources
- [ ] Dependency graph matches dbt manifest

### Tests
- [ ] dbt tests extracted (10-15 expected)
- [ ] HAS_TEST relationships to models
- [ ] Test configurations present

### Sources
- [ ] dbt sources extracted (3 expected)
- [ ] Source metadata complete

## Cross-Extractor Integration

### SAME_AS Relationships
- [ ] dbt sources linked to BigQuery tables (3-5 expected)
- [ ] Entity IDs match correctly
- [ ] No duplicate SAME_AS relationships

### End-to-End Lineage
- [ ] Can trace from BigQuery → dbt source → dbt model
- [ ] Multiple paths possible for complex models
- [ ] No broken lineage chains

## Data Quality

### Entity Integrity
- [ ] All entities have canonical_id
- [ ] All entities have entity_type
- [ ] All entities have source_system
- [ ] All entities have extracted_at timestamp
- [ ] No duplicate canonical IDs

### Relationship Integrity
- [ ] All relationships have valid source and target
- [ ] No orphaned relationships
- [ ] Relationship types are valid
- [ ] Relationship properties present where expected

### Counts
- [ ] Total entities >= 75
- [ ] Total relationships >= 150
- [ ] Entity distribution reasonable:
  - BigQuery tables: 5-7
  - BigQuery columns: 30-50
  - dbt models: 5-10
  - dbt tests: 10-15

## Performance

### Extraction Time
- [ ] BigQuery extraction <60 seconds
- [ ] dbt extraction <60 seconds
- [ ] Total extraction <120 seconds

### Query Performance
- [ ] Simple queries <100ms
- [ ] Complex queries <1s
- [ ] Lineage queries (3 hops) <2s

## Logging

### Log Quality
- [ ] Logs comprehensible and structured
- [ ] Extraction progress visible
- [ ] Error messages helpful
- [ ] No unexpected warnings

## Visualization

### Neo4j Browser
- [ ] Graph visualizes correctly
- [ ] Can explore relationships interactively
- [ ] Labels and properties display correctly
- [ ] No visual artifacts or rendering issues

---

## Sign-Off

- [ ] All critical checks passed
- [ ] Any failures documented with explanations
- [ ] Performance acceptable for test scale
- [ ] Ready for production evaluation

**Validated By**: _________________
**Date**: _________________
**Notes**:
```

---

## 6. Test Execution and Automation

### 6.1 Test Configuration

Create file: `config/test_config.yaml`

```yaml
# Test Environment Configuration
# Used for E2E testing only

storage:
  type: neo4j
  uri: bolt://localhost:7687
  user: neo4j
  password: test_password
  database: test_kg
  pool_size: 10

# Run sequentially for testing
parallel_execution: false
stop_on_error: true
batch_size: 100
log_level: DEBUG

plugins:
  # =========================================================================
  # BigQuery Extractor - Test Project
  # =========================================================================
  - name: BigQueryExtractor
    enabled: true
    plugin_class: BigQueryExtractor
    config:
      project_id: context-engine-test
      auth_method: SERVICE_ACCOUNT
      service_account_key: ${TEST_SERVICE_ACCOUNT_KEY}

      # Test datasets only
      datasets:
        - test_analytics
        - test_raw

      extract_columns: true
      detect_pii: true
      extract_partitioning: true
      extract_clustering: true

      batch_size: 50
      max_datasets: 0

  # =========================================================================
  # dbt Extractor - jaffle_shop
  # =========================================================================
  - name: DbtExtractor
    enabled: true
    plugin_class: DbtExtractor
    config:
      project_dir: ${TEST_DBT_PROJECT_DIR}
      manifest_path: ${TEST_DBT_PROJECT_DIR}/target/manifest.json
      catalog_path: ${TEST_DBT_PROJECT_DIR}/target/catalog.json

      extract_column_lineage: true
      extract_tests: true
      extract_exposures: true
      extract_macros: false

      batch_size: 50
```

Create file: `.env.test`

```bash
# Test Environment Variables

# Neo4j
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=test_password
NEO4J_DATABASE=test_kg

# Google Cloud
GCP_PROJECT_ID=context-engine-test
TEST_SERVICE_ACCOUNT_KEY=/path/to/test-sa-key.json

# dbt
TEST_DBT_PROJECT_DIR=/path/to/test-dbt-project

# Logging
LOG_LEVEL=DEBUG
LOG_FORMAT=json
```

### 6.2 Pytest Configuration

Update `pyproject.toml`:

```toml
[tool.pytest.ini_options]
markers = [
    "unit: Unit tests (fast, no external dependencies)",
    "integration: Integration tests (require database)",
    "e2e: End-to-end tests (require full environment)",
    "slow: Slow tests (>10 seconds)",
    "performance: Performance benchmark tests",
]

# E2E tests have longer timeout
asyncio_mode = "auto"
timeout = 300  # 5 minutes for E2E tests
```

### 6.3 Test Runner Script

Create file: `scripts/run_e2e_tests.sh`

```bash
#!/bin/bash
set -e

echo "🧪 Running End-to-End Tests"
echo "================================"

# Load test environment
export $(cat .env.test | xargs)

# Check prerequisites
echo "📋 Checking prerequisites..."

# 1. Neo4j running
if ! curl -s http://localhost:7474 > /dev/null; then
    echo "❌ Neo4j not running. Start with: docker-compose up -d neo4j"
    exit 1
fi
echo "✅ Neo4j is running"

# 2. GCP credentials
if [ ! -f "$TEST_SERVICE_ACCOUNT_KEY" ]; then
    echo "❌ Service account key not found: $TEST_SERVICE_ACCOUNT_KEY"
    exit 1
fi
echo "✅ Service account key found"

# 3. dbt project
if [ ! -d "$TEST_DBT_PROJECT_DIR" ]; then
    echo "❌ dbt project not found: $TEST_DBT_PROJECT_DIR"
    exit 1
fi
echo "✅ dbt project found"

# 4. dbt manifest exists
if [ ! -f "$TEST_DBT_PROJECT_DIR/target/manifest.json" ]; then
    echo "⚠️  dbt manifest not found. Running dbt compile..."
    cd "$TEST_DBT_PROJECT_DIR"
    dbt compile
    cd -
fi
echo "✅ dbt manifest ready"

# Clear Neo4j database
echo "🗑️  Clearing test database..."
cypher-shell -u neo4j -p "$NEO4J_PASSWORD" -d "$NEO4J_DATABASE" \
    "MATCH (n) DETACH DELETE n" || true

# Run E2E tests
echo "🚀 Running E2E tests..."
pytest tests/e2e/ \
    -v \
    -m e2e \
    --cov=knowledge_extraction \
    --cov-report=html \
    --cov-report=term \
    --junit-xml=test-results/e2e-results.xml \
    --html=test-results/e2e-report.html

echo "✅ E2E tests complete!"
echo "📊 Coverage report: htmlcov/index.html"
echo "📄 Test report: test-results/e2e-report.html"
```

---

## 7. Success Criteria

### 7.1 Must-Pass Criteria (P0)

**Extraction**:
- [ ] Full extraction completes without critical errors
- [ ] Both BigQuery and dbt extractors run successfully
- [ ] Extraction completes in <2 minutes for test data

**Entity Counts**:
- [ ] ≥75 total entities created
- [ ] ≥5 BigQuery tables/views
- [ ] ≥5 dbt models
- [ ] ≥30 columns

**Relationship Counts**:
- [ ] ≥150 total relationships
- [ ] ≥30 HAS_COLUMN relationships
- [ ] ≥10 DEPENDS_ON relationships (dbt)
- [ ] ≥3 SAME_AS relationships (cross-extractor)

**Data Quality**:
- [ ] Zero duplicate canonical IDs
- [ ] Zero orphaned relationships
- [ ] All entities have required properties
- [ ] PII detection working (email columns marked)

### 7.2 Should-Pass Criteria (P1)

**Lineage**:
- [ ] View dependencies extracted (DERIVED_FROM)
- [ ] dbt model dependencies complete
- [ ] End-to-end lineage traceable (BigQuery → dbt)

**Performance**:
- [ ] Simple queries <100ms
- [ ] Complex queries <1s
- [ ] Lineage queries <2s

**Documentation**:
- [ ] All validation queries pass
- [ ] Data quality checklist complete
- [ ] Test results documented

### 7.3 Nice-to-Have Criteria (P2)

**Advanced Features**:
- [ ] Column-level lineage present
- [ ] dbt tests fully linked
- [ ] Partitioning/clustering info extracted

**Visualization**:
- [ ] Graph visualizes cleanly in Neo4j Browser
- [ ] All relationship types display correctly

**Automation**:
- [ ] E2E tests run in CI/CD
- [ ] Automated test reporting

---

## 8. Deliverables

### 8.1 Test Code

**Required Files**:
```
tests/e2e/
├── __init__.py
├── conftest.py                        # Shared fixtures
├── test_full_extraction.py            # Full workflow tests
├── test_bigquery_quality.py           # BigQuery validation
├── test_dbt_quality.py                # dbt validation
├── test_cross_extractor.py            # Integration tests
├── test_performance.py                # Performance benchmarks
├── validation_queries.cypher          # Manual validation queries
└── DATA_QUALITY_CHECKLIST.md          # Validation checklist
```

### 8.2 Configuration Files

```
config/test_config.yaml                # Test environment config
.env.test                              # Test environment variables
scripts/run_e2e_tests.sh               # Test runner script
```

### 8.3 Test Data

```
test_data/
├── bigquery/
│   ├── setup_test_project.sql        # BigQuery DDL + data
│   └── sample_data.csv               # Sample CSV files
└── dbt/
    └── test-dbt-project/             # dbt project (or clone jaffle_shop)
```

### 8.4 Documentation

```
docs/e2e/
├── E2E_TESTING_GUIDE.md              # How to run E2E tests
├── TEST_ENVIRONMENT_SETUP.md         # Environment setup guide
├── TEST_RESULTS.md                   # Test execution results
└── TROUBLESHOOTING.md                # Common issues and solutions
```

---

## 9. Timeline and Effort

### 9.1 Phase Breakdown

| Phase | Activity | Hours | Dependencies |
|-------|----------|-------|--------------|
| 1 | Test environment setup | 12 | GCP access, dbt installed |
| 2 | Test data creation | 4 | BigQuery project created |
| 3 | Test code implementation | 16 | Test environment ready |
| 4 | Manual validation | 4 | Extraction completed |
| 5 | Documentation | 4 | Tests passing |
| **Total** | | **40** | |

### 9.2 Detailed Timeline

**Week 1: Setup (Days 1-2)**
- Day 1: GCP project setup, BigQuery test data
- Day 2: dbt project setup (jaffle_shop), Neo4j Docker

**Week 2: Testing (Days 3-4)**
- Day 3: Full extraction test, BigQuery validation
- Day 4: dbt validation, cross-extractor tests

**Week 3: Validation (Day 5)**
- Day 5: Performance tests, manual validation, documentation

---

## 10. Risk Mitigation

### 10.1 Potential Issues

**Issue: GCP project costs**
- **Mitigation**: Use minimal test data, delete after testing
- **Impact**: Low (< $1/month)

**Issue: dbt project setup complexity**
- **Mitigation**: Use jaffle_shop (pre-built)
- **Backup**: Create minimal custom project

**Issue: Extraction failures on real data**
- **Mitigation**: Comprehensive error handling in extractors
- **Fallback**: Use sample/mock data

**Issue: Performance not meeting targets**
- **Mitigation**: Profile and optimize slow queries
- **Acceptable**: Adjust targets if reasonable

---

## 11. Next Steps After E2E Testing

Once E2E testing passes:

1. **Production Readiness**:
   - Security audit
   - Performance tuning
   - Monitoring setup
   - Deployment plan

2. **Additional Features**:
   - More extractors (Git, LookML)
   - Entity resolution
   - Layer 3 intelligence

3. **Scale Testing**:
   - Test with larger datasets (1000+ tables)
   - Multi-region testing
   - Concurrent extraction

---

**Document Version**: 1.0
**Last Updated**: 2025-01-21
**Total Estimated Effort**: 40 hours
**Status**: Ready for Implementation
