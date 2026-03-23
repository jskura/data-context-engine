#!/usr/bin/env bash
# deploy_services.sh — Build and deploy all services to Cloud Run
#
# This script is for manual deployments. The CI/CD pipeline
# (.github/workflows/deploy-dev.yml) handles automated deployments.
#
# Usage:
#   ./scripts/gcp/deploy_services.sh                # deploy all
#   ./scripts/gcp/deploy_services.sh --service api   # deploy one service
#
# Prerequisites:
#   - Infrastructure provisioned (./scripts/gcp/setup_infra.sh)
#   - Docker configured for Artifact Registry (gcloud auth configure-docker)

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$(dirname "$SCRIPT_DIR")")"

# =============================================================================
# Configuration
# =============================================================================
PROJECT_ID="${GCP_PROJECT_ID:-$(gcloud config get-value project 2>/dev/null)}"
REGION="${GCP_REGION:-us-central1}"
ZONE="${GCP_ZONE:-us-central1-a}"
AR_REPO="${GCP_REGION:-us-central1}-docker.pkg.dev/${PROJECT_ID}/${AR_REPO_NAME:-data-context-engine}"
VPC_CONNECTOR="projects/${PROJECT_ID}/locations/${REGION}/connectors/${VPC_CONNECTOR_NAME:-graph-vpc-connector}"
CR_SA="${CR_SERVICE_ACCOUNT:-cloud-run-graph-api}@${PROJECT_ID}.iam.gserviceaccount.com"
SECRET_NAME="${SECRET_NAME:-neo4j-password}"
NEO4J_VM_NAME="${NEO4J_VM_NAME:-neo4j-graph-db}"
DEPLOY_SERVICE="${2:-all}"  # default: deploy all

# Resolve Neo4j internal IP
NEO4J_IP=$(gcloud compute instances describe "$NEO4J_VM_NAME" \
    --zone="$ZONE" --project="$PROJECT_ID" \
    --format="value(networkInterfaces[0].networkIP)" 2>/dev/null) \
    || { echo "ERROR: Cannot find Neo4j VM. Run setup_infra.sh first."; exit 1; }

NEO4J_URI="bolt://${NEO4J_IP}:7687"

log()  { echo "[deploy] $(date '+%H:%M:%S') $*"; }

# =============================================================================
# Parse args
# =============================================================================
SINGLE_SERVICE=""
for arg in "$@"; do
    case "$arg" in
        --service) SINGLE_SERVICE="next" ;;
        *)
            if [[ "$SINGLE_SERVICE" == "next" ]]; then
                SINGLE_SERVICE="$arg"
            fi
            ;;
    esac
done

# =============================================================================
# Auth for Artifact Registry
# =============================================================================
log "Configuring Docker for Artifact Registry..."
gcloud auth configure-docker "${REGION}-docker.pkg.dev" --quiet 2>/dev/null

TAG="$(git -C "$PROJECT_DIR" rev-parse --short HEAD 2>/dev/null || echo 'latest')"
log "Image tag: $TAG"

# =============================================================================
# Build & Deploy: Graph API
# =============================================================================
deploy_api() {
    log "Building Graph API image..."
    docker build -t "${AR_REPO}/graph-api:${TAG}" \
        -t "${AR_REPO}/graph-api:latest" \
        -f "$PROJECT_DIR/Dockerfile" \
        "$PROJECT_DIR"

    log "Pushing Graph API image..."
    docker push "${AR_REPO}/graph-api:${TAG}"
    docker push "${AR_REPO}/graph-api:latest"

    log "Deploying Graph API to Cloud Run..."
    gcloud run deploy graph-api \
        --image="${AR_REPO}/graph-api:${TAG}" \
        --region="$REGION" \
        --project="$PROJECT_ID" \
        --platform=managed \
        --no-allow-unauthenticated \
        --service-account="$CR_SA" \
        --vpc-connector="$VPC_CONNECTOR" \
        --set-env-vars="API_NEO4J_URI=${NEO4J_URI}" \
        --set-env-vars="API_NEO4J_USERNAME=neo4j" \
        --set-env-vars="API_NEO4J_DATABASE=neo4j" \
        --set-env-vars="API_NEO4J_ENCRYPTED=false" \
        --set-env-vars="API_ENVIRONMENT=production" \
        --set-env-vars="GOOGLE_CLOUD_PROJECT=${PROJECT_ID}" \
        --set-secrets="API_NEO4J_PASSWORD=${SECRET_NAME}:latest" \
        --memory=1Gi \
        --cpu=1 \
        --min-instances=0 \
        --max-instances=5 \
        --timeout=60 \
        --port=8000 \
        --quiet

    API_URL=$(gcloud run services describe graph-api \
        --region="$REGION" --project="$PROJECT_ID" \
        --format="value(status.url)")
    log "Graph API deployed: $API_URL"
    echo "$API_URL"
}

# =============================================================================
# Build & Deploy: NL2SQL Service
# =============================================================================
deploy_nl2sql() {
    log "Building NL2SQL image..."
    docker build -t "${AR_REPO}/nl2sql:${TAG}" \
        -t "${AR_REPO}/nl2sql:latest" \
        -f "$PROJECT_DIR/Dockerfile.nl2sql" \
        "$PROJECT_DIR"

    log "Pushing NL2SQL image..."
    docker push "${AR_REPO}/nl2sql:${TAG}"
    docker push "${AR_REPO}/nl2sql:latest"

    # NL2SQL needs Graph API URL
    local api_url
    api_url=$(gcloud run services describe graph-api \
        --region="$REGION" --project="$PROJECT_ID" \
        --format="value(status.url)" 2>/dev/null || echo "")

    log "Deploying NL2SQL to Cloud Run..."
    gcloud run deploy nl2sql \
        --image="${AR_REPO}/nl2sql:${TAG}" \
        --region="$REGION" \
        --project="$PROJECT_ID" \
        --platform=managed \
        --no-allow-unauthenticated \
        --service-account="$CR_SA" \
        --vpc-connector="$VPC_CONNECTOR" \
        --set-env-vars="GRAPH_API_URL=${api_url}" \
        --set-env-vars="NEO4J_URI=${NEO4J_URI}" \
        --set-env-vars="NEO4J_USER=neo4j" \
        --set-env-vars="NEO4J_DATABASE=neo4j" \
        --set-env-vars="GOOGLE_CLOUD_PROJECT=${PROJECT_ID}" \
        --set-secrets="NEO4J_PASSWORD=${SECRET_NAME}:latest" \
        --memory=1Gi \
        --cpu=1 \
        --min-instances=0 \
        --max-instances=3 \
        --timeout=120 \
        --port=8001 \
        --quiet

    log "NL2SQL deployed"
}

# =============================================================================
# Build & Deploy: CA Service
# =============================================================================
deploy_ca() {
    log "Building CA Service image..."
    docker build -t "${AR_REPO}/ca-service:${TAG}" \
        -t "${AR_REPO}/ca-service:latest" \
        -f "$PROJECT_DIR/Dockerfile.ca" \
        "$PROJECT_DIR"

    log "Pushing CA Service image..."
    docker push "${AR_REPO}/ca-service:${TAG}"
    docker push "${AR_REPO}/ca-service:latest"

    local api_url
    api_url=$(gcloud run services describe graph-api \
        --region="$REGION" --project="$PROJECT_ID" \
        --format="value(status.url)" 2>/dev/null || echo "")

    log "Deploying CA Service to Cloud Run..."
    gcloud run deploy ca-service \
        --image="${AR_REPO}/ca-service:${TAG}" \
        --region="$REGION" \
        --project="$PROJECT_ID" \
        --platform=managed \
        --no-allow-unauthenticated \
        --service-account="$CR_SA" \
        --set-env-vars="GRAPH_API_URL=${api_url}" \
        --set-env-vars="GOOGLE_CLOUD_PROJECT=${PROJECT_ID}" \
        --memory=512Mi \
        --cpu=1 \
        --min-instances=0 \
        --max-instances=3 \
        --timeout=60 \
        --port=8002 \
        --quiet

    log "CA Service deployed"
}

# =============================================================================
# Build & Deploy: UI (nginx static)
# =============================================================================
deploy_ui() {
    # Resolve backend URLs for nginx config
    local api_url nl2sql_url ca_url
    api_url=$(gcloud run services describe graph-api \
        --region="$REGION" --project="$PROJECT_ID" \
        --format="value(status.url)" 2>/dev/null || echo "https://graph-api-PLACEHOLDER")
    nl2sql_url=$(gcloud run services describe nl2sql \
        --region="$REGION" --project="$PROJECT_ID" \
        --format="value(status.url)" 2>/dev/null || echo "https://nl2sql-PLACEHOLDER")
    ca_url=$(gcloud run services describe ca-service \
        --region="$REGION" --project="$PROJECT_ID" \
        --format="value(status.url)" 2>/dev/null || echo "https://ca-service-PLACEHOLDER")

    log "Building UI image..."
    docker build -t "${AR_REPO}/ui:${TAG}" \
        -t "${AR_REPO}/ui:latest" \
        -f "$PROJECT_DIR/Dockerfile.ui" \
        --build-arg "API_URL=${api_url}" \
        --build-arg "NL2SQL_URL=${nl2sql_url}" \
        --build-arg "CA_URL=${ca_url}" \
        "$PROJECT_DIR"

    log "Pushing UI image..."
    docker push "${AR_REPO}/ui:${TAG}"
    docker push "${AR_REPO}/ui:latest"

    log "Deploying UI to Cloud Run..."
    gcloud run deploy ui \
        --image="${AR_REPO}/ui:${TAG}" \
        --region="$REGION" \
        --project="$PROJECT_ID" \
        --platform=managed \
        --no-allow-unauthenticated \
        --service-account="$CR_SA" \
        --memory=256Mi \
        --cpu=1 \
        --min-instances=0 \
        --max-instances=3 \
        --timeout=30 \
        --port=80 \
        --quiet

    UI_URL=$(gcloud run services describe ui \
        --region="$REGION" --project="$PROJECT_ID" \
        --format="value(status.url)")
    log "UI deployed: $UI_URL"

    # Update CORS on backend services to allow the UI URL
    log "Updating CORS origins on Graph API..."
    gcloud run services update graph-api \
        --region="$REGION" --project="$PROJECT_ID" \
        --update-env-vars="API_CORS_ORIGINS=${UI_URL}" \
        --quiet

    gcloud run services update nl2sql \
        --region="$REGION" --project="$PROJECT_ID" \
        --update-env-vars="NL2SQL_CORS_ORIGINS=${UI_URL}" \
        --quiet 2>/dev/null || true

    gcloud run services update ca-service \
        --region="$REGION" --project="$PROJECT_ID" \
        --update-env-vars="CA_CORS_ORIGINS=${UI_URL}" \
        --quiet 2>/dev/null || true
}

# =============================================================================
# Execute
# =============================================================================
cd "$PROJECT_DIR"

case "${SINGLE_SERVICE}" in
    api)    deploy_api ;;
    nl2sql) deploy_nl2sql ;;
    ca)     deploy_ca ;;
    ui)     deploy_ui ;;
    ""|all)
        deploy_api
        deploy_nl2sql
        deploy_ca
        deploy_ui
        ;;
    *)
        echo "Unknown service: $SINGLE_SERVICE"
        echo "Valid: api, nl2sql, ca, ui, all"
        exit 1
        ;;
esac

log ""
log "================================================================"
log "  Deployment Complete"
log "================================================================"
log "  All services require IAM authentication."
log "  To access from browser, set up IAP or use:"
log "    gcloud run services proxy graph-api --region=$REGION"
log "    gcloud run services proxy ui --region=$REGION"
log "================================================================"
