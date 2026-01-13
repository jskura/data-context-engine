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

class GeminiClient:
    """
    Client for Google Gemini API.

    Uses GCP Application Default Credentials.
    """

    def __init__(self, model: str, temperature: float = 0.1, max_tokens: int = 4096):
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self._client = None
        self._initialized = False

    async def initialize(self):
        """Initialize Gemini client using ADC."""
        try:
            import google.generativeai as genai

            # Configure with ADC (no API key needed)
            genai.configure()

            self._client = genai.GenerativeModel(
                model_name=self.model,
                generation_config={
                    "temperature": self.temperature,
                    "max_output_tokens": self.max_tokens,
                }
            )
            self._initialized = True
        except ImportError:
            print("Warning: google-generativeai not installed. Gemini features disabled.")
        except Exception as e:
            print(f"Warning: Failed to initialize Gemini: {e}")

    async def generate(self, prompt: str) -> tuple[str, int]:
        """
        Generate text from prompt.

        Returns:
            Tuple of (generated_text, token_count)
        """
        if not self._initialized or not self._client:
            # Return mock response
            return "[Gemini not initialized - mock response]", 100

        response = await self._client.generate_content_async(prompt)
        text = response.text
        tokens = response.usage_metadata.total_token_count if response.usage_metadata else len(text.split()) * 2

        return text, tokens

    async def chat(self, messages: list[dict]) -> tuple[str, int]:
        """
        Multi-turn chat.

        Args:
            messages: List of {"role": "user"|"assistant", "content": "..."}

        Returns:
            Tuple of (response_text, total_tokens)
        """
        if not self._initialized or not self._client:
            return "[Gemini not initialized - mock response]", 100

        chat = self._client.start_chat(history=[])
        total_tokens = 0

        for msg in messages:
            if msg["role"] == "user":
                response = await chat.send_message_async(msg["content"])
                if response.usage_metadata:
                    total_tokens += response.usage_metadata.total_token_count

        return response.text, total_tokens


def get_gemini_client() -> GeminiClient:
    """Get or create Gemini client."""
    global _gemini_client
    if _gemini_client is None:
        config = get_config()
        _gemini_client = GeminiClient(
            model=config.gemini.model,
            temperature=config.gemini.temperature,
            max_tokens=config.gemini.max_output_tokens
        )
    return _gemini_client


# =============================================================================
# BigQuery Client
# =============================================================================

class BigQueryClient:
    """
    Client for BigQuery dry-run validation.

    Uses GCP Application Default Credentials.
    """

    def __init__(self, project_id: str, location: str = "US"):
        self.project_id = project_id
        self.location = location
        self._client = None
        self._initialized = False

    async def initialize(self):
        """Initialize BigQuery client."""
        try:
            from google.cloud import bigquery

            self._client = bigquery.Client(
                project=self.project_id,
                location=self.location
            )
            self._initialized = True
        except ImportError:
            print("Warning: google-cloud-bigquery not installed. Validation disabled.")
        except Exception as e:
            print(f"Warning: Failed to initialize BigQuery client: {e}")

    def dry_run(self, sql: str) -> dict:
        """
        Perform dry-run query.

        Returns:
            Dict with estimated bytes and job config.
        """
        if not self._initialized or not self._client:
            return {
                "valid": True,
                "estimated_bytes": 0,
                "error": None,
                "mock": True
            }

        from google.cloud import bigquery

        job_config = bigquery.QueryJobConfig(dry_run=True, use_query_cache=False)

        try:
            query_job = self._client.query(sql, job_config=job_config)
            return {
                "valid": True,
                "estimated_bytes": query_job.total_bytes_processed,
                "error": None,
                "mock": False
            }
        except Exception as e:
            return {
                "valid": False,
                "estimated_bytes": 0,
                "error": str(e),
                "mock": False
            }


def get_bigquery_client() -> BigQueryClient:
    """Get or create BigQuery client."""
    global _bigquery_client
    if _bigquery_client is None:
        config = get_config()
        _bigquery_client = BigQueryClient(
            project_id=config.bigquery.project_id,
            location=config.bigquery.location
        )
    return _bigquery_client


# =============================================================================
# Session Manager
# =============================================================================

class SessionManager:
    """
    Manages conversation sessions and user profiles.

    Stores data in Neo4j behavioral graph.
    """

    def __init__(self, neo4j_config):
        self.neo4j_config = neo4j_config
        self._driver = None

    async def initialize(self):
        """Initialize Neo4j connection."""
        try:
            from neo4j import GraphDatabase

            self._driver = GraphDatabase.driver(
                self.neo4j_config.uri,
                auth=(self.neo4j_config.user, self.neo4j_config.password)
            )
        except Exception as e:
            print(f"Warning: Failed to initialize session manager: {e}")

    async def close(self):
        """Close Neo4j connection."""
        if self._driver:
            self._driver.close()

    async def get_session(self, session_id: str) -> dict:
        """Get session data."""
        # TODO: Query Neo4j
        return {
            "session_id": session_id,
            "queries": [],
            "tables_referenced": [],
            "filters_applied": {}
        }

    async def save_session(self, session_id: str, data: dict):
        """Save session data."""
        # TODO: Store in Neo4j
        pass

    async def get_user_profile(self, user_id: str) -> dict:
        """Get user profile."""
        # TODO: Query Neo4j
        return {
            "user_id": user_id,
            "preferred_tables": [],
            "default_filters": {},
            "sql_style": "readable"
        }


def get_session_manager() -> SessionManager:
    """Get or create session manager."""
    global _session_manager
    if _session_manager is None:
        config = get_config()
        _session_manager = SessionManager(config.neo4j)
    return _session_manager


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
# Lifecycle Management
# =============================================================================

async def initialize_all():
    """Initialize all service dependencies."""
    graph_client = get_graph_api_client()
    gemini_client = get_gemini_client()
    bq_client = get_bigquery_client()
    session_manager = get_session_manager()

    await graph_client.initialize()
    await gemini_client.initialize()
    await bq_client.initialize()
    await session_manager.initialize()


async def shutdown_all():
    """Shutdown all service dependencies."""
    global _graph_api_client, _session_manager

    if _graph_api_client:
        await _graph_api_client.close()

    if _session_manager:
        await _session_manager.close()
