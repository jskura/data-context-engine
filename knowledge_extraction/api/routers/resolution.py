"""
Resolution API Router.

Endpoint for triggering entity resolution to create SAME_AS relationships
between entities from different source systems (BigQuery, dbt, Dataplex, etc.).
"""

from typing import Optional

from fastapi import APIRouter, Depends, Query, HTTPException, status

from ..dependencies import get_storage
from ..storage_async import AsyncNeo4jAdapter


router = APIRouter(
    prefix="/resolution",
    tags=["resolution"],
    responses={
        400: {"description": "Invalid rule parameter"},
        500: {"description": "Internal server error"},
    },
)

VALID_RULES = {"all", "bigquery-dbt", "bigquery-dataplex"}


@router.post(
    "/run",
    summary="Run entity resolution",
    description=(
        "Trigger entity resolution to discover and create SAME_AS relationships "
        "between entities from different source systems."
    ),
)
async def run_resolution(
    rule: str = Query(
        default="all",
        description="Resolution rule to run: all, bigquery-dbt, or bigquery-dataplex",
    ),
    dry_run: bool = Query(
        default=False,
        description="If true, find matches but do not create relationships",
    ),
    storage: AsyncNeo4jAdapter = Depends(get_storage),
):
    """Run entity resolution and return a summary of matches found."""
    if rule not in VALID_RULES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid rule: {rule}. Must be one of: {sorted(VALID_RULES)}",
        )

    from ...resolution.rules.factory import create_default_engine
    from ...resolution.rules.bigquery_dbt import BigQueryDbtRule
    from ...resolution.rules.bigquery_dataplex import BigQueryDataplexRule

    if rule == "all":
        engine = create_default_engine(storage)
    elif rule == "bigquery-dbt":
        engine = BigQueryDbtRule().create_engine(storage)
    elif rule == "bigquery-dataplex":
        engine = BigQueryDataplexRule().create_engine(storage)

    result = await engine.resolve(dry_run=dry_run)

    return {
        "rule": rule,
        "dry_run": dry_run,
        **result.to_dict(),
    }
