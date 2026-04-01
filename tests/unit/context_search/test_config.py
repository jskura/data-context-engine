"""Tests for ContextSearchConfig."""

import os
from unittest.mock import patch

from knowledge_extraction.context_search.config import ContextSearchConfig


def test_default_config():
    config = ContextSearchConfig()
    assert config.model == "gemini-2.5-flash"
    assert config.timeout_seconds == 60.0
    assert config.temperature == 0.1
    assert config.max_tables == 10
    assert config.graph_api_base_url == "http://localhost:8000/api/v1"
    assert config.app_name == "context_search"
    assert config.agent_name == "context_search_agent"


def test_env_var_overrides():
    """Config reads env vars at class definition time (dataclass defaults).
    We need to reimport the module to pick up new env vars."""
    import importlib
    import knowledge_extraction.context_search.config as cfg_mod

    with patch.dict(os.environ, {
        "CONTEXT_SEARCH_MODEL": "gemini-2.5-pro",
        "CONTEXT_SEARCH_TIMEOUT": "90.0",
        "GRAPH_API_BASE_URL": "http://my-api:9000/api/v1",
    }):
        importlib.reload(cfg_mod)
        config = cfg_mod.ContextSearchConfig()
        assert config.model == "gemini-2.5-pro"
        assert config.timeout_seconds == 90.0
        assert config.graph_api_base_url == "http://my-api:9000/api/v1"

    # Reload back to defaults
    importlib.reload(cfg_mod)
