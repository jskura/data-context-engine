# ContextEngine Documentation Index

This is the master index to all documentation in the ContextEngine project. Use this guide to quickly find the information you need.

## Quick Navigation

| I need to... | Go to... |
|--------------|----------|
| Understand the project | [README.md](#project-overview) |
| Find a specific file | [FILE_PURPOSES.md](#file-catalog) |
| Understand a decision | [Architecture Decision Records](#architecture-decision-records) |
| Understand the E2E testing design | [Technical Design Documents](#technical-design-documents) |
| Run tests | [Testing Documentation](#testing-documentation) |
| Configure the system | [Configuration Documentation](#configuration-documentation) |
| Work with dbt test project | [dbt Fixtures Documentation](#dbt-fixtures) |
| Setup test data | [Scripts Documentation](#scripts-documentation) |

## Documentation Structure

```
Documentation/
├── Root Documentation
│   ├── README.md (Project overview)
│   ├── CLAUDE.md (Claude Code instructions)
│   ├── FILE_PURPOSES.md (File catalog)
│   ├── DOCUMENTATION_INDEX.md (This file)
│   └── IMPLEMENTATION_PLAN.md (Roadmap)
├── Architecture Documentation (docs/adr/)
│   └── 10 ADRs documenting key decisions
├── Technical Design Documents (docs/tdd/)
│   └── 2 TDDs for Phase 10 E2E testing
├── Testing Documentation (tests/)
│   ├── General testing guide
│   ├── E2E testing guide
│   └── Fixtures documentation
├── Configuration Documentation (config/)
│   └── Configuration guide
└── Scripts Documentation (scripts/)
    └── Scripts guide
```

## Project Overview

### Main Documentation

| Document | Purpose | Length | Audience |
|----------|---------|--------|----------|
| **[README.md](README.md)** | Project overview, quick start, installation | ~500 lines | All users |
| **[CLAUDE.md](CLAUDE.md)** | Instructions for Claude Code when working on this repo | ~800 lines | Claude Code |
| **[FILE_PURPOSES.md](FILE_PURPOSES.md)** | Complete catalog of all files and their purposes | ~600 lines | Developers |
| **[IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md)** | Phased implementation roadmap | ~400 lines | Project planners |
| **[DOCUMENTATION_INDEX.md](DOCUMENTATION_INDEX.md)** | This file - master documentation index | ~400 lines | All users |

**Start here**: If you're new to the project, read `README.md` first, then browse this index.

## Architecture Decision Records

**Location**: `docs/adr/`

**Purpose**: Documents significant architectural decisions with context, options considered, and rationale.

### ADR Index

| ADR | Title | Status | Date | Phase |
|-----|-------|--------|------|-------|
| [ADR-002](docs/adr/ADR-002-dataplex-catalog-extractor-architecture.md) | Dataplex Catalog Extractor Architecture | Accepted | 2024-01-20 | Phase 9 |
| [ADR-003](docs/adr/ADR-003-dataplex-asset-organization-strategy.md) | Dataplex Asset Organization Strategy | Accepted | 2024-01-20 | Phase 9 |
| [ADR-004](docs/adr/ADR-004-dataplex-to-bigquery-entity-mapping.md) | Dataplex to BigQuery Entity Mapping | Accepted | 2024-01-20 | Phase 9 |
| [ADR-005](docs/adr/ADR-005-dataplex-metadata-extraction-scope.md) | Dataplex Metadata Extraction Scope | Accepted | 2024-01-20 | Phase 9 |
| [ADR-006](docs/adr/ADR-006-hybrid-gcp-testing-approach.md) | Hybrid GCP Testing Approach | Accepted | 2024-01-23 | Phase 10 |
| [ADR-007](docs/adr/ADR-007-testdatamanager-pattern.md) | TestDataManager Pattern | Accepted | 2024-01-23 | Phase 10 |
| [ADR-008](docs/adr/ADR-008-custom-dbt-test-project.md) | Custom dbt Test Project | Accepted | 2024-01-23 | Phase 10 |
| [ADR-009](docs/adr/ADR-009-transaction-based-test-isolation.md) | Transaction-Based Test Isolation | Accepted | 2024-01-23 | Phase 10 |
| [ADR-010](docs/adr/ADR-010-pytest-fixture-architecture.md) | pytest Fixture Architecture | Accepted | 2024-01-23 | Phase 10 |

### ADR Overview

**[docs/adr/README.md](docs/adr/README.md)** - Comprehensive guide to ADRs
- What is an ADR and when to create one
- ADR format and structure
- ADR workflow
- Guidelines and best practices

### Finding ADRs

**By Topic**:
- **Testing Strategy**: ADR-006 (Hybrid GCP), ADR-007 (TestDataManager), ADR-009 (Isolation)
- **Test Data**: ADR-007 (TestDataManager), ADR-008 (dbt project)
- **Test Infrastructure**: ADR-009 (Isolation), ADR-010 (Fixtures)
- **Dataplex**: ADR-002 through ADR-005

**By Phase**:
- **Phase 9 (Dataplex)**: ADR-002, ADR-003, ADR-004, ADR-005
- **Phase 10 (E2E Testing)**: ADR-006, ADR-007, ADR-008, ADR-009, ADR-010

**By Status**:
- **Accepted**: All current ADRs
- **Proposed**: None currently
- **Deprecated**: None currently

## Technical Design Documents

**Location**: `docs/tdd/`

**Purpose**: Detailed technical specifications created before implementation to guide development.

### TDD Index

| TDD | Title | Status | Date | Phase | Length |
|-----|-------|--------|------|-------|--------|
| [E2E_TESTING_TDD.md](docs/tdd/E2E_TESTING_TDD.md) | End-to-End Testing Specification | Implemented | 2024-01-23 | Phase 10 | 11,000+ lines |
| [E2E_TESTING_CRITICAL_ANALYSIS.md](docs/tdd/E2E_TESTING_CRITICAL_ANALYSIS.md) | E2E Testing Risk Analysis | Completed | 2024-01-23 | Phase 10 | 5,000+ lines |

### TDD Overview

**[docs/tdd/README.md](docs/tdd/README.md)** - Comprehensive guide to TDDs
- What is a TDD vs ADR
- TDD format and structure
- When to create a TDD
- Guidelines and best practices

### TDD Details

**[E2E_TESTING_TDD.md](docs/tdd/E2E_TESTING_TDD.md)** - Complete E2E testing specification
- Overview and objectives
- Test environment architecture
- Test data specification (BigQuery, dbt)
- Test scenarios (20+ scenarios)
- Neo4j validation queries
- Data quality checklist
- Success criteria
- Implementation plan

**[E2E_TESTING_CRITICAL_ANALYSIS.md](docs/tdd/E2E_TESTING_CRITICAL_ANALYSIS.md)** - Risk analysis
- Critical issues analysis
- Risk assessment matrix
- Architectural decisions
- Implementation approach
- Recommendations

## Testing Documentation

**Location**: `tests/`

**Purpose**: Comprehensive testing guides covering all test types and infrastructure.

### Testing Guides

| Guide | Purpose | Length | Key Topics |
|-------|---------|--------|------------|
| **[tests/README.md](tests/README.md)** | Overall testing philosophy and organization | ~600 lines | Test pyramid, categories, execution |
| **[tests/e2e/README.md](tests/e2e/README.md)** | E2E testing guide | ~350 lines | Setup, execution, validation |
| **[tests/fixtures/README.md](tests/fixtures/README.md)** | Fixtures documentation | ~400 lines | Design principles, common fixtures |

### Test Categories

**Unit Tests** (`tests/unit/`)
- Fast, isolated tests
- Mock all I/O
- See: [tests/README.md](tests/README.md#unit-tests)

**Integration Tests** (`tests/integration/`)
- Component interaction tests
- Lightweight external services
- See: [tests/README.md](tests/README.md#integration-tests)

**End-to-End Tests** (`tests/e2e/`)
- Complete workflow tests
- Real external services
- See: [tests/e2e/README.md](tests/e2e/README.md)

### Test Infrastructure

**Fixtures**:
- [tests/fixtures/README.md](tests/fixtures/README.md) - Fixture design and usage
- Session-scoped fixtures (expensive resources)
- Function-scoped fixtures (test isolation)

**Test Data**:
- [demo/scripts/README.md](demo/scripts/README.md) - Test data setup
- BigQuery test data (2 datasets, 6 tables)
- Known entity/relationship counts

**Configuration**:
- [config/README.md](config/README.md) - Test configuration
- Environment variables (`.env.test`)
- Test-specific settings

## dbt Fixtures

**Location**: `tests/fixtures/dbt/`

**Purpose**: Custom dbt test project for testing DbtExtractor.

### dbt Documentation

| Guide | Purpose | Length | Key Topics |
|-------|---------|--------|------------|
| **[tests/fixtures/dbt/README.md](tests/fixtures/dbt/README.md)** | dbt fixtures overview | ~500 lines | Project structure, usage, maintenance |
| **[tests/fixtures/dbt/test_project/README.md](tests/fixtures/dbt/test_project/README.md)** | dbt test project details | ~350 lines | Models, data flow, expected results |

### dbt Test Project

**Structure**:
- 5 models (3 staging views + 2 mart tables)
- 3 sources (BigQuery test data)
- Complete lineage: Source → Staging → Mart

**Why Custom?**:
- See [ADR-008](docs/adr/ADR-008-custom-dbt-test-project.md)
- Avoids version drift (jaffle_shop updates)
- Full control over schema
- BigQuery-native (not DuckDB)

**Expected Extraction**:
- ~15-20 entities (models, sources, tests)
- ~50-55 total entities with columns
- Complete lineage relationships

## Configuration Documentation

**Location**: `config/`

**Purpose**: Configuration files and documentation for different environments.

### Configuration Guides

| Guide | Purpose | Length | Key Topics |
|-------|---------|--------|------------|
| **[config/README.md](config/README.md)** | Configuration documentation | ~350 lines | test_config.yaml, best practices, troubleshooting |

### Configuration Files

**test_config.yaml**:
- PluginManager configuration for E2E testing
- Test-specific settings (sequential execution, debug logging)
- Environment variable substitution
- See: [config/README.md](config/README.md#test_configyaml)

**Environment Variables**:
- `.env.test` - Test environment variables (not committed)
- `.env.test.example` - Example template
- Used in configs: `${NEO4J_PASSWORD}`, `${GCP_PROJECT_ID}`

## Scripts Documentation

**Location**: `scripts/`

**Purpose**: Utility scripts for test data management and operations.

### Scripts Guides

| Guide | Purpose | Length | Key Topics |
|-------|---------|--------|------------|
| **[demo/scripts/README.md](demo/scripts/README.md)** | Scripts documentation | ~400 lines | setup_test_data.py, usage, troubleshooting |

### Available Scripts

**setup_test_data.py**:
- Creates BigQuery test data (idempotent)
- 2 datasets, 6 tables, ~200 rows
- Returns known counts for validation
- CLI and programmatic usage
- See: [demo/scripts/README.md](demo/scripts/README.md#setup_test_datapy)

## File Catalog

**Location**: `FILE_PURPOSES.md`

**Purpose**: Complete catalog of all files in the project with their purposes.

**[FILE_PURPOSES.md](FILE_PURPOSES.md)** - Comprehensive file catalog
- All files organized by category
- File purposes and descriptions
- File organization principles
- Finding files by purpose or feature
- File counts and statistics

**Categories**:
- Root directory files
- Source code files
- Configuration files
- Documentation files
- Test files
- Test fixtures
- Scripts

## Documentation by Use Case

### I'm New to the Project

**Start here**:
1. [README.md](README.md) - Project overview
2. [DOCUMENTATION_INDEX.md](DOCUMENTATION_INDEX.md) - This file
3. [tests/README.md](tests/README.md) - If working on tests
4. [docs/adr/README.md](docs/adr/README.md) - Understand decisions

### I Need to Run Tests

**Testing guides**:
1. [tests/README.md](tests/README.md) - Overall testing guide
2. [tests/e2e/README.md](tests/e2e/README.md) - E2E test execution
3. [demo/scripts/README.md](demo/scripts/README.md) - Setup test data
4. [config/README.md](config/README.md) - Configure tests

**Quick start**:
```bash
# Setup test data
python demo/scripts/setup_test_data.py --project-id your-project

# Run E2E tests
pytest tests/e2e/ -v
```

### I Need to Understand a Decision

**Architecture decisions**:
1. [docs/adr/README.md](docs/adr/README.md) - ADR overview
2. Browse [ADR Index](#adr-index) by topic
3. Read specific ADR for detailed rationale

**Design specifications**:
1. [docs/tdd/README.md](docs/tdd/README.md) - TDD overview
2. [E2E_TESTING_TDD.md](docs/tdd/E2E_TESTING_TDD.md) - Full specification

### I Need to Add a New Feature

**Before implementing**:
1. Review [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md)
2. Check [ADRs](#architecture-decision-records) for related decisions
3. Consider creating a TDD for complex features
4. Review [FILE_PURPOSES.md](FILE_PURPOSES.md) to understand structure

**During implementation**:
1. Follow existing patterns (see similar features)
2. Add tests (see [tests/README.md](tests/README.md))
3. Document decisions (create ADR if significant)
4. Update relevant READMEs

**After implementation**:
1. Update [FILE_PURPOSES.md](FILE_PURPOSES.md) if new files
2. Update READMEs if structure changed
3. Consider updating TDD with "Implementation Notes"

### I Need to Configure the System

**Configuration guides**:
1. [config/README.md](config/README.md) - Configuration overview
2. `.env.test.example` - Environment variables template
3. [tests/e2e/README.md](tests/e2e/README.md) - Test configuration

**Configuration files**:
- `config/test_config.yaml` - Test configuration
- `.env.test` - Environment variables
- `pytest.ini` - pytest configuration
- `dbt_project.yml` - dbt configuration

### I Need to Work with dbt

**dbt documentation**:
1. [tests/fixtures/dbt/README.md](tests/fixtures/dbt/README.md) - dbt fixtures overview
2. [tests/fixtures/dbt/test_project/README.md](tests/fixtures/dbt/test_project/README.md) - Test project
3. [ADR-008](docs/adr/ADR-008-custom-dbt-test-project.md) - Why custom project

**dbt workflow**:
```bash
cd tests/fixtures/dbt/test_project
dbt compile    # Generate manifest.json
dbt docs generate  # Generate catalog.json
```

### I Need to Find a Specific File

**File finding guides**:
1. [FILE_PURPOSES.md](FILE_PURPOSES.md) - Complete file catalog
2. [DOCUMENTATION_INDEX.md](DOCUMENTATION_INDEX.md) - This file
3. Directory READMEs - Navigate by directory

**By purpose**:
- Configuration: `config/`
- Tests: `tests/`
- Documentation: `docs/`
- Scripts: `scripts/`
- Source code: `context_engine/`

## Documentation Statistics

### Total Documentation

| Category | Files | Total Lines |
|----------|-------|-------------|
| **ADRs** | 10 | ~20,000 |
| **TDDs** | 2 | ~16,000 |
| **READMEs** | 13 | ~8,000 |
| **Root Docs** | 5 | ~2,000 |
| **Total** | 30 | ~46,000 |

### Documentation by Phase

| Phase | Documentation Created |
|-------|--------------------|
| **Phase 9** | ADR-002 through ADR-005 |
| **Phase 10** | ADR-006 through ADR-010, 2 TDDs, 13 READMEs |

### README Files

| Directory | README | Lines | Purpose |
|-----------|--------|-------|---------|
| Root | README.md | ~500 | Project overview |
| docs/ | README.md | ~350 | Documentation guide |
| docs/adr/ | README.md | ~450 | ADR guide |
| docs/tdd/ | README.md | ~500 | TDD guide |
| config/ | README.md | ~350 | Configuration guide |
| scripts/ | README.md | ~400 | Scripts guide |
| tests/ | README.md | ~600 | Testing guide |
| tests/e2e/ | README.md | ~350 | E2E testing guide |
| tests/fixtures/ | README.md | ~400 | Fixtures guide |
| tests/fixtures/dbt/ | README.md | ~500 | dbt fixtures guide |
| tests/fixtures/dbt/test_project/ | README.md | ~350 | dbt project guide |

## Documentation Principles

### Excessive Documentation Philosophy

From [CLAUDE.md](CLAUDE.md):
> "Always use excessive documentation. Document the files what they are for. Document methods. Keep precise documentation of progress and the plan."

**We believe in**:
- **Over-documenting**: Better too much than too little
- **Explaining Why**: Not just what, but why decisions were made
- **Context**: Provide historical context for decisions
- **Examples**: Show, don't just tell
- **Maintenance**: Keep docs up to date

### Documentation Standards

**Writing Style**:
- Clear and concise language
- Structured (headings, lists, tables)
- Concrete examples with code
- Complete (all context provided)

**Markdown Format**:
- GitHub-Flavored Markdown
- Code blocks with language tags
- Tables for comparisons
- Links to related documentation

### Documentation Maintenance

**When to Update**:
- Code changes require doc updates
- Decisions change (create new ADR)
- Structure changes (update READMEs)
- New files added (update FILE_PURPOSES.md)

**Update Process**:
1. Update relevant documentation
2. Update file purposes if needed
3. Update this index if major changes
4. Commit docs with code changes

## Contributing to Documentation

### Adding New Documentation

**New ADR**:
1. Copy template: `docs/adr/template.md`
2. Follow format in [docs/adr/README.md](docs/adr/README.md)
3. Add to [ADR Index](#adr-index) in this file
4. Update [docs/adr/README.md](docs/adr/README.md)

**New TDD**:
1. Follow format in [docs/tdd/README.md](docs/tdd/README.md)
2. Create comprehensive specification
3. Add to [TDD Index](#tdd-index) in this file
4. Update [docs/tdd/README.md](docs/tdd/README.md)

**New README**:
1. Follow existing README structure
2. Include comprehensive examples
3. Update this index
4. Update [FILE_PURPOSES.md](FILE_PURPOSES.md)

### Updating Existing Documentation

**Small changes**:
- Update the document
- Update "Last Updated" date
- Commit with descriptive message

**Significant changes**:
- Update the document
- Consider creating ADR if decision changed
- Update related documents
- Update indexes

## Tools

### Search Documentation

```bash
# Find all READMEs
find . -name "README.md"

# Search all documentation for a term
grep -r "BigQuery" docs/

# List all ADRs
ls docs/adr/ADR-*.md

# Find documentation mentioning a feature
grep -r "TestDataManager" docs/ tests/
```

### Generate Documentation Index

```bash
# List all documentation files
find docs/ tests/ -name "*.md" | sort

# Count documentation lines
find docs/ -name "*.md" -exec wc -l {} + | sort -n

# Check ADR statuses
grep -h "Status:" docs/adr/ADR-*.md
```

## Related Resources

### External Documentation

- **pytest**: https://docs.pytest.org/
- **Neo4j**: https://neo4j.com/docs/
- **BigQuery**: https://cloud.google.com/bigquery/docs
- **dbt**: https://docs.getdbt.com/

### Internal Documentation

- **Project README**: [README.md](README.md)
- **Claude Instructions**: [CLAUDE.md](CLAUDE.md)
- **File Catalog**: [FILE_PURPOSES.md](FILE_PURPOSES.md)
- **Implementation Plan**: [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md)

## Support

**For questions about**:
- **Project usage**: See [README.md](README.md)
- **Testing**: See [tests/README.md](tests/README.md) or [tests/e2e/README.md](tests/e2e/README.md)
- **Configuration**: See [config/README.md](config/README.md)
- **Architecture decisions**: See [docs/adr/README.md](docs/adr/README.md)
- **Specific files**: See [FILE_PURPOSES.md](FILE_PURPOSES.md)

---

**Last Updated**: 2024-01-23
**Total Documentation Files**: 30+
**Total Documentation Lines**: ~46,000

