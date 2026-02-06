# Knowledge Graph Explorer - Demo Walkthrough

This guide provides a 15-minute demonstration script for showcasing the Knowledge Graph Explorer platform's key features.

---

## Quick Start

### Prerequisites

1. **Configure environment:**
   ```bash
   cp .env.example .env
   # Edit .env with your Neo4j password, GCP project, and dbt project path
   ```

2. **Start Neo4j:**

   **Option A: Neo4j Desktop (Recommended)**
   - Open Neo4j Desktop and start your database

   **Option B: Docker**
   ```bash
   docker-compose up -d neo4j
   ```

3. **Extract data into the knowledge graph:**
   ```bash
   # Real data from BigQuery and dbt
   python demo/scripts/run_demo_extraction.py

   # Or mock mode (no GCP credentials needed)
   python demo/scripts/run_demo_extraction.py --mock
   ```

4. **Start the demo browser:**
   ```bash
   python demo/demo/browser/serve.py
   ```

5. **Open the demo:**
   - Browser: http://localhost:3000
   - API Docs: http://localhost:8000/api/docs

---

## Demo Script (15 minutes)

### Part 1: Landing Page & Graph Visualization (3 minutes)

**Open:** http://localhost:3000/index.html

**Key Points:**

1. **Hero Section**
   - "Welcome to the Knowledge Graph Explorer"
   - Real-time statistics showing entities, relationships, and data sources
   - Animated background nodes representing the interconnected graph

2. **Live Graph Visualization**
   - Click "Start Exploring" to scroll to the graph
   - Demonstrate entity type filters (BigQuery, dbt, Dataplex, Glossary)
   - Click on nodes to see entity details
   - Double-click to focus on a node

3. **Entity Explorer**
   - Show the entity cards with type colors
   - Click a card to see the modal with properties
   - Demonstrate "View Upstream" and "View Downstream" lineage buttons

**Talking Points:**
> "This is our knowledge graph containing [X] entities and [Y] relationships. Each color represents a different data source - blue for BigQuery tables, orange for dbt models, green for Dataplex entries, and yellow for business glossary terms."

---

### Part 2: NL2SQL Context Generation (4 minutes)

**Open:** http://localhost:3000/demo-nl2sql.html

**Key Points:**

1. **Introduction**
   - Explain the concept: "Natural language to SQL context generation"
   - Show the example questions panel

2. **Demonstrate Context Generation**
   - Select an example question: "What are our top customers by revenue?"
   - Click "Generate Context"
   - Watch the animated graph traversal

3. **Show the Results**
   - **Concepts Extracted:** Business terms identified
   - **Tables Recommended:** Ranked by relevance
   - **Join Paths:** How to connect the tables
   - **Generated SQL:** Sample query

4. **Explore the Context Package**
   - Expand the JSON viewer
   - Show the complete context package structure
   - Explain how this feeds into LLM query generation

**Talking Points:**
> "Watch as we traverse the four layers: starting from the business concept 'revenue', we find the glossary term, match it to semantic definitions, resolve to logical dbt models, and finally map to physical BigQuery tables. This context package gives an LLM everything it needs to generate accurate SQL."

---

### Part 3: Entity Similarity Analysis (4 minutes)

**Open:** http://localhost:3000/demo-similarity.html

**Key Points:**

1. **Entity Search**
   - Search for an entity (e.g., "customers")
   - Select an entity from the results

2. **Find Similar Entities**
   - Click "Find Similar Entities"
   - Show the similarity scores (circular progress rings)
   - Explain the component scores

3. **Column Comparison**
   - Click on a similar entity to compare
   - Show the column comparison matrix:
     - Green: Common columns
     - Blue: Only in Entity A
     - Purple: Only in Entity B
     - Yellow: Type mismatches

4. **Similarity Network**
   - Scroll to the network visualization
   - Show edge thickness indicating similarity strength

5. **Duplicate Detection**
   - Scroll to "Duplicate Detection"
   - Set threshold to 90%
   - Click "Scan for Duplicates"
   - Show the duplicate pairs with reasons

**Talking Points:**
> "This is crucial for data governance. We can identify tables that are 85% similar - they might be duplicates, or they might be related tables that need to be consolidated. The column comparison shows exactly where they differ."

---

### Part 4: Four-Layer Architecture (3 minutes)

**Open:** http://localhost:3000/demo-layers.html

**Key Points:**

1. **Layer Overview**
   - Show the four stacked layers
   - Entity counts per layer
   - Health scores

2. **Cross-Layer Connections**
   - Demonstrate the animated connections
   - Show how data flows from Physical → Logical → Semantic → Business

3. **Layer Drill-Down**
   - Click on a layer to expand
   - Browse entities within each layer
   - Filter by entity type

4. **Health Metrics**
   - Explain the health scoring
   - Show orphaned entities (entities without cross-layer connections)

**Talking Points:**
> "The four-layer architecture ensures complete data governance. Physical tables at the bottom, transformed through logical models, enriched with semantic meaning, and finally documented with business definitions. Our health scores show how well-connected each layer is."

---

### Part 5: API Playground (1 minute)

**Open:** http://localhost:8000/api/docs

**Key Points:**

1. **Show the OpenAPI documentation**
2. **Demonstrate a live API call:**
   - Select `/api/v1/statistics`
   - Click "Try it out"
   - Click "Execute"
   - Show the response

**Talking Points:**
> "Everything you've seen in the UI is powered by this REST API. It's fully documented, and you can integrate it into your own tools and workflows."

---

## Key Messages

### 1. Unified Knowledge Graph
> "We consolidate metadata from multiple sources - BigQuery schemas, dbt transformations, Dataplex catalogs, and business glossaries - into a single, navigable graph."

### 2. Intelligent Context Generation
> "Our NL2SQL context generator understands business questions and maps them to physical tables through our four-layer architecture, providing LLMs with the context they need for accurate query generation."

### 3. Proactive Data Governance
> "Similarity detection and duplicate identification help prevent redundant data assets before they're created, saving engineering time and reducing data debt."

### 4. Complete Lineage
> "Track data from raw tables through transformations to business metrics. Impact analysis becomes trivial when everything is connected."

---

## Common Questions & Answers

**Q: How does similarity detection work?**
> A: We use a composite algorithm combining Jaccard similarity for column overlap (40% weight), fuzzy string matching for names (20%), schema structure analysis (25%), and statistical profiling (15%).

**Q: What data sources are supported?**
> A: Currently BigQuery, dbt, Dataplex, and Dataform. The plugin architecture makes it easy to add new extractors.

**Q: How often is the graph updated?**
> A: Extractors can run on a schedule. In production, we recommend hourly incremental updates with daily full refreshes.

**Q: What about security?**
> A: The API supports authentication, and all data access respects the original source permissions. We only store metadata, not actual data.

---

## Troubleshooting

### Demo Not Loading?
```bash
# Check API health
curl http://localhost:8000/api/v1/health/

# If using Docker, check services
docker-compose ps
docker-compose logs -f api
```

### No Data Showing?
```bash
# Run extractors to populate graph
python demo/scripts/run_demo_extraction.py

# Verify graph was populated
python demo/scripts/verify_demo_graph.py --verbose
```

### API Connection Error?
```bash
# Check Neo4j is running
# For Neo4j Desktop: check it's started
# For Docker: docker-compose ps neo4j

# Check .env has correct credentials
cat .env | grep NEO4J
```

### Slow Performance?
```bash
# Check Neo4j memory (Docker)
docker stats knowledge-graph-neo4j

# Increase if needed in docker-compose.yml
NEO4J_dbms_memory_heap_max__size=4G
```

---

## Demo Environment URLs

| Service | URL | Credentials |
|---------|-----|-------------|
| Demo Browser | http://localhost:3000 | None |
| API | http://localhost:8000 | None |
| API Docs | http://localhost:8000/api/docs | None |
| Neo4j Browser | http://localhost:7474 | neo4j / (your password) |

---

*Last updated: 2026-01-13*
