"""CPU-only download of the pinned Inkling model and vision projector."""

import hashlib

import modal

from inference.inkling_model import ASSETS, BUNDLE, MODEL_ID, MOUNT, REVISION, VOLUME_NAME
from inference.modal_runtime import runtime_image

app = modal.App("qwen-inkling-cache")
volume = modal.Volume.from_name(VOLUME_NAME, create_if_missing=True)


@app.function(
    image=runtime_image("download"),
    volumes={MOUNT: volume},
    timeout=3600,
    max_containers=1,
    retries=0,
)
def download() -> None:
    from huggingface_hub import hf_hub_download

    marker = BUNDLE / "READY"
    if marker.is_file() and all((BUNDLE / name).is_file() for name in ASSETS):
        return
    marker.unlink(missing_ok=True)
    for name, expected in ASSETS.items():
        asset = hf_hub_download(MODEL_ID, name, revision=REVISION, local_dir=BUNDLE)
        with open(asset, "rb") as file:
            actual = hashlib.file_digest(file, "sha256").hexdigest()
        if actual != expected:
            (BUNDLE / name).unlink()
            raise ValueError(f"Inkling asset failed checksum verification: {name}")
    volume.commit()
    marker.touch()
    volume.commit()
