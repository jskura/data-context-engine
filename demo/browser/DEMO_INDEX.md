# Context Engine Demo Index

Complete reference for all browser demos, their assumptions, dependencies, and usage.

## Quick Reference

| Demo | Type | API Required | Mock Data | Subdirectory |
|------|------|-------------|-----------|--------------|
| [Concept Walkthrough](#concept-walkthrough) | Guided Tour | No | Yes | `walkthrough/` |
| [NL2SQL Walkthrough](#nl2sql-walkthrough) | Guided Tour | No | Yes | `nl2sql-walkthrough/` |
| [NL2SQL Demo V2](#nl2sql-demo-v2) | Interactive | Yes | No | - |
| [Similarity Explorer](#similarity-explorer) | Interactive | Yes (fallback) | Yes | - |
| [Layers Overview](#layers-overview) | Interactive | Yes (fallback) | Yes | - |
| [Lineage Explorer](#lineage-explorer) | Interactive | Yes (fallback) | Yes | `lineage/` |
| [Lineage Explorer V2](#lineage-explorer-v2) | Interactive | Yes (fallback) | Yes | `lineage/` |

---

## Demo Categories

### Walkthroughs (Client-Side Only)

These demos run entirely in the browser with no backend required. They use `shared/mock-data.js` for all data.

### Interactive Demos (API + Fallback)

These demos connect to the FastAPI backend when available, falling back to mock data for demonstration purposes.

---

## Detailed Documentation

### Concept Walkthrough

**File:** `demo-walkthrough.html`
**Duration:** ~5 minutes (12 steps)
**Purpose:** Explains the Data Context Engine concept through a guided narrative

#### What It Demonstrates
1. The problem of ambiguous business terms
2. How data sources are connected
3. The four-layer knowledge graph architecture (Physical → Logical → Semantic → Business)
4. Different relationship types (lineage, semantic, usage)
5. How NL2SQL queries traverse the graph
6. Business impact and ROI

#### Data Assumptions
- Uses the SaaS B2B data model from `shared/mock-data.js`
- Graph nodes: 19 nodes across 4 layers
- Graph edges: 27 relationships (lineage, semantic, usage patterns)
- Business terms: revenue, customer, churn, active (with role-based interpretations)

#### Dependencies
| Library | Version | Purpose |
|---------|---------|---------|
| Tailwind CSS | CDN | Styling |
| Alpine.js | 3.x | Reactivity |
| Cytoscape.js | esm.sh | Graph visualization |
| cytoscape-dagre | esm.sh | Layout algorithm |
| GSAP | 3.12+ | Animations |

#### Files
- `walkthrough/walkthrough.js` - Main Alpine.js controller
- `walkthrough/walkthrough-graph.js` - Cytoscape.js graph component
- `walkthrough/walkthrough-steps.js` - 12 step definitions

---

### NL2SQL Walkthrough

**File:** `demo-nl2sql-walkthrough.html`
**Duration:** ~5 minutes (12 steps)
**Purpose:** Shows how natural language questions become SQL through graph traversal

#### What It Demonstrates
1. Question parsing and concept extraction
2. Role-based interpretation (Finance vs Sales)
3. Graph traversal paths through 4 layers
4. SQL generation with syntax highlighting
5. How the same question yields different queries for different roles

#### Data Assumptions
- Primary example: "What's our revenue?" with 5 interpretations
- Finance role defaults to "Recognized Revenue" (GAAP compliant)
- Sales role defaults to "ARR" (subscription metric)
- Complex example: "Show me revenue by segment with engagement and satisfaction"

#### Dependencies
| Library | Version | Purpose |
|---------|---------|---------|
| Tailwind CSS | CDN | Styling |
| Alpine.js | 3.x | Reactivity |
| Cytoscape.js | esm.sh | Graph path visualization |
| GSAP | 3.12+ | Pipeline animations |
| Prism.js | 1.29+ | SQL syntax highlighting |

#### Files
- `nl2sql-walkthrough/nl2sql-walkthrough.js` - Main controller
- `nl2sql-walkthrough/nl2sql-steps.js` - 12 step definitions

---

### NL2SQL Demo V2

**File:** `demo-nl2sql-v2.html`
**Purpose:** Enhanced NL2SQL with improved visuals and animations

#### API Endpoints
| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/api/v1/nl2sql/*` | Various | NL2SQL service |

#### Differences from V1
- Refined glassmorphism design
- Smoother gradient transitions
- More responsive layout
- Same core functionality

---

### Similarity Explorer

**File:** `demo-similarity.html`
**Purpose:** Find similar entities and detect duplicates in the knowledge graph

#### API Endpoints
| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/api/v1/health` | GET | Connection check |
| `/api/v1/search` | GET | Entity search |
| `/api/v1/similarity/entities/{id}/similar` | GET | Find similar entities |
| `/api/v1/similarity/compare` | POST | Compare two entities |
| `/api/v1/similarity/duplicates` | GET | Detect duplicates |

#### Features
- Entity search with autocomplete
- Similarity scores with component breakdown (name, schema, columns)
- Side-by-side column comparison matrix
- Visual similarity network graph
- Duplicate detection with configurable threshold

#### Fallback Behavior
Shows demo data if API unavailable.

---

### Layers Overview

**File:** `demo-layers.html`
**Purpose:** Visualize the four-layer knowledge graph architecture

#### API Endpoints
| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/api/v1/health` | GET | Connection check |
| `/api/v1/layers/overview` | GET | Layer statistics |
| `/api/v1/layers/health` | GET | Health metrics |
| `/api/v1/layers/{layer}/entities` | GET | Entities per layer |
| `/api/v1/layers/orphans` | GET | Unconnected entities |

#### Layer Architecture
| Layer | Color | Contains |
|-------|-------|----------|
| Business | Gold (#ffd700) | Glossary terms, definitions |
| Semantic | Purple (#bf00ff) | Metrics, dimensions |
| Logical | Pink (#ff1493) | dbt models, views |
| Physical | Cyan (#00ffff) | Tables, columns |

#### Features
- Animated layer cards with health scores
- Cross-layer connection visualization
- Entity explorer per layer
- Orphan detection (entities without connections)

---

### Lineage Explorer

**File:** `demo-lineage.html`
**Purpose:** Trace upstream and downstream data dependencies

#### API Endpoints
| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/api/v1/health` | GET | Connection check |
| `/api/v1/search` | GET | Entity search |
| `/api/v1/entities/{id}` | GET | Entity details |
| `/api/v1/lineage/{id}/upstream` | GET | Upstream dependencies |
| `/api/v1/lineage/{id}/downstream` | GET | Downstream dependents |

#### Features
- Entity search with autocomplete
- Bidirectional lineage exploration
- Vis.js hierarchical graph visualization
- Impact analysis (dependents count, depth)
- Entity type breakdown

---

### Lineage Explorer V2

**File:** `demo-lineage-v2.html`
**Purpose:** Enhanced lineage visualization with WebGL acceleration

#### Differences from V1
- Cytoscape.js with WebGL rendering
- Better performance for 50+ nodes
- Slide-out detail panel (60% width)
- Enhanced search with dropdown
- Dark glass theme with neon accents

#### Files
- `lineage/index.js` - Public API
- `lineage/lineage-graph.js` - Cytoscape setup
- `lineage/lineage-panel.js` - Detail panel
- `lineage/lineage-styles.css` - Theme CSS

---

## Shared Data Model

All demos assume a **SaaS B2B business** data model:

### Tables (Physical Layer)

| Table | Rows | Description | PII Columns |
|-------|------|-------------|-------------|
| `customers` | 15,420 | Customer master data | email, name |
| `orders` | 128,750 | Transaction records | - |
| `products` | 1,250 | Product catalog | - |
| `subscriptions` | 8,420 | Recurring revenue | - |
| `user_activity` | 2,450,000 | Engagement events | - |
| `support_tickets` | 45,200 | Support data | - |

### Foreign Key Relationships

```
orders.customer_id → customers.customer_id (99%)
orders.product_id → products.product_id (99%)
subscriptions.customer_id → customers.customer_id (99%)
user_activity.customer_id → customers.customer_id (95%)
support_tickets.customer_id → customers.customer_id (98%)
```

### dbt Models (Logical Layer)

| Model | Type | Upstream |
|-------|------|----------|
| `stg_customers` | staging | customers |
| `stg_orders` | staging | orders |
| `dim_customers` | dimension | stg_customers, subscriptions |
| `fct_revenue` | fact | stg_orders, stg_customers |
| `fct_arr` | fact | subscriptions, dim_customers |

### Metrics (Semantic Layer)

| Metric | Expression | Base Table |
|--------|------------|------------|
| Total Revenue | `SUM(net_amount)` | fct_revenue |
| ARR | `SUM(arr)` | fct_arr |
| Customer Count | `COUNT(DISTINCT customer_id)` | dim_customers |
| Avg Order Value | `AVG(net_amount)` | fct_revenue |

### Glossary Terms (Business Layer)

| Term | Interpretations | Default by Role |
|------|-----------------|-----------------|
| revenue | 5 (gross, net, recognized, ARR, MRR) | Finance→Recognized, Sales→ARR |
| customer | 4 (billing, org, user, subscriber) | Finance→Billing, Product→User |
| active | 3 (subscription, login, purchase) | Sales→Subscription, Product→Login |
| churn | 3 (logo, revenue, user) | Sales→Logo, Finance→Revenue |
| margin | 3 (gross, net, contribution) | Sales→Gross, Finance→Net |
| segment | 3 (size, industry, region) | All→Size |
| growth | 3 (revenue, customer, ARR) | Finance→Revenue, Sales→ARR |
| top | 3 (by revenue, quantity, growth) | Sales→Revenue, Ops→Quantity |

### User Roles

| Role | Color | Preferred Metrics |
|------|-------|-------------------|
| Finance | Cyan (#22d3ee) | ARR, MRR, gross_margin, net_margin |
| Sales | Purple (#a78bfa) | ARR, bookings, pipeline, win_rate |
| Product | Green (#34d399) | DAU, MAU, retention, feature_adoption |
| Operations | Pink (#f472b6) | CSAT, NPS, resolution_time, ticket_volume |

---

## Common Dependencies

All demos share these external libraries loaded from CDN:

| Library | Source | Version |
|---------|--------|---------|
| Tailwind CSS | cdn.tailwindcss.com | Latest |
| Alpine.js | unpkg.com | 3.x |
| GSAP | cdnjs.cloudflare.com | 3.12+ |
| Inter Font | fonts.googleapis.com | - |
| JetBrains Mono | fonts.googleapis.com | - |

Graph visualization libraries vary by demo:
- **Vis.js** (unpkg): demo-nl2sql, demo-similarity, demo-lineage
- **Cytoscape.js** (esm.sh): demo-walkthrough, demo-nl2sql-walkthrough, demo-lineage-v2

---

## Running the Demos

### Without Backend (Walkthroughs Only)

```bash
cd browser
python -m http.server 8888
# Open http://localhost:8888/demos.html
```

The three walkthroughs work completely client-side.

### With Backend (Full Functionality)

```bash
# Terminal 1: Start API
python -m uvicorn knowledge_extraction.api.main:app --host 0.0.0.0 --port 8000

# Terminal 2: Start Browser
cd browser
python -m http.server 8888

# Open http://localhost:8888/demos.html
```

### With Docker Compose

```bash
docker-compose --profile demo up -d
# Open http://localhost:3000/demos.html
```

---

## Troubleshooting

### "API Disconnected" Status

1. Check if backend is running: `curl http://localhost:8000/api/v1/health`
2. Check browser console for CORS errors
3. Verify API_BASE URL in the demo's JavaScript

### Graph Not Rendering

1. Check browser console for Cytoscape/Vis.js errors
2. Verify CDN resources are loading (Network tab)
3. Try hard refresh (Ctrl+Shift+R)

### CodeMirror Not Loading

1. ES module imports require HTTP server (not file://)
2. Check that esm.sh CDN is accessible
3. Look for `codemirror-ready` event in console

### Mock Data Issues

1. Verify `shared/mock-data.js` is accessible
2. Check that `window.MOCK_DATA` is defined in console
3. Verify the demo imports required functions

---

## Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────────────┐
│                              Browser Layer                               │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  ┌─────────────────┐  ┌─────────────────┐  ┌─────────────────┐         │
│  │  Walkthroughs   │  │ Interactive     │  │ Shared Module   │         │
│  │  (Client-Only)  │  │ Demos           │  │                 │         │
│  ├─────────────────┤  ├─────────────────┤  ├─────────────────┤         │
│  │ demo-walkthrough│  │ demo-nl2sql     │  │ mock-data.js    │         │
│  │ demo-nl2sql-wt  │  │ demo-similarity │  │ ├── TABLES      │         │
│  │ demo-sql-asst-wt│  │ demo-layers     │  │ ├── GLOSSARY    │         │
│  │                 │  │ demo-lineage    │  │ ├── ROLES       │         │
│  │ Uses: MOCK_DATA │  │ demo-lineage-v2 │  │ ├── GRAPH_NODES │         │
│  │                 │  │ demo-sql-asst   │  │ └── GRAPH_EDGES │         │
│  └────────┬────────┘  └────────┬────────┘  └────────┬────────┘         │
│           │                    │                    │                   │
│           └────────────────────┼────────────────────┘                   │
│                                │                                        │
│                    ┌───────────▼───────────┐                            │
│                    │     FastAPI Backend   │                            │
│                    │   (localhost:8000)    │                            │
│                    ├───────────────────────┤                            │
│                    │ /api/v1/health        │                            │
│                    │ /api/v1/context/*     │                            │
│                    │ /api/v1/similarity/*  │                            │
│                    │ /api/v1/layers/*      │                            │
│                    │ /api/v1/lineage/*     │                            │
│                    └───────────┬───────────┘                            │
│                                │                                        │
│                    ┌───────────▼───────────┐                            │
│                    │     Neo4j Database    │                            │
│                    │   (localhost:7687)    │                            │
│                    └───────────────────────┘                            │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## Related Documentation

- [Browser README](./README.md) - General browser setup
- [Shared Module README](./shared/README.md) - Mock data details
- [Walkthrough README](./walkthrough/README.md) - Concept walkthrough
- [NL2SQL Walkthrough README](./nl2sql-walkthrough/README.md) - NL2SQL walkthrough
- [Lineage Module README](./lineage/README.md) - Lineage visualization

---

## API Response Shape Gotchas

When connecting demos to the live API, watch for these response shapes:

- **`/search/`** returns `{results: [{entity: {canonical_id, entity_type, name, source_system, ...}, score, matched_fields}]}`
- **`/lineage/{id}/upstream|downstream`** returns nodes wrapped as `{entity: {...}, depth, path}` -- must unwrap to get `canonical_id`
- **`/layers/overview`** returns `layers` as a **dict** keyed by layer name (not an array)
- **`/layers/health`** returns `layers` as a **dict**, with `overall_health_score` at top level
- **Entity types** from API are lowercase snake_case: `table`, `column`, `dbt_model`, `dbt_source`, `catalog_entry`, `glossary_term`, etc.
- **Source systems** from API: `DbtExtractor`, `BigQueryExtractor`, `DataplexCatalogExtractor`, etc.
- **CORS**: Both APIs use `allow_origins=["*"]` -- no credential-dependent requests needed

---

*Last updated: 2026-04-01*
