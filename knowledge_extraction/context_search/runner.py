"""Context Search Runner — single-agent pipeline with SSE streaming.

Uses ADK's native tools + output_schema support on Vertex AI Gemini 2.x.
No separate Formatter Agent needed — the Search Agent returns structured JSON
directly after using tools.

Uses Task + Queue pattern for timeout management.
Creates a fresh httpx client per run (closed after).
"""

import asyncio
import json
import logging
import time
from typing import AsyncGenerator, List, Optional

import httpx
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types as genai_types

from .agent import create_search_agent
from .config import ContextSearchConfig
from .models import (
    ContextSearchResult,
    SSEEvent,
    SSEEventType,
    ToolCallRecord,
)
from .tools import create_tools

logger = logging.getLogger(__name__)


def _elapsed_ms(start_ns: int) -> float:
    return (time.monotonic_ns() - start_ns) / 1_000_000


class ContextSearchRunner:
    def __init__(self, config: ContextSearchConfig | None = None):
        self._config = config or ContextSearchConfig()

    async def run(
        self,
        question: str,
        user_role: str | None = None,
        max_tables: int = 10,
        model: str | None = None,
        timeout: float | None = None,
    ) -> ContextSearchResult:
        """Run the single-agent pipeline, return final result."""
        tool_calls: List[ToolCallRecord] = []
        result = None

        async for event in self.run_stream(
            question, user_role, max_tables, model, timeout
        ):
            if event.event_type == SSEEventType.TOOL_CALL:
                tool_calls.append(
                    ToolCallRecord(
                        tool_name=event.data.get("tool", ""),
                        arguments=event.data.get("args", {}),
                    )
                )
            elif event.event_type == SSEEventType.TOOL_RESULT:
                if tool_calls:
                    tool_calls[-1].duration_ms = event.data.get("duration_ms", 0)
            elif event.event_type == SSEEventType.RESULT:
                result = event.data.get("result")
            elif event.event_type == SSEEventType.ERROR:
                return ContextSearchResult(
                    question=question,
                    error=event.data.get("error"),
                    tool_calls=tool_calls,
                    model_used=model or self._config.model,
                    processing_time_ms=event.data.get("elapsed_ms", 0),
                )

        if result is None:
            return ContextSearchResult(
                question=question,
                error="Agent produced no result",
                tool_calls=tool_calls,
                model_used=model or self._config.model,
            )

        # If result is already a ContextSearchResult, return it
        if isinstance(result, ContextSearchResult):
            result.tool_calls = tool_calls
            return result

        # Otherwise it's a dict from to_dict() — reconstruct
        return ContextSearchResult(
            question=question,
            tables=result.get("tables", []) if isinstance(result, dict) else [],
            confidence=result.get("confidence", 0.0) if isinstance(result, dict) else 0.0,
            reasoning=result.get("reasoning", "") if isinstance(result, dict) else "",
            tool_calls=tool_calls,
            model_used=model or self._config.model,
            processing_time_ms=result.get("processing_time_ms", 0) if isinstance(result, dict) else 0,
        )

    async def run_stream(
        self,
        question: str,
        user_role: str | None = None,
        max_tables: int = 10,
        model: str | None = None,
        timeout: float | None = None,
    ) -> AsyncGenerator[SSEEvent, None]:
        """Run single-agent pipeline with SSE streaming via Task + Queue."""
        start_ns = time.monotonic_ns()
        timeout = timeout or self._config.timeout_seconds
        queue: asyncio.Queue[SSEEvent | None] = asyncio.Queue()

        async with httpx.AsyncClient(
            base_url=self._config.graph_api_base_url,
            timeout=10.0,
        ) as http_client:
            tools = create_tools(http_client)

            # --- Single Agent: Search + Structured Output ---
            search_agent = create_search_agent(
                self._config, tools, user_role, model
            )
            session_service = InMemorySessionService()
            search_runner = Runner(
                agent=search_agent,
                app_name=self._config.app_name,
                session_service=session_service,
            )
            session = await session_service.create_session(
                app_name=self._config.app_name,
                user_id="context_search_user",
            )

            prompt = question
            if max_tables != 10:
                prompt += f"\n\n(Limit to at most {max_tables} tables.)"

            user_msg = genai_types.Content(
                role="user",
                parts=[genai_types.Part(text=prompt)],
            )

            structured_output = None

            async def _run_agent():
                nonlocal structured_output
                max_retries = 2
                for attempt in range(max_retries + 1):
                    try:
                        async for event in search_runner.run_async(
                            user_id="context_search_user",
                            session_id=session.id,
                            new_message=user_msg,
                        ):
                            # Tool call events
                            if (
                                hasattr(event, "actions")
                                and event.actions
                                and hasattr(event.actions, "tool_calls")
                                and event.actions.tool_calls
                            ):
                                for tc in event.actions.tool_calls:
                                    await queue.put(
                                        SSEEvent(
                                            event_type=SSEEventType.TOOL_CALL,
                                            data={
                                                "tool": getattr(tc, "name", str(tc)),
                                                "args": getattr(tc, "args", {}),
                                            },
                                            timestamp=time.time(),
                                        )
                                    )

                            # Tool result events
                            if (
                                hasattr(event, "actions")
                                and event.actions
                                and hasattr(event.actions, "tool_results")
                                and event.actions.tool_results
                            ):
                                for tr in event.actions.tool_results:
                                    await queue.put(
                                        SSEEvent(
                                            event_type=SSEEventType.TOOL_RESULT,
                                            data={
                                                "tool": getattr(tr, "tool_name", ""),
                                                "duration_ms": 0,
                                            },
                                            timestamp=time.time(),
                                        )
                                    )

                            # Agent text output (reasoning + structured)
                            if (
                                hasattr(event, "content")
                                and event.content
                                and hasattr(event.content, "parts")
                                and event.content.parts
                            ):
                                for part in event.content.parts:
                                    text = getattr(part, "text", None)
                                    if text:
                                        # Try to parse as structured output
                                        structured_output = text
                                        await queue.put(
                                            SSEEvent(
                                                event_type=SSEEventType.REASONING,
                                                data={"text": text},
                                                timestamp=time.time(),
                                            )
                                        )
                        break  # Success — exit retry loop
                    except Exception as e:
                        err_str = str(e)
                        is_rate_limit = "429" in err_str or "RESOURCE_EXHAUSTED" in err_str
                        if is_rate_limit and attempt < max_retries:
                            backoff = 2 ** attempt * 5  # 5s, 10s
                            logger.warning(
                                "Rate limited (attempt %d/%d), retrying in %ds",
                                attempt + 1, max_retries + 1, backoff,
                            )
                            structured_output = None
                            # Create fresh session for retry
                            session_retry = await session_service.create_session(
                                app_name=self._config.app_name,
                                user_id="context_search_user",
                            )
                            session.id = session_retry.id
                            await asyncio.sleep(backoff)
                            continue
                        logger.error("Search agent error: %s", e, exc_info=True)
                        await queue.put(
                            SSEEvent(
                                event_type=SSEEventType.ERROR,
                                data={
                                    "error": err_str,
                                    "elapsed_ms": _elapsed_ms(start_ns),
                                },
                                timestamp=time.time(),
                            )
                        )
                        break
                await queue.put(None)  # Sentinel: done

            task = asyncio.create_task(_run_agent())

            # Consume events from queue with timeout
            try:
                while True:
                    event = await asyncio.wait_for(
                        queue.get(), timeout=timeout
                    )
                    if event is None:
                        break
                    yield event
                    if event.event_type == SSEEventType.ERROR:
                        return
            except asyncio.TimeoutError:
                task.cancel()
                yield SSEEvent(
                    event_type=SSEEventType.ERROR,
                    data={
                        "error": f"Agent timed out after {timeout}s",
                        "elapsed_ms": _elapsed_ms(start_ns),
                    },
                    timestamp=time.time(),
                )
                return

            elapsed_ms = _elapsed_ms(start_ns)

            if structured_output:
                try:
                    result = ContextSearchResult.from_json(
                        structured_output,
                        question=question,
                        model_used=model or self._config.model,
                        processing_time_ms=elapsed_ms,
                    )
                    yield SSEEvent(
                        event_type=SSEEventType.RESULT,
                        data={"result": result},
                        timestamp=time.time(),
                    )
                except Exception as e:
                    logger.error(
                        "Failed to parse agent output: %s", e, exc_info=True
                    )
                    yield SSEEvent(
                        event_type=SSEEventType.ERROR,
                        data={
                            "error": f"Failed to parse agent output: {e}",
                            "elapsed_ms": elapsed_ms,
                        },
                        timestamp=time.time(),
                    )
            else:
                yield SSEEvent(
                    event_type=SSEEventType.ERROR,
                    data={
                        "error": "Agent produced no output",
                        "elapsed_ms": elapsed_ms,
                    },
                    timestamp=time.time(),
                )
