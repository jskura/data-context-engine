"""
NL2SQL API Dependencies

Dependency injection for service components.
Uses singleton pattern for expensive resources.
"""

from typing import Optional
from functools import lru_cache

from ..config import get_config, NL2SQLConfig


# =============================================================================
# Singleton Instances
# =============================================================================

_graph_api_client: Optional["GraphAPIClient"] = None
_gemini_client: Optional["GeminiClient"] = None
_bigquery_client: Optional["BigQueryClient"] = None
_session_manager: Optional["SessionManager"] = None
_concept_extractor: Optional["ConceptExtractor"] = None
_neo4j_adapter: Optional["Neo4jAdapter"] = None
_behavioral_store: Optional["BehavioralStore"] = None


# =============================================================================
# Graph API Client
# =============================================================================

class GraphAPIClient:
    """
    Client for calling the Knowledge Graph API.

    Wraps HTTP calls to the existing graph exploration API.
    """

    def __init__(self, base_url: str, timeout: int = 30):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._client = None
        self._reasoning_enabled = True

    async def initialize(self):
        """Initialize async HTTP client."""
        import httpx
        self._client = httpx.AsyncClient(
            base_url=self.base_url,
            timeout=self.timeout
        )

    async def close(self):
        """Close HTTP client."""
        if self._client:
            await self._client.aclose()

    async def search_entities(self, query: str, entity_types: list = None, limit: int = 10) -> dict:
        """Search for entities in the graph."""
        params = {"q": query, "limit": limit}
        if entity_types:
            params["types"] = ",".join(entity_types)

        response = await self._client.get("/api/v1/search", params=params)
        response.raise_for_status()
        return response.json()

    async def fast_search(self, query: str, user_role: str = None, limit: int = 10) -> dict:
        """
        Hybrid entity search via /fast/search.

        Uses HybridEntryPointSearch: glossary matching + direct name matching
        + usage-history scoring + role-based boosting — all in <200 ms.

        Returns the full response dict including 'results' list and
        'needs_disambiguation' bool computed by the Graph API merger.
        """
        await self._ensure_client()
        params: dict = {"q": query, "limit": limit}
        if user_role:
            params["user_role"] = user_role
        try:
            response = await self._client.get("/api/v1/fast/search", params=params)
            response.raise_for_status()
            return response.json()
        except Exception:
            return {"results": [], "needs_disambiguation": False, "total_found": 0}

    async def similarity_search(self, text: str, limit: int = 5) -> dict:
        """
        Embedding-based semantic similarity search via /similarity/search.

        Requires DualEmbeddingEngine on the Graph API side; gracefully
        returns empty results if embeddings are unavailable.
        """
        await self._ensure_client()
        try:
            response = await self._client.post(
                "/api/v1/similarity/search",
                json={"query": text, "limit": limit},
            )
            response.raise_for_status()
            return response.json()
        except Exception:
            return {"results": [], "total_found": 0}

    async def get_entity(self, entity_id: str) -> dict:
        """Get entity by ID."""
        response = await self._client.get(f"/api/v1/entities/{entity_id}")
        response.raise_for_status()
        return response.json()

    async def get_lineage(self, entity_id: str, direction: str = "upstream", depth: int = 3) -> dict:
        """Get entity lineage."""
        response = await self._client.get(
            f"/api/v1/lineage/{entity_id}/{direction}",
            params={"depth": depth}
        )
        response.raise_for_status()
        return response.json()

    async def lookup_term(self, term: str) -> dict:
        """Look up a business term in the glossary."""
        response = await self._client.post(
            "/api/v1/context/terms/lookup",
            json={"term": term}
        )
        response.raise_for_status()
        return response.json()

    async def _ensure_client(self) -> None:
        """Lazily initialize the HTTP client if not already done."""
        if self._client is None:
            await self.initialize()

    async def generate_context(
        self,
        question: str,
        user_id: str = None,
        user_role: str = None,
        user_department: str = None,
        components: dict = None,
    ) -> dict:
        """
        Call the Graph API context generation endpoint.

        Calls POST /api/v1/deep/context/generate which runs the full
        7-step context pipeline: concept extraction, glossary matching,
        semantic discovery, metric resolution, table discovery, join
        inference, column pruning, subgraph extraction, and packaging.

        When ``components`` is provided, the response includes a
        ``projected`` section with layer-resolved tables and joins.

        Returns:
            Full context package dict including prompt_context string.
        """
        await self._ensure_client()
        payload = {"question": question}
        if user_id:
            payload["user_id"] = user_id
        if user_role:
            payload["user_role"] = user_role
        if user_department:
            payload["user_department"] = user_department
        if components:
            payload["components"] = components

        response = await self._client.post(
            "/api/v1/deep/context/generate",
            json=payload,
        )
        response.raise_for_status()
        return response.json()

    async def context_search(
        self,
        question: str,
        user_role: str = None,
        max_tables: int = 10,
        timeout: float = 60.0,
    ) -> dict:
        """
        Call the Context Search (Super Search) agent endpoint.

        Calls POST /api/v1/deep/context-search which runs an ADK agent
        that dynamically queries graph primitives to find relevant tables,
        joins, columns, concepts, and example queries.

        Returns:
            ContextSearchResponse dict with 'success', 'result', 'processing_time_ms'.
        """
        await self._ensure_client()
        payload = {"question": question, "max_tables": max_tables}
        if user_role:
            payload["user_role"] = user_role
        if timeout:
            payload["timeout"] = timeout

        response = await self._client.post(
            "/api/v1/deep/context-search",
            json=payload,
            timeout=max(timeout + 10, self.timeout),  # Give HTTP client extra buffer
        )
        response.raise_for_status()
        return response.json()

    async def emit_reasoning_events(self, events: list[dict]) -> None:
        """Fire-and-forget: emit reasoning events to the Graph API."""
        if not self._reasoning_enabled or not events:
            return
        import httpx
        try:
            async with httpx.AsyncClient(
                base_url=self.base_url, timeout=2.0
            ) as client:
                await client.post(
                    "/api/v1/reasoning/events",
                    json={"events": events},
                )
        except httpx.TimeoutException:
            pass  # Fire and forget
        except Exception:
            pass  # Fire and forget

    async def create_query_record(self, data: dict) -> dict:
        """Create a QueryRecord via Graph API. Fire-and-forget safe."""
        import httpx
        try:
            async with httpx.AsyncClient(base_url=self.base_url, timeout=5.0) as client:
                resp = await client.post("/api/v1/learning/query-records", json=data)
                resp.raise_for_status()
                return resp.json()
        except Exception:
            return {}

    async def update_query_record_outcome(
        self, request_id: str, outcome: str, corrected_sql: str = None, score: int = None
    ) -> dict:
        """Update QueryRecord outcome. Looks up by request_id first."""
        import httpx
        try:
            async with httpx.AsyncClient(base_url=self.base_url, timeout=5.0) as client:
                resp = await client.get("/api/v1/learning/query-records", params={"request_id": request_id})
                if resp.status_code != 200:
                    return {}
                records = resp.json()
                if not records:
                    return {}
                qr_id = records[0]["query_record_id"]
                payload = {"outcome": outcome}
                if corrected_sql:
                    payload["corrected_sql"] = corrected_sql
                if score is not None:
                    payload["score"] = score
                resp = await client.patch(f"/api/v1/learning/query-records/{qr_id}/outcome", json=payload)
                resp.raise_for_status()
                return resp.json()
        except Exception:
            return {}


def get_graph_api_client() -> GraphAPIClient:
    """Get or create Graph API client."""
    global _graph_api_client
    if _graph_api_client is None:
        config = get_config()
        _graph_api_client = GraphAPIClient(
            base_url=config.graph_api.base_url,
            timeout=config.graph_api.timeout_seconds
        )
    return _graph_api_client


# =============================================================================
# Gemini Client
# =============================================================================

# Import the full-featured Gemini client from clients module
from ..clients.gemini_client import (
    GeminiClient,
    get_gemini_client,
    initialize_gemini,
    GenerationResult,
    MultiTurnResult,
    ChatMessage,
    GeminiRole,
)


# =============================================================================
# BigQuery Client
# =============================================================================

# Import the full-featured BigQuery client from clients module
from ..clients.bigquery_client import (
    BigQueryClient,
    get_bigquery_client,
    initialize_bigquery,
    DryRunResult,
    ExecutionStage,
    StageOperation,
)


# =============================================================================
# Session Manager
# =============================================================================

# Import the full-featured session manager from memory module
from ..memory.session_manager import (
    SessionManager,
    SessionContext,
    UserProfile,
    QueryRecord,
    FeedbackType,
    get_session_manager,
    initialize_session_manager,
)


# =============================================================================
# Concept Extractor
# =============================================================================

class ConceptExtractor:
    """
    Extracts business concepts from natural language.

    Combines pattern matching with Gemini enhancement.
    """

    def __init__(self, gemini_client: Optional[GeminiClient] = None):
        self.gemini_client = gemini_client

    async def extract(self, question: str) -> list[dict]:
        """
        Extract concepts from question.

        Returns:
            List of concepts with text, type, and confidence.
        """
        # TODO: Implement enhanced extraction
        return []


def get_concept_extractor() -> ConceptExtractor:
    """Get or create concept extractor."""
    global _concept_extractor
    if _concept_extractor is None:
        gemini = get_gemini_client()
        _concept_extractor = ConceptExtractor(gemini)
    return _concept_extractor


# =============================================================================
# Neo4j Adapter & Behavioral Store (Phase 16.6)
# =============================================================================

from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
from knowledge_extraction.core.storage_adapter import StorageConfig
from ..memory.behavioral_store import BehavioralStore


class _AsyncNeo4jAdapterWrapper:
    """
    Thin async wrapper around the sync Neo4jAdapter.

    The NL2SQL GraphTraverser calls `await storage.execute_query(...)`.
    Neo4jAdapter.execute_query() is synchronous, so we run it in the
    default thread-pool executor to avoid blocking the event loop.
    """

    def __init__(self, adapter: Neo4jAdapter):
        self._adapter = adapter

    async def execute_query(self, query: str, params: dict = None):
        import asyncio
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            None, self._adapter.execute_query, query, params or {}
        )

    # Forward attribute access so traverser can use any other methods
    def __getattr__(self, name):
        return getattr(self._adapter, name)


def get_neo4j_adapter():
    """Get or create Neo4j adapter (async-wrapped for the NL2SQL traverser)."""
    global _neo4j_adapter
    if _neo4j_adapter is None:
        config = get_config()
        storage_config = StorageConfig(
            uri=config.neo4j.uri,
            username=config.neo4j.user,
            password=config.neo4j.password,
            database=config.neo4j.database if hasattr(config.neo4j, 'database') else "neo4j",
            encrypted=False,  # local Docker Neo4j has no TLS
        )
        sync_adapter = Neo4jAdapter(config=storage_config)
        sync_adapter.connect()
        _neo4j_adapter = _AsyncNeo4jAdapterWrapper(sync_adapter)
    return _neo4j_adapter


def get_behavioral_store() -> BehavioralStore:
    """Get or create behavioral store."""
    global _behavioral_store
    if _behavioral_store is None:
        neo4j = get_neo4j_adapter()
        _behavioral_store = BehavioralStore(neo4j)
    return _behavioral_store


# =============================================================================
# Lifecycle Management
# =============================================================================

async def initialize_all():
    """Initialize all service dependencies."""
    graph_client = get_graph_api_client()

    await graph_client.initialize()
    await initialize_gemini()  # Use the dedicated initialization function
    await initialize_bigquery()  # Use the dedicated initialization function
    await initialize_session_manager()  # Use the dedicated initialization function


async def shutdown_all():
    """Shutdown all service dependencies."""
    global _graph_api_client

    if _graph_api_client:
        await _graph_api_client.close()

    # Close session manager
    session_manager = get_session_manager()
    if session_manager:
        await session_manager.close()
