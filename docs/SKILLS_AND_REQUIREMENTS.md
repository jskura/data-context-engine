# Skills, Tools, and Requirements for Demo Implementation

This document outlines the skills, tools, and infrastructure required to implement the demo use cases.

---

## Required Skills

### 1. Data Engineering Skills

| Skill | Purpose | Current Status |
|-------|---------|----------------|
| **BigQuery SQL** | Create demo datasets, write queries | Required - need GCP project |
| **dbt Development** | Build transformation models, tests, docs | Have dbt extractor |
| **Dataform** | Alternative transformation layer | Have extractor |
| **Data Modeling** | Design fact/dimension schema | Design phase |

### 2. Backend Development Skills

| Skill | Purpose | Current Status |
|-------|---------|----------------|
| **Python/FastAPI** | API development | Have - existing API |
| **Neo4j/Cypher** | Graph queries, algorithms | Have - existing adapter |
| **Graph Algorithms** | Pathfinding, similarity | Need to implement |
| **Async Python** | Performance optimization | Have - existing patterns |

### 3. Frontend Development Skills

| Skill | Purpose | Current Status |
|-------|---------|----------------|
| **HTML/CSS/Tailwind** | Page structure, styling | Have - existing UI |
| **Alpine.js** | Interactivity, state | Have - existing UI |
| **Vis.js** | Graph visualization | Have - basic implementation |
| **GSAP/CSS Animations** | Smooth transitions | Need to add |
| **D3.js** (optional) | Advanced visualizations | Nice to have |

### 4. DevOps/Infrastructure Skills

| Skill | Purpose | Current Status |
|-------|---------|----------------|
| **GCP Console** | BigQuery, Dataplex setup | Need access |
| **Docker** | Local development | Have - docker-compose |
| **Git** | Version control | Have |

---

## Required Tools & Infrastructure

### Cloud Infrastructure

```
+-----------------------------------------------------------------------+
|                         GCP PROJECT                                    |
+-----------------------------------------------------------------------+
|                                                                        |
|  +------------------+    +------------------+    +------------------+  |
|  | BigQuery         |    | Dataplex         |    | Cloud Storage    |  |
|  | - Demo datasets  |    | - Glossary       |    | - dbt artifacts  |  |
|  | - Raw tables     |    | - Data Catalog   |    | - Manifest files |  |
|  | - Query logs     |    | - Lineage API    |    |                  |  |
|  +------------------+    +------------------+    +------------------+  |
|                                                                        |
+-----------------------------------------------------------------------+
```

### Local Development Stack

```
+-----------------------------------------------------------------------+
|                      LOCAL ENVIRONMENT                                 |
+-----------------------------------------------------------------------+
|                                                                        |
|  +------------------+    +------------------+    +------------------+  |
|  | Neo4j 5.x        |    | Python 3.12      |    | Node.js (opt)    |  |
|  | - Graph storage  |    | - FastAPI        |    | - Live reload    |  |
|  | - APOC plugin    |    | - Extractors     |    | - Build tools    |  |
|  | - GDS plugin     |    | - CLI            |    |                  |  |
|  +------------------+    +------------------+    +------------------+  |
|                                                                        |
|  +------------------+    +------------------+    +------------------+  |
|  | dbt Core         |    | Docker           |    | VS Code          |  |
|  | - Demo project   |    | - Compose stack  |    | - Extensions     |  |
|  | - dbt-bigquery   |    | - Neo4j container|    | - Debugging      |  |
|  +------------------+    +------------------+    +------------------+  |
|                                                                        |
+-----------------------------------------------------------------------+
```

---

## New Components to Build

### Backend Components

| Component | Description | Estimated Effort |
|-----------|-------------|------------------|
| **Similarity Service** | Calculate and cache entity similarities | 2-3 days |
| **Path Finder Service** | Graph traversal algorithms | 2-3 days |
| **Context Generator** | NL2SQL context package creation | 3-4 days |
| **Layer Classifier** | Classify entities into layers | 1-2 days |
| **Usage Tracker** | Track query co-occurrence | 2-3 days |

### API Endpoints

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/entities/{id}/similar` | GET | Find similar entities |
| `/similarity/compare` | POST | Compare two entities |
| `/paths` | GET | Find paths between entities |
| `/paths/recommend` | POST | Recommend optimal path |
| `/context/generate` | POST | Generate NL2SQL context |
| `/context/terms/{term}` | GET | Get term context |
| `/layers/overview` | GET | Layer statistics |
| `/layers/{layer}/entities` | GET | Entities in layer |

### Frontend Pages

| Page | Description | Complexity |
|------|-------------|------------|
| `/` | Enhanced landing page | Medium |
| `/demo/nl2sql` | Interactive NL2SQL demo | High |
| `/demo/similarity` | Entity similarity finder | Medium |
| `/demo/lineage` | Impact analysis demo | Medium |
| `/demo/layers` | Four-layer navigator | High |
| `/explorer` | Enhanced entity explorer | Medium |

---

## Neo4j Graph Data Science (GDS) Requirements

For advanced graph algorithms, we need Neo4j GDS plugin:

### Algorithms Needed

| Algorithm | Purpose | GDS Function |
|-----------|---------|--------------|
| **Shortest Path** | Find paths between nodes | `gds.shortestPath.dijkstra` |
| **All Shortest Paths** | Multiple path options | `gds.allShortestPaths` |
| **Node Similarity** | Find similar nodes | `gds.nodeSimilarity` |
| **PageRank** | Find important nodes | `gds.pageRank` |
| **Community Detection** | Cluster related entities | `gds.louvain` |

### GDS Setup

```yaml
# docker-compose.yml addition
neo4j:
  image: neo4j:5.14-enterprise  # or community with GDS
  environment:
    - NEO4J_PLUGINS=["apoc", "graph-data-science"]
```

---

## Demo Data Requirements

### BigQuery Demo Dataset

| Table | Row Count | Description |
|-------|-----------|-------------|
| `raw.customers` | 10,000 | Customer master data |
| `raw.orders` | 100,000 | Order transactions |
| `raw.order_items` | 300,000 | Line items |
| `raw.products` | 500 | Product catalog |
| `raw.payments` | 120,000 | Payment transactions |
| `raw.subscriptions` | 8,000 | SaaS subscriptions |
| `raw.events` | 1,000,000 | User activity events |

### dbt Demo Project

| Layer | Model Count | Examples |
|-------|-------------|----------|
| **Staging** | 7 | stg_customers, stg_orders, stg_products |
| **Intermediate** | 5 | int_customer_orders, int_daily_revenue |
| **Dimensions** | 4 | dim_customers, dim_products, dim_dates |
| **Facts** | 5 | fct_orders, fct_revenue, fct_churn |
| **Metrics** | 8 | CLV, MRR, Churn Rate, etc. |

### Dataplex Glossary

| Category | Term Count | Examples |
|----------|------------|----------|
| **Finance** | 10 | Revenue, MRR, ARR, LTV |
| **Customer** | 8 | Churn Rate, NPS, Active Users |
| **Product** | 6 | Conversion Rate, Usage |

---

## External Dependencies

### Python Packages (New)

```
# requirements.txt additions
neo4j-gds>=1.0.0          # Graph Data Science client
rapidfuzz>=3.0.0          # Fuzzy string matching
networkx>=3.0             # Graph algorithms (fallback)
sentence-transformers     # Semantic similarity (optional)
```

### JavaScript Libraries (New)

```html
<!-- CDN additions -->
<script src="https://cdnjs.cloudflare.com/ajax/libs/gsap/3.12.0/gsap.min.js"></script>
<script src="https://cdnjs.cloudflare.com/ajax/libs/gsap/3.12.0/ScrollTrigger.min.js"></script>
```

---

## Authentication & Access

### GCP Service Account Permissions

```
Required IAM Roles:
- BigQuery Data Viewer
- BigQuery Job User
- Dataplex Viewer
- Dataplex Data Reader
- Data Catalog Viewer
```

### Environment Variables

```bash
# .env additions
GCP_PROJECT_ID=your-demo-project
GOOGLE_APPLICATION_CREDENTIALS=/path/to/service-account.json
BIGQUERY_LOCATION=US
DATAPLEX_LOCATION=us-central1

# Neo4j GDS
NEO4J_GDS_ENABLED=true
```

---

## Implementation Team Skills Matrix

### Ideal Team Composition

| Role | Skills | Responsibilities |
|------|--------|------------------|
| **Data Engineer** | BigQuery, dbt, SQL | Demo data creation |
| **Backend Dev** | Python, FastAPI, Neo4j | API development |
| **Frontend Dev** | JS, Alpine.js, CSS | UI/landing pages |
| **DevOps** | GCP, Docker | Infrastructure |

### Solo Developer Path

If working alone, prioritize:
1. ✅ Use existing extractors (no new data engineering)
2. ✅ Extend existing API patterns
3. ✅ Single-file HTML approach (no build tools)
4. ✅ Docker-compose for Neo4j

---

## Risk Factors

| Risk | Impact | Mitigation |
|------|--------|------------|
| No GCP access | Can't create real demo data | Use synthetic data generators |
| Neo4j GDS unavailable | Limited graph algorithms | Use networkx fallback |
| Complex UI requirements | Slow development | Prioritize core demos |
| Performance issues | Poor demo experience | Pre-compute and cache |

---

## Quick Start Checklist

### Minimum Viable Demo

- [ ] GCP project with BigQuery access
- [ ] Service account with required permissions
- [ ] Neo4j running locally (Docker)
- [ ] Python environment with dependencies
- [ ] dbt project connected to BigQuery

### Enhanced Demo

- [ ] Neo4j GDS plugin installed
- [ ] Dataplex glossary configured
- [ ] All extractors running successfully
- [ ] UI pages deployed
- [ ] Demo data populated

---

## Timeline Considerations

### Phase 1: Foundation (Week 1)
- Demo data infrastructure setup
- BigQuery tables created
- dbt project running

### Phase 2: Core Features (Week 2-3)
- Similarity engine
- Path finder
- Enhanced UI

### Phase 3: NL2SQL (Week 4)
- Context API
- Integration demos
- Landing pages

### Phase 4: Polish (Week 5)
- Performance optimization
- Documentation
- Demo scripts

---

*Document created: 2026-01-10*
