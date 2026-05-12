"""Read-only Cypher query endpoint.

Allows executing arbitrary read-only Cypher queries against the knowledge graph.
Write operations (CREATE, DELETE, SET, MERGE, REMOVE, DROP, DETACH) are rejected.
"""

import re
import logging
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..dependencies import get_neo4j_adapter
from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/query", tags=["query"])

_WRITE_PATTERN = re.compile(
    r"\b(CREATE|DELETE|DETACH|DROP|MERGE|REMOVE|SET|CALL\s+db\.)\b",
    re.IGNORECASE,
)

MAX_ROWS = 1000
QUERY_TIMEOUT_MS = 10_000


class CypherRequest(BaseModel):
    query: str = Field(description="Cypher query string (read-only)")
    params: Dict[str, Any] = Field(default_factory=dict, description="Query parameters")


class CypherResponse(BaseModel):
    results: List[Dict[str, Any]]
    columns: List[str]
    row_count: int


def _validate_read_only(query: str) -> None:
    if _WRITE_PATTERN.search(query):
        raise HTTPException(
            status_code=400,
            detail="Write operations are not allowed. Only read queries (MATCH, RETURN, WITH, WHERE, ORDER BY, LIMIT) are permitted.",
        )


@router.post("/cypher", response_model=CypherResponse)
def execute_cypher(
    request: CypherRequest,
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
):
    """Execute a read-only Cypher query against the knowledge graph."""
    _validate_read_only(request.query)

    query = request.query.rstrip().rstrip(";")
    if not re.search(r"\bLIMIT\b", query, re.IGNORECASE):
        query += f" LIMIT {MAX_ROWS}"

    try:
        records = storage.query(query, request.params)
    except Exception as e:
        logger.warning("Cypher query failed: %s", e)
        raise HTTPException(status_code=400, detail=f"Query failed: {e}")

    columns = list(records[0].keys()) if records else []
    return CypherResponse(
        results=records[:MAX_ROWS],
        columns=columns,
        row_count=len(records),
    )
