"""A pair of immutable Hugging Face revisions forms one offline inference bundle."""

import hashlib
import os
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

BASE_ID = "Qwen/Qwen-Image-2.1"
MODEL_ID = "chatrlabs/Qwen-Image-2.1-Uncensored-Omni-Quantized"
BASE_REVISION = "d26bb61231c349cf6b7896fa83353113880e1ba3"
MODEL_REVISION = "af0343c259513913de8056af85819c70f627d681"
VARIANT = "qwen-image-2.1-step90000-Q5_K_M.gguf"
GGUF_SHA256 = "5f577a47d0c53f524e4bc379aa12dc7dc85c8746379e95e0b6b71bf18f09b62e"
BASE_FILES = (
    "model_index.json",
    "transformer/config.json",
    "scheduler/scheduler_config.json",
    "vae/config.json",
    "vae/diffusion_pytorch_model.safetensors",
    "processor/added_tokens.json",
    "processor/chat_template.jinja",
    "processor/merges.txt",
    "processor/preprocessor_config.json",
    "processor/special_tokens_map.json",
    "processor/tokenizer.json",
    "processor/tokenizer_config.json",
    "processor/video_preprocessor_config.json",
    "processor/vocab.json",
    "text_encoder/config.json",
    "text_encoder/generation_config.json",
    "text_encoder/model.safetensors.index.json",
    *(f"text_encoder/model-{i:05d}-of-00004.safetensors" for i in range(1, 5)),
)


@dataclass(frozen=True)
class Bundle:
    root: Path
    base_revision: str
    model_revision: str

    def __post_init__(self) -> None:
        for sha in (self.base_revision, self.model_revision):
            if not re.fullmatch(r"[0-9a-f]{40}", sha):
                raise ValueError("Model revisions must be full, lowercase Git commit hashes.")

    @property
    def path(self) -> Path:
        return self.root / self.base_revision / self.model_revision

    def require_complete(self) -> None:
        if not (self.path / "READY").is_file():
            raise FileNotFoundError("Model cache is incomplete. Run the CPU download first.")
        self.check_files()

    def check_files(self) -> None:
        for file in (self.path / VARIANT, *(self.path / "base" / name for name in BASE_FILES)):
            if not file.is_file() or file.stat().st_size == 0:
                raise FileNotFoundError(f"Missing or empty model component: {file.name}")


def configured_bundle() -> Bundle:
    return Bundle(
        Path("/models"),
        os.getenv("BASE_REVISION", BASE_REVISION),
        os.getenv("MODEL_REVISION", MODEL_REVISION),
    )


def fetch_file(repo: str, revision: str, filename: str, destination: Path) -> None:
    from huggingface_hub import hf_hub_download

    hf_hub_download(repo, filename, revision=revision, local_dir=destination)


def prepare_bundle(
    bundle: Bundle,
    commit: Callable[[], None],
    fetch: Callable[[str, str, str, Path], None] = fetch_file,
) -> None:
    """Persist complete files before publishing the readiness marker."""
    marker = bundle.path / "READY"
    if marker.exists():
        try:
            bundle.check_files()
        except FileNotFoundError:
            marker.unlink()
            commit()
        else:
            commit()
            return

    for filename in BASE_FILES:
        fetch(BASE_ID, bundle.base_revision, filename, bundle.path / "base")
    fetch(MODEL_ID, bundle.model_revision, VARIANT, bundle.path)
    bundle.check_files()
    if bundle.model_revision == MODEL_REVISION:
        with (bundle.path / VARIANT).open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != GGUF_SHA256:
                (bundle.path / VARIANT).unlink()
                raise ValueError("The cached GGUF failed its pinned SHA-256 check.")
    commit()
    marker.touch()
    commit()
