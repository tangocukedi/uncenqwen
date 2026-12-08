"""Validate Chat requests and track private Modal invocations."""

import base64
import hmac
import re
import secrets
from typing import Annotated, Literal

import modal
from modal import exception
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from apps.api.attachments import ENCODED_IMAGE_LIMIT, normalize_image
from inference.chat_model import (
    APP_NAME,
    IMAGE_PREFIX,
    ChatAnswer,
    ChatFailure,
    ChatTurn,
)


class ChatQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    prompt: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    imageBase64: (
        Annotated[str, StringConstraints(min_length=1, max_length=ENCODED_IMAGE_LIMIT)] | None
    ) = None


class ChatExchange(ChatQuestion):
    answer: Annotated[str, StringConstraints(min_length=1, strip_whitespace=True)]


class ChatRequest(ChatQuestion):
    history: list[ChatExchange] = Field(default_factory=list)


def inline_jpeg(encoded: str | None) -> str | None:
    if encoded is None:
        return None
    return IMAGE_PREFIX + base64.b64encode(normalize_image(encoded)).decode("ascii")


class ChatReply(BaseModel):
    status: Literal["PENDING", "COMPLETED", "FAILED"]
    text: str | None = None
    error: str | None = None
    truncated: bool = False


class ChatSubmission(BaseModel):
    id: str


class ChatUnavailable(Exception):
    pass


class ChatNotFound(Exception):
    pass


class ChatJobs:
    def __init__(self) -> None:
        self._key = secrets.token_bytes(32)

    def _sign(self, call_id: str) -> str:
        return hmac.digest(self._key, call_id.encode("ascii"), "sha256").hex()

    def submit(self, request: ChatRequest) -> ChatSubmission:
        url = inline_jpeg(request.imageBase64)
        history: list[ChatTurn] = [
            {
                "prompt": turn.prompt,
                "image_url": inline_jpeg(turn.imageBase64),
                "answer": turn.answer,
            }
            for turn in request.history
        ]
        try:
            worker = modal.Cls.from_name(APP_NAME, "Chat")()
            call: modal.FunctionCall[ChatAnswer | ChatFailure]
            if history:
                call = worker.answer.spawn(request.prompt, url, history)
            else:
                call = worker.answer.spawn(request.prompt, url)
        except (exception.NotFoundError, exception.AuthError, exception.PermissionDeniedError):
            raise ChatUnavailable("The Chat Modal deployment is unavailable.") from None
        except (exception.Error, TimeoutError):
            raise ChatUnavailable(
                "Chat submission could not be confirmed. Check Modal before submitting again."
            ) from None
        return ChatSubmission(id=f"{call.object_id}.{self._sign(call.object_id)}")

    def poll(self, ticket: str) -> ChatReply:
        call_id, _, signature = ticket.partition(".")
        if (
            not re.fullmatch(r"fc-[A-Za-z0-9]{1,64}", call_id)
            or not re.fullmatch(r"[0-9a-f]{64}", signature)
            or not hmac.compare_digest(self._sign(call_id), signature)
        ):
            raise ChatNotFound("This Chat session is no longer available.")
        try:
            result: object = modal.FunctionCall.from_id(call_id).get(timeout=0)
        except (exception.OutputExpiredError, exception.NotFoundError):
            return ChatReply(status="FAILED", error="The Chat result is no longer available.")
        except (exception.FunctionTimeoutError, exception.RemoteError):
            return ChatReply(status="FAILED", error="Chat could not finish the request.")
        except TimeoutError:
            return ChatReply(status="PENDING")
        except exception.Error:
            raise ChatUnavailable("Chat status is temporarily unavailable.") from None
        except Exception:
            return ChatReply(status="FAILED", error="Chat could not finish the request.")
        if isinstance(result, str) and result.strip():
            return ChatReply(status="COMPLETED", text=result)
        if isinstance(result, dict):
            if result.get("error") == "no_visible_reply":
                return ChatReply(
                    status="FAILED", error="Chat stopped without producing a visible reply."
                )
            if result.get("error") == "context_length":
                return ChatReply(
                    status="FAILED",
                    error="This conversation exceeds Chat’s 8,192-token context window. "
                    "Shorten your question or start a new chat.",
                )
            text = result.get("text")
            truncated = result.get("truncated")
            if isinstance(text, str) and isinstance(truncated, bool):
                if text.strip():
                    return ChatReply(status="COMPLETED", text=text, truncated=truncated)
                if truncated:
                    return ChatReply(
                        status="FAILED",
                        error="Chat ran out of tokens before producing a visible reply. "
                        "Try a shorter question, or start a new chat to free up context.",
                    )
        return ChatReply(status="FAILED", error="Chat returned an empty answer.")
