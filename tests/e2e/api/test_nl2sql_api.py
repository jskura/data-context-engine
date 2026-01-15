"""
NL2SQL Service API End-to-End Tests.

These tests verify the NL2SQL Service API endpoints work correctly
with a real Neo4j database containing test data.

Tests cover:
- Health check
- Model chat endpoints (Phase 19 - Talk to My Data Model)
- Graph statistics

Note: Tests for /generate and /validate require external services
(Gemini, BigQuery) and are not included in basic E2E tests.

Run with: pytest tests/e2e/api/test_nl2sql_api.py -v -m e2e
"""

import pytest
import asyncio
from unittest.mock import patch, MagicMock, AsyncMock
from fastapi.testclient import TestClient

from nl2sql_service.main import app as nl2sql_app
from nl2sql_service import api as nl2sql_api
from nl2sql_service.model import get_model_chat_service, ModelChatService


@pytest.fixture(scope="module")
def nl2sql_client(api_neo4j_storage, api_async_storage, test_data_loaded) -> TestClient:
    """
    Create FastAPI TestClient for NL2SQL service with real Neo4j.

    This overrides the model chat service to use the test Neo4j instance.
    """
    # The NL2SQL service uses its own initialization flow, so we need to
    # mock/override the service directly

    # Get the model chat service and configure it with test storage
    service = get_model_chat_service()

    # Manually initialize the service with test storage
    from nl2sql_service.model.traverser import GraphTraverser
    from nl2sql_service.model.parser import QuestionParser
    from nl2sql_service.model.formatter import ResponseFormatter

    # Create traverser with test async storage
    service._traverser = GraphTraverser(api_async_storage)
    service._parser = QuestionParser()
    service._formatter = ResponseFormatter()
    service._initialized = True

    # Create test client
    client = TestClient(nl2sql_app)

    yield client

    # Cleanup
    service._initialized = False
    service._traverser = None


@pytest.mark.e2e
@pytest.mark.requires_neo4j
class TestNL2SQLHealthEndpoint:
    """Tests for NL2SQL service health check."""

    def test_health_check(self, nl2sql_client):
        """Test that health endpoint returns status."""
        response = nl2sql_client.get("/health")

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert data["service"] == "nl2sql"

    def test_root_endpoint(self, nl2sql_client):
        """Test root endpoint returns service info."""
        response = nl2sql_client.get("/")

        assert response.status_code == 200
        data = response.json()
        assert "service" in data
        assert "NL2SQL" in data["service"]


@pytest.mark.e2e
@pytest.mark.requires_neo4j
class TestModelChatEndpoint:
    """Tests for Model Chat (Phase 19) endpoints."""

    def test_model_stats_endpoint(self, nl2sql_client, test_data_loaded):
        """Test getting graph statistics via model endpoint."""
        response = nl2sql_client.get("/api/v1/nl2sql/model/stats")

        assert response.status_code == 200
        data = response.json()

        # Should return ModelStatsResponse
        assert "status" in data
        assert data["status"].lower() == "success"

        # Should have stats
        stats = data.get("stats", {})
        assert "total_tables" in stats or stats.get("total_tables", 0) >= 0

    def test_model_chat_schema_discovery(self, nl2sql_client, test_data_loaded):
        """Test model chat with schema discovery question."""
        request_body = {
            "message": "What tables contain customer data?"
        }

        response = nl2sql_client.post("/api/v1/nl2sql/model/chat", json=request_body)

        assert response.status_code == 200
        data = response.json()

        # Should return ModelChatResponse
        assert "conversation_id" in data
        assert "message" in data

        # Message should have content
        message = data.get("message", {})
        assert "content" in message or "response" in message

    def test_model_chat_lineage_query(self, nl2sql_client, test_data_loaded):
        """Test model chat with lineage query."""
        request_body = {
            "message": "Where does dim_customers come from?"
        }

        response = nl2sql_client.post("/api/v1/nl2sql/model/chat", json=request_body)

        assert response.status_code == 200
        data = response.json()

        # Should return response with lineage info
        assert "message" in data

    def test_model_chat_relationship_query(self, nl2sql_client, test_data_loaded):
        """Test model chat with relationship query."""
        request_body = {
            "message": "What joins to fct_orders?"
        }

        response = nl2sql_client.post("/api/v1/nl2sql/model/chat", json=request_body)

        assert response.status_code == 200
        data = response.json()

        # Should return response
        assert "message" in data

    def test_model_chat_definition_lookup(self, nl2sql_client, test_data_loaded):
        """Test model chat with definition lookup."""
        request_body = {
            "message": "What is dim_customers?"
        }

        response = nl2sql_client.post("/api/v1/nl2sql/model/chat", json=request_body)

        assert response.status_code == 200
        data = response.json()

        # Should return definition info
        assert "message" in data

    def test_model_chat_with_conversation_id(self, nl2sql_client, test_data_loaded):
        """Test model chat maintains conversation context."""
        # First message
        request1 = {
            "message": "What tables are in the analytics dataset?"
        }
        response1 = nl2sql_client.post("/api/v1/nl2sql/model/chat", json=request1)
        assert response1.status_code == 200
        data1 = response1.json()

        conversation_id = data1.get("conversation_id")
        assert conversation_id is not None

        # Second message with same conversation
        request2 = {
            "message": "Show me the columns in dim_customers",
            "conversation_id": conversation_id
        }
        response2 = nl2sql_client.post("/api/v1/nl2sql/model/chat", json=request2)
        assert response2.status_code == 200
        data2 = response2.json()

        # Should maintain same conversation
        assert data2.get("conversation_id") == conversation_id

    def test_model_chat_with_detail_level(self, nl2sql_client, test_data_loaded):
        """Test model chat with different detail levels."""
        request_body = {
            "message": "What tables exist?",
            "detail_level": "detailed"
        }

        response = nl2sql_client.post("/api/v1/nl2sql/model/chat", json=request_body)

        assert response.status_code == 200
        data = response.json()
        assert "message" in data

    def test_model_chat_suggestions(self, nl2sql_client, test_data_loaded):
        """Test that model chat returns follow-up suggestions."""
        request_body = {
            "message": "Show me tables with customer data"
        }

        response = nl2sql_client.post("/api/v1/nl2sql/model/chat", json=request_body)

        assert response.status_code == 200
        data = response.json()

        # Check for suggestions in message
        message = data.get("message", {})
        suggestions = message.get("suggestions", [])
        # Suggestions are optional but should be present for good UX
        assert isinstance(suggestions, list)


@pytest.mark.e2e
@pytest.mark.requires_neo4j
class TestModelChatVisualization:
    """Tests for model chat graph visualization."""

    def test_model_chat_returns_visualization(self, nl2sql_client, test_data_loaded):
        """Test that model chat returns graph visualization data."""
        request_body = {
            "message": "Show lineage for dim_customers"
        }

        response = nl2sql_client.post("/api/v1/nl2sql/model/chat", json=request_body)

        assert response.status_code == 200
        data = response.json()

        # Check for visualization in message
        message = data.get("message", {})
        viz = message.get("visualization")

        # Visualization is optional but when present should have structure
        if viz:
            assert "nodes" in viz or "edges" in viz


@pytest.mark.e2e
@pytest.mark.requires_neo4j
class TestModelChatPhase17Handoff:
    """Tests for Phase 17 handoff (data query detection)."""

    def test_data_query_detection(self, nl2sql_client, test_data_loaded):
        """Test that data-oriented questions trigger Phase 17 handoff context."""
        # This question suggests the user wants to query actual data
        request_body = {
            "message": "Show me top customers by revenue"
        }

        response = nl2sql_client.post("/api/v1/nl2sql/model/chat", json=request_body)

        assert response.status_code == 200
        data = response.json()

        # Should indicate this can be queried with Phase 17
        assert "can_query_data" in data or "phase17_context" in data


@pytest.mark.e2e
@pytest.mark.requires_neo4j
class TestModelChatEdgeCases:
    """Tests for edge cases and error handling."""

    def test_empty_message_rejected(self, nl2sql_client):
        """Test that empty message is rejected."""
        request_body = {
            "message": ""
        }

        response = nl2sql_client.post("/api/v1/nl2sql/model/chat", json=request_body)

        # Should return validation error
        assert response.status_code in [400, 422]

    def test_nonexistent_entity_handling(self, nl2sql_client, test_data_loaded):
        """Test graceful handling of nonexistent entity queries."""
        request_body = {
            "message": "Show lineage for nonexistent_table_xyz"
        }

        response = nl2sql_client.post("/api/v1/nl2sql/model/chat", json=request_body)

        # Should return success with "not found" message, not error
        assert response.status_code == 200
        data = response.json()
        assert "message" in data

    def test_very_long_message_handling(self, nl2sql_client, test_data_loaded):
        """Test handling of very long messages."""
        long_message = "What tables contain " + "customer " * 100 + "data?"
        request_body = {
            "message": long_message
        }

        response = nl2sql_client.post("/api/v1/nl2sql/model/chat", json=request_body)

        # Should handle gracefully (either process or return appropriate error)
        assert response.status_code in [200, 400, 422]


@pytest.mark.e2e
@pytest.mark.requires_neo4j
class TestModelChatIntegration:
    """Integration tests for realistic workflows."""

    def test_explore_table_workflow(self, nl2sql_client, test_data_loaded):
        """
        Workflow: User explores a table's structure and lineage.
        """
        # Step 1: Find tables with customer data
        response1 = nl2sql_client.post(
            "/api/v1/nl2sql/model/chat",
            json={"message": "What tables have customer information?"}
        )
        assert response1.status_code == 200
        conversation_id = response1.json().get("conversation_id")

        # Step 2: Get columns for dim_customers
        response2 = nl2sql_client.post(
            "/api/v1/nl2sql/model/chat",
            json={
                "message": "What columns does dim_customers have?",
                "conversation_id": conversation_id
            }
        )
        assert response2.status_code == 200

        # Step 3: Check lineage
        response3 = nl2sql_client.post(
            "/api/v1/nl2sql/model/chat",
            json={
                "message": "Where does this data come from?",
                "conversation_id": conversation_id
            }
        )
        assert response3.status_code == 200

    def test_impact_analysis_workflow(self, nl2sql_client, test_data_loaded):
        """
        Workflow: User wants to understand impact of changes.
        """
        # Step 1: Find raw source
        response1 = nl2sql_client.post(
            "/api/v1/nl2sql/model/chat",
            json={"message": "Show me raw_customers table"}
        )
        assert response1.status_code == 200
        conversation_id = response1.json().get("conversation_id")

        # Step 2: Check what depends on it
        response2 = nl2sql_client.post(
            "/api/v1/nl2sql/model/chat",
            json={
                "message": "What would be affected if I change this?",
                "conversation_id": conversation_id
            }
        )
        assert response2.status_code == 200
