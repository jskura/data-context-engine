"""NL2Metadata Agent Runner — orchestrates a single agent invocation.

Creates a fresh httpx client per run (closed after).
"""

import asyncio
import json
import logging
import time
from dataclasses import dataclass, field
from typing import List, Optional

import httpx
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types as genai_types

from .agent import create_metadata_agent
from .config import NL2MetadataConfig
from .tools import create_tools

logger = logging.getLogger(__name__)


@dataclass
class NL2MetadataAgentResult:
    """Result from a single NL2Metadata agent invocation."""

    question: str = ""
    entity_names: list[str] = field(default_factory=list)
    entity_ids: list[str] = field(default_factory=list)
    answer_text: str = ""
    intent_detected: str = ""
    confidence: float = 0.0
    tool_calls: list[str] = field(default_factory=list)
    has_definition: bool = False
    has_lineage: bool = False
    has_path: bool = False
    has_stats: bool = False
    status: str = "PENDING"
    error: Optional[str] = None
    processing_time_ms: float = 0.0
    model_used: str = ""
    conversation_id: Optional[str] = None


class NL2MetadataAgentRunner:
    def __init__(self, config: NL2MetadataConfig | None = None):
        self._config = config or NL2MetadataConfig()
        # Shared across ask() calls so a conversation_id resumes its session
        # (prior turns stay in the agent's context)
        self._session_service = InMemorySessionService()

    async def ask(
        self,
        question: str,
        model: str | None = None,
        timeout: float | None = None,
        conversation_id: str | None = None,
    ) -> NL2MetadataAgentResult:
        """Answer a natural language metadata question.

        Pass the ``conversation_id`` returned by a previous call to continue
        that conversation — follow-up questions then resolve against earlier
        turns.
        """
        start_ns = time.monotonic_ns()
        timeout = timeout or self._config.timeout_seconds
        used_model = model or self._config.model

        async with httpx.AsyncClient(
            base_url=self._config.graph_api_base_url,
            timeout=30.0,
            follow_redirects=True,
        ) as http_client:
            tools = create_tools(http_client)
            agent = create_metadata_agent(self._config, tools, model)

            session_service = self._session_service
            runner = Runner(
                agent=agent,
                app_name=self._config.app_name,
                session_service=session_service,
            )
            session = None
            if conversation_id:
                session = await session_service.get_session(
                    app_name=self._config.app_name,
                    user_id="nl2metadata_user",
                    session_id=conversation_id,
                )
            if session is None:
                session = await session_service.create_session(
                    app_name=self._config.app_name,
                    user_id="nl2metadata_user",
                    session_id=conversation_id,
                )

            user_msg = genai_types.Content(
                role="user",
                parts=[genai_types.Part(text=question)],
            )

            tool_calls: List[str] = []
            structured_output: Optional[str] = None

            try:
                async with asyncio.timeout(timeout):
                    async for event in runner.run_async(
                        user_id="nl2metadata_user",
                        session_id=session.id,
                        new_message=user_msg,
                    ):
                        if (
                            hasattr(event, "actions")
                            and event.actions
                            and hasattr(event.actions, "tool_calls")
                            and event.actions.tool_calls
                        ):
                            for tc in event.actions.tool_calls:
                                tool_calls.append(getattr(tc, "name", str(tc)))

                        if (
                            hasattr(event, "content")
                            and event.content
                            and hasattr(event.content, "parts")
                            and event.content.parts
                        ):
                            for part in event.content.parts:
                                text = getattr(part, "text", None)
                                if text:
                                    structured_output = text
                                fc = getattr(part, "function_call", None)
                                if fc:
                                    tool_calls.append(getattr(fc, "name", str(fc)))

            except asyncio.TimeoutError:
                elapsed = (time.monotonic_ns() - start_ns) / 1_000_000
                return NL2MetadataAgentResult(
                    question=question,
                    status="ERROR",
                    error=f"Agent timed out after {timeout}s",
                    processing_time_ms=elapsed,
                    model_used=used_model,
                    tool_calls=tool_calls,
                    conversation_id=session.id,
                )
            except Exception as e:
                elapsed = (time.monotonic_ns() - start_ns) / 1_000_000
                logger.error("NL2Metadata agent error: %s", e, exc_info=True)
                return NL2MetadataAgentResult(
                    question=question,
                    status="ERROR",
                    error=str(e),
                    processing_time_ms=elapsed,
                    model_used=used_model,
                    tool_calls=tool_calls,
                    conversation_id=session.id,
                )

            elapsed = (time.monotonic_ns() - start_ns) / 1_000_000

            if not structured_output:
                return NL2MetadataAgentResult(
                    question=question,
                    status="ERROR",
                    error="Agent produced no output",
                    processing_time_ms=elapsed,
                    model_used=used_model,
                    tool_calls=tool_calls,
                    conversation_id=session.id,
                )

            try:
                data = json.loads(structured_output)
            except json.JSONDecodeError:
                return NL2MetadataAgentResult(
                    question=question,
                    status="ERROR",
                    error="Failed to parse agent output as JSON",
                    processing_time_ms=elapsed,
                    model_used=used_model,
                    tool_calls=tool_calls,
                    conversation_id=session.id,
                )

            entity_names = data.get("entity_names", [])
            has_answer = bool(entity_names) or bool(data.get("answer_text"))
            status = "SUCCESS" if has_answer else "NOT_FOUND"

            return NL2MetadataAgentResult(
                question=question,
                entity_names=entity_names,
                entity_ids=data.get("entity_ids", []),
                answer_text=data.get("answer_text", ""),
                intent_detected=data.get("intent", ""),
                confidence=data.get("confidence", 0.0),
                tool_calls=tool_calls,
                has_definition=data.get("has_definition", False),
                has_lineage=data.get("has_lineage", False),
                has_path=data.get("has_path", False),
                has_stats=data.get("has_stats", False),
                status=status,
                processing_time_ms=elapsed,
                model_used=used_model,
                conversation_id=session.id,
            )
