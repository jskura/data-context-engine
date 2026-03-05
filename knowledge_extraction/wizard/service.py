"""
Wizard Service.

Orchestrates all wizard components: context assembly, description
generation, draft storage, job management, and publishing.

Part of Phase 25: Graph-Powered Metadata Wizard.
"""

import json
import time
import uuid
from dataclasses import asdict
from datetime import datetime
from typing import Any, Dict, List, Optional

from ..utils.logging import get_logger
from .description_generator import DescriptionGenerator
from .job_manager import WizardJobManager
from .models import (
    ActiveJob,
    BatchGenerationRequest,
    BatchGenerationResult,
    BatchProgress,
    ConfidenceBreakdownModel,
    ContextBreakdown,
    ContextEntity,
    DraftStatus,
    DraftSummary,
    DraftVersion,
    EntityGenerationStatus,
    GenerationRequest,
    GenerationResult,
    GenerationStrategy,
    JobStatus,
    PublishRequest,
    PublishResult,
    WizardActivity,
    WizardJob,
    WizardStats,
)

logger = get_logger(__name__)


class WizardService:
    """Orchestrates all wizard components.

    Central service that coordinates context assembly, LLM generation,
    draft persistence, async job management, and publishing. Created
    once per application lifetime via dependency injection.

    Args:
        storage: Neo4jAdapter instance for graph access.
        llm_client: Optional BaseLLMClient for LLM generation.
            If not provided, the generator is initialized lazily
            on first use.
        bigquery_client: Optional google.cloud.bigquery.Client.
            Only needed for the publish workflow.
    """

    def __init__(
        self,
        storage,
        llm_client=None,
        bigquery_client=None,
    ):
        # Import here to avoid circular imports at module level;
        # these modules are created in parallel by other agents.
        from .context_assembler import WizardContextAssembler
        from .draft_store import DraftStore

        self.storage = storage
        self.context_assembler = WizardContextAssembler(storage)
        self.draft_store = DraftStore(storage)
        self.job_manager = WizardJobManager()

        # LLM client (lazy init if not provided)
        if llm_client:
            self.generator = DescriptionGenerator(llm_client)
        else:
            self.generator = None  # Initialized on first use

        # Publisher (optional -- only needed for publish)
        from .publisher import MetadataPublisher

        self.publisher = (
            MetadataPublisher(
                storage=storage,
                bigquery_client=bigquery_client,
            )
            if bigquery_client
            else None
        )

    async def ensure_indexes(self) -> None:
        """Create Neo4j indexes at startup.

        Delegates to DraftStore.ensure_indexes() which creates
        the required indexes and constraints for DraftVersion nodes.
        """
        await self.draft_store.ensure_indexes()

    async def start_generation(
        self, request: GenerationRequest
    ) -> WizardJob:
        """Start an async generation job.

        Creates a WizardJob, launches an asyncio.Task via the
        job manager, and returns immediately with the job info
        so the caller can poll for status.

        Args:
            request: The generation request with entity_id,
                strategy, depth, etc.

        Returns:
            A WizardJob with status PENDING (will transition to
            RUNNING once the semaphore is acquired).
        """
        job = self.job_manager.create_job(request.entity_id)

        # Launch background task
        coro = self._run_generation(job, request)
        await self.job_manager.run_job(job, coro)

        return job

    async def _run_generation(
        self, job: WizardJob, request: GenerationRequest
    ) -> GenerationResult:
        """Background task: assemble context, generate descriptions, save drafts.

        This is the core generation pipeline:
        1. Assemble table context from the graph.
        2. Generate table description via LLM.
        3. Save table draft to Neo4j.
        4. For each column (if include_columns):
           a. Assemble column context.
           b. Optionally skip documented columns.
           c. Generate column description via LLM.
           d. Save column draft to Neo4j.
        5. Return GenerationResult with all drafts.

        Args:
            job: The WizardJob being executed (for progress tracking).
            request: The original generation request.

        Returns:
            GenerationResult with table and column drafts.

        Raises:
            Exception: On context assembly or LLM failures.
        """
        start_time = time.time()
        skipped_count = 0
        context_stats: Dict[str, int] = {}
        table_draft_summary: Optional[DraftSummary] = None
        column_draft_summaries: List[DraftSummary] = []

        # Ensure generator is available
        if self.generator is None:
            raise RuntimeError(
                "LLM client not configured. Cannot generate descriptions."
            )

        model_used = request.model or "gemini-2.5-flash"

        # Step 1: Assemble table context
        logger.info(
            f"Assembling context for {request.entity_id} "
            f"(strategy={request.strategy}, depth={request.context_depth})"
        )
        table_context = self.context_assembler.assemble_table_context(
            entity_id=request.entity_id,
            strategy=request.strategy,
            depth=request.context_depth,
        )

        # Track context stats
        context_stats["columns"] = len(table_context.columns) if table_context.columns else 0
        context_stats["upstream_tables"] = (
            len(table_context.upstream_tables)
            if table_context.upstream_tables
            else 0
        )
        context_stats["downstream_tables"] = (
            len(table_context.downstream_tables)
            if table_context.downstream_tables
            else 0
        )
        context_stats["glossary_terms"] = (
            len(table_context.glossary_terms)
            if table_context.glossary_terms
            else 0
        )

        # Update job progress
        total_items = 1  # table itself
        if request.include_columns and table_context.columns:
            total_items += len(table_context.columns)
        job.progress = {"total": total_items, "completed": 0}

        # Step 2: Generate table description (skip if documented and not include_documented)
        if (
            not request.include_documented
            and table_context.current_description
        ):
            logger.info(
                f"Skipping table {request.entity_id} -- already documented"
            )
            skipped_count += 1
        else:
            logger.info(f"Generating table description for {request.entity_id}")
            description, confidence = (
                await self.generator.generate_table_description(
                    context=table_context,
                    instructions=request.instructions,
                )
            )

            # Step 3: Save table draft
            version_number = self.draft_store.get_next_version_number(
                request.entity_id
            )
            table_draft = DraftVersion(
                version_id=f"draft:{uuid.uuid4()}",
                entity_id=request.entity_id,
                entity_type=table_context.entity_type,
                entity_name=table_context.name,
                version_number=version_number,
                current_description=table_context.current_description,
                draft_description=description,
                status=DraftStatus.PENDING,
                strategy=request.strategy,
                model_used=model_used,
                instructions=request.instructions,
                generated_at=datetime.utcnow(),
                confidence=confidence,
                context_snapshot=self._serialize_context(table_context),
            )
            saved_draft = self.draft_store.save_draft(table_draft)
            table_draft_summary = self._draft_to_summary(saved_draft)

        job.progress["completed"] = 1

        # Step 4: Generate column descriptions
        if request.include_columns and table_context.columns:
            include_siblings = (
                request.strategy == GenerationStrategy.INCREMENTAL
            )

            for i, col_info in enumerate(table_context.columns):
                col_entity_id = col_info.get("entity_id", "")
                col_name = col_info.get("name", f"column_{i}")

                if not col_entity_id:
                    logger.warning(
                        f"Skipping column with no entity_id: {col_name}"
                    )
                    continue

                # Skip documented columns unless include_documented
                col_description = col_info.get("description")
                if not request.include_documented and col_description:
                    skipped_count += 1
                    job.progress["completed"] = 1 + i + 1
                    continue

                try:
                    # Assemble column context
                    column_context = (
                        self.context_assembler.assemble_column_context(
                            column_entity_id=col_entity_id,
                            table_context=table_context,
                            include_siblings=include_siblings,
                        )
                    )

                    # Generate column description
                    col_desc, col_confidence = (
                        await self.generator.generate_column_description(
                            context=column_context,
                            instructions=request.instructions,
                        )
                    )

                    # Save column draft
                    col_version = self.draft_store.get_next_version_number(
                        col_entity_id
                    )
                    col_draft = DraftVersion(
                        version_id=f"draft:{uuid.uuid4()}",
                        entity_id=col_entity_id,
                        entity_type="column",
                        entity_name=col_name,
                        version_number=col_version,
                        current_description=col_description,
                        draft_description=col_desc,
                        status=DraftStatus.PENDING,
                        strategy=request.strategy,
                        model_used=model_used,
                        instructions=request.instructions,
                        generated_at=datetime.utcnow(),
                        confidence=col_confidence,
                        context_snapshot=self._serialize_context(
                            column_context
                        ),
                    )
                    saved_col = self.draft_store.save_draft(col_draft)
                    column_draft_summaries.append(
                        self._draft_to_summary(saved_col)
                    )

                except Exception as e:
                    logger.error(
                        f"Failed to generate for column {col_entity_id}: {e}"
                    )
                    # Continue with remaining columns instead of failing the whole job

                job.progress["completed"] = 1 + i + 1

        generation_time_ms = int((time.time() - start_time) * 1000)

        return GenerationResult(
            table_draft=table_draft_summary,
            column_drafts=column_draft_summaries,
            skipped_count=skipped_count,
            context_stats=context_stats,
            generation_time_ms=generation_time_ms,
        )

    async def start_batch_generation(
        self, request: BatchGenerationRequest
    ) -> WizardJob:
        """Start an async batch generation job.

        Creates a single WizardJob that processes multiple tables
        sequentially within one semaphore slot.

        Args:
            request: The batch generation request with entity_ids
                and shared config.

        Returns:
            A WizardJob with status PENDING.
        """
        label = f"batch:{len(request.entity_ids)} tables"
        job = self.job_manager.create_job(label)

        coro = self._run_batch_generation(job, request)
        await self.job_manager.run_job(job, coro)

        return job

    async def _run_batch_generation(
        self, job: WizardJob, request: BatchGenerationRequest
    ) -> BatchGenerationResult:
        """Background task: generate descriptions for multiple tables.

        Iterates entity_ids sequentially, calling the same per-table
        pipeline used by single generation. Updates job.progress after
        each table so the UI can show incremental progress.

        Args:
            job: The WizardJob being executed.
            request: The batch generation request.

        Returns:
            BatchGenerationResult with per-entity results and failures.
        """
        start_time = time.time()
        completed: List[GenerationResult] = []
        failed: List[Dict[str, str]] = []

        total = len(request.entity_ids)
        job.progress = {"total": total, "completed": 0, "failed": 0, "current": ""}

        for i, entity_id in enumerate(request.entity_ids):
            job.progress["current"] = entity_id

            try:
                # Build a single-entity GenerationRequest from batch config
                single_request = GenerationRequest(
                    entity_id=entity_id,
                    strategy=request.strategy,
                    context_depth=request.context_depth,
                    model=request.model,
                    instructions=request.instructions,
                    include_columns=request.include_columns,
                    include_documented=request.include_documented,
                )

                # Reuse existing per-table generation pipeline
                # Create a temporary job to avoid mutating the batch job's progress
                # with per-table column progress
                result = await self._run_generation(job=job, request=single_request)
                completed.append(result)

            except Exception as e:
                logger.error(f"Batch generation failed for {entity_id}: {e}")
                failed.append({"entity_id": entity_id, "error": str(e)})

            job.progress["completed"] = i + 1
            job.progress["failed"] = len(failed)

        generation_time_ms = int((time.time() - start_time) * 1000)

        return BatchGenerationResult(
            completed=completed,
            failed=failed,
            total=total,
            succeeded=len(completed),
            generation_time_ms=generation_time_ms,
        )

    def get_job(self, job_id: str) -> Optional[WizardJob]:
        """Get job status.

        Args:
            job_id: The UUID of the generation job.

        Returns:
            The WizardJob if found, else None.
        """
        return self.job_manager.get_job(job_id)

    def list_jobs(self, limit: int = 20) -> List[WizardJob]:
        """List recent jobs.

        Args:
            limit: Maximum number of jobs to return.

        Returns:
            List of WizardJob instances, newest first.
        """
        return self.job_manager.list_jobs(limit=limit)

    async def get_activity(self) -> "WizardActivity":
        """Build activity snapshot from in-memory job state."""
        active_jobs_raw = self.job_manager.get_active_jobs()
        active_jobs = []
        entity_statuses: Dict[str, EntityGenerationStatus] = {}

        for job in active_jobs_raw:
            context_ids: List[str] = []

            active_jobs.append(ActiveJob(
                job_id=job.job_id,
                entity_id=job.entity_id,
                status=job.status,
                progress=self._extract_batch_progress(job),
                started_at=job.created_at.isoformat() if hasattr(job.created_at, 'isoformat') else str(job.created_at),
                context_entity_ids=context_ids,
            ))

            if job.status == JobStatus.RUNNING:
                entity_statuses[job.entity_id] = EntityGenerationStatus.GENERATING
            elif job.status == JobStatus.PENDING:
                entity_statuses[job.entity_id] = EntityGenerationStatus.QUEUED

        return WizardActivity(
            active_jobs=active_jobs,
            entity_statuses=entity_statuses,
        )

    async def get_context_breakdown(self, entity_id: str) -> "ContextBreakdown":
        """Decompose a draft's context_snapshot into structured categories."""
        draft = self.draft_store.get_current_draft(entity_id)
        if not draft:
            raise ValueError(f"No draft found for entity {entity_id}")

        snapshot = draft.context_snapshot or {}

        categories = {
            "upstream_lineage": self._snapshot_to_entities(
                snapshot.get("upstream_tables", []), "Upstream source"
            ),
            "downstream_lineage": self._snapshot_to_entities(
                snapshot.get("downstream_tables", []), "Downstream consumer"
            ),
            "glossary_terms": self._snapshot_to_entities(
                snapshot.get("glossary_terms", []), "Glossary term"
            ),
            "dbt_links": self._build_dbt_entities(snapshot),
            "usage_stats": snapshot.get("usage_stats"),
            "quality_info": snapshot.get("quality_info"),
            "tags": snapshot.get("tags", []),
            "semantic_layer": self._snapshot_to_entities(
                snapshot.get("semantic_layer", []), "Semantic model"
            ),
        }

        all_ids = self._collect_entity_ids(snapshot)

        cb = ConfidenceBreakdownModel(
            lineage=bool(snapshot.get("upstream_tables")),
            glossary=bool(snapshot.get("glossary_terms")),
            dbt_docs=bool(snapshot.get("dbt_description")),
            usage=bool(snapshot.get("usage_stats")),
            quality=bool(snapshot.get("quality_info", {}).get("test_count", 0)),
        )

        return ContextBreakdown(
            entity_id=entity_id,
            entity_name=snapshot.get("name", draft.entity_name),
            strategy=draft.strategy,
            confidence=draft.confidence,
            confidence_breakdown=cb,
            categories=categories,
            all_entity_ids=all_ids,
        )

    def _snapshot_to_entities(
        self, items: List[Dict], contribution_prefix: str
    ) -> List:
        """Convert context_snapshot list items to ContextEntity models."""
        entities = []
        for item in items:
            eid = item.get("entity_id", "")
            if not eid:
                continue
            entities.append(ContextEntity(
                entity_id=eid,
                entity_type=item.get("entity_type", "unknown"),
                name=item.get("name") or item.get("term", ""),
                contribution=f"{contribution_prefix} — {item.get('relationship_type', '')}",
            ))
        return entities

    def _build_dbt_entities(self, snapshot: Dict) -> List:
        """Extract dbt link from snapshot."""
        if not snapshot.get("dbt_model_name"):
            return []
        return [ContextEntity(
            entity_id="",
            entity_type="dbt_model",
            name=snapshot["dbt_model_name"],
            contribution=f"dbt model — provided description ({len(snapshot.get('dbt_description', ''))} chars)",
        )]

    def _collect_entity_ids(self, snapshot: Dict) -> List[str]:
        """Flatten all entity IDs from context_snapshot."""
        ids = set()
        for key in ("upstream_tables", "downstream_tables", "glossary_terms", "semantic_layer"):
            for item in snapshot.get(key, []):
                eid = item.get("entity_id")
                if eid:
                    ids.add(eid)
        return list(ids)

    def _extract_batch_progress(self, job) -> Optional["BatchProgress"]:
        """Extract BatchProgress from job.progress dict if it's a batch job."""
        prog = job.progress or {}
        if "total" not in prog:
            return None
        return BatchProgress(
            total=prog["total"],
            completed=prog.get("completed", 0),
            failed=prog.get("failed", 0),
            current_entity_id=prog.get("current"),
            queued_entity_ids=prog.get("queued_entity_ids", []),
        )

    def _draft_to_summary(self, draft: DraftVersion) -> DraftSummary:
        """Convert a DraftVersion to a lightweight DraftSummary.

        Strips the context_snapshot to reduce payload size for
        list views and job results.

        Args:
            draft: The full DraftVersion.

        Returns:
            A DraftSummary without the context_snapshot.
        """
        return DraftSummary(
            version_id=draft.version_id,
            entity_id=draft.entity_id,
            entity_type=draft.entity_type,
            entity_name=draft.entity_name,
            version_number=draft.version_number,
            current_description=draft.current_description,
            draft_description=draft.draft_description,
            status=draft.status,
            strategy=draft.strategy,
            model_used=draft.model_used,
            generated_at=draft.generated_at,
            confidence=draft.confidence,
            is_current=draft.is_current,
        )

    def _serialize_context(self, context) -> Dict[str, Any]:
        """Serialize a context dataclass to a dict for storage.

        Args:
            context: A TableContext or ColumnContext dataclass.

        Returns:
            Dict representation of the context.
        """
        try:
            return asdict(context)
        except Exception:
            # Fallback: convert known attributes manually
            result = {}
            for attr in dir(context):
                if not attr.startswith("_"):
                    try:
                        val = getattr(context, attr)
                        if not callable(val):
                            # Ensure JSON-serializable
                            json.dumps(val, default=str)
                            result[attr] = val
                    except (TypeError, ValueError):
                        result[attr] = str(getattr(context, attr))
            return result
