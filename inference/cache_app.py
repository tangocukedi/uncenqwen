"""CPU-only cache preparation, independent of GPU registration and billing eligibility."""

import os

import modal

from inference.cache import prepare_bundle
from inference.modal_runtime import bundle, runtime_image, volume

app = modal.App(os.getenv("MODAL_APP_NAME", "qwen-image-poc") + "-cache")


@app.function(
    image=runtime_image("download"),
    volumes={"/models": volume},
    timeout=3600,
    max_containers=1,
    retries=0,
)
def download() -> None:
    prepare_bundle(bundle, volume.commit)
