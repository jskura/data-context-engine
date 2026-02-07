# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

**Knowledge Extraction & Graph Platform** - A modular, plugin-based system for extracting knowledge from multiple sources, building a comprehensive knowledge graph, and providing rich APIs for graph exploration.

**Current Focus:** The project has shifted focus from the full Context Curator vision to concentrate on three core capabilities:
1. **Knowledge Extraction** - Pluggable extractors for multiple data sources
2. **Graph Building** - Entity resolution, relationship discovery, and graph construction
3. **Graph Exploration** - Rich APIs for querying and exploring the knowledge graph

**Architecture Principle:** Modularity and pluggability are paramount. Every knowledge source is a plugin, allowing the system to grow incrementally without modifying core components.

**Current Status:** Core platform complete (Phases 1-19). Graph intelligence layer complete (Phase 21). Graph Explorer UI planned (Phase 22). Security fixes next (Phase 18).
- **200+ production files** in `knowledge_extraction/`, **77 files** in `nl2sql_service/`, **2,300+ tests**
- 6 extraction plugins (BigQuery, dbt, Dataform, Dataplex x3) -- all production quality
- 18 REST API routers, Neo4j storage, entity resolution, relationship discovery, traversal algorithms
- Confidence scoring, tag propagation, personalization, usage-based learning, graph health metrics -- all operational
- NL2SQL, Chat, Model Chat, SQL Assistant -- complete but **frozen** (use cases, not core product)
- **Phase 22 in progress:** Graph Explorer UI -- Phase 22.1 coded (40 files in `ui/`), not yet verified
- **Next priority:** Phase 18 -- Security Fixes (see `docs/REMEDIATION_PLAN.md`)
- **Codebase audit:** See `docs/AUDIT.md` for full assessment (2026-02-06)

### Strategic Guardrail (2026-02-06)
- **DO NOT** add features to `nl2sql_service/`, `demo/browser/`, or chat interfaces
- **DO** focus on `knowledge_extraction/` -- graph intelligence is the core product
- NL2SQL, Chat, SQL Assistant are example consumers, not the product
- Use cases benefit automatically from graph improvements (they consume via HTTP API)

### Completed Graph Intelligence Features (Phase 21)

1. **Confidence Scoring** ✅ - Every relationship carries confidence; plugins set source-specific defaults
2. **Tag Propagation** ✅ - 5 transformation-aware rules (copy, hash, aggregate, filter, join) + column pattern tagger
3. **Dense Graph Construction** ✅ - Usage ingestion, co-occurrence, CLI `enrich`/`discover`/`resolve`
4. **Personalization Engine** ✅ - 6 roles, role scorer, wired into fast/deep APIs
5. **Usage-Based Learning** ✅ - Feedback API, Bayesian confidence adjuster, pattern detector, LLM analyzer
6. **Graph Health Metrics** ✅ - Quality score, density trends, daily snapshots
7. **API Enrichment** ✅ - 6 pattern templates, impact analysis, 3 export formats (Cytoscape, GraphML, D3)

### Planned: Graph Explorer UI (Phase 22)

A standalone React application in `ui/` providing 10 pages across 5 sub-phases:
- **22.1**: Core Shell + Overview + Explore (WorkspaceRail, CommandPalette, EntityDetailPanel)
- **22.2**: Graph Explorer + Lineage + Glossary (Cytoscape.js GraphCanvas shared component)
- **22.3**: Paths & Similarity (path finder, duplicate detection)
- **22.4**: Governance + Patterns + Health (tag explorer, impact analysis, quality dashboard)
- **22.5**: Context Assembly Visualizer (7-step pipeline, role comparison)

**Tech**: React 18, Vite, TypeScript, Tailwind CSS, Cytoscape.js, Recharts
**Docs**: `docs/design/GRAPH_EXPLORER_UI_PRD.md`, `docs/tdd/PHASE_22_GRAPH_EXPLORER_UI_TDD.md`

### Primary Development Priorities

1. **Security Fixes (Phase 18)** - 6 CRITICAL vulnerabilities in extractors (path traversal, SQL injection)
2. **Gap 4 fix** - Graph Explorer 0 edges bug (prerequisite for Phase 22.2)
3. **Phase 22.1** (UI Shell + Explore) - Core browsing capability
4. **Phase 22.2-22.5** (UI features) - Progressive feature delivery

## Architecture Quick Reference

### Two-Service Architecture
- **Graph API** (`knowledge_extraction/api/main.py`) -- port 8000, 18 REST routers
- **NL2SQL Service** (`nl2sql_service/main.py`) -- port 8001, 11 REST routers
- NL2SQL connects to Graph API via HTTP (`GraphAPIClient`), not direct imports
- Only 5 direct imports from `knowledge_extraction` (behavioral storage) -- see `docs/AUDIT.md`

### Core Packages (knowledge_extraction/)
- `core/` -- Models (31 entity types, 40+ relationship types), plugin base, storage abstraction
- `storage/` -- Neo4j adapter (929 lines, batch ops, retries, transactions)
- `plugins/` -- 6 extractors (BigQuery, dbt, Dataform, Dataplex catalog/lineage/glossary)
- `resolution/` -- Entity resolution (blocking → matching → merging pipeline)
- `discovery/` -- Relationship discovery (structural, pattern, co-occurrence strategies)
- `traversal/` -- Bidirectional search, relevance pruning, indexed entry points
- `pathfinder/` -- Path algorithms (shortest, all, optimal) with multi-factor scoring
- `context/` -- 7-step context assembly (concept extraction → graph traversal → packaging)
- `ontology/` -- Ontology CRUD + exporters (YAML, SKOS, Dataplex)
- `layers/` -- 4-layer architecture (Business, Semantic, Logical, Physical)
- `api/` -- FastAPI routers, services, repositories (full CRUD + traversal + search)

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

### Graph Health (as of 2026-02-07)
- 1,158 entities, 191+ relationships (growing as pipelines run)
- Resolution (`resolve` CLI), discovery (`discover` CLI), and enrichment (`enrich` CLI) now operational
- Confidence scores on all relationships (via plugins + `migrate-confidence` CLI backfill)
- Tag propagation operational (5 rules), column pattern tagger seeds initial tags
- Personalization wired into fast/deep APIs (6 roles)
- Feedback loop active (feedback API → confidence adjuster → pattern detector)
- Graph health dashboard: `GET /api/v1/graph/health` with quality score and density trends
- **Next action**: Run `scripts/daily_intelligence.sh` against production to densify the graph

## Core Concepts

### Primary Objectives

1. **Dynamic Context Generation** - Context isn't pre-built but assembled "on the fly" for each query based on:
   - Who is asking (personalization)
   - What they're asking (semantic understanding)
   - Their historical patterns (usage-based learning)
   - Current state of the data (freshness, quality)

   This is fundamentally different from static semantic layers - we're building a **context generation engine**, not a fixed model.

2. **Instant Semantic Model Generation** - "Dynamically using our knowledge create this semantic model instantly and run a query using it"
   - Process: NL question → Traverse graph → Assemble virtual semantic model → Generate optimized query → Execute → Return results
   - No pre-modeling required; adapts to any question
   - Combines multiple models on-the-fly

3. **Knowledge Graph Curation** - Build and maintain comprehensive metadata graphs from data infrastructure (schemas, models, lineage, documentation)
   - The "Web" Mental Model: Create an interconnected mesh where every node can reach every other through multiple paths
   - Path selection is intelligent and confidence-scored
   - The web gets denser over time through discovered relationships
   - Cross-domain connections are first-class citizens

4. **LLM-Optimized Metadata** - Enrich metadata for NL2SQL agents with semantic descriptions, usage patterns, and business context
   - LLMs need fundamentally different documentation than humans (redundancy, examples, ambiguity resolution)
   - Documentation is first-class data, not an afterthought

5. **Intelligent Classification** - Auto-classify data assets using rule-based and similarity-based approaches with lineage-aware tag propagation

### Target Use Cases (see docs/design/use_cases.md for details)
- **Data Engineering**: Duplicate model prevention, source table discovery, pattern-based development
  - Critical: Prevent wasted effort from unknowingly building similar models
  - Smart evaluation: Recommend sources based on data quality, performance, governance, and usage patterns
- **Smart Data Catalog**: Context-aware table discovery, quality-based selection, semantic search
  - Not just listing options, but intelligent recommendations
  - Predictive suggestions: "Users who queried X also queried Y"
  - Quality-aware: Trade-offs explicitly stated (freshness vs completeness)
- **NL2SQL Support**: Personalized query context, ontology-based object resolution, join path discovery
  - **"Especially in the context of the person asking"** - fundamental reinterpretation based on who/what/why/when
- **Metadata Enrichment**: Rule-based classification with inheritance, business term auto-mapping, documentation generation

### Personalization Architecture

The platform implements deep personalization through four context layers:

**1. Identity Context**
- User role (Sales, Marketing, Finance)
- Team/Department
- Geographic location
- Access permissions

**2. Historical Context**
- Previous queries
- Frequently accessed tables
- Typical filters applied
- Preferred aggregation levels

**3. Behavioral Context**
- Query complexity preference
- Performance vs accuracy tradeoffs
- Exploration vs reporting patterns
- Time-of-day/week patterns

**4. Learned Context**
- Implicit filters (always excludes test data)
- Default time ranges (last 30 days vs YTD)
- Preferred join paths
- Typical drill-down sequences

**Example:** The question "What are our top products?" returns:
- For Sales: Products by revenue in their region
- For Marketing: Products by engagement across all channels
- For Supply Chain: Products by inventory turnover
- For Customer Success: Products by satisfaction scores

This isn't just filtering - it's fundamental reinterpretation based on context.

### Primary Integration: Google Conversational Analytics

The platform must specifically support Google's Conversational Analytics API with context packages containing:
- Schema definitions (tables, columns, types, keys, relationships)
- Semantic layer (metric definitions, dimension hierarchies, business term mappings)
- Sample queries (common patterns, SQL examples, expected formats)
- Business rules (always-applied filters, security restrictions, quality thresholds)

This is a primary use case driving documentation requirements, not just another integration.

## Architecture Overview

### Three-Layer Architecture

**Layer 1: Ingestion & Harvesting**
- Metadata collectors (database catalogs, git repositories, query logs, documentation)
- Parsers (SQL, LookML, dbt, Dataform, Malloy, markdown)
- Standardization pipeline → Graph storage

**Layer 2: Knowledge Graph Core**
- **Entity Types**: PhysicalAsset, SemanticAsset, ModelAsset, DocumentAsset
- **20+ Relationship Types** organized into categories:
  - Direct Lineage: EXACT_COPY, TRANSFORMED, AGGREGATED, FILTERED, JOINED, UNIONED
  - Indirect Lineage: DERIVED_THROUGH, INFLUENCED_BY, PARTIALLY_DERIVED
  - Semantic: IMPLEMENTS, MATERIALIZES, VERSIONED_FROM
  - Usage-Based: QUERIED_TOGETHER, FOLLOWS_PATTERN, SUBSTITUTABLE_FOR, PREFERRED_OVER
  - Business: IMPLEMENTS_CONCEPT, CONTRADICTS, DEPENDS_ON_CONTEXT, TEMPORAL_EVOLUTION
  - Cross-Domain: ENRICHES, VALIDATES, EXPLAINS_VARIANCE, STATISTICAL_CORRELATION
- **Dense Graph Target**: 15+ edges per node (vs. traditional 2-3)

**Layer 3: Intelligence & Reasoning**
- Semantic Router (NL → graph patterns)
- Context Builder (subgraph extraction, relevance scoring, personalization)
- Model Synthesizer (virtual semantic model creation, join optimization)
- Query Generator (SQL/Malloy generation, dialect translation)

### Tag Propagation System

**Rule-Based Classification Engine**
- User-defined rules: Pattern matching (regex, column/table names) → Actions (tag application, retention, access control)
- Example rules: PII detection, financial data (SOX compliance), derived metrics
- Build configurable rule engine (not hardcoded rules)

**Transformation-Aware Tag Inheritance**

Tag inheritance isn't binary - it's transformation-aware. Different transformation types require different inheritance rules:

**Hashing/Encryption:**
- PII → PII_ANONYMIZED (still sensitive but not directly identifiable)
- GDPR → GDPR_PROCESSED (different retention rules)

**Aggregation:**
- PII → [removed] (individual identity lost)
- FINANCIAL → FINANCIAL_SUMMARY
- SENSITIVE → STATISTICAL (aggregate is less sensitive)
- Example: COUNT(DISTINCT user_id) removes PII

**Filtering:**
- COMPLETE → PARTIAL (subset of data)
- VALIDATED → VALIDATED_SUBSET (maintains quality)

**Joining:**
- Most_Restrictive_Wins (for security tags)
- Union_Of_All (for domain tags)
- Confidence_Weighted_Average (for quality tags)
- Rule: ANY source has PII → result has PII

**Time-based Transformations:**
- REAL_TIME → HISTORICAL (staleness changes classification)
- MUTABLE → IMMUTABLE (after certain time)

**Copy Operations:**
- EXACT_COPY: Inherits 100% of all tags
- Example: source.email (PII, GDPR) → target.email (PII, GDPR)

**Selective Inheritance:**
- TRANSFORMED: Whitelist `[PII, SENSITIVE, COMPLIANCE_*]` / Blacklist `[DEPRECATED, TEMP, TEST]`
- Example: UPPER(user_name) inherits PII, HASH(ssn) inherits SENSITIVE + adds ANONYMIZED

## Learning & Continuous Improvement

### The Network Effect Philosophy

**Every interaction makes the system smarter.** Each new addition multiplies value:
- New table → enriches existing relationships
- New query → teaches the system patterns
- New rule → improves all classifications
- New user → adds personalization insights
- New relationship type → enables new query paths

### Feedback Loops

**1. Query Success Tracking**
- Did the generated query run successfully?
- Did the user modify the query? What changed?
- Was the result used or discarded?

**2. Path Preference Learning**
- Which join paths are most successful?
- Which tables do users prefer for certain questions?
- What filters are always added manually?

**3. Documentation Effectiveness**
- Which NL mappings successfully resolve ambiguity?
- What documentation leads to correct table selection?
- Which examples are most helpful?

**4. Relationship Discovery**
- Co-occurrence patterns in queries
- Implicit relationships from user behavior
- Statistical correlations in data

### Usage Creates Intelligence

The platform evolves through usage:

**Day 1:** Basic metadata and lineage
**Month 1:** Common patterns emerged
**Month 6:** Personalized recommendations
**Year 1:** Predictive query suggestions

This creates a virtuous cycle where the platform becomes exponentially more valuable over time.

## Multi-Model Ingestion Capability

The platform must read from multiple modeling languages to build a richer, more complete picture than any single tool provides:

**LookML (Looker)**
- Extracts: Views, explores, dimensions, measures
- Preserves: Business logic, drill paths, suggestions
- Value: Semantic layer already defined

**dbt**
- Extracts: Models, tests, documentation, lineage
- Preserves: Transformation logic, dependencies
- Value: Git-versioned transformations

**Dataform**
- Extracts: SQLX definitions, assertions, dependencies
- Preserves: Incremental logic, partitioning
- Value: BigQuery-optimized patterns

**Other Semantic Layers**
- Malloy: Semantic modeling native
- Cube.js: Metrics layer definitions
- MetriQL: Metric definitions as code
- Raw SQL: Parse views and stored procedures

**Key Insight:** Each modeling language captures different aspects of semantic knowledge. By ingesting all, we build richer context than any single tool provides.

## Development Approach

### When Implementing Features

**Graph Schema Design**
- Always consider relationship properties (not just edges, but attributes like confidence_score, transformation_logic, etc.)
- Design for dense graphs: target 15+ edges per node for rich context
- Include bidirectional traversal capabilities
- Enable multi-path discovery with confidence scoring

**LLM-Optimized Documentation**
Beyond traditional metadata, include:
- Semantic descriptions with business context
- Natural language mappings ("high value customers" → "WHERE clv > 10000")
- Common questions with SQL patterns
- Example values with business meaning
- Gotchas and warnings
- Usage patterns from query history

**Classification & Tags**
- Build configurable rule engine (not hardcoded rules)
- Design tag inheritance logic per relationship type
- Include confidence scores for all auto-classifications
- Maintain audit trail for governance

**Context Assembly**
- Optimize for sub-second graph traversal (5-hop paths)
- Implement relevance scoring for context pruning
- Support personalization based on user role/history
- Provide confidence scores and alternative paths

### Technology Considerations

**Graph Database Options** (from docs/design/vision.md §Technical Architecture Decisions)
- Neo4j: Mature, Cypher language (best for medium-scale, complex traversals)
- Amazon Neptune: Managed, AWS environments
- ArangoDB: Multi-model, hybrid workloads
- TigerGraph: High performance, large-scale analytics

**Query Generation Targets**
- SQL (universal, direct database queries)
- Malloy (semantic modeling, reusable queries)
- Presto/Trino (federation, multi-source)
- GraphQL (API layer)

**Deployment Patterns**
- Microservices (separate collection, processing, API services)
- Monolithic with plugins (simpler operations)
- Serverless functions (event-driven, auto-scaling)

## Implementation Roadmap Reference

**Phase 1 (Months 1-2)**: Foundation - Graph schema, metadata standards, parsing specs, rule engine
**Phase 2 (Months 3-4)**: Collection & Basic Graph - Top 3 data sources, core relationships, tag propagation
**Phase 3 (Months 5-6)**: Intelligence & Dense Graph - Multi-path traversal, usage-based relationships, LLM-optimized docs
**Phase 4 (Months 7-8)**: Integration & Enrichment - APIs, semantic relationships, correlation discovery
**Phase 5 (Months 9-10)**: Optimization & Scale - Dense graph tuning (15+ edges/node), caching, 1M+ nodes
**Phase 6 (Months 11-12)**: Adoption & Evolution - Training, pilot, production deployment

## Key Success Metrics

### Quality Targets
- 80-95% accuracy in recommendations
- 85-98% classification accuracy
- 90% query understanding (correctly interpreted intents)
- 50% improvement in LLM query generation accuracy

### Performance Targets
- Sub-second graph traversal for 5-hop queries
- Handle graphs with 1M+ nodes and 15M+ edges
- Graph updates within 1 minute of source changes
- Average 15+ edges per node (relationship richness)

### Coverage Targets
- 90% of tables with complete metadata
- 100% lineage-based propagation coverage
- 75% of business terms auto-mapped
- 80% of queries captured in usage patterns

## Important Design Principles

1. **Dense Graph Philosophy**: Aim for 10x more relationships than traditional metadata systems to enable intelligent query generation and comprehensive impact analysis
   - Create an interconnected "web" where every node reaches every other through multiple paths
   - Cross-domain connections are first-class citizens

2. **Confidence Scoring**: All auto-generated metadata, classifications, and recommendations should include confidence scores
   - Enables explainable recommendations
   - Supports graceful degradation with partial metadata

3. **Personalization - "Especially in Context"**: Context should vary based on user role, department, query history, and access level
   - Same question returns fundamentally different answers for different users
   - Consider: Who they are, What they know, Why they're asking, When they're asking

4. **Learning from Usage**: Capture query patterns, co-occurrence, substitution preferences to continuously improve recommendations
   - Every interaction makes the system smarter
   - Usage creates intelligence (network effect)

5. **LLM-First Documentation**: Structure metadata to maximize LLM understanding with semantic descriptions, natural language mappings, and business context
   - LLMs need different documentation than humans (redundancy, examples, ambiguity resolution)
   - Documentation is first-class data, not afterthought

6. **Lineage-Aware Everything**: Tag propagation, quality assessment, and impact analysis must all leverage the lineage graph
   - Tag inheritance is transformation-aware (not binary)
   - Quality flows through the graph

7. **Multi-Path Discovery**: For complex queries, provide multiple solution paths with confidence scores rather than a single answer
   - Provide alternatives with trade-offs
   - Enable intelligent path selection

8. **Technology Agnostic**: Separate semantic understanding from physical implementation
   - Database choice shouldn't lock architecture
   - Query language is pluggable (SQL, Malloy, future options)
   - Ingest from multiple model languages

## Critical Success Factors

### Must-Haves for Success
1. **Sub-second response time** for context generation
2. **Incremental updates** without full rebuilds (graph updates within 1 minute)
3. **Explainable recommendations** (always answer "why this table?")
4. **Graceful degradation** (works with partial metadata - 80% automation is valuable)
5. **Version control** for all metadata and rules
6. **Audit trail** for compliance and debugging

### Implementation Strategy: Start Small, Think Big
While the vision is comprehensive, implementation must be incremental:
1. Start with highest-value use case (preventing duplicate models)
2. Build minimal viable graph (core lineage only)
3. Add intelligence incrementally (usage patterns first)
4. Expand relationships based on actual needs
5. Let the graph grow organically from usage

**The 80/20 Rule:**
- 80% of value from 20% of relationships
- Focus on high-frequency query patterns first
- Automate common cases, handle edge cases manually
- Perfect classification isn't required - 80% is valuable

### Risk Factors (What Could Kill This Project)
1. **Trying to boil the ocean** - Too comprehensive initially
2. **Perfect being enemy of good** - 80% automation is valuable
3. **Ignoring existing tools** - Must integrate, not replace
4. **Over-engineering** - Simple rules often beat complex ML
5. **Under-investing in documentation** - Especially for LLMs

### Unique Differentiators
What makes this different from traditional metadata tools:
1. **Dynamic Context**: Not a static catalog but a context generator
2. **Usage-Driven**: Learns and improves from actual usage
3. **Personalized**: Different answers for different users
4. **Cross-Domain**: Breaks down data silos
5. **LLM-Optimized**: Built for machine understanding
6. **Confidence-Scored**: Every recommendation has confidence level
7. **Multi-Path**: Multiple ways to answer each question

## Known Challenges & Realistic Expectations

### Critical Technical Challenges

1. **Graph Scalability**: The vision of 15+ edges/node with sub-second 5-hop traversals is technically unrealistic. Start with 3-5 edges, 2-hop traversals, and gradually increase density based on performance testing.

2. **Parser Complexity**: Building parsers for multiple SQL dialects, LookML, dbt, Dataform is likely 50%+ of engineering effort. Start with ONE source and use existing parsers where possible.

3. **Query Generation Accuracy**: NL2SQL is extremely difficult. Target 95% accuracy for table selection, 80% for joins, 60% for full queries. Always require human approval for critical queries.

4. **Context Assembly**: The context pruning algorithm is complex and undefined. Start with simple heuristics (20 nodes max) and learn from usage.

### Realistic Timeline

**This is a 3-5 year journey, not a 12-month project:**

- **Year 1**: Basic metadata collection and lineage (achieve value through simple discovery and duplicate prevention)
- **Year 2**: Usage patterns and intelligence (recommendations based on actual usage)
- **Year 3**: Personalization and learning (context-aware assistance)
- **Year 4+**: Advanced features and scale (full NL2SQL with high confidence)

### Implementation Strategy

**Start Small, Think Big:**
1. Focus on ONE use case initially (recommend: duplicate model prevention)
2. Build with 3-5 relationship types, not 20+
3. Target data teams first, not business users
4. Deliver incremental value every quarter

**The 80/20 Rule:**
- 80% automation is success (perfect is impossible)
- Focus on high-frequency patterns first
- Simple rules often beat complex ML
- Manual override/escape hatches everywhere

### Risk Awareness

**What Could Kill This Project:**
1. Trying to build everything at once (scope creep)
2. Underestimating parser complexity
3. Over-promising on NL2SQL accuracy
4. Ignoring the cold start problem (6+ months to value)
5. Not providing explainability for recommendations

**Critical Success Factors:**
- Sub-second response time (non-negotiable)
- Explainable recommendations ("why this table?")
- Graceful degradation (works with partial metadata)
- Continuous learning from usage
- Strong feedback loops

See **docs/design/challenges.md** for detailed risk analysis and mitigation strategies, and **docs/architecture/technical_design.md** for concrete implementation approaches.

## Knowledge Extraction Architecture

### Plugin-Based Design

The system uses a **plugin architecture** where each knowledge source is an independent plugin that implements a standard interface:

```python
class KnowledgeExtractorPlugin(ABC):
    def validate_connection(self) -> bool
    def extract_entities(self) -> Iterator[ExtractedEntity]
    def extract_relationships(self) -> Iterator[ExtractedRelationship]
    def get_extraction_metadata(self) -> Dict[str, Any]
```

**Key Benefits:**
- Add new sources without modifying core code
- Parallel development of different extractors
- Independent testing and deployment
- Graceful failure handling (one plugin failure doesn't affect others)

### Core Components

1. **Plugin Manager** - Discovers, loads, and orchestrates plugins
2. **Entity Resolution Engine** - Merges entities from different sources
3. **Relationship Discovery Engine** - Finds implicit relationships
4. **Graph Storage Adapter** - Abstract interface for different graph databases
5. **Graph Explorer** - Rich API for querying and traversing the graph

### Supported Plugin Types (Planned)

- **SQL Database Extractor** - Information schema and query patterns
- **dbt Extractor** - Models, tests, and lineage from dbt projects
- **Git Extractor** - Code and documentation from repositories
- **API Documentation Extractor** - OpenAPI/Swagger specs
- **Cloud Metadata Extractors** - AWS, GCP, Azure resource metadata
- **BI Tool Extractors** - Looker, Tableau, PowerBI metadata

## Development Approach

### When Building Plugins

1. **Start Simple** - Extract basic entities first, add relationships later
2. **Use Generators** - Always yield entities/relationships, don't collect in memory
3. **Handle Failures Gracefully** - Continue extraction even with partial failures
4. **Provide Confidence Scores** - Not all discoveries are equally certain
5. **Support Incremental Updates** - Design for both batch and incremental extraction

### When Working with the Graph

1. **Think in Patterns** - Graph patterns are more powerful than individual lookups
2. **Optimize Traversals** - Bound depth and use filters early
3. **Cache Aggressively** - Graph queries are expensive, cache at multiple levels
4. **Version Relationships** - Relationships can evolve over time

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
- **docs/tdd/PHASE_22_GRAPH_EXPLORER_UI_TDD.md**: Phase 22 technical design (all 5 sub-phases)
- **docs/tdd/PHASE_22_GRAPH_EXPLORER_UI_CRITICAL_ANALYSIS.md**: Phase 22 risks and mitigations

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
- 21.4: ✅ Dense graph construction (usage ingestion, co-occurrence)
- 21.5: ✅ Personalization engine (6 roles)
- 21.6: ✅ Usage-based learning loop (feedback API, confidence adjuster, pattern detector)
- 21.7: ✅ Graph health metrics (quality score, density trends)
- 21.8: ✅ API enrichment (patterns, impact, export)
- Automation: `scripts/daily_intelligence.sh` orchestrates the full pipeline
- See `docs/IMPLEMENTATION_PLAN.md` for full details

### Next Priority: Phase 18 -- Security Fixes
- 6 CRITICAL vulnerabilities in extractors (path traversal, SQL injection)
- See `docs/REMEDIATION_PLAN.md`

### Planned: Phase 22 -- Graph Explorer UI
- 10 pages across 5 sub-phases (22.1-22.5)
- React 18 + Vite + TypeScript + Tailwind CSS + Cytoscape.js
- New `ui/` directory (standalone app connecting to Graph API on port 8000)
- See `docs/tdd/PHASE_22_GRAPH_EXPLORER_UI_TDD.md`

## The Revised Goal

**Build a knowledge nervous system** that can connect to any data source, extract meaningful relationships, and make them explorable through intuitive APIs.

Start with knowledge extraction and graph building. Once we have a rich, explorable graph, we can layer on more advanced features like NL2SQL and intelligent recommendations.

**The key insight:** A modular, plugin-based architecture allows us to start small and grow organically based on actual needs.

## Development Process Rules

### Phase Development Workflow

When starting a new phase or significant feature, follow this structured process:

1. **TDD and Planning First**
   - Create a Technical Design Document (TDD) before any implementation
   - Document: objectives, architecture, data models, interfaces, dependencies
   - Include test strategy and acceptance criteria
   - Describe each file that will be created with its purpose

2. **Critical Analysis**
   - Review the TDD for potential issues:
     - Architectural concerns
     - Missing edge cases
     - Performance implications
     - Integration challenges
     - Over-engineering risks
   - Document concerns and potential mitigations

3. **Update Planning Based on Analysis**
   - Revise the TDD addressing identified concerns
   - Simplify where possible (avoid over-engineering)
   - Ensure alignment with existing architecture
   - Verify test coverage is comprehensive

4. **Second Analysis**
   - Review updated TDD again
   - Confirm all concerns are addressed
   - Validate scope is appropriate
   - Check for consistency with project principles

5. **Agreement on TDD**
   - Final review before implementation
   - Confirm the plan is solid
   - Only proceed to implementation after explicit agreement

### General Development Rules

- **Documentation First**: Always describe plans in detail before implementation
- **File-by-File Documentation**: Document each file separately with its purpose
- **Test-Driven Development**: Every component requires dedicated tests
- **TDD Precedes Implementation**: Broad technical design always comes before code
- **Incremental Commits**: Commit after completing each significant task with clear summaries
- **Directory Documentation**: Every directory should have a README.md describing contents

### Code Quality & Cleanup

- **Use `/code-simplifier`**: Run the code-simplifier plugin at the end of longer coding sessions or before clearing PRs to ensure code quality and reduce complexity
- This helps identify overly complex code, unused imports, and opportunities for simplification