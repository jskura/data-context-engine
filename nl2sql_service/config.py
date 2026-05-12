"""
NL2SQL Service Configuration

Loads settings from environment variables with sensible defaults.
Uses GCP Application Default Credentials for Gemini and BigQuery.
"""

import os
from dataclasses import dataclass, field
from typing import Optional
from functools import lru_cache
from pathlib import Path

# Load .env file from project root
try:
    from dotenv import load_dotenv
    env_path = Path(__file__).parent.parent / ".env"
    if env_path.exists():
        load_dotenv(env_path)
except ImportError:
    pass  # dotenv not installed, rely on system environment


@dataclass
class GeminiConfig:
    """Google Gemini API configuration."""
    model: str = "gemini-2.5-flash"
    temperature: float = 0.1  # Low temperature for SQL precision
    max_output_tokens: int = 4096
    top_p: float = 0.95
    # Vertex AI settings
    project_id: str = ""
    location: str = "us-central1"
    # Multi-turn refinement settings
    enable_critique: bool = True
    max_refinement_rounds: int = 2


@dataclass
class BigQueryConfig:
    """BigQuery dry-run configuration."""
    project_id: str = ""
    location: str = "us-central1"
    timeout_seconds: int = 30


@dataclass
class Neo4jConfig:
    """Neo4j connection for behavioral graph storage."""
    uri: str = "bolt://localhost:7687"
    user: str = "neo4j"
    password: str = ""
    database: str = "neo4j"


@dataclass
class GraphAPIConfig:
    """Knowledge Graph API connection."""
    base_url: str = "http://localhost:8000"
    timeout_seconds: int = 30


@dataclass
class SessionConfig:
    """Session and memory settings."""
    session_timeout_hours: int = 24
    max_queries_per_session: int = 100
    max_clarification_rounds: int = 3


@dataclass
class NL2SQLConfig:
    """Main configuration for NL2SQL service."""
    # Service settings
    host: str = "0.0.0.0"
    port: int = 8001
    debug: bool = False

    # Component configs
    gemini: GeminiConfig = field(default_factory=GeminiConfig)
    bigquery: BigQueryConfig = field(default_factory=BigQueryConfig)
    neo4j: Neo4jConfig = field(default_factory=Neo4jConfig)
    graph_api: GraphAPIConfig = field(default_factory=GraphAPIConfig)
    session: SessionConfig = field(default_factory=SessionConfig)

    # Feature flags
    enable_clarifying_questions: bool = True
    enable_behavioral_learning: bool = True
    enable_user_profiles: bool = True
    enable_proactive_suggestions: bool = True

    # Confidence thresholds
    min_confidence_for_generation: float = 0.6
    min_confidence_for_suggestion: float = 0.4


@lru_cache()
def get_config() -> NL2SQLConfig:
    """
    Load configuration from environment variables.

    Uses GCP ADC for authentication (no API keys needed).
    """
    return NL2SQLConfig(
        host=os.getenv("NL2SQL_HOST", "0.0.0.0"),
        port=int(os.getenv("NL2SQL_PORT", "8001")),
        debug=os.getenv("NL2SQL_DEBUG", "false").lower() == "true",

        gemini=GeminiConfig(
            model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
            temperature=float(os.getenv("GEMINI_TEMPERATURE", "0.1")),
            max_output_tokens=int(os.getenv("GEMINI_MAX_TOKENS", "4096")),
            project_id=os.getenv("GOOGLE_CLOUD_PROJECT", os.getenv("GCP_PROJECT", os.getenv("GCP_PROJECT_ID", ""))),
            location=os.getenv("VERTEX_AI_LOCATION", "us-central1"),
        ),

        bigquery=BigQueryConfig(
            project_id=os.getenv("GOOGLE_CLOUD_PROJECT", os.getenv("GCP_PROJECT", "")),
            location=os.getenv("BIGQUERY_LOCATION", "us-central1"),
        ),

        neo4j=Neo4jConfig(
            uri=os.getenv("NEO4J_URI", "bolt://localhost:7687"),
            user=os.getenv("NEO4J_USER", "neo4j"),
            password=os.getenv("NEO4J_PASSWORD", "knowledge_graph_password"),
            database=os.getenv("NEO4J_DATABASE", "neo4j"),
        ),

        graph_api=GraphAPIConfig(
            base_url=os.getenv("GRAPH_API_URL", "http://localhost:8000"),
            timeout_seconds=int(os.getenv("GRAPH_API_TIMEOUT", "30")),
        ),

        session=SessionConfig(
            session_timeout_hours=int(os.getenv("SESSION_TIMEOUT_HOURS", "24")),
            max_clarification_rounds=int(os.getenv("MAX_CLARIFICATION_ROUNDS", "3")),
        ),

        enable_clarifying_questions=os.getenv("ENABLE_CLARIFICATIONS", "true").lower() == "true",
        enable_behavioral_learning=os.getenv("ENABLE_LEARNING", "true").lower() == "true",
        enable_user_profiles=os.getenv("ENABLE_PROFILES", "true").lower() == "true",
        enable_proactive_suggestions=os.getenv("ENABLE_SUGGESTIONS", "true").lower() == "true",

        min_confidence_for_generation=float(os.getenv("MIN_CONFIDENCE_GENERATE", "0.6")),
        min_confidence_for_suggestion=float(os.getenv("MIN_CONFIDENCE_SUGGEST", "0.4")),
    )
