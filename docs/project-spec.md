# AI Image Generation Platform — Project Specification

## 1. Project Overview

Build a private, single-user AI image and video generation platform using self-hosted Hugging Face models running on Modal's serverless GPU infrastructure.

### Objectives

- Build a functional, cost-efficient personal image generation application.
- Gain practical experience with AI inference infrastructure.
- Understand model quantization, GPU memory management and model serving.
- Implement asynchronous job processing.
- Learn object storage and presigned URLs.
- Gain hands-on experience with message brokers and distributed systems.
- Practice architectural decision-making, reliability engineering and cost optimization.

The developer is an experienced TypeScript developer and frontend architect expanding into Python, AI engineering and distributed systems.

## 2. Technology Stack

### Frontend

- React
- TypeScript (strict mode)
- Vite
- pnpm
- Tailwind CSS
- shadcn/ui
- TanStack Query

This is a client-side SPA. Do not introduce Next.js, Vercel hosting, SSR or React Server Components.

### Backend

- Python 3.12
- FastAPI
- uv
- Pydantic
- SQLAlchemy
- Alembic
- SQLite
- Ruff
- Pytest

### AI Infrastructure

- Modal
- PyTorch
- Hugging Face Hub
- Hugging Face Diffusers
- GGUF quantization
- Modal Volumes
- Modal asynchronous function scheduling

### Object Storage

- Cloudflare R2
- boto3
- S3-compatible API
- Private bucket
- Presigned URLs

### Future Infrastructure

- RabbitMQ
- PostgreSQL
- Docker Compose
- OpenTelemetry

Do not introduce future infrastructure before its designated milestone.

### Installed Agent Skills

- frontend-design
- vercel-react-best-practices

Skill usage and engineering conventions are defined in AGENTS.md.

## 3. AI Model

Selected model:

https://huggingface.co/chatrlabs/Qwen-Image-2.1-Uncensored-Omni-Quantized

Initial candidate quantization:

`qwen-image-2.1-step90000-Q5_K_M.gguf`

Initial GPU:

NVIDIA L4 — 24 GB VRAM.

### Requirements

- Inspect the actual Hugging Face model card before implementing inference.
- Verify the model identifier, base model, quantization filename and revision.
- Verify compatible versions of PyTorch, Diffusers and GGUF dependencies.
- Do not assume compatibility with Stable Diffusion pipelines.
- Download only the required model components.
- Pin model revisions and compatible dependency versions.
- Use supported memory optimization techniques where necessary.
- Keep GPU selection configurable.
- Do not automatically switch to a more expensive GPU.
- Start with text-to-image generation.
- Support image editing in a later milestone.
- Respect model licensing and infrastructure provider terms.

The selected model and GPU combination must be validated experimentally. Quantized transformer file size alone does not establish total runtime VRAM requirements.

Evaluate the model's optional Turbo LoRA after establishing a working baseline.

### Video workspace extension

Video is the default Studio section. Use MiniMax-H3 from Hugging Face to generate short MP4 clips from a prompt and an optional starting frame. Keep the image and analysis workspaces available. Isolate the video model cache, GPU configuration and cloud enable flag, and reuse the persistent job lifecycle and private R2 delivery. [MiniMax-H3](https://huggingface.co/MiniMaxAI/MiniMax-H3)

## 4. System Architecture

The frontend and backend run locally on a Mac mini.

Only GPU inference and object storage operate in the cloud.

```text
LOCAL MACHINE
┌─────────────────────────────┐
│ React + TypeScript + Vite   │
└──────────────┬──────────────┘
               │ REST API
┌──────────────▼──────────────┐
│ FastAPI                     │
│                             │
│ Job Service                 │
│ Modal Integration           │
│ Object Storage Integration  │
└───────┬──────────────┬──────┘
        │              │
        ▼              │
     SQLite            │
                       │ Modal SDK
───────────────────────┼──────────
MODAL CLOUD            │
                       ▼
          Async Function Scheduler
                       │
                       ▼
               GPU Inference Worker
                       │
          Modal Volume │
          Model Cache ─┤
                       │
                       ▼
CLOUDFLARE R2
             Private Image Bucket
                       │
                       │ Presigned URL
                       ▼
               React Application
```

### Architectural Constraints

- Single-user application.
- Local frontend and backend.
- Bind local services to localhost.
- No public-facing Modal web endpoints.
- No AWS account.
- No separate backend hosting provider.
- No authentication or registration system initially.
- No multi-tenancy.
- No Kubernetes.
- No permanently running GPU instances.
- No hosted database initially.
- Modal and Cloudflare accounts already exist.

Keep application logic independent from the inference implementation.

Design for future model additions without prematurely implementing a generic model-serving framework.

## 5. Repository Structure

Use a single repository with approximately the following structure:

```text
ai-image-platform/
├── .agents/
│   └── skills/
│       ├── frontend-design/
│       └── vercel-react-best-practices/
├── apps/
│   ├── web/
│   │   ├── src/
│   │   │   ├── components/
│   │   │   ├── features/
│   │   │   │   ├── generation/
│   │   │   │   └── gallery/
│   │   │   ├── hooks/
│   │   │   ├── lib/
│   │   │   └── types/
│   │   └── package.json
│   └── api/
│       ├── src/
│       │   ├── routes/
│       │   ├── schemas/
│       │   ├── services/
│       │   ├── repositories/
│       │   ├── integrations/
│       │   ├── database/
│       │   └── config.py
│       ├── tests/
│       └── pyproject.toml
├── inference/
│   ├── modal_app.py
│   ├── config.py
│   ├── models/
│   │   └── qwen_image.py
│   ├── storage/
│   │   └── r2.py
│   ├── tests/
│   └── pyproject.toml
├── docs/
│   ├── project-spec.md
│   ├── architecture.md
│   ├── roadmap.md
│   └── decisions/
├── scripts/
├── .env.example
├── .gitignore
├── AGENTS.md
└── README.md
```

This structure is guidance, not a rigid requirement. Avoid creating empty directories and unnecessary abstraction layers before they are needed.

## 6. Modal Inference Architecture

### Model Caching

The model loading lifecycle should be:

1. Download required weights from Hugging Face.
2. Store weights in a persistent Modal Volume.
3. Load model weights from the Volume when a GPU container starts.
4. Initialize the inference pipeline once per container.
5. Reuse the initialized pipeline for subsequent requests.
6. Scale the container down when idle.

Separate model downloading from GPU inference.

Use CPU-only infrastructure for model downloads whenever practical.

### GPU Worker Responsibilities

- Load the configured model.
- Accept generation parameters.
- Validate model-specific constraints.
- Execute inference.
- Encode the generated image.
- Upload the image to object storage.
- Return structured generation metadata.
- Record inference duration and model loading duration.
- Report failures explicitly.

### GPU Cost Controls

- Minimum containers: 0.
- Maximum containers: 1 initially.
- One inference execution per GPU container at a time.
- Configurable scale-down window.
- Explicit execution timeout.
- Bounded retries.
- Configurable GPU selection.
- No automatic GPU upgrades.
- No recurring GPU jobs.
- No GPU execution during ordinary unit tests.

Obtain explicit approval before deploying cloud resources, downloading large remote model weights or executing billable GPU workloads.

## 7. Asynchronous Job Processing

Initially use Modal's native asynchronous function scheduling rather than RabbitMQ.

### Request Lifecycle

1. User enters a prompt in React.
2. React submits a generation request to FastAPI.
3. FastAPI validates the request.
4. FastAPI creates a job with an application-generated UUID.
5. The job is persisted in SQLite.
6. FastAPI submits the Modal function asynchronously using spawn().
7. The Modal function call ID is persisted.
8. FastAPI returns HTTP 202 Accepted.
9. Modal provisions a GPU container when necessary.
10. The inference worker generates the image.
11. The worker uploads the image directly to Cloudflare R2.
12. The worker returns the object key and generation metadata.
13. React polls FastAPI for job status.
14. FastAPI checks the Modal function result without blocking on unfinished inference.
15. FastAPI persists the completed job metadata.
16. FastAPI generates a temporary presigned URL.
17. React retrieves the image directly from R2.

### Requirements

- HTTP requests must not wait for inference completion.
- Use the Modal FunctionCall API for result retrieval.
- Verify current Modal SDK syntax using official documentation.
- Application job IDs must be independent of Modal function call IDs.
- Stop polling completed and failed jobs.
- Use sensible polling intervals and error backoff.
- Preserve job history across frontend refreshes and backend restarts.
- Do not fabricate progress percentages.

RabbitMQ will be introduced in a later milestone for distributed systems learning.

## 8. REST API

### Endpoints

| Method | Endpoint                    | Purpose                       |
| ------ | --------------------------- | ----------------------------- |
| POST   | /api/jobs                   | Submit generation job         |
| GET    | /api/jobs                   | Retrieve job history          |
| GET    | /api/jobs/{jobId}           | Retrieve job status           |
| GET    | /api/jobs/{jobId}/image-url | Retrieve fresh presigned URL  |
| DELETE | /api/jobs/{jobId}           | Delete terminal job and image |
| GET    | /api/health                 | Backend health check          |

### Example Generation Request

```json
{
  "prompt": "A cinematic photograph of a futuristic city at night",
  "negativePrompt": "",
  "width": 1024,
  "height": 1024,
  "steps": 35,
  "seed": 42,
  "guidanceScale": 5.0
}
```

These inference parameters are provisional. Confirm supported dimensions, guidance settings, defaults and inference step ranges against the actual model documentation.

### Example Submission Response

HTTP 202 Accepted

```json
{
  "id": "application-generated-uuid",
  "status": "PENDING",
  "createdAt": "ISO-8601 timestamp",
  "imageUrl": null,
  "error": null
}
```

### Example Completed Job Response

```json
{
  "id": "application-generated-uuid",
  "status": "COMPLETED",
  "createdAt": "ISO-8601 timestamp",
  "completedAt": "ISO-8601 timestamp",
  "imageUrl": "presigned-object-url",
  "inferenceDurationMs": 25000,
  "error": null
}
```

Use Pydantic for request and response schemas.

Generate TypeScript API types from the FastAPI OpenAPI specification when practical.

## 9. Database Design

Use SQLite initially with SQLAlchemy and Alembic.

### generation_jobs

| Column                 | Purpose                                 |
| ---------------------- | --------------------------------------- |
| id                     | Application-generated UUID, primary key |
| modal_call_id          | Modal function invocation identifier    |
| idempotency_key        | Duplicate submission prevention         |
| prompt                 | Generation prompt                       |
| negative_prompt        | Negative prompt                         |
| model_id               | Hugging Face model identifier           |
| model_revision         | Pinned model revision                   |
| model_variant          | Quantization variant                    |
| width                  | Image width                             |
| height                 | Image height                            |
| steps                  | Inference steps                         |
| seed                   | Random generation seed                  |
| guidance_scale         | Model guidance parameter                |
| status                 | Current job status                      |
| object_key             | R2 object identifier                    |
| error_code             | Machine-readable failure code           |
| error_message          | User-readable failure description       |
| inference_duration_ms  | Inference duration                      |
| model_load_duration_ms | Model initialization duration           |
| gpu_type               | GPU used for inference                  |
| created_at             | Creation timestamp                      |
| updated_at             | Last update timestamp                   |
| completed_at           | Terminal completion timestamp           |

Use appropriate uniqueness constraints, indexes and timezone-aware UTC timestamps.

### Job Statuses

- SUBMITTING: Job created but submission has not been confirmed.
- PENDING: Modal invocation accepted, result not yet available.
- COMPLETED: Image generation and upload succeeded.
- FAILED: A confirmed terminal failure occurred.
- UNKNOWN: Submission or execution outcome cannot be determined reliably.

Do not distinguish queued, running and uploading states unless reliable information is available.

Store object keys rather than expiring presigned URLs.

## 10. Cloudflare R2

Use Cloudflare R2 as private S3-compatible object storage.

### Requirements

- Use boto3 with the R2 S3 endpoint.
- Keep the bucket private.
- Upload generated images directly from Modal.
- Generate short-lived presigned GET URLs from FastAPI.
- Retrieve images directly from React.
- Support image deletion.
- Use deterministic object keys.

Object key convention:

```text
images/{job_id}.png
```

Store relevant completion metadata with the object or through an appropriate durable completion mechanism.

Do not transfer large image payloads through FastAPI unnecessarily.

Cloudflare R2 credentials must have only the permissions required for the application.

## 11. Reliability and Failure Handling

Account for the following failure scenarios:

| Scenario                                | Expected approach                            |
| --------------------------------------- | -------------------------------------------- |
| Duplicate user submission               | Idempotency key and uniqueness constraint    |
| Modal submission fails                  | Explicit failure handling                    |
| Modal submission outcome is ambiguous   | Preserve UNKNOWN state and reconcile         |
| GPU worker crashes                      | Bounded retry policy                         |
| GPU runs out of memory                  | Report failure without automatic GPU upgrade |
| Image upload fails                      | Bounded, safe upload retries                 |
| Image uploads but database update fails | Reconciliation using object storage          |
| Presigned URL expires                   | Request a new URL                            |
| Backend restarts during inference       | Recover using persisted job identifiers      |
| Modal result expires                    | Reconcile using durable completion metadata  |
| Same job executes more than once        | Idempotent storage operations                |
| Too many jobs are submitted             | Concurrency limits and backpressure          |

Do not claim exactly-once execution.

Deterministic object keys help prevent duplicate stored objects but do not prevent duplicate GPU execution.

Document the consistency gap between SQLite transactions and Modal job submission.

Do not automatically resubmit ambiguous jobs in a way that could incur duplicate GPU charges.

Do not retry expensive inference unnecessarily when only an upload has failed.

## 12. Frontend Requirements

Create a distinctive, modern, dark-themed image generation playground.

Follow the installed frontend-design and React best practices skills, subject to the project-specific rules in AGENTS.md.

### Generation Interface

- Prompt textarea.
- Negative prompt textarea where supported.
- Model information.
- Resolution selector.
- Inference steps control.
- Guidance scale control where supported.
- Optional seed input.
- Generate button.
- Generation status.
- Elapsed generation time.
- Generated image preview.
- Image download button.
- Clear error messages.

### Job Management

- Display pending jobs.
- Display completed jobs.
- Display failed jobs.
- Allow multiple submitted jobs.
- Provide retry functionality for confirmed failures.
- Preserve history after refreshing the page.

### Image Gallery

- Persistent image gallery.
- Image previews.
- Prompt and generation metadata.
- Download functionality.
- Image deletion.
- Reuse previous generation parameters.

### Frontend Engineering

- Use TanStack Query for server state.
- Use mutations for generation requests.
- Use polling for unfinished jobs.
- Stop polling terminal jobs.
- Invalidate relevant queries after mutations.
- Keep the UI responsive throughout inference.
- Prefer local component state for UI concerns.
- Avoid unnecessary global state management.
- Use accessible components.
- Centralize styling through Tailwind CSS and CSS custom properties.
- Prefer clean, idiomatic React code over premature optimization.

Do not introduce Next.js or Vercel-specific architecture.

## 13. Secrets and Configuration

Provide an .env.example file with placeholders for required configuration.

```dotenv
MODAL_APP_NAME=ai-image-platform
MODAL_GPU_TYPE=L4
MODAL_MODEL_VOLUME=ai-model-cache
MODAL_R2_SECRET_NAME=

R2_ACCOUNT_ID=
R2_ACCESS_KEY_ID=
R2_SECRET_ACCESS_KEY=
R2_BUCKET_NAME=

HF_TOKEN=
MODEL_ID=chatrlabs/Qwen-Image-2.1-Uncensored-Omni-Quantized
MODEL_REVISION=
MODEL_VARIANT=

DATABASE_URL=sqlite:///./app.db
```

### Security Requirements

- Use Modal's official SDK authentication mechanism.
- Use Modal Secrets for credentials needed by inference containers.
- Keep real credentials out of source control.
- Never expose credentials through React environment variables.
- Never return credentials in API responses.
- Never log credentials.
- Avoid logging prompts and signed URLs by default.
- Restrict local services to localhost.
- Validate incoming API requests.
- Restrict CORS to the intended local frontend origin.
- Validate browser-origin requests appropriately.
- Keep object storage private.
- Respect model licenses and provider terms.

## 14. Implementation Roadmap

### Milestone 1 — Model Inference Proof of Concept

Objectives:

- Inspect the existing development environment.
- Verify model documentation.
- Verify model compatibility and dependency requirements.
- Initialize project documentation.
- Create the initial repository structure.
- Configure the Modal application.
- Implement CPU-only model downloading.
- Configure persistent model caching.
- Implement GPU inference.
- Implement a CLI smoke test.
- Generate an image using Modal.
- Save the generated image locally.
- Measure model loading time, inference latency and GPU memory usage where available.
- Document estimated and observed costs separately.

Acceptance criteria:

- Model weights are cached persistently.
- The selected pipeline loads successfully.
- A normal text prompt produces a valid image.
- The image is retrieved locally.
- GPU configuration is explicit.
- No GPU containers remain permanently active.
- Setup and execution commands are documented.
- Relevant local tests pass.
- Actual compatibility issues and limitations are documented.

Do not implement React, FastAPI, SQLite or R2 during this milestone.

### Milestone 2 — Cloudflare R2 Integration

Objectives:

- Configure R2 credentials.
- Configure Modal Secrets.
- Implement image upload.
- Implement presigned URL generation.
- Verify private object access.
- Implement bounded upload retries.
- Test failure handling.
- Store appropriate completion metadata.

Acceptance criteria:

- Modal generates and uploads an image.
- The image is accessible through a valid presigned URL.
- The bucket remains private.
- Object keys are deterministic.
- Credentials are never exposed to the frontend.

### Milestone 3 — FastAPI and Asynchronous Jobs

Objectives:

- Implement FastAPI.
- Introduce SQLite.
- Configure SQLAlchemy and Alembic.
- Implement asynchronous Modal job submission.
- Implement job status retrieval.
- Persist generation metadata.
- Implement idempotency.
- Handle failures and ambiguous submission outcomes.
- Implement reconciliation.
- Implement image URL retrieval.

Acceptance criteria:

- Job submission returns HTTP 202 without waiting for inference.
- Job status can be retrieved independently.
- Multiple jobs can be submitted.
- Job history survives backend restarts.
- Completed images are retrievable.
- Duplicate submissions are handled.
- Confirmed terminal failures are reported.
- Ambiguous outcomes do not trigger blind retries.

### Milestone 4 — React Frontend

Objectives:

- Initialize React, TypeScript and Vite.
- Configure Tailwind CSS and shadcn/ui.
- Establish visual identity using frontend-design.
- Apply framework-independent React best practices.
- Build the generation interface.
- Implement TanStack Query integration.
- Implement job status polling.
- Display generated images.
- Build the image gallery.
- Implement downloads, deletion and confirmed failure retries.

Acceptance criteria:

- Images can be generated entirely through the browser.
- The interface remains responsive during inference.
- Pending and completed jobs are displayed.
- Job history survives browser refreshes.
- Images are retrieved directly from R2.
- Loading and error states are accessible.
- Type checking, linting and relevant tests pass.

### Milestone 5 — Distributed Systems and Message Brokers

Objectives:

- Introduce RabbitMQ through Docker Compose.
- Introduce PostgreSQL if justified.
- Implement job producers and consumers.
- Explore message routing.
- Implement acknowledgements.
- Implement bounded retries.
- Implement dead-letter queues.
- Implement backpressure.
- Handle duplicate message delivery.
- Explore transactional outbox patterns.
- Introduce failure injection.
- Compare the dedicated broker architecture against Modal-managed scheduling.

The goal is to understand when dedicated message brokers are useful and what additional complexity they introduce.

Do not introduce RabbitMQ simply because it is a popular infrastructure component.

### Milestone 6 — AI Inference Optimization

Objectives:

- Benchmark alternative GPU configurations.
- Compare quantization variants.
- Evaluate Turbo LoRA.
- Optimize model loading.
- Optimize cold starts.
- Evaluate warm container reuse.
- Measure end-to-end generation latency.
- Measure cost per generated image.
- Evaluate additional models.
- Introduce model routing where justified.
- Implement image-to-image generation.
- Implement image editing.
- Add observability.
- Perform load testing.

Compare optimizations using measured results rather than assumptions.

## 15. Testing Strategy

### Unit Tests

- Generation request validation.
- Job state transitions.
- Idempotency logic.
- Error handling.
- Object key generation.
- Configuration validation.
- Model parameter validation.
- Frontend state and interaction logic.

### Integration Tests

- FastAPI and SQLite integration.
- Modal integration using explicitly authorized test executions.
- R2 upload and retrieval.
- Asynchronous job lifecycle.
- Job recovery and reconciliation.
- Frontend and backend integration.

### Failure Testing

- Simulate Modal submission errors.
- Simulate worker failures.
- Simulate upload failures.
- Simulate duplicate requests.
- Simulate database update failures.
- Simulate backend restarts.
- Simulate expired signed URLs.

Ordinary local test execution must never provision GPU infrastructure or incur unexpected cloud charges.

## 16. Observability

Initially record:

- Application job ID.
- Modal call ID.
- Model identifier and revision.
- GPU type.
- Model loading duration.
- Inference duration.
- Upload duration.
- End-to-end job duration.
- Image dimensions.
- Inference parameters.
- Terminal job status.
- Failure category.

Later introduce distributed tracing and metrics where justified.

Potential metrics include:

- Generation success rate.
- Queue wait time.
- Cold-start frequency.
- P50 and P95 generation latency.
- GPU execution time.
- Estimated and observed cost per image.
- Retry frequency.
- Failure frequency by category.

Do not fabricate performance measurements.

## 17. Documentation Requirements

Maintain the following files:

### AGENTS.md

Persistent engineering instructions, coding conventions, skill usage and workflow constraints.

### docs/project-spec.md

This document. Source of truth for project requirements and architecture constraints.

### docs/architecture.md

Current implemented architecture, component boundaries, request lifecycle and failure handling.

### docs/roadmap.md

Milestone progress, completed tasks, remaining work, blockers and next steps.

### docs/decisions/

Architectural decision records documenting significant choices and tradeoffs.

### README.md

Practical setup instructions, development commands, configuration, testing and deployment procedures.

Documentation must reflect actual implementation rather than planned features presented as completed work.

Do not overwrite AGENTS.md or this specification without approval.

## 18. Learning Methodology

This project is both a functional application and an AI engineering learning exercise.

When introducing an important component, explain:

- What problem it solves.
- Why it is appropriate for this project.
- What alternative architectures exist.
- What tradeoffs are involved.
- What failure scenarios are possible.
- How the implementation handles those failures.

Focus educational explanations on:

- Python engineering.
- AI inference.
- Model quantization.
- GPU memory management.
- Serverless infrastructure.
- Message queues.
- Object storage.
- Distributed system consistency.
- Reliability engineering.
- Observability.
- Cost optimization.

Do not spend unnecessary time explaining routine React and TypeScript concepts.

## 19. Current Project Status

- Modal account: Created.
- Cloudflare account: Created.
- Repository: Initial setup.
- Frontend skills: Installed.
- Implementation: Not started.
- Current milestone: Milestone 1.
- Model compatibility: Not yet experimentally verified.
- GPU performance: Not yet benchmarked.
- Cloud infrastructure deployment: Not yet verified.

Begin with Milestone 1 only.

Do not proceed to subsequent milestones until the current milestone has been validated and approved.
