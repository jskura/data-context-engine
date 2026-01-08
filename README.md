# Data Context Engine

**A modular, plugin-based platform for extracting knowledge from data infrastructure, building comprehensive knowledge graphs, and providing rich APIs for graph exploration.**

[![Python 3.9+](https://img.shields.io/badge/python-3.9+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Status: Alpha](https://img.shields.io/badge/status-alpha-orange.svg)]()

## Overview

Data Context Engine connects to your data sources—BigQuery, dbt projects, Dataplex catalogs, and more—extracts meaningful metadata and relationships, and builds an explorable knowledge graph. Unlike static data catalogs, this platform creates a **living, interconnected web** of your data assets that grows smarter with every interaction.

### What Makes This Different

- **Plugin Architecture**: Add new data sources without modifying core code. Each extractor is an independent plugin.
- **Entity Resolution**: Automatically identifies when the same asset appears across different systems (e.g., a BigQuery table referenced in dbt models).
- **Relationship Discovery**: Finds implicit connections beyond explicit lineage—statistical correlations, usage patterns, semantic similarities.
- **Dynamic Context**: Context isn't static; it's assembled on-the-fly based on who's asking and what they need.

## Current Status

**Alpha** - Core architecture implemented with working extractors and graph storage.

| Component | Status |
|-----------|--------|
| Plugin Architecture | ✅ Complete |
| BigQuery Extractor | ✅ Complete |
| dbt Extractor | ✅ Complete |
| Dataplex Extractor | ✅ Complete |
| Entity Resolution Engine | ✅ Complete |
| Relationship Discovery | ✅ Complete |
| Neo4j Storage | ✅ Complete |
| REST/GraphQL API | ✅ Complete |
| CLI Tools | ✅ Complete |

## Quick Start

### Prerequisites

- Python 3.9+
- Neo4j 5.x (for graph storage)
- Google Cloud credentials (for GCP extractors)

### Installation

```bash
# Clone the repository
git clone https://github.com/your-org/data-context-engine.git
cd data-context-engine

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -e ".[dev]"

# Copy and configure environment
cp .env.example .env
# Edit .env with your configuration
```

### Basic Usage

```bash
# Extract metadata from BigQuery
knowledge-extract bigquery --project-id your-project

# Extract from a dbt project
knowledge-extract dbt --project-path ./dbt_projects/your_project

# Start the API server
knowledge-graph-api
```

### Python SDK

```python
from knowledge_extraction.plugins import BigQueryExtractor
from knowledge_extraction.storage import Neo4jStorage

# Initialize extractor
extractor = BigQueryExtractor(project_id="your-project")

# Extract and store
storage = Neo4jStorage(uri="bolt://localhost:7687")
for entity in extractor.extract_entities():
    storage.store_entity(entity)
```

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        API Layer                                 │
│              REST API  │  GraphQL  │  Python SDK                │
└─────────────────────────────────────────────────────────────────┘
                                │
┌─────────────────────────────────────────────────────────────────┐
│                    Graph Explorer                                │
│         Query Engine  │  Traversal  │  Pattern Matching         │
└─────────────────────────────────────────────────────────────────┘
                                │
┌─────────────────────────────────────────────────────────────────┐
│                    Knowledge Graph                               │
│              Neo4j  │  Entity Resolution  │  Relationships      │
└─────────────────────────────────────────────────────────────────┘
                                │
┌─────────────────────────────────────────────────────────────────┐
│                  Extraction Plugins                              │
│    BigQuery  │  dbt  │  Dataplex  │  Dataform  │  Custom...    │
└─────────────────────────────────────────────────────────────────┘
```

### Core Components

| Component | Description |
|-----------|-------------|
| **Plugin Manager** | Discovers, loads, and orchestrates extraction plugins |
| **Entity Resolution Engine** | Merges entities from different sources using configurable matching rules |
| **Relationship Discovery** | Finds implicit relationships through pattern analysis |
| **Graph Storage Adapter** | Abstract interface supporting Neo4j (more backends planned) |
| **Graph Explorer** | Rich API for querying and traversing the knowledge graph |

## Creating Custom Plugins

Extend the platform by implementing the plugin interface:

```python
from knowledge_extraction.plugins.base import KnowledgeExtractorPlugin

class MyCustomExtractor(KnowledgeExtractorPlugin):
    """Extract knowledge from a custom source."""

    plugin_name = "my-custom-source"

    def validate_connection(self) -> bool:
        # Verify connectivity to your source
        return True

    def extract_entities(self) -> Iterator[ExtractedEntity]:
        # Yield entities from your source
        yield ExtractedEntity(
            entity_type="Table",
            name="my_table",
            properties={"description": "..."}
        )

    def extract_relationships(self) -> Iterator[ExtractedRelationship]:
        # Yield relationships between entities
        yield ExtractedRelationship(
            source_id="table_a",
            target_id="table_b",
            relationship_type="DERIVED_FROM"
        )
```

See [Plugin Development Guide](plugin_development_guide.md) for complete documentation.

## Documentation

| Document | Description |
|----------|-------------|
| [CLAUDE.md](CLAUDE.md) | Development guidelines and project context |
| [Knowledge Extraction Architecture](knowledge_extraction_architecture.md) | Technical architecture details |
| [Plugin Development Guide](plugin_development_guide.md) | How to create custom extractors |
| [Graph Exploration API](graph_exploration_api.md) | API reference for querying the graph |
| [Technical Design](technical_design.md) | Core algorithms and specifications |
| [Challenges](challenges.md) | Known limitations and mitigation strategies |

## Project Structure

```
data-context-engine/
├── knowledge_extraction/     # Core extraction framework
│   ├── plugins/             # Extraction plugins (BigQuery, dbt, etc.)
│   ├── resolution/          # Entity resolution engine
│   ├── discovery/           # Relationship discovery
│   ├── storage/             # Graph storage adapters
│   ├── api/                 # REST/GraphQL API
│   └── cli.py               # Command-line interface
├── tests/                   # Test suite
├── dbt_projects/            # Example dbt projects for testing
├── docs/                    # Additional documentation
├── config/                  # Configuration templates
└── scripts/                 # Utility scripts
```

## Use Cases

### Prevent Duplicate Data Models
Discover existing assets before building new ones. The graph reveals similar tables, shared lineage, and related models across your data platform.

### Intelligent Data Discovery
Find the right data based on semantic meaning, usage patterns, and quality metrics—not just keywords.

### Lineage-Aware Impact Analysis
Understand how changes propagate through your data ecosystem with rich, multi-hop lineage traversal.

### Context for NL2SQL
Provide LLMs with the context they need: table relationships, business definitions, common query patterns, and data quality indicators.

## Development

```bash
# Run tests
pytest

# Run with coverage
pytest --cov=knowledge_extraction

# Type checking
mypy knowledge_extraction

# Linting
ruff check knowledge_extraction
```

## Contributing

Contributions are welcome! Please read [CLAUDE.md](CLAUDE.md) for development guidelines.

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Make your changes following the project conventions
4. Add tests for new functionality
5. Commit your changes (`git commit -m 'Add amazing feature'`)
6. Push to the branch (`git push origin feature/amazing-feature`)
7. Open a Pull Request

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## Roadmap

See [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md) for the detailed development roadmap.

**Near-term priorities:**
- Additional storage backends (ArangoDB, PostgreSQL)
- More extraction plugins (Looker, Tableau, Airflow)
- Enhanced relationship discovery algorithms
- Performance optimization for large graphs
