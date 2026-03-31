"""
Shared GraphAPIClient for MCP servers.

All MCP servers communicate with the Graph API (port 8000) via HTTP,
not direct imports. This module provides the shared HTTP client with
error handling, retry logic, and structured error responses.
"""

import os
import time
from typing import Any, Dict, Optional

import httpx


# Graph API base URL — configurable via environment variable
GRAPH_API_BASE_URL = os.environ.get("GRAPH_API_BASE_URL", "http://localhost:8000")
API_V1_PREFIX = "/api/v1"

# Default timeout and retry settings
DEFAULT_TIMEOUT = 30.0
DEFAULT_RETRIES = 2


class GraphAPIError(Exception):
    """Error from the Graph API."""

    def __init__(self, status_code: int, detail: str, endpoint: str):
        self.status_code = status_code
        self.detail = detail
        self.endpoint = endpoint
        super().__init__(f"Graph API error {status_code} on {endpoint}: {detail}")


class GraphAPIClient:
    """
    HTTP client for the Graph Exploration API.

    Provides methods for GET/POST requests with retry logic,
    structured error handling, and consistent URL construction.
    """

    def __init__(
        self,
        base_url: Optional[str] = None,
        timeout: float = DEFAULT_TIMEOUT,
        retries: int = DEFAULT_RETRIES,
    ):
        self.base_url = (base_url or GRAPH_API_BASE_URL).rstrip("/")
        self.timeout = timeout
        self.retries = retries
        self._client: Optional[httpx.AsyncClient] = None

    async def _get_client(self) -> httpx.AsyncClient:
        """Lazy-init the async HTTP client."""
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                timeout=self.timeout,
                headers={"Accept": "application/json"},
                follow_redirects=True,
            )
        return self._client

    async def close(self):
        """Close the HTTP client."""
        if self._client and not self._client.is_closed:
            await self._client.aclose()
            self._client = None

    def _url(self, path: str) -> str:
        """Build full API path."""
        if path.startswith("/api/"):
            return path
        return f"{API_V1_PREFIX}/{path.lstrip('/')}"

    async def get(
        self,
        path: str,
        params: Optional[Dict[str, Any]] = None,
    ) -> Any:
        """
        GET request to the Graph API.

        Args:
            path: API path (e.g., "entities/123" or "fast/search")
            params: Query parameters

        Returns:
            Parsed JSON response

        Raises:
            GraphAPIError: On non-2xx responses
        """
        clean_params = _clean_params(params)
        url = self._url(path)
        client = await self._get_client()

        last_error = None
        for attempt in range(self.retries + 1):
            try:
                response = await client.get(url, params=clean_params)
                return _handle_response(response, url)
            except httpx.ConnectError as e:
                last_error = e
                if attempt < self.retries:
                    await _backoff(attempt)
                continue
            except httpx.TimeoutException as e:
                last_error = e
                if attempt < self.retries:
                    await _backoff(attempt)
                continue

        raise GraphAPIError(
            status_code=503,
            detail=f"Graph API unreachable after {self.retries + 1} attempts: {last_error}",
            endpoint=url,
        )

    async def post(
        self,
        path: str,
        json_data: Optional[Dict[str, Any]] = None,
        params: Optional[Dict[str, Any]] = None,
    ) -> Any:
        """
        POST request to the Graph API.

        Args:
            path: API path
            json_data: JSON body
            params: Query parameters

        Returns:
            Parsed JSON response

        Raises:
            GraphAPIError: On non-2xx responses
        """
        clean_params = _clean_params(params)
        url = self._url(path)
        client = await self._get_client()

        last_error = None
        for attempt in range(self.retries + 1):
            try:
                response = await client.post(url, json=json_data, params=clean_params)
                return _handle_response(response, url)
            except httpx.ConnectError as e:
                last_error = e
                if attempt < self.retries:
                    await _backoff(attempt)
                continue
            except httpx.TimeoutException as e:
                last_error = e
                if attempt < self.retries:
                    await _backoff(attempt)
                continue

        raise GraphAPIError(
            status_code=503,
            detail=f"Graph API unreachable after {self.retries + 1} attempts: {last_error}",
            endpoint=url,
        )


def _clean_params(params: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Remove None values from query parameters."""
    if params is None:
        return None
    return {k: v for k, v in params.items() if v is not None}


def _handle_response(response: httpx.Response, endpoint: str) -> Any:
    """Parse response, raising GraphAPIError on non-2xx status."""
    if response.status_code >= 400:
        try:
            detail = response.json().get("detail", response.text)
        except Exception:
            detail = response.text
        raise GraphAPIError(
            status_code=response.status_code,
            detail=str(detail),
            endpoint=endpoint,
        )
    if response.status_code == 204:
        return None
    return response.json()


async def _backoff(attempt: int):
    """Exponential backoff between retries."""
    import asyncio
    wait = min(2 ** attempt * 0.5, 5.0)
    await asyncio.sleep(wait)


def format_error(e: Exception) -> str:
    """Format an exception into a user-friendly error string for MCP tool responses."""
    if isinstance(e, GraphAPIError):
        return f"Error ({e.status_code}): {e.detail}"
    return f"Error: {e}"
