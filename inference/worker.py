"""Linux GPU implementation. Import this module only inside the worker."""

from io import BytesIO
from time import perf_counter

import torch
from diffusers import GGUFQuantizationConfig, QwenImage21Pipeline, QwenImage21Transformer2DModel

from inference.cache import VARIANT, Bundle
from inference.smoke import CFG, HEIGHT, STEPS, WIDTH, Measurement, Result, validate_inputs


class QwenWorker:
    def __init__(self, bundle: Bundle) -> None:
        bundle.require_complete()
        torch.cuda.reset_peak_memory_stats()
        started = perf_counter()
        base = str(bundle.path / "base")
        transformer = QwenImage21Transformer2DModel.from_single_file(
            str(bundle.path / VARIANT),
            config=base,
            subfolder="transformer",
            quantization_config=GGUFQuantizationConfig(compute_dtype=torch.bfloat16),
            torch_dtype=torch.bfloat16,
            local_files_only=True,
        )
        self.pipeline = QwenImage21Pipeline.from_pretrained(
            base, transformer=transformer, torch_dtype=torch.bfloat16, local_files_only=True
        )
        self.pipeline.enable_model_cpu_offload()
        torch.cuda.synchronize()
        self.load_seconds = perf_counter() - started
        self.load_peak = int(torch.cuda.max_memory_allocated())

    def generate(self, prompt: str, seed: int) -> Result:
        validate_inputs(prompt, seed)
        torch.cuda.reset_peak_memory_stats()
        started = perf_counter()
        with torch.inference_mode():
            image = self.pipeline(
                prompt=prompt,
                negative_prompt=" ",
                width=WIDTH,
                height=HEIGHT,
                num_inference_steps=STEPS,
                true_cfg_scale=CFG,
                use_kv_cache=True,
                generator=torch.Generator("cuda").manual_seed(seed),
            ).images[0]
        torch.cuda.synchronize()
        latency = perf_counter() - started
        measurement = Measurement(
            gpu_name=torch.cuda.get_device_name(),
            gpu_total_bytes=torch.cuda.get_device_properties(0).total_memory,
            load_seconds=self.load_seconds,
            load_peak_allocated_bytes=self.load_peak,
            inference_seconds=latency,
            inference_peak_allocated_bytes=torch.cuda.max_memory_allocated(),
            inference_peak_reserved_bytes=torch.cuda.max_memory_reserved(),
        )
        data = BytesIO()
        image.save(data, format="PNG")
        return Result(data.getvalue(), measurement)
