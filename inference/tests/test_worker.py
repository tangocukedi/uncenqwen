import importlib
import sys
from pathlib import Path
from unittest.mock import MagicMock, Mock

import pytest
from PIL import Image

from inference.cache import VARIANT, Bundle
from inference.smoke import HEIGHT, WIDTH


def test_worker_loads_offline_and_reuses_pipeline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    torch = MagicMock()
    cuda = torch.cuda
    cuda.max_memory_allocated.side_effect = [10, 20, 30]
    cuda.max_memory_reserved.return_value = 40
    cuda.get_device_name.return_value = "test GPU"
    cuda.get_device_properties.return_value.total_memory = 100
    diffusers = Mock()
    transformer = diffusers.QwenImage21Transformer2DModel.from_single_file
    load_pipeline = diffusers.QwenImage21Pipeline.from_pretrained
    load_pipeline.return_value.return_value.images = [Image.new("RGB", (WIDTH, HEIGHT))]
    monkeypatch.setitem(sys.modules, "torch", torch)
    monkeypatch.setitem(sys.modules, "diffusers", diffusers)
    bundle = Bundle(tmp_path, "a" * 40, "b" * 40)
    monkeypatch.setattr(Bundle, "require_complete", Mock())
    # Scope the simulated Linux runtime to this test.
    worker_module = importlib.import_module("inference.worker")
    try:
        worker = worker_module.QwenWorker(bundle)
        first = worker.generate("a ceramic cup", 42)
        second = worker.generate("a mountain lake", 43)
    finally:
        sys.modules.pop("inference.worker")
    transformer.assert_called_once_with(
        str(bundle.path / VARIANT),
        config=str(bundle.path / "base"),
        subfolder="transformer",
        quantization_config=diffusers.GGUFQuantizationConfig.return_value,
        torch_dtype=torch.bfloat16,
        local_files_only=True,
    )
    load_pipeline.assert_called_once_with(
        str(bundle.path / "base"),
        transformer=transformer.return_value,
        torch_dtype=torch.bfloat16,
        local_files_only=True,
    )
    pipeline = load_pipeline.return_value
    pipeline.enable_model_cpu_offload.assert_called_once()
    assert pipeline.call_count == 2
    kwargs = pipeline.call_args.kwargs
    assert (kwargs["width"], kwargs["height"]) == (768, 1152)
    assert (kwargs["negative_prompt"], kwargs["true_cfg_scale"]) == (" ", 5.0)
    assert (kwargs["num_inference_steps"], kwargs["use_kv_cache"]) == (35, True)
    assert first.measurement.load_peak_allocated_bytes == 10
    assert second.measurement.inference_peak_allocated_bytes == 30
    assert first.png.startswith(b"\x89PNG")
