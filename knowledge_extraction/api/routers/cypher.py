"""Read-only Cypher query endpoint.

Allows executing arbitrary read-only Cypher queries against the knowledge graph.

Guardrails:
- Write clauses rejected (CREATE, DELETE, DETACH, DROP, MERGE, REMOVE, SET,
  FOREACH, LOAD CSV)
- All procedure calls rejected (``CALL db.*``, ``CALL dbms.*``, ``CALL apoc.*``,
  ...); ``CALL { ... }`` subqueries remain allowed
- Result size capped at MAX_ROWS: a final ``LIMIT`` larger than the cap is
  rejected, and a cap is appended when the query has no final ``LIMIT``
- Server-side query timeout of QUERY_TIMEOUT_SECONDS
"""

import re
import logging
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..dependencies import get_neo4j_adapter
from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/query", tags=["query"])

_WRITE_PATTERN = re.compile(
    r"\b(CREATE|DELETE|DETACH|DROP|MERGE|REMOVE|SET|FOREACH|LOAD\s+CSV)\b",
    re.IGNORECASE,
)

# Any procedure invocation: `CALL <name>`. `CALL {` (subquery) is allowed.
_PROCEDURE_PATTERN = re.compile(r"\bCALL\s+[A-Za-z]", re.IGNORECASE)

# A LIMIT clause at the very end of the query (the only place it caps the
# final result set). Numeric literal or parameter reference.
_FINAL_LIMIT_PATTERN = re.compile(r"\bLIMIT\s+(\d+|\$\w+)\s*$", re.IGNORECASE)

MAX_ROWS = 1000
QUERY_TIMEOUT_SECONDS = 10.0


class CypherRequest(BaseModel):
    query: str = Field(description="Cypher query string (read-only)")
    params: Dict[str, Any] = Field(default_factory=dict, description="Query parameters")


class CypherResponse(BaseModel):
    results: List[Dict[str, Any]]
    columns: List[str]
    row_count: int
    truncated: bool = False


def _validate_read_only(query: str) -> None:
    if _WRITE_PATTERN.search(query):
        raise HTTPException(
            status_code=400,
            detail="Write operations are not allowed. Only read queries (MATCH, RETURN, WITH, WHERE, ORDER BY, LIMIT) are permitted.",
        )
    if _PROCEDURE_PATTERN.search(query):
        raise HTTPException(
            status_code=400,
            detail="Procedure calls (CALL db.*, dbms.*, apoc.*, ...) are not allowed. CALL { ... } subqueries are permitted.",
        )


def _enforce_row_limit(query: str, params: Dict[str, Any]) -> str:
    """Cap the final result set at MAX_ROWS.

    A LIMIT anywhere except the end of the query (e.g. ``WITH a LIMIT 5``)
    does not bound the final result, so only a trailing LIMIT counts.
    """
    match = _FINAL_LIMIT_PATTERN.search(query)
    if not match:
        return f"{query} LIMIT {MAX_ROWS}"

    raw = match.group(1)
    limit_value = params.get(raw[1:]) if raw.startswith("$") else raw
    try:
        exceeds = int(limit_value) > MAX_ROWS
    except (TypeError, ValueError):
        exceeds = True
    if exceeds:
        raise HTTPException(
            status_code=400,
            detail=f"LIMIT must be a number no greater than {MAX_ROWS}.",
        )
    return query


@router.post("/cypher", response_model=CypherResponse)
def execute_cypher(
    request: CypherRequest,
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
):
    """Execute a read-only Cypher query against the knowledge graph."""
    _validate_read_only(request.query)

    query = request.query.rstrip().rstrip(";").rstrip()
    query = _enforce_row_limit(query, request.params)

    try:
        records = storage.query(query, request.params, timeout=QUERY_TIMEOUT_SECONDS)
    except Exception as e:
        logger.warning("Cypher query failed: %s", e)
        raise HTTPException(status_code=400, detail=f"Query failed: {e}")

    truncated = len(records) > MAX_ROWS
    results = records[:MAX_ROWS]
    columns = list(results[0].keys()) if results else []
    return CypherResponse(
        results=results,
        columns=columns,
        row_count=len(results),
        truncated=truncated,
    )
