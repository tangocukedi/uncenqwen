"""Run from the repository root with the Modal CLI. See README.md."""

import json
import os
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import cast
from uuid import UUID, uuid4

import modal

from inference.cache import BASE_ID, MODEL_ID, VARIANT
from inference.modal_runtime import bundle, runtime_image, volume
from inference.r2 import R2_ENV, R2Storage
from inference.r2_smoke import verify_private_download
from inference.smoke import (
    CFG,
    DEFAULT_PROMPT,
    HEIGHT,
    STEPS,
    WIDTH,
    Result,
    save_png,
    validate_inputs,
)

app = modal.App(os.getenv("MODAL_APP_NAME", "qwen-image-poc"))
gpu = os.getenv("MODAL_GPU_TYPE", "A10")
idle_seconds = int(os.getenv("MODAL_SCALEDOWN_SECONDS", "30"))


@app.cls(
    image=runtime_image("gpu", HF_HUB_OFFLINE="1"),
    gpu=gpu,
    memory=49152,
    volumes={"/models": volume.with_mount_options(read_only=True)},
    min_containers=0,
    max_containers=1,
    scaledown_window=idle_seconds,
    startup_timeout=600,
    timeout=600,
    retries=0,
)
class Inference:
    @modal.enter()
    def load(self) -> None:
        from inference.worker import QwenWorker

        self.worker = QwenWorker(bundle)

    @modal.method()
    def generate(self, prompt: str, seed: int) -> Result:
        return self.worker.generate(prompt, seed)

    @modal.method()
    def generate_to_r2(self, job_id: UUID, prompt: str, seed: int) -> dict[str, str]:
        storage = R2Storage.from_env()
        result = self.worker.generate(prompt, seed)
        metadata = {
            **{name: str(value) for name, value in asdict(result.measurement).items()},
            "job_id": str(job_id),
            "completed_at": datetime.now(UTC).isoformat(),
            "model": MODEL_ID,
            "model_revision": bundle.model_revision,
            "base_revision": bundle.base_revision,
            "variant": VARIANT,
            "width": str(WIDTH),
            "height": str(HEIGHT),
            "seed": str(seed),
            "steps": str(STEPS),
            "true_cfg_scale": str(CFG),
        }
        return {**metadata, "object_key": storage.upload_image(job_id, result.png, metadata)}


def require_model_cache() -> None:
    marker = (bundle.path / "READY").relative_to(bundle.root)
    try:
        list(volume.read_file(str(marker)))
    except FileNotFoundError as error:
        raise FileNotFoundError("Run the CPU download before starting the GPU.") from error


@app.local_entrypoint()
def smoke(
    prompt: str = DEFAULT_PROMPT,
    seed: int = 42,
    output: str = "artifacts/smoke.png",
) -> None:
    validate_inputs(prompt, seed)
    path = Path(output)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise FileExistsError(f"Choose an unused output path: {path}")
    require_model_cache()
    result = Inference().generate.remote(prompt, seed)
    save_png(result.png, path)
    print(
        json.dumps(
            {
                **asdict(result.measurement),
                "output": str(path),
                "model": MODEL_ID,
                "model_revision": bundle.model_revision,
                "base": BASE_ID,
                "base_revision": bundle.base_revision,
                "variant": VARIANT,
                "requested_gpu": gpu,
                "seed": seed,
                "steps": STEPS,
                "true_cfg_scale": CFG,
                "width": WIDTH,
                "height": HEIGHT,
            },
            indent=2,
        )
    )


@app.local_entrypoint()
def smoke_r2(
    prompt: str = DEFAULT_PROMPT,
    seed: int = 42,
    output: str = "artifacts/smoke-r2.png",
) -> None:
    r2_secret_name = os.getenv("MODAL_R2_SECRET_NAME")
    if not r2_secret_name:
        raise ValueError("Set MODAL_R2_SECRET_NAME to the configured Modal Secret.")
    validate_inputs(prompt, seed)
    storage = R2Storage.from_env()
    path = Path(output)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise FileExistsError(f"Choose an unused output path: {path}")
    require_model_cache()
    job_id = uuid4()
    print(f"R2 smoke job {job_id}", flush=True)
    # Bind the Secret to this invocation so the worker can import the static class
    # without depending on the local CLI environment.
    secret = modal.Secret.from_name(r2_secret_name, required_keys=list(R2_ENV))
    # Modal's decorator preserves the user class in type hints but returns a Cls.
    worker = cast(modal.Cls, Inference).with_options(secrets=[secret])()
    metadata: dict[str, str] = worker.generate_to_r2.remote(job_id, prompt, seed)
    print(json.dumps(metadata, indent=2), flush=True)
    verify_private_download(storage, job_id, path)
    print(json.dumps({"output": str(path), "unsigned_access": "denied"}, indent=2))
