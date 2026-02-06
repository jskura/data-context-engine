# Data Context Engine

**A modular, plugin-based platform for extracting knowledge from data infrastructure, building comprehensive knowledge graphs, and providing rich APIs for graph exploration.**

[![Python 3.9+](https://img.shields.io/badge/python-3.9+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Status: Alpha](https://img.shields.io/badge/status-alpha-orange.svg)]()

---

## Executive Summary

### What This System Does

Data Context Engine extracts metadata from your data infrastructure (BigQuery, dbt, Dataplex), builds a knowledge graph of relationships between assets, and provides APIs to query and explore that graph. The system supports natural language interfaces for both querying data and exploring metadata.

### Implemented Capabilities

| Capability | Description | Status |
|------------|-------------|--------|
| **Metadata Extraction** | Extracts schemas, tables, columns, lineage from 6 source types | Operational |
| **Knowledge Graph** | Neo4j-based graph with entity resolution across sources | Operational |
| **REST API** | FastAPI endpoints for graph queries, lineage, statistics | Operational |
| **NL2SQL Pipeline** | Natural language to SQL with 5-stage pipeline (parse → traverse → context → generate → validate) | Operational |
| **Talk to My Data** | Conversational interface for querying actual data via natural language | Operational |
| **Talk to My Data Model** | Conversational interface for exploring metadata, schemas, and lineage | Operational |
| **Browser UI** | Interactive graph visualization with lineage, similarity, and layer views | Operational |

### Supported Data Sources

| Source | What's Extracted |
|--------|------------------|
| **BigQuery** | Datasets, tables, views, columns, data types, descriptions |
| **dbt** | Models, sources, tests, macros, column lineage, documentation |
| **Dataplex Catalog** | Entry groups, entries, aspects, tags |
| **Dataplex Glossary** | Business terms, categories, synonyms, definitions |
| **Dataplex Lineage** | Process-level data lineage from GCP |
| **Dataform** | SQLX models, assertions, dependencies |

### Key Technical Facts

- **~29,000 lines** of Python code
- **821+ tests** with comprehensive coverage
- **6 extraction plugins** with plugin architecture for extension
- **Entity resolution** identifies same assets across different sources (e.g., BigQuery table referenced in dbt)
- **Relationship discovery** finds implicit connections (SIMILAR_TO, USED_WITH) beyond explicit lineage
- **NL2SQL uses Google Gemini** with multi-turn refinement (draft → critique → refine)
- **Confidence scoring** on all recommendations and generated queries

### Architecture Layers

```
┌─────────────────────────────────────────────────────────────────────┐
│  Conversational Interfaces                                           │
│  Talk to My Data (SQL queries) │ Talk to My Data Model (metadata)   │
└─────────────────────────────────────────────────────────────────────┘
                                   │
┌─────────────────────────────────────────────────────────────────────┐
│  NL2SQL Pipeline                                                     │
│  Parse → Traverse → Context → Generate (Gemini) → Validate (BQ)     │
└─────────────────────────────────────────────────────────────────────┘
                                   │
┌─────────────────────────────────────────────────────────────────────┐
│  Knowledge Graph (Neo4j)                                             │
│  Entities │ Relationships │ Entity Resolution │ Relationship Discovery│
└─────────────────────────────────────────────────────────────────────┘
                                   │
┌─────────────────────────────────────────────────────────────────────┐
│  Extraction Plugins                                                  │
│  BigQuery │ dbt │ Dataplex (Catalog/Glossary/Lineage) │ Dataform    │
└─────────────────────────────────────────────────────────────────────┘
```

### Current Development Focus

- Extractor security hardening (Phase 18)
- Graph analytics and optimization (centrality metrics, community detection)
- Usage-based lineage strength scoring
- Additional extraction plugins (Looker, Tableau, Airflow planned)

### Limitations

- Requires GCP credentials for BigQuery/Dataplex extractors
- Neo4j is the only supported graph database (ArangoDB, PostgreSQL planned)
- NL2SQL accuracy depends on quality of extracted metadata and business glossary
- Large graphs (1M+ nodes) may require performance tuning

---

## Overview

Data Context Engine connects to your data sources—BigQuery, dbt projects, Dataplex catalogs, and more—extracts meaningful metadata and relationships, and builds an explorable knowledge graph. Unlike static data catalogs, this platform creates a **living, interconnected web** of your data assets that grows smarter with every interaction.

### What Makes This Different

- **Plugin Architecture**: Add new data sources without modifying core code. Each extractor is an independent plugin.
- **Entity Resolution**: Automatically identifies when the same asset appears across different systems (e.g., a BigQuery table referenced in dbt models).
- **Relationship Discovery**: Finds implicit connections beyond explicit lineage—statistical correlations, usage patterns, semantic similarities.
- **Dynamic Context**: Context isn't static; it's assembled on-the-fly based on who's asking and what they need.

## Current Status

**Alpha** - Core platform operational with 6 extractors, graph storage, and conversational interfaces.

| Component | Status | Notes |
|-----------|--------|-------|
| **Core Platform** | ✅ Complete | Plugin architecture, Neo4j storage, REST API |
| **Extractors** | ✅ Complete | BigQuery, dbt, Dataform, Dataplex (Catalog/Glossary/Lineage) |
| **Entity Resolution** | ✅ Complete | Cross-source deduplication with SAME_AS relationships |
| **Relationship Discovery** | ✅ Complete | Implicit relationships (SIMILAR_TO, USED_WITH) |
| **NL2SQL Pipeline** | ✅ Complete | 5-stage pipeline with confidence scoring |
| **Talk to My Data** | ✅ Complete | Conversational data querying with memory |
| **Talk to My Data Model** | ✅ Complete | Metadata exploration interface |
| **Browser UI** | ✅ Complete | Graph visualization, lineage, similarity views |
| **Extractor Security** | ⚠️ Planned | Phase 18 - security hardening |
| **Graph Analytics** | ⚠️ Planned | Centrality metrics, community detection |

## Quick Start

### Prerequisites

- Python 3.9+
- Neo4j 5.x (Desktop or Docker)
- Google Cloud credentials (for BigQuery/Dataplex extractors)
- dbt project with compiled manifest (for dbt extractor)

### Step 1: Installation

```bash
# Clone the repository
git clone https://github.com/your-org/data-context-engine.git
cd data-context-engine

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -e ".[dev]"
```

### Step 2: Configure Environment

```bash
# Copy the template
cp .env.example .env
```

Edit `.env` with your configuration:

```bash
# Neo4j Configuration (required)
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=your_password
NEO4J_DATABASE=neo4j

# API Configuration (uses API_ prefix)
API_NEO4J_URI=bolt://localhost:7687
API_NEO4J_USERNAME=neo4j
API_NEO4J_PASSWORD=your_password

# GCP Configuration (for BigQuery extractor)
GCP_PROJECT=your-gcp-project-id

# dbt Configuration
DBT_PROJECT_DIR=demo/dbt_projects/your_project
```

### Step 3: Start Neo4j

**Option A: Neo4j Desktop**
- Download from https://neo4j.com/download/
- Create a new database and start it

**Option B: Docker Compose**
```bash
docker-compose up -d neo4j
```

### Step 4: Extract Data

**Run the extraction script to populate the knowledge graph:**

```bash
# Extract from BigQuery and dbt (uses config/plugins_demo.yaml)
python demo/scripts/run_demo_extraction.py

# With verbose output
python demo/scripts/run_demo_extraction.py --verbose

# Mock mode (no GCP required - generates synthetic data)
python demo/scripts/run_demo_extraction.py --mock

# Extract specific sources only
python demo/scripts/run_demo_extraction.py --extractors bigquery,dbt
```

**Expected output:**
```
DEMO EXTRACTION REPORT
======================================================================
BigQueryExtractor:
  Entities:      362 extracted, 362 persisted
  Relationships: 368 extracted, 368 persisted

DbtExtractor:
  Entities:      946 extracted, 946 persisted
  Relationships: 517 extracted, 517 persisted

TOTALS
Total Entities:      1308
Total Relationships: 885
```

### Step 5: Start the API

```bash
# Start the FastAPI server
python -m uvicorn knowledge_extraction.api.main:app --host 0.0.0.0 --port 8000

# Or with auto-reload for development
python -m uvicorn knowledge_extraction.api.main:app --reload
```

**API Endpoints:**
- Health: http://localhost:8000/api/v1/health/
- Statistics: http://localhost:8000/api/v1/statistics/
- API Docs: http://localhost:8000/api/docs

### Step 6: Explore with Demo UI

```bash
# Start the browser demo (API + frontend)
python demo/demo/browser/serve.py

# Opens http://localhost:3000 automatically
```

**Demo Pages:**
- **Main Explorer** (`index.html`) - Interactive graph visualization
- **NL2SQL Demo** (`demo-nl2sql.html`) - Natural language to SQL
- **Similarity** (`demo-similarity.html`) - Find similar tables
- **Lineage** (`demo-lineage.html`) - Trace data dependencies
- **Layers** (`demo-layers.html`) - Four-layer architecture view

### Generate Demo Data (Optional)

> **Complete Demo Data Documentation:** See [demo/data/README.md](demo/data/README.md) for the consolidated hub linking to all demo data sets, [DEMO_DATA_INDEX.md](demo/data/DEMO_DATA_INDEX.md) for a complete inventory, and [DEMO_DATA_OPERATIONS_MANUAL.md](demo/data/DEMO_DATA_OPERATIONS_MANUAL.md) for detailed usage instructions.

To create demo data in BigQuery:

```bash
# Dry run - generates CSV files locally (no GCP required)
python demo/scripts/demo/data/create_bigquery_demo.py --dry-run

# Load to BigQuery
python demo/scripts/demo/data/create_bigquery_demo.py --project-id your-project

# Smaller dataset for quick testing
python demo/scripts/demo/data/create_bigquery_demo.py --dry-run --customers 100 --orders 500
```

### Compile dbt Project

If you need to compile a dbt project first:

```bash
cd demo/dbt_projects/your_project
dbt compile  # Generates target/manifest.json
```

### Verify the Graph

```bash
# Check graph was populated correctly
python demo/scripts/verify_demo_graph.py --verbose
```

### Python SDK

```python
from knowledge_extraction.plugins import BigQueryExtractor, BigQueryExtractorConfig
from knowledge_extraction.plugins import DbtExtractor, DbtExtractorConfig
from knowledge_extraction.storage import Neo4jAdapter
from knowledge_extraction.core.storage_adapter import StorageConfig

# Configure BigQuery extractor
bq_config = BigQueryExtractorConfig(
    project_id="your-project",
    datasets=["analytics", "raw_data"]  # Specific datasets
)
bq_extractor = BigQueryExtractor(bq_config)
bq_extractor.validate_config()  # Initialize client

# Configure dbt extractor
dbt_config = DbtExtractorConfig(
    project_dir="demo/dbt_projects/my_project",
    extract_column_lineage=True
)
dbt_extractor = DbtExtractor(dbt_config)

# Configure storage
storage_config = StorageConfig(
    uri="bolt://localhost:7687",
    username="neo4j",
    password="your_password",
    encrypted=False
)
storage = Neo4jAdapter(storage_config)
storage.connect()

# Extract and store
for result in bq_extractor.extract():
    storage.batch_create_nodes(result.entities)
    storage.batch_create_relationships(result.relationships)

storage.close()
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

See [Plugin Development Guide](docs/guides/plugin_development_guide.md) for complete documentation.

## Documentation

| Document | Description |
|----------|-------------|
| [CLAUDE.md](CLAUDE.md) | Development guidelines and project context |
| [Knowledge Extraction Architecture](docs/architecture/knowledge_extraction_architecture.md) | Technical architecture details |
| [Plugin Development Guide](docs/guides/plugin_development_guide.md) | How to create custom extractors |
| [Graph Exploration API](docs/architecture/graph_exploration_api.md) | API reference for querying the graph |
| [Technical Design](docs/architecture/technical_design.md) | Core algorithms and specifications |
| [Challenges](docs/design/challenges.md) | Known limitations and mitigation strategies |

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
├── nl2sql_service/          # NL2SQL microservice
├── demo/                    # All demo resources (consolidated)
│   ├── analytics/           # dbt analytics project for demos
│   ├── browser/             # Interactive HTML demos & visualizations
│   ├── data/                # Demo data documentation & indexes
│   ├── dbt_projects/        # Example dbt projects (ecommerce, jaffle_shop, sales)
│   ├── docs/                # Demo-specific documentation
│   └── scripts/             # Data generation & extraction scripts
├── tests/                   # Test suite
├── docs/                    # Architecture, design, and reference documentation
│   ├── architecture/        # Technical architecture specs
│   ├── design/              # Vision, use cases, and planning docs
│   ├── guides/              # Development guides
│   ├── adr/                 # Architecture Decision Records
│   ├── decisions/           # Decision documents
│   └── tdd/                 # Technical Design Documents
├── examples/                # Code examples
└── config/                  # Configuration templates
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

See [IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md) for the detailed development roadmap.

**Current priorities:**
- Extractor security hardening (Phase 18)
- Graph analytics (centrality metrics, community detection)
- Usage-based lineage strength scoring

**Planned:**
- Additional storage backends (ArangoDB, PostgreSQL)
- More extraction plugins (Looker, Tableau, Airflow)
- Performance optimization for large graphs (1M+ nodes)
