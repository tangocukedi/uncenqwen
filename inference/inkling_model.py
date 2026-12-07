"""Pinned assets and identifiers for the private Inkling worker."""

from pathlib import Path
from typing import Literal, TypedDict

MODEL_ID = "AtomicChat/Inkling-2-Mini-Uncensored-GGUF"
REVISION = "08c8d66f208fc48bb0d801cd5374e38fc691cfd3"
WEIGHTS = "Inkling-2-Mini-Uncensored-AD-IQ2_M.gguf"
PROJECTOR = "mmproj-Inkling-2-Mini-Uncensored-F16.gguf"
ASSETS = {
    WEIGHTS: "fca99d488bff5d401c8bc6b0110c5377c743f0ffb3a6d19c1ae4a3b9071fa2cd",
    PROJECTOR: "5a72e0b6e2bef13c3f455f4edb85df0c752b92ff76ab46af879eae088163efe6",
}
MOUNT = "/inkling-models"
BUNDLE = Path(MOUNT) / REVISION
VOLUME_NAME = "inkling-model-cache"
APP_NAME = "qwen-inkling"
ALIAS = "inkling-2-mini"
IMAGE_PREFIX = "data:image/jpeg;base64,"


# Two consecutive empty Inkling reasoning frames identify the observed decoding loop.
EMPTY_FRAME = "<|message_model|><|content_thinking|><|end_message|>"
FRAME_LOOP = EMPTY_FRAME * 2


class InklingAnswer(TypedDict):
    text: str
    truncated: bool


class InklingTurn(TypedDict):
    prompt: str
    image_url: str | None
    answer: str


class InklingFailure(TypedDict):
    error: Literal["context_length", "no_visible_reply"]
