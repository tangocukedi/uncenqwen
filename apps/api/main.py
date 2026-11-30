import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated
from uuid import UUID

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import inspect
from starlette.middleware.trustedhost import TrustedHostMiddleware

from apps.api.cloud import Images, JobRunner, ModalRunner, R2Images
from apps.api.database import Job, Jobs, database_engine, utc_now
from apps.api.inkling import (
    InklingJobs,
    InklingNotFound,
    InklingReply,
    InklingRequest,
    InklingSubmission,
    InklingUnavailable,
    InvalidImage,
)
from apps.api.jobs import TERMINAL, DuplicateKey, JobService, QueueFull, job_view
from apps.api.schemas import GenerationRequest, ImageLink, JobView
from inference.r2 import URL_TTL_SECONDS

IdempotencyKey = Annotated[
    str, Header(alias="Idempotency-Key", pattern=r"^[A-Za-z0-9._:-]{1,128}$")
]
STORAGE_ERRORS = (ClientError, BotoCoreError, ValueError)


def create_app(
    database_url: str,
    runner: JobRunner,
    images: Images,
    *,
    cloud_enabled: bool = False,
    inkling_enabled: bool = False,
    active_limit: int = 4,
) -> FastAPI:
    if active_limit <= 0:
        raise ValueError("The active job limit must be positive.")
    engine = database_engine(database_url)
    jobs = Jobs(engine)
    service = JobService(jobs, runner, images, active_limit)
    inkling_jobs = InklingJobs()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        try:
            has_job_table = await run_in_threadpool(
                lambda: inspect(engine).has_table(Job.__tablename__)
            )
            if not has_job_table:
                raise RuntimeError(
                    "The SQLite job schema is missing. Run 'alembic upgrade head' "
                    "with the same DATABASE_URL and env file as the API."
                )
            yield
        finally:
            await run_in_threadpool(engine.dispose)

    app = FastAPI(title="Qwen Image API", lifespan=lifespan, max_body_size=6 * 1024 * 1024)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_: Request, error: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "detail": [
                    {"loc": entry["loc"], "msg": entry["msg"], "type": entry["type"]}
                    for entry in error.errors()
                ]
            },
        )

    def find(job_id: UUID) -> Job:
        job = jobs.get(str(job_id))
        if job is None:
            raise HTTPException(404, "Job not found.")
        return job

    def require_cloud() -> None:
        if not cloud_enabled:
            raise HTTPException(503, "Cloud operations are disabled.")

    def check_origin(request: Request) -> None:
        origin = request.headers.get("origin")
        if origin is not None and origin != f"{request.url.scheme}://{request.url.netloc}":
            raise HTTPException(403, "Cross-origin requests are disabled.")

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/api/inkling", status_code=202)
    def inkling(payload: InklingRequest, request: Request, response: Response) -> InklingSubmission:
        check_origin(request)
        if not inkling_enabled:
            raise HTTPException(503, "Inkling cloud inference is disabled.")
        try:
            submission = inkling_jobs.submit(payload)
        except InvalidImage as error:
            raise HTTPException(422, str(error)) from None
        except InklingUnavailable as error:
            raise HTTPException(503, str(error)) from None
        response.headers["Cache-Control"] = "no-store"
        return submission

    @app.get("/api/inkling/{ticket}")
    def inkling_status(ticket: str, request: Request, response: Response) -> InklingReply:
        check_origin(request)
        try:
            reply = inkling_jobs.poll(ticket)
        except InklingNotFound as error:
            raise HTTPException(404, str(error)) from None
        except InklingUnavailable as error:
            raise HTTPException(503, str(error)) from None
        response.headers["Cache-Control"] = "no-store"
        return reply

    @app.post("/api/jobs", status_code=202)
    def submit(
        payload: GenerationRequest, key: IdempotencyKey, request: Request, response: Response
    ) -> JobView:
        check_origin(request)
        require_cloud()
        try:
            job = service.submit(payload, key)
        except DuplicateKey:
            raise HTTPException(409, "The idempotency key is already in use.") from None
        except QueueFull:
            raise HTTPException(
                429, "The job queue is full.", headers={"Retry-After": "3"}
            ) from None
        response.headers["Location"] = f"/api/jobs/{job.id}"
        return job_view(job)

    @app.get("/api/jobs")
    def history(
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
        offset: Annotated[int, Query(ge=0)] = 0,
    ) -> list[JobView]:
        return [job_view(job) for job in jobs.history(offset, limit)]

    @app.get("/api/jobs/{job_id}")
    def get_job(job_id: UUID, request: Request, response: Response) -> JobView:
        check_origin(request)
        job = find(job_id)
        if cloud_enabled:
            job = service.refresh(job)
        if job.status not in TERMINAL:
            response.headers["Retry-After"] = "20" if job.status == "UNKNOWN" else "3"
        return job_view(job)

    @app.get("/api/jobs/{job_id}/image-url")
    def image_url(
        job_id: UUID, request: Request, response: Response, download: bool = False
    ) -> ImageLink:
        check_origin(request)
        require_cloud()
        job = find(job_id)
        if job.status != "COMPLETED":
            raise HTTPException(409, "The job has no completed image.")
        try:
            url = images.presign(job_id, download=download)
        except STORAGE_ERRORS:
            raise HTTPException(502, "The image URL could not be signed.") from None
        response.headers["Cache-Control"] = "no-store"
        return ImageLink(imageUrl=url, expiresInSeconds=URL_TTL_SECONDS)

    @app.delete("/api/jobs/{job_id}", status_code=204)
    def delete_job(job_id: UUID, request: Request) -> Response:
        check_origin(request)
        require_cloud()
        job = find(job_id)
        if job.status not in TERMINAL:
            raise HTTPException(409, "Only terminal jobs can be deleted.")
        if job.object_key:
            try:
                images.delete(job_id)
            except STORAGE_ERRORS:
                raise HTTPException(502, "Image deletion could not be confirmed.") from None
        jobs.change(job, {"deleted_at": utc_now()})
        return Response(status_code=204)

    return app


app = create_app(
    os.getenv("DATABASE_URL", "sqlite:///./qwen-jobs.db"),
    ModalRunner(),
    R2Images(),
    cloud_enabled=os.getenv("QWEN_API_ENABLE_CLOUD") == "1",
    inkling_enabled=os.getenv("QWEN_API_ENABLE_INKLING") == "1",
)
