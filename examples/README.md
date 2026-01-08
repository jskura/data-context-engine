# Examples

This directory contains example scripts demonstrating how to use the Data Context Engine.

## Quick Start

1. **Set up your environment:**

```bash
# Required environment variables
export NEO4J_PASSWORD=your-neo4j-password
export GCP_PROJECT_ID=your-gcp-project-id

# Optional
export NEO4J_URI=bolt://localhost:7687
export DBT_PROJECT_DIR=/path/to/dbt/project
export GOOGLE_APPLICATION_CREDENTIALS=/path/to/service-account.json
```

2. **Start Neo4j:**

```bash
docker-compose up -d
```

3. **Run an example:**

```bash
python examples/bigquery_extractor_example.py
```

## Available Examples

### 1. BigQuery Extractor (`bigquery_extractor_example.py`)

Extract metadata from Google BigQuery datasets, tables, views, and columns.

**Features demonstrated:**
- Basic extraction configuration
- PII detection in column names
- Filtering specific datasets
- Incremental extraction
- Storing results in Neo4j

**Run:**
```bash
export GCP_PROJECT_ID=my-project
python examples/bigquery_extractor_example.py
```

### 2. dbt Extractor (`dbt_extractor_example.py`)

Extract metadata from dbt projects including models, sources, tests, and lineage.

**Features demonstrated:**
- Parsing manifest.json and catalog.json
- Extracting model dependencies (DAG)
- Analyzing test results
- Column-level lineage

**Prerequisites:**
```bash
cd /path/to/dbt/project
dbt compile  # or dbt docs generate
```

**Run:**
```bash
export DBT_PROJECT_DIR=/path/to/dbt/project
python examples/dbt_extractor_example.py
```

### 3. Dataform Extractor (`dataform_extractor_example.py`)

Extract metadata from Google Cloud Dataform repositories.

**Features demonstrated:**
- API-based extraction
- Tables, assertions, operations
- Workflow execution metadata
- Incremental tables

**Run:**
```bash
export GCP_PROJECT_ID=my-project
python examples/dataform_extractor_example.py
```

### 4. Full Pipeline (`full_pipeline_example.py`)

Complete end-to-end pipeline demonstration.

**Features demonstrated:**
- Plugin Manager configuration
- Running multiple extractors
- Entity resolution
- Relationship discovery
- Querying the knowledge graph

**Run:**
```bash
python examples/full_pipeline_example.py
```

### 5. API Client (`api_client_example.py`)

Using the Graph Exploration REST API.

**Features demonstrated:**
- Health checks
- Listing and filtering entities
- Full-text search
- Lineage queries
- Statistics

**Prerequisites:**
```bash
# Start the API server first
knowledge-graph-api
```

**Run:**
```bash
python examples/api_client_example.py
```

### 6. Entity Resolution (`entity_resolution_example.py`)

Link entities from different sources that represent the same asset.

**Features demonstrated:**
- Blocking strategies (ProjectDataset, NamePrefix, SourceSystem)
- Matching algorithms (ExactId, NameSimilarity, ColumnOverlap)
- Composite matching
- Predefined resolution rules

**Run:**
```bash
python examples/entity_resolution_example.py
```

### 7. Relationship Discovery (`relationship_discovery_example.py`)

Discover implicit relationships between entities.

**Features demonstrated:**
- Structural similarity (column overlap)
- Pattern matching (naming conventions)
- Co-occurrence (query patterns)
- Combined strategies

**Run:**
```bash
python examples/relationship_discovery_example.py
```

## Common Patterns

### Error Handling

All examples include error handling patterns:

```python
try:
    extractor.validate_config()
except ConfigurationException as e:
    print(f"Configuration error: {e}")
    return
```

### Using Context Managers

For proper resource cleanup:

```python
with Neo4jAdapter(config) as storage:
    storage.connect()
    # ... use storage
# Automatically closed
```

### Async/Await

Entity resolution and relationship discovery use async:

```python
import asyncio

async def main():
    result = await engine.resolve()

asyncio.run(main())
```

### Batch Processing

For large datasets:

```python
for result in extractor.extract():
    storage.save_extraction_result(result)
    print(f"Processed batch: {result.entity_count} entities")
```

## Environment Variables Reference

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `NEO4J_PASSWORD` | Yes | - | Neo4j password |
| `NEO4J_URI` | No | `bolt://localhost:7687` | Neo4j URI |
| `NEO4J_USER` | No | `neo4j` | Neo4j username |
| `NEO4J_DATABASE` | No | `neo4j` | Neo4j database |
| `GCP_PROJECT_ID` | Yes* | - | GCP project ID |
| `DBT_PROJECT_DIR` | No | - | Path to dbt project |
| `GOOGLE_APPLICATION_CREDENTIALS` | No | ADC | Service account key |

*Required for GCP extractors

## Troubleshooting

### "Module not found" errors

Make sure you've installed the package:
```bash
pip install -e ".[dev]"
```

### "Cannot connect to Neo4j"

Check Neo4j is running:
```bash
docker-compose ps
docker-compose logs neo4j
```

### "BigQuery authentication failed"

Set up Application Default Credentials:
```bash
gcloud auth application-default login
```

### "dbt manifest not found"

Compile the dbt project first:
```bash
cd /path/to/dbt/project
dbt compile
```

## Next Steps

After running the examples:

1. **Explore in Neo4j Browser**: http://localhost:7474
2. **Use the REST API**: http://localhost:8000/api/docs
3. **Read the User Guide**: [docs/USER_GUIDE.md](../docs/USER_GUIDE.md)
4. **Create custom plugins**: [docs/plugin_development_guide.md](../docs/plugin_development_guide.md)
