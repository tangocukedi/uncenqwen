# Milestone 1 architecture

The proof of concept has a CPU-only Modal app in `inference/cache_app.py` and a separate L4 app in `inference/modal_app.py`. Both use Python 3.12 and the root uv lockfile. The CPU app registers only the downloader so cache preparation works independently of L4 billing eligibility. Its image installs the `download` group. The GPU image installs the `gpu` group. A local CLI controls both through the authenticated Modal SDK.

1. **Prepare the cache.** The CPU function fetches each file in the explicit allowlist into a named Volume. The two pinned commit IDs identify a bundle. Hugging Face handles per-file caching. The downloader checks that every requested file is present and nonempty and checks the baseline GGUF against its published SHA-256. It commits the files, creates a readiness marker, then commits again. This order lets an interrupted preparation resume without exposing an incomplete bundle as ready. A later CPU run checks a ready bundle before reuse. [Modal Volume persistence](https://modal.com/docs/guide/volumes)
2. **Start the worker.** The local smoke entry point validates the prompt, seed and destination and reads the readiness marker through the Volume API. A cold GPU container mounts the Volume read-only and checks the files again. It initializes the Qwen pipeline in `@modal.enter()` using offline loaders and enables model CPU offload. Warm calls on that container reuse its pipeline. A fresh invocation of the ephemeral CLI may start a new container. [Modal lifecycle](https://modal.com/docs/guide/lifecycle-functions)
3. **Generate and retrieve.** One call generates one image using the non-distilled baseline. The worker returns PNG bytes and measurements. The CLI checks PNG integrity, decodes the pixels, checks dimensions, saves to an unused local path, and emits JSON. The client must remain connected to retrieve the result.

## Resource limits and failures

The worker requests one L4 and 48 GiB of host memory for offload. The container limit is one per app, concurrency defaults to one input, minimum containers is zero, and the default idle window is 30 seconds. Startup and inference each have a 600-second timeout. CPU preparation has a 3,600-second timeout. The application requests zero retries. These limits apply per invocation or app. Simultaneous independent CLI runs can create separate ephemeral apps. Modal can also replace interrupted containers. [Modal timeouts](https://modal.com/docs/guide/timeouts) · [Modal preemption](https://modal.com/docs/guide/preemption)

A missing cache stops the CLI before GPU invocation. Integrity errors prevent publishing a new ready marker. Model import failures, CUDA out-of-memory errors and timeouts propagate to the CLI. No fallback GPU or automatic application resubmission is configured. A lost connection after submission can leave the caller uncertain whether work was billed.

## Measurement boundaries

The worker synchronizes CUDA before stopping each timer. Load time covers component initialization and offload setup. Inference time includes prompt encoding, denoising and decoding through the pipeline's return. PNG encoding, network transfer, Modal provisioning, image builds and queueing fall outside those timers. Load and inference have separate peak-memory resets. JSON reports GPU identity and capacity, PyTorch peak allocated bytes per phase, and inference peak reserved bytes. Driver memory and allocations outside PyTorch can raise total device usage. An early OOM can prevent returning a result. Modal usage supplies the observed billing figures.

The [baseline decision](decisions/0001-qwen-gguf-baseline.md) records the evidence behind the pipeline, quantization and memory choices.
