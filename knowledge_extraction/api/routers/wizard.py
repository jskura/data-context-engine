"""
Wizard API Router.

Endpoints for the Graph-Powered Metadata Wizard: description
generation, draft review, publishing, and coverage statistics.

All 13 endpoints under ``/api/v1/wizard/``.

Part of Phase 25: Graph-Powered Metadata Wizard.
"""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from ..dependencies import get_wizard_service
from ...wizard.models import (
    BatchGenerationRequest,
    ContextBreakdown,
    DatasetCoverage,
    DraftStatus,
    DraftStatusMap,
    DraftSummary,
    DraftVersion,
    EditRequest,
    GenerationRequest,
    PublishRequest,
    PublishResult,
    PublishTarget,
    RegenerateRequest,
    RejectRequest,
    WizardActivity,
    WizardJob,
    WizardStats,
)
from ...wizard.service import WizardService


router = APIRouter(
    prefix="/wizard",
    tags=["wizard"],
    responses={
        400: {"description": "Invalid request"},
        404: {"description": "Entity or draft not found"},
        500: {"description": "Internal server error"},
    },
)


# ---------------------------------------------------------------------------
# 1. POST /generate  -- Start async generation job
# ---------------------------------------------------------------------------


@router.post(
    "/generate",
    response_model=WizardJob,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Start description generation",
    description=(
        "Start an async job to generate draft descriptions for a "
        "table and its columns. Returns immediately with a job_id "
        "that can be polled via GET /jobs/{job_id}."
    ),
)
async def start_generation(
    request: GenerationRequest,
    service: WizardService = Depends(get_wizard_service),
) -> WizardJob:
    """Start async generation job. Returns immediately with job_id."""
    # Validate entity exists
    entity = service.context_assembler.storage.query(
        "MATCH (e:Entity {id: $id}) RETURN e.entity_type AS entity_type",
        {"id": request.entity_id},
    )
    if not entity:
        raise HTTPException(
            status_code=404,
            detail=f"Entity not found: {request.entity_id}",
        )

    entity_type = entity[0]["entity_type"]
    if entity_type not in ("table", "view", "dbt_model"):
        raise HTTPException(
            status_code=400,
            detail=(
                f"Entity type '{entity_type}' not supported for "
                f"generation. Must be table, view, or dbt_model."
            ),
        )

    job = await service.start_generation(request)
    return job


# ---------------------------------------------------------------------------
# 1b. POST /generate/batch  -- Start async batch generation job
# ---------------------------------------------------------------------------


@router.post(
    "/generate/batch",
    response_model=WizardJob,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Start batch description generation",
    description=(
        "Start an async job to generate draft descriptions for multiple "
        "tables. Returns immediately with a job_id that can be polled "
        "via GET /jobs/{job_id}. Progress is reported in the job's "
        "progress field."
    ),
)
async def start_batch_generation(
    request: BatchGenerationRequest,
    service: WizardService = Depends(get_wizard_service),
) -> WizardJob:
    """Start batch generation job for multiple tables."""
    # Validate all entity_ids exist and are table/view/dbt_model
    if not request.entity_ids:
        raise HTTPException(
            status_code=400,
            detail="entity_ids must not be empty",
        )

    results = service.context_assembler.storage.query(
        "UNWIND $ids AS eid "
        "OPTIONAL MATCH (e:Entity {id: eid}) "
        "RETURN eid, e.entity_type AS entity_type",
        {"ids": request.entity_ids},
    )

    not_found = []
    bad_type = []
    for row in results:
        if row["entity_type"] is None:
            not_found.append(row["eid"])
        elif row["entity_type"] not in ("table", "view", "dbt_model"):
            bad_type.append(
                f"{row['eid']} (type: {row['entity_type']})"
            )

    errors = []
    if not_found:
        errors.append(f"Entities not found: {not_found}")
    if bad_type:
        errors.append(
            f"Unsupported entity types (must be table/view/dbt_model): {bad_type}"
        )
    if errors:
        raise HTTPException(status_code=400, detail="; ".join(errors))

    job = await service.start_batch_generation(request)
    return job


# ---------------------------------------------------------------------------
# 2. GET /jobs/{job_id}  -- Poll job status
# ---------------------------------------------------------------------------


@router.get(
    "/jobs/{job_id}",
    response_model=WizardJob,
    summary="Get job status",
    description="Poll for generation job status and results.",
)
async def get_job_status(
    job_id: str,
    service: WizardService = Depends(get_wizard_service),
) -> WizardJob:
    """Poll for generation job status and results."""
    job = service.get_job(job_id)
    if not job:
        raise HTTPException(
            status_code=404,
            detail=f"Job not found: {job_id}",
        )
    return job


# ---------------------------------------------------------------------------
# 3. GET /jobs  -- List recent jobs
# ---------------------------------------------------------------------------


@router.get(
    "/jobs",
    response_model=List[WizardJob],
    summary="List recent jobs",
    description="List recent generation jobs, newest first.",
)
async def list_jobs(
    limit: int = Query(
        default=20, ge=1, le=100, description="Maximum jobs to return"
    ),
    service: WizardService = Depends(get_wizard_service),
) -> List[WizardJob]:
    """List recent generation jobs."""
    return service.list_jobs(limit=limit)


# ---------------------------------------------------------------------------
# 4. GET /drafts  -- List current drafts
# ---------------------------------------------------------------------------


@router.get(
    "/drafts",
    response_model=List[DraftSummary],
    summary="List current drafts",
    description=(
        "List current drafts with optional filtering by status "
        "and entity type."
    ),
)
async def list_drafts(
    status_filter: Optional[str] = Query(
        default=None,
        alias="status",
        description="Filter by draft status (pending, accepted, etc.)",
    ),
    entity_type: Optional[str] = Query(
        default=None,
        description="Filter by entity type (table, column, etc.)",
    ),
    limit: int = Query(
        default=50, ge=1, le=200, description="Maximum drafts to return"
    ),
    offset: int = Query(
        default=0, ge=0, description="Number of drafts to skip"
    ),
    service: WizardService = Depends(get_wizard_service),
) -> List[DraftSummary]:
    """List current drafts with optional filtering."""
    draft_status = None
    if status_filter:
        try:
            draft_status = DraftStatus(status_filter)
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Invalid status: {status_filter}. "
                    f"Must be one of: {[s.value for s in DraftStatus]}"
                ),
            )

    return service.draft_store.list_drafts(
        status=draft_status,
        entity_type=entity_type,
        limit=limit,
        offset=offset,
    )


# ---------------------------------------------------------------------------
# 4b. GET /drafts/status-map  -- Draft status map
# ---------------------------------------------------------------------------


@router.get(
    "/drafts/status-map",
    response_model=DraftStatusMap,
    summary="Get draft status map",
    description="Lightweight map of all entity draft statuses for graph badges.",
)
async def get_draft_status_map(
    service: WizardService = Depends(get_wizard_service),
) -> DraftStatusMap:
    """Get draft status map for graph badges."""
    statuses = service.draft_store.get_draft_status_map()
    return DraftStatusMap(statuses=statuses, total=len(statuses))


# ---------------------------------------------------------------------------
# 5. GET /drafts/{entity_id}  -- Get current draft for entity
# ---------------------------------------------------------------------------


@router.get(
    "/drafts/{entity_id:path}",
    response_model=DraftVersion,
    summary="Get current draft",
    description="Get the current (latest) draft for an entity.",
)
async def get_draft(
    entity_id: str,
    service: WizardService = Depends(get_wizard_service),
) -> DraftVersion:
    """Get current draft for an entity."""
    draft = service.draft_store.get_current_draft(entity_id)
    if not draft:
        raise HTTPException(
            status_code=404,
            detail=f"No current draft found for entity: {entity_id}",
        )
    return draft


# ---------------------------------------------------------------------------
# 6. GET /drafts/{entity_id}/history  -- Get version history
# ---------------------------------------------------------------------------


@router.get(
    "/drafts/{entity_id:path}/history",
    response_model=List[DraftVersion],
    summary="Get draft history",
    description="Get all draft versions for an entity, newest first.",
)
async def get_draft_history(
    entity_id: str,
    service: WizardService = Depends(get_wizard_service),
) -> List[DraftVersion]:
    """Get version history for an entity."""
    history = service.draft_store.get_version_history(entity_id)
    if not history:
        raise HTTPException(
            status_code=404,
            detail=f"No drafts found for entity: {entity_id}",
        )
    return history


# ---------------------------------------------------------------------------
# 7. POST /drafts/{version_id}/accept  -- Accept draft as-is
# ---------------------------------------------------------------------------


@router.post(
    "/drafts/{version_id}/accept",
    response_model=DraftVersion,
    summary="Accept draft",
    description="Accept a pending draft as-is.",
)
async def accept_draft(
    version_id: str,
    service: WizardService = Depends(get_wizard_service),
) -> DraftVersion:
    """Accept draft as-is."""
    try:
        draft = service.draft_store.update_status(
            version_id=version_id,
            status=DraftStatus.ACCEPTED,
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except RuntimeError as e:
        # Invalid status transition
        raise HTTPException(status_code=409, detail=str(e))

    return draft


# ---------------------------------------------------------------------------
# 8. POST /drafts/{version_id}/edit  -- Edit and accept
# ---------------------------------------------------------------------------


@router.post(
    "/drafts/{version_id}/edit",
    response_model=DraftVersion,
    summary="Edit draft",
    description="Edit a draft description and mark it as edited/accepted.",
)
async def edit_draft(
    version_id: str,
    request: EditRequest,
    service: WizardService = Depends(get_wizard_service),
) -> DraftVersion:
    """Edit and accept a draft."""
    try:
        draft = service.draft_store.update_description(
            version_id=version_id,
            edited_description=request.description,
            reviewer_notes=request.notes,
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

    return draft


# ---------------------------------------------------------------------------
# 9. POST /drafts/{entity_id}/regenerate  -- Regenerate with feedback
# ---------------------------------------------------------------------------


@router.post(
    "/drafts/{entity_id:path}/regenerate",
    response_model=WizardJob,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Regenerate draft",
    description=(
        "Regenerate a draft with additional instructions/feedback. "
        "Starts a new async generation job."
    ),
)
async def regenerate_draft(
    entity_id: str,
    request: RegenerateRequest,
    service: WizardService = Depends(get_wizard_service),
) -> WizardJob:
    """Regenerate draft with feedback (async)."""
    # Validate entity exists
    entity = service.context_assembler.storage.query(
        "MATCH (e:Entity {id: $id}) RETURN e.entity_type AS entity_type",
        {"id": entity_id},
    )
    if not entity:
        raise HTTPException(
            status_code=404,
            detail=f"Entity not found: {entity_id}",
        )

    # Create a new generation request with the feedback instructions
    gen_request = GenerationRequest(
        entity_id=entity_id,
        instructions=request.instructions,
        model=request.model,
    )

    job = await service.start_generation(gen_request)
    return job


# ---------------------------------------------------------------------------
# 10. POST /drafts/{version_id}/reject  -- Reject draft
# ---------------------------------------------------------------------------


@router.post(
    "/drafts/{version_id}/reject",
    response_model=DraftVersion,
    summary="Reject draft",
    description="Reject a pending draft with an optional reason.",
)
async def reject_draft(
    version_id: str,
    request: Optional[RejectRequest] = None,
    service: WizardService = Depends(get_wizard_service),
) -> DraftVersion:
    """Reject a draft."""
    reason = request.reason if request else None

    try:
        draft = service.draft_store.update_status(
            version_id=version_id,
            status=DraftStatus.REJECTED,
            reviewer_notes=reason,
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

    return draft


# ---------------------------------------------------------------------------
# 11. POST /drafts/accept-all  -- Bulk accept all pending drafts
# ---------------------------------------------------------------------------


@router.post(
    "/drafts/accept-all",
    summary="Accept all pending drafts",
    description="Accept all drafts with status 'pending' in one call.",
)
async def accept_all_pending_drafts(
    service: WizardService = Depends(get_wizard_service),
) -> dict:
    """Accept all drafts with status 'pending'."""
    drafts = service.draft_store.list_drafts(status=DraftStatus.PENDING, limit=1000)
    accepted = []
    for draft in drafts:
        service.draft_store.update_status(draft.version_id, DraftStatus.ACCEPTED)
        accepted.append(draft.entity_id)
    return {"accepted": len(accepted), "entity_ids": accepted}


# ---------------------------------------------------------------------------
# 12. POST /publish  -- Publish accepted drafts
# ---------------------------------------------------------------------------


@router.post(
    "/publish",
    response_model=PublishResult,
    summary="Publish drafts",
    description=(
        "Publish accepted/edited drafts to BigQuery and/or "
        "Dataplex Catalog."
    ),
)
async def publish_drafts(
    request: PublishRequest,
    service: WizardService = Depends(get_wizard_service),
) -> PublishResult:
    """Publish accepted drafts to source systems."""
    if not service.publisher:
        raise HTTPException(
            status_code=503,
            detail=(
                "Publisher not configured. BigQuery client is required "
                "for publishing."
            ),
        )

    result = await service.publisher.publish(
        entity_ids=request.entity_ids,
        targets=request.targets,
        dry_run=request.dry_run,
        draft_store=service.draft_store,
    )
    return result


# ---------------------------------------------------------------------------
# 13. POST /publish-all  -- Publish all accepted/edited drafts
# ---------------------------------------------------------------------------


@router.post(
    "/publish-all",
    response_model=PublishResult,
    summary="Publish all accepted/edited drafts",
    description=(
        "Publish all drafts with status 'accepted' or 'edited' "
        "to BigQuery and/or Dataplex Catalog."
    ),
)
async def publish_all_drafts(
    targets: PublishTarget = PublishTarget.BOTH,
    dry_run: bool = False,
    service: WizardService = Depends(get_wizard_service),
) -> PublishResult:
    """Publish all accepted/edited drafts to source systems."""
    if not service.publisher:
        raise HTTPException(
            status_code=503,
            detail="Publisher not configured. BigQuery client is required.",
        )
    drafts = service.draft_store.list_drafts(status=DraftStatus.ACCEPTED, limit=1000)
    drafts += service.draft_store.list_drafts(status=DraftStatus.EDITED, limit=1000)
    entity_ids = [d.entity_id for d in drafts]
    if not entity_ids:
        return PublishResult(
            published=[], failed=[], dry_run=dry_run, targets_used=[]
        )
    return await service.publisher.publish(
        entity_ids=entity_ids,
        targets=targets,
        dry_run=dry_run,
        draft_store=service.draft_store,
    )


# ---------------------------------------------------------------------------
# 12. GET /stats  -- Coverage statistics
# ---------------------------------------------------------------------------


@router.get(
    "/stats",
    response_model=WizardStats,
    summary="Get wizard statistics",
    description="Get documentation coverage and generation statistics.",
)
async def get_stats(
    service: WizardService = Depends(get_wizard_service),
) -> WizardStats:
    """Get coverage and generation statistics."""
    return service.draft_store.get_stats()


# ---------------------------------------------------------------------------
# 13. GET /coverage/{dataset}  -- Dataset coverage
# ---------------------------------------------------------------------------


@router.get(
    "/coverage/{dataset}",
    response_model=DatasetCoverage,
    summary="Get dataset coverage",
    description="Get documentation coverage for a specific dataset.",
)
async def get_coverage(
    dataset: str,
    service: WizardService = Depends(get_wizard_service),
) -> DatasetCoverage:
    """Get documentation coverage for a dataset."""
    coverage = service.draft_store.get_dataset_coverage(dataset)
    if not coverage:
        raise HTTPException(
            status_code=404,
            detail=f"No entities found for dataset: {dataset}",
        )
    return coverage


# ---------------------------------------------------------------------------
# 14. GET /activity  -- Wizard generation activity
# ---------------------------------------------------------------------------


@router.get(
    "/activity",
    response_model=WizardActivity,
    summary="Get wizard activity",
    description="Get current wizard generation activity for graph page overlays.",
)
async def get_wizard_activity(
    service: WizardService = Depends(get_wizard_service),
) -> WizardActivity:
    """Get current wizard generation activity."""
    return await service.get_activity()


# ---------------------------------------------------------------------------
# 15. GET /activity/context/{entity_id}  -- Context breakdown
# ---------------------------------------------------------------------------


@router.get(
    "/activity/context/{entity_id:path}",
    response_model=ContextBreakdown,
    summary="Get context breakdown",
    description="Get structured context breakdown for an entity's current draft.",
)
async def get_wizard_context_breakdown(
    entity_id: str,
    service: WizardService = Depends(get_wizard_service),
) -> ContextBreakdown:
    """Get context breakdown for an entity's draft."""
    try:
        return await service.get_context_breakdown(entity_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
