"""Agent management router — CRUD for CA API agents with graph context."""

from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..dependencies import get_agent_manager, get_context_builder

router = APIRouter(prefix="/agents", tags=["agents"])


class CreateAgentRequest(BaseModel):
    agent_id: str = Field(..., description="Unique agent identifier")
    description: str = Field("", description="Human-readable description")
    role: Optional[str] = Field(None, description="Persona role (SALES, FINANCE, etc.)")
    include_glossary: bool = True
    include_relationships: bool = True
    include_example_queries: bool = True


class SyncAgentResponse(BaseModel):
    agent_id: str
    synced: bool
    context_stats: dict


@router.post("")
async def create_agent(req: CreateAgentRequest):
    """Create a new CA API agent with knowledge graph context."""
    manager = get_agent_manager()
    try:
        result = await manager.create_agent(
            agent_id=req.agent_id,
            description=req.description,
            role=req.role,
            include_glossary=req.include_glossary,
            include_relationships=req.include_relationships,
            include_example_queries=req.include_example_queries,
        )
        return result
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("")
async def list_agents():
    """List all managed agents."""
    manager = get_agent_manager()
    return {"agents": manager.list_agents()}


@router.get("/{agent_id}")
async def get_agent(agent_id: str):
    """Get agent details."""
    manager = get_agent_manager()
    agent = manager.get_agent(agent_id)
    if agent is None:
        raise HTTPException(status_code=404, detail=f"Agent '{agent_id}' not found")
    return {"agent_id": agent_id, **agent}


@router.post("/{agent_id}/sync")
async def sync_agent(agent_id: str):
    """Re-sync agent context from current graph state."""
    manager = get_agent_manager()
    try:
        result = await manager.sync_agent(agent_id)
        return result
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e))


@router.delete("/{agent_id}")
async def delete_agent(agent_id: str):
    """Delete an agent."""
    manager = get_agent_manager()
    deleted = manager.delete_agent(agent_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Agent '{agent_id}' not found")
    return {"deleted": True, "agent_id": agent_id}


@router.get("/{agent_id}/context-snapshot")
async def get_context_snapshot(agent_id: str):
    """View the structured context that would be sent to this agent."""
    manager = get_agent_manager()
    snapshot = await manager.get_context_snapshot(agent_id)
    if snapshot is None:
        raise HTTPException(status_code=404, detail=f"Agent '{agent_id}' not found")
    return {
        "agent_id": agent_id,
        "stats": snapshot.stats,
        "tables": [
            {"name": t["name"], "description": t.get("description", ""), "column_count": len(t.get("columns", []))}
            for t in snapshot.tables
        ],
        "glossary_terms": [t["term"] for t in snapshot.glossary],
        "relationship_count": len(snapshot.relationships),
        "example_query_count": len(snapshot.example_queries),
        "system_instruction_preview": snapshot.system_instruction[:500],
    }
