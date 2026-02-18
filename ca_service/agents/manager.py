"""
Agent manager — orchestrates CA API agent lifecycle with
knowledge graph context enrichment.
"""

from __future__ import annotations

import logging
from typing import Optional

from ..clients.ca_client import CAClient
from ..context.builder import ContextBuilder, ContextSnapshot
from .store import AgentStore

logger = logging.getLogger(__name__)


class AgentManager:
    """Manages CA API agents enriched with knowledge graph context."""

    def __init__(
        self,
        ca_client: CAClient,
        context_builder: ContextBuilder,
        store: AgentStore,
    ):
        self.ca = ca_client
        self.builder = context_builder
        self.store = store

    async def create_agent(
        self,
        agent_id: str,
        description: str = "",
        role: Optional[str] = None,
        include_glossary: bool = True,
        include_relationships: bool = True,
        include_example_queries: bool = True,
    ) -> dict:
        """
        Create a CA API agent with knowledge graph context.

        1. Build context snapshot from the graph
        2. Convert to CA API Context object
        3. Create agent via CA API SDK
        4. Store metadata locally
        """
        # Build context from graph
        snapshot = await self.builder.build_snapshot(
            role=role,
            include_glossary=include_glossary,
            include_relationships=include_relationships,
            include_example_queries=include_example_queries,
        )

        # Convert to CA API format
        ca_context = self.builder.build_ca_context(snapshot)
        if ca_context is None:
            raise RuntimeError(
                "Failed to build CA API context. "
                "Is google-cloud-geminidataanalytics installed?"
            )

        # Create agent via CA API
        agent_info = self.ca.create_agent(
            agent_id=agent_id,
            context=ca_context,
            description=description or f"Knowledge graph enriched agent ({snapshot.stats.get('table_count', 0)} tables)",
        )

        # Store metadata
        self.store.upsert(
            agent_id=agent_id,
            resource_name=agent_info.resource_name,
            description=description,
            context_stats=snapshot.stats,
            config={
                "role": role,
                "include_glossary": include_glossary,
                "include_relationships": include_relationships,
                "include_example_queries": include_example_queries,
            },
        )

        return {
            "agent_id": agent_id,
            "resource_name": agent_info.resource_name,
            "description": description,
            "context_stats": snapshot.stats,
        }

    async def sync_agent(self, agent_id: str) -> dict:
        """Re-sync an agent's context from the current graph state."""
        stored = self.store.get(agent_id)
        if stored is None:
            raise ValueError(f"Agent '{agent_id}' not found in local store")

        config = stored.get("config", {})
        snapshot = await self.builder.build_snapshot(
            role=config.get("role"),
            include_glossary=config.get("include_glossary", True),
            include_relationships=config.get("include_relationships", True),
            include_example_queries=config.get("include_example_queries", True),
        )

        ca_context = self.builder.build_ca_context(snapshot)
        if ca_context is None:
            raise RuntimeError("Failed to build CA API context")

        success = self.ca.update_agent(
            agent_id=agent_id,
            context=ca_context,
            description=stored.get("description", ""),
        )

        if success:
            self.store.upsert(
                agent_id=agent_id,
                resource_name=stored["resource_name"],
                description=stored.get("description", ""),
                context_stats=snapshot.stats,
                config=config,
            )

        return {
            "agent_id": agent_id,
            "synced": success,
            "context_stats": snapshot.stats,
        }

    async def get_context_snapshot(
        self, agent_id: str
    ) -> Optional[ContextSnapshot]:
        """Get the current graph context for an agent (without updating it)."""
        stored = self.store.get(agent_id)
        if stored is None:
            return None
        config = stored.get("config", {})
        return await self.builder.build_snapshot(
            role=config.get("role"),
            include_glossary=config.get("include_glossary", True),
            include_relationships=config.get("include_relationships", True),
            include_example_queries=config.get("include_example_queries", True),
        )

    def delete_agent(self, agent_id: str) -> bool:
        """Delete agent from CA API and local store."""
        self.ca.delete_agent(agent_id)
        return self.store.delete(agent_id)

    def list_agents(self) -> list[dict]:
        return self.store.list_all()

    def get_agent(self, agent_id: str) -> Optional[dict]:
        return self.store.get(agent_id)
