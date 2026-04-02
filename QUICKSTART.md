# Quickstart Guide

Get the Data Context Engine running locally in ~5 minutes.

## Prerequisites

| Requirement | Version | Check |
|------------|---------|-------|
| Python | 3.9+ | `python3 --version` |
| Docker | 20+ | `docker --version` |
| Node.js | 18+ | `node --version` |
| npm | 8+ | `npm --version` |
| GCP CLI | (optional) | `gcloud --version` |

## 1. Clone and Install

```bash
git clone <repo-url> && cd data-context-engine

# Python dependencies
pip install -e ".[dev]" --break-system-packages

# UI dependencies
cd ui && npm install && cd ..
```

> **Note:** `--break-system-packages` is needed on Debian/Ubuntu systems with externally-managed Python. Omit it if using a virtual environment.

## 2. Configure Environment

There are **two config files** to set up, plus GCP authentication.

### 2a. Environment variables (`.env`)

```bash
cp .env.example .env
```

Edit `.env` with the values below:

```bash
# ── Neo4j (required) ──────────────────────────────────────────────
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=knowledge_graph_password
NEO4J_DATABASE=neo4j

# Same values, API-prefixed (used by FastAPI server)
API_NEO4J_URI=bolt://localhost:7687
API_NEO4J_USERNAME=neo4j
API_NEO4J_PASSWORD=knowledge_graph_password
API_NEO4J_DATABASE=neo4j

# ── GCP (required for extractors, Gemini, embeddings) ─────────────
GCP_PROJECT=your-gcp-project-id          # also read as GCP_PROJECT_ID
# GOOGLE_APPLICATION_CREDENTIALS=/path/to/service-account.json  # only if NOT using ADC

# ── Gemini / Vertex AI (for LLM + embeddings) ────────────────────
# Option A: Vertex AI via ADC (preferred, no key needed)
#   The start scripts auto-export these from gcloud config:
#   GOOGLE_CLOUD_PROJECT, GOOGLE_CLOUD_LOCATION, GOOGLE_GENAI_USE_VERTEXAI
#
# Option B: API key (if not using ADC)
# GOOGLE_API_KEY=your-gemini-api-key

# ── dbt (only if using dbt extractor) ─────────────────────────────
# DBT_PROJECT_DIR=path/to/dbt/project

# ── Dataplex (only if using Dataplex extractors) ──────────────────
# DATAPLEX_LOCATION=us-central1
# DATAPLEX_LINEAGE_DAYS_BACK=30
```

### 2b. Plugin configuration (`config/plugins.yaml`)

This file controls which extractors run and their settings. The key field to update is `project_id` under each plugin — it reads from `${GCP_PROJECT_ID}`.

```yaml
# These are the main sections you may need to edit:

storage:
  password: ${NEO4J_PASSWORD:-knowledge_graph_password}   # matches .env

sync:
  dataplex:
    project_id: ${GCP_PROJECT_ID}        # your GCP project
    location: us-central1                 # your Dataplex region

plugins:
  - name: BigQueryExtractor
    enabled: true                         # set false to skip
    config:
      project_id: ${GCP_PROJECT_ID}       # your GCP project
      datasets: [salesforce, stripe, ...]  # which BQ datasets to extract

  - name: BigQueryUsageExtractor
    enabled: true
    config:
      project_id: ${GCP_PROJECT_ID}

  - name: DataplexCatalogExtractor
    enabled: false                        # enable if you have Dataplex catalog
    config:
      project_id: ${GCP_PROJECT_ID}
      locations: [us-central1]

  - name: DataplexLineageExtractor
    enabled: false                        # enable if you have Dataplex lineage
    config:
      project_id: ${GCP_PROJECT_ID}

  - name: DataplexGlossaryExtractor
    enabled: false                        # enable if you have glossaries
    config:
      project_id: ${GCP_PROJECT_ID}
```

> The full file is at `config/plugins.yaml`. The defaults work for the demo project. Only edit `project_id` and `enabled` flags for your setup.

### 2c. GCP Authentication

Most features (BigQuery extraction, Gemini LLM, Vertex AI embeddings, Dataplex) use **Application Default Credentials (ADC)**. Set this up once:

```bash
# 1. Login to GCP
gcloud auth login

# 2. Set your project
gcloud config set project your-gcp-project-id

# 3. Create application default credentials
gcloud auth application-default login
```

The start scripts automatically export `GOOGLE_CLOUD_PROJECT` from your gcloud config. No API keys needed when using ADC.

**Required GCP permissions** (minimum IAM roles):

| Service | Required Role |
|---------|---------------|
| BigQuery | BigQuery Data Viewer, BigQuery Metadata Viewer |
| Dataplex | Dataplex Viewer |
| Vertex AI (embeddings) | Vertex AI User |
| Gemini (LLM) | Vertex AI User |

### Configuration summary

| File | What it controls | Must edit? |
|------|-----------------|------------|
| `.env` | Neo4j credentials, GCP project, API keys | Yes (set `GCP_PROJECT` and Neo4j passwords) |
| `config/plugins.yaml` | Which extractors run, datasets, regions | Only if changing extractors or datasets |
| `gcloud` ADC | Auth for all GCP services | Yes, run `gcloud auth application-default login` |

## 3. Start Everything

**Option A: One command (recommended)**

```bash
./scripts/start_all.sh
```

This starts all services in order:
1. Neo4j (Docker container, waits for healthy)
2. Graph API (port 8000)
3. NL2SQL Service (port 8001)
4. CA Service (port 8002)
5. UI (port 5173)

**Option B: Start services individually**

```bash
# 1. Start Neo4j (required first)
./scripts/start_neo4j.sh

# 2. Start Graph API
./scripts/start_api.sh --bg

# 3. Start UI
./scripts/start_ui.sh --bg
```

## 4. Load Demo Data

With Neo4j and the API running:

```bash
./scripts/load_demo_data.sh
```

This loads dbt models, Dataplex glossary/catalog data, runs entity resolution, relationship discovery, tag enrichment, and generates embeddings. Takes 2-5 minutes.

> To include BigQuery extraction (requires GCP auth), ensure `gcloud auth application-default login` is done first. To skip it: `SKIP_BQ=1 ./scripts/load_demo_data.sh`

## 5. Verify

```bash
# Check API health
curl http://localhost:8000/api/v1/health/

# Check graph statistics
curl -s http://localhost:8000/api/v1/statistics/ | python3 -m json.tool
```

## Access Points

| Service | URL |
|---------|-----|
| Graph Explorer UI | http://localhost:5173 |
| Graph API Docs | http://localhost:8000/api/docs |
| Neo4j Browser | http://localhost:7474 (neo4j / knowledge_graph_password) |
| NL2SQL API Docs | http://localhost:8001/docs |
| CA Service Docs | http://localhost:8002/docs |

## Stop Everything

```bash
./scripts/start_all.sh --stop
```

Or stop individually:

```bash
./scripts/start_ui.sh --stop
./scripts/start_api.sh --stop
./scripts/start_neo4j.sh --stop     # preserves data
```

## Common Issues

**Docker permission denied**
```bash
sudo usermod -aG docker $USER   # then log out and back in
# or: the scripts auto-detect and use sudo when needed
```

**Port already in use**
```bash
# Check what's using a port
lsof -i :8000
# Kill it or change the port
API_PORT=8080 ./scripts/start_api.sh
```

**Neo4j won't start**
```bash
# Check Docker is running
sudo systemctl start docker

# Check container logs
sudo docker logs knowledge-graph-neo4j
```

**GCP auth for extractors**
```bash
gcloud auth application-default login
export GOOGLE_CLOUD_PROJECT=$(gcloud config get-value project)
```

## What's Next

- **Explore the graph:** Open http://localhost:5173 and navigate the Graph page
- **Try the API:** Browse http://localhost:8000/api/docs for all endpoints
- **Run intelligence pipeline:** `./scripts/daily_intelligence.sh` (entity resolution, discovery, embeddings)
- **Develop a plugin:** See `docs/guides/plugin_development_guide.md`
