"""Pinned assets and identifiers for the private Chat worker."""

from pathlib import Path
from typing import Literal, TypedDict

MODEL_ID = "AtomicChat/Qwen4-35B-A3B-Uncensored-GGUF"
REVISION = "cb97aa6be37ff09aab4cbb231e0af001b27f2e98"
WEIGHTS = "Qwen4-35B-A3B-Uncensored-AD-IQ4_XS.gguf"
PROJECTOR = "mmproj-Qwen4-35B-A3B-F16.gguf"
ASSETS = {
    WEIGHTS: "b67d10ea4ec58280bf634092cd95f41dd3ae76c2cafde725998525240286f30b",
    PROJECTOR: "2cbab98319622627295d8bc182e79e504e5417c868633119fe1c0037561f1855",
}
MOUNT = "/chat-models"
BUNDLE = Path(MOUNT) / REVISION
VOLUME_NAME = "qwen4-chat-model-cache"
APP_NAME = "qwen-chat"
ALIAS = "qwen4-35b-a3b"
IMAGE_PREFIX = "data:image/jpeg;base64,"


class ChatAnswer(TypedDict):
    text: str
    truncated: bool


class ChatTurn(TypedDict):
    prompt: str
    image_url: str | None
    answer: str


class ChatFailure(TypedDict):
    error: Literal["context_length", "no_visible_reply"]
