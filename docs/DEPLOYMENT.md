# Data Context Engine - Deployment Guide

This guide covers deploying the platform from local development through GCP Cloud Run production.

*Last updated: 2026-03-30*

---

## Table of Contents

1. [Local Development](#local-development)
2. [Cloud Deployment (GCP)](#cloud-deployment-gcp)
3. [Data Population](#data-population)
4. [Glossary Sync](#glossary-sync)
5. [Ongoing Operations](#ongoing-operations)
6. [Environment Variables](#environment-variables)
7. [Health Checks](#health-checks)
8. [Troubleshooting](#troubleshooting)

---

## Local Development

### Prerequisites

- Docker (for Neo4j)
- Python 3.11+
- Node.js 22+ (for UI)
- GCP ADC: `gcloud auth application-default login`

### Start Services

```bash
# 1. Start Neo4j (Docker, idempotent)
./scripts/start_neo4j.sh

# 2. Start Graph API (port 8000)
./scripts/start_api.sh --bg

# 3. Start UI dev server (port 5173, proxies /api to 8000)
./scripts/start_ui.sh --bg

# 4. (Optional) Start NL2SQL Service (port 8001)
export NEO4J_PASSWORD=knowledge_graph_password
python -m uvicorn nl2sql_service.main:app --host 0.0.0.0 --port 8001 --reload &
```

### Access Points

| Service | URL |
|---------|-----|
| Graph Explorer UI | http://localhost:5173 |
| Graph API | http://localhost:8000 |
| Graph API Docs | http://localhost:8000/api/docs |
| Neo4j Browser | http://localhost:7474 |
| NL2SQL Service | http://localhost:8001 |

### Stop Services

```bash
./scripts/start_api.sh --stop
./scripts/start_ui.sh --stop
./scripts/start_neo4j.sh --stop   # preserves data
```

---

## Cloud Deployment (GCP)

### Architecture

```
Internet → Cloud IAP/IAM → Cloud Run (UI, API, NL2SQL, CA)
                                    │
                              VPC Connector (private)
                                    │
                              GCE VM: Neo4j
                              (no public IP)
```

All Cloud Run services require IAM authentication (`--no-allow-unauthenticated`).
The Neo4j VM has **no public IP** — it is only reachable from Cloud Run via the VPC connector.

### Prerequisites

```bash
gcloud auth login
gcloud auth application-default login
gcloud config set project <your-project-id>
export GCP_PROJECT_ID=$(gcloud config get-value project)
```

### Step 1: Provision Infrastructure (one-time, ~5 min)

```bash
./scripts/gcp/setup_infra.sh
```

This creates:
- **Artifact Registry** repository for container images
- **Secret Manager** secret for Neo4j password (auto-generated)
- **Service account** for Cloud Run with least-privilege IAM roles
- **VPC connector** for Cloud Run → Neo4j private networking
- **Firewall rule** allowing only the VPC connector to reach Neo4j bolt port
- **GCE VM** running Neo4j 5.14 Community (e2-medium, 50GB SSD, **no public IP**)

Configuration (override via env vars):

| Variable | Default | Description |
|----------|---------|-------------|
| `GCP_PROJECT_ID` | `gcloud` default | GCP project |
| `GCP_REGION` | `us-central1` | Deployment region |
| `GCP_ZONE` | `us-central1-a` | VM zone |
| `NEO4J_VM_TYPE` | `e2-medium` | VM machine type |
| `NEO4J_DISK_SIZE` | `50` | Boot disk size (GB) |

Teardown: `./scripts/gcp/setup_infra.sh --teardown`

### Step 2: Populate Data (~30-45 min)

Run the data pipeline from a machine that can reach Neo4j (SSH into the VM, or use IAP tunnel):

```bash
# SSH to Neo4j VM (IAP tunnel, no public IP needed)
gcloud compute ssh neo4j-graph-db --zone=us-central1-a --tunnel-through-iap

# On the VM (or any machine with bolt access):
./scripts/deploy_platform.sh
```

Stages:
1. Preflight checks
2. Generate SaaS source data → BigQuery (15 tables, ~180K rows)
3. Extract BigQuery metadata → Neo4j
4. Load dbt + Dataplex data → Neo4j
5. Run intelligence pipeline (resolution, discovery, tags, embeddings)
6. Verification

Skip BigQuery generation if data already exists: `./scripts/deploy_platform.sh --skip-bigquery`

### Step 3: Deploy Services (~10 min)

**Option A: Manual**

```bash
./scripts/gcp/deploy_services.sh
```

**Option B: CI/CD (recommended)**

Set up GitHub Actions with Workload Identity Federation (no service account keys):

```bash
# One-time: link GitHub repo to GCP
./scripts/gcp/setup_github_wif.sh your-org/data-context-engine
```

Set these GitHub repository secrets (values printed by the script above):
- `GCP_PROJECT_ID`
- `GCP_WIF_PROVIDER`
- `GCP_SERVICE_ACCOUNT`

Then push to `main` — the workflow builds 4 images in parallel and deploys them:

| Service | Image | Port | Memory |
|---------|-------|------|--------|
| Graph API | `graph-api` | 8000 | 1GB |
| NL2SQL | `nl2sql` | 8001 | 1GB |
| CA Service | `ca-service` | 8002 | 512MB |
| UI (nginx) | `ui` | 80 | 256MB |

### Step 4: Access the Platform

```bash
# Proxy a service to your localhost (requires gcloud + IAM permissions)
gcloud run services proxy ui --region=us-central1
# Opens http://localhost:8080 → Cloud Run UI

gcloud run services proxy graph-api --region=us-central1 --port=8000
# Opens http://localhost:8000 → Cloud Run Graph API
```

---

## Data Population

### Full Pipeline (first deployment)

```bash
./scripts/deploy_platform.sh
```

### Daily Intelligence (keep graph fresh)

```bash
./scripts/daily_intelligence.sh config/plugins.yaml $GCP_PROJECT_ID us
```

Runs: entity resolution → column resolution → usage ingestion → relationship discovery → tag enrichment → embeddings → health snapshot.

Schedule via cron on the Neo4j VM:
```bash
# Run nightly at 2 AM
0 2 * * * cd /path/to/repo && ./scripts/daily_intelligence.sh config/plugins.yaml $GCP_PROJECT_ID us >> logs/intelligence.log 2>&1
```

### Verify

```bash
./scripts/deploy_platform.sh --verify-only
# Or via API:
curl http://localhost:8000/api/v1/health/
curl http://localhost:8000/api/v1/statistics/
```

---

## Glossary Sync

The platform can push ontology terms to Dataplex Business Glossary. This is a **one-way push** (editor → Dataplex).

### Configuration

In `config/plugins.yaml`:
```yaml
sync:
  dataplex:
    project_id: ${GCP_PROJECT_ID}
    location: ${DATAPLEX_LOCATION:-us-central1}
    glossary_mapping:
      saas-analytics-glossary: saas-analytics-glossary
```

### Workflow

```bash
# 1. Verify connectivity
curl http://localhost:8000/api/v1/ontology/sync/health

# 2. Review pending terms
curl http://localhost:8000/api/v1/ontology/sync/pending

# 3. Approve terms for sync
curl -X POST http://localhost:8000/api/v1/ontology/sync/approve \
  -H "Content-Type: application/json" \
  -d '{"term_ids": ["term-1", "term-2"]}'

# 4. Push to Dataplex
curl -X POST http://localhost:8000/api/v1/ontology/sync/push

# 5. View sync history
curl http://localhost:8000/api/v1/ontology/sync/history
```

What gets synced: categories, terms (descriptions, abbreviations, contacts), relationships (synonyms, related terms, definitions).

---

## Ongoing Operations

| Task | Frequency | Command |
|------|-----------|---------|
| Intelligence pipeline | Daily | `./scripts/daily_intelligence.sh` |
| Service updates | On push to main | CI/CD auto-deploys |
| Glossary sync | On demand | `POST /ontology/sync/push` |
| Neo4j backup | Weekly | `gcloud compute disks snapshot neo4j-graph-db-disk --zone=us-central1-a` |
| Health check | Continuous | `GET /api/v1/health/` |

---

## Environment Variables

### Graph API (Cloud Run)

| Variable | Description | Default |
|----------|-------------|---------|
| `API_NEO4J_URI` | Neo4j bolt URI | `bolt://localhost:7687` |
| `API_NEO4J_USERNAME` | Neo4j user | `neo4j` |
| `API_NEO4J_PASSWORD` | Neo4j password | (required) |
| `API_NEO4J_DATABASE` | Neo4j database | `neo4j` |
| `API_NEO4J_ENCRYPTED` | Use TLS for Neo4j | `false` |
| `API_ENVIRONMENT` | `development` or `production` | `development` |
| `API_CORS_ORIGINS` | Comma-separated allowed origins | `http://localhost:5173,http://localhost:3000` |
| `GOOGLE_CLOUD_PROJECT` | GCP project (for Vertex AI) | (from gcloud) |

### NL2SQL Service (Cloud Run)

| Variable | Description |
|----------|-------------|
| `GRAPH_API_URL` | Graph API Cloud Run URL |
| `NEO4J_URI` | Neo4j bolt URI |
| `NEO4J_PASSWORD` | Neo4j password |
| `GOOGLE_CLOUD_PROJECT` | GCP project |

### Extraction Pipeline (Neo4j VM)

| Variable | Description |
|----------|-------------|
| `NEO4J_PASSWORD` | Neo4j password |
| `GCP_PROJECT_ID` | GCP project |

All plugin configuration is in `config/plugins.yaml` with `${ENV_VAR}` substitution.

---

## Health Checks

```bash
# Graph API
curl http://localhost:8000/api/v1/health/

# Expected response:
# {"status":"healthy","storage_connected":true,"neo4j_version":"5.14.0",...}

# NL2SQL Service
curl http://localhost:8001/health

# Graph health (entity/relationship stats)
curl http://localhost:8000/api/v1/graph/health
```

---

## Troubleshooting

### Neo4j not reachable from Cloud Run

```bash
# Verify VM is running
gcloud compute instances describe neo4j-graph-db --zone=us-central1-a --format="value(status)"

# Verify VPC connector exists
gcloud vpc-access connectors describe graph-vpc-connector --region=us-central1

# Verify firewall rule
gcloud compute firewall-rules describe allow-vpc-connector-to-neo4j

# SSH to VM and check Neo4j
gcloud compute ssh neo4j-graph-db --zone=us-central1-a --tunnel-through-iap
sudo docker logs neo4j
```

### Cloud Run service won't start

```bash
# Check logs
gcloud run services logs read graph-api --region=us-central1 --limit=50

# Common issue: missing env vars
gcloud run services describe graph-api --region=us-central1 --format="value(spec.template.spec.containers[0].env)"
```

### Data pipeline fails

```bash
# Check if Neo4j is healthy
python3 -c "import socket; s=socket.socket(); s.settimeout(3); s.connect(('127.0.0.1',7687)); print('OK')"

# Check GCP credentials
gcloud auth print-access-token > /dev/null && echo "ADC OK"

# Run verification only
./scripts/deploy_platform.sh --verify-only
```

### CORS errors in browser

The UI must be served from an origin listed in `API_CORS_ORIGINS`. In Cloud Run, the deploy script automatically sets this to the UI service URL. For local development, `http://localhost:5173` is included by default.

---

## Cost Estimate (us-central1, idle/low-traffic)

| Resource | Monthly |
|----------|---------|
| GCE VM (e2-medium, always-on) | ~$25 |
| Boot disk (50GB SSD) | ~$8.50 |
| VPC connector (e2-micro x2-3) | ~$7 |
| Cloud Run (4 services, scale-to-zero) | ~$0-5 |
| Artifact Registry (< 2GB) | ~$0.20 |
| **Total** | **~$41-46** |
