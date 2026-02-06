# Data Context Engine - User Guide

A comprehensive guide to using the Data Context Engine for knowledge extraction, graph building, and exploration.

## Table of Contents

1. [Overview](#overview)
2. [Installation](#installation)
3. [Quick Start](#quick-start)
4. [Core Concepts](#core-concepts)
5. [Using Extractors](#using-extractors)
6. [Working with the Graph](#working-with-the-graph)
7. [REST API](#rest-api)
8. [Entity Resolution](#entity-resolution)
9. [Relationship Discovery](#relationship-discovery)
10. [CLI Reference](#cli-reference)
11. [Configuration](#configuration)
12. [Examples](#examples)

---

## Overview

The Data Context Engine is a modular, plugin-based platform for:

- **Knowledge Extraction**: Extract metadata from multiple data sources (BigQuery, dbt, Dataform, Dataplex)
- **Graph Building**: Build a comprehensive knowledge graph in Neo4j
- **Graph Exploration**: Query and explore the graph via REST API, Python SDK, or CLI

### Architecture

```
┌─────────────────────────────────────────────────────────┐
│                  Knowledge Sources                       │
│   BigQuery    dbt    Dataform    Dataplex    ...       │
└─────────────┬───────────────────────────────────────────┘
              │
              ▼
┌─────────────────────────────────────────────────────────┐
│                    Plugin Layer                          │
│   BigQueryExtractor  DbtExtractor  DataformExtractor    │
└─────────────┬───────────────────────────────────────────┘
              │
              ▼
┌─────────────────────────────────────────────────────────┐
│                  Plugin Manager                          │
│         Discovery  •  Loading  •  Orchestration         │
└─────────────┬───────────────────────────────────────────┘
              │
              ▼
┌─────────────────────────────────────────────────────────┐
│                 Neo4j Graph Database                     │
│           Nodes  •  Relationships  •  Queries           │
└─────────────────────────────────────────────────────────┘
              │
              ▼
┌─────────────────────────────────────────────────────────┐
│                 Exploration Layer                        │
│       REST API  •  Entity Resolution  •  Discovery      │
└─────────────────────────────────────────────────────────┘
```

---

## Installation

### Prerequisites

- Python 3.9+
- Neo4j 5.0+ (local or cloud)
- Google Cloud SDK (for GCP extractors)

### Install from Source

```bash
# Clone the repository
git clone https://github.com/your-org/data-context-engine.git
cd data-context-engine

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install in development mode with all dependencies
pip install -e ".[dev]"
```

### Start Neo4j

**Option A: Neo4j Desktop (Recommended for local development)**

1. Download and install Neo4j Desktop from https://neo4j.com/download/
2. Create a new database project
3. Set your password and remember it for `.env` configuration
4. Click "Start" to run the database
5. Access Neo4j Browser by clicking "Open Browser" (or go to http://localhost:7474)

**Option B: Docker Compose**

```bash
# Start Neo4j using Docker Compose
docker-compose up -d neo4j

# Verify Neo4j is running
docker-compose ps

# Access Neo4j Browser
open http://localhost:7474
```

**Note**: This project uses Neo4j Desktop as the primary method for local development.

### Configure Environment

Create a `.env` file in the project root:

```bash
# Neo4j Configuration
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=your-secure-password
NEO4J_DATABASE=neo4j

# Google Cloud Configuration
GCP_PROJECT_ID=your-gcp-project-id
GOOGLE_APPLICATION_CREDENTIALS=/path/to/service-account.json

# dbt Configuration (optional)
DBT_PROJECT_DIR=/path/to/dbt/project

# Logging
LOG_LEVEL=INFO
```

---

## Quick Start

### 1. Run a Single Extractor

```python
from knowledge_extraction.plugins.bigquery_extractor import (
    BigQueryExtractor,
    BigQueryExtractorConfig,
)
from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
from knowledge_extraction.core.storage_adapter import StorageConfig

# Configure the extractor
extractor_config = BigQueryExtractorConfig(
    project_id="my-gcp-project",
    auth_method="APPLICATION_DEFAULT_CREDENTIALS",
    datasets=["analytics", "raw_data"],  # Optional: filter datasets
    extract_columns=True,
    detect_pii=True,
)

# Create the extractor
extractor = BigQueryExtractor(extractor_config)

# Validate configuration
extractor.validate_config()

# Configure Neo4j storage
storage_config = StorageConfig(
    uri="bolt://localhost:7687",
    username="neo4j",
    password="your-password",
)

# Extract and store
with Neo4jAdapter(storage_config) as storage:
    storage.connect()

    for result in extractor.extract():
        storage.save_extraction_result(result)
        print(f"Stored {result.entity_count} entities, {result.relationship_count} relationships")
```

### 2. Use the Plugin Manager

```python
from knowledge_extraction.manager.plugin_manager import PluginManager

# Load configuration from YAML
manager = PluginManager.from_yaml("config/plugins.yaml")

# Initialize (connects to storage, validates plugins)
manager.initialize()

# Run all enabled plugins
result = manager.run_all()

# Print results
print(f"Total entities extracted: {result.entity_count}")
print(f"Total relationships: {result.relationship_count}")

# Get statistics
stats = manager.get_statistics()
print(f"Storage stats: {stats}")

# Clean up
manager.close()
```

### 3. Query the Graph via API

```bash
# Start the API server
knowledge-graph-api

# List entities
curl http://localhost:8000/api/v1/entities/?limit=10

# Get lineage
curl http://localhost:8000/api/v1/lineage/bigquery:project.dataset.table/upstream

# Search
curl -X POST http://localhost:8000/api/v1/search/ \
  -H "Content-Type: application/json" \
  -d '{"query": "customer"}'
```

---

## Core Concepts

### Entity Types

The platform supports 31+ entity types organized by layer:

| Layer | Entity Types |
|-------|-------------|
| Physical | `DATASET`, `TABLE`, `VIEW`, `COLUMN`, `GCS_BUCKET`, `GCS_FILE` |
| dbt | `DBT_MODEL`, `DBT_SOURCE`, `DBT_SEED`, `DBT_SNAPSHOT`, `DBT_TEST`, `DBT_MACRO`, `DBT_EXPOSURE` |
| Dataform | `DATAFORM_REPOSITORY`, `DATAFORM_WORKFLOW`, `DATAFORM_TABLE`, `DATAFORM_ASSERTION` |
| Catalog | `CATALOG_ENTRY`, `ASPECT`, `TAG`, `TAG_TEMPLATE`, `ENTRY_GROUP` |
| Business | `GLOSSARY`, `GLOSSARY_CATEGORY`, `GLOSSARY_TERM` |
| System | `PROCESS`, `RUN`, `LINEAGE_EVENT`, `JOB`, `QUERY`, `PIPELINE` |

### Relationship Types

30+ relationship types organized by purpose:

| Category | Relationship Types |
|----------|-------------------|
| Structural | `CONTAINS`, `PART_OF`, `HAS_COLUMN` |
| Lineage | `DERIVES_FROM`, `DEPENDS_ON`, `SOURCES_FROM`, `TRANSFORMS_TO` |
| Execution | `READS_FROM`, `WRITES_TO`, `EXECUTES`, `PRODUCED_BY` |
| Semantic | `APPLIES_TO`, `RELATED_TO`, `SYNONYM_OF`, `DEFINES` |
| Metadata | `HAS_TAG`, `HAS_ASPECT`, `INSTANCE_OF`, `SAME_AS` |
| Quality | `HAS_TEST`, `TESTS`, `HAS_ASSERTION` |

### Canonical Identifiers

Every entity has a unique canonical ID following a consistent format:

```
<source_system>:<project>.<dataset>.<table>
<source_system>:<project>.<dataset>.<table>.<column>
```

Examples:
- `bigquery:my-project.analytics.customers`
- `bigquery:my-project.analytics.customers.email`
- `dbt:analytics.stg_customers`
- `dataplex:my-project/us-central1/customer-glossary/customer-term`

---

## Using Extractors

### BigQuery Extractor

Extract metadata from Google BigQuery including datasets, tables, views, and columns.

```python
from knowledge_extraction.plugins.bigquery_extractor import (
    BigQueryExtractor,
    BigQueryExtractorConfig,
)

# Full configuration options
config = BigQueryExtractorConfig(
    # Required
    project_id="my-gcp-project",

    # Authentication
    auth_method="APPLICATION_DEFAULT_CREDENTIALS",  # or "SERVICE_ACCOUNT"
    # service_account_key="/path/to/key.json",  # if using SERVICE_ACCOUNT

    # Filtering
    datasets=["analytics", "raw_data"],  # Empty = all datasets
    exclude_datasets=["temp", "backup"],

    # Extraction options
    extract_columns=True,
    extract_partitioning=True,
    extract_clustering=True,
    extract_view_queries=True,

    # PII Detection
    detect_pii=True,
    pii_patterns={
        "email": r"(email|e-mail|mail)",
        "phone": r"(phone|mobile|cell)",
        "ssn": r"(ssn|social_security)",
    },

    # Performance
    batch_size=100,
    max_workers=4,

    # Incremental extraction
    incremental=False,
    # last_extraction_timestamp=datetime.now() - timedelta(days=1),
)

extractor = BigQueryExtractor(config)

# Check what entities were extracted
for result in extractor.extract():
    for entity in result.entities:
        print(f"{entity.type}: {entity.id}")
        if entity.type == "COLUMN":
            if entity.properties.get("pii_detected"):
                print(f"  -> PII: {entity.properties['pii_type']}")
```

### dbt Extractor

Extract metadata from dbt projects including models, sources, tests, and lineage.

```python
from knowledge_extraction.plugins.dbt_extractor import (
    DbtExtractor,
    DbtExtractorConfig,
)

config = DbtExtractorConfig(
    # Required
    project_dir="/path/to/dbt/project",

    # Auto-detected paths (or override)
    manifest_path="/path/to/dbt/project/target/manifest.json",
    catalog_path="/path/to/dbt/project/target/catalog.json",
    run_results_path="/path/to/dbt/project/target/run_results.json",

    # Extraction options
    extract_column_lineage=True,
    extract_test_results=True,
    include_disabled=False,

    # Performance
    batch_size=50,
)

extractor = DbtExtractor(config)

# Extract and analyze
models = []
tests = []
sources = []

for result in extractor.extract():
    for entity in result.entities:
        if entity.type == "DBT_MODEL":
            models.append(entity)
        elif entity.type == "DBT_TEST":
            tests.append(entity)
        elif entity.type == "DBT_SOURCE":
            sources.append(entity)

print(f"Found {len(models)} models, {len(tests)} tests, {len(sources)} sources")

# Analyze model dependencies
for rel in result.relationships:
    if rel.type == "DEPENDS_ON":
        print(f"{rel.source_id} depends on {rel.target_id}")
```

### Dataform Extractor

Extract metadata from Google Cloud Dataform repositories.

```python
from knowledge_extraction.plugins.dataform_extractor import (
    DataformExtractor,
    DataformExtractorConfig,
)

config = DataformExtractorConfig(
    project_id="my-gcp-project",
    location="us-central1",
    repository_id="analytics-dataform",  # Optional: filter specific repo

    extract_assertions=True,
    extract_operations=True,
    extract_declarations=True,
    extract_workflows=True,

    batch_size=50,
)

extractor = DataformExtractor(config)

for result in extractor.extract():
    for entity in result.entities:
        if entity.type == "DATAFORM_TABLE":
            print(f"Table: {entity.properties['name']}")
            if entity.properties.get("is_incremental"):
                print(f"  Incremental with key: {entity.properties['unique_key_parts']}")
```

### Dataplex Extractors

Extract from Google Cloud Dataplex for catalog metadata, lineage, and glossary terms.

```python
# Catalog Extractor - Enhanced metadata
from knowledge_extraction.plugins.dataplex_catalog_extractor import (
    DataplexCatalogExtractor,
    DataplexCatalogExtractorConfig,
)

catalog_config = DataplexCatalogExtractorConfig(
    project_id="my-gcp-project",
    location="us-central1",
    extract_aspects=True,
    extract_tags=True,
    extract_tag_templates=True,
    link_to_physical=True,  # Link catalog entries to BigQuery tables
)

# Lineage Extractor - Data flow tracking
from knowledge_extraction.plugins.dataplex_lineage_extractor import (
    DataplexLineageExtractor,
    DataplexLineageExtractorConfig,
)

lineage_config = DataplexLineageExtractorConfig(
    project_id="my-gcp-project",
    location="us-central1",
    discovery_mode="process_based",
    extract_processes=True,
    extract_runs=True,
    extract_events=True,
    max_run_age_days=30,
)

# Glossary Extractor - Business terms
from knowledge_extraction.plugins.dataplex_glossary_extractor import (
    DataplexGlossaryExtractor,
    DataplexGlossaryExtractorConfig,
)

glossary_config = DataplexGlossaryExtractorConfig(
    project_id="my-gcp-project",
    location="us-central1",
    extract_categories=True,
    extract_relationships=True,
    extract_term_mappings=True,
)
```

---

## Working with the Graph

### Neo4j Adapter

The Neo4j adapter provides high-performance graph operations.

```python
from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
from knowledge_extraction.core.storage_adapter import StorageConfig

# Configure connection
config = StorageConfig(
    uri="bolt://localhost:7687",
    username="neo4j",
    password="your-password",
    database="neo4j",
    pool_size=10,
    timeout=30,
)

# Use as context manager
with Neo4jAdapter(config) as adapter:
    adapter.connect()

    # Execute Cypher queries
    results = adapter.query(
        "MATCH (t:Table)-[:HAS_COLUMN]->(c:Column) "
        "WHERE t.name = $table_name "
        "RETURN c.name, c.data_type",
        {"table_name": "customers"}
    )

    for record in results:
        print(f"Column: {record['c.name']} ({record['c.data_type']})")
```

### Batch Operations

For high-volume data, use batch operations for better performance.

```python
from knowledge_extraction.core.models import ExtractedEntity, EntityType

# Batch create nodes
entities = [
    ExtractedEntity(
        id=f"bigquery:project.dataset.table_{i}",
        type=EntityType.TABLE,
        source_plugin="BigQueryExtractor",
        properties={"name": f"table_{i}"},
    )
    for i in range(1000)
]

with Neo4jAdapter(config) as adapter:
    adapter.connect()

    # Efficient batch insert
    adapter.batch_create_nodes(entities, batch_size=500)
```

### Transactions

Use transactions for atomic operations.

```python
with Neo4jAdapter(config) as adapter:
    adapter.connect()

    try:
        adapter.begin_transaction()

        # Multiple operations in one transaction
        adapter.create_node(entity1)
        adapter.create_node(entity2)
        adapter.create_relationship(relationship)

        adapter.commit_transaction()
    except Exception as e:
        adapter.rollback_transaction()
        raise
```

---

## REST API

The Graph Exploration API provides RESTful access to the knowledge graph.

### Starting the API

```bash
# Default (localhost:8000)
knowledge-graph-api

# Custom host and port
API_HOST=0.0.0.0 API_PORT=8080 knowledge-graph-api

# With debug logging
API_LOG_LEVEL=DEBUG knowledge-graph-api
```

### API Endpoints

#### Entities

```bash
# List entities with filtering
curl "http://localhost:8000/api/v1/entities/?entity_type=TABLE&limit=10"

# Get specific entity
curl "http://localhost:8000/api/v1/entities/bigquery:project.dataset.customers"

# Get entity with all relationships
curl "http://localhost:8000/api/v1/entities/bigquery:project.dataset.customers/relationships"
```

#### Lineage

```bash
# Upstream lineage (what does this depend on?)
curl "http://localhost:8000/api/v1/lineage/bigquery:project.dataset.customers/upstream?max_depth=3"

# Downstream lineage (what depends on this?)
curl "http://localhost:8000/api/v1/lineage/bigquery:project.dataset.customers/downstream?max_depth=3"
```

#### Search

```bash
# Full-text search
curl -X POST "http://localhost:8000/api/v1/search/" \
  -H "Content-Type: application/json" \
  -d '{"query": "customer", "entity_types": ["TABLE", "VIEW"], "fuzzy": true}'
```

#### Statistics

```bash
# Overall graph statistics
curl "http://localhost:8000/api/v1/statistics/"

# Entity counts by type
curl "http://localhost:8000/api/v1/statistics/entities"

# Relationship counts by type
curl "http://localhost:8000/api/v1/statistics/relationships"
```

#### Health

```bash
# Health check
curl "http://localhost:8000/api/v1/health/"

# Readiness probe
curl "http://localhost:8000/api/v1/health/ready"
```

### Python Client Example

```python
import httpx

class GraphClient:
    def __init__(self, base_url: str = "http://localhost:8000"):
        self.base_url = base_url
        self.client = httpx.Client(base_url=base_url)

    def list_entities(self, entity_type: str = None, limit: int = 100):
        params = {"limit": limit}
        if entity_type:
            params["entity_type"] = entity_type
        response = self.client.get("/api/v1/entities/", params=params)
        response.raise_for_status()
        return response.json()

    def get_upstream_lineage(self, entity_id: str, max_depth: int = 3):
        response = self.client.get(
            f"/api/v1/lineage/{entity_id}/upstream",
            params={"max_depth": max_depth}
        )
        response.raise_for_status()
        return response.json()

    def search(self, query: str, entity_types: list = None):
        payload = {"query": query}
        if entity_types:
            payload["entity_types"] = entity_types
        response = self.client.post("/api/v1/search/", json=payload)
        response.raise_for_status()
        return response.json()

# Usage
client = GraphClient()

# Find all customer-related tables
results = client.search("customer", entity_types=["TABLE", "VIEW"])
for entity in results["items"]:
    print(f"{entity['entity_type']}: {entity['name']}")

# Get lineage for a table
lineage = client.get_upstream_lineage("bigquery:project.dataset.customers")
for node in lineage["nodes"]:
    print(f"Depends on: {node['canonical_id']}")
```

---

## Entity Resolution

Entity Resolution identifies and links entities from different sources that represent the same real-world asset.

### Basic Usage

```python
import asyncio
from knowledge_extraction.resolution import (
    EntityResolutionEngine,
    ResolutionConfig,
    ProjectDatasetBlocking,
    ExactIdMatcher,
    NameSimilarityMatcher,
    ColumnOverlapMatcher,
)
from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
from knowledge_extraction.core.storage_adapter import StorageConfig

async def run_resolution():
    # Configure storage
    storage_config = StorageConfig(
        uri="bolt://localhost:7687",
        username="neo4j",
        password="your-password",
    )

    async with Neo4jAdapter(storage_config) as storage:
        await storage.connect()

        # Configure resolution
        config = ResolutionConfig(
            auto_merge_threshold=0.9,  # High confidence = auto-merge
            review_threshold=0.7,       # Medium confidence = queue for review
            entity_type_pairs=[
                ("TABLE", "DBT_MODEL"),
                ("VIEW", "DBT_MODEL"),
            ],
        )

        # Create engine
        engine = EntityResolutionEngine(storage=storage, config=config)

        # Add blocking strategies (reduce candidate pairs)
        engine.add_blocking_strategy(ProjectDatasetBlocking())

        # Add matchers
        engine.add_matcher(ExactIdMatcher())  # Exact ID match = 0.99 confidence
        engine.add_matcher(NameSimilarityMatcher(threshold=0.85))
        engine.add_matcher(ColumnOverlapMatcher(min_overlap=0.7))

        # Run resolution
        result = await engine.resolve(
            entity_types=["TABLE", "VIEW", "DBT_MODEL"],
            source_systems=["bigquery", "dbt"],
            dry_run=False,  # Set True to preview without creating relationships
        )

        print(f"Matches found: {result.matches_found}")
        print(f"Auto-merged: {result.auto_merged}")
        print(f"Queued for review: {result.queued_for_review}")
        print(f"Execution time: {result.execution_time_ms:.0f}ms")

# Run
asyncio.run(run_resolution())
```

### Available Blocking Strategies

| Strategy | Description |
|----------|-------------|
| `ProjectDatasetBlocking` | Groups by GCP project and BigQuery dataset |
| `NamePrefixBlocking` | Groups by normalized name prefix |
| `SourceSystemBlocking` | Groups by source system pairs |
| `CompositeBlocking` | Combines multiple strategies |

### Available Matchers

| Matcher | Description | Confidence |
|---------|-------------|------------|
| `ExactIdMatcher` | Exact canonical ID match | 0.99 |
| `NameSimilarityMatcher` | Jaro-Winkler string similarity | 0.0-1.0 |
| `ColumnOverlapMatcher` | Jaccard similarity on column sets | 0.0-1.0 |
| `PropertyMatcher` | Compares specific properties | Configurable |
| `CompositeMatcher` | Weighted combination of matchers | Weighted avg |

### Using Predefined Rules

```python
from knowledge_extraction.resolution.rules.factory import create_default_engine

# Create engine with all default rules
engine = create_default_engine(storage)

# Includes:
# - BigQuery <-> dbt model resolution
# - BigQuery <-> Dataplex catalog resolution
# - Glossary term <-> data asset resolution

result = await engine.resolve()
```

---

## Relationship Discovery

Relationship Discovery finds implicit relationships between entities based on patterns, structure, and usage.

### Basic Usage

```python
import asyncio
from knowledge_extraction.discovery import (
    RelationshipDiscoveryEngine,
    DiscoveryConfig,
)
from knowledge_extraction.discovery.collectors import SchemaCollector
from knowledge_extraction.discovery.strategies import (
    StructuralSimilarityStrategy,
    PatternMatchingStrategy,
)

async def run_discovery():
    async with Neo4jAdapter(storage_config) as storage:
        await storage.connect()

        # Configure discovery
        config = DiscoveryConfig(
            min_confidence=0.7,
            structural_similarity_threshold=0.7,
            pattern_matching_min_members=2,
            enabled_strategies=["structural_similarity", "pattern_matching"],
            dry_run=False,
        )

        # Create engine
        engine = RelationshipDiscoveryEngine(storage=storage, config=config)

        # Add data collectors
        engine.add_collector(SchemaCollector(storage))

        # Add discovery strategies
        engine.add_strategy(StructuralSimilarityStrategy(
            min_similarity=0.7,
            min_columns=3,
        ))
        engine.add_strategy(PatternMatchingStrategy(
            patterns=[
                r"^stg_.*",      # Staging tables
                r"^dim_.*",      # Dimension tables
                r"^fct_.*",      # Fact tables
                r".*_v\d+$",     # Versioned tables
            ]
        ))

        # Run discovery
        result = await engine.discover(
            entity_types=["TABLE", "VIEW", "DBT_MODEL"],
        )

        print(f"Relationships discovered: {result.relationships_discovered}")
        print(f"Relationships created: {result.relationships_created}")
        print(f"By type: {result.discoveries_by_type}")
        print(f"By strategy: {result.discoveries_by_strategy}")

asyncio.run(run_discovery())
```

### Discovery Strategies

| Strategy | Description | Relationship Type |
|----------|-------------|-------------------|
| `StructuralSimilarityStrategy` | Jaccard similarity on column sets | `STRUCTURALLY_SIMILAR` |
| `PatternMatchingStrategy` | Naming convention patterns | `FOLLOWS_PATTERN` |
| `CoOccurrenceStrategy` | Query log co-occurrence analysis | `CO_QUERIED` |

---

## CLI Reference

### Commands

```bash
# List all configured plugins
knowledge-extract list-plugins -c config/plugins.yaml

# Validate configuration
knowledge-extract validate-config -c config/plugins.yaml

# Run all enabled plugins
knowledge-extract run-plugins -c config/plugins.yaml

# Run a specific plugin
knowledge-extract run-plugin -c config/plugins.yaml BigQueryExtractor

# Get plugin information
knowledge-extract plugin-info -c config/plugins.yaml BigQueryExtractor

# Show version
knowledge-extract --version
```

### Example Output

```bash
$ knowledge-extract list-plugins -c config/plugins.yaml

┏━━━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
┃ Plugin                  ┃ Enabled  ┃ Description                    ┃
┡━━━━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┩
│ BigQueryExtractor       │ ✓        │ Extract BigQuery metadata      │
│ DbtExtractor            │ ✓        │ Extract dbt project metadata   │
│ DataformExtractor       │ ✗        │ Extract Dataform metadata      │
│ DataplexLineageExtractor│ ✗        │ Extract Dataplex lineage       │
└─────────────────────────┴──────────┴────────────────────────────────┘
```

---

## Configuration

### Main Configuration File

`config/plugins.yaml`:

```yaml
# Storage Configuration
storage:
  type: neo4j
  uri: ${NEO4J_URI:-bolt://localhost:7687}
  user: ${NEO4J_USER:-neo4j}
  password: ${NEO4J_PASSWORD}
  database: ${NEO4J_DATABASE:-neo4j}
  pool_size: 10

# Global Settings
parallel_execution: false
max_workers: 3
stop_on_error: false
batch_size: 500
log_level: INFO

# Plugin Configurations
plugins:
  - name: BigQueryExtractor
    enabled: true
    plugin_class: BigQueryExtractor
    config:
      project_id: ${GCP_PROJECT_ID}
      auth_method: APPLICATION_DEFAULT_CREDENTIALS
      datasets: []
      extract_columns: true
      detect_pii: true
      batch_size: 100

  - name: DbtExtractor
    enabled: true
    plugin_class: DbtExtractor
    config:
      project_dir: ${DBT_PROJECT_DIR}
      extract_column_lineage: true
      extract_tests: true
      batch_size: 50
```

### Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `NEO4J_URI` | No | `bolt://localhost:7687` | Neo4j connection URI |
| `NEO4J_USER` | No | `neo4j` | Neo4j username |
| `NEO4J_PASSWORD` | **Yes** | - | Neo4j password |
| `NEO4J_DATABASE` | No | `neo4j` | Neo4j database name |
| `GCP_PROJECT_ID` | **Yes** | - | Google Cloud project ID |
| `GOOGLE_APPLICATION_CREDENTIALS` | No | ADC | Path to service account key |
| `DBT_PROJECT_DIR` | No | - | Path to dbt project |
| `LOG_LEVEL` | No | `INFO` | Logging level |

### API Configuration

The REST API is configured via environment variables:

| Variable | Default | Description |
|----------|---------|-------------|
| `API_HOST` | `localhost` | API host |
| `API_PORT` | `8000` | API port |
| `API_RELOAD` | `false` | Enable hot reload |
| `API_LOG_LEVEL` | `INFO` | Logging level |
| `API_NEO4J_URI` | `bolt://localhost:7687` | Neo4j URI |
| `API_NEO4J_USER` | `neo4j` | Neo4j user |
| `API_NEO4J_PASSWORD` | - | Neo4j password |
| `API_CORS_ORIGINS` | `*` | CORS allowed origins |

---

## Examples

See the `examples/` directory for complete working examples:

- `examples/bigquery_extractor_example.py` - BigQuery extraction
- `examples/dbt_extractor_example.py` - dbt project extraction
- `examples/dataform_extractor_example.py` - Dataform extraction
- `examples/full_pipeline_example.py` - Complete extraction pipeline
- `examples/api_client_example.py` - REST API client usage
- `examples/entity_resolution_example.py` - Entity resolution
- `examples/relationship_discovery_example.py` - Relationship discovery

### Running Examples

```bash
# Set environment variables
export NEO4J_PASSWORD=your-password
export GCP_PROJECT_ID=your-project

# Run an example
python examples/bigquery_extractor_example.py
```

---

## Troubleshooting

### Common Issues

**Cannot connect to Neo4j**
```bash
# Check Neo4j is running
docker-compose ps

# Check logs
docker-compose logs neo4j

# Test connection
cypher-shell -u neo4j -p your-password
```

**BigQuery authentication fails**
```bash
# Use Application Default Credentials
gcloud auth application-default login

# Or verify service account
gcloud auth activate-service-account --key-file=$GOOGLE_APPLICATION_CREDENTIALS

# Test access
bq ls
```

**dbt manifest not found**
```bash
# Compile dbt project first
cd /path/to/dbt/project
dbt compile

# Or generate docs (includes catalog)
dbt docs generate

# Verify files exist
ls target/manifest.json target/catalog.json
```

### Performance Tips

1. **Use batch operations** - Always use batch methods for bulk inserts
2. **Enable parallel execution** - Set `parallel_execution: true` in config
3. **Filter datasets** - Only extract what you need
4. **Use incremental extraction** - Set `incremental: true` after initial load
5. **Index your graph** - Create Neo4j indexes for common query patterns

---

## Next Steps

1. **Start small** - Begin with a single extractor and a few datasets
2. **Explore the graph** - Use Neo4j Browser to visualize your knowledge graph
3. **Add more sources** - Incrementally add more extractors
4. **Enable entity resolution** - Link entities across sources
5. **Discover relationships** - Find implicit connections

For more information:
- [Architecture Documentation](docs/architecture/knowledge_extraction_architecture.md)
- [Plugin Development Guide](docs/guides/plugin_development_guide.md)
- [API Specification](docs/architecture/graph_exploration_api.md)
- [Technical Design](docs/architecture/technical_design.md)
