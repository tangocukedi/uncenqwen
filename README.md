# Qwen image inference proof of concept

The project runs a text-to-image pipeline on Modal and retrieves PNGs on the local Mac. The worker defaults to an A10. Set `MODAL_GPU_TYPE` explicitly to select a different GPU. The [roadmap](docs/roadmap.md) records the L4 baseline and the A10 benchmark.

## Local setup

From the repository root, use Python 3.12 and uv. The default environment contains the Modal client, Pillow and development tools. The Linux ML dependencies live in a separate lockfile group.

```sh
uv sync --locked --python 3.12
uv run --locked python -m pytest -q
uv run --locked ruff check inference
uv run --locked ruff format --check inference
uv run --locked mypy
uv run --locked modal run -m inference.modal_app::smoke --help
```

Defaults are in [.env.example](.env.example). To override them, copy the example to `.env`, edit the values, and add `--env-file .env` immediately after `uv run`. Run every command from the project root so Modal can locate the lockfile. The selected Hugging Face repositories allow public reads. For Modal authentication, use an existing CLI profile or authenticate interactively with `uv run modal setup`. [Modal setup](https://modal.com/docs/guide)

## Approved cloud smoke test

Obtain approval for the CPU cache setup and the 24.11 GB download before step 1, and for one billable GPU run before step 2. Each command runs an ephemeral app. Modal builds the required images, and the named Volume persists after the app exits.

1. Populate the cache on a CPU worker. Wait for successful completion.

   ```sh
   uv run --locked modal run -m inference.cache_app::download
   ```

2. Generate one 768 × 1152 image. The default prompt describes a blue ceramic mug, and the default seed is 42. The CLI creates the output directory and requires an unused filename.

   ```sh
   uv run --locked modal run -m inference.modal_app::smoke --output artifacts/smoke.png
   ```

3. Inspect the retrieved PNG. Record the CLI's JSON measurements in [docs/roadmap.md](docs/roadmap.md), along with the Modal run identifiers, termination status, and the corresponding usage from the Modal dashboard. The JSON omits prompt text. For a custom prompt, the CLI accepts `--prompt` and `--seed`. Prompt arguments may be retained in local shell history.

An interrupted download can be resumed by running the CPU command again after approval. If the GPU exhausts memory or times out, retain the failure and measurements available in Modal before deciding on another experiment. The source configures zero application retries and a single GPU type. Review Modal's invocation status before manually repeating an ambiguous run.

## Private R2 smoke test

The R2 smoke test needs a private bucket, an R2 S3 API token scoped to that bucket with object read and write access, and a Modal Secret. Obtain approval before provisioning cloud resources or running the smoke test.

1. In Cloudflare R2, use a private bucket with both the public development URL and public custom domains disabled. Create a bucket-scoped **Object Read & Write** API token and obtain its S3 access key ID and secret access key. [R2 credentials](https://developers.cloudflare.com/r2/api/tokens/) · [Public access settings](https://developers.cloudflare.com/r2/buckets/public-buckets/)
2. Put only `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, and `R2_BUCKET_NAME` into a local `.env.r2` file. Create a Modal Secret named `qwen-r2` with those same four fields using the Modal dashboard, or use the CLI below. The repository ignores `.env.r2`. [Modal Secrets](https://modal.com/docs/guide/secrets)

   ```sh
   uv run --locked modal secret create qwen-r2 --from-dotenv .env.r2
   ```

3. Once approved, run the smoke test against the existing model cache. It prints the job ID before submitting generation, verifies that unsigned S3 access is denied, then downloads and decodes the image through a five-minute presigned GET URL. The printed JSON contains the object key and measurements. For future runs, use a new output path to preserve the first result.

   ```sh
   MODAL_R2_SECRET_NAME=qwen-r2 uv run --locked --env-file .env.r2 modal run -m inference.modal_app::smoke_r2
   ```

The image remains in the private bucket under its printed key. If upload or download fails after inference, check that job key before spending on another generation. Keep signed URLs private while they are valid.

If the upload was confirmed and the local verification failed, retrieve the existing object by job ID after approving the R2 read.

```sh
uv run --locked --env-file .env.r2 python -m inference.r2_smoke JOB_ID --output artifacts/smoke-r2.png
```

[Architecture and measurement boundaries](docs/architecture.md) · [Model and dependency evidence](docs/decisions/0001-qwen-gguf-baseline.md) · [Project specification](docs/project-spec.md)

## Local job API

Run from the repository root. The API binds to localhost and starts with cloud operations disabled. Health and persisted job history are available in this mode.

```sh
uv sync --locked --python 3.12
uv run --locked alembic upgrade head
uv run --locked uvicorn apps.api.main:app --host 127.0.0.1 --port 8000
```

The interactive API docs are at `http://127.0.0.1:8000/docs`. The SQLite file defaults to `qwen-jobs.db`. If you set `DATABASE_URL`, use the same value for Alembic and Uvicorn. The database stores prompts and job metadata locally.

Live testing requires explicit approval to deploy the Modal app and submit a billable job. Once approved, deploy the worker through `uv run --locked modal deploy -m inference.modal_app`. Launch Uvicorn with `QWEN_API_ENABLE_CLOUD=1`, the existing R2 settings (for example `uv run --env-file .env.r2`), `MODAL_R2_SECRET_NAME`, and a `MODAL_APP_NAME` matching the deployed app if you overrode the default. Each submission can allocate a GPU. Polling ambiguous outcomes or deleting completed images can make R2 requests.

Send `POST /api/jobs` with `Content-Type: application/json`, a unique `Idempotency-Key` header, and a body such as `{"prompt":"A blue ceramic mug on a wooden table","seed":42}`. The response is HTTP 202 with a job ID and a `Location` header. Reuse the same idempotency key for a retry of the same request. Read its status at `GET /api/jobs/{job_id}` and respect `Retry-After`. Use `GET /api/jobs/{job_id}/image-url` for a fresh five-minute download link. `GET /api/jobs` lists recent jobs with `limit` and `offset`. `DELETE /api/jobs/{job_id}` deletes a terminal job and its image.

This milestone uses the validated 768 × 1152 baseline with 35 steps, true CFG 5.0, and a single-space negative prompt. You can omit those fields. If you omit the seed, the API chooses and persists one.

## Local image studio

Start the local job API on port 8000, then use Node 24 and pnpm 10 to run the frontend.

```sh
cd apps/web
pnpm install --frozen-lockfile
pnpm dev
```

Open `http://127.0.0.1:5173`. The dev server forwards `/api` to localhost port 8000. The blue mug shown in an empty workspace is a labeled sample from the Milestone 3 smoke test. Job history is loaded from SQLite through the API. To view that smoke job's saved history, point the API at `sqlite:///./artifacts/milestone-3.db` if the file exists locally.

The API starts with cloud operations disabled. Obtain approval before enabling them and running a generation or performing live R2 checks. The browser sends the prompt and optional seed to FastAPI, and completed images load directly from R2 through short-lived links.

```sh
pnpm lint
pnpm typecheck
pnpm test
pnpm build
```
