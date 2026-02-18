"""
CA Context Service dependency injection.

Singleton pattern for expensive resources (API clients, context builder).
"""

from typing import Optional

from ..config import get_config
from ..clients.graph_client import GraphAPIClient
from ..clients.ca_client import CAClient
from ..context.builder import ContextBuilder
from ..agents.manager import AgentManager
from ..agents.store import AgentStore

_graph_client: Optional[GraphAPIClient] = None
_ca_client: Optional[CAClient] = None
_context_builder: Optional[ContextBuilder] = None
_agent_manager: Optional[AgentManager] = None
_agent_store: Optional[AgentStore] = None


def get_graph_client() -> GraphAPIClient:
    global _graph_client
    if _graph_client is None:
        config = get_config()
        _graph_client = GraphAPIClient(
            base_url=config.graph_api.base_url,
            timeout=config.graph_api.timeout_seconds,
        )
    return _graph_client


def get_ca_client() -> CAClient:
    global _ca_client
    if _ca_client is None:
        config = get_config()
        _ca_client = CAClient(
            project=config.gcp.project_id,
            location=config.ca_api.location,
            timeout=config.ca_api.request_timeout,
        )
    return _ca_client


def get_agent_store() -> AgentStore:
    global _agent_store
    if _agent_store is None:
        config = get_config()
        _agent_store = AgentStore(config.agent_store_path)
    return _agent_store


def get_context_builder() -> ContextBuilder:
    global _context_builder
    if _context_builder is None:
        config = get_config()
        _context_builder = ContextBuilder(
            graph_client=get_graph_client(),
            bq_project=config.bigquery.project_id,
            bq_datasets=config.bigquery.datasets,
        )
    return _context_builder


def get_agent_manager() -> AgentManager:
    global _agent_manager
    if _agent_manager is None:
        _agent_manager = AgentManager(
            ca_client=get_ca_client(),
            context_builder=get_context_builder(),
            store=get_agent_store(),
        )
    return _agent_manager


async def initialize_all():
    """Initialize all service dependencies."""
    graph = get_graph_client()
    await graph.initialize()

    ca = get_ca_client()
    ca.initialize()

    # Ensure agent store directory exists
    store = get_agent_store()
    store.load()


async def shutdown_all():
    """Shutdown all service dependencies."""
    global _graph_client
    if _graph_client:
        await _graph_client.close()
