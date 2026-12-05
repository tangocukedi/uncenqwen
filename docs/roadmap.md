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




## Milestone 2 · Cloudflare R2 integration


The worker uploads directly to R2 using a deterministic job key. Conditional writes protect existing objects, and transient storage retries stay inside the upload path. The local integration tests cover upload parameters, duplicate writes, a permission failure, expiration signing, and private download handling. The CLI signs downloads locally and the worker reads credentials from a Modal Secret.

The first R2 smoke attempt failed during Modal worker startup. The client registered a Secret dependency based on a local environment variable that the worker could not see during import. The CLI now attaches the Secret to the R2 invocation using Modal's runtime options. The successful retry validated the new binding.



## Milestone 3 · FastAPI and asynchronous jobs

**Status:** Complete on 2026-11-29. The local integration suite and the approved live API smoke test passed.

FastAPI, SQLite, SQLAlchemy, and Alembic support job submission, polling, history, idempotency, R2 reconciliation, signed URLs, and terminal deletion. The local integration suite uses a migrated SQLite database and simulated cloud adapters. It covers concurrent duplicate submissions, failure handling, and recovery. Follow the [setup guide](../README.md) for local operation.


## Milestone 4 · React frontend

**Status:** Complete on 2026-11-29. The local integration checks and the approved live browser test passed.

The React studio provides generation, asynchronous status, paginated history, a gallery, signed preview and download, and confirmed deletion. Failed jobs can refill the form for an intentional resubmission. The UI uses the fixed Qwen baseline and retains a submission key if the API response is lost. The API returns prompts and full-precision seeds for reuse. Create and Analyze share one workspace toolbar that names the active model. Switching modes preserves the draft and result for each task.

The mocked UI tests cover submission and polling, reuse and confirmed deletion, and retrying a lost response with the same key. The production build was previewed in headless Chromium at desktop and mobile widths with a local mock API.

A separate Chromium run used the Vite proxy, real FastAPI, and a migrated temporary SQLite database with simulated Modal and R2 adapters. It verified browser submission, persisted history after reload, polling through completion, image preview, attachment download, and the gallery. The Vite proxy preserves the browser-facing Host header so FastAPI can validate same-origin requests.


## Later milestones

| Milestone | Status |
| --- | --- |
| 5 · Distributed systems and message brokers | Unstarted |
| 6 · AI inference optimization | Unstarted |

## macOS studio

The local Studio.app bundles the React build in a native window and starts the existing FastAPI backend on demand. It shares the checkout's SQLite history, Modal credentials, and R2 configuration with the browser workflow. The [README](../README.md#run-studio-as-a-macos-app) covers building and launching it.


## Inkling text and image questions




Version 2 raises the generation ceiling from 512 to 2,048 tokens and reports partial answers when llama.cpp reaches a length limit. The approved redeploy reused the cached CUDA build and model weights. Modal confirmed the L4 configuration and listed zero running containers after rollout. L4 costs about 27% less per GPU second than A10. Live L4 inference, latency, and per-request cost remain unverified. [Modal pricing](https://modal.com/pricing)

## A10 benchmark · 2026-11-29



The A10's measured inference time was about 20% lower than the L4 browser run's 151.60 seconds. The A10 container started sooner in these two runs. A single run per GPU cannot establish typical scheduling wait. At the published rates, GPU and host RAM for the measured model-loading and inference phases would cost roughly $0.054 on the A10 versus $0.053 on the L4. These estimates exclude CPU, the rest of container startup, idle time, and credits. Modal reported zero running containers after the test. Per-run billing remains unverified. [Modal pricing](https://modal.com/pricing)

## Video workspace · 2026-12-04
