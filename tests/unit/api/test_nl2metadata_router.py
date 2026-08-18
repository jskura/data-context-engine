"""Unit tests for the POST /nl2metadata/ask endpoint."""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi.testclient import TestClient

from knowledge_extraction.api.routers import nl2metadata as nl2metadata_router_module
from knowledge_extraction.nl2metadata.runner import NL2MetadataAgentResult


@pytest.fixture
def client():
    mock_neo4j = MagicMock()
    mock_async_storage = MagicMock()
    with patch("knowledge_extraction.api.dependencies._neo4j_adapter", mock_neo4j), \
         patch("knowledge_extraction.api.dependencies._storage_adapter", mock_async_storage):
        from knowledge_extraction.api.main import app
        yield TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def mock_runner():
    runner = MagicMock()
    runner.ask = AsyncMock()
    with patch.object(nl2metadata_router_module, "_runner", runner):
        yield runner


def test_ask_returns_structured_answer(client, mock_runner):
    mock_runner.ask.return_value = NL2MetadataAgentResult(
        question="What tables contain customer data?",
        entity_names=["dim_customers"],
        entity_ids=["bigquery:proj.ds.dim_customers"],
        answer_text="dim_customers holds customer records.",
        intent_detected="schema_discovery",
        confidence=0.9,
        tool_calls=["search_tables"],
        status="SUCCESS",
        processing_time_ms=1200.0,
        model_used="gemini-2.5-flash",
        conversation_id="conv-1",
    )

    response = client.post(
        "/api/v1/nl2metadata/ask",
        json={"question": "What tables contain customer data?"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "SUCCESS"
    assert body["entity_names"] == ["dim_customers"]
    assert body["tool_calls"] == ["search_tables"]
    assert body["conversation_id"] == "conv-1"


def test_ask_forwards_conversation_id(client, mock_runner):
    mock_runner.ask.return_value = NL2MetadataAgentResult(
        question="What columns does it have?",
        status="SUCCESS",
        answer_text="...",
        conversation_id="conv-1",
    )

    client.post(
        "/api/v1/nl2metadata/ask",
        json={"question": "What columns does it have?", "conversation_id": "conv-1"},
    )
    assert mock_runner.ask.call_args.kwargs["conversation_id"] == "conv-1"


def test_ask_rejects_empty_question(client, mock_runner):
    response = client.post("/api/v1/nl2metadata/ask", json={"question": ""})
    assert response.status_code == 422
    mock_runner.ask.assert_not_called()


def test_ask_propagates_agent_error_status(client, mock_runner):
    mock_runner.ask.return_value = NL2MetadataAgentResult(
        question="q",
        status="ERROR",
        error="Agent timed out after 60s",
    )

    response = client.post("/api/v1/nl2metadata/ask", json={"question": "q"})
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ERROR"
    assert "timed out" in body["error"]
