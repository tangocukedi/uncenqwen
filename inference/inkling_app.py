"""Private Modal RPC worker for Inkling inference with llama.cpp."""

import http.client
import json
import os
import subprocess
from contextlib import closing
from time import monotonic, sleep

import modal

from inference.inkling_model import (
    ALIAS,
    APP_NAME,
    BUNDLE,
    FRAME_LOOP,
    IMAGE_PREFIX,
    MOUNT,
    PROJECTOR,
    VOLUME_NAME,
    WEIGHTS,
    InklingAnswer,
    InklingFailure,
    InklingTurn,
)

MAX_OUTPUT_TOKENS = 2048

gpu = os.getenv("INKLING_GPU_TYPE", "L4")
if gpu not in {"L4", "A10"}:
    raise ValueError("INKLING_GPU_TYPE must be L4 or A10 for the existing CUDA build.")

app = modal.App(APP_NAME)
volume = modal.Volume.from_name(VOLUME_NAME)
image = (
    modal.Image.from_registry("nvidia/cuda:12.8.1-devel-ubuntu24.04", add_python="3.12")
    .entrypoint([])
    .apt_install("build-essential", "cmake", "git", "ca-certificates")
    .run_commands(
        "git clone --depth 1 --branch b12600 https://github.com/ggml-org/llama.cpp /opt/llama.cpp",
        # The CPU builder has no NVIDIA driver. Modal supplies it to the GPU worker.
        "cmake -S /opt/llama.cpp -B /opt/llama.cpp/build -DGGML_CUDA=ON "
        "-DCMAKE_CUDA_ARCHITECTURES=86 -DGGML_NATIVE=OFF -DLLAMA_BUILD_TESTS=OFF "
        "-DCMAKE_EXE_LINKER_FLAGS=-Wl,--allow-shlib-undefined",
        "cmake --build /opt/llama.cpp/build --target llama-server --parallel 4",
    )
    .add_local_python_source("inference")
)


def user_message(prompt: str, image_url: str | None) -> dict[str, object]:
    content: list[dict[str, object]] = [{"type": "text", "text": prompt}]
    if image_url is not None:
        if not image_url.startswith(IMAGE_PREFIX) or len(image_url) > 6 * 1024 * 1024:
            raise ValueError("Inkling expects a bounded inline JPEG.")
        content.append({"type": "image_url", "image_url": {"url": image_url}})
    return {"role": "user", "content": content}


def chat_payload(
    prompt: str, image_url: str | None, history: list[InklingTurn] | None = None
) -> str:
    messages: list[dict[str, object]] = []
    for turn in history or ():
        messages.append(user_message(turn["prompt"], turn["image_url"]))
        messages.append({"role": "assistant", "content": turn["answer"]})
    messages.append(user_message(prompt, image_url))
    return json.dumps(
        {
            "model": ALIAS,
            "messages": messages,
            "reasoning_effort": "low",
            "reasoning_budget_tokens": 256,
            "stop": [FRAME_LOOP],
            "max_tokens": MAX_OUTPUT_TOKENS,
            "stream": False,
        }
    )


def parse_answer(raw: bytes) -> InklingAnswer | InklingFailure:
    try:
        if len(raw) > 1024 * 1024:
            raise ValueError("Oversized response.")
        choice = json.loads(raw)["choices"][0]
        reason = choice["finish_reason"]
        if reason not in ("stop", "length"):
            raise ValueError("Unexpected finish reason.")
        text = choice["message"].get("content")
        if text is None:
            text = ""
        if not isinstance(text, str):
            raise ValueError("Missing answer text.")
    except (ValueError, KeyError, TypeError, IndexError, AttributeError):
        raise RuntimeError("The Inkling runtime returned no answer.") from None
    visible, loop, _ = text.partition(FRAME_LOOP)
    if not visible.strip():
        return {"error": "no_visible_reply"}
    return {"text": visible.strip(), "truncated": reason == "length" or bool(loop)}


def read_completion(response: http.client.HTTPResponse) -> InklingAnswer | InklingFailure:
    if response.status == 200:
        return parse_answer(response.read(1024 * 1024 + 1))
    if response.status == 400:
        try:
            error = json.loads(response.read(8192))["error"]["type"]
        except (ValueError, KeyError, TypeError):
            error = None
        if error == "exceed_context_size_error":
            return {"error": "context_length"}
    raise RuntimeError("The Inkling runtime rejected the request.")


@app.cls(
    image=image,
    gpu=gpu,
    memory=16384,
    volumes={MOUNT: volume.with_mount_options(read_only=True)},
    min_containers=0,
    max_containers=1,
    scaledown_window=30,
    startup_timeout=300,
    timeout=600,
    retries=0,
)
class Inkling:
    server: subprocess.Popen[bytes] | None = None

    @modal.enter()
    def load(self) -> None:
        if not all((BUNDLE / name).is_file() for name in ("READY", WEIGHTS, PROJECTOR)):
            raise RuntimeError("Prepare the Inkling model cache before inference.")
        self.server = subprocess.Popen(
            [
                "/opt/llama.cpp/build/bin/llama-server",
                "--host",
                "127.0.0.1",
                "--port",
                "8081",
                "--alias",
                ALIAS,
                "-m",
                str(BUNDLE / WEIGHTS),
                "--mmproj",
                str(BUNDLE / PROJECTOR),
                "--jinja",
                "-c",
                "8192",
                "--parallel",
                "1",
                "--n-gpu-layers",
                "99",
                "--no-webui",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            deadline = monotonic() + 240
            while self.server.poll() is None and monotonic() < deadline:
                try:
                    with closing(http.client.HTTPConnection("127.0.0.1", 8081, timeout=2)) as conn:
                        conn.request("GET", "/health")
                        with conn.getresponse() as reply:
                            if reply.status == 200:
                                return
                except (OSError, http.client.HTTPException):
                    pass
                sleep(1)
            raise RuntimeError("The Inkling runtime failed to start.")
        except BaseException:
            self._stop_server()
            raise

    @modal.exit()
    def shutdown(self) -> None:
        self._stop_server()

    def _stop_server(self) -> None:
        server = self.server
        if server is not None and server.poll() is None:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()

    @modal.method()
    def answer(
        self, prompt: str, image_url: str | None, history: list[InklingTurn] | None = None
    ) -> InklingAnswer | InklingFailure:
        body = chat_payload(prompt, image_url, history)
        with closing(http.client.HTTPConnection("127.0.0.1", 8081, timeout=300)) as connection:
            connection.request(
                "POST", "/v1/chat/completions", body, {"Content-Type": "application/json"}
            )
            with connection.getresponse() as response:
                return read_completion(response)
