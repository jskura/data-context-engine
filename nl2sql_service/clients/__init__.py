"""
NL2SQL Service Clients

External service clients for the NL2SQL pipeline.
"""

from .gemini_client import (
    GeminiClient,
    GeminiRole,
    ChatMessage,
    GenerationResult,
    MultiTurnResult,
    get_gemini_client,
    initialize_gemini,
)

from .bigquery_client import (
    BigQueryClient,
    DryRunResult,
    QueryResult,
    ExecutionStage,
    StageOperation,
    get_bigquery_client,
    initialize_bigquery,
)

__all__ = [
    # Gemini
    "GeminiClient",
    "GeminiRole",
    "ChatMessage",
    "GenerationResult",
    "MultiTurnResult",
    "get_gemini_client",
    "initialize_gemini",
    # BigQuery
    "BigQueryClient",
    "DryRunResult",
    "QueryResult",
    "ExecutionStage",
    "StageOperation",
    "get_bigquery_client",
    "initialize_bigquery",
]
