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

### Phase 16: NL2SQL Pipeline (In Progress)

**Goal**: Build a transparent, intelligent NL2SQL system with confidence scoring and learning capabilities

**Status**: Phase 16.6 Complete ✅ | Phases 16.1-16.5 Planned
**Priority**: High (flagship feature)
**Reference**: See expanded Phase 16 section below and `docs/PHASE_16.6_*.md`

Natural language to SQL pipeline with:
- Two-phase confidence scoring (16.6 - ✅ COMPLETE)
- Context-aware query generation
- Personalized recommendations based on user role and history
- Join path discovery and optimization
- Query explanation and validation
- Democratic synonym learning
- Rich test dataset with 60+ disambiguation scenarios (16.1-16.5 - Planned)

**Current Progress**:
- ✅ Phase 16.6: Two-Phase Confidence Scoring Integration (Complete)
  - 4-component scoring algorithm (Ontology 40%, History 30%, Context 20%, Role 10%)
  - Phase 1 (parse) and Phase 2 (traverse) scoring
  - Neo4j persistence for user preferences and learned synonyms
  - 14 tests passing (8 integration + 6 E2E)
  - Comprehensive documentation (3 docs, ~2,800 lines)

See detailed Phase 16 section below for full NL2SQL pipeline plan.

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

---

## Demo Pages Architecture

The browser UI includes several specialized demo pages that showcase specific platform capabilities. Each demo operates in **hybrid mode** - working with either real API data or hardcoded fallback data.

### Demo Pages Overview

| Demo Page | File | Lines | Purpose |
|-----------|------|-------|---------|
| Main Explorer | `index.html` | 1,224 | Full graph exploration and API playground |
| NL2SQL Demo | `demo-nl2sql.html` | 1,310 | Natural language to SQL conversion |
| Layer Analysis | `demo-layers.html` | 1,400+ | Four-layer architecture visualization |
| Lineage Explorer | `demo-lineage.html` | 600+ | Upstream/downstream lineage traversal |
| Similarity Analysis | `demo-similarity.html` | 1,100+ | Entity similarity and duplicate detection |

### Hybrid Architecture Pattern

All demos follow this pattern:

```javascript
// 1. Check connection on page load
async checkConnection() {
    try {
        const response = await fetch(`${this.apiBase}/health`);
        this.connected = response.ok;
    } catch (e) {
        this.connected = false;  // Fallback to demo mode
    }
}

// 2. Branch logic based on connection status
if (this.connected) {
    await this.callRealAPI();  // Use live data
} else {
    this.loadDemoData();       // Use hardcoded data
}
```

**Benefits**:
- Works offline without backend
- Easy to demo without infrastructure
- Graceful degradation
- Quick prototyping

---

### NL2SQL Demo (demo-nl2sql.html) - ✅ COMPLETE

**Purpose**: Demonstrate natural language to SQL generation using knowledge graph context

**Status**: Fully functional demo with 4-step processing pipeline and real-time graph visualization

**File Details**:
- Location: `browser/demo-nl2sql.html`
- Size: 1,310 lines
- Tech Stack: Alpine.js, vis.js, Tailwind CSS, Prism.js (SQL highlighting), GSAP (animations)

#### Architecture

The demo implements a **4-step NL2SQL pipeline** with animated progress indicators and real-time graph traversal visualization:

```
┌─────────────────────────────────────────────────────────┐
│  User Question: "Top products by revenue this quarter"  │
└───────────────────────┬─────────────────────────────────┘
                        │
                        ▼
┌─────────────────────────────────────────────────────────┐
│  STEP 1: Parse Question (800ms animation)               │
│  ─────────────────────────────────────────────────────  │
│  • extractConceptsFromQuestion()                        │
│  • Keyword matching: includes('revenue'), ('product')   │
│  • Output: Business layer concepts                      │
│    - { name: 'Revenue', type: 'metric', layer: 'business' } │
│    - { name: 'Products', type: 'dimension', layer: 'business' } │
└───────────────────────┬─────────────────────────────────┘
                        │
                        ▼
┌─────────────────────────────────────────────────────────┐
│  STEP 2: Find Tables (1000ms animation)                 │
│  ─────────────────────────────────────────────────────  │
│  • findRelevantTables(concepts)                         │
│  • Maps concepts to physical tables                     │
│  • Output: [dim_products, fact_sales]                   │
└───────────────────────┬─────────────────────────────────┘
                        │
                        ▼
┌─────────────────────────────────────────────────────────┐
│  STEP 3: Resolve Joins (800ms animation)                │
│  ─────────────────────────────────────────────────────  │
│  • resolveJoinPaths(tables)                             │
│  • Discovers join relationships                         │
│  • Output: [{ from: 'dim_products', to: 'fact_sales' }] │
└───────────────────────┬─────────────────────────────────┘
                        │
                        ▼
┌─────────────────────────────────────────────────────────┐
│  STEP 4: Generate SQL (600ms animation)                 │
│  ─────────────────────────────────────────────────────  │
│  • Demo: generateDemoSQL() - Template matching          │
│  • Live: POST /api/v1/context/generate                  │
│  • Output: Complete SQL with JOINs, GROUP BY, ORDER BY  │
└─────────────────────────────────────────────────────────┘
```

#### Visual Components

**1. Step Progress Indicator** (Redesigned - Ring Style)
```
○ ────── ○ ────── ○ ────── ○     (Pending - subtle gray rings)
◉ ══════ ○ ────── ○ ────── ○     (Active - cyan glowing ring)
✓ ══════ ✓ ══════ ✓ ══════ ✓     (Complete - gradient border rings)
```

Features:
- Transparent ring design (no filled squares)
- Gradient borders (green → cyan → purple) for completed steps
- Pulsing glow effect on active step
- Animated connecting lines with gradient fill
- Checkmarks with glow effect

**2. Knowledge Graph Visualization** (vis.js)

Real-time 4-layer hierarchical graph:
```
Business Layer (🟡)  →  Semantic Layer (🟣)  →  Catalog Layer (🟢)  →  Physical Layer (🔵)
    [Revenue]       →   [Revenue Metric]     →    [fact_sales]     →  [analytics.fact_sales]
    [Products]      →   [Products Metric]    →   [dim_products]    → [analytics.dim_products]
```

Layout configuration:
```javascript
layout: {
    hierarchical: {
        enabled: true,
        direction: 'LR',      // Left to right
        sortMethod: 'directed',
        levelSeparation: 200,
        nodeSpacing: 100
    }
}
```

**3. Generated SQL Display**

Syntax-highlighted SQL with Prism.js:
- Copy to clipboard button
- Explanation section with query breakdown
- Performance metrics (parse time, traversal time, nodes visited)

**4. Context Package Viewer**

Tabbed interface showing:
- **Schema Tab**: Tables, columns, relationships
- **Semantic Tab**: Metrics, dimensions, business terms
- **Samples Tab**: Example queries, sample values
- **Full Package Tab**: Complete JSON structure

#### Demo Mode Implementation

**Concept Extraction** (Keyword-based):
```javascript
extractConceptsFromQuestion() {
    const q = this.question.toLowerCase();
    const concepts = [];

    if (q.includes('revenue') || q.includes('sales')) {
        concepts.push({ name: 'Revenue', type: 'metric', layer: 'business' });
    }
    if (q.includes('product')) {
        concepts.push({ name: 'Products', type: 'dimension', layer: 'business' });
    }
    // ... more patterns

    return concepts;
}
```

**Table Discovery** (Pattern matching):
```javascript
findRelevantTables(concepts) {
    if (conceptNames.includes('product') || conceptNames.includes('revenue')) {
        return [
            { name: 'dim_products', schema: 'analytics' },
            { name: 'fact_sales', schema: 'analytics' }
        ];
    }
    // ... more mappings
}
```

**SQL Generation** (Template-based):
```javascript
generateDemoSQL() {
    const q = this.question.toLowerCase();

    if (q.includes('top') && q.includes('product') && q.includes('revenue')) {
        return `SELECT
    p.product_name,
    p.category,
    SUM(s.revenue) as total_revenue,
    COUNT(DISTINCT s.order_id) as order_count
FROM analytics.fact_sales s
JOIN analytics.dim_products p ON s.product_id = p.product_id
JOIN analytics.dim_date d ON s.date_key = d.date_key
WHERE d.fiscal_quarter = CURRENT_QUARTER()
GROUP BY p.product_name, p.category
ORDER BY total_revenue DESC
LIMIT 10;`;
    }
    // 5 more query templates...
}
```

#### Live Mode (API Integration)

When connected to backend, calls:

```http
POST /api/v1/context/generate
Content-Type: application/json

{
  "question": "What are our top-selling products by revenue?",
  "include_schema": true,
  "include_semantic": true,
  "include_samples": true
}
```

Expected response structure:
```json
{
  "generated_sql": "SELECT ...",
  "explanation": "This query joins...",
  "context_package": {
    "schema": { "tables": [...], "relationships": [...] },
    "semantic": { "metrics": [...], "dimensions": [...] },
    "samples": { "queries": [...], "values": {...} }
  }
}
```

#### Context Package Structure

The demo generates a **Google Conversational Analytics** compatible package:

```javascript
{
  schema: {
    tables: [
      {
        name: 'fact_sales',
        schema: 'analytics',
        columns: [
          { name: 'order_id', type: 'STRING', description: '...' },
          { name: 'revenue', type: 'FLOAT64', description: '...' }
        ],
        row_count: 15000000
      }
    ],
    relationships: [
      { from: 'fact_sales.product_id',
        to: 'dim_products.product_id',
        type: 'MANY_TO_ONE' }
    ]
  },
  semantic: {
    metrics: [
      { name: 'Total Revenue',
        expression: 'SUM(revenue)',
        description: '...' }
    ],
    dimensions: [
      { name: 'Product', table: 'dim_products', key: 'product_id' }
    ],
    business_terms: [
      { term: 'revenue', maps_to: 'fact_sales.revenue' }
    ]
  },
  samples: {
    queries: [
      { question: 'Top products', sql: 'SELECT ...' }
    ],
    values: {
      'dim_products.category': ['Electronics', 'Clothing', ...]
    }
  }
}
```

#### Current Limitations (Demo Mode)

| Component | Demo Implementation | Production Need |
|-----------|-------------------|----------------|
| NL Parsing | Keyword matching (`includes()`) | LLM or NLP library |
| Table Discovery | Hardcoded mappings (~7 patterns) | Graph traversal queries |
| Join Resolution | Sequential linking | FK discovery from graph |
| SQL Generation | Template matching (5 templates) | LLM with context injection |
| Confidence | Fixed scores | Probabilistic scoring |

#### Example Questions Supported

1. "What are our top-selling products by revenue this quarter?"
2. "How many customers do we have in each region?"
3. "Show me monthly sales trends for the past year"
4. "How many active users did we have in the last 30 days?"
5. "Customer count by region"

#### Features Implemented

✅ Animated 4-step processing pipeline
✅ Real-time graph visualization (vis.js hierarchical layout)
✅ SQL syntax highlighting (Prism.js)
✅ Context package generation (Google Analytics format)
✅ Copy SQL to clipboard
✅ Download context as JSON
✅ Performance metrics display
✅ Demo/Live mode switching
✅ Autocomplete suggestions
✅ Example question quick-select
✅ Ring-style step indicators (redesigned 2026-01-13)

#### Tech Stack Details

- **Alpine.js**: Reactive state management (~680 lines of JavaScript)
- **vis.js**: Network graph visualization (hierarchical layout)
- **Tailwind CSS**: Styling with glassmorphism effects
- **Prism.js**: SQL syntax highlighting
- **GSAP**: Smooth animations (referenced but not heavily used)

#### Future Enhancements for Production

1. **Real NL Parsing**
   - Integrate LLM (OpenAI, Claude, Gemini)
   - Extract entities, intent, filters
   - Handle ambiguity and clarification questions

2. **Graph-based Discovery**
   - Query knowledge graph for relevant tables
   - Use relationship scores from Discovery Engine
   - Consider data quality, freshness, usage patterns

3. **Smart Join Resolution**
   - Traverse FK relationships in graph
   - Find optimal join paths (shortest, most reliable)
   - Handle multiple join path options

4. **LLM SQL Generation**
   - Use context package to prompt LLM
   - Generate multiple SQL candidates
   - Rank by confidence and validate

5. **Personalization**
   - User role-based context filtering
   - Query history for pattern learning
   - Preferred tables and join paths

6. **Validation & Testing**
   - Dry-run SQL validation
   - Cost estimation (row scans)
   - Result preview before execution

#### Testing Status

- ✅ Manual testing completed
- ✅ All demo queries working
- ✅ Graph visualization functional
- ✅ Step animations working correctly
- ⚠️ No automated tests (pure frontend demo)
- ⚠️ No API endpoint implemented yet

#### API Endpoint TODO

To make this production-ready, implement:

```python
# knowledge_extraction/api/routers/context.py
@router.post("/context/generate")
async def generate_context(
    request: ContextGenerationRequest,
    storage: GraphStorageAdapter = Depends(get_storage)
) -> ContextGenerationResponse:
    """
    Generate context package and SQL for natural language question.

    1. Parse question (NLP/LLM)
    2. Traverse graph to find relevant tables
    3. Extract schema and semantic metadata
    4. Generate SQL using LLM with context
    5. Return with confidence scores
    """
    pass
```

**Summary**: The NL2SQL demo provides a fully functional prototype showcasing the end-to-end vision, with clear path to production implementation once LLM integration and graph-based discovery are added.

---

## Phase 15: Demo App Improvements & New Features

**Status**: Planned
**Priority**: High (discovered during demo testing 2026-01-13)
**Reference**: docs/DEMO_ISSUES.md

This phase consolidates all issues and enhancements discovered during demo testing. The demo apps are crucial for stakeholder presentations and validating the platform's value proposition.

### Task 15.1: Fix Lineage Explorer (High Priority)

**Page**: `demo-lineage.html`
**Status**: Bug - Critical

**Problems Identified**:
1. Graph shows dots but **relationships/edges are not drawn**
2. Tooltips show **"undefined undefined"** - missing name and type
3. **Main/source node appears to be missing** - only related nodes shown
4. Without the source node, edges cannot be drawn properly

**Root Cause Analysis**:
- API returns related nodes but NOT the queried entity itself
- Node properties `name` and `type` not being passed correctly to vis.js
- Edge source/target IDs may not match node IDs

**Required Changes**:

**A. API Changes** (`/lineage/{id}/upstream`, `/lineage/{id}/downstream`):
```python
# Expected response structure
{
  "source_entity": {
    "id": "bigquery:project.dataset.fct_orders",
    "name": "fct_orders",
    "type": "table"
  },
  "upstream": [
    {
      "id": "bigquery:project.dataset.stg_orders",
      "name": "stg_orders",
      "type": "table",
      "relationship": "DEPENDS_ON"
    }
  ],
  "edges": [
    {"from": "source_id", "to": "target_id", "label": "DEPENDS_ON"}
  ]
}
```

**B. Frontend Changes**:
1. Add source node to vis.js dataset before adding related nodes
2. Ensure all nodes have `name` and `type` properties populated
3. Fix edge references to use correct node IDs

**Acceptance Criteria**:
- [ ] Source entity appears as central node in graph
- [ ] All edges are drawn connecting source to related nodes
- [ ] Tooltips show entity name and type (not "undefined undefined")
- [ ] Both upstream and downstream directions work correctly

---

### Task 15.2: NL2SQL Graph Integration Verification (High Priority)

**Page**: `demo-nl2sql.html`
**Status**: Verification Required

**Questions to Verify**:
1. Does NL2SQL actually consume extracted graph information?
2. Is the graph data sent to LLM to construct SQL?
3. Does the query parsing use the graph to understand user intent?

**Expected Behavior**:
- User query should be parsed using graph entities (tables, columns, glossary terms)
- Context package should include relevant graph nodes from Neo4j
- LLM should receive graph context to generate accurate SQL

**Enhancement if Not Implemented**:
- Match user terms to glossary terms in graph
- Identify relevant tables/columns from graph traversal
- Use semantic relationships to disambiguate queries

**Implementation Approach**:
```python
# Context generation flow
1. Parse user query → extract concepts (e.g., "revenue", "customers", "top")
2. Match concepts to glossary terms in Neo4j
3. Traverse APPLIES_TO relationships to find columns
4. Follow HAS_COLUMN ← to find parent tables
5. Rank tables by relevance score
6. Build context package with graph-derived metadata
7. Send to LLM for SQL generation
```

**Acceptance Criteria**:
- [ ] API endpoint queries Neo4j for relevant entities
- [ ] Context package contains entities from extracted graph
- [ ] LLM receives graph-derived schema and semantic info

---

### Task 15.3: Add LLM Statistics to NL2SQL (Medium Priority)

**Page**: `demo-nl2sql.html`
**Status**: Enhancement

**Description**:
The Performance Metrics section should display LLM-related statistics to help users understand the query generation process.

**Required Metrics**:
- **Token Usage**:
  - Input tokens (prompt size)
  - Output tokens (response size)
  - Total tokens consumed
- **Timing**:
  - Time to first token
  - Total generation time
  - Graph traversal time vs LLM time breakdown
- **Model Information**:
  - Model name/ID used (e.g., `gpt-4`, `claude-3-sonnet`)
  - Model provider
  - Temperature/parameters used

**Example Display**:
```
Performance Metrics
├── Graph Traversal: 45ms
├── LLM Generation: 1.2s
│   ├── Model: gpt-4-turbo
│   ├── Input Tokens: 2,450
│   ├── Output Tokens: 180
│   └── Total Tokens: 2,630
└── Total Time: 1.25s
```

**Implementation Notes**:
- API should return LLM metadata in response
- Frontend should display in collapsible metrics panel
- Consider cost estimation based on token usage

**Acceptance Criteria**:
- [ ] API response includes `llm_stats` object
- [ ] Frontend displays token counts and timing
- [ ] Model name and provider shown

---

### Task 15.4: NL2SQL Graph Traversal Explanation & Interactivity (High Priority)

**Page**: `demo-nl2sql.html`
**Status**: Enhancement

**Description**:
The Graph Traversal visualization should explain the actual traversal algorithm used and make nodes interactive.

**A. Algorithm Explanation (Below Graph)**:
Display actual traversal logic used, for example:
```
Traversal Algorithm: Breadth-First Search with Semantic Weighting

Steps Taken:
1. Parsed query → Extracted concepts: ["revenue", "customers", "top"]
2. Matched "revenue" → glossary_term:revenue (confidence: 0.95)
3. Traversed APPLIES_TO → Found 3 linked columns
4. Followed HAS_COLUMN ← to parent tables
5. Ranked tables by relevance score:
   - fct_orders (0.92) - contains revenue metrics
   - dim_customers (0.87) - contains customer data
6. Discovered join path via customer_id foreign key

Nodes Visited: 12 | Edges Traversed: 18 | Max Depth: 4
```

**B. Interactive Nodes**:
- **Hover (Tooltip)**: Limited info
  - Entity name
  - Entity type
  - Relevance score

- **Click (Full Metadata Panel)**: Complete details
  - All properties from Neo4j
  - Connected relationships
  - Why this node was included in traversal
  - Confidence/relevance scores

**Example Node Metadata (on click)**:
```json
{
  "id": "bigquery:project.dataset.fct_orders",
  "type": "table",
  "name": "fct_orders",
  "properties": {
    "row_count": 100000,
    "columns": ["order_id", "customer_id", "revenue"],
    "description": "Fact table for order transactions"
  },
  "traversal_info": {
    "depth": 2,
    "path": ["glossary:revenue", "column:total_revenue", "table:fct_orders"],
    "relevance_score": 0.92,
    "reason": "Contains 'revenue' column matching query concept"
  }
}
```

**Implementation Notes**:
- API must return traversal path with explanation
- Each node in response should include full metadata
- Frontend should use vis.js events for hover/click
- Consider animated step-by-step replay of traversal

**Acceptance Criteria**:
- [ ] Algorithm explanation appears below graph
- [ ] Hover shows tooltip with name/type/score
- [ ] Click opens metadata panel with full details
- [ ] Traversal path is explained step-by-step

---

### Task 15.5: Fix Layers Demo Interactivity (Medium Priority)

**Page**: `demo-layers.html`
**Status**: Bug

**Problems Identified**:
- Clicking "View All" just closes the layer tab
- Clicking on individual terms just closes the tab
- No drill-down or detail view is shown

**Expected Behavior**:
- "View All" should show full list of entities in that layer
- Clicking a term should show entity details
- Should be able to explore relationships from entity

**Root Cause**:
Likely missing click handlers or incorrect element targeting in Alpine.js/JavaScript.

**Required Changes**:
1. Add proper click handlers to entity cards
2. Implement entity detail modal/panel
3. Add "View All" modal showing paginated entity list
4. Connect to API endpoints for data

**Acceptance Criteria**:
- [ ] "View All" shows all entities in a layer
- [ ] Clicking entity shows details modal
- [ ] Entity modal shows properties and relationships
- [ ] Navigation works without closing tabs

---

### Task 15.6: Fix Similarity Demo Issues (Medium Priority)

**Page**: `demo-similarity.html`
**Status**: Bug

**Issue A: Search Suggestions Z-Index**:
- Search suggestions dropdown appears BEHIND other page elements
- Should overlay on top of all content

**Fix**:
```css
.suggestions-dropdown {
    z-index: 1000;
    position: absolute;
}
```

**Issue B: Find Similar Entities Returns No Results**:
- Clicking "Find Similar Entities" doesn't return any results
- Needs verification:
  - Is the API endpoint working?
  - Is there similar entity data in the graph?
  - Are the similarity algorithms implemented?

**Action Required**:
- Test API: `GET /api/v1/similarity/entities/{id}/similar`
- Check if similarity relationships exist in Neo4j
- Verify similarity calculation logic

**Acceptance Criteria**:
- [ ] Suggestions dropdown appears on top of all elements
- [ ] Find Similar Entities returns results for known entities
- [ ] Similarity scores displayed correctly

---

### Task 15.7: Add Graph Explorer Demo Page (Medium Priority)

**Page**: New - `demo-graph-explorer.html`
**Status**: New Feature

**Description**:
Create a dedicated Graph Explorer demo page for interactive graph visualization.

**Proposed Features**:
- Full-screen graph canvas
- Entity type color legend
- Search bar with autocomplete
- Filter checkboxes by entity type
- Node click → show properties panel
- Edge click → show relationship details
- Zoom/pan controls
- Export graph view as image

**Tech Stack**:
- vis.js for graph rendering
- Alpine.js for state management
- Tailwind CSS for styling

**API Endpoints Needed**:
- `GET /api/v1/graph/nodes?type=&limit=` - Get nodes
- `GET /api/v1/graph/neighbors/{id}?depth=` - Get neighborhood
- `GET /api/v1/graph/search?q=` - Search entities

**Acceptance Criteria**:
- [ ] Graph renders with color-coded entity types
- [ ] Search finds and highlights nodes
- [ ] Filters show/hide entity types
- [ ] Click shows node/edge details
- [ ] Zoom and pan work smoothly
- [ ] Can export view as PNG

---

### Task 15.8: Talk to My Data Model - Conversational Q&A (High Priority)

**Page**: New - `demo-chat.html` or `demo-ask.html`
**Status**: New Feature

**Description**:
Create a conversational interface where users can ask any question about their documented data model. The system uses the knowledge graph to answer questions about tables, columns, relationships, lineage, business terms, and data quality.

**Example Questions**:
- "What tables contain customer information?"
- "How is revenue calculated?"
- "What is the lineage of the fct_orders table?"
- "Which columns are marked as PII?"
- "What business terms are related to 'churn'?"
- "Show me all tables that depend on raw_customers"
- "What's the difference between dim_customers and stg_customers?"
- "Which tables have the most relationships?"
- "Explain the data flow from raw to mart layer"
- "What columns should I join on to connect orders and products?"

**Required Components**:

**A. Chat Interface**:
- Clean chat UI with message history
- User input with send button
- Typing indicator while processing
- Markdown rendering for responses
- Code syntax highlighting for SQL/Cypher

**B. Backend Processing**:
1. **Query Understanding**: Parse user question, identify intent
2. **Graph Query**: Generate Cypher to retrieve relevant context
3. **LLM Response**: Send context + question to LLM for natural language answer
4. **Source Attribution**: Show which graph nodes informed the answer

**C. Response Types**:
- Text explanations with entity references
- Mini visualizations (lineage snippets, relationship diagrams)
- Tables for listing results
- Links to explore entities in detail

**API Endpoint**:
```python
POST /api/v1/chat/ask
{
  "question": "What tables contain customer data?",
  "conversation_id": "optional-for-context",
  "include_sources": true
}

Response:
{
  "answer": "There are 3 tables containing customer data:\n\n1. **dim_customers** - Main customer dimension...",
  "sources": [
    {"id": "table:dim_customers", "relevance": 0.95},
    {"id": "table:stg_customers", "relevance": 0.82},
    {"id": "table:raw_customers", "relevance": 0.78}
  ],
  "cypher_used": "MATCH (t:Entity {type: 'table'})...",
  "llm_stats": {
    "model": "gpt-4",
    "tokens": 1250,
    "time_ms": 890
  }
}
```

**Key Differentiator from NL2SQL**:
- NL2SQL: "Generate SQL to answer this business question against the data"
- Talk to Data Model: "Tell me about my data model itself" (metadata questions)

**Implementation Notes**:
- Use RAG pattern: Retrieve from graph → Augment prompt → Generate response
- Cache common questions for performance
- Support follow-up questions with conversation context
- Show confidence scores for answers
- Allow users to upvote/downvote answers for improvement

**Acceptance Criteria**:
- [ ] Chat interface renders with message history
- [ ] Questions about data model return accurate answers
- [ ] Sources are attributed and clickable
- [ ] LLM stats displayed
- [ ] Follow-up questions work with context
- [ ] Markdown and code rendering works

---

### Phase 15 Summary

| Task | Priority | Type | Page | Est. Effort |
|------|----------|------|------|-------------|
| 15.1 | High | Bug Fix | demo-lineage.html | 4 hours |
| 15.2 | High | Verification/Enhancement | demo-nl2sql.html | 8 hours |
| 15.3 | Medium | Enhancement | demo-nl2sql.html | 4 hours |
| 15.4 | High | Enhancement | demo-nl2sql.html | 8 hours |
| 15.5 | Medium | Bug Fix | demo-layers.html | 4 hours |
| 15.6 | Medium | Bug Fix | demo-similarity.html | 4 hours |
| 15.7 | Medium | New Feature | demo-graph-explorer.html | 12 hours |
| 15.8 | High | New Feature | demo-chat.html | 24 hours |

**Total Estimated Effort**: ~68 hours (~2 weeks)

**Dependencies**:
- Tasks 15.2-15.4 require LLM integration (OpenAI or Claude API)
- Task 15.8 requires LLM integration + RAG implementation
- All tasks require API endpoints to be functional

**Testing Strategy**:
- Manual testing for all frontend changes
- API endpoint testing with Postman/curl
- Integration tests for graph queries
- E2E tests with Playwright (optional)

---

*Phase 15 added: 2026-01-13*
*Reference: docs/DEMO_ISSUES.md*

---

## Phase 16: Rich Test Dataset & Ontology

**Goal**: Create the most comprehensive NL2SQL disambiguation test dataset focused on maximum ambiguity richness

**Status**: Specification Complete → Ready for Implementation
**Priority**: High (critical for robust NL2SQL validation)
**Reference**: `docs/tdd/PHASE_16_RICH_TEST_DATASET_SPEC.md` (comprehensive 1000+ line spec)

**Core Philosophy**: *"Ambiguity is the feature, not the bug"* - Test the system's ability to clarify, remember preferences, and adapt to user context.

### Key Design Decisions (From Requirements Interview)

| Decision Area | Choice |
|---------------|--------|
| **Memory Strategy** | Query pattern context with intelligent expiration |
| **Multi-ambiguity** | Best guess with 60% confidence threshold + user refinement |
| **Role Defaults** | 4 departments (Finance/Sales/Product/Ops) with transparent defaults |
| **Schema Drift** | Fail fast with clear error messages (ontology is ground truth) |
| **Synonyms** | Stemming/lemmatization + LLM semantic matching |
| **Test Realism** | Realistic SaaS company (Stripe/Shopify-like) |
| **Cross-Domain** | Graph-based path discovery with FK analysis |
| **Success Metric** | **Ambiguity richness** (60+ disambiguation scenarios) |

### Implementation Phases

#### 16.1 Glossary & Ontology (15 hours)
- [ ] Define 30 ambiguous terms across 5 domains
  - Financial (8): revenue, cost, margin, growth, profit, burn, bookings, payment
  - Customer (7): customer, active, churn, retention, LTV, segment, new
  - Product (5): product, usage, adoption, engagement, conversion
  - Temporal (5): quarter, month, year, last, current
  - Operational (5): ticket, response time, satisfaction, volume, trend
- [ ] Create 100+ synonym mappings (explicit, abbreviations, jargon, LLM)
- [ ] Build 3+ level hierarchy structure
- [ ] Define role-based defaults for 4 departments

#### 16.2 dbt Test Project: "ModernSaaS Analytics" (18 hours)
- [ ] 15 staging models (source-aligned: Stripe, Salesforce, Segment, Zendesk)
- [ ] 12 intermediate models (business logic layer)
- [ ] 23 mart models (business-ready facts and dimensions)
- [ ] Type 2 SCDs for customer attributes (historical queries)
- [ ] 6+ hop lineage chains (raw → recognition)
- [ ] Non-obvious naming patterns to test semantic resolution

#### 16.3 Test Scenarios (12 hours)
- [ ] 20 disambiguation scenarios (multi-term ambiguity, confidence scoring)
- [ ] 15 synonym resolution tests (stemming, jargon, LLM semantic)
- [ ] 10 role-based tests (dept defaults, cross-functional warnings)
- [ ] 10 preference memory tests (storage, expiration, confidence decay)
- [ ] 5 Type 2 SCD temporal tests (point-in-time queries)

#### 16.4 Confidence Scoring Implementation (8 hours)
- [ ] Implement 4-component scoring algorithm:
  - Ontology match (40% weight)
  - User history (30% weight)
  - Contextual fit (20% weight)
  - Role default (10% weight)
- [ ] Integrate LLM semantic similarity
- [ ] Validate 60% confidence threshold behavior

#### 16.5 Integration & Testing (7 hours)
- [ ] Wire up to NL2SQL parse endpoint
- [ ] Implement preference storage and expiration logic
- [ ] End-to-end testing with all scenarios
- [ ] Documentation and examples

**Deliverables**:
- `tests/fixtures/ontology/` - 30 terms, 100+ synonyms, role defaults
- `tests/fixtures/test_scenarios/` - 60+ test scenarios
- `tests/fixtures/dbt/modern_saas_analytics/` - 50+ model dbt project
- Confidence scoring framework
- Preference management system
- Test execution framework

**Estimated Effort**: 60 hours (updated from 30-40 due to expanded scope)

**Success Criteria**:
✓ 30 ambiguous terms with 2+ interpretations each
✓ 100+ synonym mappings across all layers
✓ 60+ test scenarios passing
✓ 50+ dbt models with 6+ hop lineage
✓ Confidence scoring achieving 60% threshold accuracy
✓ Role-based defaults for 4 departments
✓ Preference memory with expiration working

**Next Steps**: Begin Phase 1 (Glossary & Ontology) - 15 hours

---

## Phase 17: Talk to My Data - Conversational Interface (Extended)

**Goal**: Build conversational AI interface for business users to explore data

**Status**: Requirements gathering phase
**Priority**: High (flagship feature)
**Reference**: `docs/tdd/TALK_TO_MY_DATA_TDD.md`

> **Note**: Task 15.8 covers the basic "Talk to My Data Model" feature. Phase 17 extends this with multi-turn conversations, memory, and proactive intelligence as detailed in the TDD.

### 17.1 Core Capabilities

- **Multi-turn Conversations**: Context-aware dialogue about data
- **Memory & Personalization**: Remember preferences, learn from corrections
- **Proactive Intelligence**: Surface anomalies, suggest insights
- **Data Actions**: Create reports, set alerts, export data

### 17.2 Key Components

- [ ] Conversation Manager (multi-turn orchestration)
- [ ] Context Builder (comprehensive context assembly)
- [ ] Response Generator (natural language + visualizations)
- [ ] Memory Store (session + user + organizational memory)
- [ ] Insight Suggester (proactive recommendations)

### 17.3 Interface Types

- Chat interface with cards and visualizations
- Suggested follow-up questions
- Inline charts and data summaries
- Action buttons (drill-down, export, alert)

### 17.4 Memory Architecture

```
Session Memory     → Current conversation context
User Memory        → Preferences, corrections, vocabulary
Organizational     → Team patterns, shared insights
```

### 17.5 Interview Questions (Requirements Gathering)

1. What types of questions should users be able to ask?
2. How much context should persist between sessions?
3. Should the system suggest follow-up questions?
4. What visualizations should be supported inline?
5. Should users be able to save/share conversations?
6. What actions beyond Q&A should be supported?
7. How should corrections/feedback be handled?
8. What's the acceptable response latency?
9. Should there be different modes (exploration vs reporting)?
10. How should ambiguity be handled in multi-turn context?
11. What proactive insights should be surfaced?
12. Should there be role-based customization?
13. What integrations are needed (Slack, email, etc.)?

**Estimated Effort**: TBD after requirements interview

---

## Phase 16 (Expanded): NL2SQL Pipeline - Complete Technical Design

**Goal**: Build a transparent, intelligent NL2SQL system that truly understands the data model and learns over time

**Overall Status**: Phase 16.6 Complete ✅ | Phases 16.1-16.5 & 16.7+ Planned
**Architecture**: Separate microservice (nl2sql_service) calling Graph API
**LLM**: Google Gemini via GCP ADC

### Core Principles
- **Full Transparency**: Every step visible (parsing → traversal → LLM prompts → SQL)
- **Intelligence First**: Understand business context, not just match keywords
- **Learning System**: Improves with every query via behavioral graph
- **Governance**: Only query documented entities (graph-only)

### Implementation Sub-Phases

#### 16.1 Glossary & Ontology ✅ COMPLETE
**Status**: ✅ COMPLETE (2026-01-14)
**Deliverables**:
- ✅ 30 ambiguous business terms across 5 categories (Financial, Customer, Product, Temporal, Operational)
- ✅ 120+ synonym mappings across 5 layers (exact, stemming, abbreviations, jargon, LLM semantic)
- ✅ 6 hierarchical structures with 3-5 levels each (temporal, customer, product, geography, organizational, financial)
- ✅ Role-based defaults for 4 departments (Finance, Sales, Product, Operations)
- ✅ 39 comprehensive unit tests (100% passing)
- ✅ Complete documentation: `docs/PHASE_16.1_README.md`

**Test Fixtures**:
- `tests/fixtures/ontology/glossary_terms.json` (~1,500 lines)
- `tests/fixtures/ontology/synonym_mappings.json` (~400 lines)
- `tests/fixtures/ontology/role_defaults.json` (~475 lines)
- `tests/fixtures/ontology/hierarchy.json` (~536 lines)
- `tests/unit/test_ontology_fixtures.py` (~450 lines)

#### 16.2 dbt Test Project: "ModernSaaS Analytics" ✅ COMPLETE
**Status**: ✅ COMPLETE (2026-01-14)
**Deliverables**:
- ✅ 15 staging models (source-aligned: Stripe, Salesforce, Segment, Zendesk)
- ✅ 12 intermediate models (business logic layer: customers, finance, product, support)
- ✅ 23 mart models (business-ready facts and dimensions)
- ✅ Type 2 SCD implementation for dim_customers (historical tracking)
- ✅ 7-hop lineage chains (raw → staging → intermediate → mart → recognition)
- ✅ Non-obvious naming patterns for semantic resolution testing
- ✅ Comprehensive sources.yml with all 4 data sources
- ✅ Complete documentation: `tests/fixtures/dbt/modern_saas_analytics/README.md`

**Project Structure**:
- `tests/fixtures/dbt/modern_saas_analytics/` (50+ models)
  - Staging: 15 models (CRM, Billing, Product, Support)
  - Intermediate: 12 models (Business logic transformations)
  - Marts: 23 models (Core dimensions + departmental facts)

#### 16.3 Test Scenarios ✅ COMPLETE
**Status**: ✅ COMPLETE (2026-01-14)
**Deliverables**:
- ✅ 20 disambiguation scenarios (multi-term ambiguity, confidence scoring)
- ✅ 15 synonym resolution tests (5-layer matching: exact, stemming, abbreviations, jargon, LLM semantic)
- ✅ 10 role-based tests (4 departments: Finance, Sales, Product, Operations)
- ✅ 10 preference memory tests (storage, expiration, confidence decay, invalidation triggers)
- ✅ 10 cross-domain join tests (graph-based path discovery, multi-hop joins, ambiguous paths)
- ✅ 5 Type 2 SCD temporal tests (point-in-time queries, historical attribution, temporal joins)
- ✅ 46 comprehensive unit tests (100% passing)
- ✅ Complete integration with Phase 16.1 (Glossary & Ontology) and Phase 16.2 (dbt Test Project)

**Project Structure**:
- `tests/fixtures/test_scenarios/` (6 JSON fixtures, ~2,400 lines)
  - `disambiguation_scenarios.json` (20 tests)
  - `synonym_resolution_tests.json` (15 tests)
  - `role_based_tests.json` (10 tests)
  - `preference_memory_tests.json` (10 tests)
  - `cross_domain_join_tests.json` (10 tests)
  - `type2_scd_temporal_tests.json` (5 tests)
- `tests/unit/test_scenario_fixtures.py` (46 tests, 514 lines)
- `docs/PHASE_16.3_README.md` (comprehensive summary, ~600 lines)

#### 16.4 Confidence Scoring Foundation (Planned - 8 hours)
- [ ] Implement 4-component scoring algorithm
- [ ] Integrate LLM semantic similarity
- [ ] Validate 60% confidence threshold behavior
- [ ] Create test fixtures

#### 16.5 Integration & Testing (Planned - 7 hours)
- [ ] Wire up to NL2SQL parse endpoint
- [ ] Implement preference storage and expiration logic
- [ ] End-to-end testing with all scenarios
- [ ] Documentation and examples

#### 16.6 Two-Phase Confidence Scoring Integration ✅ COMPLETE
**Status**: ✅ COMPLETE (2026-01-14)
**Deliverables**:
- ✅ Two-phase scoring architecture (Phase 1: parse, Phase 2: traverse)
- ✅ 4-component algorithm: Ontology (40%), History (30%), Context (20%), Role (10%)
- ✅ Neo4j persistence for UserPreference and LearnedSynonym entities
- ✅ Democratic synonym learning (confidence increases with user confirmations)
- ✅ Decision change tracking between phases
- ✅ 8 integration tests + 6 E2E tests (all passing)
- ✅ 3 comprehensive documentation files:
  - `docs/PHASE_16.6_CONFIDENCE_SCORING.md` (~1,500 lines)
  - `docs/PHASE_16.6_TESTING_GUIDE.md` (~800 lines)
  - `docs/PHASE_16.6_README.md` (~540 lines)

**Implementation Details**:
- Phase 1 scoring in `nl2sql_service/api/routers/parse.py` (fast check without table context)
- Phase 2 scoring in `nl2sql_service/api/routers/traverse.py` (refined with full context)
- Behavioral store in `nl2sql_service/memory/behavioral_store.py`
- Integration tests: `tests/integration/test_two_phase_confidence.py`
- E2E tests: `tests/e2e/test_nl2sql_pipeline_confidence.py`

**Test Results**:
- 14/14 tests passing (100%)
- ~3.5 seconds total execution time
- Coverage: Comprehensive

**Key Features Delivered**:
1. Context-aware scoring that improves after graph traversal
2. User preference learning with Neo4j persistence
3. Synonym learning from user clarifications (democratic approach)
4. Confidence threshold (0.60) for clarification requests
5. Full audit trail and transparency

#### 16.7 LLM Semantic Matching (Planned - Optional)
- [ ] Hybrid strategy: When to invoke LLM
- [ ] Gemini-based semantic matching
- [ ] Caching of LLM results
- [ ] Configurable enable/disable flag

#### 16.8 Context Generation (Planned)
- [ ] Orchestrate 7-step context generation
- [ ] Semantic-first hybrid traversal
- [ ] Context packaging for LLM

#### 16.9 SQL Generation (Planned)
- [ ] Multi-turn generation (draft → critique → refine)
- [ ] BigQuery dry-run validation
- [ ] Execution plan analysis

#### 16.10 Full Pipeline Integration (Planned)
- [ ] 5 pipeline endpoints (parse, traverse, context, generate, validate)
- [ ] Session & memory manager
- [ ] Clarification handling
- [ ] Feedback collection

### Phase 16 Success Criteria

**Phase 16.6 (Complete)**:
- ✅ Two-phase confidence scoring working
- ✅ 4-component algorithm implemented
- ✅ Neo4j persistence functional
- ✅ All tests passing (14/14)
- ✅ Comprehensive documentation

**Phase 16.1-16.5 (Planned)**:
- [ ] 30 ambiguous terms with 2+ interpretations each
- [ ] 100+ synonym mappings across all layers
- [ ] 60+ test scenarios passing
- [ ] 50+ dbt models with 6+ hop lineage
- [ ] Confidence scoring achieving 60% threshold accuracy
- [ ] Role-based defaults for 4 departments
- [ ] Preference memory with expiration working

**Full Phase 16 (Future)**:
- [ ] Complete NL2SQL pipeline operational
- [ ] >80% query understanding accuracy
- [ ] Sub-30 second response time
- [ ] Democratic learning showing measurable improvement

**Estimated Total Effort**: 60 hours (Phases 16.1-16.5) + Phase 16.6 complete + TBD for 16.7-16.10

---

## Phase 18: Security & Quality Improvements (Extractor Remediation)

**Goal**: Address security vulnerabilities and improve test coverage for all extractors

**Status**: Specification Complete → Ready for Implementation
**Priority**: High (blocks production deployment)
**Reference**: `docs/REMEDIATION_PLAN.md` (comprehensive 2,000+ line plan)

**Context**: Security audit identified 6 CRITICAL vulnerabilities and test coverage gaps in BigQuery, dbt, and Dataform extractors.

### Implementation Sub-Phases

#### 18.1 Phase 1: CRITICAL Security Fixes (Days 1-3, 24 hours)
**Goal**: Fix all security vulnerabilities blocking production deployment

**BigQuery Extractor**:
- [ ] BQ-CRIT-001: Path traversal in credentials (2h)
- [ ] BQ-CRIT-002: SQL injection via regex (view parsing) → Migrate to sqlglot (6h)
- [ ] BQ-CRIT-003: Regex injection in dataset filtering (3h)
- [ ] BQ-HIGH-001: Missing retry logic (3h)

**dbt Extractor**:
- [ ] DBT-CRIT-001: Path traversal vulnerability (3h)
- [ ] DBT-HIGH-001: File size limits (2h)

**Dataform Extractor**:
- [ ] DF-CRIT-001: Disable Git parsing permanently (1h)
- [ ] DF-CRIT-002: Service account security (2h)
- [ ] DF-HIGH-001: API retry logic (3h)

**Security Test Suite**:
- [ ] Create `tests/security/` with 20+ security tests (4h)

#### 18.2 Phase 2: Test Coverage & Features (Days 4-7, 41 hours)
**Goal**: Increase test coverage to >80% and implement missing TDD features

**BigQuery**:
- [ ] Integration tests with real BigQuery (4h)
- [ ] Performance tests (1000 tables benchmark) (2h)
- [ ] Edge case tests (2h)
- [ ] Foreign key detection feature (8h)

**dbt**:
- [ ] Manifest v4 and v11 fixtures (4h)
- [ ] Circular dependency detection (2h)

**Dataform**:
- [ ] All API methods tests (4h)
- [ ] Full extraction workflow integration test (4h)
- [ ] Error scenarios (2h)
- [ ] Containment relationships feature (4h)

**Documentation**:
- [ ] Security documentation (2h)
- [ ] Test coverage reports (1h)
- [ ] Configuration guides (2h)

#### 18.3 Phase 3: Quality Improvements (Days 8-10, 30 hours)
**Goal**: Code quality, maintainability, observability

**Code Quality**:
- [ ] Extract magic numbers to constants (2h)
- [ ] Reduce code duplication (4h)
- [ ] Fix type hints (3h)
- [ ] Add architectural diagrams (1h)

**Performance**:
- [ ] BigQuery batching optimization (3h)
- [ ] dbt streaming improvements (2h)
- [ ] Dataform entity cache optimization (2h)
- [ ] Performance profiling (1h)

**Observability**:
- [ ] Structured logging improvements (4h)
- [ ] Metrics collection (3h)
- [ ] Health checks (1h)

**Error Handling**:
- [ ] Standardize exception handling (2h)
- [ ] Add circuit breakers (2h)

### Phase 18 Success Criteria

**Phase 1 (CRITICAL)**:
- [ ] All 6 CRITICAL security issues fixed
- [ ] 20+ security tests passing
- [ ] No high-severity vulnerabilities (verified with bandit)
- [ ] Security documentation updated

**Phase 2 (HIGH)**:
- [ ] Test coverage >80% for all extractors
- [ ] Integration tests passing
- [ ] Performance tests passing (meet TDD targets)
- [ ] Missing TDD features implemented

**Phase 3 (MEDIUM)**:
- [ ] Code quality score >85%
- [ ] mypy strict mode passing
- [ ] Observability features working
- [ ] Performance optimized

**Estimated Effort**: 95-120 hours (12-15 days focused development)

**Timeline**:
- Week 1: Critical security fixes
- Week 2: Test coverage & features
- Week 3: Quality & polish (optional)

---

## Updated Timeline Overview

```
Phase 1-14:  Foundation & Core Platform            [✅ COMPLETE]
Phase 15:    Demo App Improvements                 [In Progress - 68 hours total]
Phase 16:    NL2SQL Pipeline                       [In Progress]
  - 16.1-16.5: Rich Test Dataset & Ontology        [Planned - 60 hours]
  - 16.6: Two-Phase Confidence Scoring             [✅ COMPLETE - 2026-01-14]
  - 16.7-16.10: Full Pipeline                      [Planned - TBD]
Phase 17:    Talk to My Data (Extended)            [Planned - TBD after interview]
Phase 18:    Security & Quality Improvements       [Planned - 95-120 hours]
```

### Current Status Summary

**Completed Phases**: 1-14, 16.6 ✅
**Active Development**: Phase 15 (Demo improvements), Phase 16 (NL2SQL pipeline)
**Next Priority**:
- Option A: Continue Phase 16 (16.1-16.5: Rich Test Dataset)
- Option B: Phase 18 (Security fixes - blocks production)
- Option C: Complete Phase 15 tasks

**Platform Maturity**:
- Core Platform: ✅ Production-ready
- Extractors: ⚠️ Security fixes needed (Phase 18)
- NL2SQL: 🚧 In progress (Phase 16.6 complete, 16.1-16.5 & 16.7+ planned)
- Browser UI: ✅ Complete
- Documentation: ✅ Comprehensive

---

## Consolidated Plan Index

**Main Plans**:
- Phases 1-14: Core platform implementation (COMPLETE)
- Phase 15: Demo improvements (In Progress)
- Phase 16: NL2SQL Pipeline (In Progress - 16.6 Complete)
- Phase 17: Talk to My Data (Planned)
- Phase 18: Security & Quality (Planned - from REMEDIATION_PLAN.md)

**Key Documentation**:
- Phase 16.6: `docs/PHASE_16.6_*.md` (3 documents, ~2,800 lines)
- Security Plan: `docs/REMEDIATION_PLAN.md` (2,000+ lines)
- TDDs: `docs/tdd/*.md` (various phases)

**References**:
- Architecture: `knowledge_extraction_architecture.md`
- Plugin Guide: `plugin_development_guide.md`
- API Spec: `graph_exploration_api.md`
- Challenges: `challenges.md`
- Technical Design: `technical_design.md`

---

*Document created: 2026-01-07*
*Last updated: 2026-01-14*
*Phase 16.6 completed: 2026-01-14*
*Consolidated all plans: 2026-01-14*
