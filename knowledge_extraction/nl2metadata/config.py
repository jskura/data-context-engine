"""Configuration for the NL2Metadata agent."""

import os
from dataclasses import dataclass


@dataclass
class NL2MetadataConfig:
    model: str = os.environ.get("NL2METADATA_MODEL", "gemini-2.5-flash")
    timeout_seconds: float = float(os.environ.get("NL2METADATA_TIMEOUT", "60.0"))
    temperature: float = 0.1
    graph_api_base_url: str = os.environ.get(
        "GRAPH_API_BASE_URL", "http://localhost:8000/api/v1"
    )
    app_name: str = "nl2metadata"
    agent_name: str = "nl2metadata_agent"
