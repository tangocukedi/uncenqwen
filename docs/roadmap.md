# Implementation roadmap

## Milestone 1 · Model inference proof of concept

**Status on 2026-11-29:** The CPU cache and L4 smoke test passed. The PNG was retrieved and verified locally.

| Work | Evidence and status |
| --- | --- |
| Model and runtime selection | Confirmed both immutable revisions, exact component list, GGUF support, dependency resolution and published memory evidence. See the [baseline decision](decisions/0001-qwen-gguf-baseline.md). |
| Cache and inference | Implemented CPU-only preparation, revision-specific persistent Volume cache, offline GPU initialization, CLI PNG retrieval and phase measurements. See [architecture](architecture.md). |
| Local verification | 15 CPU-only tests passed. Ruff lint and format checks, strict mypy and frozen lock consistency passed. A frozen Linux x86-64 GPU installation dry run succeeded. Both Modal CLI entry points parsed locally. ML imports are Linux-only and the worker unit test uses doubles. |
| Live acceptance | The CPU app completed and an independent Volume listing confirmed `READY` and the 5,212,543,776-byte GGUF after shutdown. Preparation checked all components and verified the GGUF checksum. The L4 app loaded the cached pipeline, generated and returned the image, then shut down. |

### Estimates

The baseline targets one L4 at $0.000222 per allocated second. For illustration, ten allocated GPU minutes cost about $0.133 GPU-only. The worker also requests 48 GiB of host memory, about $0.064 for those same ten minutes at $0.00000222/GiB-second. CPU, builds, preparation, storage and account allowances affect the final charge. Cold initialization and idle time can contribute to billed duration. These figures use a hypothetical duration. Actual allocation can exceed ten minutes. The payload occupies about 22.46 GiB before cache metadata. [Modal pricing](https://modal.com/pricing)

### Observed runs

The CPU cache run recovered from a transient client heartbeat timeout and completed with zero tasks remaining.

The L4 smoke run generated a 768 × 1152 PNG in 35 steps. The image decoded locally as RGBA and passed visual inspection. Logs showed about 11 seconds for pipeline component loading and 140 seconds for denoising. These timings exclude transformer initialization, prompt encoding and VAE decoding. Full phase timings and peak CUDA memory remain unverified.

The initial L4 invocation stopped before worker startup. Cache preparation completed on CPU, and a later L4 run succeeded after waiting for capacity. Setup and execution commands are in the [setup guide](../README.md). Further billable work requires explicit approval.

## Milestone 2 · Cloudflare R2 integration

**Complete.** Live L4 generation, R2 upload and signed PNG retrieval passed. R2 denied the anonymous read during verification.

The worker uploads directly to R2 using a deterministic job key. Conditional writes protect existing objects, and transient storage retries stay inside the upload path. The local integration tests cover upload parameters, duplicate writes, a permission failure, expiration signing, and private download handling. The CLI signs downloads locally and the worker reads credentials from a Modal Secret.

The first R2 smoke attempt failed during Modal worker startup. The client registered a Secret dependency based on a local environment variable that the worker could not see during import. The CLI now attaches the Secret to the R2 invocation using Modal's runtime options. The successful retry validated the new binding.

The retry generated and uploaded the image, completed 35 denoising steps in about 148 seconds and stopped with zero tasks. An HTTP 400 during the unsigned S3 check interrupted the download verification.

Two follow-up GETs against the same object confirmed that R2 rejected the unsigned request with an authentication-related `InvalidArgument` response and returned a valid 768 × 1152 PNG for the signed request. Regression tests cover this response and an unrelated HTTP 400.

## Milestone 3 · FastAPI and asynchronous jobs

**Status:** Complete on 2026-11-29. The local integration suite and the approved live API smoke test passed.

FastAPI, SQLite, SQLAlchemy, and Alembic support job submission, polling, history, idempotency, R2 reconciliation, signed URLs, and terminal deletion. The local integration suite uses a migrated SQLite database and simulated cloud adapters. It covers concurrent duplicate submissions, failure handling, and recovery. Follow the [setup guide](../README.md) for local operation.

In the live smoke test, the localhost API accepted a job with HTTP 202 in 0.51 seconds. SQLite preserved the job and its Modal call reference across an API restart. Polling then reached `COMPLETED`, and a signed GET returned a valid 768 × 1152 PNG. The L4 reported 9.18 seconds for model loading and 149.60 seconds for inference. The worker scaled to zero after verification.

## Milestone 4 · React frontend

**Status:** Complete on 2026-11-29. The local integration checks and the approved live browser test passed.

The React studio provides generation, asynchronous status, paginated history, a gallery, signed preview and download, and confirmed deletion. Failed jobs can refill the form for an intentional resubmission. The UI uses the fixed Qwen baseline and retains a submission key if the API response is lost. The API returns prompts and full-precision seeds for reuse. Chat, Image and Video share one workspace toolbar that names the active model. Switching modes preserves the draft and result for each task.

The mocked UI tests cover submission and polling, reuse and confirmed deletion, and retrying a lost response with the same key. The production build was previewed in headless Chromium at desktop and mobile widths with a local mock API.

A separate Chromium run used the Vite proxy, real FastAPI, and a migrated temporary SQLite database with simulated Modal and R2 adapters. It verified browser submission, persisted history after reload, polling through completion, image preview, attachment download, and the gallery. The Vite proxy preserves the browser-facing Host header so FastAPI can validate same-origin requests.

The live browser test submitted one image job to an L4 worker. After a reload, Chromium found the persisted job, polled to completion, rendered the signed R2 preview and downloaded a valid 768 × 1152 PNG. The worker reported 9.33 seconds for model loading and 151.60 seconds for inference and scaled to zero after the test.

## Later milestones

| Milestone | Status |
| --- | --- |
| 5 · Distributed systems and message brokers | Unstarted |
| 6 · AI inference optimization | Unstarted |

## macOS studio

The local Studio.app bundles the React build in a native window and starts the existing FastAPI backend on demand. It shares the checkout's SQLite history, Modal credentials, and R2 configuration with the browser workflow. The [README](../README.md#run-studio-as-a-macos-app) covers building and launching it.

The macOS smoke test verified that the native window loads the frontend, FastAPI serves the UI and API on loopback, migrations initialize a temporary SQLite database, and quitting releases the port. The test also exercised cross-origin rejection and local image validation.

## Inkling text and image questions

**Status.** The image-to-text smoke test passed on A10. The worker now defaults to L4.

The CPU run cached the pinned 9.31 GB model bundle in a persistent Volume and verified the SHA-256 hashes of both files. The first worker image build failed during final linking because the CPU builder lacked `libcuda.so.1`. The successful rebuild used the linker option from the pinned llama.cpp CUDA Dockerfile to defer driver resolution until GPU startup. [llama.cpp CUDA Dockerfile](https://github.com/ggml-org/llama.cpp/blob/b12600/.devops/cuda.Dockerfile)

FastAPI queued the image-to-text job in 0.74 seconds and polled it to completion in 16.19 seconds from submission. The model described the test image accurately, and the worker scaled to zero. Local tests cover text-only requests.

Version 2 raises the generation ceiling from 512 to 2,048 tokens and reports partial answers when llama.cpp reaches a length limit. The approved redeploy reused the cached CUDA build and model weights. Modal confirmed the L4 configuration and listed zero running containers after rollout. L4 costs about 27% less per GPU second than A10. Live L4 inference, latency, and per-request cost remain unverified. [Modal pricing](https://modal.com/pricing)

Chat opens first and supports multi-turn text and image questions and accepts prompts beyond 4,000 characters. Local regression tests cover ordered history, image follow-ups, long input, model context overflow, failed turns, and starting a new chat. Modal confirmed deployment of the updated Inkling worker on 2026-12-07. A zero-token reasoning budget passed an initial smoke test but a subsequent reply repeated empty reasoning frames. The revised worker allows 256 reasoning tokens and stops on consecutive empty frames. Regression tests cover the reported loop, and one live GPU test returned the expected one-word answer to a synthetic follow-up without truncation.

## A10 benchmark · 2026-11-29

Following the benchmark, the project adopted A10 as the default image GPU. The redeploy reused the existing model cache and scaled to zero.

The A10 benchmark used cached weights and the same prompt, seed, resolution and 35 steps as the L4 baseline. The NVIDIA A10G reported 11.28 seconds for model loading, 120.57 seconds for inference and 16.38 GiB peak CUDA allocation. The call returned a valid 768 × 1152 PNG in 151.20 seconds through Modal RPC. The L4 browser test also used the API and R2, so the end-to-end timings cover different paths.

The A10's measured inference time was about 20% lower than the L4 browser run's 151.60 seconds. The A10 container started sooner in these two runs. A single run per GPU cannot establish typical scheduling wait. At the published rates, GPU and host RAM for the measured model-loading and inference phases would cost roughly $0.054 on the A10 versus $0.053 on the L4. These estimates exclude CPU, the rest of container startup, idle time, and credits. Modal reported zero running containers after the test. Per-run billing remains unverified. [Modal pricing](https://modal.com/pricing)

## Video workspace · 2026-12-04

The Video workspace supports MiniMax-H3 text-to-video and first-frame-to-video generation. Local tests cover both input paths, duplicate submission, validation, restart recovery, video history, signed links, playback wiring, and deletion. The production frontend and native launcher use the same API. The approved CPU run cached 62 files and the private A100 80 GB deployment completed one image-to-video job. The job took 870.52 seconds for inference and 948.01 seconds from SQLite reservation to recorded completion. The downloaded 768 × 1152 MP4 contains 124 H.264 frames at 24 fps and stereo AAC audio. Modal subsequently reported zero active tasks. The text-only path has local test coverage.

The local MP4 remained readable during follow-up verification. A subsequent Studio playback check found that R2 returned `NoSuchKey` for this completed job despite the local history entry. The cause of the missing object is unverified.
