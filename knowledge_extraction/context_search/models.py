"""Data models for Context Search requests, responses, and internal types."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


# =============================================================================
# SSE Event Types
# =============================================================================


class SSEEventType(str, Enum):
    TOOL_CALL = "tool_call"
    TOOL_RESULT = "tool_result"
    REASONING = "reasoning"
    RESULT = "result"
    ERROR = "error"


@dataclass
class SSEEvent:
    event_type: SSEEventType
    data: Dict[str, Any]
    timestamp: float


# =============================================================================
# Tool Call Tracking
# =============================================================================


@dataclass
class ToolCallRecord:
    tool_name: str
    arguments: Dict[str, Any] = field(default_factory=dict)
    duration_ms: float = 0.0


# =============================================================================
# Result Dataclasses (internal, populated by runner)
# =============================================================================


@dataclass
class SearchColumn:
    name: str
    data_type: Optional[str] = None
    description: Optional[str] = None
    is_key: bool = False
    relevance: Optional[str] = None


@dataclass
class SearchTable:
    entity_id: str
    name: str
    description: Optional[str] = None
    dataset: Optional[str] = None
    columns: List[SearchColumn] = field(default_factory=list)
    relevance_reasoning: str = ""
    confidence: float = 0.0


@dataclass
class SearchJoin:
    from_table: str
    to_table: str
    join_condition: str
    confidence: float = 0.0
    source: str = "agent"


@dataclass
class SearchConcept:
    concept: str
    resolved_entity_id: Optional[str] = None
    resolved_name: Optional[str] = None
    definition: Optional[str] = None
    confidence: float = 0.0


@dataclass
class ExampleQuery:
    natural_language: str
    sql: str
    tables_used: List[str] = field(default_factory=list)


@dataclass
class ContextSearchResult:
    """Full result including runner-populated metadata."""

    question: str
    tables: List[SearchTable] = field(default_factory=list)
    joins: List[SearchJoin] = field(default_factory=list)
    concepts: List[SearchConcept] = field(default_factory=list)
    example_queries: List[ExampleQuery] = field(default_factory=list)
    sql_guidance: Dict[str, str] = field(default_factory=dict)
    confidence: float = 0.0
    reasoning: str = ""
    tool_calls: List[ToolCallRecord] = field(default_factory=list)
    processing_time_ms: float = 0.0
    model_used: str = ""
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "question": self.question,
            "tables": [
                {
                    "entity_id": t.entity_id,
                    "name": t.name,
                    "description": t.description,
                    "dataset": t.dataset,
                    "columns": [
                        {
                            "name": c.name,
                            "data_type": c.data_type,
                            "description": c.description,
                            "is_key": c.is_key,
                            "relevance": c.relevance,
                        }
                        for c in t.columns
                    ],
                    "relevance_reasoning": t.relevance_reasoning,
                    "confidence": t.confidence,
                }
                for t in self.tables
            ],
            "joins": [
                {
                    "from_table": j.from_table,
                    "to_table": j.to_table,
                    "join_condition": j.join_condition,
                    "confidence": j.confidence,
                    "source": j.source,
                }
                for j in self.joins
            ],
            "concepts": [
                {
                    "concept": c.concept,
                    "resolved_entity_id": c.resolved_entity_id,
                    "resolved_name": c.resolved_name,
                    "definition": c.definition,
                    "confidence": c.confidence,
                }
                for c in self.concepts
            ],
            "example_queries": [
                {
                    "natural_language": eq.natural_language,
                    "sql": eq.sql,
                    "tables_used": eq.tables_used,
                }
                for eq in self.example_queries
            ],
            "sql_guidance": self.sql_guidance,
            "confidence": self.confidence,
            "reasoning": self.reasoning,
            "tool_calls": [
                {
                    "tool_name": tc.tool_name,
                    "arguments": tc.arguments,
                    "duration_ms": tc.duration_ms,
                }
                for tc in self.tool_calls
            ],
            "processing_time_ms": self.processing_time_ms,
            "model_used": self.model_used,
            "error": self.error,
        }

    @classmethod
    def from_json(
        cls,
        json_text: str,
        question: str = "",
        model_used: str = "",
        processing_time_ms: float = 0.0,
        tool_calls: Optional[List[ToolCallRecord]] = None,
    ) -> "ContextSearchResult":
        """Parse the Formatter Agent's structured JSON output."""
        data = json.loads(json_text)
        return cls(
            question=question,
            tables=[
                SearchTable(
                    entity_id=t.get("entity_id", ""),
                    name=t.get("name", ""),
                    description=t.get("description"),
                    dataset=t.get("dataset"),
                    columns=[
                        SearchColumn(
                            name=c.get("name", ""),
                            data_type=c.get("data_type"),
                            description=c.get("description"),
                            is_key=c.get("is_key", False),
                            relevance=c.get("relevance"),
                        )
                        for c in t.get("columns", [])
                    ],
                    relevance_reasoning=t.get("relevance_reasoning", ""),
                    confidence=t.get("confidence", 0.0),
                )
                for t in data.get("tables", [])
            ],
            joins=[
                SearchJoin(
                    from_table=j.get("from_table", ""),
                    to_table=j.get("to_table", ""),
                    join_condition=j.get("join_condition", ""),
                    confidence=j.get("confidence", 0.0),
                    source=j.get("source", "agent"),
                )
                for j in data.get("joins", [])
            ],
            concepts=[
                SearchConcept(
                    concept=c.get("concept", ""),
                    resolved_entity_id=c.get("resolved_entity_id"),
                    resolved_name=c.get("resolved_name"),
                    definition=c.get("definition"),
                    confidence=c.get("confidence", 0.0),
                )
                for c in data.get("concepts", [])
            ],
            example_queries=[
                ExampleQuery(
                    natural_language=eq.get("natural_language", ""),
                    sql=eq.get("sql", ""),
                    tables_used=eq.get("tables_used", []),
                )
                for eq in data.get("example_queries", [])
            ],
            sql_guidance=data.get("sql_guidance", {}),
            confidence=data.get("confidence", 0.0),
            reasoning=data.get("reasoning", ""),
            tool_calls=tool_calls or [],
            processing_time_ms=processing_time_ms,
            model_used=model_used,
        )


# =============================================================================
# API Models (Pydantic)
# =============================================================================


class ContextSearchRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=2000)
    user_role: Optional[str] = None
    max_tables: int = Field(default=10, ge=1, le=50)
    timeout: Optional[float] = Field(default=None, ge=1.0, le=120.0)
    model: Optional[str] = None
    stream: bool = False


class ContextSearchResponse(BaseModel):
    success: bool
    result: Optional[Dict[str, Any]] = None
    processing_time_ms: float = 0.0
    error: Optional[str] = None
