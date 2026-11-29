"""Inputs and local artifact handling for the fixed reproducible baseline."""

import os
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile

from PIL import Image

WIDTH, HEIGHT = 768, 1152
STEPS = 35
CFG = 5.0
DEFAULT_PROMPT = "A blue ceramic mug on a wooden table in soft morning light."


def validate_inputs(prompt: str, seed: int) -> None:
    if not prompt.strip():
        raise ValueError("Provide a non-empty prompt.")
    if not 0 <= seed < 2**63:
        raise ValueError("Seed must be between 0 and 2^63 - 1.")


@dataclass(frozen=True)
class Measurement:
    gpu_name: str
    gpu_total_bytes: int
    load_seconds: float
    load_peak_allocated_bytes: int
    inference_seconds: float
    inference_peak_allocated_bytes: int
    inference_peak_reserved_bytes: int


@dataclass(frozen=True)
class Result:
    png: bytes
    measurement: Measurement


def save_png(png: bytes, output: Path) -> None:
    with Image.open(BytesIO(png), formats=["PNG"]) as image:
        image.verify()
    with Image.open(BytesIO(png)) as image:
        if image.size != (WIDTH, HEIGHT):
            raise ValueError(f"Unexpected image dimensions {image.size}")
        image.load()
    # Link a fully written file, preserving an existing result even in a concurrent run.
    with NamedTemporaryFile(dir=output.parent) as stream:
        stream.write(png)
        stream.flush()
        os.link(stream.name, output)
