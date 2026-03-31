"""Feedback ingestion — submit evaluation feedback to NL2SQL and Graph API."""

import logging

import httpx

from .models import EvalRunResult

logger = logging.getLogger(__name__)


class FeedbackIngestor:
    """Submit evaluation feedback to NL2SQL and Graph API."""

    def __init__(
        self,
        nl2sql_base_url: str = "http://localhost:8001/api/v1",
        graph_api_base_url: str = "http://localhost:8000/api/v1",
    ):
        self.nl2sql_url = nl2sql_base_url
        self.graph_url = graph_api_base_url

    async def submit_all(
        self,
        results: list[EvalRunResult],
        session_id: str,
    ) -> tuple[int, int]:
        """Submit feedback for all results. Returns (nl2sql_count, graph_count)."""
        nl2sql_ok = 0
        graph_ok = 0

        async with httpx.AsyncClient(timeout=10.0) as client:
            for result in results:
                if result.request_id:
                    if await self._submit_nl2sql(client, result):
                        result.nl2sql_feedback_submitted = True
                        nl2sql_ok += 1

                if result.tables_selected:
                    if await self._submit_graph(client, result, session_id):
                        result.graph_feedback_submitted = True
                        graph_ok += 1

        return nl2sql_ok, graph_ok

    async def _submit_nl2sql(
        self, client: httpx.AsyncClient, result: EvalRunResult
    ) -> bool:
        """Submit feedback to NL2SQL service."""
        if result.validation_pass is True:
            score = 1
        elif result.pipeline_status == "ERROR":
            score = -1
        elif result.pipeline_status == "CLARIFICATION_NEEDED":
            score = 0
        elif result.validation_pass is False:
            score = -1
        else:
            score = 0

        payload = {
            "request_id": result.request_id,
            "score": score,
            "comment": (
                f"[eval_loop] category={result.category.value} "
                f"role={result.role.value} status={result.pipeline_status}"
            ),
        }

        try:
            resp = await client.post(
                f"{self.nl2sql_url}/nl2sql/feedback", json=payload
            )
            return resp.status_code == 200
        except Exception as e:
            logger.warning(f"NL2SQL feedback failed for {result.request_id}: {e}")
            return False

    async def _submit_graph(
        self,
        client: httpx.AsyncClient,
        result: EvalRunResult,
        session_id: str,
    ) -> bool:
        """Submit feedback to Graph API."""
        if result.table_match is True and result.validation_pass is True:
            signal = "positive"
        elif result.table_match is False:
            signal = "negative"
        else:
            signal = "positive"

        entity_ids = [f"table:{t}" for t in result.tables_selected]

        payload = {
            "feedback_type": "query_result",
            "entity_ids": entity_ids,
            "signal": signal,
            "user_id": f"eval_user_{result.role.value.lower()}",
            "source_service": "eval_loop",
            "session_id": session_id,
            "context": {
                "question": result.question_text,
                "question_id": result.question_id,
                "category": result.category.value,
                "role": result.role.value,
                "pipeline_status": result.pipeline_status,
                "confidence": result.confidence,
            },
        }

        try:
            resp = await client.post(
                f"{self.graph_url}/feedback", json=payload
            )
            return resp.status_code == 200
        except Exception as e:
            logger.warning(
                f"Graph feedback failed for {result.question_id}: {e}"
            )
            return False

    @staticmethod
    def map_nl2sql_score(result: EvalRunResult) -> int:
        """Map evaluation result to NL2SQL feedback score. Exposed for testing."""
        if result.validation_pass is True:
            return 1
        elif result.pipeline_status == "ERROR":
            return -1
        elif result.pipeline_status == "CLARIFICATION_NEEDED":
            return 0
        elif result.validation_pass is False:
            return -1
        return 0

    @staticmethod
    def map_graph_signal(result: EvalRunResult) -> str:
        """Map evaluation result to Graph API signal. Exposed for testing."""
        if result.table_match is True and result.validation_pass is True:
            return "positive"
        elif result.table_match is False:
            return "negative"
        return "positive"
