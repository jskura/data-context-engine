"""
Graph API client for the CA Context Service.

Fetches entity metadata, glossary terms, relationships, and context
packages from the Knowledge Graph API (port 8000).
"""

from typing import Optional

import httpx


class GraphAPIClient:
    """HTTP client for the Knowledge Graph API."""

    def __init__(self, base_url: str, timeout: int = 30):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._client: Optional[httpx.AsyncClient] = None

    async def initialize(self):
        self._client = httpx.AsyncClient(
            base_url=self.base_url, timeout=self.timeout
        )

    async def close(self):
        if self._client:
            await self._client.aclose()

    @property
    def client(self) -> httpx.AsyncClient:
        if self._client is None:
            raise RuntimeError("GraphAPIClient not initialized. Call initialize() first.")
        return self._client

    # ------------------------------------------------------------------
    # Entity queries
    # ------------------------------------------------------------------

    async def search_entities(
        self,
        query: str = "",
        entity_types: Optional[list[str]] = None,
        limit: int = 100,
    ) -> dict:
        params: dict = {"limit": limit}
        if query:
            params["q"] = query
        if entity_types:
            params["types"] = ",".join(entity_types)
        resp = await self.client.get("/api/v1/search", params=params)
        resp.raise_for_status()
        return resp.json()

    async def fast_search(
        self,
        query: str = "",
        entity_type: Optional[str] = None,
        limit: int = 200,
    ) -> dict:
        """Use the fast/search endpoint (flattened results)."""
        params: dict = {"q": query, "limit": limit}
        if entity_type:
            params["entity_type"] = entity_type
        resp = await self.client.get("/api/v1/fast/search", params=params)
        resp.raise_for_status()
        return resp.json()

    async def get_entity(self, entity_id: str) -> dict:
        resp = await self.client.get(f"/api/v1/entities/{entity_id}")
        resp.raise_for_status()
        return resp.json()

    async def get_entity_relationships(self, entity_id: str) -> list[dict]:
        resp = await self.client.get(f"/api/v1/entities/{entity_id}/relationships")
        resp.raise_for_status()
        return resp.json()

    # ------------------------------------------------------------------
    # Glossary
    # ------------------------------------------------------------------

    async def lookup_term(self, term: str) -> dict:
        resp = await self.client.post(
            "/api/v1/context/terms/lookup", json={"term": term}
        )
        resp.raise_for_status()
        return resp.json()

    async def list_glossary_terms(self) -> list[dict]:
        """Fetch all glossary/business terms from the graph."""
        resp = await self.client.get(
            "/api/v1/fast/search",
            params={"entity_type": "glossary_term", "limit": 500},
        )
        resp.raise_for_status()
        data = resp.json()
        return data.get("results", [])

    # ------------------------------------------------------------------
    # Context assembly
    # ------------------------------------------------------------------

    async def generate_context(
        self,
        question: str,
        user_role: Optional[str] = None,
        components: Optional[dict] = None,
    ) -> dict:
        payload: dict = {"question": question}
        if user_role:
            payload["user_role"] = user_role
        if components:
            payload["components"] = components
        resp = await self.client.post(
            "/api/v1/deep/context/generate", json=payload
        )
        resp.raise_for_status()
        return resp.json()

    # ------------------------------------------------------------------
    # Export (for relationships)
    # ------------------------------------------------------------------

    async def export_cytoscape(self, entity_ids: Optional[list[str]] = None) -> dict:
        params = {}
        if entity_ids:
            params["entity_ids"] = ",".join(entity_ids)
        resp = await self.client.get("/api/v1/export/cytoscape", params=params)
        resp.raise_for_status()
        return resp.json()

    # ------------------------------------------------------------------
    # Health
    # ------------------------------------------------------------------

    async def health_check(self) -> dict:
        try:
            resp = await self.client.get("/health", timeout=5)
            resp.raise_for_status()
            return resp.json()
        except Exception as e:
            return {"status": "unreachable", "error": str(e)}
