from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from threading import Lock
from typing import Any
from uuid import uuid4


@dataclass
class JobState:
    job_id: str
    job_type: str
    owner: str
    output_dir: str | None
    image_dir: str | None = None
    conf: float | None = None
    status: str = "queued"
    message: str = "Job queued"
    progress: float = 0.0
    total_images: int = 0
    processed_images: int = 0
    skipped_images: int = 0
    failed_images: int = 0
    current_image: str | None = None
    created_at: datetime = field(default_factory=datetime.utcnow)
    started_at: datetime | None = None
    finished_at: datetime | None = None
    error: str | None = None
    cancel_requested: bool = False
    last_event_id: int = 0
    results: list[dict[str, Any]] = field(default_factory=list)

    def bump(self) -> None:
        self.last_event_id += 1

    def to_dict(self) -> dict[str, Any]:
        return {
            "job_id": self.job_id,
            "job_type": self.job_type,
            "owner": self.owner,
            "image_dir": self.image_dir,
            "conf": self.conf,
            "status": self.status,
            "message": self.message,
            "progress": self.progress,
            "total_images": self.total_images,
            "processed_images": self.processed_images,
            "skipped_images": self.skipped_images,
            "failed_images": self.failed_images,
            "current_image": self.current_image,
            "output_dir": self.output_dir,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "error": self.error,
            "cancel_requested": self.cancel_requested,
            "last_event_id": self.last_event_id,
            "results": self.results,
        }


class JobManager:
    def __init__(self) -> None:
        self._jobs: dict[str, JobState] = {}
        self._lock = Lock()

    def create_job(
        self,
        job_type: str,
        output_dir: str | None,
        owner: str,
        image_dir: str | None = None,
        conf: float | None = None,
    ) -> JobState:
        with self._lock:
            job = JobState(
                job_id=uuid4().hex,
                job_type=job_type,
                output_dir=output_dir,
                owner=owner,
                image_dir=image_dir,
                conf=conf,
            )
            job.bump()
            self._jobs[job.job_id] = job
            return job

    def get_job(self, job_id: str, owner: str | None = None) -> JobState | None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return None
            if owner is not None and job.owner != owner:
                return None
            return job

    def list_jobs(self, owner: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            jobs = sorted(self._jobs.values(), key=lambda j: j.created_at, reverse=True)
            if owner is not None:
                jobs = [job for job in jobs if job.owner == owner]
            return [job.to_dict() for job in jobs]

    def delete_job(self, job_id: str, owner: str | None = None) -> bool:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return False
            if owner is not None and job.owner != owner:
                return False
            del self._jobs[job_id]
            return True

    def mark_running(self, job_id: str, total_images: int) -> None:
        with self._lock:
            job = self._jobs[job_id]
            job.status = "running"
            job.message = "Job running"
            job.error = None
            job.cancel_requested = False
            job.total_images = total_images
            job.started_at = datetime.utcnow()
            job.bump()

    def update_job(
        self,
        job_id: str,
        *,
        status: str | None = None,
        message: str | None = None,
        current_image: str | None = None,
        processed_images: int | None = None,
        total_images: int | None = None,
        skipped_images: int | None = None,
        failed_images: int | None = None,
        progress: float | None = None,
        error: str | None = None,
        finished_at: datetime | None = None,
        started_at: datetime | None = None,
        cancel_requested: bool | None = None,
    ) -> None:
        with self._lock:
            job = self._jobs[job_id]
            if status is not None:
                job.status = status
            if message is not None:
                job.message = message
            if current_image is not None:
                job.current_image = current_image
            if processed_images is not None:
                job.processed_images = processed_images
            if total_images is not None:
                job.total_images = total_images
            if skipped_images is not None:
                job.skipped_images = skipped_images
            if failed_images is not None:
                job.failed_images = failed_images
            if progress is not None:
                job.progress = max(0.0, min(100.0, progress))
            if error is not None:
                job.error = error
            if finished_at is not None:
                job.finished_at = finished_at
            if started_at is not None:
                job.started_at = started_at
            if cancel_requested is not None:
                job.cancel_requested = bool(cancel_requested)
            job.bump()

    def mark_annotating(
        self,
        job_id: str,
        *,
        total_images: int,
        processed_images: int = 0,
        progress: float = 0.0,
        message: str = "Manual annotation in progress",
        current_image: str | None = None,
    ) -> None:
        with self._lock:
            job = self._jobs[job_id]
            job.status = "annotating"
            job.message = message
            job.error = None
            job.cancel_requested = False
            job.total_images = max(0, int(total_images))
            job.processed_images = max(0, int(processed_images))
            job.progress = max(0.0, min(100.0, float(progress)))
            job.current_image = current_image
            if job.started_at is None:
                job.started_at = datetime.utcnow()
            job.finished_at = None
            job.bump()

    def add_result(self, job_id: str, result: dict[str, Any]) -> None:
        with self._lock:
            job = self._jobs[job_id]
            job.results.append(result)
            job.bump()

    def mark_completed(self, job_id: str, message: str = "Job completed") -> None:
        with self._lock:
            job = self._jobs[job_id]
            job.status = "completed"
            job.message = message
            job.progress = 100.0
            job.cancel_requested = False
            job.finished_at = datetime.utcnow()
            job.current_image = None
            job.bump()

    def mark_cleaned(
        self,
        job_id: str,
        message: str = "Job cleaned",
        results: list[dict[str, Any]] | None = None,
        processed_images: int | None = None,
        total_images: int | None = None,
    ) -> None:
        with self._lock:
            job = self._jobs[job_id]
            job.status = "cleaned"
            job.message = message
            job.progress = 100.0
            job.cancel_requested = False
            job.finished_at = datetime.utcnow()
            job.current_image = None
            if processed_images is not None:
                job.processed_images = max(0, int(processed_images))
            if total_images is not None:
                job.total_images = max(0, int(total_images))
            if isinstance(results, list):
                job.results = results
            job.bump()

    def mark_cleaning(
        self,
        job_id: str,
        message: str = "Refreshing cleaned previews",
        progress: float = 0.0,
        results: list[dict[str, Any]] | None = None,
        processed_images: int | None = None,
        total_images: int | None = None,
    ) -> None:
        with self._lock:
            job = self._jobs[job_id]
            job.status = "cleaning"
            job.message = message
            job.progress = max(0.0, min(100.0, float(progress)))
            job.cancel_requested = False
            job.current_image = None
            job.error = None
            if processed_images is not None:
                job.processed_images = max(0, int(processed_images))
            if total_images is not None:
                job.total_images = max(0, int(total_images))
            if isinstance(results, list):
                job.results = results
            job.bump()

    def mark_failed(self, job_id: str, error: str) -> None:
        with self._lock:
            job = self._jobs[job_id]
            job.status = "failed"
            job.error = error
            job.message = "Job failed"
            job.cancel_requested = False
            job.finished_at = datetime.utcnow()
            job.current_image = None
            job.bump()

    def request_cancel(self, job_id: str, owner: str | None = None) -> bool:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return False
            if owner is not None and job.owner != owner:
                return False

            if job.status in {"completed", "cleaned", "failed", "cancelled"}:
                return False
            if job.cancel_requested:
                return True

            job.cancel_requested = True
            if job.status == "queued":
                job.status = "cancelled"
                job.message = "Job cancelled before start"
                job.cancel_requested = False
                job.current_image = None
                job.finished_at = datetime.utcnow()
            elif job.status == "running":
                job.status = "cancelling"
                job.message = "Stop requested, cancelling..."
            else:
                job.message = "Stop requested"
            job.bump()
            return True

    def is_cancel_requested(self, job_id: str) -> bool:
        with self._lock:
            job = self._jobs.get(job_id)
            return bool(job.cancel_requested) if job is not None else False

    def mark_cancelled(self, job_id: str, message: str = "Job cancelled") -> None:
        with self._lock:
            job = self._jobs[job_id]
            job.status = "cancelled"
            job.message = message
            job.cancel_requested = False
            job.current_image = None
            job.finished_at = datetime.utcnow()
            job.bump()
