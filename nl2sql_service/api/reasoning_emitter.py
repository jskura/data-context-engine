"""
Reasoning Event Emission Helper.

Provides a simple interface for NL2SQL pipeline stages to emit
reasoning events. All emissions are fire-and-forget.

Phase 23.5: Agent Instrumentation.
"""

import logging
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


def build_reasoning_event(
    event_type: str,
    chosen_entity_ids: List[str] = None,
    rejected_entity_ids: List[str] = None,
    relationship_ids_used: List[str] = None,
    confidence: float = 0.5,
    rationale: str = None,
    context_snapshot: Dict[str, Any] = None,
    session_id: str = None,
    user_id: str = None,
    user_role: str = None,
    user_accepted: bool = None,
    user_correction: str = None,
) -> Dict[str, Any]:
    """
    Build a reasoning event dict ready for emission.

    Args:
        event_type: One of the 9 valid event types
        chosen_entity_ids: Entity IDs selected
        rejected_entity_ids: Entity IDs not selected
        relationship_ids_used: Relationship IDs traversed
        confidence: Agent's self-assessed confidence
        rationale: Human-readable reasoning
        context_snapshot: Agent-specific context
        session_id: Session grouping ID
        user_id: User identifier
        user_role: User role string
        user_accepted: Outcome acceptance flag
        user_correction: User's correction text

    Returns:
        Dict ready to POST to /api/v1/reasoning/events
    """
    return {
        "event_id": str(uuid.uuid4()),
        "event_type": event_type,
        "agent_id": "nl2sql_v1",
        "timestamp": datetime.utcnow().isoformat(),
        "session_id": session_id,
        "user_id": user_id,
        "user_role": user_role,
        "chosen_entity_ids": chosen_entity_ids or [],
        "rejected_entity_ids": rejected_entity_ids or [],
        "relationship_ids_used": relationship_ids_used or [],
        "rationale": rationale,
        "confidence": confidence,
        "context_snapshot": context_snapshot or {},
        "user_accepted": user_accepted,
        "user_correction": user_correction,
    }


async def emit_events(
    graph_client,
    events: List[Dict[str, Any]],
) -> None:
    """
    Fire-and-forget emit reasoning events via GraphAPIClient.

    Args:
        graph_client: GraphAPIClient instance
        events: List of reasoning event dicts
    """
    if not events:
        return
    try:
        await graph_client.emit_reasoning_events(events)
    except Exception as e:
        # Never propagate -- fire and forget
        logger.debug(f"Failed to emit reasoning events: {e}")
