# 0001 · Qwen-Image 2.1 on one L4

**Decision.** Use the ChatR Labs step-90000 Q5_K_M transformer with matching Qwen-Image 2.1 base components. Use Diffusers' Qwen-specific loader with BF16 compute and model CPU offload. One NVIDIA L4 with 24 GB VRAM successfully generated the baseline image. See the [roadmap](../roadmap.md) for the run measurements and their limits.

## Artifact evidence

| Component | Immutable revision | Selected files |
| --- | --- | --- |
| chatrlabs/Qwen-Image-2.1-Uncensored-Omni-Quantized | `af0343c259513913de8056af85819c70f627d681` | `qwen-image-2.1-step90000-Q5_K_M.gguf`, 5,212,543,776 bytes |
| Qwen/Qwen-Image-2.1 | `d26bb61231c349cf6b7896fa83353113880e1ba3` | Model index, transformer config, scheduler, processor, four BF16 text-encoder shards and their configs/index, VAE weights and config |

The HF file manifests total 24,113,830,678 bytes for this allowlist. The GGUF SHA-256 is `5f577a47d0c53f524e4bc379aa12dc7dc85c8746379e95e0b6b71bf18f09b62e`. The quantized file is a merged transformer in the 297-tensor layout. The base repository supplies the Qwen3-VL processor and encoder, the Qwen-Image 2.1 VAE, and the flow-matching scheduler. Omitting the original transformer shards saves 14.23 GB of downloads. Both model cards identify the Qwen Research License, which covers non-commercial research and evaluation subject to its terms. [Quantized model and usage](https://huggingface.co/chatrlabs/Qwen-Image-2.1-Uncensored-Omni-Quantized/blob/af0343c259513913de8056af85819c70f627d681/README.md) · [Base model index](https://huggingface.co/Qwen/Qwen-Image-2.1/blob/d26bb61231c349cf6b7896fa83353113880e1ba3/model_index.json) · [License](https://huggingface.co/Qwen/Qwen-Image-2.1/blob/d26bb61231c349cf6b7896fa83353113880e1ba3/LICENSE)

## Dependency evidence

The upstream quick start specifies PyTorch ≥2.4, Transformers ≥5.17 and a Diffusers source install. The released Diffusers 0.43.0 wheel inspected for this project contains the Qwen 2.1 pipeline, the single-file transformer mapping, and the Q5_K and Q6_K dequantizers used for mixed K-quants. Its GGUF quantizer checks for both Accelerate and gguf. Using the released wheel provides a reproducible alternative to following a moving Git branch. [Qwen quick start](https://huggingface.co/Qwen/Qwen-Image-2.1/blob/d26bb61231c349cf6b7896fa83353113880e1ba3/README.md) · [Released Diffusers package](https://pypi.org/project/diffusers/0.43.0/) · [GGUF documentation](https://huggingface.co/docs/diffusers/v0.43.0/en/quantization/gguf)

| Locked Linux component | Purpose |
| --- | --- |
| PyTorch 2.9.1 and torchvision 0.24.1 | Official matched versions. Linux lock resolves CUDA 12.8 libraries. Torchvision supports the Qwen3-VL processor. |
| Diffusers 0.43.0 and Transformers 5.24.1 | QwenImage21Pipeline, QwenImage21Transformer2DModel and Qwen3-VL classes |
| gguf 0.19.0 and Accelerate 1.16.0 | Parse the quantized file and enable component offload |
| huggingface-hub 2.5.0 and Pillow 11.3.0 | Fetch immutable files on CPU and handle PNGs |
| Modal 1.6.4 | Create the image from the frozen uv lock and mount the persistent Volume |

The lock resolved for Linux x86-64/Python 3.12 and both dependency groups installed in Modal image builds. The local Mac installs the CLI and development group only. The L4 smoke run verified that the Linux stack imports and that the cached weights execute successfully with CUDA. Diffusers emitted a deprecation warning for `torch_dtype` during startup and completed generation. [PyTorch release pairings](https://pytorch.org/get-started/previous-versions/) · [CUDA on Modal](https://modal.com/docs/guide/cuda)

## Memory and alternatives

The publisher reports approximately 8 GB peak for Q5_K_M on a 32 GB RTX 5090 at 768 × 1152 and 35 steps with its stated sampler. That result is specific to the publisher's setup. The four base encoder shards alone occupy 17.53 GB on disk. During inference, weights, temporary dequantization buffers, activations, the KV cache and decoded latents all compete for VRAM. Offloading the encoder, transformer and VAE between phases trades host RAM and transfer latency for GPU headroom. The smoke test uses the Diffusers scheduler from the base repository, 35 steps, true CFG 5.0, a single-space negative prompt, KV caching and untiled VAE decoding. [Publisher settings and measurements](https://huggingface.co/chatrlabs/Qwen-Image-2.1-Uncensored-Omni-Quantized/blob/af0343c259513913de8056af85819c70f627d681/README.md) · [NVIDIA L4 specifications](https://www.nvidia.com/en-us/data-center/l4/)

A fully resident BF16 pipeline would avoid component transfers but increase peak device memory. A smaller GGUF mostly reduces the transformer footprint and leaves the encoder requirement in place. Starting with the specified Q5 and L4 gives the project one reproducible measurement before changing quantization, GPU size, or adding Turbo LoRA.
