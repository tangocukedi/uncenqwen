# Implementation roadmap

## Milestone 1 · Model inference proof of concept


| Work | Evidence and status |
| --- | --- |
| Model and runtime selection | Confirmed both immutable revisions, exact component list, GGUF support, dependency resolution and published memory evidence. See the [baseline decision](decisions/0001-qwen-gguf-baseline.md). |
| Cache and inference | Implemented CPU-only preparation, revision-specific persistent Volume cache, offline GPU initialization, CLI PNG retrieval and phase measurements. See [architecture](architecture.md). |
| Local verification | 15 CPU-only tests passed. Ruff lint and format checks, strict mypy and frozen lock consistency passed. A frozen Linux x86-64 GPU installation dry run succeeded. Both Modal CLI entry points parsed locally. ML imports are Linux-only and the worker unit test uses doubles. |

### Estimates

The baseline targets one L4 at $0.000222 per allocated second. For illustration, ten allocated GPU minutes cost about $0.133 GPU-only. The worker also requests 48 GiB of host memory, about $0.064 for those same ten minutes at $0.00000222/GiB-second. CPU, builds, preparation, storage and account allowances affect the final charge. Cold initialization and idle time can contribute to billed duration. These figures use a hypothetical duration. Actual allocation can exceed ten minutes. The payload occupies about 22.46 GiB before cache metadata. [Modal pricing](https://modal.com/pricing)



## Later milestones

| Milestone | Status |
| --- | --- |
| 5 · Distributed systems and message brokers | Unstarted |
| 6 · AI inference optimization | Unstarted |
