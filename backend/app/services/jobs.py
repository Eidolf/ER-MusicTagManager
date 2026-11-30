import asyncio
import uuid
from collections.abc import Callable, Coroutine
from typing import Any

from app.core.logging import get_logger
from app.domain.models import JobStatus

logger = get_logger(__name__)


class JobManager:
    """Lightweight in-process async job tracker for long-running library operations."""

    def __init__(self) -> None:
        self._jobs: dict[str, JobStatus] = {}
        self._tasks: dict[str, asyncio.Task[None]] = {}

    def start_job(
        self,
        job_type: str,
        coro_factory: Callable[[Callable[[int, int, str | None], None]], Coroutine[Any, Any, Any]],
    ) -> JobStatus:
        job_id = uuid.uuid4().hex[:12]
        status = JobStatus(job_id=job_id, job_type=job_type, status="running")
        self._jobs[job_id] = status

        def update_progress(processed: int, total: int, current_item: str | None = None) -> None:
            status.processed = processed
            status.total = total
            status.current_item = current_item
            status.progress_percent = round((processed / total) * 100) if total > 0 else 100

        async def _runner() -> None:
            try:
                result = await coro_factory(update_progress)
                status.result = result
                status.status = "completed"
                status.progress_percent = 100
            except Exception as exc:
                logger.error("Background job failed", job_id=job_id, job_type=job_type, error=str(exc))
                status.error = str(exc)
                status.status = "failed"

        self._tasks[job_id] = asyncio.create_task(_runner())
        return status

    def get_job(self, job_id: str) -> JobStatus | None:
        return self._jobs.get(job_id)


job_manager = JobManager()
