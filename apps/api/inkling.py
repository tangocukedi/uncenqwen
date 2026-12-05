"""Validate Inkling requests and track private Modal invocations."""

import base64
import hmac
import re
import secrets
from typing import Annotated, Literal

import modal
from modal import exception
from pydantic import BaseModel, ConfigDict, StringConstraints

from apps.api.attachments import ENCODED_IMAGE_LIMIT, normalize_image
from inference.inkling_model import APP_NAME, IMAGE_PREFIX, InklingAnswer


class InklingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    prompt: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
    imageBase64: (
        Annotated[str, StringConstraints(min_length=1, max_length=ENCODED_IMAGE_LIMIT)] | None
    ) = None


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
        url = None
        if request.imageBase64 is not None:
            url = IMAGE_PREFIX + base64.b64encode(normalize_image(request.imageBase64)).decode()
        try:
            worker = modal.Cls.from_name(APP_NAME, "Inkling")()
            call: modal.FunctionCall[InklingAnswer] = worker.answer.spawn(request.prompt, url)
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
            text = result.get("text")
            truncated = result.get("truncated")
            if isinstance(text, str) and isinstance(truncated, bool):
                if text.strip():
                    return InklingReply(status="COMPLETED", text=text, truncated=truncated)
                if truncated:
                    return InklingReply(
                        status="FAILED",
                        error="Inkling reached its limit before returning an answer.",
                    )
        return InklingReply(status="FAILED", error="Inkling returned an empty answer.")
