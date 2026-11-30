from datetime import UTC, datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from inference.smoke import CFG, HEIGHT, STEPS, WIDTH

JobStatus = Literal["SUBMITTING", "PENDING", "COMPLETED", "FAILED", "UNKNOWN"]


class GenerationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    prompt: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
    negativePrompt: Literal[" "] = " "
    width: int = WIDTH
    height: int = HEIGHT
    steps: int = STEPS
    seed: int | None = Field(default=None, ge=0, lt=2**63)
    guidanceScale: float = CFG

    @model_validator(mode="after")
    def check_baseline(self) -> Self:
        if (self.width, self.height, self.steps, self.guidanceScale) != (WIDTH, HEIGHT, STEPS, CFG):
            raise ValueError("Use 768 × 1152, 35 steps, and guidanceScale 5.0.")
        return self


class Completion(BaseModel):
    job_id: UUID
    completed_at: datetime
    model: str
    model_revision: str
    base_revision: str
    variant: str
    width: int
    height: int
    seed: int
    steps: int
    true_cfg_scale: float
    gpu_name: str
    inference_seconds: float = Field(ge=0, allow_inf_nan=False)
    load_seconds: float = Field(ge=0, allow_inf_nan=False)

    @model_validator(mode="after")
    def check_timestamp(self) -> Self:
        if self.completed_at.tzinfo is None:
            raise ValueError("Completion timestamp must include a timezone.")
        self.completed_at = self.completed_at.astimezone(UTC)
        return self


class JobView(BaseModel):
    id: UUID
    status: JobStatus
    createdAt: datetime
    updatedAt: datetime
    completedAt: datetime | None
    objectKey: str | None
    inferenceDurationMs: int | None
    error: str | None


class ImageLink(BaseModel):
    imageUrl: str
    expiresInSeconds: int
