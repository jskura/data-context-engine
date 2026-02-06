# ContextEngine File Purposes

This document catalogs all key files in the ContextEngine project and their purposes.

## Root Directory Files

### Documentation Files

| File | Purpose |
|------|---------|
| `README.md` | Project overview, quick start, and main documentation entry point |
| `CLAUDE.md` | Instructions for Claude Code when working with this repository |
| `FILE_PURPOSES.md` | This file - catalog of all files and their purposes |
| `IMPLEMENTATION_PLAN.md` | Phased implementation roadmap |
| `DIRECTORY_STRUCTURE.md` | Project directory structure documentation |

### Configuration Files

| File | Purpose |
|------|---------|
| `.gitignore` | Git ignore patterns (virtual environments, Python cache, secrets) |
| `.env.test` | Environment variables for testing (not committed) |
| `.env.test.example` | Example environment variables template |
| `pyproject.toml` | Python project metadata and build configuration |
| `setup.py` | Package installation configuration |
| `requirements.txt` | Python dependencies |
| `pytest.ini` | pytest configuration (markers, test discovery) |

## Source Code (`context_engine/`)

### Core Components

| File | Purpose |
|------|---------|
| `__init__.py` | Package initialization |
| `core/__init__.py` | Core module initialization |
| `core/plugin_manager.py` | Plugin discovery, loading, and orchestration |
| `core/entity.py` | Entity data model (Dataset, Table, Column, etc.) |
| `core/relationship.py` | Relationship data model (lineage, dependencies) |

### Extractors (`extractors/`)

| File | Purpose |
|------|---------|
| `__init__.py` | Extractors module initialization |
| `base.py` | Base extractor interface (ABC) |
| `bigquery/__init__.py` | BigQuery extractor module initialization |
| `bigquery/extractor.py` | BigQuery metadata extractor implementation |
| `bigquery/client_wrapper.py` | BigQuery client wrapper for testing |
| `dbt/__init__.py` | dbt extractor module initialization |
| `dbt/extractor.py` | dbt metadata extractor implementation |
| `dbt/manifest_parser.py` | dbt manifest.json parser |
| `dbt/catalog_parser.py` | dbt catalog.json parser |
| `dataplex/__init__.py` | Dataplex extractor module initialization |
| `dataplex/extractor.py` | Dataplex Catalog extractor implementation |

### Storage (`storage/`)

| File | Purpose |
|------|---------|
| `__init__.py` | Storage module initialization |
| `base.py` | Base storage interface (ABC) |
| `neo4j_storage.py` | Neo4j graph database storage implementation |

## Configuration (`config/`)

| File | Purpose |
|------|---------|
| `README.md` | Configuration documentation and best practices |
| `test_config.yaml` | Test-specific configuration for E2E tests |

## Scripts (`scripts/`)

| File | Purpose |
|------|---------|
| `README.md` | Scripts documentation |
| `setup_test_data.py` | Create and manage BigQuery test data (idempotent) |

## Documentation (`docs/`)

### Main Documentation

| File | Purpose |
|------|---------|
| `README.md` | Documentation overview and navigation guide |

### Architecture Decision Records (`docs/adr/`)

| File | Purpose |
|------|---------|
| `README.md` | ADR concept, format, and workflow |
| `template.md` | ADR template for new decisions |
| `ADR-002-dataplex-catalog-extractor-architecture.md` | Dataplex extractor architecture decision |
| `ADR-003-dataplex-asset-organization-strategy.md` | Dataplex asset organization decision |
| `ADR-004-dataplex-to-bigquery-entity-mapping.md` | Dataplex-BigQuery mapping decision |
| `ADR-005-dataplex-metadata-extraction-scope.md` | Dataplex metadata scope decision |
| `ADR-006-hybrid-gcp-testing-approach.md` | Hybrid GCP testing strategy (real + mocks) |
| `ADR-007-testdatamanager-pattern.md` | TestDataManager pattern for test data |
| `ADR-008-custom-dbt-test-project.md` | Custom dbt test project decision |
| `ADR-009-transaction-based-test-isolation.md` | Test isolation strategy (fixture cleanup) |
| `ADR-010-pytest-fixture-architecture.md` | Hierarchical pytest fixture design |

### Technical Design Documents (`docs/tdd/`)

| File | Purpose |
|------|---------|
| `README.md` | TDD concept and guidelines |
| `E2E_TESTING_TDD.md` | Phase 10 E2E testing specification (11,000+ lines) |
| `E2E_TESTING_CRITICAL_ANALYSIS.md` | Risk analysis for E2E testing (5,000+ lines) |

## Tests (`tests/`)

### Test Organization

| File | Purpose |
|------|---------|
| `README.md` | Test organization, philosophy, and execution guide |
| `__init__.py` | Tests package initialization |
| `conftest.py` | Root-level pytest configuration and fixtures |

### Unit Tests (`tests/unit/`)

| File | Purpose |
|------|---------|
| `test_bigquery_extractor.py` | BigQuery extractor unit tests |
| `test_dbt_extractor.py` | dbt extractor unit tests |
| `test_dataplex_extractor.py` | Dataplex extractor unit tests |
| `test_neo4j_storage.py` | Neo4j storage unit tests |
| `test_entity.py` | Entity model unit tests |
| `test_relationship.py` | Relationship model unit tests |

### Integration Tests (`tests/integration/`)

| File | Purpose |
|------|---------|
| `test_extractor_storage_integration.py` | Extractor to storage integration tests |
| `test_plugin_manager_integration.py` | Plugin manager integration tests |

### API Tests (`tests/api/`)

| File | Purpose |
|------|---------|
| `test_graph_api.py` | Graph API endpoint tests |
| `test_query_api.py` | Query API endpoint tests |

### End-to-End Tests (`tests/e2e/`)

| File | Purpose |
|------|---------|
| `README.md` | Comprehensive E2E testing guide (350+ lines) |
| `conftest.py` | E2E test fixtures and configuration |
| `test_bigquery_extraction.py` | BigQuery extraction E2E tests |
| `test_dbt_extraction.py` | dbt extraction E2E tests |
| `test_dataplex_extraction.py` | Dataplex extraction E2E tests |
| `test_plugin_manager.py` | PluginManager E2E tests |
| `test_full_workflow.py` | Complete extraction workflow tests |

### Test Fixtures (`tests/fixtures/`)

| File | Purpose |
|------|---------|
| `README.md` | Fixtures documentation and design principles |
| `__init__.py` | Fixtures package initialization |
| `lineage_fixtures.py` | Shared lineage test data |

#### dbt Fixtures (`tests/fixtures/dbt/`)

| File | Purpose |
|------|---------|
| `README.md` | dbt fixtures documentation |
| `test_project/README.md` | dbt test project documentation (350+ lines) |
| `test_project/dbt_project.yml` | dbt project configuration |
| `test_project/profiles.yml` | BigQuery connection profile |
| `test_project/models/sources.yml` | Source definitions (BigQuery tables) |
| `test_project/models/staging/stg_customers.sql` | Customers staging model |
| `test_project/models/staging/stg_orders.sql` | Orders staging model |
| `test_project/models/staging/stg_products.sql` | Products staging model |
| `test_project/models/staging/_staging.yml` | Staging model documentation and tests |
| `test_project/models/marts/customer_metrics.sql` | Customer metrics mart model |
| `test_project/models/marts/order_summary.sql` | Order summary mart model |
| `test_project/models/marts/_marts.yml` | Mart model documentation and tests |
| `test_project/target/manifest.json` | Generated dbt project graph (gitignored) |
| `test_project/target/catalog.json` | Generated column metadata (gitignored) |

#### Dataform Fixtures (`tests/fixtures/dataform/`)

| File | Purpose |
|------|---------|
| (To be implemented) | Dataform test fixtures |

#### Dataplex Fixtures (`tests/fixtures/dataplex/`)

| File | Purpose |
|------|---------|
| `mock_responses.py` | Mock Dataplex API responses |
| `sample_catalog.py` | Sample catalog entries |

## File Purpose Categories

### 1. Configuration and Setup

Files that configure the project environment:
- `.gitignore`, `.env.test.example`
- `pyproject.toml`, `setup.py`, `requirements.txt`
- `pytest.ini`
- `config/test_config.yaml`
- `dbt_project.yml`, `profiles.yml`

### 2. Documentation

Files that document the project:
- All `README.md` files (13 total)
- `CLAUDE.md`, `FILE_PURPOSES.md`
- `IMPLEMENTATION_PLAN.md`, `DIRECTORY_STRUCTURE.md`
- ADRs (10 files)
- TDDs (2 files)

### 3. Core Implementation

Files that implement core functionality:
- `context_engine/core/` (plugin system, data models)
- `context_engine/extractors/` (metadata extractors)
- `context_engine/storage/` (graph storage)

### 4. Testing Infrastructure

Files that support testing:
- `tests/conftest.py` (root fixtures)
- `tests/e2e/conftest.py` (E2E fixtures)
- `tests/fixtures/` (test data and projects)
- `demo/scripts/setup_test_data.py` (test data creation)

### 5. Test Implementation

Files that implement tests:
- `tests/unit/test_*.py` (unit tests)
- `tests/integration/test_*.py` (integration tests)
- `tests/e2e/test_*.py` (E2E tests)

### 6. Test Data and Fixtures

Files that provide test data:
- `tests/fixtures/lineage_fixtures.py`
- `tests/fixtures/dbt/test_project/` (dbt models)
- `tests/fixtures/dataplex/` (mock data)

## File Organization Principles

### Naming Conventions

**Python Modules**:
- `__init__.py` - Package initialization
- `module_name.py` - Implementation
- `test_module_name.py` - Tests

**Documentation**:
- `README.md` - Directory documentation
- `ADR-NNN-descriptive-title.md` - Architecture decisions
- `UPPERCASE.md` - Root-level documentation

**Configuration**:
- `.env.test` - Environment variables
- `config_name.yaml` - YAML configuration
- `project_name.yml` - Project configuration (dbt)

### Directory Structure

```
ContextEngine/
├── Root Documentation (README, CLAUDE, etc.)
├── config/ (Configuration files)
├── context_engine/ (Source code)
│   ├── core/ (Core components)
│   ├── extractors/ (Plugin extractors)
│   └── storage/ (Storage backends)
├── docs/ (Documentation)
│   ├── adr/ (Architecture decisions)
│   └── tdd/ (Technical designs)
├── scripts/ (Utility scripts)
└── tests/ (All tests)
    ├── unit/ (Unit tests)
    ├── integration/ (Integration tests)
    ├── api/ (API tests)
    ├── e2e/ (End-to-end tests)
    └── fixtures/ (Test fixtures and data)
```

## Key Files by Phase

### Phase 9: Dataplex Catalog Extractor

**Implementation**:
- `context_engine/extractors/dataplex/extractor.py`

**Documentation**:
- `docs/adr/ADR-002.md` through `ADR-005.md`

**Tests**:
- `tests/unit/test_dataplex_extractor.py`
- `tests/e2e/test_dataplex_extraction.py`

### Phase 10: End-to-End Testing

**Infrastructure**:
- `tests/e2e/conftest.py` (fixtures)
- `demo/scripts/setup_test_data.py` (test data)
- `tests/fixtures/dbt/test_project/` (dbt test project)
- `config/test_config.yaml` (test configuration)

**Tests**:
- `tests/e2e/test_bigquery_extraction.py`
- `tests/e2e/test_dbt_extraction.py`
- `tests/e2e/test_dataplex_extraction.py`
- `tests/e2e/test_plugin_manager.py`
- `tests/e2e/test_full_workflow.py`

**Documentation**:
- `docs/tdd/E2E_TESTING_TDD.md` (specification)
- `docs/tdd/E2E_TESTING_CRITICAL_ANALYSIS.md` (risk analysis)
- `docs/adr/ADR-006.md` through `ADR-010.md` (decisions)
- `tests/e2e/README.md` (testing guide)
- `tests/fixtures/dbt/test_project/README.md` (dbt project)
- All directory READMEs (8 files)

## File Counts

### By Type

| Type | Count | Examples |
|------|-------|----------|
| **Python Source** | ~30 | Extractors, storage, core |
| **Python Tests** | ~50+ | Unit, integration, E2E |
| **README Files** | 13 | Documentation guides |
| **ADRs** | 10 | Architecture decisions |
| **TDDs** | 2 | Technical designs |
| **Config Files** | ~10 | YAML, env, pytest |
| **dbt Models** | 5 | Staging + marts |

### By Phase

| Phase | Files Created | Lines of Code |
|-------|---------------|---------------|
| **Phase 9** | ~10 | ~2,000 |
| **Phase 10** | ~70 | ~15,000+ |

### Documentation Statistics

| Category | Files | Total Lines |
|----------|-------|-------------|
| **ADRs** | 10 | ~20,000 |
| **TDDs** | 2 | ~16,000 |
| **READMEs** | 13 | ~8,000 |
| **Other Docs** | 3 | ~1,000 |
| **Total** | 28 | ~45,000 |

## Finding Files

### By Purpose

**Need to understand a decision?** → `docs/adr/`

**Need to implement a feature?** → `docs/tdd/`

**Need to understand directory structure?** → `README.md` files

**Need to configure the system?** → `config/`

**Need to run tests?** → `tests/`

**Need to setup test data?** → `demo/scripts/setup_test_data.py`

### By Feature

**BigQuery Extraction**:
- Implementation: `context_engine/extractors/bigquery/`
- Tests: `tests/e2e/test_bigquery_extraction.py`
- Test Data: `demo/scripts/setup_test_data.py`
- Documentation: `tests/e2e/README.md`

**dbt Extraction**:
- Implementation: `context_engine/extractors/dbt/`
- Tests: `tests/e2e/test_dbt_extraction.py`
- Test Project: `tests/fixtures/dbt/test_project/`
- Documentation: `tests/fixtures/dbt/README.md`

**Dataplex Extraction**:
- Implementation: `context_engine/extractors/dataplex/`
- Tests: `tests/e2e/test_dataplex_extraction.py`
- Documentation: `docs/adr/ADR-002.md` through `ADR-005.md`

**Neo4j Storage**:
- Implementation: `context_engine/storage/neo4j_storage.py`
- Tests: `tests/unit/test_neo4j_storage.py`
- Fixtures: `tests/e2e/conftest.py` (neo4j_storage fixture)

### By Development Activity

**Writing a new extractor?**
1. Read: `context_engine/extractors/base.py` (interface)
2. Example: `context_engine/extractors/bigquery/extractor.py`
3. Test: Create `tests/unit/test_your_extractor.py`
4. E2E: Create `tests/e2e/test_your_extraction.py`

**Writing a new test?**
1. Read: `tests/README.md` (testing philosophy)
2. Fixtures: `tests/e2e/conftest.py`
3. Examples: `tests/e2e/test_bigquery_extraction.py`

**Configuring the system?**
1. Read: `config/README.md`
2. Template: `config/test_config.yaml`
3. Environment: `.env.test.example`

**Understanding a decision?**
1. Browse: `docs/adr/README.md`
2. Find ADR: By topic or number
3. Context: Read related ADRs

## File Maintenance

### When Adding New Files

1. **Add to this document** - Update FILE_PURPOSES.md
2. **Add README if directory** - Create README.md for new directories
3. **Update .gitignore** - For generated/secret files
4. **Document in relevant README** - Add to category documentation

### When Modifying Files

1. **Update documentation** - Keep READMEs in sync
2. **Update tests** - Modify tests to match changes
3. **Update ADRs if needed** - Create new ADR for significant changes
4. **Update version in docstrings** - Track "Last Updated" dates

### When Removing Files

1. **Update this document** - Remove from FILE_PURPOSES.md
2. **Update READMEs** - Remove references
3. **Update tests** - Remove or modify dependent tests
4. **Document in ADR** - If removing significant functionality

## Related Documentation

- **Directory Structure**: `DIRECTORY_STRUCTURE.md` (if exists)
- **Implementation Plan**: `IMPLEMENTATION_PLAN.md`
- **Contributing Guide**: `CONTRIBUTING.md` (if exists)
- **Main README**: `README.md`

---

**Last Updated**: 2024-01-23
**Total Files**: ~150+ (including all tests, docs, configs)
**Documentation Coverage**: Comprehensive (every directory has README)

