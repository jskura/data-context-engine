"""
CA Context Service Configuration.

Loads settings from environment variables with sensible defaults.
Uses GCP Application Default Credentials for CA API and BigQuery.
"""

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

try:
    from dotenv import load_dotenv
    env_path = Path(__file__).parent.parent / ".env"
    if env_path.exists():
        load_dotenv(env_path)
except ImportError:
    pass


@dataclass
class GCPConfig:
    """Google Cloud project settings."""
    project_id: str = ""
    location: str = "us-central1"


@dataclass
class CAAPIConfig:
    """Conversational Analytics API settings."""
    location: str = "global"
    default_agent_id: str = "saas-analytics"
    request_timeout: int = 300


@dataclass
class BigQueryConfig:
    """BigQuery target dataset settings."""
    project_id: str = ""
    datasets: list[str] = field(default_factory=lambda: ["analytics"])
    location: str = "us-central1"


@dataclass
class GraphAPIConfig:
    """Knowledge Graph API connection."""
    base_url: str = "http://localhost:8000"
    timeout_seconds: int = 30


@dataclass
class CAServiceConfig:
    """Main configuration for CA Context Service."""
    host: str = "0.0.0.0"
    port: int = 8002
    debug: bool = False

    gcp: GCPConfig = field(default_factory=GCPConfig)
    ca_api: CAAPIConfig = field(default_factory=CAAPIConfig)
    bigquery: BigQueryConfig = field(default_factory=BigQueryConfig)
    graph_api: GraphAPIConfig = field(default_factory=GraphAPIConfig)

    # Agent store path (local JSON file for agent metadata)
    agent_store_path: str = ""


@lru_cache()
def get_config() -> CAServiceConfig:
    """Load configuration from environment variables."""
    project_root = Path(__file__).parent.parent
    gcp_project = os.getenv(
        "GOOGLE_CLOUD_PROJECT",
        os.getenv("GCP_PROJECT", "jsk-dataplex-demo-380508"),
    )
    datasets_str = os.getenv("BQ_DATASETS", "analytics")
    datasets = [d.strip() for d in datasets_str.split(",") if d.strip()]

    return CAServiceConfig(
        host=os.getenv("CACS_HOST", "0.0.0.0"),
        port=int(os.getenv("CACS_PORT", "8002")),
        debug=os.getenv("CACS_DEBUG", "false").lower() == "true",
        gcp=GCPConfig(
            project_id=gcp_project,
            location=os.getenv("VERTEX_AI_LOCATION", "us-central1"),
        ),
        ca_api=CAAPIConfig(
            location=os.getenv("CA_API_LOCATION", "global"),
            default_agent_id=os.getenv("CA_API_DEFAULT_AGENT_ID", "saas-analytics"),
            request_timeout=int(os.getenv("CA_API_TIMEOUT", "300")),
        ),
        bigquery=BigQueryConfig(
            project_id=gcp_project,
            datasets=datasets,
            location=os.getenv("BIGQUERY_LOCATION", "us-central1"),
        ),
        graph_api=GraphAPIConfig(
            base_url=os.getenv("GRAPH_API_URL", "http://localhost:8000"),
            timeout_seconds=int(os.getenv("GRAPH_API_TIMEOUT", "30")),
        ),
        agent_store_path=os.getenv(
            "CACS_AGENT_STORE",
            str(project_root / "data" / "ca_agents.json"),
        ),
    )
