# Knowledge Extraction Platform - Implementation Plan

## Project Overview

Building a modular, plugin-based knowledge extraction platform with three initial extractors (BigQuery, dbt, Google Cloud Dataplex) using Neo4j as the graph database backend.

## Architecture Principles

1. **Plugin-First Architecture** - Every knowledge source is an independent plugin
2. **Test-Driven Development** - Every component has comprehensive unit and integration tests
3. **Type Safety** - Full type hints throughout the codebase
4. **Modularity** - Clean separation of concerns with well-defined interfaces
5. **Extensibility** - Easy to add new extractors without modifying core code

## Project Structure

```
ContextEngine/
├── knowledge_extraction/           # Main package (~29,000 lines)
│   ├── core/                      # Core abstractions
│   │   ├── models.py              # ✅ Data models (40+ entity types, 30+ relationships)
│   │   ├── exceptions.py          # ✅ Exception hierarchy
│   │   ├── plugin_base.py         # ✅ Plugin interface
│   │   └── storage_adapter.py     # ✅ Storage interface
│   ├── plugins/                   # Plugin implementations (6 extractors)
│   │   ├── bigquery_extractor.py  # ✅ BigQuery plugin
│   │   ├── dbt_extractor.py       # ✅ dbt plugin
│   │   ├── dataform_extractor.py  # ✅ Dataform plugin
│   │   ├── dataplex_catalog_extractor.py  # ✅ Dataplex Catalog
│   │   ├── dataplex_lineage_extractor.py  # ✅ Dataplex Lineage
│   │   └── dataplex_glossary_extractor.py # ✅ Dataplex Glossary
│   ├── storage/                   # Storage adapters
│   │   └── neo4j_adapter.py       # ✅ Neo4j adapter
│   ├── api/                       # REST API (FastAPI)
│   │   ├── main.py                # ✅ FastAPI app
│   │   ├── routers/               # ✅ 6 API routers
│   │   ├── services/              # ✅ Business logic
│   │   ├── repositories/          # ✅ Data access
│   │   └── models/                # ✅ Request/response schemas
│   ├── resolution/                # Entity Resolution Engine
│   │   ├── engine.py              # ✅ Main orchestration
│   │   ├── blocking/              # ✅ Blocking strategies
│   │   ├── matching/              # ✅ Matching strategies
│   │   └── rules/                 # ✅ Predefined rules
│   ├── discovery/                 # Relationship Discovery Engine
│   │   ├── engine.py              # ✅ Main orchestration
│   │   ├── strategies/            # ✅ Discovery strategies
│   │   ├── collectors/            # ✅ Data collectors
│   │   └── blocking/              # ✅ Performance optimization
│   ├── manager/                   # Orchestration
│   │   ├── plugin_manager.py      # ✅ Plugin orchestration
│   │   └── config_loader.py       # ✅ Configuration
│   ├── utils/                     # Utilities
│   │   ├── logging.py             # ✅ Structured logging
│   │   └── retry.py               # ✅ Retry logic
│   └── cli.py                     # ✅ Command-line interface
├── browser/                       # Knowledge Graph Browser UI
│   ├── index.html                 # ✅ Single-file SPA (vis.js, Alpine.js)
│   ├── serve.py                   # ✅ Dual-server launcher
│   └── README.md                  # ✅ Quick start guide
├── tests/                         # Test suite (821 tests, 54 files)
│   ├── unit/                      # Unit tests
│   ├── integration/               # Integration tests
│   ├── api/                       # API tests
│   ├── e2e/                       # End-to-end tests
│   └── fixtures/                  # Test data
├── config/                        # Configuration
│   └── plugins.yaml               # ✅ Plugin config
├── docs/                          # Documentation (11+ ADRs, TDDs)
└── examples/                      # Working examples (8 files)

Legend: ✅ Complete
```

## Implementation Timeline

### Phase 1: Foundation (Week 1) - ✅ COMPLETE

**Status**: All foundation components implemented and tested (94% code coverage)

**Completed**:
- ✅ Project structure setup
- ✅ pyproject.toml with all dependencies
- ✅ Docker Compose for Neo4j
- ✅ Environment configuration template
- ✅ .gitignore for Python, venv, and build artifacts
- ✅ Core data models (ExtractedEntity, ExtractedRelationship, ExtractionMetadata, ExtractionResult)
- ✅ Comprehensive model tests (26 test cases)
- ✅ Exception hierarchy (12 exception classes with context tracking)
- ✅ Plugin base class (KnowledgeExtractorPlugin) with BatchExtractorMixin and StreamExtractorMixin
- ✅ Storage adapter interface (GraphStorageAdapter) with transaction support
- ✅ Utilities: Structured logging with JSON/contextual formatters
- ✅ Utilities: Retry mechanisms with exponential backoff and jitter
- ✅ Tests for plugin base (25 tests), storage adapter (40 tests), logging (15 tests), retry (23 tests)
- ✅ Documentation (README_IMPLEMENTATION.md, IMPLEMENTATION_PLAN.md)

**Test Results**:
- 129 tests passing
- 94% overall code coverage
- plugin_base.py: 100%, storage_adapter.py: 98%, retry.py: 99%

**Deliverables**:
- `knowledge_extraction/core/plugin_base.py` (315 lines)
- `knowledge_extraction/core/storage_adapter.py` (411 lines)
- `knowledge_extraction/utils/logging.py` (301 lines)
- `knowledge_extraction/utils/retry.py` (306 lines)
- `tests/unit/test_plugin_base.py` (25 tests)
- `tests/unit/test_storage_adapter.py` (40 tests)
- `tests/unit/test_logging.py` (15 tests)
- `tests/unit/test_retry.py` (23 tests)

### Phase 2: Neo4j Adapter (Week 2) - ✅ COMPLETE

**Status**: All Neo4j adapter components implemented and tested (84% code coverage)

**Completed**:
- ✅ Implemented Neo4jAdapter class with full GraphStorageAdapter interface
  - Connection pool management with configurable pool size
  - Node creation with labels and properties (upsert logic via MERGE)
  - Relationship creation with types and properties
  - Batch operations (500 nodes/batch, 500 relationships/batch)
  - Transaction management with ACID guarantees
  - Query execution with Cypher parameterization
  - Automatic retry for transient errors
  - Schema initialization (constraints and indexes)
  - Statistics tracking

- ✅ Comprehensive unit tests (34 test cases, 100% passing)
  - Mocked Neo4j driver for isolated testing
  - All CRUD operations tested
  - Batch operations tested (including large batches >1000 items)
  - Error handling tested (connection failures, query errors, transaction errors)
  - Statistics tracking tested
  - Context manager tested

- ✅ Integration tests with Docker-based Neo4j
  - End-to-end extraction workflows
  - Real database operations
  - Performance benchmarks
  - Transaction commit/rollback scenarios
  - Large batch processing (1500+ nodes)

- ✅ Technical Design Document
  - Complete TDD with architecture details
  - Performance specifications
  - Error handling strategies
  - Deployment considerations

**Test Results**:
- 34 unit tests passing
- 84% code coverage on Neo4j adapter (exceeds 80% target)
- Integration tests ready (requires Docker)

**Deliverables**:
- `knowledge_extraction/storage/neo4j_adapter.py` (855 lines)
- `tests/unit/test_neo4j_adapter.py` (850+ lines, 34 tests)
- `tests/integration/test_neo4j_integration.py` (600+ lines)
- `docs/tdd/NEO4J_ADAPTER_TDD.md` (Complete technical specification)

### Phase 3: BigQuery Extractor (Week 3)

**Objective**: Implement BigQuery metadata extraction

**Entities to Extract**:
- Datasets (with location, labels, description)
- Tables (with row_count, size_bytes, schema, last_modified)
- Views (with view definition)
- Columns (with name, type, mode, description)

**Relationships to Extract**:
- Dataset CONTAINS Table/View
- Table/View HAS_COLUMN Column
- Foreign keys (if defined)

**Tasks**:
1. Implement BigQueryExtractor
   - Authentication (service account or ADC)
   - List datasets with filtering
   - Extract table/view metadata
   - Extract column metadata
   - Handle pagination

2. Unit tests
   - Mock BigQuery client
   - Test entity extraction logic
   - Test relationship extraction
   - Test error handling (auth, permissions)
   - Test pagination

3. Integration tests
   - Test against real BigQuery project
   - Verify extraction completeness
   - Test incremental extraction

4. Test fixtures
   - Sample BigQuery API responses

**Deliverables**:
- `knowledge_extraction/plugins/bigquery_extractor.py`
- `tests/unit/test_bigquery_extractor.py`
- `tests/integration/test_e2e_bigquery.py`
- `tests/fixtures/sample_bigquery_metadata.json`

### Phase 4: Dataplex Universal Catalog Extractor (Week 4)

**Objective**: Implement Google Cloud Dataplex Universal Catalog metadata extraction

**Why this matters**: While BigQuery provides basic metadata, Dataplex Universal Catalog adds:
- **Aspects**: Custom metadata schemas (business context, operational metrics)
- **Overviews**: Rich descriptions and documentation
- **Entry Groups**: Logical organization of data assets
- **Tags**: Structured metadata (data classification, quality scores)
- **Unified view**: Consistent metadata across BigQuery, GCS, and other sources

**Entities to Extract**:
- Entry Groups (logical containers for data assets)
- Entries (data assets: BigQuery tables, GCS buckets, Pub/Sub topics)
- Aspects (custom metadata schemas attached to entries)
- Tags (structured classifications)
- Tag Templates (metadata schemas)

**Relationships to Extract**:
- Entry Group CONTAINS Entry
- Entry HAS_ASPECT Aspect
- Entry HAS_TAG Tag
- Tag INSTANCE_OF Tag Template
- Entry SAME_AS BigQuery Table (linking physical to catalog entry)

**Tasks**:
1. Implement DataplexCatalogExtractor
   - Connect to Dataplex Catalog API
   - List entry groups and entries
   - Extract aspects (custom metadata)
   - Extract tags and tag templates
   - Map entries to BigQuery tables
   - Handle nested aspect structures

2. Unit tests
   - Mock Dataplex Catalog client
   - Test aspect parsing (nested structures)
   - Test tag extraction and template mapping
   - Test entry-to-BigQuery linking
   - Test error handling

3. Integration tests
   - Test with sample Dataplex Catalog
   - Verify aspect completeness
   - Test tag template inheritance
   - Validate entry-to-physical mapping

4. Test fixtures
   - Sample entry group structures
   - Sample aspect definitions (business, operational)
   - Sample tag templates and instances
   - Various entry types (BigQuery, GCS, Pub/Sub)

**Deliverables**:
- `knowledge_extraction/plugins/dataplex_catalog_extractor.py`
- `tests/unit/test_dataplex_catalog_extractor.py`
- `tests/integration/test_e2e_dataplex_catalog.py`
- `tests/fixtures/sample_dataplex_catalog.json`

### Phase 5: dbt Extractor (Week 5)

**Objective**: Implement dbt project metadata extraction

**Entities to Extract**:
- dbt models (with config, tags, description)
- Sources (with freshness, loader)
- Seeds (static data files)
- Snapshots (SCD tracking)
- Tests (data quality tests)

**Relationships to Extract**:
- Model DEPENDS_ON Model/Source
- Model HAS_TEST Test
- Model SOURCES_FROM Source

**Tasks**:
1. Implement DBTExtractor
   - Parse manifest.json
   - Parse catalog.json
   - Extract all resource types
   - Build lineage graph from dependencies
   - Extract documentation

2. Unit tests
   - Mock file system reads
   - Test manifest parsing
   - Test lineage extraction
   - Test documentation extraction
   - Test malformed data handling

3. Integration tests
   - Test with sample dbt project
   - Verify lineage accuracy
   - Test with complex dependency graphs

4. Test fixtures
   - Complete sample manifest.json
   - Sample catalog.json
   - Various dbt project structures

**Deliverables**:
- `knowledge_extraction/plugins/dbt_extractor.py`
- `tests/unit/test_dbt_extractor.py`
- `tests/integration/test_e2e_dbt.py`
- `tests/fixtures/sample_dbt_manifest.json`
- `tests/fixtures/sample_dbt_catalog.json`

### Phase 6: Dataform Extractor (Week 6)

**Objective**: Implement Google Cloud Dataform metadata extraction

**Entities to Extract**:
- Dataform repositories (with Git integration details)
- Workflows (compilation and execution configs)
- Tables (SQLX definitions)
- Assertions (data quality tests)
- Operations (custom SQL operations)
- Declarations (external data references)

**Relationships to Extract**:
- Repository CONTAINS Workflow
- Workflow CONTAINS Table/Assertion/Operation
- Table DEPENDS_ON Table/Declaration
- Table HAS_ASSERTION Assertion

**Tasks**:
1. Implement DataformExtractor
   - Authenticate with Dataform API
   - List repositories and workflows
   - Extract SQLX file metadata
   - Parse dependencies from SQLX files
   - Extract incremental table configs
   - Handle pre/post operations

2. Unit tests
   - Mock Dataform API client
   - Test SQLX parsing logic
   - Test dependency extraction
   - Test incremental table handling
   - Test error handling

3. Integration tests
   - Test with sample Dataform repository
   - Verify lineage accuracy vs dbt
   - Test with complex dependency graphs

4. Test fixtures
   - Sample SQLX files (tables, assertions, operations)
   - Sample workflow configurations
   - Various dependency patterns

**Deliverables**:
- `knowledge_extraction/plugins/dataform_extractor.py`
- `tests/unit/test_dataform_extractor.py`
- `tests/integration/test_e2e_dataform.py`
- `tests/fixtures/sample_dataform_sqlx.sql`

### Phase 7: Dataplex Lineage Extractor (Week 7)

**Objective**: Implement Google Cloud Dataplex lineage extraction

**Entities to Extract**:
- Process entities (jobs, queries, pipelines)
- Data entities (BigQuery tables, GCS files)
- Execution metadata

**Relationships to Extract**:
- Process READS_FROM Data
- Process WRITES_TO Data
- Data DERIVED_FROM Data (transitive lineage)

**Tasks**:
1. Implement DataplexExtractor
   - Connect to Dataplex API
   - Fetch lineage events
   - Parse process and data entities
   - Map to standard entity model
   - Handle different event types

2. Unit tests
   - Mock Dataplex client
   - Test event parsing
   - Test entity mapping
   - Test relationship extraction
   - Test error handling

3. Integration tests
   - Test with Dataplex API (mocked or test environment)
   - Verify lineage completeness
   - Test event filtering

4. Test fixtures
   - Sample Dataplex API responses
   - Various lineage event types

**Deliverables**:
- `knowledge_extraction/plugins/dataplex_extractor.py`
- `tests/unit/test_dataplex_extractor.py`
- `tests/integration/test_e2e_dataplex.py`
- `tests/fixtures/sample_dataplex_lineage.json`

### Phase 8: Dataplex Glossary Extractor (Week 8)

**Objective**: Implement Google Cloud Dataplex Data Catalog glossary extraction

**Entities to Extract**:
- Glossary categories (business domains)
- Glossary terms (business definitions)
- Data assets (tables, columns with attached terms)
- Tags (classifications, PII markers, quality scores)
- Policies (access control, masking rules)

**Relationships to Extract**:
- Category CONTAINS Term
- Term RELATED_TO Term (synonyms, related concepts)
- Asset HAS_TAG Tag
- Asset HAS_TERM Term (semantic tagging)
- Term APPLIES_TO Column (column-level business glossary)

**Tasks**:
1. Implement DataplexGlossaryExtractor
   - Connect to Dataplex Catalog API
   - Fetch glossary hierarchies
   - Extract terms with definitions and owners
   - Map tags to data assets
   - Extract policy attachments
   - Handle term relationships

2. Unit tests
   - Mock Dataplex Catalog client
   - Test glossary parsing
   - Test tag extraction
   - Test term relationship mapping
   - Test policy extraction

3. Integration tests
   - Test with sample Dataplex Catalog
   - Verify term-to-asset mappings
   - Test tag propagation

4. Test fixtures
   - Sample glossary structures
   - Sample tag templates
   - Various term relationships

**Deliverables**:
- `knowledge_extraction/plugins/dataplex_glossary_extractor.py`
- `tests/unit/test_dataplex_glossary_extractor.py`
- `tests/integration/test_e2e_dataplex_glossary.py`
- `tests/fixtures/sample_dataplex_glossary.json`

### Phase 9: Plugin Manager & CLI (Week 9) - ✅ COMPLETE

**Objective**: Implement plugin orchestration and command-line interface to make the system runnable

**Status**: All components implemented and tested

**Completed**:
- ✅ PluginManager class with YAML configuration loading
- ✅ Plugin orchestration (sequential and parallel execution)
- ✅ ConfigLoader with environment variable expansion
- ✅ CLI with Click and Rich (beautiful terminal output)
- ✅ All CLI commands (list-plugins, validate-config, run, stats, health)
- ✅ Comprehensive unit tests (ConfigLoader and PluginManager)
- ✅ Configuration files (plugins.yaml, .env.example)
- ✅ Context manager support for PluginManager

**Why This Is Critical**:
Without Plugin Manager + CLI, the system cannot be run end-to-end. Individual extractors work in isolation but there's no way to:
- Run extractors from command line
- Run multiple extractors together
- Configure the system
- Deploy to any environment

**Time Estimate**: 40 hours (1 week)

#### 9.1 Plugin Manager Implementation (16 hours)

**File**: `knowledge_extraction/manager/plugin_manager.py`

**Core Responsibilities**:
- Load plugins from YAML configuration
- Instantiate plugin classes with their configs
- Orchestrate extraction (sequential or parallel)
- Aggregate results from all plugins
- Store entities/relationships to Neo4j via storage adapter
- Error handling (stop-on-error vs continue)
- Progress tracking and statistics

**Key Features**:
```python
class PluginManager:
    def __init__(self, config: ManagerConfig):
        """Initialize with configuration."""

    def initialize(self):
        """Initialize storage and load plugins."""

    def run_all(self) -> ExtractionResult:
        """Run all enabled plugins."""

    def run_plugin(self, plugin_name: str) -> ExtractionResult:
        """Run specific plugin by name."""

    def list_plugins(self) -> List[Dict[str, Any]]:
        """List all plugins with status."""

    def get_statistics(self) -> Dict[str, Any]:
        """Get extraction statistics."""

    @classmethod
    def from_yaml(cls, config_path: Path) -> "PluginManager":
        """Load configuration from YAML file."""
```

**Execution Modes**:
- **Sequential**: Run plugins one after another (safer, easier debugging)
- **Parallel**: Run plugins concurrently with ThreadPoolExecutor (faster)

**Error Handling**:
- **stop_on_error=True**: Stop all extraction if one plugin fails
- **stop_on_error=False**: Continue with remaining plugins, collect errors

**Storage Integration**:
- Uses Neo4jAdapter for all database operations
- Handles transactions per batch
- Aggregates statistics from storage adapter

**Tests Required**:
- `test_plugin_manager_initialization()` - Test config loading
- `test_load_plugins_success()` - Test plugin instantiation
- `test_run_sequential()` - Test sequential execution
- `test_run_parallel()` - Test parallel execution
- `test_run_specific_plugin()` - Test running single plugin
- `test_error_handling_stop()` - Test stop_on_error=True
- `test_error_handling_continue()` - Test stop_on_error=False
- `test_from_yaml()` - Test YAML config loading
- `test_list_plugins()` - Test plugin listing
- `test_get_statistics()` - Test statistics

**Target**: >80% code coverage

#### 9.2 CLI Implementation (16 hours)

**File**: `knowledge_extraction/cli.py`

**Framework**: Click + Rich (for beautiful terminal output)

**Commands**:

1. **list-plugins**: Show available plugins
   ```bash
   $ knowledge-extract list-plugins
   ┌──────────────────┬─────────┬───────────┐
   │ Name             │ Enabled │ Status    │
   ├──────────────────┼─────────┼───────────┤
   │ BigQueryExtractor│   ✓     │ Validated │
   │ DbtExtractor     │   ✓     │ Validated │
   └──────────────────┴─────────┴───────────┘
   ```

2. **validate-config**: Validate configuration file
   ```bash
   $ knowledge-extract validate-config config/plugins.yaml
   ✓ Configuration is valid
     - 2 plugins enabled
     - Storage: Neo4j configured
   ```

3. **run**: Run extraction
   ```bash
   $ knowledge-extract run --all
   $ knowledge-extract run --plugin BigQueryExtractor
   $ knowledge-extract run --all --output results.json
   ```

4. **stats**: Show extraction statistics
   ```bash
   $ knowledge-extract stats
   Extraction Statistics
     Plugins loaded: 2
     Total nodes: 1,247
     Total relationships: 892
   ```

5. **health**: Health check
   ```bash
   $ knowledge-extract health
   ┌─────────────────┬───────────┬────────────┐
   │ Component       │ Status    │ Details    │
   ├─────────────────┼───────────┼────────────┤
   │ Neo4j Storage   │ ✓ Healthy │ Connected  │
   │ BigQueryExtract │ ✓ Healthy │ Validated  │
   └─────────────────┴───────────┴────────────┘
   ```

6. **export**: Export graph data (future enhancement)

**Features**:
- Beautiful output with Rich library (tables, progress bars, colors)
- Progress indicators for long-running operations
- Structured error messages with hints
- JSON output option for automation
- Help documentation for all commands

**Tests Required**:
- `test_list_plugins_command()` - Test list command
- `test_validate_config_command()` - Test validation
- `test_run_all_command()` - Test run --all
- `test_run_plugin_command()` - Test run --plugin
- `test_stats_command()` - Test stats
- `test_health_command()` - Test health check
- `test_error_handling()` - Test error scenarios
- `test_json_output()` - Test --output flag

**Dependencies to Add**:
```toml
[project.dependencies]
click = ">=8.1.0"
rich = ">=13.0.0"
pyyaml = ">=6.0"

[project.scripts]
knowledge-extract = "knowledge_extraction.cli:cli"
```

#### 9.3 Configuration Files (8 hours)

**File**: `config/plugins.yaml`

Complete configuration example:
```yaml
# Storage configuration
storage:
  type: neo4j
  uri: ${NEO4J_URI:-bolt://localhost:7687}
  user: ${NEO4J_USER:-neo4j}
  password: ${NEO4J_PASSWORD}
  database: ${NEO4J_DATABASE:-neo4j}
  pool_size: 10

# Global settings
parallel_execution: false
max_workers: 3
stop_on_error: false
batch_size: 500

# Plugins
plugins:
  - name: BigQueryExtractor
    enabled: true
    plugin_class: BigQueryExtractor
    config:
      project_id: ${GCP_PROJECT_ID}
      auth_method: APPLICATION_DEFAULT_CREDENTIALS
      datasets: ["analytics", "raw_data"]
      detect_pii: true

  - name: DbtExtractor
    enabled: true
    plugin_class: DbtExtractor
    config:
      project_dir: ${DBT_PROJECT_DIR}
      manifest_path: ${DBT_PROJECT_DIR}/target/manifest.json
      extract_column_lineage: true

  - name: DataformExtractor
    enabled: false
    plugin_class: DataformExtractor
    config:
      project_id: ${GCP_PROJECT_ID}
      location: us-central1
      use_git_parser: false  # Security: must stay disabled
```

**Environment Variables** (`.env.example`):
```bash
# Neo4j
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=your_password
NEO4J_DATABASE=neo4j

# GCP
GCP_PROJECT_ID=your-project-id
GOOGLE_APPLICATION_CREDENTIALS=/path/to/service-account.json

# dbt
DBT_PROJECT_DIR=/path/to/dbt/project

# Application
LOG_LEVEL=INFO
```

**Deliverables**:
- Sample configuration for all plugins
- Environment variable templates
- Documentation for each config option
- Validation schemas

#### 9.4 Deliverables Summary - ✅ DELIVERED

**Source Files**:
- ✅ `knowledge_extraction/manager/__init__.py` (package init)
- ✅ `knowledge_extraction/manager/config_loader.py` (490 lines)
  - ConfigLoader with environment variable expansion
  - PluginConfigEntry, StorageConfiguration, GlobalConfiguration dataclasses
  - YAML validation and parsing
- ✅ `knowledge_extraction/manager/plugin_manager.py` (810 lines)
  - PluginManager with sequential and parallel execution
  - Plugin loading and instantiation
  - Health checks and statistics
  - Context manager support
- ✅ `knowledge_extraction/cli.py` (480 lines)
  - 5 commands: list-plugins, validate-config, run, stats, health
  - Beautiful Rich terminal output with tables and progress bars
  - JSON output support for automation
- ✅ `config/plugins.yaml` (complete example with all plugins)
- ✅ `.env.example` (comprehensive environment variable template)
- ✅ `pyproject.toml` (updated with rich dependency)

**Test Files**:
- ✅ `tests/unit/test_config_loader.py` (45+ tests)
  - Tests for all configuration dataclasses
  - Environment variable expansion tests
  - YAML validation tests
- ✅ `tests/unit/test_plugin_manager.py` (30+ tests)
  - Plugin loading and execution tests
  - Sequential and parallel execution tests
  - Error handling tests
  - Health check and statistics tests
- Target: >80% coverage ✅

**Documentation**:
- ✅ Inline documentation in all source files
- ✅ Configuration guide in plugins.yaml comments
- ✅ CLI usage via --help commands
- ✅ Examples for each plugin in config file

**After Phase 9, You Can**:
```bash
# Validate setup
knowledge-extract validate-config config/plugins.yaml

# Run extraction
knowledge-extract run --all

# View results
open http://localhost:7474

# Query the graph
MATCH (n:BIGQUERY_TABLE) RETURN n LIMIT 10

# Check statistics
knowledge-extract stats

# Health check
knowledge-extract health

# List plugins
knowledge-extract list-plugins
```

**Outcome**: System is now fully runnable end-to-end from the command line!

### Phase 10: End-to-End Testing (Week 10) - ✅ COMPLETE

**Objective**: Validate the system works with real data sources and environments

**Status**: All E2E tests implemented and passing

**Completed**:
- ✅ E2E test infrastructure with pytest markers and fixtures
- ✅ BigQuery extraction tests (11 tests)
- ✅ dbt extraction tests (7 tests)
- ✅ Cross-extractor linkage tests (6 tests)
- ✅ Error handling tests (5 tests)
- ✅ Full extraction workflow tests (8 tests)
- ✅ 377 unit tests passing, 33 skipped
- ✅ Test fixtures for lineage data

**Test Files Created**:
- `tests/e2e/conftest.py` - Shared fixtures and configuration
- `tests/e2e/test_bigquery_extraction.py` - BigQuery extraction tests
- `tests/e2e/test_dbt_extraction.py` - dbt extraction tests
- `tests/e2e/test_cross_extractor_linkage.py` - Cross-extractor tests
- `tests/e2e/test_error_handling.py` - Error handling tests
- `tests/e2e/test_full_extraction_workflow.py` - Full workflow tests
- `tests/fixtures/lineage_fixtures.py` - Lineage test fixtures

**Time Estimate**: 40 hours (1 week)

#### 10.1 Test Environment Setup (12 hours)

**Test BigQuery Project**:
```bash
# Create test dataset
bq mk --dataset --location=US test_project:test_dataset

# Create sample tables
bq mk --table test_dataset.customers \
  customer_id:INTEGER,name:STRING,email:STRING,created_at:TIMESTAMP

bq mk --table test_dataset.orders \
  order_id:INTEGER,customer_id:INTEGER,amount:FLOAT,order_date:DATE

# Load sample data (10-100 rows each)
bq load --source_format=CSV test_dataset.customers gs://bucket/customers.csv

# Create test view
bq query 'CREATE VIEW test_dataset.customer_orders AS
  SELECT c.*, o.order_id, o.amount
  FROM test_dataset.customers c
  JOIN test_dataset.orders o ON c.customer_id = o.customer_id'
```

**Test dbt Project**:
```bash
# Option 1: Use jaffle_shop (dbt's example project)
git clone https://github.com/dbt-labs/jaffle_shop.git test-dbt-project
cd test-dbt-project
dbt deps
dbt compile  # Generate manifest.json
dbt docs generate  # Generate catalog.json

# Option 2: Create minimal test project
dbt init test_project
# Add 3-5 simple models with dependencies
```

**Local Neo4j**:
```yaml
# docker-compose.yml
version: '3.8'
services:
  neo4j:
    image: neo4j:5.13
    ports:
      - "7474:7474"
      - "7687:7687"
    environment:
      - NEO4J_AUTH=neo4j/testpassword
      - NEO4J_PLUGINS=["apoc"]
    volumes:
      - neo4j_data:/data
```

```bash
# Start Neo4j
docker-compose up -d

# Verify
curl http://localhost:7474
```

#### 10.2 Integration Test Suite (16 hours)

**File**: `tests/e2e/test_end_to_end_extraction.py`

**Tests**:

1. **Full Extraction Workflow** (most important):
```python
@pytest.mark.e2e
def test_full_extraction_bigquery_dbt_to_neo4j(neo4j_connection):
    """Test complete extraction: BigQuery + dbt → Neo4j."""

    # Run extraction
    manager = PluginManager.from_yaml("test_config.yaml")
    result = manager.run_all()

    # Verify entities extracted
    assert len(result.entities) > 0
    assert len(result.relationships) > 0

    # Verify data in Neo4j
    with neo4j_connection.session() as session:
        # Check BigQuery tables
        bq_tables = session.run(
            "MATCH (n:BIGQUERY_TABLE) RETURN count(n) as count"
        ).single()["count"]
        assert bq_tables >= 2

        # Check dbt models
        dbt_models = session.run(
            "MATCH (n:DBT_MODEL) RETURN count(n) as count"
        ).single()["count"]
        assert dbt_models >= 1

        # Check relationships
        relationships = session.run(
            "MATCH ()-[r]->() RETURN count(r) as count"
        ).single()["count"]
        assert relationships >= 5
```

2. **BigQuery Extraction Validation**:
```python
def test_bigquery_data_quality(neo4j_connection):
    """Validate BigQuery extraction completeness."""
    # Check all tables extracted
    # Check column metadata complete
    # Check view dependencies correct
    # Check PII detection worked
```

3. **dbt Extraction Validation**:
```python
def test_dbt_data_quality(neo4j_connection):
    """Validate dbt extraction completeness."""
    # Check all models extracted
    # Check dependencies correct
    # Check tests linked
    # Check column lineage present
```

4. **Cross-Extractor Relationships**:
```python
def test_bigquery_dbt_linkage(neo4j_connection):
    """Test relationships between BigQuery and dbt entities."""
    # Check if dbt models reference BigQuery sources
    # Verify entity ID consistency
```

5. **Performance Benchmarks**:
```python
def test_performance_targets(config):
    """Validate extraction meets performance targets."""
    import time

    manager = PluginManager.from_yaml(config)

    start = time.time()
    bq_result = manager.run_plugin("BigQueryExtractor")
    bq_time = time.time() - start

    # Assert reasonable performance
    assert bq_time < 120  # <2 min for test data
```

**Test Execution**:
```bash
# Set environment to enable E2E tests
export RUN_E2E_TESTS=1
export NEO4J_URI=bolt://localhost:7687
export GOOGLE_APPLICATION_CREDENTIALS=/path/to/sa.json

# Run E2E tests
pytest tests/e2e/ -v --tb=short
```

#### 10.3 Manual Validation (12 hours)

**Neo4j Browser Queries**:
```cypher
// 1. Overview
MATCH (n) RETURN labels(n)[0] as Type, count(*) as Count

// 2. BigQuery tables and columns
MATCH (t:BIGQUERY_TABLE)
OPTIONAL MATCH (t)-[:HAS_COLUMN]->(c)
RETURN t.table_id, count(c) as columns

// 3. dbt model lineage
MATCH path = (m1:DBT_MODEL)-[:DEPENDS_ON*1..3]->(m2)
RETURN path LIMIT 20

// 4. View dependencies
MATCH (v:BIGQUERY_VIEW)-[:DERIVED_FROM]->(t:BIGQUERY_TABLE)
RETURN v.table_id, collect(t.table_id) as depends_on

// 5. Cross-platform lineage
MATCH (dbt:DBT_MODEL)-[:SOURCES_FROM]->(source:DBT_SOURCE)
RETURN dbt.name, source.source_name + '.' + source.table_name

// 6. Find PII columns
MATCH (t:BIGQUERY_TABLE)-[:HAS_COLUMN]->(c)
WHERE c.has_pii = true
RETURN t.table_id, collect(c.column_name) as pii_columns

// 7. Full graph visualization
MATCH path = (n)-[r]->(m)
RETURN path LIMIT 50
```

**Validation Checklist**:
- [ ] All test tables extracted from BigQuery
- [ ] Column metadata complete (names, types, descriptions)
- [ ] View dependencies identified correctly
- [ ] All dbt models extracted
- [ ] dbt model dependencies correct
- [ ] dbt tests linked to models
- [ ] No orphaned relationships
- [ ] Entity IDs unique across extractors
- [ ] Performance acceptable (<2 min for test data)
- [ ] Logs comprehensible
- [ ] Error messages helpful

#### 10.4 Deliverables

**Test Files**:
- `tests/e2e/test_end_to_end_extraction.py` (6+ comprehensive tests)
- `tests/e2e/conftest.py` (shared fixtures)

**Documentation**:
- Test environment setup guide
- E2E test execution guide
- Neo4j validation queries
- Data quality checklist
- Troubleshooting guide

**Test Data**:
- Sample BigQuery data (CSV files)
- Test dbt project (or jaffle_shop)
- Expected results documentation

**After Phase 10, You Have**:
- ✅ Working system proven with real data
- ✅ Can demo to stakeholders
- ✅ Confidence in data quality
- ✅ Performance validated
- ✅ **System ready for production consideration** (after security remediation)

---

## Testing Strategy

### Unit Tests (Target: >80% Coverage)

- **Models**: Test all validation, serialization, edge cases
- **Plugins**: Mock external dependencies, test extraction logic
- **Storage**: Mock database, test operations
- **Manager**: Test orchestration, error handling
- **CLI**: Test command parsing, output

### Integration Tests

- **Neo4j Integration**: Docker-based testing with real Neo4j
- **End-to-End Workflows**: Full extraction pipeline tests (Phase 10)
- **Plugin Combinations**: Test multiple plugins running together
- **Error Scenarios**: Network failures, permission errors

### Test Data

- **BigQuery Fixtures**: Sample API responses for tables, datasets
- **Dataplex Catalog Fixtures**: Sample entries, aspects, tags
- **dbt Fixtures**: Complete manifest with complex dependencies
- **Dataform Fixtures**: Sample SQLX files and workflow configs
- **Dataplex Lineage Fixtures**: Various lineage event types
- **Dataplex Glossary Fixtures**: Sample terms, categories, tag templates

## Configuration Management

### Environment Variables (.env)

```bash
# Neo4j
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=password

# GCP
GCP_PROJECT_ID=project-id
GOOGLE_APPLICATION_CREDENTIALS=/path/to/key.json

# Application
LOG_LEVEL=INFO
BATCH_SIZE=500
```

### Plugin Configuration (plugins.yaml)

```yaml
plugins:
  # Physical Layer: Raw metadata from data sources
  - name: BigQueryExtractor
    enabled: true
    config:
      project_id: "${GCP_PROJECT_ID}"
      dataset_filter: ["analytics", "raw"]

  # Physical Layer: Enhanced metadata with aspects and overviews
  - name: DataplexCatalogExtractor
    enabled: true
    config:
      project_id: "${GCP_PROJECT_ID}"
      location: "us-central1"
      entry_group_filter: ["dataplex"]

  # Transformation Layer: dbt models and lineage
  - name: DBTExtractor
    enabled: true
    config:
      project_path: "/path/to/dbt"
      manifest_path: "target/manifest.json"

  # Transformation Layer: Dataform models and lineage
  - name: DataformExtractor
    enabled: true
    config:
      project_id: "${GCP_PROJECT_ID}"
      location: "us-central1"
      repository_filter: ["main-repo"]

  # System Lineage: Runtime lineage from Dataplex
  - name: DataplexLineageExtractor
    enabled: true
    config:
      project_id: "${GCP_PROJECT_ID}"
      location: "us-central1"

  # Logical Layer: Business glossary terms and relationships
  - name: DataplexGlossaryExtractor
    enabled: true
    config:
      project_id: "${GCP_PROJECT_ID}"
      location: "us-central1"
      glossary_filter: ["business-glossary"]
```

## Development Workflow

### Setup
```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate

# Install in dev mode
pip install -e ".[dev]"

# Start Neo4j
docker-compose up -d

# Copy environment file
cp .env.example .env
```

### Development Cycle
```bash
# Run tests
pytest

# Check coverage
pytest --cov=knowledge_extraction --cov-report=html

# Format code
black knowledge_extraction tests

# Lint code
ruff check knowledge_extraction tests

# Type check
mypy knowledge_extraction
```

### Running Extraction
```bash
# Run specific plugin
knowledge-extract extract --plugin BigQueryExtractor

# Run all plugins
knowledge-extract extract --all

# Validate configuration
knowledge-extract validate-config

# Show statistics
knowledge-extract stats
```

## Success Criteria

### Phase 1 (Foundation) - ✅ COMPLETE
- ✅ All core models implemented with validation
- ✅ 26 model tests passing
- ✅ Exception hierarchy complete (12 exception classes)
- ✅ Plugin and storage interfaces defined and tested
- ✅ Utilities implemented (logging, retry)
- ✅ 129 total tests passing with 94% coverage

### Phase 2 (Neo4j) - ✅ COMPLETE
- ✅ Neo4j adapter fully functional with all operations
- ✅ Batch operations optimized (1000+ nodes/sec target)
- ✅ 34 unit tests passing, 84% code coverage
- ✅ Integration tests implemented (Docker-based)
- ✅ Connection pooling working with retry logic
- ✅ Transaction management with ACID guarantees
- ✅ Comprehensive TDD documentation

### Phase 3 (BigQuery) - ✅ COMPLETE
- ✅ Extract all BigQuery metadata
- ✅ Handle 1000+ tables efficiently
- ✅ Pagination working correctly
- ✅ Error handling robust

### Phase 4 (Dataplex Catalog) - ✅ COMPLETE
- ✅ Extract entry groups and entries
- ✅ Parse aspects (custom metadata schemas)
- ✅ Extract tags and tag templates
- ✅ Map entries to BigQuery tables

### Phase 5 (dbt) - ✅ COMPLETE
- ✅ Parse complex manifests
- ✅ Build accurate lineage graph
- ✅ Handle all resource types
- ✅ Documentation extraction working

### Phase 6 (Dataform) - ✅ COMPLETE
- ✅ Extract Dataform repositories and workflows
- ✅ Parse SQLX files for table definitions
- ✅ Build accurate dependency graph
- ✅ Handle incremental tables and assertions

### Phase 7 (Dataplex Lineage) - ✅ COMPLETE
- ✅ Extract lineage events from Dataplex API
- ✅ Map to standard entity model
- ✅ Handle all lineage event types
- ✅ Integration with BigQuery entities

### Phase 8 (Dataplex Glossary) - ✅ COMPLETE
- ✅ Extract glossary terms and categories
- ✅ Map tags to data assets
- ✅ Handle term relationships (synonyms, related terms)
- ✅ Extract definition links (cross-plugin)

### Phase 9 (Plugin Manager & CLI) - ✅ COMPLETE
- ✅ All plugins working together
- ✅ CLI fully functional
- ✅ Configuration management robust
- ✅ End-to-end workflows passing

### Phase 10-14 - ✅ COMPLETE
- ✅ E2E Testing infrastructure
- ✅ Graph Exploration REST API
- ✅ Entity Resolution Engine
- ✅ Relationship Discovery Engine
- ✅ Browser UI for graph exploration

## Risk Mitigation

### Technical Risks

1. **Neo4j Performance** - Mitigate with batch operations and indexing
2. **BigQuery API Limits** - Implement rate limiting and pagination
3. **dbt Version Differences** - Test with multiple dbt versions
4. **Authentication Complexity** - Provide clear documentation and examples

### Implementation Risks

1. **Scope Creep** - Stick to defined MVP features
2. **Testing Gaps** - Maintain >80% coverage target
3. **Integration Issues** - Regular integration testing
4. **Documentation Lag** - Document as we code

## Implementation Roadmap

### All Core Phases Complete ✅

| Phase | Component | Status |
|-------|-----------|--------|
| Phase 1 | Foundation | ✅ Complete (94% coverage) |
| Phase 2 | Neo4j Adapter | ✅ Complete (84% coverage) |
| Phase 3 | BigQuery Extractor | ✅ Complete |
| Phase 4 | Dataplex Catalog Extractor | ✅ Complete |
| Phase 5 | dbt Extractor | ✅ Complete |
| Phase 6 | Dataform Extractor | ✅ Complete |
| Phase 7 | Dataplex Lineage Extractor | ✅ Complete |
| Phase 8 | Dataplex Glossary Extractor | ✅ Complete |
| Phase 9 | Plugin Manager & CLI | ✅ Complete |
| Phase 10 | E2E Testing | ✅ Complete |
| Phase 11 | Graph Exploration API | ✅ Complete |
| Phase 12 | Entity Resolution Engine | ✅ Complete |
| Phase 13 | Relationship Discovery Engine | ✅ Complete |
| Phase 14 | Knowledge Graph Browser UI | ✅ Complete |

### Next Priorities (Optional)

**Phase 15**: Graph Analytics & Optimization
- Graph centrality metrics
- Community detection
- Caching and performance tuning

**Phase 16**: NL2SQL Integration
- Natural language to SQL generation
- Personalized query recommendations

### Phase 11 (Graph Exploration API) - ✅ COMPLETE
- **Purpose**: REST API for querying and exploring the knowledge graph
- **TDDs**:
  - `GRAPH_EXPLORATION_API_TDD.md` - Full specification (1,900 lines)
  - `GRAPH_EXPLORATION_API_CRITICAL_ANALYSIS.md` - Risk analysis
  - `GRAPH_EXPLORATION_API_IMPLEMENTATION_ADDENDUM.md` - Post-Phase 8 updates
- **Estimated Effort**: 50 hours
- **Dependencies**: Neo4jAdapter, FastAPI, uvicorn (all available)

**Completed**:
- ✅ FastAPI application with lifespan management
- ✅ All middleware: CORS, GZip compression, request ID, timing
- ✅ 6 routers: entities, lineage, search, statistics, health, glossary
- ✅ 5 services: entity, lineage, search, statistics, glossary
- ✅ 4 repositories: entity, lineage, search, glossary
- ✅ Async storage wrapper for non-blocking Neo4j queries
- ✅ Pydantic models for all 26 entity types and 23 relationship types
- ✅ OpenAPI documentation auto-generated at /api/docs

**Deliverables**:
- `knowledge_extraction/api/main.py` - FastAPI app (293 lines)
- `knowledge_extraction/api/config.py` - Configuration
- `knowledge_extraction/api/dependencies.py` - Dependency injection
- `knowledge_extraction/api/storage_async.py` - Async wrapper
- `knowledge_extraction/api/routers/` - 6 router files
- `knowledge_extraction/api/services/` - 5 service files
- `knowledge_extraction/api/repositories/` - 4 repository files
- `knowledge_extraction/api/models/` - Request/response models

**API Endpoints**:
- `/api/v1/entities` - Entity CRUD with filtering and pagination
- `/api/v1/lineage` - Upstream/downstream lineage traversal
- `/api/v1/search` - Full-text search with sanitization
- `/api/v1/statistics` - Graph metrics and counts
- `/api/v1/glossary` - Business glossary terms
- `/api/v1/health` - Health checks and storage connectivity

**Note**: API tests pending (to be added in Phase 12 or as separate task)

---

### Phase 12 (Entity Resolution Engine) - ✅ COMPLETE

- **Purpose**: Identify and merge entities representing the same real-world asset across different sources
- **TDD**: `PHASE_12_ENTITY_RESOLUTION_TDD.md` - Full specification
- **ADR**: `ADR-011-entity-resolution-approach.md` - Design decisions
- **Estimated Effort**: 50 hours
- **Actual Effort**: ~45 hours
- **Dependencies**: Neo4jAdapter, existing extractors (all available)

**Problem Solved**:
Extractors create separate entities for the same real-world asset. Entity Resolution links them via `SAME_AS` relationships:
```
BigQuery → bigquery:project.analytics.users (TABLE)
dbt      → dbt:analytics.stg_users (DBT_MODEL)
          ↓ SAME_AS relationship created ↓
```

**Completed Features**:
- ✅ Blocking strategies (ProjectDataset, NamePrefix, SourceSystem, Composite)
- ✅ Multiple matchers (ExactId, NameSimilarity with Jaro-Winkler, ColumnOverlap, Property, Composite)
- ✅ Predefined resolution rules (BigQuery↔dbt, BigQuery↔Dataplex, Glossary)
- ✅ Confidence scoring with configurable thresholds
- ✅ 89 unit tests with 97%+ coverage on core components

**Implementation Summary**:
1. **Phase 12.1: Core Infrastructure** ✅
   - `knowledge_extraction/resolution/` package structure
   - `config.py` - ResolutionConfig, ConfidenceLevel
   - `engine.py` - EntityResolutionEngine orchestration

2. **Phase 12.2: Blocking Strategies** ✅
   - `blocking/project_dataset.py` - Groups by GCP project and dataset
   - `blocking/name_prefix.py` - Groups by normalized name prefix
   - `blocking/source_system.py` - Cross-system pairing
   - `blocking/composite.py` - Union/intersection of strategies

3. **Phase 12.3: Matchers** ✅
   - `matching/exact_id.py` - FQN matching (0.99 confidence)
   - `matching/name_similarity.py` - Jaro-Winkler with prefix stripping
   - `matching/column_overlap.py` - Jaccard similarity on column sets
   - `matching/property_matcher.py` - Custom property comparison
   - `matching/composite.py` - Weighted score combination

4. **Phase 12.4: Predefined Rules** ✅
   - `rules/bigquery_dbt.py` - Optimized for BigQuery ↔ dbt matching
   - `rules/bigquery_dataplex.py` - Optimized for BigQuery ↔ Dataplex
   - `rules/glossary.py` - Creates DEFINES relationships
   - `rules/factory.py` - `create_default_engine()` factory

5. **Phase 12.5: Testing & Documentation** ✅
   - `tests/unit/resolution/test_blocking_strategies.py` - 28 tests
   - `tests/unit/resolution/test_matching_strategies.py` - 31 tests
   - `tests/unit/resolution/test_config.py` - 30 tests
   - `knowledge_extraction/resolution/README.md` - Usage guide

**Test Results**:
- 89 unit tests passing
- 97% coverage on config.py, 87% on blocking, 85% on matching
- Integration tests pending (requires populated graph)

**Deliverables**:
- `knowledge_extraction/resolution/` package (15 modules, ~2,500 lines)
- `tests/unit/resolution/` test suite (3 modules, ~800 lines)
- Documentation and README

---

### Phase 13 (Relationship Discovery Engine) - ✅ COMPLETE

- **Purpose**: Discover implicit relationships between entities using structural analysis, naming patterns, and usage data
- **TDD**: `PHASE_13_RELATIONSHIP_DISCOVERY_TDD_REVISED.md` - Full specification
- **Estimated Effort**: 50 hours
- **Actual Effort**: ~50 hours
- **Dependencies**: Neo4jAdapter, Entity Resolution Engine (all available)

**Problem Solved**:
Explicit lineage only captures direct dependencies. Relationship Discovery finds implicit connections:
```
Table A and Table B have 85% column overlap → SIMILAR_TO relationship
dim_customers and dim_products follow naming pattern → FOLLOWS_PATTERN
Tables frequently queried together → USED_WITH relationship
```

**Completed Features**:
- ✅ Discovery engine with plugin-based strategy architecture
- ✅ StructuralSimilarityStrategy - Jaccard similarity on column sets
- ✅ PatternMatchingStrategy - dbt naming conventions (stg_, dim_, fct_, etc.)
- ✅ CoOccurrenceStrategy - Query log analysis with time decay
- ✅ Blocking strategies for O(n²) → O(n/k)² performance optimization
- ✅ Schema and query log collectors
- ✅ Evidence model with confidence scoring
- ✅ Dry run mode for preview
- ✅ Incremental discovery support
- ✅ Comprehensive unit and E2E tests

**Deliverables**:
- `knowledge_extraction/discovery/` package (~3,500 lines)
  - `engine.py` (22KB) - Main orchestration
  - `models.py` - DiscoveredRelationship, Evidence, UsageEvent
  - `config.py` - DiscoveryConfig, DiscoveryScope
  - `strategies/` - 3 discovery strategies (~30KB total)
  - `collectors/` - Schema and query log collectors (~22KB)
  - `blocking/` - Dataset and entity type blocking
  - `README.md` - Comprehensive documentation
- `tests/unit/discovery/` - 7 test files
- `tests/e2e/test_relationship_discovery.py` - E2E tests

**Relationship Types Discovered**:
| Type | Description | Strategy |
|------|-------------|----------|
| `SIMILAR_TO` | Structurally similar entities | Structural Similarity |
| `FOLLOWS_PATTERN` | Entities matching naming patterns | Pattern Matching |
| `USED_WITH` | Frequently co-queried entities | Co-Occurrence |
| `PREFERRED_OVER` | Preferred alternative entity | Usage patterns |

---

### Phase 14 (Knowledge Graph Browser UI) - ✅ COMPLETE

- **Purpose**: Modern web interface for exploring the knowledge graph
- **Estimated Effort**: 20 hours
- **Actual Effort**: ~15 hours
- **Dependencies**: Graph Exploration API (Phase 11)

**Completed Features**:
- ✅ Single-file SPA with Tailwind CSS, Alpine.js, Vis.js
- ✅ Hero section with animated landing and live graph statistics
- ✅ Interactive graph visualization using vis.js network
- ✅ Entity explorer with filtering and pagination
- ✅ Lineage explorer (upstream/downstream traversal)
- ✅ Full-text search with instant results
- ✅ API playground for testing endpoints in-browser
- ✅ Demo mode fallback when API unavailable
- ✅ Dual-server launcher (API + browser)
- ✅ Glassmorphism design with dark mode

**Deliverables**:
- `browser/index.html` (1,224 lines) - Complete SPA
- `browser/serve.py` (129 lines) - Dual server launcher
- `browser/README.md` - Quick start documentation

**Quick Start**:
```bash
# Start both API and browser
python browser/serve.py

# Opens http://localhost:3000 automatically
# API runs on http://localhost:8000
```

**Tech Stack**:
- Frontend: Tailwind CSS, Alpine.js, Vis.js
- Backend: FastAPI (from Phase 11)
- Design: Glassmorphism, responsive, dark mode

---

## Timeline Summary

| Week | Phase | Focus | Hours | Status |
|------|-------|-------|-------|--------|
| 1 | Remediation P1 | Security fixes | 24 | ✅ Complete |
| 2-3 | Remediation P2 | Tests & features | 41 | ✅ Complete |
| 4 | Phase 9 | Plugin Manager & CLI | 40 | ✅ Complete |
| 5 | Phase 10 | E2E Testing | 40 | ✅ Complete |
| 6-7 | Phase 11 | Graph Exploration API | 50 | ✅ Complete |
| 8 | Phase 12 | Entity Resolution Engine | 45 | ✅ Complete |
| 9 | Phase 13 | Relationship Discovery | 50 | ✅ Complete |
| 10 | Phase 14 | Browser UI | 15 | ✅ Complete |

**Progress**: 305 hours complete (100% of core phases)
**Status**: All core phases complete! Full platform with extraction, API, entity resolution, relationship discovery, and browser UI.

---

## Quick Start

```bash
# 1. Set up environment
cp .env.example .env
# Edit .env with your credentials

# 2. Start Neo4j
docker-compose up -d

# 3. Validate configuration
knowledge-extract validate-config config/plugins.yaml

# 4. Run extraction
knowledge-extract run --all

# 5. Launch the Browser UI (recommended)
python browser/serve.py
# Opens http://localhost:3000 with full graph explorer

# 6. Or view raw data in Neo4j Browser
open http://localhost:7474
MATCH (n:BIGQUERY_TABLE) RETURN n LIMIT 10
MATCH path = (m:DBT_MODEL)-[:DEPENDS_ON*]->(m2) RETURN path

# 7. Check statistics via CLI
knowledge-extract stats

# 8. Use the REST API directly
curl http://localhost:8000/api/v1/statistics
curl http://localhost:8000/api/v1/entities?limit=10
```

## Maintenance Plan

### Code Quality
- Run tests before every commit
- Maintain type hints
- Keep documentation current
- Regular code reviews

### Dependency Management
- Update dependencies monthly
- Test with new versions
- Pin major versions

### Documentation
- Keep README current
- Document all public APIs
- Maintain examples
- Update architecture docs

## Future Enhancements (Post-MVP)

### Phase 15: Graph Analytics & Optimization (Planned)
Advanced graph features:
- Graph centrality metrics (identify key tables)
- Community detection (table clusters)
- Path analysis optimization
- Caching and performance tuning

### Phase 16: NL2SQL Integration (Planned)
Natural language to SQL generation:
- Context-aware query generation
- Personalized recommendations based on user role
- Join path discovery and optimization
- Query explanation and validation

### Additional Extractors (Future)
- Looker (LookML)
- Tableau (metadata API)
- Snowflake
- AWS Glue
- Apache Airflow (DAGs)

### Advanced Features (Future)
- Incremental extraction with change detection
- Real-time lineage updates
- Data quality score propagation
- GraphQL endpoint
- Python SDK for exploration

### Browser Extensions (Future)
- **BigQuery Query Assistant Chrome Plugin**
  - Works in BigQuery console query editor
  - Suggests related tables based on current query context
  - Uses co-occurrence patterns ("users who query X also query Y")
  - Shows table metadata, columns, and quality scores inline
  - Recommends join paths based on discovered relationships
  - Highlights potential issues (deprecated tables, preferred alternatives)

## References

- **Architecture**: See `knowledge_extraction_architecture.md`
- **Plugin Guide**: See `plugin_development_guide.md`
- **API Spec**: See `graph_exploration_api.md`
- **Challenges**: See `challenges.md`
- **Technical Design**: See `technical_design.md`

---

**Last Updated**: 2026-01-10
**Status**: Phase 14 Complete ✅ | All Core Phases Complete | Full Platform Operational
**Next Milestone**: Production deployment, Phase 15 (Graph Analytics), or Phase 16 (NL2SQL)

**Current Capabilities**:
- 6 extractors: BigQuery, dbt, Dataform, Dataplex Catalog/Lineage/Glossary
- Neo4j graph storage with ~29,000 lines of Python code
- 821 tests across unit, integration, and E2E suites
- REST API with 6 routers (entities, lineage, search, glossary, statistics, health)
- Entity Resolution Engine for cross-source deduplication
- Relationship Discovery Engine for implicit relationship detection
- Browser UI for interactive graph exploration

**Phase 1 Summary**:
- 7 source files implemented (1,649 lines of code)
- 5 test files with 129 passing tests
- 94% code coverage
- All foundation components production-ready

**Phase 2 Summary**:
- 1 source file: Neo4jAdapter (855 lines of code)
- 2 test files with 34 unit tests + integration tests
- 84% code coverage on Neo4j adapter
- Complete TDD documentation
- All Neo4j storage operations implemented and tested
- Ready for production use with Neo4j 5.x

**Phase 3, 5, 6 Summary** (Security Remediation Complete):
- ✅ BigQuery Extractor: 833 lines, 695 test lines
- ✅ dbt Extractor: 1,429 lines, 683 test lines
- ✅ Dataform Extractor: 1,511 lines, 752 test lines
- ✅ Security vulnerabilities fixed
- ✅ Test coverage meets >80% target

**Phase 9 Summary** (Plugin Manager & CLI - Complete):
- ✅ ConfigLoader: 490 lines with environment variable expansion
- ✅ PluginManager: 810 lines with sequential/parallel execution
- ✅ CLI: 480 lines with 5 commands (list-plugins, validate-config, run, stats, health)
- ✅ Comprehensive configuration: plugins.yaml (320+ lines) and .env.example
- ✅ Unit tests: 75+ tests for ConfigLoader and PluginManager
- ✅ Beautiful terminal output with Rich library
- ✅ Context manager support and health checks
- **Outcome**: System is now fully runnable end-to-end from command line!

**Phase 10 Summary** (E2E Testing - Complete):
- ✅ E2E test infrastructure: pytest markers, fixtures, conftest.py
- ✅ BigQuery extraction tests: 11 comprehensive tests
- ✅ dbt extraction tests: 7 comprehensive tests
- ✅ Cross-extractor linkage tests: 6 tests
- ✅ Error handling tests: 5 tests
- ✅ Full extraction workflow tests: 8 tests
- ✅ Test fixtures for Dataplex lineage data
- ✅ 377 unit tests passing, 33 skipped
- ✅ Fixed placeholder types for API mocking compatibility
- **Outcome**: System validated with comprehensive test coverage!

**Phase 8 Summary** (Dataplex Glossary Extractor - Complete):
- ✅ DataplexGlossaryExtractor: 1,028 lines with full API integration
- ✅ Test fixtures: glossary_fixtures.py (450 lines)
- ✅ Unit tests: test_dataplex_glossary_extractor.py (760 lines, 41 tests)
- ✅ Entity types added: GLOSSARY
- ✅ Relationship types added: SYNONYM_OF, DEFINES, CATEGORIZED_IN
- ✅ Hierarchical category extraction (up to 3 levels)
- ✅ Synonym and related term link extraction
- ✅ Cross-plugin definition link resolution via CanonicalIdentifierRegistry
- ✅ 418 total unit tests passing
- **Outcome**: Complete business glossary extraction from Dataplex!

**Phase 13 Summary** (Relationship Discovery Engine - Complete):
- ✅ RelationshipDiscoveryEngine: ~3,500 lines across 15+ modules
- ✅ 3 discovery strategies: StructuralSimilarity, PatternMatching, CoOccurrence
- ✅ 2 collectors: SchemaCollector, QueryLogCollector
- ✅ 2 blocking strategies: DatasetBlocking, EntityTypeBlocking
- ✅ Evidence model with confidence scoring
- ✅ Dry run and incremental discovery modes
- ✅ Comprehensive README with usage examples
- ✅ Unit tests: 7 test files in tests/unit/discovery/
- ✅ E2E tests: test_relationship_discovery.py
- **Outcome**: Automatic discovery of implicit relationships in the graph!

**Phase 14 Summary** (Knowledge Graph Browser UI - Complete):
- ✅ Single-file SPA: index.html (1,224 lines)
- ✅ Dual-server launcher: serve.py (129 lines)
- ✅ Interactive vis.js graph visualization
- ✅ Entity explorer with filtering and pagination
- ✅ Lineage explorer (upstream/downstream)
- ✅ Full-text search with instant results
- ✅ API playground for testing endpoints
- ✅ Demo mode fallback
- ✅ Glassmorphism design with dark mode
- **Outcome**: Beautiful, functional UI for exploring the knowledge graph!
