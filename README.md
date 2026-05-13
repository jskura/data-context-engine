# Data Context Engine

**A modular, plugin-based platform for extracting knowledge from data infrastructure, building comprehensive knowledge graphs, and providing rich APIs and a full-featured UI for graph exploration.**

[![Python 3.9+](https://img.shields.io/badge/python-3.9+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Status: Alpha](https://img.shields.io/badge/status-alpha-orange.svg)]()

---

## Executive Summary

### What This System Does

Data Context Engine extracts metadata from your data infrastructure (BigQuery, dbt, Dataplex), builds a knowledge graph of relationships between assets, and provides APIs and a React-based UI to query and explore that graph. The platform includes embedding-enhanced semantic discovery, dynamic context assembly for LLMs, and an evaluation framework for measuring context quality.

### Implemented Capabilities

| Capability | Description | Status |
|------------|-------------|--------|
| **Metadata Extraction** | Extracts schemas, tables, columns, lineage from 6 source types | Operational |
| **Knowledge Graph** | Neo4j-based graph with entity resolution across sources | Operational |
| **Graph Intelligence** | Confidence scoring, tag propagation, personalization, usage-based learning | Operational |
| **REST API** | 25 FastAPI routers for graph queries, lineage, context, similarity, and more | Operational |
| **Graph Explorer UI** | React app with 13 pages, 76 components, interactive graph visualization | Operational |
| **Embedding-Enhanced Discovery** | Vertex AI embeddings via DualEmbeddingEngine for semantic search and context assembly | Operational |
| **Context Assembly** | Dynamic 8-step context generation pipeline with multi-strategy concept extraction | Operational |
| **NL2SQL Pipeline** | Natural language to SQL with graph-powered context and Gemini 2.5-flash | Operational |
| **Evaluation Framework** | Context package evaluation with 75 questions, 6 personas, automated scoring | Operational |
| **Query Intent Reconstruction** | Adaptive concept resolution for ambiguous queries (Phase 24) | Operational |

### Supported Data Sources

| Source | What's Extracted |
|--------|------------------|
| **BigQuery** | Datasets, tables, views, columns, data types, descriptions |
| **dbt** | Models, sources, tests, macros, column lineage, semantic layer (metrics/measures) |
| **Dataplex Catalog** | Entry groups, entries, aspects, tags |
| **Dataplex Glossary** | Business terms, categories, synonyms, definitions |
| **Dataplex Lineage** | Process-level data lineage from GCP |
| **Dataform** | SQLX models, assertions, dependencies |

### Key Technical Facts

- **580 Python files** (~204k lines) across extraction, API, NL2SQL, and tooling
- **141 TypeScript files** (~12.7k lines) in the Graph Explorer UI
- **2,300+ tests** (156 Python test files + 10 TypeScript test files)
- **6 extraction plugins** with plugin architecture for extension
- **25 REST API routers** covering entities, lineage, similarity, context, health, and more
- **Entity resolution** identifies same assets across different sources via SAME_AS relationships
- **Relationship discovery** finds implicit connections (SIMILAR_TO, USED_WITH) beyond explicit lineage
- **Embedding-enhanced discovery** using Vertex AI via DualEmbeddingEngine for semantic similarity
- **Multi-strategy concept extraction** (regex, embedding, LLM hybrid) for context assembly
- **Confidence scoring** on all auto-generated metadata and recommendations
- **Personalization** across 6 roles (Sales, Marketing, Finance, Engineering, Data, Executive)

### Architecture Layers

```
┌─────────────────────────────────────────────────────────────────────┐
│  Graph Explorer UI (React 19, Vite 7, Cytoscape.js)                │
│  13 pages │ 76 components │ 21 API service modules                 │
└─────────────────────────────────────────────────────────────────────┘
                                   │
┌─────────────────────────────────────────────────────────────────────┐
│  Graph API (FastAPI, port 8000)           │  NL2SQL Service (8001)  │
│  25 REST routers │ Context assembly       │  Gemini 2.5-flash       │
└─────────────────────────────────────────────────────────────────────┘
                                   │
┌─────────────────────────────────────────────────────────────────────┐
│  Intelligence Layer                                                 │
│  Confidence │ Tags │ Personalization │ Embeddings │ Learning        │
└─────────────────────────────────────────────────────────────────────┘
                                   │
┌─────────────────────────────────────────────────────────────────────┐
│  Knowledge Graph (Neo4j)                                            │
│  Entities │ Relationships │ Entity Resolution │ Discovery           │
└─────────────────────────────────────────────────────────────────────┘
                                   │
┌─────────────────────────────────────────────────────────────────────┐
│  Extraction Plugins                                                 │
│  BigQuery │ dbt │ Dataplex (Catalog/Glossary/Lineage) │ Dataform   │
└─────────────────────────────────────────────────────────────────────┘
```

### Current Development Focus

- **Security hardening** (Phase 18) — 6 critical vulnerabilities in extractors
- **UI verification & polish** — E2E testing of all pages against live Graph API
- **Graph densification** — automated daily intelligence pipeline

### Limitations

- Requires GCP credentials for BigQuery/Dataplex extractors
- Neo4j is the only supported graph database
- NL2SQL accuracy depends on quality of extracted metadata and business glossary
- Large graphs (1M+ nodes) may require performance tuning

---

## Overview

Data Context Engine connects to your data sources—BigQuery, dbt projects, Dataplex catalogs, and more—extracts meaningful metadata and relationships, and builds an explorable knowledge graph. Unlike static data catalogs, this platform creates a **living, interconnected web** of your data assets that grows smarter with every interaction.

### What Makes This Different

- **Plugin Architecture**: Add new data sources without modifying core code. Each extractor is an independent plugin.
- **Entity Resolution**: Automatically identifies when the same asset appears across different systems (e.g., a BigQuery table referenced in dbt models). Uses SAME_AS relationships to link without merging.
- **Relationship Discovery**: Finds implicit connections beyond explicit lineage — co-occurrence patterns, usage correlations, semantic similarities.
- **Dynamic Context Assembly**: Context isn't static; it's assembled on-the-fly through an 8-step pipeline based on who's asking, what they need, and semantic similarity via embeddings.
- **Graph Intelligence**: Every relationship carries confidence scores, tags propagate through lineage, and the system learns from usage feedback.
- **Full-Featured UI**: React-based Graph Explorer with interactive Cytoscape.js visualization, command palette, role-based personalization, and dark/light themes.

## Current Status

| Component | Status | Notes |
|-----------|--------|-------|
| **Core Platform** | ✅ Complete | Plugin architecture, Neo4j storage, REST API |
| **Extractors** | ✅ Complete | BigQuery, dbt, Dataform, Dataplex (Catalog/Glossary/Lineage) |
| **Entity Resolution** | ✅ Complete | Table-level + column-level cross-source SAME_AS links |
| **Relationship Discovery** | ✅ Complete | Co-occurrence, structural, pattern-based strategies |
| **Graph Intelligence** | ✅ Complete | Confidence, tag propagation, personalization, usage-based learning, health metrics |
| **Embeddings** | ✅ Complete | Vertex AI via DualEmbeddingEngine, semantic similarity and discovery |
| **Context Assembly** | ✅ Complete | 8-step pipeline, multi-strategy extraction, subgraph packaging |
| **Graph Explorer UI** | ✅ Complete | 13 pages, 76 components, Cytoscape.js visualization |
| **NL2SQL Pipeline** | ✅ Complete | Graph-powered context, Gemini 2.5-flash, semantic layer integration |
| **Evaluation Framework** | ✅ Complete | 75 questions, 6 personas, automated eval loop with scoring |
| **Query Intent (Phase 24)** | ✅ Complete | Adaptive concept resolution for ambiguous queries |
| **Extractor Security** | ⚠️ Next | Phase 18 — security hardening |

## Quick Start

### Prerequisites

- Python 3.9+
- Docker (for Neo4j)
- Google Cloud credentials (for BigQuery/Dataplex extractors)
- Node.js 18+ (for the Graph Explorer UI)

### Step 1: Installation

```bash
# Clone the repository
git clone https://github.com/your-org/data-context-engine.git
cd data-context-engine

# Install Python dependencies
pip install -e ".[dev]"

# Install UI dependencies
cd ui && npm install && cd ..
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
NEO4J_PASSWORD=knowledge_graph_password
NEO4J_DATABASE=neo4j

# API Configuration
API_NEO4J_URI=bolt://localhost:7687
API_NEO4J_USERNAME=neo4j
API_NEO4J_PASSWORD=knowledge_graph_password

# GCP Configuration (for BigQuery/Dataplex extractors)
GCP_PROJECT=your-gcp-project-id

# dbt Configuration
DBT_PROJECT_DIR=demo/dbt_projects/your_project
```

### Step 3: Start Neo4j

```bash
# Start Neo4j (idempotent — skips if already healthy)
./scripts/start_neo4j.sh

# Verify it's running
sudo docker inspect -f '{{.State.Health.Status}}' knowledge-graph-neo4j
```

### Step 4: Extract Data & Build Graph

```bash
# Extract from configured sources
python demo/scripts/run_demo_extraction.py

# Run the daily intelligence pipeline (entity resolution → discovery → enrichment → health)
./scripts/daily_intelligence.sh

# With mock mode (no GCP required)
python demo/scripts/run_demo_extraction.py --mock
```

### Step 5: Start Services

```bash
# Start the Graph API (port 8000)
./scripts/start_api.sh

# Start the Graph Explorer UI (port 5173, proxies /api to port 8000)
./scripts/start_ui.sh

# Or run both in background
./scripts/start_api.sh --bg
./scripts/start_ui.sh --bg
```

**Access points:**
- **Graph Explorer UI**: http://localhost:5173
- **API Docs**: http://localhost:8000/api/docs
- **Health Check**: http://localhost:8000/api/v1/health/

### Step 6: Explore

Open the Graph Explorer UI at http://localhost:5173 to:
- **Overview**: Dashboard with graph statistics, entity distribution, and recent activity
- **Explore**: Search and browse entities with role-based personalization
- **Graph**: Interactive Cytoscape.js graph visualization with 5 layout algorithms
- **Lineage**: Trace data dependencies upstream and downstream
- **Glossary**: Navigate business terms and their relationships to data assets
- **Paths**: Find shortest, optimal, or all paths between entities
- **Governance**: Browse tags, categories, and run impact analysis
- **Patterns**: Discover usage patterns with template-based analysis
- **Health**: Graph quality dashboard with density trends and layer health
- **Context**: Visualize the 8-step context assembly pipeline with embedding strategy selection

## Architecture

### Two-Service Architecture

```
┌──────────────────────────────────────────────────────────────────────┐
│  Graph Explorer UI (React 19.2, Vite 7.2, TypeScript 5.9)          │
│  Tailwind CSS 4.1 │ Cytoscape.js 3.33 │ Recharts 3.7 │ cmdk 1.1   │
└──────────────────────────────────────────────────────────────────────┘
           │ proxies /api                          │ direct
┌──────────────────────────┐      ┌────────────────────────────────────┐
│  Graph API (port 8000)   │◄─────│  NL2SQL Service (port 8001)       │
│  25 FastAPI routers      │      │  Gemini 2.5-flash                  │
│  Neo4j storage           │      │  Graph API context via HTTP        │
└──────────────────────────┘      └────────────────────────────────────┘
```

- **Graph API** (`knowledge_extraction/api/main.py`) — core graph operations, context assembly, intelligence
- **NL2SQL Service** (`nl2sql_service/main.py`) — natural language to SQL, connects to Graph API via HTTP
- **Graph Explorer UI** (`ui/`) — React SPA, proxies API calls through Vite dev server

### Core Components

| Component | Description |
|-----------|-------------|
| **Extraction Plugins** | 6 pluggable extractors (BigQuery, dbt, Dataform, Dataplex x3) |
| **Entity Resolution** | Table-level + column-level cross-source linking via SAME_AS relationships |
| **Relationship Discovery** | Co-occurrence, structural, and pattern-based implicit relationship detection |
| **Confidence Scoring** | All relationships carry confidence; plugins set source-specific defaults |
| **Tag Propagation** | 5 transformation-aware rules (copy, hash, aggregate, filter, join) |
| **Personalization Engine** | 6 roles with role-specific scoring wired into fast/deep APIs |
| **Usage-Based Learning** | Feedback API, Bayesian confidence adjustment, pattern detection |
| **DualEmbeddingEngine** | Vertex AI embeddings for semantic similarity and discovery |
| **Context Assembly** | 8-step pipeline: concept extraction → graph traversal → embedding discovery → packaging |
| **Graph Health** | Quality scores, density trends, daily snapshots |
| **Graph Explorer UI** | 13 pages, 76 components, interactive Cytoscape.js visualization |

### Context Assembly Pipeline

The context generation endpoint (`POST /deep/context/generate`) runs an 8-step pipeline:

1. **Concept Extraction** — Multi-strategy: regex, embedding, LLM hybrid
2. **Graph Traversal** — Bidirectional search from matched entities
3. **Semantic Discovery** — Embedding-based similarity via DualEmbeddingEngine
4. **Result Merging** — Deduplication with hybrid confidence boost
5. **Column Pruning** — Remove irrelevant columns from context
6. **Subgraph Extraction** — Build focused subgraph around relevant entities
7. **Semantic Layer Integration** — Include dbt metrics, measures, and glossary terms
8. **Context Packaging** — Format for LLM consumption with provenance tracking

## Graph Explorer UI

A standalone React application in `ui/` providing interactive graph exploration:

| Page | Description |
|------|-------------|
| **Overview** | Dashboard with entity counts, relationship distribution, graph statistics |
| **Explore** | Entity search with filters, subtitles, "Show in Graph" navigation |
| **Graph** | Interactive Cytoscape.js visualization with 5 layouts (cose-bilkent, dagre, cola, etc.) |
| **Lineage** | Upstream/downstream lineage tracing with depth controls |
| **Glossary** | Tree navigation of business terms, categories, and definitions |
| **Paths** | Path finder (shortest, all, optimal) with score breakdowns |
| **Governance** | Tag browser, category management, impact analysis |
| **Patterns** | Template gallery for usage pattern discovery with suggestion dropdowns |
| **Health** | Quality gauge, trend charts, layer health matrix, feedback stats |
| **Context** | 8-step context assembly visualizer with embedding strategy selector |
| **NL2SQL Demo** | Natural language to SQL with clarification flow |
| **SQL Assistant** | Reactive SQL assistant with metric suggestions and click-to-apply cards |
| **NL2 Metadata** | Metadata exploration via natural language |

**UI shell features:**
- **WorkspaceRail** — Collapsible sidebar with Ctrl+1-9 navigation
- **CommandPalette** — Cmd+K global search
- **RoleSelector** — Switch between 6 persona roles
- **Dark/Light theme** — System-aware theme toggle
- **SAME_AS highlighting** — Dashed amber edges, sibling glow on node selection

## Evaluation Framework

The platform includes an automated evaluation framework for measuring context assembly quality:

- **75 business questions** across 6 personas with expected entity coverage
- **Dual feedback** — automated scoring + optional LLM-based analysis
- **Eval score tracker** with history CLI and trend visualization
- **Automated loop runner** (`scripts/run_eval_loop.sh`) for regression testing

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

## Project Structure

```
data-context-engine/
├── knowledge_extraction/     # Core extraction framework (~53k lines)
│   ├── api/                 # FastAPI app with 25 REST routers
│   ├── plugins/             # 6 extraction plugins (BigQuery, dbt, etc.)
│   ├── resolution/          # Entity resolution (table + column level)
│   ├── discovery/           # Relationship discovery (co-occurrence, structural, pattern)
│   ├── storage/             # Neo4j storage adapter
│   ├── context/             # 8-step context assembly pipeline
│   │   └── extraction_strategies/  # regex, embedding, LLM hybrid extractors
│   ├── embeddings/          # DualEmbeddingEngine, Vertex AI adapter
│   ├── traversal/           # Bidirectional search, relevance pruning
│   ├── pathfinder/          # Path algorithms (shortest, all, optimal)
│   ├── ontology/            # Ontology CRUD + exporters (YAML, SKOS, Dataplex)
│   ├── layers/              # 4-layer architecture (Business/Semantic/Logical/Physical)
│   └── cli.py               # Command-line interface
├── ui/                      # Graph Explorer UI (React 19, Vite 7, TypeScript 5.9)
│   └── src/
│       ├── pages/           # 13 pages (Overview, Explore, Graph, Lineage, etc.)
│       ├── components/      # 76 components (charts, graph, shell, patterns, etc.)
│       ├── api/             # 21 API service modules with TypeScript types
│       ├── contexts/        # React contexts (EntityDetail, Role)
│       └── hooks/           # Custom hooks
├── nl2sql_service/          # NL2SQL microservice (port 8001)
├── scripts/                 # Operational scripts
│   ├── start_neo4j.sh       # Start/stop Neo4j Docker container
│   ├── start_api.sh         # Start/stop Graph API (foreground or background)
│   ├── start_ui.sh          # Start/stop Graph Explorer UI
│   ├── daily_intelligence.sh # Batch: resolve → discover → enrich → health
│   ├── run_eval_loop.sh     # Automated context evaluation
│   └── deploy_platform.sh   # Platform deployment
├── tests/                   # 156 Python test files + 10 TypeScript test files
├── demo/                    # Demo resources
│   ├── data/                # Demo data documentation & generators
│   ├── dbt_projects/        # Example dbt projects
│   └── scripts/             # Data generation & extraction scripts
├── docs/                    # Architecture, design, and reference documentation
│   ├── architecture/        # Technical architecture specs
│   ├── design/              # Vision, use cases, PRDs
│   ├── guides/              # Development guides
│   ├── adr/                 # Architecture Decision Records
│   └── tdd/                 # Technical Design Documents
├── config/                  # Configuration templates
└── examples/                # Code examples
```

## Operational Scripts

| Script | Description |
|--------|-------------|
| `scripts/start_neo4j.sh` | Start/stop Neo4j Docker container (idempotent) |
| `scripts/start_api.sh` | Start Graph API (foreground, `--bg` for background, `--stop` to stop) |
| `scripts/start_ui.sh` | Start Graph Explorer UI dev server |
| `scripts/start_nl2sql.sh` | Start NL2SQL service |
| `scripts/daily_intelligence.sh` | Batch pipeline: entity resolution → discovery → enrichment → embedding generation → health snapshot |
| `scripts/load_demo_data.sh` | Load demo data and run intelligence pipeline |
| `scripts/run_eval_loop.sh` | Run automated context evaluation loop |
| `scripts/deploy_platform.sh` | Deploy platform to target environment |

## Use Cases

### Prevent Duplicate Data Models
Discover existing assets before building new ones. The graph reveals similar tables, shared lineage, and related models across your data platform.

### Intelligent Data Discovery
Find the right data based on semantic meaning, usage patterns, and quality metrics — enhanced by embedding-based similarity search.

### Lineage-Aware Impact Analysis
Understand how changes propagate through your data ecosystem with rich, multi-hop lineage traversal and tag propagation.

### Context for LLMs
Provide LLMs with dynamically assembled context packages: table relationships, business definitions, semantic layer metrics, common query patterns, and data quality indicators — all personalized by role.

### NL2SQL with Graph Context
Natural language to SQL powered by graph-traversed context packages that include relevant tables, columns, joins, business glossary terms, and dbt semantic layer metrics.

## Documentation

| Document | Description |
|----------|-------------|
| [CLAUDE.md](CLAUDE.md) | Development guidelines and project context |
| [Knowledge Extraction Architecture](docs/architecture/knowledge_extraction_architecture.md) | Technical architecture details |
| [Plugin Development Guide](docs/guides/plugin_development_guide.md) | How to create custom extractors |
| [Graph Exploration API](docs/architecture/graph_exploration_api.md) | API reference for querying the graph |
| [Technical Design](docs/architecture/technical_design.md) | Core algorithms and specifications |
| [Graph Explorer UI PRD](docs/design/GRAPH_EXPLORER_UI_PRD.md) | UI product requirements and design system |
| [Phase 22 TDD](docs/tdd/PHASE_22_GRAPH_EXPLORER_UI_TDD.md) | UI technical design (all sub-phases) |
| [Audit Report](docs/AUDIT.md) | Full codebase audit (2026-02-06) |
| [Remediation Plan](docs/REMEDIATION_PLAN.md) | Security vulnerability remediation plan |

## Development

```bash
# Run Python tests
python3 -m pytest tests/ -v

# Run E2E tests (requires Neo4j)
python3 -m pytest tests/e2e/ -v -o "addopts="

# Run UI tests
cd ui && npm test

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

**Next priority:**
- Extractor security hardening (Phase 18) — path traversal, SQL injection fixes

**Planned:**
- Additional storage backends (ArangoDB, PostgreSQL)
- More extraction plugins (Looker, Tableau, Airflow)
- Performance optimization for large graphs (1M+ nodes)
