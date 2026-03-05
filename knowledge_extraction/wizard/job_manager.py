"""
Wizard Job Manager.

In-memory async job tracking for description generation tasks.
Jobs are ephemeral (not persisted to Neo4j) -- they exist only for
the lifetime of the API process. Results (draft versions) are
persisted in Neo4j by the DraftStore.

Part of Phase 25: Graph-Powered Metadata Wizard.
"""

import asyncio
import uuid
from datetime import datetime
from typing import Coroutine, Dict, List, Optional

from ..utils.logging import get_logger
from .models import JobStatus, WizardJob

logger = get_logger(__name__)


class WizardJobManager:
    """Track async generation jobs.

    Uses asyncio.Semaphore to limit concurrent generation jobs.
    At most ``max_concurrent`` jobs run simultaneously (each job =
    1 table + N columns, each column = 1 LLM call). The semaphore
    prevents concurrent jobs from overwhelming the LLM API rate limit.

    Args:
        max_concurrent: Maximum number of jobs running at once.
        max_history: Maximum number of completed jobs to keep in memory.
    """

    def __init__(self, max_concurrent: int = 3, max_history: int = 100):
        self._jobs: Dict[str, WizardJob] = {}
        self._tasks: Dict[str, asyncio.Task] = {}
        self._semaphore = asyncio.Semaphore(max_concurrent)
        self._max_history = max_history

    def create_job(self, entity_id: str) -> WizardJob:
        """Create a new job entry.

        Args:
            entity_id: The entity ID the generation targets.

        Returns:
            A new WizardJob with status PENDING.
        """
        job = WizardJob(
            job_id=str(uuid.uuid4()),
            entity_id=entity_id,
            status=JobStatus.PENDING,
            created_at=datetime.utcnow(),
        )
        self._jobs[job.job_id] = job
        self._cleanup_old_jobs()
        return job

    async def run_job(
        self,
        job: WizardJob,
        coro: Coroutine,
    ) -> None:
        """Schedule a job to run with concurrency limiting.

        The coroutine is wrapped in a task that:
        1. Acquires the semaphore (blocks if max_concurrent reached).
        2. Sets job status to RUNNING.
        3. Awaits the coroutine and stores the result.
        4. On failure, stores the error message and marks FAILED.
        5. Always records the completion timestamp.

        Args:
            job: The WizardJob to track.
            coro: The coroutine to execute (should return GenerationResult).
        """

        async def _wrapped():
            async with self._semaphore:
                job.status = JobStatus.RUNNING
                try:
                    result = await coro
                    job.result = result
                    job.status = JobStatus.COMPLETED
                except asyncio.CancelledError:
                    job.status = JobStatus.CANCELLED
                    logger.info(f"Job {job.job_id} cancelled")
                except Exception as e:
                    job.error = str(e)
                    job.status = JobStatus.FAILED
                    logger.exception(f"Job {job.job_id} failed")
                finally:
                    job.completed_at = datetime.utcnow()

        task = asyncio.create_task(_wrapped())
        self._tasks[job.job_id] = task

    def get_job(self, job_id: str) -> Optional[WizardJob]:
        """Get job by ID.

        Args:
            job_id: The UUID of the job.

        Returns:
            The WizardJob if found, else None.
        """
        return self._jobs.get(job_id)

    def list_jobs(self, limit: int = 20) -> List[WizardJob]:
        """List recent jobs, newest first.

        Args:
            limit: Maximum number of jobs to return.

        Returns:
            List of WizardJob instances sorted by created_at descending.
        """
        jobs = sorted(
            self._jobs.values(),
            key=lambda j: j.created_at,
            reverse=True,
        )
        return jobs[:limit]

    def cancel_job(self, job_id: str) -> bool:
        """Cancel a running job.

        Args:
            job_id: The UUID of the job to cancel.

        Returns:
            True if the job was found and cancellation was requested,
            False otherwise.
        """
        task = self._tasks.get(job_id)
        if task and not task.done():
            task.cancel()
            job = self._jobs.get(job_id)
            if job:
                job.status = JobStatus.CANCELLED
            return True
        return False

    def get_active_jobs(self) -> List[WizardJob]:
        """Return all jobs with status PENDING or RUNNING."""
        return [
            job for job in self._jobs.values()
            if job.status in (JobStatus.PENDING, JobStatus.RUNNING)
        ]

    def _cleanup_old_jobs(self) -> None:
        """Remove completed jobs beyond max_history.

        Keeps the most recent completed/failed/cancelled jobs and
        removes the oldest ones when the total count exceeds
        ``max_history``.
        """
        if len(self._jobs) <= self._max_history:
            return

        completed = [
            (jid, j)
            for jid, j in self._jobs.items()
            if j.status
            in (JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED)
        ]
        completed.sort(key=lambda x: x[1].created_at)

        while len(self._jobs) > self._max_history and completed:
            jid, _ = completed.pop(0)
            del self._jobs[jid]
            self._tasks.pop(jid, None)
