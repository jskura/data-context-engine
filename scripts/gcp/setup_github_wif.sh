#!/usr/bin/env bash
# setup_github_wif.sh — Configure Workload Identity Federation for GitHub Actions
#
# This creates a WIF pool + provider so GitHub Actions can authenticate
# to GCP without service account keys.
#
# Usage:
#   ./scripts/gcp/setup_github_wif.sh <github-org>/<github-repo>
#
# Example:
#   ./scripts/gcp/setup_github_wif.sh myorg/data-context-engine
#
# After running, set these GitHub repository secrets:
#   GCP_PROJECT_ID:      your project ID
#   GCP_WIF_PROVIDER:    (printed at the end)
#   GCP_SERVICE_ACCOUNT: (printed at the end)

set -euo pipefail

GITHUB_REPO="${1:?Usage: $0 <github-org>/<github-repo>}"
PROJECT_ID="${GCP_PROJECT_ID:-$(gcloud config get-value project 2>/dev/null)}"
CR_SA="${CR_SERVICE_ACCOUNT:-cloud-run-graph-api}@${PROJECT_ID}.iam.gserviceaccount.com"
POOL_NAME="github-actions"
PROVIDER_NAME="github"

log() { echo "[wif] $*"; }

[[ -n "$PROJECT_ID" ]] || { echo "ERROR: No GCP project set"; exit 1; }

PROJECT_NUMBER=$(gcloud projects describe "$PROJECT_ID" --format="value(projectNumber)")

# Enable IAM Credentials API
gcloud services enable iamcredentials.googleapis.com --project="$PROJECT_ID"

# Create Workload Identity Pool
if gcloud iam workload-identity-pools describe "$POOL_NAME" \
    --location=global --project="$PROJECT_ID" &>/dev/null; then
    log "Pool '$POOL_NAME' already exists"
else
    log "Creating Workload Identity Pool: $POOL_NAME"
    gcloud iam workload-identity-pools create "$POOL_NAME" \
        --location=global \
        --project="$PROJECT_ID" \
        --display-name="GitHub Actions" \
        --description="WIF pool for GitHub Actions CI/CD"
fi

# Create Provider
if gcloud iam workload-identity-pools providers describe "$PROVIDER_NAME" \
    --workload-identity-pool="$POOL_NAME" \
    --location=global --project="$PROJECT_ID" &>/dev/null; then
    log "Provider '$PROVIDER_NAME' already exists"
else
    log "Creating OIDC Provider: $PROVIDER_NAME"
    gcloud iam workload-identity-pools providers create-oidc "$PROVIDER_NAME" \
        --workload-identity-pool="$POOL_NAME" \
        --location=global \
        --project="$PROJECT_ID" \
        --issuer-uri="https://token.actions.githubusercontent.com" \
        --attribute-mapping="google.subject=assertion.sub,attribute.repository=assertion.repository" \
        --attribute-condition="assertion.repository=='${GITHUB_REPO}'"
fi

# Allow GitHub Actions to impersonate the Cloud Run service account
MEMBER="principalSet://iam.googleapis.com/projects/${PROJECT_NUMBER}/locations/global/workloadIdentityPools/${POOL_NAME}/attribute.repository/${GITHUB_REPO}"

log "Granting workloadIdentityUser to $CR_SA..."
gcloud iam service-accounts add-iam-policy-binding "$CR_SA" \
    --project="$PROJECT_ID" \
    --role="roles/iam.workloadIdentityUser" \
    --member="$MEMBER" \
    --quiet

# Also grant Cloud Run and AR permissions to the SA
for role in roles/run.admin roles/artifactregistry.writer roles/iam.serviceAccountUser; do
    gcloud projects add-iam-policy-binding "$PROJECT_ID" \
        --member="serviceAccount:$CR_SA" \
        --role="$role" \
        --condition=None \
        --quiet 2>/dev/null || true
done

WIF_PROVIDER="projects/${PROJECT_NUMBER}/locations/global/workloadIdentityPools/${POOL_NAME}/providers/${PROVIDER_NAME}"

log ""
log "================================================================"
log "  Workload Identity Federation configured"
log "================================================================"
log ""
log "  Set these GitHub repository secrets:"
log ""
log "  GCP_PROJECT_ID:      $PROJECT_ID"
log "  GCP_WIF_PROVIDER:    $WIF_PROVIDER"
log "  GCP_SERVICE_ACCOUNT: $CR_SA"
log ""
log "  Settings → Secrets and variables → Actions → New repository secret"
log "================================================================"
