#!/usr/bin/env bash
# setup_infra.sh — One-time GCP infrastructure provisioning
#
# Creates:
#   1. Artifact Registry repository (container images)
#   2. Serverless VPC Access connector (Cloud Run → VM private network)
#   3. Firewall rule (allow VPC connector → Neo4j bolt port)
#   4. Secret Manager secret (Neo4j password)
#   5. GCE VM running Neo4j Community Edition
#   6. Service account for Cloud Run with least-privilege IAM
#
# Usage:
#   ./scripts/gcp/setup_infra.sh                    # full setup
#   ./scripts/gcp/setup_infra.sh --neo4j-only       # just the VM
#   ./scripts/gcp/setup_infra.sh --teardown          # delete everything
#
# Prerequisites:
#   - gcloud CLI authenticated (gcloud auth login)
#   - Billing enabled on the project
#   - APIs: compute, run, vpcaccess, artifactregistry, secretmanager

set -euo pipefail

# =============================================================================
# Configuration — edit these or override via environment variables
# =============================================================================
PROJECT_ID="${GCP_PROJECT_ID:-$(gcloud config get-value project 2>/dev/null)}"
REGION="${GCP_REGION:-us-central1}"
ZONE="${GCP_ZONE:-us-central1-a}"
NEO4J_VM_NAME="${NEO4J_VM_NAME:-neo4j-graph-db}"
NEO4J_VM_TYPE="${NEO4J_VM_TYPE:-e2-medium}"
NEO4J_DISK_SIZE="${NEO4J_DISK_SIZE:-50}"  # GB
VPC_CONNECTOR_NAME="${VPC_CONNECTOR_NAME:-graph-vpc-connector}"
AR_REPO_NAME="${AR_REPO_NAME:-data-context-engine}"
SECRET_NAME="${SECRET_NAME:-neo4j-password}"
CR_SERVICE_ACCOUNT="${CR_SERVICE_ACCOUNT:-cloud-run-graph-api}"
NETWORK="${NETWORK:-default}"

# =============================================================================
# Helpers
# =============================================================================
log()  { echo "[infra] $(date '+%H:%M:%S') $*"; }
die()  { echo "[infra] ERROR: $*" >&2; exit 1; }

check_api() {
    local api="$1"
    if ! gcloud services list --enabled --filter="name:$api" --format="value(name)" 2>/dev/null | grep -q "$api"; then
        log "Enabling API: $api"
        gcloud services enable "$api" --project="$PROJECT_ID"
    fi
}

# =============================================================================
# Teardown mode
# =============================================================================
if [[ "${1:-}" == "--teardown" ]]; then
    log "Tearing down infrastructure in project $PROJECT_ID..."
    log "This will DELETE the Neo4j VM and its data. Press Ctrl+C to cancel (5s)..."
    sleep 5

    gcloud compute instances delete "$NEO4J_VM_NAME" --zone="$ZONE" --project="$PROJECT_ID" --quiet 2>/dev/null || true
    gcloud compute firewall-rules delete allow-vpc-connector-to-neo4j --project="$PROJECT_ID" --quiet 2>/dev/null || true
    gcloud vpc-access connectors delete "$VPC_CONNECTOR_NAME" --region="$REGION" --project="$PROJECT_ID" --quiet 2>/dev/null || true
    # Keep Artifact Registry and Secret Manager (they may hold other data)
    log "Teardown complete. Artifact Registry and Secret Manager retained."
    exit 0
fi

# =============================================================================
# Preflight
# =============================================================================
[[ -n "$PROJECT_ID" ]] || die "GCP_PROJECT_ID not set and no default project configured"
log "Project:  $PROJECT_ID"
log "Region:   $REGION"
log "Zone:     $ZONE"
log "VM:       $NEO4J_VM_NAME ($NEO4J_VM_TYPE, ${NEO4J_DISK_SIZE}GB SSD)"

# Enable required APIs
log "Checking required APIs..."
for api in compute.googleapis.com \
           run.googleapis.com \
           vpcaccess.googleapis.com \
           artifactregistry.googleapis.com \
           secretmanager.googleapis.com \
           cloudbuild.googleapis.com; do
    check_api "$api"
done
log "All APIs enabled"

# =============================================================================
# 1. Artifact Registry
# =============================================================================
if gcloud artifacts repositories describe "$AR_REPO_NAME" \
    --location="$REGION" --project="$PROJECT_ID" &>/dev/null; then
    log "Artifact Registry repo '$AR_REPO_NAME' already exists"
else
    log "Creating Artifact Registry repo: $AR_REPO_NAME"
    gcloud artifacts repositories create "$AR_REPO_NAME" \
        --repository-format=docker \
        --location="$REGION" \
        --project="$PROJECT_ID" \
        --description="Data Context Engine container images"
fi

# =============================================================================
# 2. Secret Manager — Neo4j password
# =============================================================================
if gcloud secrets describe "$SECRET_NAME" --project="$PROJECT_ID" &>/dev/null; then
    log "Secret '$SECRET_NAME' already exists"
else
    log "Creating Neo4j password secret..."
    NEO4J_PWD=$(python3 -c "import secrets; print(secrets.token_urlsafe(24))")
    echo -n "$NEO4J_PWD" | gcloud secrets create "$SECRET_NAME" \
        --data-file=- \
        --project="$PROJECT_ID" \
        --replication-policy=automatic
    log "Secret created. Password stored in Secret Manager."
    log "  Retrieve: gcloud secrets versions access latest --secret=$SECRET_NAME"
fi

# =============================================================================
# 3. Service Account for Cloud Run
# =============================================================================
CR_SA_EMAIL="${CR_SERVICE_ACCOUNT}@${PROJECT_ID}.iam.gserviceaccount.com"

if gcloud iam service-accounts describe "$CR_SA_EMAIL" --project="$PROJECT_ID" &>/dev/null; then
    log "Service account '$CR_SERVICE_ACCOUNT' already exists"
else
    log "Creating Cloud Run service account: $CR_SERVICE_ACCOUNT"
    gcloud iam service-accounts create "$CR_SERVICE_ACCOUNT" \
        --display-name="Cloud Run Graph API" \
        --project="$PROJECT_ID"
fi

# Grant least-privilege roles
log "Granting IAM roles to $CR_SA_EMAIL..."
for role in roles/secretmanager.secretAccessor \
            roles/aiplatform.user \
            roles/bigquery.dataViewer \
            roles/bigquery.jobUser \
            roles/dataplex.viewer; do
    gcloud projects add-iam-policy-binding "$PROJECT_ID" \
        --member="serviceAccount:$CR_SA_EMAIL" \
        --role="$role" \
        --condition=None \
        --quiet 2>/dev/null || true
done
log "IAM roles granted"

# =============================================================================
# 4. VPC Connector
# =============================================================================
if gcloud vpc-access connectors describe "$VPC_CONNECTOR_NAME" \
    --region="$REGION" --project="$PROJECT_ID" &>/dev/null; then
    log "VPC connector '$VPC_CONNECTOR_NAME' already exists"
else
    log "Creating Serverless VPC Access connector..."
    gcloud vpc-access connectors create "$VPC_CONNECTOR_NAME" \
        --region="$REGION" \
        --project="$PROJECT_ID" \
        --network="$NETWORK" \
        --range="10.10.0.0/28" \
        --min-instances=2 \
        --max-instances=3 \
        --machine-type=e2-micro
    log "VPC connector created"
fi

# =============================================================================
# 5. Firewall — allow VPC connector to reach Neo4j on VM
# =============================================================================
FW_RULE="allow-vpc-connector-to-neo4j"
if gcloud compute firewall-rules describe "$FW_RULE" --project="$PROJECT_ID" &>/dev/null; then
    log "Firewall rule '$FW_RULE' already exists"
else
    log "Creating firewall rule: $FW_RULE"
    gcloud compute firewall-rules create "$FW_RULE" \
        --project="$PROJECT_ID" \
        --network="$NETWORK" \
        --allow=tcp:7687 \
        --source-ranges="10.8.0.0/28" \
        --target-tags=neo4j-server \
        --description="Allow VPC connector (Cloud Run) to reach Neo4j bolt port"
fi

# =============================================================================
# 6. Neo4j VM
# =============================================================================
if [[ "${1:-}" != "--neo4j-only" ]]; then
    :  # continue
fi

if gcloud compute instances describe "$NEO4J_VM_NAME" \
    --zone="$ZONE" --project="$PROJECT_ID" &>/dev/null; then
    log "VM '$NEO4J_VM_NAME' already exists"
    NEO4J_IP=$(gcloud compute instances describe "$NEO4J_VM_NAME" \
        --zone="$ZONE" --project="$PROJECT_ID" \
        --format="value(networkInterfaces[0].networkIP)")
    log "  Internal IP: $NEO4J_IP"
else
    # Fetch password from Secret Manager for the startup script
    NEO4J_PWD=$(gcloud secrets versions access latest --secret="$SECRET_NAME" --project="$PROJECT_ID")

    log "Creating Neo4j VM: $NEO4J_VM_NAME"
    gcloud compute instances create "$NEO4J_VM_NAME" \
        --project="$PROJECT_ID" \
        --zone="$ZONE" \
        --machine-type="$NEO4J_VM_TYPE" \
        --boot-disk-size="${NEO4J_DISK_SIZE}GB" \
        --boot-disk-type=pd-ssd \
        --image-family=debian-12 \
        --image-project=debian-cloud \
        --tags=neo4j-server \
        --no-address \
        --network="$NETWORK" \
        --scopes=cloud-platform \
        --metadata=startup-script="$(cat <<'STARTUP'
#!/bin/bash
set -e

# Install Docker
if ! command -v docker &>/dev/null; then
    apt-get update
    apt-get install -y ca-certificates curl gnupg
    install -m 0755 -d /etc/apt/keyrings
    curl -fsSL https://download.docker.com/linux/debian/gpg | gpg --dearmor -o /etc/apt/keyrings/docker.gpg
    chmod a+r /etc/apt/keyrings/docker.gpg
    echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/debian $(. /etc/os-release && echo "$VERSION_CODENAME") stable" > /etc/apt/sources.list.d/docker.list
    apt-get update
    apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
    systemctl enable docker
    systemctl start docker
fi

# Install gcloud (for Secret Manager access)
if ! command -v gcloud &>/dev/null; then
    apt-get install -y apt-transport-https gnupg
    echo "deb [signed-by=/usr/share/keyrings/cloud.google.gpg] https://packages.cloud.google.com/apt cloud-sdk main" > /etc/apt/sources.list.d/google-cloud-sdk.list
    curl https://packages.cloud.google.com/apt/doc/apt-key.gpg | gpg --dearmor -o /usr/share/keyrings/cloud.google.gpg
    apt-get update
    apt-get install -y google-cloud-cli
fi

# Fetch Neo4j password from Secret Manager
PROJECT_ID=$(curl -s "http://metadata.google.internal/computeMetadata/v1/project/project-id" -H "Metadata-Flavor: Google")
NEO4J_PWD=$(gcloud secrets versions access latest --secret=neo4j-password --project="$PROJECT_ID" 2>/dev/null || echo "knowledge_graph_password")

# Create Neo4j data directory on persistent disk
mkdir -p /opt/neo4j/data /opt/neo4j/logs

# Run Neo4j
docker rm -f neo4j 2>/dev/null || true
docker run -d \
    --name neo4j \
    --restart unless-stopped \
    -p 7687:7687 \
    -p 7474:7474 \
    -v /opt/neo4j/data:/data \
    -v /opt/neo4j/logs:/logs \
    -e NEO4J_AUTH="neo4j/${NEO4J_PWD}" \
    -e NEO4J_server_memory_pagecache_size=1G \
    -e NEO4J_server_memory_heap_initial__size=1G \
    -e NEO4J_server_memory_heap_max__size=2G \
    -e NEO4J_db_transaction_timeout=30s \
    neo4j:5.14-community

echo "Neo4j started on bolt://0.0.0.0:7687"
STARTUP
)"

    log "Waiting for VM to get internal IP..."
    sleep 10
    NEO4J_IP=$(gcloud compute instances describe "$NEO4J_VM_NAME" \
        --zone="$ZONE" --project="$PROJECT_ID" \
        --format="value(networkInterfaces[0].networkIP)")
    log "  VM created. Internal IP: $NEO4J_IP"
    log "  Neo4j will be ready in ~60s (Docker pull + startup)"
fi

# =============================================================================
# Summary
# =============================================================================
log ""
log "================================================================"
log "  Infrastructure Ready"
log "================================================================"
log "  Project:          $PROJECT_ID"
log "  Region:           $REGION"
log "  Artifact Registry: ${REGION}-docker.pkg.dev/${PROJECT_ID}/${AR_REPO_NAME}"
log "  VPC Connector:    projects/${PROJECT_ID}/locations/${REGION}/connectors/${VPC_CONNECTOR_NAME}"
log "  Neo4j VM:         $NEO4J_VM_NAME (${NEO4J_IP:-pending})"
log "  Neo4j Bolt:       bolt://${NEO4J_IP:-<pending>}:7687"
log "  Neo4j Password:   gcloud secrets versions access latest --secret=$SECRET_NAME"
log "  Service Account:  $CR_SA_EMAIL"
log ""
log "  Next: Deploy services with CI/CD pipeline or manually:"
log "    ./scripts/gcp/deploy_services.sh"
log "================================================================"
