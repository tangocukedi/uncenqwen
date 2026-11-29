"""Run from the repository root with the Modal CLI. See README.md."""

import json
import os
from dataclasses import asdict
from pathlib import Path

import modal

from inference.cache import BASE_ID, MODEL_ID, VARIANT
from inference.modal_runtime import bundle, runtime_image, volume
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
gpu = os.getenv("MODAL_GPU_TYPE", "L4")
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
    # Check readiness through the Volume API before allocating the GPU.
    marker = (bundle.path / "READY").relative_to(bundle.root)
    try:
        list(volume.read_file(str(marker)))
    except FileNotFoundError as error:
        raise FileNotFoundError("Run the CPU download before starting the GPU.") from error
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
