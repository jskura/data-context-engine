"""
Chat proxy — proxies chat requests to the CA API with optional
per-request context injection from the knowledge graph.
"""

from __future__ import annotations

import dataclasses
import json
import logging
import time
from typing import AsyncIterator, Optional

from ..clients.ca_client import CAClient, ChatEvent
from ..context.builder import ContextBuilder, ContextSnapshot

logger = logging.getLogger(__name__)


class ChatProxy:
    """Proxies chat to CA API with context enrichment."""

    def __init__(self, ca_client: CAClient, context_builder: ContextBuilder):
        self.ca = ca_client
        self.builder = context_builder

    async def chat(
        self,
        question: str,
        agent_id: Optional[str] = None,
        role: Optional[str] = None,
        conversation_id: Optional[str] = None,
        inline_context_mode: str = "none",
    ) -> tuple[list[ChatEvent], Optional[dict]]:
        """
        Send a chat request and return (events, context_snapshot_dict).

        context_snapshot_dict is a JSON-serializable dict describing the
        context that was assembled and sent to CA. None when using a
        published agent context without inline override.

        inline_context_mode:
          - "none": Use only the agent's published context
          - "role_personalized": Inject role-specific inline context
          - "question_aware": Run full context pipeline for this question
        """
        start = time.monotonic()
        inline_context = None
        context_snapshot: Optional[ContextSnapshot] = None

        # Agent-less mode: always build inline context
        effective_mode = inline_context_mode
        if not agent_id and effective_mode == "none":
            effective_mode = "question_aware"

        if effective_mode == "role_personalized" and role:
            context_snapshot = await self.builder.build_snapshot(role=role)
            inline_context = self.builder.build_ca_context(context_snapshot)
        elif effective_mode in ("question_aware", "role_personalized"):
            inline_context, context_snapshot = await self.builder.build_inline_context(
                question=question, role=role
            )

        stream = self.ca.chat_stream(
            question=question,
            agent_id=agent_id,
            conversation_id=conversation_id,
            inline_context=inline_context,
        )
        events = self.ca.parse_stream(stream)
        elapsed_ms = int((time.monotonic() - start) * 1000)

        # Add timing to the done event
        for ev in events:
            if ev.event_type == "done":
                ev.raw = {"total_time_ms": elapsed_ms}

        snapshot_dict = dataclasses.asdict(context_snapshot) if context_snapshot else None
        return events, snapshot_dict

    async def chat_stream_sse(
        self,
        question: str,
        agent_id: Optional[str] = None,
        role: Optional[str] = None,
        conversation_id: Optional[str] = None,
        inline_context_mode: str = "none",
    ) -> AsyncIterator[str]:
        """
        Yield SSE-formatted strings for streaming to the client.

        Each yield is a complete SSE message: "event: <type>\ndata: <json>\n\n"
        """
        start = time.monotonic()
        inline_context = None

        # Agent-less mode: always build inline context
        effective_mode = inline_context_mode
        if not agent_id and effective_mode == "none":
            effective_mode = "question_aware"

        if effective_mode == "role_personalized" and role:
            snapshot = await self.builder.build_snapshot(role=role)
            inline_context = self.builder.build_ca_context(snapshot)
        elif effective_mode in ("question_aware", "role_personalized"):
            inline_context = await self.builder.build_inline_context(
                question=question, role=role
            )

        try:
            stream = self.ca.chat_stream(
                question=question,
                agent_id=agent_id,
                conversation_id=conversation_id,
                inline_context=inline_context,
            )
            events = self.ca.parse_stream(stream)
            for ev in events:
                data = _event_to_dict(ev)
                yield f"event: {ev.event_type}\ndata: {json.dumps(data)}\n\n"

        except Exception as e:
            logger.error("Chat stream error: %s", e)
            yield f"event: error\ndata: {json.dumps({'error': str(e)})}\n\n"

        elapsed_ms = int((time.monotonic() - start) * 1000)
        yield f"event: done\ndata: {json.dumps({'total_time_ms': elapsed_ms})}\n\n"


def _event_to_dict(ev: ChatEvent) -> dict:
    d: dict = {"event_type": ev.event_type}
    if ev.text is not None:
        d["text"] = ev.text
    if ev.sql is not None:
        d["sql"] = ev.sql
    if ev.data is not None:
        d["data"] = ev.data
    if ev.chart_base64 is not None:
        d["chart"] = ev.chart_base64
    if ev.raw is not None:
        d.update(ev.raw)
    return d
