"""
Configuration for the Graph Exploration API.

This module defines configuration settings loaded from environment variables
with sensible defaults for development.
"""

import os
from typing import List, Optional, Union
from pydantic_settings import BaseSettings
from pydantic import Field, field_validator


def _parse_list(v) -> List[str]:
    """Parse comma-separated string or list into List[str]."""
    if isinstance(v, str):
        return [s.strip() for s in v.split(',') if s.strip()]
    if isinstance(v, list):
        return v
    return []


class APIConfig(BaseSettings):
    """
    API configuration settings.

    Settings are loaded from environment variables with fallback to defaults.
    Prefix "API_" is used for all environment variables.

    Example:
        export API_HOST=0.0.0.0
        export API_PORT=8000
        export API_CORS_ORIGINS=http://localhost:3000,http://localhost:8080
    """

    # Server settings
    host: str = Field(
        default="0.0.0.0",
        description="API server host"
    )
    port: int = Field(
        default=8000,
        description="API server port"
    )
    reload: bool = Field(
        default=False,
        description="Enable auto-reload (development only)"
    )

    # API metadata
    title: str = Field(
        default="Knowledge Graph Exploration API",
        description="API title"
    )
    description: str = Field(
        default="REST API for exploring the knowledge graph",
        description="API description"
    )
    version: str = Field(
        default="1.0.0",
        description="API version"
    )

    # CORS settings — use Union[str, List[str]] so pydantic-settings
    # doesn't try to JSON-parse a plain comma-separated env var
    cors_origins: Union[str, List[str]] = Field(
        default=["http://localhost:5173", "http://localhost:3000"],
        description="Allowed CORS origins (comma-separated in env). Set API_CORS_ORIGINS for production."
    )
    cors_credentials: bool = Field(
        default=True,
        description="Allow credentials in CORS requests"
    )
    cors_methods: Union[str, List[str]] = Field(
        default=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        description="Allowed HTTP methods for CORS"
    )
    cors_headers: Union[str, List[str]] = Field(
        default=["Content-Type", "Authorization", "X-Request-ID", "X-User-Role"],
        description="Allowed headers for CORS"
    )

    @field_validator('cors_origins', 'cors_methods', 'cors_headers', mode='before')
    @classmethod
    def parse_comma_separated(cls, v):
        return _parse_list(v)

    # Environment
    environment: str = Field(
        default="development",
        description="Deployment environment (development, production). Controls docs visibility."
    )

    # Compression
    gzip_minimum_size: int = Field(
        default=1000,
        description="Minimum response size (bytes) for GZip compression"
    )

    # Neo4j settings (for connection)
    neo4j_uri: str = Field(
        default="bolt://localhost:7687",
        description="Neo4j connection URI"
    )
    neo4j_username: str = Field(
        default="neo4j",
        description="Neo4j username"
    )
    neo4j_password: str = Field(
        default="password",
        description="Neo4j password"
    )
    neo4j_database: str = Field(
        default="neo4j",
        description="Neo4j database name"
    )
    neo4j_max_pool_size: int = Field(
        default=50,
        description="Maximum Neo4j connection pool size"
    )
    neo4j_encrypted: bool = Field(
        default=False,
        description="Whether to use encrypted connection to Neo4j"
    )

    # Thread pool for async wrapper
    thread_pool_max_workers: Optional[int] = Field(
        default=None,  # None = min(32, os.cpu_count() + 4)
        description="Maximum threads for async wrapper (None = auto)"
    )

    # Logging
    log_level: str = Field(
        default="INFO",
        description="Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)"
    )

    @field_validator('cors_origins', 'cors_methods', 'cors_headers', mode='before')
    @classmethod
    def parse_comma_separated(cls, v):
        """Accept comma-separated strings or JSON arrays for list fields."""
        if isinstance(v, str):
            return [s.strip() for s in v.split(',') if s.strip()]
        return v

    class Config:
        env_prefix = "API_"
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False
        extra = "ignore"  # Ignore extra env vars not defined in the model


# Global config instance
config = APIConfig()
