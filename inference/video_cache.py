"""Prepare only the Diffusers components for text and first-frame generation."""

import modal

from inference.modal_runtime import runtime_image
from inference.video_model import BUNDLE, MODEL_ID, MOUNT, REVISION, VOLUME_NAME

app = modal.App("studio-minimax-h3-cache")
volume = modal.Volume.from_name(VOLUME_NAME, create_if_missing=True)
COMPONENTS = (
    "transformer",
    "text_encoder",
    "vae",
    "audio_vae",
    "scheduler",
    "audio_scheduler",
    "tokenizer",
    "processor",
)


@app.function(
    image=runtime_image("download", H3_MODEL_REVISION=REVISION),
    volumes={MOUNT: volume},
    timeout=14400,
    max_containers=1,
    retries=0,
)
def download() -> None:
    from huggingface_hub import snapshot_download

    marker = BUNDLE / "READY"
    if marker.is_file():
        return
    snapshot_download(
        MODEL_ID,
        revision=REVISION,
        local_dir=BUNDLE,
        allow_patterns=[
            "modular_model_index.json",
            "model_index.json",
            "LICENSE",
            *(f"{part}/*" for part in COMPONENTS),
        ],
    )
    volume.commit()
    marker.touch()
    volume.commit()
