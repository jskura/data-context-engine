"""Tests for Context Search models."""

import json

from knowledge_extraction.context_search.models import (
    ContextSearchRequest,
    ContextSearchResponse,
    ContextSearchResult,
    SSEEvent,
    SSEEventType,
    ToolCallRecord,
)


def test_context_search_result_to_dict():
    result = ContextSearchResult(
        question="test question",
        confidence=0.9,
        reasoning="test reasoning",
        model_used="gemini-2.5-flash",
        processing_time_ms=1000.0,
    )
    d = result.to_dict()
    assert d["question"] == "test question"
    assert d["confidence"] == 0.9
    assert d["reasoning"] == "test reasoning"
    assert d["tables"] == []
    assert d["joins"] == []
    assert d["error"] is None


def test_context_search_result_from_json():
    data = {
        "tables": [
            {
                "entity_id": "table:orders",
                "name": "orders",
                "description": "Order table",
                "dataset": "analytics",
                "columns": [
                    {"name": "id", "data_type": "INT64", "is_key": True}
                ],
                "relevance_reasoning": "primary order table",
                "confidence": 0.95,
            }
        ],
        "joins": [
            {
                "from_table": "orders",
                "to_table": "customers",
                "join_condition": "orders.customer_id = customers.id",
                "confidence": 0.8,
            }
        ],
        "concepts": [
            {
                "concept": "revenue",
                "resolved_entity_id": "table:orders",
                "definition": "total sales",
                "confidence": 0.9,
            }
        ],
        "example_queries": [],
        "sql_guidance": {"revenue": "SUM(amount)"},
        "confidence": 0.85,
        "reasoning": "Found via keyword search",
    }

    result = ContextSearchResult.from_json(
        json.dumps(data),
        question="test",
        model_used="flash",
        processing_time_ms=500.0,
    )

    assert len(result.tables) == 1
    assert result.tables[0].name == "orders"
    assert result.tables[0].columns[0].is_key is True
    assert len(result.joins) == 1
    assert result.joins[0].join_condition == "orders.customer_id = customers.id"
    assert len(result.concepts) == 1
    assert result.concepts[0].concept == "revenue"
    assert result.sql_guidance == {"revenue": "SUM(amount)"}
    assert result.confidence == 0.85
    assert result.question == "test"
    assert result.model_used == "flash"


def test_context_search_request_validation():
    req = ContextSearchRequest(question="test query")
    assert req.max_tables == 10
    assert req.stream is False
    assert req.model is None


def test_context_search_response():
    resp = ContextSearchResponse(success=True, processing_time_ms=100.0)
    assert resp.success is True
    assert resp.result is None
    assert resp.error is None


def test_sse_event():
    event = SSEEvent(
        event_type=SSEEventType.TOOL_CALL,
        data={"tool": "search_tables", "args": {"query": "customers"}},
        timestamp=1234567890.0,
    )
    assert event.event_type == SSEEventType.TOOL_CALL
    assert event.data["tool"] == "search_tables"


def test_tool_call_record():
    record = ToolCallRecord(
        tool_name="search_tables",
        arguments={"query": "customers"},
        duration_ms=50.0,
    )
    assert record.tool_name == "search_tables"
    assert record.duration_ms == 50.0
