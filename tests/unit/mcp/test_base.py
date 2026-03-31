"""
Tests for the shared GraphAPIClient (knowledge_extraction.mcp.base).

Covers:
- _clean_params: None removal from query dicts
- _handle_response: success parsing and error raising
- format_error: user-friendly error formatting
- GraphAPIClient: URL building, GET with retries
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from knowledge_extraction.mcp.base import (
    GraphAPIClient,
    GraphAPIError,
    format_error,
    _clean_params,
    _handle_response,
)


# -------------------------------------------------------------------
# _clean_params
# -------------------------------------------------------------------


class TestCleanParams:
    def test_removes_none_values(self):
        assert _clean_params({"a": 1, "b": None, "c": "x"}) == {"a": 1, "c": "x"}

    def test_none_input_returns_none(self):
        assert _clean_params(None) is None

    def test_empty_dict(self):
        assert _clean_params({}) == {}

    def test_all_none_values(self):
        assert _clean_params({"a": None, "b": None}) == {}

    def test_preserves_falsy_non_none(self):
        result = _clean_params({"a": 0, "b": "", "c": False, "d": None})
        assert result == {"a": 0, "b": "", "c": False}


# -------------------------------------------------------------------
# _handle_response
# -------------------------------------------------------------------


class TestHandleResponse:
    def _make_response(self, status_code: int, json_data=None, text=""):
        resp = MagicMock()
        resp.status_code = status_code
        resp.text = text
        if json_data is not None:
            resp.json.return_value = json_data
        else:
            resp.json.side_effect = Exception("no json")
        return resp

    def test_success_returns_json(self):
        resp = self._make_response(200, json_data={"entities": []})
        result = _handle_response(resp, "/api/v1/entities")
        assert result == {"entities": []}

    def test_204_returns_none(self):
        resp = self._make_response(204)
        assert _handle_response(resp, "/api/v1/feedback") is None

    def test_404_raises_graph_api_error(self):
        resp = self._make_response(404, json_data={"detail": "Not found"})
        with pytest.raises(GraphAPIError) as exc_info:
            _handle_response(resp, "/api/v1/entities/x")
        assert exc_info.value.status_code == 404
        assert "Not found" in exc_info.value.detail

    def test_500_with_no_json_uses_text(self):
        resp = self._make_response(500, json_data=None, text="Internal Server Error")
        resp.json.side_effect = Exception("parse fail")
        with pytest.raises(GraphAPIError) as exc_info:
            _handle_response(resp, "/api/v1/health")
        assert exc_info.value.status_code == 500
        assert "Internal Server Error" in exc_info.value.detail


# -------------------------------------------------------------------
# format_error
# -------------------------------------------------------------------


class TestFormatError:
    def test_graph_api_error(self):
        err = GraphAPIError(404, "Not found", "/api/v1/entities/x")
        formatted = format_error(err)
        assert "404" in formatted
        assert "Not found" in formatted

    def test_generic_exception(self):
        formatted = format_error(ValueError("bad value"))
        assert "Error:" in formatted
        assert "bad value" in formatted

    def test_graph_api_error_503(self):
        err = GraphAPIError(503, "Service unavailable", "/api/v1/statistics")
        formatted = format_error(err)
        assert "503" in formatted


# -------------------------------------------------------------------
# GraphAPIError
# -------------------------------------------------------------------


class TestGraphAPIError:
    def test_attributes(self):
        err = GraphAPIError(422, "Validation failed", "/api/v1/entities")
        assert err.status_code == 422
        assert err.detail == "Validation failed"
        assert err.endpoint == "/api/v1/entities"

    def test_str_representation(self):
        err = GraphAPIError(404, "Not found", "/api/v1/x")
        assert "404" in str(err)
        assert "/api/v1/x" in str(err)


# -------------------------------------------------------------------
# GraphAPIClient._url
# -------------------------------------------------------------------


class TestURLBuilding:
    def test_simple_path(self):
        client = GraphAPIClient()
        assert client._url("fast/search") == "/api/v1/fast/search"

    def test_leading_slash(self):
        client = GraphAPIClient()
        assert client._url("/fast/search") == "/api/v1/fast/search"

    def test_full_api_path_passthrough(self):
        client = GraphAPIClient()
        assert client._url("/api/v1/entities") == "/api/v1/entities"

    def test_nested_path(self):
        client = GraphAPIClient()
        assert client._url("glossary/terms/123") == "/api/v1/glossary/terms/123"


# -------------------------------------------------------------------
# GraphAPIClient.get (async)
# -------------------------------------------------------------------


class TestClientGet:
    @pytest.mark.asyncio
    async def test_get_success(self):
        client = GraphAPIClient()
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"data": "ok"}

        mock_http = AsyncMock()
        mock_http.get.return_value = mock_response
        mock_http.is_closed = False
        client._client = mock_http

        result = await client.get("statistics")
        assert result == {"data": "ok"}
        mock_http.get.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_retry_on_connect_error(self):
        import httpx

        client = GraphAPIClient(retries=1)
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"retried": True}

        mock_http = AsyncMock()
        mock_http.get.side_effect = [
            httpx.ConnectError("Connection refused"),
            mock_response,
        ]
        mock_http.is_closed = False
        client._client = mock_http

        with patch("knowledge_extraction.mcp.base._backoff", new_callable=AsyncMock):
            result = await client.get("statistics")
        assert result == {"retried": True}
        assert mock_http.get.call_count == 2

    @pytest.mark.asyncio
    async def test_get_exhausts_retries(self):
        import httpx

        client = GraphAPIClient(retries=1)
        mock_http = AsyncMock()
        mock_http.get.side_effect = httpx.ConnectError("refused")
        mock_http.is_closed = False
        client._client = mock_http

        with patch("knowledge_extraction.mcp.base._backoff", new_callable=AsyncMock):
            with pytest.raises(GraphAPIError) as exc_info:
                await client.get("statistics")
        assert exc_info.value.status_code == 503
        assert "unreachable" in exc_info.value.detail

    @pytest.mark.asyncio
    async def test_get_passes_params(self):
        client = GraphAPIClient()
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"results": []}

        mock_http = AsyncMock()
        mock_http.get.return_value = mock_response
        mock_http.is_closed = False
        client._client = mock_http

        await client.get("fast/search", params={"q": "revenue", "limit": 10})
        call_kwargs = mock_http.get.call_args
        assert call_kwargs.kwargs["params"] == {"q": "revenue", "limit": 10}


# -------------------------------------------------------------------
# GraphAPIClient.post (async)
# -------------------------------------------------------------------


class TestClientPost:
    @pytest.mark.asyncio
    async def test_post_success(self):
        client = GraphAPIClient()
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"context": "assembled"}

        mock_http = AsyncMock()
        mock_http.post.return_value = mock_response
        mock_http.is_closed = False
        client._client = mock_http

        result = await client.post("deep/context/generate", json_data={"question": "test"})
        assert result == {"context": "assembled"}
        mock_http.post.assert_called_once()

    @pytest.mark.asyncio
    async def test_post_retry_on_timeout(self):
        import httpx

        client = GraphAPIClient(retries=1)
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"ok": True}

        mock_http = AsyncMock()
        mock_http.post.side_effect = [
            httpx.TimeoutException("timed out"),
            mock_response,
        ]
        mock_http.is_closed = False
        client._client = mock_http

        with patch("knowledge_extraction.mcp.base._backoff", new_callable=AsyncMock):
            result = await client.post("deep/context/generate", json_data={"q": "test"})
        assert result == {"ok": True}
        assert mock_http.post.call_count == 2


# -------------------------------------------------------------------
# GraphAPIClient initialization
# -------------------------------------------------------------------


class TestClientInit:
    def test_default_base_url(self):
        client = GraphAPIClient()
        assert "localhost:8000" in client.base_url

    def test_custom_base_url(self):
        client = GraphAPIClient(base_url="http://graph:9000/")
        assert client.base_url == "http://graph:9000"

    def test_trailing_slash_stripped(self):
        client = GraphAPIClient(base_url="http://host:8000/")
        assert not client.base_url.endswith("/")

    def test_custom_timeout_and_retries(self):
        client = GraphAPIClient(timeout=60.0, retries=5)
        assert client.timeout == 60.0
        assert client.retries == 5
