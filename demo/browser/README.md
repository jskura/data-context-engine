# Knowledge Graph Browser

A stunning, modern web interface for exploring your knowledge graph.

## Pages

### Demos Showcase (`demos.html`) ⭐ NEW
- **Interactive Demo Gallery** - All demos in one stunning page
- **Category Filtering** - Intelligence, Exploration, Communication
- **Featured Section** - Highlighted "Talk to My Data" chat interface
- **Consistent Navigation** - Easy access to all platform features
- **Glassmorphism Design** - Modern, animated UI with gradient effects

### Chat Interface (`chat.html`) ⭐ FEATURED
- **Conversational Data Exploration** - Ask questions in natural language
- **Real-time Streaming** - WebSocket-based response streaming
- **SQL Generation** - Transparent SQL with syntax highlighting
- **Conversation History** - Persistent conversations with search
- **Voice Input** - Speech-to-text for hands-free queries
- **Share & Fork** - Collaborate on conversations

### Main Explorer (`index.html`)
- **Hero Section** - Animated landing with live stats
- **Graph Visualization** - Interactive vis.js network graph
- **Entity Explorer** - Browse all entities with filtering
- **Lineage Explorer** - Trace upstream/downstream dependencies
- **Powerful Search** - Full-text search with instant results
- **API Playground** - Test endpoints directly in-browser

### NL2SQL Context Demo (`demo-nl2sql.html`)
- **Question Input** - Type natural language questions
- **Example Questions** - Pre-built query examples
- **Graph Traversal Visualization** - Animated four-layer traversal
- **Concept Extraction** - See identified business concepts
- **SQL Generation** - Generated SQL with syntax highlighting
- **Context Package** - Complete JSON context for LLM consumption

### Similarity Explorer (`demo-similarity.html`)
- **Entity Search** - Find entities to compare
- **Similar Entities Grid** - Similarity scores with component breakdown
- **Column Comparison Matrix** - Side-by-side schema comparison
- **Similarity Network** - Visual network of related entities
- **Duplicate Detection** - Find potential duplicate tables

### Layer Overview (`demo-layers.html`)
- **Four-Layer Visualization** - Physical, Logical, Semantic, Business
- **Health Metrics** - Layer health scores and coverage
- **Cross-Layer Connections** - Animated relationship flows
- **Entity Explorer** - Drill down into each layer
- **Orphan Detection** - Find unconnected entities

### Lineage Explorer (`demo-lineage.html`)
- **Entity Search** - Search for any entity to explore its lineage
- **Upstream/Downstream** - Trace dependencies or dependents
- **Interactive Graph** - vis.js hierarchical lineage visualization
- **Impact Analysis** - See counts of dependents, connections, depth
- **Entity Type Breakdown** - Distribution of entity types in lineage
- **Truncation Warning** - Alerts when results exceed node limits

### NL2SQL Context Demo V2 (`demo-nl2sql-v2.html`) ⭐ NEW
- **Enhanced Visuals** - Refined glassmorphism design
- **Better Animations** - Smooth gradient transitions
- **Improved Layout** - More responsive and cleaner UI
- **Same Functionality** - All v1 features with visual upgrade

### Lineage Explorer V2 (`demo-lineage-v2.html`) ⭐ NEW
- **Cytoscape.js Engine** - GPU-accelerated WebGL rendering
- **50+ Node Support** - Better performance for large graphs
- **Slide-out Panel** - 60% width detail panel for node info
- **Enhanced Search** - Better search with dropdown results
- **Dark Glass Theme** - Neon accents with modern aesthetics

## Prerequisites

Before running the browser, ensure:
1. Neo4j is running (Desktop or Docker)
2. Data has been extracted: `python demo/scripts/run_demo_extraction.py`
3. Environment is configured: `.env` file with Neo4j credentials

## Quick Start

### Option 1: Full Stack (Recommended)

Start both the API and browser together:

```bash
cd C:\Projects\ContextEngine
python demo/demo/browser/serve.py
```

This will:
1. Start the FastAPI backend on port 8000
2. Start the browser server on port 3000
3. Open your browser automatically

To run without auto-opening browser:
```bash
python demo/demo/browser/serve.py --no-browser
```

### Option 2: Docker Compose

```bash
docker-compose --profile demo up -d
```

This starts:
- Neo4j database (port 7474, 7687)
- Redis cache (port 6379)
- API server (port 8000)
- Browser server (port 3000)

### Option 3: Manual Start

1. **Start the API:**
   ```bash
   cd C:\Projects\ContextEngine
   python -m uvicorn knowledge_extraction.api.main:app --host 0.0.0.0 --port 8000
   ```

2. **Serve the browser:**
   ```bash
   cd C:\Projects\ContextEngine\browser
   python -m http.server 3000
   ```

3. Open http://localhost:3000

## Tech Stack

- **Frontend**: Tailwind CSS, Alpine.js, Vis.js, GSAP, Prism.js
- **Backend**: FastAPI, Neo4j, Redis
- **Design**: Glassmorphism, Dark mode, Smooth animations

## Page Screenshots

### Main Explorer
```
+--------------------------------------------------+
|  ⚡ Knowledge Graph                    [Connected] |
+--------------------------------------------------+
|                                                  |
|        Explore Your Knowledge Graph              |
|                                                  |
|    [764 Entities]  [470 Relationships]  [4 Sources] |
|                                                  |
|    [Start Exploring]    [API Docs]               |
|                                                  |
+--------------------------------------------------+
```

### NL2SQL Demo
```
+--------------------------------------------------+
|  Ask a Question                                   |
|  [What are our top customers by revenue?    ]     |
|                                                  |
|  [Generate Context]                              |
|                                                  |
|  ┌─ Business ─┐                                  |
|  │  revenue   │                                  |
|  └─────┬──────┘                                  |
|        ↓                                         |
|  ┌─ Semantic ─┐                                  |
|  │ total_rev  │                                  |
|  └─────┬──────┘                                  |
|        ↓                                         |
|  Generated SQL: SELECT customer_id, SUM(...)     |
+--------------------------------------------------+
```

### Similarity Demo
```
+--------------------------------------------------+
|  Search for an Entity                            |
|  [customers                                 ]     |
|                                                  |
|  Similar Entities:                               |
|  ┌──────────────┐  ┌──────────────┐              |
|  │ stg_customers│  │ dim_customers│              |
|  │    [92%]     │  │    [85%]     │              |
|  └──────────────┘  └──────────────┘              |
|                                                  |
|  Column Comparison:                              |
|  ✓ id        ✓ name      - email (A only)        |
+--------------------------------------------------+
```

### Layers Demo
```
+--------------------------------------------------+
|         BUSINESS LAYER                           |
|   [Glossary Terms] [Definitions] - Health: 85%   |
+--------------------------------------------------+
                      ↓
+--------------------------------------------------+
|         SEMANTIC LAYER                           |
|   [dbt Metrics] [Explores]     - Health: 92%     |
+--------------------------------------------------+
                      ↓
+--------------------------------------------------+
|         LOGICAL LAYER                            |
|   [dbt Models] [Views]         - Health: 88%     |
+--------------------------------------------------+
                      ↓
+--------------------------------------------------+
|         PHYSICAL LAYER                           |
|   [Tables] [Columns]           - Health: 95%     |
+--------------------------------------------------+
```

## API Endpoints Used

| Page | Endpoint | Description |
|------|----------|-------------|
| All | GET /health | Connection status |
| Index | GET /statistics | Graph counts |
| Index | GET /entities | List entities |
| Index | GET /search | Full-text search |
| Index | GET /lineage/* | Trace lineage |
| NL2SQL | POST /context/generate | Generate context |
| NL2SQL | GET /context/examples | Example questions |
| Similarity | GET /similarity/entities/{id}/similar | Find similar |
| Similarity | POST /similarity/compare | Compare two |
| Similarity | GET /similarity/duplicates | Find duplicates |
| Layers | GET /layers/overview | Layer stats |
| Layers | GET /layers/{layer}/entities | Layer entities |
| Layers | GET /layers/health | Health metrics |
| Lineage | GET /lineage/{id}/upstream | Upstream dependencies |
| Lineage | GET /lineage/{id}/downstream | Downstream dependents |

## Demo Mode

If the API is not available, the browser falls back to demo mode with sample data.
This allows showcasing the UI without a running backend.

## Customization

### Colors

Entity type colors are defined in CSS:
```css
.entity-bigquery { --entity-color: #4285f4; }  /* Blue */
.entity-dbt { --entity-color: #ff694b; }       /* Orange */
.entity-dataplex { --entity-color: #34a853; }  /* Green */
.entity-glossary { --entity-color: #fbbc04; }  /* Yellow */
.entity-dataform { --entity-color: #ea4335; }  /* Red */
```

### API Base URL

Update in each HTML file:
```javascript
apiBase: 'http://localhost:8000/api/v1'
```

---

## Documentation Index

| Document | Purpose |
|----------|---------|
| [DEMO_INDEX.md](./DEMO_INDEX.md) | Complete inventory of all demos with detailed assumptions |
| [ASSUMPTIONS.md](./ASSUMPTIONS.md) | Shared data model assumptions across all demos |
| [shared/README.md](./shared/README.md) | Mock data module documentation |
| [walkthrough/README.md](./walkthrough/README.md) | Concept walkthrough details |
| [nl2sql-walkthrough/README.md](./nl2sql-walkthrough/README.md) | NL2SQL walkthrough details |
| [sql-assistant/README.md](./sql-assistant/README.md) | SQL Assistant details |
| [sql-assistant-walkthrough/README.md](./sql-assistant-walkthrough/README.md) | SQL Assistant walkthrough details |
| [lineage/README.md](./lineage/README.md) | Lineage visualization module |

---

*Last updated: 2026-01-29*
