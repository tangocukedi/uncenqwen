"""Validate Inkling requests and track private Modal invocations."""

import base64
import hmac
import re
import secrets
from typing import Annotated, Literal

import modal
from modal import exception
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from apps.api.attachments import ENCODED_IMAGE_LIMIT, normalize_image
from inference.inkling_model import (
    APP_NAME,
    FRAME_LOOP,
    IMAGE_PREFIX,
    InklingAnswer,
    InklingFailure,
    InklingTurn,
)


class InklingQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    prompt: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    imageBase64: (
        Annotated[str, StringConstraints(min_length=1, max_length=ENCODED_IMAGE_LIMIT)] | None
    ) = None


class InklingExchange(InklingQuestion):
    answer: Annotated[str, StringConstraints(min_length=1, strip_whitespace=True)]


class InklingRequest(InklingQuestion):
    history: list[InklingExchange] = Field(default_factory=list)


def inline_jpeg(encoded: str | None) -> str | None:
    if encoded is None:
        return None
    return IMAGE_PREFIX + base64.b64encode(normalize_image(encoded)).decode("ascii")


class InklingReply(BaseModel):
    status: Literal["PENDING", "COMPLETED", "FAILED"]
    text: str | None = None
    error: str | None = None
    truncated: bool = False


class InklingSubmission(BaseModel):
    id: str


class InklingUnavailable(Exception):
    pass


class InklingNotFound(Exception):
    pass


class InklingJobs:
    def __init__(self) -> None:
        self._key = secrets.token_bytes(32)

    def _sign(self, call_id: str) -> str:
        return hmac.digest(self._key, call_id.encode("ascii"), "sha256").hex()

    def submit(self, request: InklingRequest) -> InklingSubmission:
        url = inline_jpeg(request.imageBase64)
        history: list[InklingTurn] = [
            {
                "prompt": turn.prompt,
                "image_url": inline_jpeg(turn.imageBase64),
                "answer": turn.answer,
            }
            for turn in request.history
            if FRAME_LOOP not in turn.answer
        ]
        try:
            worker = modal.Cls.from_name(APP_NAME, "Inkling")()
            call: modal.FunctionCall[InklingAnswer | InklingFailure]
            if history:
                call = worker.answer.spawn(request.prompt, url, history)
            else:
                call = worker.answer.spawn(request.prompt, url)
        except (exception.NotFoundError, exception.AuthError, exception.PermissionDeniedError):
            raise InklingUnavailable("The Inkling Modal deployment is unavailable.") from None
        except (exception.Error, TimeoutError):
            raise InklingUnavailable(
                "Inkling submission could not be confirmed. Check Modal before submitting again."
            ) from None
        return InklingSubmission(id=f"{call.object_id}.{self._sign(call.object_id)}")

    def poll(self, ticket: str) -> InklingReply:
        call_id, _, signature = ticket.partition(".")
        if (
            not re.fullmatch(r"fc-[A-Za-z0-9]{1,64}", call_id)
            or not re.fullmatch(r"[0-9a-f]{64}", signature)
            or not hmac.compare_digest(self._sign(call_id), signature)
        ):
            raise InklingNotFound("This Inkling session is no longer available.")
        try:
            result: object = modal.FunctionCall.from_id(call_id).get(timeout=0)
        except (exception.OutputExpiredError, exception.NotFoundError):
            return InklingReply(status="FAILED", error="The Inkling result is no longer available.")
        except (exception.FunctionTimeoutError, exception.RemoteError):
            return InklingReply(status="FAILED", error="Inkling could not finish the request.")
        except TimeoutError:
            return InklingReply(status="PENDING")
        except exception.Error:
            raise InklingUnavailable("Inkling status is temporarily unavailable.") from None
        except Exception:
            return InklingReply(status="FAILED", error="Inkling could not finish the request.")
        if isinstance(result, str) and result.strip():
            return InklingReply(status="COMPLETED", text=result)
        if isinstance(result, dict):
            if result.get("error") == "no_visible_reply":
                return InklingReply(
                    status="FAILED", error="Inkling stopped without producing a visible reply."
                )
            if result.get("error") == "context_length":
                return InklingReply(
                    status="FAILED",
                    error="This conversation exceeds Inkling’s 8,192-token context window. "
                    "Shorten your question or start a new chat.",
                )
            text = result.get("text")
            truncated = result.get("truncated")
            if isinstance(text, str) and isinstance(truncated, bool):
                # Older workers could mark a loop of control tokens as a completed answer.
                if FRAME_LOOP in text:
                    text = text.partition(FRAME_LOOP)[0].strip()
                    truncated = True
                if text.strip():
                    return InklingReply(status="COMPLETED", text=text, truncated=truncated)
                if truncated:
                    return InklingReply(
                        status="FAILED",
                        error="Inkling ran out of tokens before producing a visible reply. "
                        "Try a shorter question, or start a new chat to free up context.",
                    )
        return InklingReply(status="FAILED", error="Inkling returned an empty answer.")
