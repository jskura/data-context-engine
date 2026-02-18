"""Conversation management router."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..dependencies import get_ca_client

router = APIRouter(prefix="/conversations", tags=["conversations"])


class CreateConversationRequest(BaseModel):
    conversation_id: str = Field(..., description="Unique conversation ID")
    agent_id: str = Field(..., description="Agent to associate with")


@router.post("")
async def create_conversation(req: CreateConversationRequest):
    """Create a persistent conversation."""
    ca = get_ca_client()
    try:
        name = ca.create_conversation(req.conversation_id, req.agent_id)
        return {"conversation_id": req.conversation_id, "resource_name": name}
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("")
async def list_conversations():
    """List all conversations."""
    ca = get_ca_client()
    return {"conversations": ca.list_conversations()}


@router.get("/{conversation_id}")
async def get_conversation(conversation_id: str):
    """Get conversation details."""
    ca = get_ca_client()
    conv = ca.get_conversation(conversation_id)
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return conv


@router.get("/{conversation_id}/messages")
async def list_messages(conversation_id: str):
    """List messages in a conversation."""
    ca = get_ca_client()
    return {"messages": ca.list_messages(conversation_id)}


@router.delete("/{conversation_id}")
async def delete_conversation(conversation_id: str):
    """Delete a conversation."""
    ca = get_ca_client()
    deleted = ca.delete_conversation(conversation_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return {"deleted": True}
