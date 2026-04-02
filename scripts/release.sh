#!/usr/bin/env bash
# Create a clean release tarball, excluding internal docs and demo data.
#
# Uses `git archive` which respects export-ignore rules in .gitattributes.
#
# Usage:
#   ./scripts/release.sh                  # auto-version from git tag or short SHA
#   ./scripts/release.sh v1.0.0           # explicit version
#   ./scripts/release.sh --dry-run        # list what would be included
#
# Output: dist/data-context-engine-<version>.tar.gz
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
cd "$PROJECT_DIR"

# --- Version ---
if [[ "${1:-}" == "--dry-run" ]]; then
    echo "Files that would be included in the release:"
    echo "============================================="
    git archive HEAD | tar -t | head -200
    echo ""
    echo "(showing first 200 entries — use 'git archive HEAD | tar -t | wc -l' for total)"
    exit 0
fi

VERSION="${1:-$(git describe --tags --always 2>/dev/null || git rev-parse --short HEAD)}"
DIST_DIR="$PROJECT_DIR/dist"
FILENAME="data-context-engine-${VERSION}.tar.gz"

mkdir -p "$DIST_DIR"

echo "[release] Building release archive: $FILENAME"
echo "[release] Version: $VERSION"
echo "[release] Excluded by .gitattributes export-ignore:"
grep -E 'export-ignore' .gitattributes | grep -v '^#' | awk '{print "  - " $1}' || true
echo ""

git archive \
    --format=tar.gz \
    --prefix="data-context-engine-${VERSION}/" \
    --output="$DIST_DIR/$FILENAME" \
    HEAD

# --- Summary ---
SIZE=$(du -h "$DIST_DIR/$FILENAME" | cut -f1)
TOTAL_FILES=$(tar -tzf "$DIST_DIR/$FILENAME" | wc -l)

echo ""
echo "[release] Done!"
echo "  Archive: $DIST_DIR/$FILENAME"
echo "  Size:    $SIZE"
echo "  Files:   $TOTAL_FILES"
echo ""
echo "  Verify contents: tar -tzf $DIST_DIR/$FILENAME | head -50"
echo "  Extract:         tar -xzf $DIST_DIR/$FILENAME"
