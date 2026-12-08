"""Private MiniMax-H3 video generation with a cached BF16 pipeline."""

import os
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from uuid import UUID

import modal
from PIL import Image

from inference.modal_runtime import runtime_image
from inference.r2 import R2Storage
from inference.video_model import (
    APP_NAME,
    BUNDLE,
    DEFAULT_FRAMES,
    FPS,
    FRAME_OPTIONS,
    MODEL_ID,
    MOUNT,
    REVISION,
    VOLUME_NAME,
)

app = modal.App(APP_NAME)
volume = modal.Volume.from_name(VOLUME_NAME)


@app.cls(
    image=runtime_image("video", HF_HUB_OFFLINE="1", H3_MODEL_REVISION=REVISION),
    gpu=os.getenv("H3_GPU_TYPE", "A100-80GB"),
    memory=196608,
    volumes={MOUNT: volume.with_mount_options(read_only=True)},
    min_containers=0,
    max_containers=1,
    scaledown_window=30,
    startup_timeout=1200,
    timeout=5400,
    retries=0,
)
class VideoInference:
    @modal.enter()
    def load(self) -> None:
        import torch
        from diffusers import ComponentsManager, ModularPipeline

        if not (BUNDLE / "READY").is_file():
            raise RuntimeError("Prepare the MiniMax-H3 model cache before inference.")
        manager = ComponentsManager()
        self.pipe = ModularPipeline.from_pretrained(str(BUNDLE), components_manager=manager)
        self.pipe.load_components(workflow="fl2va", dtype=torch.bfloat16)
        manager.enable_auto_cpu_offload(device="cuda", memory_reserve_margin="12GB")

    @modal.method()
    def generate_to_r2(
        self,
        job_id: UUID,
        prompt: str,
        seed: int,
        frame: bytes | None,
        num_frames: int = DEFAULT_FRAMES,
    ) -> dict[str, str]:
        import torch
        from diffusers.utils.export_utils import encode_video

        if not prompt.strip() or len(prompt) > 4000 or not 0 <= seed < 2**63:
            raise ValueError("Invalid video generation parameters.")
        if num_frames not in FRAME_OPTIONS:
            raise ValueError("Unsupported video duration.")
        image = None
        if frame is not None:
            with Image.open(BytesIO(frame), formats=["JPEG"]) as source:
                image = source.convert("RGB")
        storage = R2Storage.from_env()
        started = monotonic()
        with torch.inference_mode():
            result = self.pipe(
                prompt=prompt,
                image=image,
                num_frames=num_frames,
                generator=torch.Generator().manual_seed(seed),
                output=["videos", "audio", "sampling_rate"],
            )
        elapsed = monotonic() - started
        with TemporaryDirectory() as directory:
            output = Path(directory) / "clip.mp4"
            encode_video(
                result["videos"][0],
                fps=FPS,
                output_path=str(output),
                audio=result["audio"][0],
                audio_sample_rate=result["sampling_rate"],
            )
            metadata = {
                "job_id": str(job_id),
                "seed": str(seed),
                "model": MODEL_ID,
                "num_frames": str(num_frames),
                "model_revision": REVISION,
                "inference_seconds": str(elapsed),
                "completed_at": datetime.now(UTC).isoformat(),
            }
            key = storage.upload_video(job_id, output.read_bytes(), metadata)
        return {**metadata, "object_key": key}
