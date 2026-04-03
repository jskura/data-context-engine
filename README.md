# Data Context Engine

> **This is not an official Google product.**

A platform that turns data catalog metadata into a searchable knowledge graph. Extracts entities and relationships from BigQuery, dbt, Dataform, and Dataplex, resolves them across systems, and exposes the graph through an LLM-powered search agent that assembles query-specific context.

[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](https://opensource.org/licenses/Apache-2.0)
[![Neo4j 5.x](https://img.shields.io/badge/Neo4j-5.x-green.svg)](https://neo4j.com/)

---

## What it does

1. **Extracts metadata** from 7 sources via plugins (BigQuery, BigQuery Usage Stats, dbt, Dataform, Dataplex Catalog, Dataplex Glossary, Dataplex Lineage)
2. **Builds a knowledge graph** in Neo4j — entities linked by SAME_AS, DEPENDS_ON, JOINED_ON, QUERIED_TOGETHER, and 40+ other relationship types
3. **Resolves entities across systems** — `bigquery:stripe.customers`, `dbt:stg_stripe__customers`, and `dataplex:entries/stripe_customers` become one connected cluster
4. **Searches the graph with an LLM agent** — Context Search (Gemini via Google ADK) dynamically queries the graph with 10 tools to assemble context for any natural language question

## Architecture

```
┌──────────────────────────────────────────────────────────────────┐
│  Graph Explorer UI (React / Vite / Cytoscape.js)                 │
│  18 pages · 80+ components · dark/light theme                    │
├──────────────────────────────────────────────────────────────────┤
│  Context Search Agent (Gemini 2.5 Flash / Google ADK)            │
│  10 graph tools · SSE streaming · structured JSON output         │
├──────────────────────────────────────────────────────────────────┤
│  Graph API (FastAPI · 29 routers · port 8000)                    │
│  Search · Traversal · Pathfinding · Export · Eval                │
├──────────────────────────────────────────────────────────────────┤
│  Knowledge Graph (Neo4j)                                         │
│  Entity Resolution · Relationship Discovery · Tag Propagation    │
├──────────────────────────────────────────────────────────────────┤
│  Extraction Plugins                                              │
│  BigQuery · dbt · Dataform · Dataplex (Catalog/Glossary/Lineage) │
└──────────────────────────────────────────────────────────────────┘
```

### Two-service design

| Service | Port | Role |
|---------|------|------|
| **Graph API** (`knowledge_extraction/api/`) | 8000 | Graph storage, search, traversal, context search agent |
| **NL2SQL Service** (`nl2sql_service/`) | 8001 | Natural language to SQL (consumes Graph API via HTTP) |

The NL2SQL service is an example consumer — it calls the Graph API for context, then generates SQL with Gemini. Any downstream tool can do the same.

## Quick start

### Prerequisites

- Python 3.11+
- Docker (for Neo4j)
- GCP credentials (Application Default Credentials for BigQuery/Dataplex)
- A dbt project with compiled `manifest.json` (for dbt extractor)

### 1. Start Neo4j

```bash
./scripts/start_neo4j.sh        # Docker, idempotent — skips if already running
```

Connection: `bolt://localhost:7687`, user `neo4j`, password `knowledge_graph_password`.

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Run extraction

Configure your sources in `config/plugins.yaml`, then:

```bash
# Extract from all configured sources
python -m knowledge_extraction.manager.cli extract --config config/plugins.yaml

# Run entity resolution + relationship discovery
./scripts/daily_intelligence.sh
```

### 4. Start the Graph API

```bash
./scripts/start_api.sh           # Foreground, port 8000
./scripts/start_api.sh --bg      # Background, logs to logs/api.log
```

API docs at http://localhost:8000/api/docs.

### 5. Start the UI

```bash
cd ui && npm install && npm run dev   # Port 5173, proxies /api to 8000
```

### 6. Query with Context Search

```bash
curl -X POST http://localhost:8000/api/v1/deep/context-search \
  -H "Content-Type: application/json" \
  -d '{"question": "What is our ARR by customer segment?", "user_role": "finance"}'
```

The agent calls `search_tables`, `browse_glossary`, `resolve_business_term`, `discover_joins`, etc. in parallel, then returns structured context: tables, columns, joins, metrics, business rules.

## Extraction plugins

| Plugin | Source | What's extracted |
|--------|--------|-----------------|
| `BigQueryExtractor` | BigQuery | Datasets, tables, views, columns, descriptions, row counts |
| `BigQueryUsageExtractor` | BigQuery INFORMATION_SCHEMA | Query patterns, join frequencies, co-occurrence |
| `DbtExtractor` | dbt manifest.json | Models, sources, tests, column lineage, documentation |
| `DataformExtractor` | Dataform SQLX | Models, assertions, dependencies |
| `DataplexCatalogExtractor` | Dataplex Catalog | Entry groups, entries, aspects, tags |
| `DataplexGlossaryExtractor` | Dataplex Glossary | Business terms, categories, synonyms, definitions |
| `DataplexLineageExtractor` | Dataplex Lineage | Process-level data lineage |

### Writing a custom plugin

```python
from knowledge_extraction.core.plugin_base import KnowledgeExtractorPlugin

class MyExtractor(KnowledgeExtractorPlugin):
    plugin_name = "my-source"

    def validate_connection(self) -> bool:
        return True

    def extract_entities(self):
        yield ExtractedEntity(entity_type="table", name="my_table", ...)

    def extract_relationships(self):
        yield ExtractedRelationship(source_id="a", target_id="b", relationship_type="DEPENDS_ON")
```

See [Plugin Development Guide](docs/guides/plugin_development_guide.md).

## Context Search agent

The fixed context assembly pipeline was replaced by an LLM agent (Gemini 2.5 Flash via [Google ADK](https://google.github.io/adk-docs/)) that dynamically searches the graph. The agent has 10 tools:

| Tool | What it does |
|------|-------------|
| `search_tables` | Keyword search over tables |
| `search_entities` | Search all entity types (tables, columns, glossary terms, metrics) |
| `find_similar_entities` | Vector embedding similarity search |
| `resolve_business_term` | Glossary lookup with role-based disambiguation |
| `get_table_columns` | Full schema for a table |
| `discover_joins` | JOINED_ON + QUERIED_TOGETHER edges |
| `find_graph_path` | Shortest path between entities |
| `browse_glossary` | Business glossary search |
| `get_example_queries` | Historical SQL using these tables |
| `get_sql_guidance` | Metric expressions, common filters |

The agent adapts search depth to question complexity: 2-3 tool calls for simple lookups, 10-15 with backtracking for multi-domain questions. Results stream via SSE.

## Graph Explorer UI

React application (`ui/`) with 18 pages:

| Page | What it shows |
|------|-------------|
| Overview | Entity counts, layer distribution, recent activity |
| Explore | Full-text search, entity detail panels |
| Graph | Cytoscape.js visualization — full graph + join paths modes, on-graph pathfinding |
| Lineage | Upstream/downstream lineage traversal |
| Glossary | Business glossary browser with term editor |
| Paths | Cross-system pathfinding, similarity analysis, duplicate detection |
| Governance | Tag browser, impact analysis |
| Patterns | Query pattern templates |
| Health | Graph quality score, density trends, layer health matrix |
| Benchmarks | Eval results — NL2Metadata, context assembly, score trends |
| Context | Context Search agent trace viewer with SSE streaming |
| Admin | Pipeline runner, extraction job management |
| Metadata Wizard | Inline description generation from graph context |
| MCP Playground | Tool catalog and live executor for MCP servers |

Tech: React 19, Vite 7, TypeScript 5.9, Tailwind CSS 4, Cytoscape.js 3.33, Recharts 3.7.

## Key features

### Entity resolution

Link-not-merge approach. Each source system keeps its own entities, connected by SAME_AS edges with confidence scores. Resolution rules: `BigQueryDbtRule` (table ↔ dbt_model), `BigQueryDataplexRule` (table ↔ catalog_entry), `GlossaryRule` (term → table DEFINES). Column resolution runs as Cypher post-processing.

### Relationship discovery

Structural analysis (foreign keys, naming), co-occurrence from query logs (QUERIED_TOGETHER), materialized join paths (JOINED_ON with frequency), substitution patterns. 40+ relationship types.

### Tag propagation

Transformation-aware rules along lineage edges:
- **Copy** — tags pass through, confidence 1.0
- **Hash** — PII becomes PII_ANONYMIZED, confidence 0.8
- **Aggregate** — row-level PII removed entirely
- **Filter** — tags pass through, confidence 0.9
- **Join** — most restrictive wins, confidence 0.85

### Role-based personalization

6 roles (Sales, Marketing, Finance, Engineering, Data, Executive). The search agent receives user role context and prioritizes role-relevant tables, metrics, and filter suggestions.

### Eval framework

Context assembly quality measured independently of SQL accuracy:
- **Table F1** — did we recommend the right tables?
- **Concept F1** — did we extract the right business concepts?
- **Column F1** — did we include the right columns?
- **Join coverage** — did we find the correct join paths?
- **Semantic coverage** — did we include business definitions?

85 benchmark questions across 11 intent categories, 3 difficulty tiers. Results persist to Neo4j for trend tracking.

## Project structure

```
data-context-engine/
├── knowledge_extraction/        # Core platform (318 Python files)
│   ├── api/                     #   FastAPI — 29 routers
│   ├── core/                    #   Models (31 entity types, 40+ relationship types)
│   ├── plugins/                 #   7 extraction plugins
│   ├── resolution/              #   Entity resolution (blocking → matching → linking)
│   ├── discovery/               #   Relationship discovery
│   ├── traversal/               #   Graph traversal + pathfinding
│   ├── context/                 #   Context assembly pipeline (legacy)
│   ├── context_search/          #   Context Search agent (ADK + Gemini)
│   ├── tags/                    #   Tag propagation engine
│   ├── personalization/         #   Role scorer
│   ├── ontology/                #   Ontology CRUD + exporters
│   ├── embeddings/              #   DualEmbeddingEngine (Vertex AI)
│   ├── eval/                    #   Eval framework + question sets
│   └── storage/                 #   Neo4j adapter
├── nl2sql_service/              # NL2SQL consumer service (80 Python files)
├── ui/                          # Graph Explorer UI (221 TypeScript files)
├── chrome-plugin/               # BigQuery Console side panel (23 TypeScript files)
├── tests/                       # 241 test files
├── scripts/                     # Operational scripts
├── config/                      # Plugin configuration
└── docs/                        # Architecture, design, TDDs
```

## Running tests

```bash
# Unit tests
python3 -m pytest tests/unit/ -v

# E2E tests (requires Neo4j)
python3 -m pytest tests/e2e/ -v -o "addopts="

# UI tests
cd ui && npx vitest run

# Context eval
python3 scripts/context_eval.py run
```

## Documentation

| Document | Description |
|----------|-------------|
| [QUICKSTART.md](docs/QUICKSTART.md) | Local deployment guide |
| [Knowledge Extraction Architecture](docs/architecture/knowledge_extraction_architecture.md) | Plugin architecture |
| [Graph Exploration API](docs/architecture/graph_exploration_api.md) | API reference |
| [Context Search PRD](docs/design/SUPER_SEARCH_PRD.md) | Agent-based context search design |
| [Plugin Development Guide](docs/guides/plugin_development_guide.md) | Writing custom extractors |
| [Graph Traversal PRD](docs/design/GRAPH_TRAVERSAL_PRD.md) | Pathfinding, context assembly |

## Contributing

Contributions welcome. See [CLAUDE.md](CLAUDE.md) for development conventions.

1. Fork the repository
2. Create a feature branch
3. Write a TDD before implementing
4. Add tests
5. Open a Pull Request

## License

Copyright 2026 Google LLC

Licensed under the Apache License, Version 2.0. See [LICENSE](LICENSE) for details.

> **This is not an official Google product.**
