"""Eval router — trigger and inspect CA API evaluation runs."""

from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

router = APIRouter(prefix="/eval", tags=["eval"])


class TriggerEvalRequest(BaseModel):
    agent_id: str = Field(..., description="Agent to evaluate")
    context_mode: str = Field("none", description="Context injection mode")
    role: Optional[str] = Field(None, description="Restrict to a single role")
    category: Optional[str] = Field(None, description="Restrict to a question category")
    concurrency: int = Field(2, description="Parallel question concurrency")


@router.post("/trigger")
async def trigger_eval(req: TriggerEvalRequest):
    """
    Trigger an evaluation run against the CA API.

    This is a lightweight endpoint that returns immediately with a run_id.
    The actual eval is run via scripts/eval_loop.py (CLI).
    """
    # For now, return guidance on how to run the eval
    return {
        "message": "Use the CLI to run evaluations",
        "command": (
            f"python scripts/eval_loop.py run "
            f"--type conversational_analytics "
            f"--agent-id {req.agent_id} "
            f"--context-mode {req.context_mode} "
            f"--concurrency {req.concurrency}"
            + (f" --role {req.role}" if req.role else "")
            + (f" --category {req.category}" if req.category else "")
        ),
    }


@router.get("/config")
async def get_eval_config():
    """Return available eval configuration options."""
    return {
        "eval_type": "conversational_analytics",
        "context_modes": ["none", "role_personalized", "question_aware"],
        "roles": ["SALES", "MARKETING", "FINANCE", "ENGINEERING", "DATA", "EXECUTIVE"],
        "categories": [
            "revenue_disambiguation",
            "churn_retention",
            "cross_system_join",
            "role_dependent",
            "temporal_ambiguity",
            "aggregation_ambiguity",
            "customer_identity",
            "definition_ambiguity",
        ],
    }
