"""NL2Metadata agent endpoint (NL2METADATA_AGENT_PRD Phase 4).

Exposes the LLM-driven metadata agent over HTTP with a structured answer and
tool-call trace for transparency. Conversations are multi-turn: pass back the
returned ``conversation_id`` to ask follow-up questions in context.
"""

import logging
from typing import List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/nl2metadata", tags=["nl2metadata"])

# The runner (and its ADK dependencies) is imported lazily so the Graph API
# can serve everything else even when google-adk is not installed.
_runner = None


def _get_runner():
    global _runner
    if _runner is None:
        from knowledge_extraction.nl2metadata.runner import NL2MetadataAgentRunner

        _runner = NL2MetadataAgentRunner()
    return _runner


class AskRequest(BaseModel):
    question: str = Field(min_length=1, description="Natural language metadata question")
    conversation_id: Optional[str] = Field(
        default=None,
        description="Conversation ID from a previous response, for follow-up questions",
    )
    model: Optional[str] = Field(default=None, description="Model override")
    timeout_seconds: Optional[float] = Field(
        default=None, gt=0, le=300, description="Per-question timeout override"
    )


class AskResponse(BaseModel):
    question: str
    answer_text: str
    entity_names: List[str]
    entity_ids: List[str]
    intent_detected: str
    confidence: float
    tool_calls: List[str]
    has_definition: bool
    has_lineage: bool
    has_path: bool
    has_stats: bool
    status: str
    error: Optional[str] = None
    processing_time_ms: float
    model_used: str
    conversation_id: Optional[str] = None


@router.post("/ask", response_model=AskResponse)
async def ask_metadata_question(request: AskRequest) -> AskResponse:
    """Answer a natural language question about the knowledge graph."""
    try:
        runner = _get_runner()
    except ImportError as e:
        raise HTTPException(
            status_code=503,
            detail=f"NL2Metadata agent unavailable: {e}. Install the google-adk package.",
        )

    result = await runner.ask(
        request.question,
        model=request.model,
        timeout=request.timeout_seconds,
        conversation_id=request.conversation_id,
    )
    return AskResponse(
        question=result.question,
        answer_text=result.answer_text,
        entity_names=result.entity_names,
        entity_ids=result.entity_ids,
        intent_detected=result.intent_detected,
        confidence=result.confidence,
        tool_calls=result.tool_calls,
        has_definition=result.has_definition,
        has_lineage=result.has_lineage,
        has_path=result.has_path,
        has_stats=result.has_stats,
        status=result.status,
        error=result.error,
        processing_time_ms=result.processing_time_ms,
        model_used=result.model_used,
        conversation_id=result.conversation_id,
    )
