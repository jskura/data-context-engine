"""Feedback ingestor — submit eval signals to the Graph API feedback endpoint."""

from __future__ import annotations

import logging
from typing import Optional

import httpx

from .models import ContextEvalResult

logger = logging.getLogger(__name__)


class ContextFeedbackIngestor:
    """Submit context eval results as feedback signals to the Graph API."""

    def __init__(self, graph_api_base_url: str = "http://localhost:8000/api/v1"):
        self.graph_api_base_url = graph_api_base_url

    async def submit_all(
        self,
        results: list[ContextEvalResult],
        session_id: Optional[str] = None,
    ) -> int:
        """Submit feedback for all results. Returns count of successful submissions."""
        submitted = 0
        async with httpx.AsyncClient(
            base_url=self.graph_api_base_url,
            timeout=httpx.Timeout(10.0),
        ) as client:
            for result in results:
                if result.pipeline_status != "SUCCESS":
                    continue
                try:
                    signal = self._compute_signal(result)
                    payload = {
                        "feedback_type": "context_eval",
                        "entity_ids": [f"table:{t}" for t in result.tables_selected],
                        "signal": signal,
                        "user_id": f"eval_{result.role.value.lower()}",
                        "source_service": "context_eval",
                        "session_id": session_id,
                        "context": {
                            "question_id": result.question_id,
                            "category": result.category.value,
                            "difficulty": result.difficulty.value,
                            "role": result.role.value,
                            "composite_score": result.composite_score,
                            "table_f1": result.deterministic.table_selection.f1,
                        },
                    }
                    resp = await client.post("/feedback", json=payload)
                    resp.raise_for_status()
                    result.feedback_submitted = True
                    submitted += 1
                except Exception as e:
                    logger.warning(
                        "Failed to submit feedback for %s/%s: %s",
                        result.question_id,
                        result.role.value,
                        e,
                    )
        return submitted

    @staticmethod
    def _compute_signal(result: ContextEvalResult) -> str:
        """Map table_f1 to a feedback signal."""
        table_f1 = result.deterministic.table_selection.f1
        if table_f1 >= 0.7:
            return "positive"
        if table_f1 <= 0.3:
            return "negative"
        return "positive"
