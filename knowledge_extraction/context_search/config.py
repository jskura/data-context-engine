"""Configuration for the Context Search agent."""

import os
from dataclasses import dataclass


@dataclass
class ContextSearchConfig:
    model: str = os.environ.get("CONTEXT_SEARCH_MODEL", "gemini-2.5-flash")
    max_tool_calls: int = 25
    timeout_seconds: float = float(os.environ.get("CONTEXT_SEARCH_TIMEOUT", "60.0"))
    temperature: float = 0.1
    max_tables: int = 10
    min_confidence: float = 0.3
    graph_api_base_url: str = os.environ.get(
        "GRAPH_API_BASE_URL", "http://localhost:8000/api/v1"
    )
    app_name: str = "context_search"
    agent_name: str = "context_search_agent"
