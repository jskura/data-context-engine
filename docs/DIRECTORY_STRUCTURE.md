# Directory Structure

This document provides a comprehensive guide to the project's directory structure to ensure consistency and prevent duplication of functionality.

## Overview

The Data Context Engine is organized as a modular, plugin-based system for knowledge extraction and graph building. The structure follows clear separation of concerns.

## Root Directory

```
data-context-engine/
├── knowledge_extraction/     # Main application package
├── tests/                    # Test suite
├── docs/                     # Documentation
├── config/                   # Configuration files
├── examples/                 # Example usage and demonstrations
├── .claude/                  # Claude Code configuration
└── [documentation files]     # Architecture and design docs
```

## Main Application Package: `knowledge_extraction/`

### Core Module: `knowledge_extraction/core/`

**Purpose:** Foundational components and interfaces used throughout the system.

**Contents:**
- `plugin_base.py` - Abstract base class `KnowledgeExtractorPlugin` that all plugins must implement
- `models.py` - Data models (`ExtractedEntity`, `ExtractedRelationship`, `ExtractionResult`, etc.)
- `storage_adapter.py` - Abstract storage interface for graph databases
- `exceptions.py` - Custom exception classes for the platform

**Rules:**
- ✅ Core components should have NO external dependencies on plugins or storage implementations
- ✅ Only abstract interfaces and data models belong here
- ❌ Do NOT add concrete implementations (those go in `plugins/` or `storage/`)

### Plugin Module: `knowledge_extraction/plugins/`

**Purpose:** Concrete implementations of knowledge extractors for various data sources.

**Contents:**
- `bigquery_extractor.py` - Extracts metadata from Google BigQuery
- `dbt_extractor.py` - Extracts models and lineage from dbt projects
- `dataform_extractor.py` - Extracts definitions from Dataform repositories

**Rules:**
- ✅ ALL extractor implementations belong here
- ✅ Each extractor must inherit from `KnowledgeExtractorPlugin`
- ✅ Export all public classes in `__init__.py`
- ❌ Do NOT create separate `extractors/` directory (this caused the original confusion)
- ❌ Do NOT add non-plugin code here

**Naming Convention:**
- File: `{source}_extractor.py` (e.g., `bigquery_extractor.py`)
- Class: `{Source}Extractor` (e.g., `BigQueryExtractor`)
- Config: `{Source}ExtractorConfig` (e.g., `BigQueryExtractorConfig`)

### Storage Module: `knowledge_extraction/storage/`

**Purpose:** Concrete implementations of storage adapters for different graph databases.

**Contents:**
- `neo4j_adapter.py` - Neo4j graph database adapter

**Rules:**
- ✅ ALL storage implementations belong here
- ✅ Each adapter must inherit from `GraphStorageAdapter`
- ✅ Export all public classes in `__init__.py`
- ❌ Do NOT add non-storage code here

**Future Additions:**
- `arangodb_adapter.py` - ArangoDB adapter
- `neptune_adapter.py` - Amazon Neptune adapter
- `tigergraph_adapter.py` - TigerGraph adapter

### Manager Module: `knowledge_extraction/manager/`

**Purpose:** Orchestration and configuration management.

**Contents:**
- `plugin_manager.py` - Orchestrates plugin execution, manages storage, aggregates results
- `config_loader.py` - Loads and validates YAML/JSON configuration files

**Rules:**
- ✅ Orchestration logic belongs here
- ✅ Configuration loading and validation belongs here
- ❌ Do NOT add plugin implementations here

### Utils Module: `knowledge_extraction/utils/`

**Purpose:** Shared utility functions and helpers.

**Contents:**
- `logging.py` - Logging configuration and helpers
- `retry.py` - Retry decorators and utilities

**Rules:**
- ✅ General-purpose utilities belong here
- ✅ Functions used by multiple modules belong here
- ❌ Do NOT add business logic here

### CLI Module: `knowledge_extraction/cli.py`

**Purpose:** Command-line interface for the platform.

**Rules:**
- ✅ CLI commands and entry points belong here
- ❌ Do NOT add business logic here (call manager/plugins instead)

## Test Directory: `tests/`

```
tests/
├── unit/              # Unit tests for individual modules
├── integration/       # Integration tests with real databases
└── fixtures/          # Test data and fixtures
```

**Rules:**
- ✅ Mirror the structure of `knowledge_extraction/` for unit tests
- ✅ Each module should have a corresponding `test_{module}.py` file
- ✅ Integration tests go in `integration/` directory
- ❌ Do NOT mix unit and integration tests

**Naming Convention:**
- Unit tests: `test_{module_name}.py` (e.g., `test_bigquery_extractor.py`)
- Integration tests: `test_{service}_integration.py` (e.g., `test_neo4j_integration.py`)

## Documentation Directory: `docs/`

```
docs/
├── tdd/               # Test-Driven Development specifications
├── decisions/         # Architecture Decision Records (ADRs)
└── [other docs]       # Additional documentation
```

**Rules:**
- ✅ TDD specs go in `docs/tdd/`
- ✅ ADRs go in `docs/decisions/` using format `ADR-NNN-title.md`
- ✅ Keep documentation close to code when possible

## Configuration Directory: `config/`

**Purpose:** Configuration files for different environments and use cases.

**Rules:**
- ✅ YAML/JSON configuration files belong here
- ✅ Use `.example` suffix for template files (e.g., `plugins.yaml.example`)
- ❌ Do NOT commit secrets or credentials

## Examples Directory: `examples/`

**Purpose:** Example scripts and demonstrations.

**Rules:**
- ✅ Working examples that demonstrate platform usage
- ✅ Keep examples simple and well-documented
- ❌ Do NOT add production code here

## Key Principles

### 1. Single Responsibility
Each directory has ONE clear purpose. If you're unsure where something belongs, ask:
- Is it a plugin implementation? → `plugins/`
- Is it a storage implementation? → `storage/`
- Is it an interface/model? → `core/`
- Is it orchestration? → `manager/`
- Is it a utility? → `utils/`

### 2. No Duplication
**NEVER** create multiple directories for the same purpose. The `plugins/` vs `extractors/` confusion is exactly what we want to avoid.

### 3. Clear Naming
- Use descriptive names that indicate purpose
- Follow established naming conventions
- Be consistent across the codebase

### 4. Separation of Concerns
- Core defines interfaces
- Plugins/Storage implement interfaces
- Manager orchestrates
- Utils provide helpers
- CLI provides user interface

## Common Mistakes to Avoid

### ❌ Creating Duplicate Directories
**Wrong:**
```
knowledge_extraction/
├── plugins/
│   └── bigquery_extractor.py
└── extractors/                  # DUPLICATE!
    └── dataform_extractor.py
```

**Right:**
```
knowledge_extraction/
└── plugins/
    ├── bigquery_extractor.py
    └── dataform_extractor.py
```

### ❌ Mixing Concerns
**Wrong:**
```python
# In plugins/bigquery_extractor.py
class Neo4jAdapter:  # Storage implementation in plugins!
    pass
```

**Right:**
```python
# In storage/neo4j_adapter.py
class Neo4jAdapter:
    pass
```

### ❌ Adding Business Logic to CLI
**Wrong:**
```python
# In cli.py
@click.command()
def extract():
    # 100 lines of extraction logic here
    pass
```

**Right:**
```python
# In cli.py
@click.command()
def extract():
    manager = PluginManager.from_yaml("config.yaml")
    manager.run_all()  # Delegate to manager
```

## Adding New Components

### Adding a New Plugin
1. Create `knowledge_extraction/plugins/{source}_extractor.py`
2. Implement `KnowledgeExtractorPlugin` interface
3. Add exports to `knowledge_extraction/plugins/__init__.py`
4. Create `tests/unit/test_{source}_extractor.py`
5. Update this documentation if needed

### Adding a New Storage Adapter
1. Create `knowledge_extraction/storage/{database}_adapter.py`
2. Implement `GraphStorageAdapter` interface
3. Add exports to `knowledge_extraction/storage/__init__.py`
4. Create `tests/unit/test_{database}_adapter.py`
5. Create `tests/integration/test_{database}_integration.py`

### Adding a New Utility
1. Create or update file in `knowledge_extraction/utils/`
2. Add exports to `knowledge_extraction/utils/__init__.py`
3. Create `tests/unit/test_{utility}.py`

## Verification Checklist

Before committing changes, verify:
- [ ] No duplicate directories exist
- [ ] All imports use correct paths
- [ ] `__init__.py` files export all public classes
- [ ] Tests are in the correct directory
- [ ] Documentation is updated
- [ ] Code follows the single responsibility principle
- [ ] No business logic in CLI or utils

## Questions?

If you're unsure where something belongs:
1. Check this document first
2. Look at similar existing components
3. Ask: "What is the PRIMARY responsibility of this code?"
4. Follow the principle of least surprise

## Last Updated

This document was created on 2025-11-20 after consolidating the `plugins/` and `extractors/` directories into a single `plugins/` directory.
