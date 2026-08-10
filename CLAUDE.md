# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

**Knowledge Extraction & Graph Platform** - A modular, plugin-based system for extracting knowledge from multiple sources, building a comprehensive knowledge graph, and providing rich APIs for graph exploration.

**Current Focus:** The project has shifted focus from the full Context Curator vision to concentrate on three core capabilities:
1. **Knowledge Extraction** - Pluggable extractors for multiple data sources
2. **Graph Building** - Entity resolution, relationship discovery, and graph construction
3. **Graph Exploration** - Rich APIs for querying and exploring the knowledge graph

**Architecture Principle:** Modularity and pluggability are paramount. Every knowledge source is a plugin, allowing the system to grow incrementally without modifying core components.

**Current Status:** Core platform (Phases 1-19) ✅ | Graph intelligence (Phase 21) ✅ | Graph Explorer UI (Phase 22.1-22.6) ✅ | Chrome Plugin V1 ✅ | Graph viz redesign ✅ | Cross-system pathfinding ✅ | Dual-mode graph + on-graph pathfinding ✅.
- **200+ production files** in `knowledge_extraction/`, **220+ files** in `ui/src/`, **80 files** in `nl2sql_service/`, **33 files** in `chrome-plugin/`, **3,200+ tests**
- 6 extraction plugins (BigQuery, dbt, Dataform, Dataplex x3) -- all production quality
- 30 REST API routers, Neo4j storage, entity resolution, relationship discovery, traversal algorithms
- Confidence scoring, tag propagation, personalization, usage-based learning, graph health metrics -- all operational
- NL2SQL, Chat, Model Chat, SQL Assistant -- complete but **frozen** (use cases, not core product)
- **Phase 22 complete (22.1-22.6):** Graph Explorer UI -- 10 pages, 38+ components, 17 API services + Wizard ↔ Graph integration
- **Phase 22.5+ complete:** Embedding-enhanced context assembly -- semantic discovery via `DualEmbeddingEngine`, parallel execution, provenance tracking
- **Phase 22.6 complete:** Wizard ↔ Graph Integration -- inline generation, context overlays, draft review, bulk accept/publish to BQ/Dataplex
- **Chrome Plugin V1 complete:** BigQuery Console side panel -- 10 React components, service worker, content scripts in `chrome-plugin/`
- **Graph visualization redesign complete:** Ring-style nodes, muted palette, neighborhood focus, hover tooltips, comprehensive legend
- **Cross-system pathfinding complete:** SAME_AS expansion, relationship type exclusion, meaningful semantic paths
- **Glossary synonym extraction complete:** Synonym-enriched embeddings for improved search
- **Context projection complete:** Component-selectable context projection for CA Service and NL2SQL consumers
- **Dual-mode graph visualization complete:** Full Graph / Join Paths toggle, frequency-driven edge opacity, on-graph pathfinding
- **Ontology Editor UI complete:** Full CRUD for glossaries/categories/terms, relationship management, Dataplex sync panel, export modal, graph context menu linking
- **Codebase audit:** See `docs/AUDIT.md` for full assessment (2026-02-06)

### Strategic Guardrail (2026-02-06)
- **DO NOT** add features to `nl2sql_service/`, `demo/browser/`, or chat interfaces
- **DO** focus on `knowledge_extraction/` -- graph intelligence is the core product
- NL2SQL, Chat, SQL Assistant are example consumers, not the product
- Use cases benefit automatically from graph improvements (they consume via HTTP API)

### Completed Graph Intelligence Features (Phase 21)

1. **Confidence Scoring** ✅ - Every relationship carries confidence; plugins set source-specific defaults
2. **Tag Propagation** ✅ - 5 transformation-aware rules (copy, hash, aggregate, filter, join) + column pattern tagger
3. **Dense Graph Construction** ✅ - Usage ingestion, co-occurrence, JOINED_ON materialization, CLI `enrich`/`discover`/`resolve`
4. **Personalization Engine** ✅ - 6 roles, role scorer, wired into fast/deep APIs
5. **Usage-Based Learning** ✅ - Feedback API, Bayesian confidence adjuster, pattern detector, LLM analyzer
6. **Graph Health Metrics** ✅ - Quality score, density trends, daily snapshots
7. **API Enrichment** ✅ - 6 pattern templates, impact analysis, 3 export formats (Cytoscape, GraphML, D3)

### Completed: Graph Explorer UI (Phase 22.1-22.6)

A standalone React application in `ui/` with 10 pages, 38+ components, 27 API service modules:
- **22.1** ✅: Core Shell + Overview + Explore (WorkspaceRail, CommandPalette, RoleSelector, EntityDetailPanel, 4 chart components)
- **22.2** ✅: Graph Explorer + Lineage + Glossary (shared GraphCanvas with Cytoscape.js, 5 layout algorithms, EdgeDetail, GlossaryTreeNav)
- **22.3** ✅: Paths & Similarity (PathVisualizer, PathScoreBreakdown, SimilarityResults, EntityComparison, DuplicatesList)
- **22.4** ✅: Governance + Patterns + Health (TagCategoryBrowser, TemplateGallery, QualityGauge, TrendChart, LayerHealthMatrix, FeedbackStats)
- **22.5+** ✅: Context Assembly Visualizer + Embedding-Enhanced Discovery (Context page, 8-step pipeline, semantic discovery via `DualEmbeddingEngine`, `DiscoverySource` provenance, parallel `asyncio.gather()` execution)
- **22.6** ✅: Wizard ↔ Graph Integration (inline generation popovers, context overlays on GraphCanvas, draft review panel, confidence breakdown, bulk accept/publish to BQ/Dataplex)

**Tech**: React 19.2, Vite 7.2, TypeScript 5.9, Tailwind CSS 4.1, Cytoscape.js 3.33 (+ cose-bilkent, dagre, cola), Recharts 3.7, cmdk 1.1, Axios 1.13
**Docs**: `docs/design/GRAPH_EXPLORER_UI_PRD.md`, `docs/tdd/PHASE_22_GRAPH_EXPLORER_UI_TDD.md`, `docs/design/WIZARD_GRAPH_INTEGRATION_PRD.md`, `docs/tdd/PHASE_22_6_WIZARD_GRAPH_INTEGRATION_TDD.md`

### UI Development (ui/)

- `cd ui && npm install && npm run dev` -- dev server on port 5173, proxies `/api` to port 8000
- All 11 pages implemented and routed: Overview, Explore, Graph, Lineage, Glossary, Paths, Governance, Patterns, Health, Benchmarks, MCP Playground (tool catalog, live executor, setup guide)
- Shell: WorkspaceRail (collapsible sidebar, Ctrl+1-9 nav), CommandPalette (Cmd+K), RoleSelector (6 roles), dark/light theme
- Shared GraphCanvas component (Cytoscape.js) reused by Graph, Lineage, and Governance pages
- 27 API service modules in `ui/src/api/` with TypeScript types matching backend Pydantic models
- Global EntityDetailPanel (right slide-out) via EntityDetailContext
- RoleContext injects role into all API requests via axios interceptor
- Frontend tests in `ui/src/test/` (vitest + testing-library)
- `entityTypeToLayer()` in `ui/src/lib/colors.ts` maps entity types to layers (physical/logical/semantic/business/metadata) -- keep in sync with new entity types
- `layerToShape()` maps layers to Cytoscape shapes: physical=ellipse, logical=round-rectangle, semantic=diamond, business=hexagon
- **Graph visualization redesign**: Ring-style nodes (transparent center + colored ring), muted neutral palette, click-to-focus neighborhood highlighting with dimming, hover tooltips, box selection, 200ms smooth transitions. See `docs/design/GRAPH_VISUALIZATION_REDESIGN.md`
- SAME_AS edges rendered as dashed amber lines; clicking a node highlights SAME_AS siblings with amber glow

### Chrome Plugin Development (chrome-plugin/)

- `cd chrome-plugin && npm install && npm run build` -- builds to `dist/`, load as unpacked extension in Chrome
- Manifest V3 with Side Panel API, 2 content scripts (MAIN + ISOLATED worlds), service worker
- Side panel: React 19 + Vite 6 + Tailwind 4, 10 components, connects to Graph API at `http://127.0.0.1:8000`
- Content scripts detect CodeMirror (CM6/CM5), Monaco, textarea, contenteditable editors with Shadow DOM traversal
- Service worker: per-tab state, debounced SQL parsing, chrome.storage.session cache, batch API calls
- Panel makes direct API calls via `fetch()` (resilient to service worker port disconnection)
- Diagnostics panel (`?` button): API health check, manual SQL input, message log
- **SSH tunnel for remote API**: `gcloud compute ssh ... -- -NL 8000:localhost:8000`
- See `chrome-plugin/README.md` for full details

### Primary Development Priorities

1. **Chrome Plugin editor detection** - Content script may not detect BQ SQL Studio editor on all versions
2. **UI verification & polish** - E2E testing of all 9 pages against live Graph API
3. **Graph densification** - Run `scripts/daily_intelligence.sh` to grow relationships

## Architecture Quick Reference

### Two-Service Architecture
- **Graph API** (`knowledge_extraction/api/main.py`) -- port 8000, 30 REST routers
- **NL2SQL Service** (`nl2sql_service/main.py`) -- port 8001, 12 REST routers
- NL2SQL connects to Graph API via HTTP (`GraphAPIClient`), not direct imports
- Only 5 direct imports from `knowledge_extraction` (behavioral storage) -- see `docs/AUDIT.md`

### Core Packages (knowledge_extraction/)
- `core/` -- Models (31 entity types, 40+ relationship types), plugin base, storage abstraction
- `storage/` -- Neo4j adapter (929 lines, batch ops, retries, transactions)
- `plugins/` -- 6 extractors (BigQuery, dbt, Dataform, Dataplex catalog/lineage/glossary)
- `resolution/` -- Entity resolution (blocking → matching → merging pipeline)
- `discovery/` -- Relationship discovery (structural, pattern, co-occurrence strategies)
- `traversal/` -- Bidirectional search, relevance pruning, indexed entry points
- `pathfinder/` -- Path algorithms (shortest, all, optimal) with multi-factor scoring, cross-system entity expansion (SAME_AS + same-name peers), relationship type exclusion (CONTAINS, HAS_COLUMN filtered by default)
- `context/` -- 7-step context assembly (concept extraction → graph traversal → packaging) + multi-strategy extraction (`extraction_strategies/` subpackage)
- `ontology/` -- Ontology CRUD + exporters (YAML, SKOS, Dataplex). See `docs/design/ONTOLOGY_EDITOR_PRD.md`, `knowledge_extraction/ontology/README.md`
- `layers/` -- 4-layer architecture (Business, Semantic, Logical, Physical)
- `nl2metadata/` -- LLM-driven metadata Q&A agent (ADK + Gemini, 17 Graph API tools); exposed via `POST /api/v1/nl2metadata/ask`, multi-turn via `conversation_id`
- `api/` -- FastAPI routers, services, repositories (full CRUD + traversal + search); includes guarded read-only `POST /api/v1/query/cypher` (write/procedure blocking, 1000-row cap, 10s timeout)

### Neo4j Setup (Required for Running the Platform)

Neo4j runs as a Docker container. **Before running extraction, the API, or integration tests, Neo4j must be running.**

```bash
# Start Neo4j (idempotent — skips if already healthy)
./scripts/start_neo4j.sh

# Stop Neo4j
sudo docker compose down

# Verify it's running
sudo docker inspect -f '{{.State.Health.Status}}' knowledge-graph-neo4j
```

**Connection details** (used by `.env`, `config/plugins.yaml`, and `docker-compose.yml`):
| Setting | Value |
|---------|-------|
| Bolt URI | `bolt://localhost:7687` |
| HTTP Browser | `http://localhost:7474` |
| User | `neo4j` |
| Password | `knowledge_graph_password` |
| Database | `neo4j` |

**If Docker is not installed**, install it first:
```bash
sudo apt-get update && sudo apt-get install -y ca-certificates curl gnupg
sudo install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/debian/gpg | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
sudo chmod a+r /etc/apt/keyrings/docker.gpg
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/debian $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt-get update && sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
sudo systemctl start docker
```

**Data persistence**: Neo4j data is stored in the `neo4j_data` Docker volume. `docker compose down` preserves data; `docker compose down -v` deletes it.

### Running Services

```bash
./scripts/start_neo4j.sh              # Start Neo4j (Docker, idempotent)
./scripts/start_neo4j.sh --stop       # Stop Neo4j (preserves data)
./scripts/start_api.sh                # Graph API foreground (port 8000)
./scripts/start_api.sh --bg           # Graph API background (logs to logs/api.log)
./scripts/start_api.sh --stop         # Stop background API
./scripts/start_ui.sh                 # UI dev server foreground (port 5173)
./scripts/start_ui.sh --bg            # UI background (logs to logs/ui.log)
./scripts/start_ui.sh --stop          # Stop background UI
./scripts/daily_intelligence.sh       # Batch pipeline: resolve → discover → enrich → embeddings → health snapshot
```

### Neo4j RelationshipType Gotcha

`RelationshipType` is `(str, Enum)` -- `str()` produces `RelationshipType.DEPENDS_ON` (with class prefix).
Neo4j stores relationship types with this full name (backtick-escaped).
In Cypher queries, use `WHERE type(r) CONTAINS 'DEPENDS_ON'` instead of `MATCH ()-[r:DEPENDS_ON]->()`.

### Additional Neo4j Cypher Gotchas

- `id()` is deprecated in Neo4j 5+ -- use `elementId()` instead
- Cannot chain `WHERE` after a `MERGE` pattern -- restructure with `WITH` before the `MERGE`
- Backtick relationship types in Cypher: `` [:`RelationshipType.SAME_AS`] `` (not `:SAME_AS`)

### ConceptExtractor Rename Gotcha

`ConceptExtractor` in `context/extraction.py` is now the **orchestrator** (manages strategies + fallback). The original regex-based extractor was renamed to `RegexConceptExtractor`. Tests that call `_normalize_concept()`, `ABBREVIATIONS`, or iterate `extract()` result directly must use `RegexConceptExtractor`. The orchestrator's `extract()` returns `ExtractionResult` (not a list) -- access concepts via `.concepts`.

### API Response Shape Gotchas

- `/fast/search` returns flattened dicts (`{ name, entity_type, entity_id, ... }`), not wrapped results like `/search` (`{ entity, score, matched_fields }`). Uses `total_found` not `total`.
- `/layers/health` returns `{ layers: Record<string, LayerHealth> }` (dict keyed by layer name), not an array. Fields use `_score` suffix (`coverage_score`, not `coverage`).
- `/export/cytoscape` returns untyped dict (no Pydantic model) -- matches `CytoscapeExport` interface but has no backend schema validation.

### Testing Commands

- `python3 -m pytest tests/e2e/ -v -o "addopts="` -- run E2E tests (override project addopts)
- E2E tests marked `@pytest.mark.requires_neo4j` -- need Neo4j running
- E2E graph fixtures use real `DbtExtractor` output from `tests/fixtures/dbt/modern_saas_analytics/`
- `pip install --break-system-packages <pkg>` -- required on this system (externally managed Python)

### Entity Resolution Strategy

- **Link, not merge** (ADR-004, ADR-011) -- entities kept separate, connected by SAME_AS relationships
- **Table-level**: `BigQueryDbtRule` (table↔dbt_model), `BigQueryDataplexRule` (table↔catalog_entry), `GlossaryRule` (term→table DEFINES)
- **Source-level**: `column_resolution.py` links dbt_source → BigQuery table by dataset.table name match
- **Column-level**: `column_resolution.py` matches columns by name across SAME_AS-linked parent tables
- Pipeline order: table resolution → column resolution → relationship discovery → health snapshot
- Column resolution runs as Cypher-based post-processing (not through generic blocking/matching pipeline)

### Graph Health (as of 2026-02-08)
- 417 entities, 900+ relationships (growing as pipelines run)
- 117 SAME_AS links (91 column↔column, 15 catalog_entry→table, 11 dbt_source→table)
- All intelligence features operational: confidence, tags, personalization, feedback, health
- Graph health dashboard: `GET /api/v1/graph/health`
- **Densify**: Run `scripts/daily_intelligence.sh`

## Core Concepts

### Primary Objectives

1. **Dynamic Context Generation** - Context assembled on the fly per query based on who/what/history/freshness (not static semantic layer)
2. **Instant Semantic Model Generation** - NL question → graph traversal → virtual semantic model → optimized query → results
3. **Knowledge Graph Curation** - Dense interconnected mesh ("web") from data infrastructure metadata
4. **LLM-Optimized Metadata** - Documentation structured for LLM consumption (redundancy, examples, ambiguity resolution)
5. **Intelligent Classification** - Rule-based + similarity-based with lineage-aware tag propagation

### Target Use Cases (see docs/design/use_cases.md)
- **Data Engineering**: Duplicate model prevention, source discovery, pattern-based development
- **Smart Data Catalog**: Context-aware table discovery, quality-based selection, semantic search
- **NL2SQL Support**: Personalized query context, ontology resolution, join path discovery
- **Metadata Enrichment**: Rule-based classification, business term mapping, documentation generation

### Personalization

6 roles (Sales, Marketing, Finance, Engineering, Data, Executive). Same question returns fundamentally different context per role. 4 context layers: identity, historical, behavioral, learned. See `docs/design/vision.md` for details.

### Primary Integration: Google Conversational Analytics

Context packages: schema definitions, semantic layer, sample queries, business rules.

## Design Principles

1. **Dense Graph**: 10x more relationships than traditional metadata; interconnected "web" with cross-domain connections
2. **Confidence Scoring**: All auto-generated metadata includes confidence scores; enables explainable recommendations
3. **Personalization**: Context varies by role/department/history; same question → different answers per user
4. **Learning from Usage**: Query patterns, co-occurrence, substitution preferences improve recommendations over time
5. **LLM-First Documentation**: Structure metadata for LLM consumption (redundancy, examples, ambiguity resolution)
6. **Lineage-Aware Everything**: Tag propagation, quality, impact analysis all leverage the lineage graph
7. **Tag Inheritance is Transformation-Aware**: copy→100% inherit, hash→PII_ANONYMIZED, aggregate→remove PII, join→most restrictive wins

See `docs/design/vision.md`, `docs/design/challenges.md`, `docs/architecture/technical_design.md` for full details.

## Plugin Development

Plugin interface: `KnowledgeExtractorPlugin` in `knowledge_extraction/core/plugin_base.py`
- `validate_connection()`, `extract_entities()`, `extract_relationships()`, `get_extraction_metadata()`
- Use generators (yield, don't collect in memory). Handle failures gracefully. Include confidence scores.
- See `docs/guides/plugin_development_guide.md` for full guide

## Reference Documents

### Demo Data & Test Fixtures
- **demo/data/README.md**: Consolidated hub for all demo, test, and sample data sets
- **demo/data/DEMO_DATA_INDEX.md**: Complete inventory of all data files and their locations
- **demo/data/DEMO_DATA_OPERATIONS_MANUAL.md**: Step-by-step instructions for generating and using demo data
- **demo/data/BUSINESS_QUESTIONS.md**: 63 ambiguous business questions for testing NL2SQL disambiguation and graph traversal

### Strategic Documents
- **docs/AUDIT.md**: Full codebase audit with findings and recommendations (2026-02-06)
- **docs/IMPLEMENTATION_PLAN.md**: Updated plan with Phase 21 graph intelligence tasks

### Current Focus Documents
- **docs/architecture/knowledge_extraction_architecture.md**: Complete plugin-based architecture for knowledge extraction
- **docs/guides/plugin_development_guide.md**: Comprehensive guide for creating custom extraction plugins
- **docs/architecture/graph_exploration_api.md**: Full API specification for graph querying and exploration
- **docs/design/GRAPH_EXPLORER_UI_PRD.md**: Phase 22 product requirements, user journeys, design system
- **docs/design/GRAPH_TRAVERSAL_PRD.md**: Complete graph traversal system docs (pathfinding, context assembly, entry points)
- **docs/design/GRAPH_VISUALIZATION_REDESIGN.md**: Ring nodes, neighborhood focus, muted palette design spec
- **docs/design/WIZARD_GRAPH_INTEGRATION_PRD.md**: Phase 22.6 wizard ↔ graph integration PRD
- **docs/design/CONSUMER_PROJECTION_MIGRATION_PRD.md**: Context projection for CA Service and NL2SQL
- **docs/design/ONTOLOGY_EDITOR_PRD.md**: Ontology editor CRUD, relationships, pluggable export (YAML, Dataplex, SKOS)
- **docs/tdd/PHASE_22_GRAPH_EXPLORER_UI_TDD.md**: Phase 22 technical design (all 5 sub-phases)
- **docs/tdd/PHASE_22_6_WIZARD_GRAPH_INTEGRATION_TDD.md**: Phase 22.6 wizard integration TDD
- **docs/tdd/PHASE_22_IMPLEMENTATION_TDD.md**: Phase 22.2-22.4 implementation spec (verified types, API modules, component specs)
- **docs/tdd/PHASE_22_HANDOFF_PROMPT.md**: Developer agent handoff context for Phase 22.2-22.4

### Concept Extraction & Eval Documents
- **docs/design/CONCEPT_EXTRACTION_STRATEGIES_PRD.md**: Multi-strategy extraction PRD (regex, embedding, llm_hybrid)
- **docs/tdd/CONCEPT_EXTRACTION_STRATEGIES_TDD.md**: Full TDD (~3,200 lines, 20 sections)
- **docs/design/BENCHMARKING_PRD.md**: Eval/benchmarking framework PRD
- **docs/design/CONTEXT_PACKAGE_EVAL_PRD.md**: Context package assembly evaluation PRD
- **docs/design/CONTEXT_RECALL_IMPROVEMENT_PRD.md**: Context recall via reverse traversal + column-name search
- **docs/design/CONTEXT_ASSEMBLY_CALIBRATION_PRD.md**: Pipeline calibration for table discovery
- **docs/design/QUERY_INTENT_LEARNING_PRD.md**: Phase 24 — query intent reconstruction

### Original Vision Documents
- **docs/design/vision.md**: Original comprehensive platform vision
- **docs/design/use_cases.md**: Detailed use cases (now focusing on UC1.1, UC1.2, and UC2.1)
- **docs/design/delta.md**: Additional insights from project discussions

### Analysis and Planning
- **docs/design/challenges.md**: Realistic assessment of challenges and mitigation strategies
- **docs/architecture/technical_design.md**: Core algorithms and technical specifications
- **docs/design/mvp_spec.md**: Initial MVP focused on duplicate model prevention

## Development Phases

### Completed (Phases 1-19)
- Core platform, 6 extractors, Neo4j, REST API, entity resolution, relationship discovery
- NL2SQL pipeline, Chat, Model Chat, SQL Assistant (use cases -- now frozen)
- See `docs/IMPLEMENTATION_ARCHIVE.md` for full history

### Completed: Phase 21 -- Graph Intelligence Layer (2026-02-07)
- 21.1: ✅ Confidence scoring infrastructure
- 21.2: ✅ Entity resolution activation + cross-system links
- 21.3: ✅ Tag propagation engine (5 rules + column pattern tagger)
- 21.4: ✅ Dense graph construction (usage ingestion, co-occurrence, JOINED_ON column→column join paths)
- 21.5: ✅ Personalization engine (6 roles)
- 21.6: ✅ Usage-based learning loop (feedback API, confidence adjuster, pattern detector)
- 21.7: ✅ Graph health metrics (quality score, density trends)
- 21.8: ✅ API enrichment (patterns, impact, export)
- Automation: `scripts/daily_intelligence.sh` orchestrates the full pipeline
- See `docs/IMPLEMENTATION_PLAN.md` for full details

### Completed: Phase 22 -- Graph Explorer UI + Context Assembly (2026-02-08 → 2026-03-10)
- 22.1: ✅ Core Shell + Overview + Explore (WorkspaceRail, CommandPalette, RoleSelector, charts)
- 22.2: ✅ Graph Explorer + Lineage + Glossary (GraphCanvas shared Cytoscape.js component, 5 layouts)
- 22.3: ✅ Paths & Similarity (path finder, similarity analysis, duplicate detection)
- 22.4: ✅ Governance + Patterns + Health (tag browser, impact analysis, pattern templates, quality dashboard)
- 22.5+: ✅ Context Assembly + Embedding Discovery (Context page, 8-step pipeline viewer, semantic discovery, provenance tracking)
- 22.6: ✅ Wizard ↔ Graph Integration (inline generation, context overlays, draft review, bulk accept/publish to BQ/Dataplex)
- 81+ TypeScript files in `ui/src/`: 11 pages, 38+ components, 17 API services, 3 hooks, 3 contexts
- See `docs/tdd/PHASE_22_IMPLEMENTATION_TDD.md`, `docs/tdd/PHASE_22_6_WIZARD_GRAPH_INTEGRATION_TDD.md`

### Completed: Chrome Plugin V1 -- BigQuery Console Side Panel (2026-03-05)

Chrome extension (`chrome-plugin/`) providing a side panel alongside BigQuery Console with real-time SQL context:
- **33 files**: 10 React components, service worker, 2 content scripts, API client, cache, SQL parser, shared types
- **Backend**: `POST /fast/batch` endpoint (combines table search + joins + columns), `GET /fast/tables/list`, `GET /fast/terms/list`
- **CORS**: `allow_origins=["*"]` in `knowledge_extraction/api/config.py` for chrome-extension:// support
- **Dual content scripts**: MAIN world (reads/writes CodeMirror via `cmView.view`) + ISOLATED world (bridges to chrome.* APIs)
- **Editor detection**: CM6 → CM5 → Monaco → textarea → DOM fallback, with Shadow DOM traversal and polling backup
- **Resilient panel**: Direct API calls via `fetch()` alongside service worker port; auto-reconnect on disconnect
- **Diagnostics**: `?` button toggles API health check, manual SQL input, message log
- **Tech**: React 19, Vite 6, Tailwind 4, TypeScript 5.6, Chrome Manifest V3
- **Build**: `cd chrome-plugin && npm install && npm run build` → `dist/` → Load Unpacked in Chrome
- **Docs**: `docs/design/CHROME_PLUGIN_PRD.md`, `docs/tdd/CHROME_PLUGIN_TDD.md`, `docs/design/CHROME_PLUGIN_UX_SPEC.md`, `chrome-plugin/README.md`
- **Known issue**: Editor detection may not work on all BQ Console versions; use diagnostics manual SQL input as workaround

### Completed: Phase 22.6 -- Wizard ↔ Graph Integration (2026-03-10)

The Metadata Wizard is now integrated with the Graph Explorer, enabling inline description generation from graph context:
- **Backend**: `knowledge_extraction/wizard/` -- WizardService, ContextAssembler, DraftStore, JobManager
- **API**: `POST /wizard/generate`, `POST /wizard/drafts/accept-all`, `POST /wizard/publish-all`
- **Bulk publish**: Accepts all pending drafts and publishes to BigQuery + Dataplex via `CatalogServiceClient`
- **UI components**: InlineGenerationPopover, ContextDetailPanel, DraftReviewPanel, ConfidenceBreakdown, WizardActivityTicker
- **Graph overlays**: Context source highlighting on GraphCanvas nodes, right-click → "Generate description"
- **Docs**: `docs/design/WIZARD_GRAPH_INTEGRATION_PRD.md`, `docs/tdd/PHASE_22_6_WIZARD_GRAPH_INTEGRATION_TDD.md`

### Completed: Graph Visualization Redesign (2026-03-10)

Complete visual overhaul of the GraphCanvas component:
- **Ring-style nodes**: Transparent center (12% fill) + colored ring (2.5px border), 16-28px by degree. Shapes now distinguishable.
- **Muted neutral palette**: Steel blue (physical), sage (logical), warm sand (semantic), lavender (business), cool gray (metadata)
- **Neighborhood focus**: Click a node → all elements dim to 8% → clicked node + 1-hop neighbors highlight at full opacity
- **Hover tooltips**: HTML overlay with layer badge, name, canonical ID, connection count
- **Edge cleanup**: Uniform slate color, 0.35 opacity, confidence encoded in width only (no rainbow gradients)
- **Smooth transitions**: 200ms on all opacity/border changes
- **Docs**: `docs/design/GRAPH_VISUALIZATION_REDESIGN.md`

### Completed: Dual-Mode Graph Visualization & On-Graph Pathfinding (2026-03-26)

Two visualization modes on the Graph page with integrated pathfinding:
- **Full Graph mode** (default): All entity types, all relationship types, current ring-node styling
- **Join Paths mode**: Physical-layer tables only, `JOINED_ON` + `QUERIED_TOGETHER` edges, frequency-driven opacity (logarithmic scale)
- **Mode toggle**: Segmented control in GraphControls, URL-persisted (`?mode=joins`), cached data per mode (instant toggle)
- **On-graph pathfinding**: Select two nodes → path highlighted with warm sand `#C4A46C` color. Available in both modes.
  - Full mode: general pathfinder (all relationship types)
  - Join mode: restricted to `JOINED_ON` + `QUERIED_TOGETHER` only
- **PathResultOverlay**: Bottom-center overlay with hop count, score, path breadcrumb, Prev/Next, "Open in Paths" link
- **Edge hover tooltip** (joins mode): HTML overlay with frequency, join type breakdown, confidence, last seen
- **Context menu**: "Find Paths From/To Here" actions with source-set indicator
- **Paths page pre-fill**: URL params `?from=X&to=Y&tab=join-paths&tables=A,B,C`
- **Backend**: `GET /export/cytoscape/joins` endpoint with `max_frequency`, `total_join_frequency`, warnings
- **Docs**: `docs/design/GRAPH_VISUALIZATION_REDESIGN.md` (sections 13-19), `docs/tdd/GRAPH_DUAL_MODE_PATHFINDING_TDD.md`

### Completed: Cross-System Pathfinding (2026-03-17)

Pathfinder algorithms now bridge across source systems transparently:
- **SAME_AS expansion**: Source/target entities expanded via SAME_AS siblings + same-name peers before pathfinding
- **Relationship exclusion**: CONTAINS, HAS_COLUMN, HAS_ASPECT, and internal system rels (OFFERED_TABLE, USED_TABLE, etc.) excluded by default
- **Result**: Paths like `dim_customers → glossary:customer → RELATED_TO → glossary:account → dim_accounts` instead of nonsensical containment paths
- **Override**: Callers can pass explicit `relationship_types` to include excluded types
- **Docs**: Updated `docs/design/GRAPH_TRAVERSAL_PRD.md` (sections 5.2-5.3, design decisions 9-10)

### Completed: Glossary Synonym Extraction (2026-03-12)

- Dataplex glossary extractor now extracts synonyms from glossary term descriptions
- Synonyms embedded alongside primary terms for improved semantic search
- `DualEmbeddingEngine` generates embeddings for synonym forms
- **Docs**: Updated `docs/design/GRAPH_EXPLORER_UI_PRD.md`

### Completed: Context Projection (2026-03-08)

Component-selectable context projection for downstream consumers:
- `knowledge_extraction/context/projector.py` -- Projects full context packages into consumer-specific subsets
- `knowledge_extraction/context/projection_models.py` -- Component selection models
- API: `POST /deep/context/generate` accepts projection parameters
- CA Service and NL2SQL migrated to use projected context (`4a4432f`)
- **Docs**: `docs/design/CONSUMER_PROJECTION_MIGRATION_PRD.md`, `docs/tdd/CONSUMER_PROJECTION_MIGRATION_TDD.md`

### Vertex AI Embeddings (2026-02-15)

Embedding generation switched from mock/fake embeddings to real Vertex AI:
- `GeminiEmbeddingAdapter` tries Vertex AI (ADC auth) first, falls back to `google-generativeai` (API key)
- Model: `text-embedding-005`
- Embedding vectors stripped from API responses centrally (`EntityResponse._sanitize_properties()`) — 53KB→2.5KB per response
- `use_mock_gemini=False` in all dependency injection sites; `DualEmbeddingEngine` still falls back to mock if Vertex AI init fails
- `GOOGLE_CLOUD_PROJECT` exported from `gcloud config` in `start_api.sh`

### Google LLM Provider: google-genai SDK (2026-03-09)

The LLM provider (`knowledge_extraction/llm/providers/google.py`) was rewritten from `google.generativeai` to the new `google-genai` SDK:
- Uses **Vertex AI ADC** authentication (no API key needed)
- Supports Gemini 2.5 Pro and 2.5 Flash models
- Required for wizard generation jobs to work in GCP environments

### Embedding-Enhanced Context Assembly (Phase 22.5+)

The context generation pipeline (`POST /deep/context/generate`) now includes embedding-based semantic discovery:
- **`DiscoverySource` enum** (`keyword`/`embedding`/`hybrid`) on `GlossaryTermMatch`, `TableRecommendation`, `SemanticMapping`
- **`_discover_via_embeddings()`** calls `DualEmbeddingEngine.find_similar_by_text()` in parallel with graph traversal via `asyncio.gather()`
- **`_merge_results()`** deduplicates, marks entities found by both paths as `HYBRID` with 10% confidence boost
- **Graceful degradation**: `embedding_engine` is `Optional`; pipeline works identically without it
- **UI**: 8-step pipeline (Semantic Discovery at step 3), purple/green discovery badges, purple-bordered graph nodes, "Semantic Matches" stat card
- **No API breakage**: Embedding data in `context_package.metadata` — existing consumers unaffected

### Multi-Strategy Concept Extraction (2026-02-11)

The context extraction step now supports three configurable strategies with automatic fallback:
- **`regex`** (default) -- Zero-dependency pattern matching via `RegexConceptExtractor` (43 patterns, 18 abbreviation expansions)
- **`embedding`** -- Vector similarity search via Neo4j `semantic_embedding_index` + phrase embedding cache
- **`llm_hybrid`** -- LLM structured extraction (Gemini JSON mode) + grounding verification against graph + supplemental embedding search
- **Fallback chain**: `llm_hybrid` → `embedding` → `regex` (automatic on timeout or empty results)
- **API**: `POST /deep/context/generate` accepts `extraction_strategy` parameter
- **Orchestrator**: `ConceptExtractor` in `context/extraction.py` manages strategies; old class renamed to `RegexConceptExtractor`
- **Package**: `knowledge_extraction/context/extraction_strategies/` (8 files: base, config, calibration, regex, embedding, vocabulary, llm_hybrid)
- **`BusinessConcept` extended**: `extraction_source`, `matched_entity_id`, `grounding_score`, `reasoning` fields (all optional, backward-compatible)
- **Docs**: `docs/design/CONCEPT_EXTRACTION_STRATEGIES_PRD.md`, `docs/tdd/CONCEPT_EXTRACTION_STRATEGIES_TDD.md`

### Eval & Benchmarking Framework (Phase 23 -- complete)

Evaluation framework for measuring graph traversal and context assembly quality:
- **`knowledge_extraction/eval/`** -- Base evaluator, graph traversal evaluator, context assembly evaluator, question sets (YAML), storage, reporter, score tracker
- **API**: `knowledge_extraction/api/routers/eval.py` -- eval endpoints for triggering runs and viewing results
- **UI**: `ui/src/pages/Benchmarks.tsx` + 11 components in `ui/src/components/benchmarks/` (KPICard, QuestionsTable, RunCompare, DiffTable, RegressionAlerts, RoleHeatmap, ScoreTrendChart, etc.)
- **Scripts**: `scripts/eval_loop.py` -- NL2SQL eval loop; `scripts/context_eval.py` -- context assembly eval CLI
- **Neo4j persistence**: All eval types (NL2SQL, graph traversal, context assembly) persist to `eval` database via `EvalStorageAdapter`. Context eval stores extra properties: `mean_composite_score`, `mean_table_f1`, `mean_concept_f1`, `mean_column_f1`, `mean_join_coverage`, `mean_semantic_coverage`
- **Context eval CLI**: `python3 scripts/context_eval.py run` (auto-persists to Neo4j), `upload *.json` (bulk-import existing reports), `--no-neo4j` flag to skip persistence
- **Docs**: `docs/design/BENCHMARKING_PRD.md`, `docs/design/CONTEXT_PACKAGE_EVAL_PRD.md`, `docs/tdd/CONTEXT_PACKAGE_EVAL_TDD.md`

## The Revised Goal

**Build a knowledge nervous system** that can connect to any data source, extract meaningful relationships, and make them explorable through intuitive APIs.

Start with knowledge extraction and graph building. Once we have a rich, explorable graph, we can layer on more advanced features like NL2SQL and intelligent recommendations.

**The key insight:** A modular, plugin-based architecture allows us to start small and grow organically based on actual needs.

## Development Process Rules

1. **TDD before code**: Create Technical Design Document → critical analysis → revise → agree → implement
2. **Test everything**: Every component requires dedicated tests
3. **Incremental commits**: Commit after each significant task with clear summaries
4. **Use `/code-simplifier`**: Run at end of coding sessions to reduce complexity