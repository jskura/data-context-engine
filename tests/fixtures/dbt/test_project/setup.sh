#!/bin/bash
#
# Setup script for ContextEngine dbt test project
#
# This script guides you through setting up the dbt test project
# for E2E testing of the DbtExtractor.

set -e  # Exit on error

echo "=================================================="
echo "ContextEngine dbt Test Project Setup"
echo "=================================================="
echo ""

# Check if .env.test exists
if [ ! -f "../../../../.env.test" ]; then
    echo "❌ Error: .env.test not found in project root"
    echo ""
    echo "Please create .env.test from .env.test.example:"
    echo "  cp .env.test.example .env.test"
    echo "  # Edit .env.test with your GCP credentials"
    echo ""
    exit 1
fi

echo "✅ Found .env.test"
echo ""

# Load environment variables
source ../../../../.env.test

# Check required variables
if [ -z "$GCP_PROJECT_ID" ]; then
    echo "❌ Error: GCP_PROJECT_ID not set in .env.test"
    exit 1
fi

if [ -z "$TEST_SERVICE_ACCOUNT_KEY" ]; then
    echo "⚠️  Warning: TEST_SERVICE_ACCOUNT_KEY not set"
    echo "   Will attempt to use Application Default Credentials"
    echo ""
fi

echo "📋 Configuration:"
echo "   GCP Project: $GCP_PROJECT_ID"
echo "   Service Account Key: ${TEST_SERVICE_ACCOUNT_KEY:-'Using ADC'}"
echo ""

# Step 1: Install dbt-bigquery
echo "=================================================="
echo "Step 1: Check dbt installation"
echo "=================================================="
echo ""

if ! command -v dbt &> /dev/null; then
    echo "❌ dbt not found"
    echo ""
    echo "Installing dbt-bigquery..."
    pip install dbt-bigquery>=1.5.0
else
    echo "✅ dbt is installed"
    dbt --version
fi
echo ""

# Step 2: Configure profiles
echo "=================================================="
echo "Step 2: Configure dbt profiles"
echo "=================================================="
echo ""

DBT_PROFILES_DIR="$HOME/.dbt"
PROFILES_FILE="$DBT_PROFILES_DIR/profiles.yml"

if [ -f "$PROFILES_FILE" ]; then
    echo "⚠️  Warning: $PROFILES_FILE already exists"
    echo ""
    read -p "Do you want to backup and replace it? (y/n) " -n 1 -r
    echo ""
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        cp "$PROFILES_FILE" "$PROFILES_FILE.backup.$(date +%Y%m%d_%H%M%S)"
        echo "✅ Backed up existing profiles.yml"
    else
        echo "⚠️  Skipping profiles.yml setup"
        echo "   Make sure your profiles.yml contains the 'test_project' profile"
        echo ""
    fi
fi

# Create profiles directory if it doesn't exist
mkdir -p "$DBT_PROFILES_DIR"

# Generate profiles.yml from template
cat > "$PROFILES_FILE.new" << EOF
test_project:
  target: test
  outputs:
    test:
      type: bigquery
      method: service-account
      project: "$GCP_PROJECT_ID"
      dataset: dbt_test_models
      location: US
      keyfile: "$TEST_SERVICE_ACCOUNT_KEY"
      threads: 4
      timeout_seconds: 300
      priority: interactive
      maximum_bytes_billed: 1000000000
EOF

if [ ! -f "$PROFILES_FILE" ]; then
    mv "$PROFILES_FILE.new" "$PROFILES_FILE"
    echo "✅ Created $PROFILES_FILE"
else
    echo "📄 Generated new profile at: $PROFILES_FILE.new"
    echo "   Review and merge manually if needed"
fi
echo ""

# Step 3: Test dbt connection
echo "=================================================="
echo "Step 3: Test dbt connection"
echo "=================================================="
echo ""

if dbt debug --profiles-dir "$DBT_PROFILES_DIR"; then
    echo ""
    echo "✅ dbt connection successful!"
else
    echo ""
    echo "❌ dbt connection failed"
    echo ""
    echo "Troubleshooting:"
    echo "1. Verify GCP_PROJECT_ID is correct"
    echo "2. Verify service account key file exists and is valid"
    echo "3. Verify service account has BigQuery permissions"
    echo "4. Try: gcloud auth application-default login"
    echo ""
    exit 1
fi
echo ""

# Step 4: Create BigQuery test data
echo "=================================================="
echo "Step 4: Create BigQuery test data"
echo "=================================================="
echo ""

echo "The dbt models reference BigQuery tables that must exist."
echo "Running scripts/setup_test_data.py..."
echo ""

cd ../../../../
python scripts/setup_test_data.py \
    --project-id "$GCP_PROJECT_ID" \
    ${TEST_SERVICE_ACCOUNT_KEY:+--credentials "$TEST_SERVICE_ACCOUNT_KEY"}

if [ $? -eq 0 ]; then
    echo ""
    echo "✅ Test data created successfully"
else
    echo ""
    echo "❌ Failed to create test data"
    echo "   Fix the errors above and re-run this script"
    exit 1
fi
echo ""

# Step 5: Run dbt commands
echo "=================================================="
echo "Step 5: Run dbt commands"
echo "=================================================="
echo ""

cd tests/fixtures/dbt/test_project

echo "Running: dbt deps (install packages)..."
dbt deps --profiles-dir "$DBT_PROFILES_DIR" || true
echo ""

echo "Running: dbt compile (generate manifest.json)..."
if dbt compile --profiles-dir "$DBT_PROFILES_DIR"; then
    echo "✅ dbt compile successful"
else
    echo "❌ dbt compile failed"
    exit 1
fi
echo ""

echo "Running: dbt run (create tables/views)..."
if dbt run --profiles-dir "$DBT_PROFILES_DIR"; then
    echo "✅ dbt run successful"
else
    echo "❌ dbt run failed"
    exit 1
fi
echo ""

echo "Running: dbt test (run data tests)..."
if dbt test --profiles-dir "$DBT_PROFILES_DIR"; then
    echo "✅ dbt test successful"
else
    echo "⚠️  Some tests failed (this is okay for test data)"
fi
echo ""

echo "Running: dbt docs generate (create catalog.json)..."
if dbt docs generate --profiles-dir "$DBT_PROFILES_DIR"; then
    echo "✅ dbt docs generate successful"
else
    echo "❌ dbt docs generate failed"
    exit 1
fi
echo ""

# Step 6: Verify artifacts
echo "=================================================="
echo "Step 6: Verify generated artifacts"
echo "=================================================="
echo ""

if [ -f "target/manifest.json" ]; then
    echo "✅ target/manifest.json exists"
    echo "   Size: $(du -h target/manifest.json | cut -f1)"
else
    echo "❌ target/manifest.json not found"
    exit 1
fi

if [ -f "target/catalog.json" ]; then
    echo "✅ target/catalog.json exists"
    echo "   Size: $(du -h target/catalog.json | cut -f1)"
else
    echo "❌ target/catalog.json not found"
    exit 1
fi
echo ""

# Success!
echo "=================================================="
echo "✅ Setup Complete!"
echo "=================================================="
echo ""
echo "The dbt test project is ready for E2E testing."
echo ""
echo "Generated artifacts:"
echo "  - target/manifest.json (dbt project graph)"
echo "  - target/catalog.json (column metadata)"
echo ""
echo "Next steps:"
echo "  1. Run E2E tests: pytest tests/e2e/test_dbt_extraction.py"
echo "  2. View dbt docs: dbt docs serve"
echo ""
echo "To regenerate artifacts after changes:"
echo "  cd tests/fixtures/dbt/test_project"
echo "  dbt compile  # Updates manifest.json"
echo "  dbt run      # Recreates models in BigQuery"
echo "  dbt docs generate  # Updates catalog.json"
echo ""
