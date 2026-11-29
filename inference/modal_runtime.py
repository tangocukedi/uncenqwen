"""Shared Volume and image definitions for the two ephemeral Modal apps."""

import os

import modal

from inference.cache import configured_bundle

volume_name = os.getenv("MODAL_MODEL_VOLUME", "qwen-image-cache")
volume = modal.Volume.from_name(volume_name, create_if_missing=True)
bundle = configured_bundle()

base = modal.Image.debian_slim(python_version="3.12")
revision_env = {"BASE_REVISION": bundle.base_revision, "MODEL_REVISION": bundle.model_revision}


def runtime_image(group: str, **environment: str) -> modal.Image:
    return (
        base.uv_sync(groups=[group], extra_options="--no-dev", uv_version="0.11.19")
        .env({**revision_env, "MODAL_MODEL_VOLUME": volume_name, **environment})
        .add_local_python_source("inference")
    )
