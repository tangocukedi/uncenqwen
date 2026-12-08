from datetime import UTC, datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from apps.api.attachments import ENCODED_IMAGE_LIMIT
from inference.smoke import CFG, HEIGHT, STEPS, WIDTH
from inference.video_model import DEFAULT_FRAMES, VideoFrames

JobStatus = Literal["SUBMITTING", "PENDING", "COMPLETED", "FAILED", "UNKNOWN"]


MediaKind = Literal["image", "video"]


class GenerationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    prompt: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
    negativePrompt: Literal[" "] = " "
    width: int = WIDTH
    height: int = HEIGHT
    steps: int = STEPS
    seed: int | None = Field(default=None, ge=0, lt=2**63)
    guidanceScale: float = CFG

    @field_validator("seed", mode="before", json_schema_input_type=int | str | None)
    @classmethod
    def parse_decimal_seed(cls, value: object) -> object:
        if isinstance(value, str):
            if not (1 <= len(value) <= 19 and value.isascii() and value.isdecimal()):
                raise ValueError("Seed must be a decimal integer between 0 and 2^63 - 1.")
            return int(value)
        return value

    @model_validator(mode="after")
    def check_baseline(self) -> Self:
        if (self.width, self.height, self.steps, self.guidanceScale) != (WIDTH, HEIGHT, STEPS, CFG):
            raise ValueError("Use 768 × 1152, 35 steps, and guidanceScale 5.0.")
        return self


class VideoRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    prompt: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
    imageBase64: (
        Annotated[str, StringConstraints(min_length=1, max_length=ENCODED_IMAGE_LIMIT)] | None
    ) = None

    numFrames: VideoFrames = DEFAULT_FRAMES


class MediaCompletion(BaseModel):
    job_id: UUID
    completed_at: datetime
    model: str
    model_revision: str
    seed: int
    inference_seconds: float = Field(ge=0, allow_inf_nan=False)

    @model_validator(mode="after")
    def check_timestamp(self) -> Self:
        if self.completed_at.tzinfo is None:
            raise ValueError("Completion timestamp must include a timezone.")
        self.completed_at = self.completed_at.astimezone(UTC)
        return self


class Completion(MediaCompletion):
    base_revision: str
    variant: str
    width: int
    height: int
    steps: int
    true_cfg_scale: float
    gpu_name: str
    load_seconds: float = Field(ge=0, allow_inf_nan=False)


class JobView(BaseModel):
    id: UUID
    prompt: str
    seed: str
    status: JobStatus
    createdAt: datetime
    updatedAt: datetime
    completedAt: datetime | None
    objectKey: str | None
    numFrames: int | None
    inferenceDurationMs: int | None
    error: str | None


class ImageLink(BaseModel):
    imageUrl: str
    expiresInSeconds: int


class VideoLink(BaseModel):
    videoUrl: str
    expiresInSeconds: int
