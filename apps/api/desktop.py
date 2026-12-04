"""Serve the built studio and its API on a loopback port for the macOS app."""

import asyncio
import os
import socket
import sys
from pathlib import Path
from threading import Thread

import uvicorn
from alembic import command
from alembic.config import Config
from fastapi.staticfiles import StaticFiles


async def serve(assets: Path) -> None:
    # The launcher has already loaded .env.r2 through uv.
    os.environ["QWEN_API_ENABLE_CLOUD"] = "1"
    os.environ["QWEN_API_ENABLE_INKLING"] = "1"
    os.environ.setdefault("MODAL_R2_SECRET_NAME", "qwen-r2")

    from apps.api.main import app

    app.mount("/", StaticFiles(directory=assets, html=True), name="studio")
    server = uvicorn.Server(
        uvicorn.Config(app, access_log=False, proxy_headers=False, timeout_graceful_shutdown=3)
    )
    loop = asyncio.get_running_loop()

    def stop_when_launcher_exits() -> None:
        os.read(sys.stdin.fileno(), 1)
        if not loop.is_closed():
            loop.call_soon_threadsafe(setattr, server, "should_exit", True)

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        Thread(target=stop_when_launcher_exits, daemon=True).start()
        task = asyncio.create_task(server.serve(sockets=[listener]))
        while not server.started and not task.done():
            await asyncio.sleep(0.05)
        if server.started and not server.should_exit:
            print(port, flush=True)
        await task
        if not server.started and not server.should_exit:
            raise SystemExit(1)


def main(assets: Path) -> None:
    if not (assets / "index.html").is_file():
        raise SystemExit("Studio frontend build is missing.")
    os.environ.setdefault("DATABASE_URL", "sqlite:///./qwen-jobs.db")
    command.upgrade(Config("alembic.ini"), "head")
    asyncio.run(serve(assets))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
