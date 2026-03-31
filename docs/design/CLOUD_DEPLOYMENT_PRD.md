# Cloud Deployment PRD — Data Context Engine on GCP

## Document Status

| Field | Value |
|-------|-------|
| Status | Draft |
| Author | Platform Team |
| Date | 2026-03-24 |
| Phase | Cloud Deployment |
| Depends On | PLATFORM_DEPLOYMENT_PRD.md (data pipeline), DATAPLEX_GLOSSARY_SYNC_PRD.md (glossary push) |

---

## 1. Business Context

The Data Context Engine runs locally against a Docker Neo4j instance. To serve teams beyond the developer's laptop, it needs a cloud deployment that:
- Is accessible to authorized users without SSH tunnels
- Survives machine reboots and developer absence
- Scales to zero when idle (cost control)
- Populates a fresh knowledge graph from scratch and keeps it current
- Pushes curated ontology terms back to Dataplex Business Glossary

This PRD describes the **full journey from an empty GCP project to a running, data-populated platform with bidirectional Dataplex integration**.

---

## 2. Objectives

| # | Objective | Measure |
|---|-----------|---------|
| O1 | Single-command infrastructure provisioning | `setup_infra.sh` completes in < 10 minutes |
| O2 | Automated service deployment on every commit | GitHub Actions pipeline deploys 4 services to Cloud Run in < 15 minutes |
| O3 | Data population pipeline runs on the Neo4j VM | `deploy_platform.sh` populates 400+ entities, 800+ relationships |
| O4 | Glossary sync pushes editor terms to Dataplex | `POST /ontology/sync/push` syncs approved terms with < 1% failure rate |
| O5 | Zero public endpoints | All Cloud Run services require IAM authentication |
| O6 | Cost under $50/month for idle/low-traffic usage | Neo4j VM + VPC connector = ~$32/month fixed; Cloud Run scales to zero |

---

## 3. Architecture

```
                        Internet
                           │
                    ┌──────┴──────┐
                    │  Cloud IAP  │  (browser auth)
                    │  or IAM     │  (service-to-service)
                    └──────┬──────┘
                           │
              ┌────────────┼────────────┐
              │            │            │
        ┌─────┴─────┐ ┌───┴───┐ ┌─────┴─────┐
        │ Cloud Run  │ │Cloud  │ │ Cloud Run  │
        │ UI (nginx) │ │Run    │ │ NL2SQL     │
        │ port 80    │ │CA Svc │ │ port 8001  │
        └─────┬──────┘ │ 8002  │ └─────┬──────┘
              │        └───┬───┘       │
              │            │           │
              └────────────┼───────────┘
                           │ /api proxy
                    ┌──────┴──────┐
                    │  Cloud Run   │
                    │  Graph API   │
                    │  port 8000   │
                    └──────┬──────┘
                           │ bolt:// via VPC connector
                    ┌──────┴──────┐
                    │  GCE VM     │
                    │  Neo4j 5.14 │
                    │  (internal) │
                    └─────────────┘
```

### Components

| Component | Runtime | Scaling | Data |
|-----------|---------|---------|------|
| **Graph API** | Cloud Run (1GB, 1 CPU) | 0–5 instances | Connects to Neo4j via VPC |
| **NL2SQL Service** | Cloud Run (1GB, 1 CPU) | 0–3 instances | Connects to Graph API + Neo4j |
| **CA Service** | Cloud Run (512MB, 1 CPU) | 0–3 instances | Connects to Graph API |
| **UI** | Cloud Run (256MB, nginx) | 0–3 instances | Static build, proxies to APIs |
| **Neo4j** | GCE VM (e2-medium, 50GB SSD) | Always-on | Persistent disk, no public IP |

### Networking

- **VPC Connector** (`graph-vpc-connector`): Serverless VPC Access, `10.8.0.0/28`, e2-micro instances
- **Firewall**: Only VPC connector range (`10.8.0.0/28`) can reach Neo4j bolt port (7687)
- **Neo4j**: No external IP, only reachable from within the VPC
- **Cloud Run**: All services use `--no-allow-unauthenticated`

### Authentication

| Path | Method |
|------|--------|
| Browser → UI | Identity-Aware Proxy (IAP) or `gcloud run services proxy` |
| Service → Service | Cloud Run IAM (service account identity tokens) |
| GitHub → GCP | Workload Identity Federation (no keys) |
| API → Neo4j | Password from Secret Manager |
| API → Vertex AI | Application Default Credentials (ADC) |
| API → Dataplex | Application Default Credentials (ADC) |

---

## 4. Deployment Phases

### Phase 1: Infrastructure Provisioning (one-time)

**Script**: `scripts/gcp/setup_infra.sh`

| Step | Resource | Purpose |
|------|----------|---------|
| 1 | Enable APIs | compute, run, vpcaccess, artifactregistry, secretmanager, cloudbuild |
| 2 | Artifact Registry | Docker image repository (`data-context-engine`) |
| 3 | Secret Manager | Neo4j password (auto-generated, 24-char token) |
| 4 | Service Account | `cloud-run-graph-api@` with roles: secretAccessor, aiplatform.user, bigquery.dataViewer, bigquery.jobUser, dataplex.viewer |
| 5 | VPC Connector | Serverless VPC Access connector for Cloud Run → VM |
| 6 | Firewall | Allow VPC connector → Neo4j bolt:7687 |
| 7 | GCE VM | Neo4j 5.14 Community, e2-medium, 50GB SSD, Docker auto-install |

**Idempotent**: Safe to re-run. Skips existing resources.

**Teardown**: `setup_infra.sh --teardown` deletes VM, firewall, connector (keeps AR + secrets).

### Phase 2: Data Population

**Script**: `scripts/deploy_platform.sh` (run on the Neo4j VM or any machine with bolt access)

| Stage | Action | Duration |
|-------|--------|----------|
| 1 | Preflight checks (Neo4j, GCP, Python) | < 1 min |
| 2 | Generate SaaS source data → BigQuery (15 tables, ~180K rows) | ~5 min |
| 3 | Extract BigQuery metadata → Neo4j | ~3 min |
| 4 | Load dbt models + Dataplex glossary/catalog → Neo4j | ~5 min |
| 5 | Intelligence pipeline (resolution, discovery, tags, embeddings) | ~20 min |
| 6 | Verification (entity counts, relationship counts) | < 1 min |

**Expected result**: 400+ entities, 800+ relationships, 100+ SAME_AS cross-system links.

**Skip BigQuery**: `deploy_platform.sh --skip-bigquery` if BQ data already exists.

### Phase 3: Service Deployment

**Manual**: `scripts/gcp/deploy_services.sh`
**Automated**: Push to `main` triggers `.github/workflows/deploy-dev.yml`

| Step | Service | Image | Port |
|------|---------|-------|------|
| 1 | Graph API | `graph-api:$SHA` | 8000 |
| 2 | NL2SQL | `nl2sql:$SHA` | 8001 |
| 3 | CA Service | `ca-service:$SHA` | 8002 |
| 4 | UI | `ui:$SHA` | 80 |
| 5 | CORS update | Set `API_CORS_ORIGINS` to UI URL | — |

**Deployment order matters**: Graph API first (others depend on it), UI last (needs all backend URLs for nginx config).

### Phase 4: Glossary Sync (optional, post-deployment)

Once the platform is running with data:

1. **Verify connectivity**: `GET /api/v1/ontology/sync/health`
2. **Review pending terms**: `GET /api/v1/ontology/sync/pending`
3. **Approve terms for sync**: `POST /api/v1/ontology/sync/approve` with term IDs
4. **Push to Dataplex**: `POST /api/v1/ontology/sync/push`
5. **Monitor**: `GET /api/v1/ontology/sync/history`

**What gets synced**: Glossary categories, terms (with descriptions, abbreviations, contacts), and relationships (synonyms, related terms, definitions) are pushed to Dataplex Business Glossary via the Dataplex Catalog API.

**Direction**: One-way push (Editor → Dataplex). Editor is source of truth.

**Approval gate**: New/modified terms must be explicitly approved before sync.

**Configuration**: `config/plugins.yaml` → `sync.dataplex` section maps editor glossary IDs to Dataplex glossary IDs.

### Phase 5: Ongoing Operations

| Task | Frequency | How |
|------|-----------|-----|
| Intelligence pipeline | Daily | `daily_intelligence.sh` via cron on Neo4j VM |
| Service updates | On commit | GitHub Actions CI/CD |
| Glossary sync | On demand | `POST /ontology/sync/push` via UI or API |
| Neo4j backup | Weekly | `gcloud compute disks snapshot` on VM boot disk |
| Monitor health | Continuous | `GET /api/v1/health/`, `GET /api/v1/graph/health` |

---

## 5. Configuration

### Environment Variables (Cloud Run)

| Variable | Service | Source | Purpose |
|----------|---------|--------|---------|
| `API_NEO4J_URI` | Graph API | deploy script | `bolt://<vm-ip>:7687` |
| `API_NEO4J_PASSWORD` | Graph API | Secret Manager | Neo4j auth |
| `API_ENVIRONMENT` | Graph API | static | `production` (disables docs) |
| `API_CORS_ORIGINS` | Graph API | deploy script | UI Cloud Run URL |
| `GOOGLE_CLOUD_PROJECT` | All | static | GCP project ID |
| `GRAPH_API_URL` | NL2SQL, CA | deploy script | Graph API Cloud Run URL |
| `NEO4J_URI` | NL2SQL | deploy script | `bolt://<vm-ip>:7687` |
| `NEO4J_PASSWORD` | NL2SQL | Secret Manager | Neo4j auth |

### plugins.yaml (on Neo4j VM for extraction)

No edits needed for a standard deployment. All sensitive values use `${ENV_VAR}` substitution. The sync section requires `GCP_PROJECT_ID` and optionally `DATAPLEX_LOCATION`.

---

## 6. Security

| Control | Implementation |
|---------|---------------|
| No public endpoints | `--no-allow-unauthenticated` on all Cloud Run services |
| IAM-only access | Cloud Run invoker role required |
| No service account keys | Workload Identity Federation for CI/CD |
| Neo4j not internet-accessible | No external IP, firewall restricts to VPC connector |
| Secrets in Secret Manager | Neo4j password, not in env vars or code |
| CORS locked | Only UI Cloud Run URL allowed |
| Security headers | X-Content-Type-Options, X-Frame-Options, Referrer-Policy, Permissions-Policy, HSTS |
| Error details hidden | Generic error messages to clients, details in server logs |
| API docs disabled in production | `API_ENVIRONMENT=production` hides /api/docs |
| Least-privilege IAM | Service account has only: secretAccessor, aiplatform.user, bigquery.dataViewer, dataplex.viewer |

---

## 7. Cost Estimate (us-central1)

| Resource | Spec | Monthly Cost |
|----------|------|-------------|
| GCE VM (Neo4j) | e2-medium, always-on | ~$25 |
| Boot Disk | 50GB SSD | ~$8.50 |
| VPC Connector | e2-micro x 2-3 | ~$7 |
| Cloud Run (idle) | 4 services, scale-to-zero | ~$0-5 |
| Artifact Registry | < 2GB images | ~$0.20 |
| Secret Manager | 1 secret, < 100 accesses/month | ~$0.06 |
| **Total (idle)** | | **~$41** |
| **Total (moderate traffic)** | ~100 req/day | **~$45-55** |

---

## 8. Deployment Checklist

### First-Time Setup
- [ ] GCP project with billing enabled
- [ ] `gcloud auth application-default login`
- [ ] `gcloud config set project <project-id>`
- [ ] Run `scripts/gcp/setup_infra.sh`
- [ ] SSH to Neo4j VM, verify Neo4j is healthy
- [ ] Run `scripts/deploy_platform.sh` (from VM or machine with Neo4j bolt access)
- [ ] Verify entity count > 400 via `deploy_platform.sh --verify-only`
- [ ] Run `scripts/gcp/deploy_services.sh` (or push to main for CI/CD)
- [ ] Verify all 4 Cloud Run services are healthy
- [ ] Access UI via `gcloud run services proxy ui --region=us-central1`

### CI/CD Setup (one-time)
- [ ] Run `scripts/gcp/setup_github_wif.sh <org>/<repo>`
- [ ] Set GitHub secrets: `GCP_PROJECT_ID`, `GCP_WIF_PROVIDER`, `GCP_SERVICE_ACCOUNT`
- [ ] Push to main and verify workflow completes

### Glossary Sync (post-deployment)
- [ ] Verify `GET /ontology/sync/health` returns healthy
- [ ] Review and approve terms via `POST /ontology/sync/approve`
- [ ] Trigger sync via `POST /ontology/sync/push`
- [ ] Verify terms appear in Dataplex Console → Business Glossary

---

## 9. Existing Deployment Artifacts

| Artifact | Path | Purpose |
|----------|------|---------|
| Infrastructure script | `scripts/gcp/setup_infra.sh` | VPC, VM, AR, secrets, IAM |
| Service deploy script | `scripts/gcp/deploy_services.sh` | Build + push + deploy to Cloud Run |
| WIF setup script | `scripts/gcp/setup_github_wif.sh` | GitHub ↔ GCP auth |
| CI/CD workflow | `.github/workflows/deploy-dev.yml` | Auto-deploy on push to main |
| Data pipeline | `scripts/deploy_platform.sh` | BQ data → Neo4j → intelligence |
| Intelligence pipeline | `scripts/daily_intelligence.sh` | Resolution, discovery, tags, embeddings |
| Graph API Dockerfile | `Dockerfile` | Python 3.11, uvicorn |
| NL2SQL Dockerfile | `Dockerfile.nl2sql` | Python 3.11, uvicorn |
| CA Service Dockerfile | `Dockerfile.ca` | Python 3.11, uvicorn |
| UI Dockerfile | `Dockerfile.ui` | Node build → nginx static |
| Docker ignore | `.dockerignore` | Keeps images lean |
| Docker Compose | `docker-compose.yml` | Local development |
| Plugin config | `config/plugins.yaml` | Extractor + sync configuration |
| Glossary sync code | `knowledge_extraction/ontology/sync/` | Dataplex push engine |
| Sync API endpoints | `knowledge_extraction/api/routers/ontology.py` | REST API for sync operations |

---

## 10. Open Questions

1. **IAP vs proxy**: Should we set up Identity-Aware Proxy for browser access to the UI, or is `gcloud run services proxy` sufficient for now?
2. **Daily pipeline scheduling**: Cron on the Neo4j VM, or Cloud Scheduler → Cloud Run Job?
3. **Neo4j backups**: Manual disk snapshots, or automated via Cloud Scheduler + `gcloud compute disks snapshot`?
4. **Multi-environment**: Do we need staging + production, or is a single dev environment sufficient for now?
5. **Glossary sync automation**: Should the sync be triggered automatically after the intelligence pipeline, or remain manual?
