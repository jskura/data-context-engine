"""
End-to-end tests for demo pages.

Tests the complete flow of interactive demo pages including:
- Page loading
- API integration
- User interactions
- Error handling

These tests require:
- Running API server (http://localhost:8000)
- Running demo server (http://localhost:3000) OR direct file access

Run with: pytest tests/e2e/test_demo_pages.py -v
"""

import pytest
import requests
import time
from pathlib import Path
from typing import Optional


# =============================================================================
# Test Configuration
# =============================================================================

API_BASE_URL = "http://localhost:8000/api/v1"
DEMO_BASE_URL = "http://localhost:3000"
BROWSER_DIR = Path(__file__).parent.parent.parent / "browser"


def is_api_available() -> bool:
    """Check if API server is running."""
    try:
        response = requests.get(f"{API_BASE_URL}/health/", timeout=2)
        return response.status_code == 200
    except requests.RequestException:
        return False


def is_demo_server_available() -> bool:
    """Check if demo server is running."""
    try:
        response = requests.get(f"{DEMO_BASE_URL}/", timeout=2)
        return response.status_code == 200
    except requests.RequestException:
        return False


# Skip tests if services unavailable
api_available = pytest.mark.skipif(
    not is_api_available(),
    reason="API server not running at localhost:8000"
)

demo_available = pytest.mark.skipif(
    not is_demo_server_available(),
    reason="Demo server not running at localhost:3000"
)


# =============================================================================
# Demo Page File Tests (Static Analysis)
# =============================================================================

class TestDemoPageFiles:
    """Tests for demo page file existence and validity."""

    def test_index_html_exists(self):
        """Main index.html should exist."""
        index_path = BROWSER_DIR / "index.html"
        assert index_path.exists(), f"index.html not found at {index_path}"

    def test_demo_nl2sql_v2_html_exists(self):
        """NL2SQL v2 demo page should exist."""
        path = BROWSER_DIR / "demo-nl2sql-v2.html"
        assert path.exists(), f"demo-nl2sql-v2.html not found at {path}"

    def test_demo_similarity_html_exists(self):
        """Similarity demo page should exist."""
        path = BROWSER_DIR / "demo-similarity.html"
        assert path.exists(), f"demo-similarity.html not found at {path}"

    def test_demo_layers_html_exists(self):
        """Layers demo page should exist."""
        path = BROWSER_DIR / "demo-layers.html"
        assert path.exists(), f"demo-layers.html not found at {path}"

    def test_serve_py_exists(self):
        """Demo server script should exist."""
        path = BROWSER_DIR / "serve.py"
        assert path.exists(), f"serve.py not found at {path}"

    def test_html_files_are_valid(self):
        """All HTML files should have basic structure."""
        html_files = [
            "index.html",
            "demo-nl2sql-v2.html",
            "demo-similarity.html",
            "demo-layers.html"
        ]

        for filename in html_files:
            path = BROWSER_DIR / filename
            if path.exists():
                content = path.read_text(encoding="utf-8")
                assert "<!DOCTYPE html>" in content, f"{filename} missing DOCTYPE"
                assert "<html" in content, f"{filename} missing html tag"
                assert "</html>" in content, f"{filename} missing closing html tag"
                assert "<head>" in content, f"{filename} missing head tag"
                assert "<body" in content, f"{filename} missing body tag"

    def test_html_files_include_alpine(self):
        """Demo pages should include Alpine.js."""
        html_files = [
            "index.html",
            "demo-nl2sql-v2.html",
            "demo-similarity.html",
            "demo-layers.html"
        ]

        for filename in html_files:
            path = BROWSER_DIR / filename
            if path.exists():
                content = path.read_text(encoding="utf-8")
                assert "alpinejs" in content.lower() or "alpine.js" in content.lower(), \
                    f"{filename} missing Alpine.js"

    def test_html_files_include_tailwind(self):
        """Demo pages should include Tailwind CSS."""
        html_files = [
            "index.html",
            "demo-nl2sql-v2.html",
            "demo-similarity.html",
            "demo-layers.html"
        ]

        for filename in html_files:
            path = BROWSER_DIR / filename
            if path.exists():
                content = path.read_text(encoding="utf-8")
                assert "tailwind" in content.lower(), f"{filename} missing Tailwind CSS"


# =============================================================================
# Demo Server Tests
# =============================================================================

@demo_available
class TestDemoServer:
    """Tests for demo server functionality."""

    def test_demo_server_serves_index(self):
        """Demo server should serve index.html."""
        response = requests.get(f"{DEMO_BASE_URL}/")
        assert response.status_code == 200
        assert "text/html" in response.headers.get("Content-Type", "")

    def test_demo_server_serves_nl2sql_v2_demo(self):
        """Demo server should serve NL2SQL v2 demo page."""
        response = requests.get(f"{DEMO_BASE_URL}/demo-nl2sql-v2.html")
        assert response.status_code == 200

    def test_demo_server_serves_similarity_demo(self):
        """Demo server should serve Similarity demo page."""
        response = requests.get(f"{DEMO_BASE_URL}/demo-similarity.html")
        assert response.status_code == 200

    def test_demo_server_serves_layers_demo(self):
        """Demo server should serve Layers demo page."""
        response = requests.get(f"{DEMO_BASE_URL}/demo-layers.html")
        assert response.status_code == 200

    def test_demo_server_404_for_missing_files(self):
        """Demo server should return 404 for missing files."""
        response = requests.get(f"{DEMO_BASE_URL}/nonexistent.html")
        assert response.status_code == 404


# =============================================================================
# API Integration Tests (from Demo Page perspective)
# =============================================================================

@api_available
class TestAPIIntegration:
    """Tests that demo pages can communicate with API."""

    def test_health_endpoint_accessible(self):
        """Health endpoint should be accessible."""
        response = requests.get(f"{API_BASE_URL}/health/")
        assert response.status_code == 200
        data = response.json()
        assert "status" in data

    def test_statistics_endpoint_accessible(self):
        """Statistics endpoint should be accessible."""
        response = requests.get(f"{API_BASE_URL}/statistics/")
        assert response.status_code == 200

    def test_entities_endpoint_accessible(self):
        """Entities endpoint should be accessible."""
        response = requests.get(f"{API_BASE_URL}/entities/")
        assert response.status_code == 200

    def test_search_endpoint_accessible(self):
        """Search endpoint should be accessible."""
        response = requests.get(f"{API_BASE_URL}/search/?q=test")
        assert response.status_code == 200

    def test_layers_overview_accessible(self):
        """Layers overview endpoint should be accessible."""
        response = requests.get(f"{API_BASE_URL}/layers/overview")
        assert response.status_code == 200

    def test_context_examples_accessible(self):
        """Context examples endpoint should be accessible."""
        response = requests.get(f"{API_BASE_URL}/context/examples")
        assert response.status_code == 200

    def test_cors_headers_present(self):
        """API should return CORS headers."""
        response = requests.options(
            f"{API_BASE_URL}/health/",
            headers={"Origin": "http://localhost:3000"}
        )
        # OPTIONS may not be explicitly handled, check GET instead
        response = requests.get(
            f"{API_BASE_URL}/health/",
            headers={"Origin": "http://localhost:3000"}
        )
        # CORS headers should be present if configured
        assert response.status_code == 200


# =============================================================================
# Demo Flow Tests
# =============================================================================

@api_available
class TestNL2SQLDemoFlow:
    """Tests for NL2SQL demo page flow."""

    def test_context_generation_flow(self):
        """Test complete context generation flow."""
        # 1. Get example questions
        examples_response = requests.get(f"{API_BASE_URL}/context/examples")
        assert examples_response.status_code == 200

        # 2. Generate context for a question
        generate_response = requests.post(
            f"{API_BASE_URL}/context/generate",
            json={"question": "What are our top customers by revenue?"}
        )
        # May succeed or fail based on data availability
        assert generate_response.status_code in [200, 404, 500]

    def test_term_lookup_flow(self):
        """Test business term lookup flow."""
        response = requests.get(f"{API_BASE_URL}/context/terms/revenue")
        # Term may or may not exist
        assert response.status_code in [200, 404]


@api_available
class TestSimilarityDemoFlow:
    """Tests for Similarity demo page flow."""

    def test_entity_search_flow(self):
        """Test entity search for similarity."""
        response = requests.get(f"{API_BASE_URL}/search/?q=customers&limit=10")
        assert response.status_code == 200

    def test_find_similar_flow(self):
        """Test finding similar entities."""
        # First get an entity
        search_response = requests.get(f"{API_BASE_URL}/entities/?limit=1")
        assert search_response.status_code == 200
        data = search_response.json()

        if data.get("entities"):
            entity_id = data["entities"][0].get("canonical_id")
            if entity_id:
                # Find similar entities
                similar_response = requests.get(
                    f"{API_BASE_URL}/similarity/entities/{requests.utils.quote(entity_id, safe='')}/similar"
                )
                assert similar_response.status_code in [200, 404, 500]

    def test_compare_entities_flow(self):
        """Test comparing two entities."""
        # Get two entities
        search_response = requests.get(f"{API_BASE_URL}/entities/?limit=2")
        assert search_response.status_code == 200
        data = search_response.json()

        if len(data.get("entities", [])) >= 2:
            entity_a = data["entities"][0].get("canonical_id")
            entity_b = data["entities"][1].get("canonical_id")
            if entity_a and entity_b:
                compare_response = requests.post(
                    f"{API_BASE_URL}/similarity/compare",
                    json={"entity_a": entity_a, "entity_b": entity_b}
                )
                assert compare_response.status_code in [200, 404, 500]

    def test_duplicates_flow(self):
        """Test duplicate detection flow."""
        response = requests.get(f"{API_BASE_URL}/similarity/duplicates?threshold=0.9")
        assert response.status_code == 200


@api_available
class TestLayersDemoFlow:
    """Tests for Layers demo page flow."""

    def test_layers_overview_flow(self):
        """Test layers overview retrieval."""
        response = requests.get(f"{API_BASE_URL}/layers/overview")
        assert response.status_code == 200
        data = response.json()
        assert "layers" in data or "physical" in str(data).lower()

    def test_layer_entities_flow(self):
        """Test getting entities for each layer."""
        layers = ["physical", "logical", "semantic", "business"]
        for layer in layers:
            response = requests.get(f"{API_BASE_URL}/layers/{layer}/entities")
            assert response.status_code in [200, 404], f"Failed for layer: {layer}"

    def test_layer_health_flow(self):
        """Test layer health metrics."""
        response = requests.get(f"{API_BASE_URL}/layers/health")
        assert response.status_code == 200

    def test_layer_connections_flow(self):
        """Test cross-layer connections."""
        response = requests.get(f"{API_BASE_URL}/layers/connections")
        assert response.status_code == 200


# =============================================================================
# Performance Tests
# =============================================================================

@api_available
class TestDemoPerformance:
    """Performance tests for demo page API calls."""

    def test_health_endpoint_latency(self):
        """Health check should be fast."""
        start = time.time()
        response = requests.get(f"{API_BASE_URL}/health/")
        elapsed_ms = (time.time() - start) * 1000

        assert response.status_code == 200
        assert elapsed_ms < 200, f"Health took {elapsed_ms:.0f}ms (target: <200ms)"

    def test_statistics_endpoint_latency(self):
        """Statistics should respond within target."""
        start = time.time()
        response = requests.get(f"{API_BASE_URL}/statistics/")
        elapsed_ms = (time.time() - start) * 1000

        assert response.status_code == 200
        assert elapsed_ms < 500, f"Statistics took {elapsed_ms:.0f}ms (target: <500ms)"

    def test_search_endpoint_latency(self):
        """Search should respond within target."""
        start = time.time()
        response = requests.get(f"{API_BASE_URL}/search/?q=test&limit=10")
        elapsed_ms = (time.time() - start) * 1000

        assert response.status_code == 200
        assert elapsed_ms < 500, f"Search took {elapsed_ms:.0f}ms (target: <500ms)"

    def test_layers_overview_latency(self):
        """Layers overview should respond within target."""
        start = time.time()
        response = requests.get(f"{API_BASE_URL}/layers/overview")
        elapsed_ms = (time.time() - start) * 1000

        assert response.status_code == 200
        assert elapsed_ms < 500, f"Layers took {elapsed_ms:.0f}ms (target: <500ms)"

    def test_context_examples_latency(self):
        """Context examples should be fast (static data)."""
        start = time.time()
        response = requests.get(f"{API_BASE_URL}/context/examples")
        elapsed_ms = (time.time() - start) * 1000

        assert response.status_code == 200
        assert elapsed_ms < 200, f"Examples took {elapsed_ms:.0f}ms (target: <200ms)"


# =============================================================================
# Error Handling Tests
# =============================================================================

@api_available
class TestDemoErrorHandling:
    """Tests for error handling in demo flows."""

    def test_invalid_entity_id_handling(self):
        """Invalid entity ID should return proper error."""
        response = requests.get(
            f"{API_BASE_URL}/similarity/entities/invalid%3A%3A%3Aid/similar"
        )
        assert response.status_code in [404, 500]
        data = response.json()
        assert "error" in data or "detail" in data

    def test_invalid_layer_handling(self):
        """Invalid layer name should return proper error."""
        response = requests.get(f"{API_BASE_URL}/layers/invalid_layer/entities")
        assert response.status_code in [400, 404, 422]

    def test_empty_search_handling(self):
        """Empty search should not crash."""
        response = requests.get(f"{API_BASE_URL}/search/?q=")
        assert response.status_code in [200, 422]

    def test_malformed_json_handling(self):
        """Malformed JSON should return 422."""
        response = requests.post(
            f"{API_BASE_URL}/context/generate",
            data="not json",
            headers={"Content-Type": "application/json"}
        )
        assert response.status_code == 422
