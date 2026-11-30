import hashlib
import logging
import secrets
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from pydantic import ValidationError

from apps.api.cloud import GenerationFailed, Images, JobRunner, Rejected, Uncertain
from apps.api.database import Job, Jobs, utc_now
from apps.api.schemas import Completion, GenerationRequest, JobStatus, JobView
from inference.r2 import image_key
from inference.smoke import CFG, HEIGHT, STEPS, WIDTH

logger = logging.getLogger(__name__)
TERMINAL = {"COMPLETED", "FAILED"}


class DuplicateKey(Exception):
    pass


class QueueFull(Exception):
    pass


def after(seconds: int) -> str:
    return (datetime.now(UTC) + timedelta(seconds=seconds)).isoformat(timespec="microseconds")


def job_view(job: Job) -> JobView:
    completion = Completion.model_validate(job.completion) if job.completion else None
    return JobView(
        id=UUID(job.id),
        prompt=job.prompt,
        seed=str(job.seed),
        status=job.status,
        createdAt=datetime.fromisoformat(job.created_at),
        updatedAt=datetime.fromisoformat(job.updated_at),
        completedAt=completion.completed_at if completion else None,
        objectKey=job.object_key,
        inferenceDurationMs=round(completion.inference_seconds * 1000) if completion else None,
        error=job.error,
    )


class JobService:
    def __init__(self, jobs: Jobs, runner: JobRunner, images: Images, active_limit: int) -> None:
        self.jobs = jobs
        self.runner = runner
        self.images = images
        self.active_limit = active_limit

    def submit(self, request: GenerationRequest, key: str) -> Job:
        job_id = uuid4()
        now = utc_now()
        fingerprint = hashlib.sha256(request.model_dump_json().encode()).hexdigest()
        seed = request.seed if request.seed is not None else secrets.randbits(63)
        job, created = self.jobs.reserve(
            Job(
                id=str(job_id),
                idempotency_key=key,
                request_hash=fingerprint,
                prompt=request.prompt,
                seed=seed,
                status="SUBMITTING",
                created_at=now,
                updated_at=now,
                next_check_at=after(300),
            ),
            self.active_limit,
        )
        if job is None:
            raise QueueFull()
        if job.request_hash != fingerprint or job.deleted_at is not None:
            raise DuplicateKey()
        if not created:
            return job
        try:
            call_id = self.runner.submit(job_id, job.prompt, job.seed)
        except Rejected:
            self.jobs.acknowledge(
                job.id, {"status": "FAILED", "error": "Modal rejected submission."}
            )
        except Uncertain:
            logger.warning("modal_submission_unconfirmed job_id=%s", job.id)
            self.jobs.acknowledge(
                job.id,
                {
                    "status": "UNKNOWN",
                    "error": "Submission could not be confirmed.",
                    "next_check_at": utc_now(),
                },
            )
        else:
            self.jobs.acknowledge(
                job.id,
                {
                    "status": "PENDING",
                    "modal_call_id": call_id,
                    "next_check_at": utc_now(),
                    "error": None,
                },
            )
        return self.jobs.get(job.id) or job

    def refresh(self, job: Job) -> Job:
        if job.status in TERMINAL or job.next_check_at > utc_now():
            return job
        if job.status == "SUBMITTING":
            self.jobs.change(
                job, {"status": "UNKNOWN", "error": "Submission could not be confirmed."}
            )
            job = self.jobs.get(job.id) or job
        if not self.jobs.change(
            job, {"next_check_at": after(20 if job.status == "UNKNOWN" else 3)}
        ):
            return self.jobs.get(job.id) or job
        claimed = self.jobs.get(job.id)
        if claimed is None or claimed.status in TERMINAL:
            return claimed or job
        job = claimed
        job_id = UUID(job.id)
        failure: JobStatus = "UNKNOWN"
        error = "Generation outcome could not be confirmed."
        try:
            if job.modal_call_id:
                result = self.runner.poll(job.modal_call_id)
                if result is None:
                    self.jobs.change(job, {"status": "PENDING", "error": None})
                    return self.jobs.get(job.id) or job
                self.complete(job, result)
                return self.jobs.get(job.id) or job
        except GenerationFailed:
            failure = "FAILED"
            error = "Modal reported a generation failure."
        except Uncertain:
            pass

        try:
            stored = self.images.completion(job_id)
            if stored is not None:
                self.complete(job, stored)
                return self.jobs.get(job.id) or job
        except Uncertain:
            failure = "UNKNOWN"
            error = "R2 completion could not be verified."
        self.jobs.change(job, {"status": failure, "error": error, "next_check_at": after(20)})
        return self.jobs.get(job.id) or job

    def complete(self, job: Job, data: Mapping[str, object]) -> None:
        try:
            record = Completion.model_validate(data)
        except ValidationError:
            raise Uncertain("Invalid completion metadata.") from None
        expected_key = image_key(UUID(job.id))
        if (
            str(record.job_id) != job.id
            or (record.width, record.height, record.steps, record.true_cfg_scale, record.seed)
            != (WIDTH, HEIGHT, STEPS, CFG, job.seed)
            or data.get("object_key", expected_key) != expected_key
        ):
            raise Uncertain("Completion metadata does not match the job.")
        self.jobs.change(
            job,
            {
                "status": "COMPLETED",
                "object_key": expected_key,
                "completion": record.model_dump(mode="json"),
                "error": None,
            },
        )
