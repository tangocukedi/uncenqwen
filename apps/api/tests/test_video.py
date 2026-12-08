import base64
from io import BytesIO
from unittest.mock import MagicMock
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from apps.api.cloud import Uncertain
from apps.api.database import utc_now
from apps.api.main import create_app
from apps.api.tests.test_jobs import Runner, Storage
from apps.api.tests.test_jobs import database as database
from inference.r2 import video_key
from inference.video_model import MODEL_ID, REVISION


@pytest.mark.parametrize("first_frame", [False, True])
def test_submit_and_recover_video_after_restart(database: str, first_frame: bool) -> None:
    runner, videos = MagicMock(spec=Runner), MagicMock(spec=Storage)

    def api() -> TestClient:
        return TestClient(
            create_app(
                database,
                Runner(),
                Storage(),
                cloud_enabled=True,
                video_enabled=True,
                video_runner=runner,
                videos=videos,
            ),
            base_url="http://localhost",
        )

    payload: dict[str, object] = {"prompt": "Steam rising from a mug"}
    if first_frame:
        payload["numFrames"] = 345
    if first_frame:
        with BytesIO() as buf:
            Image.new("RGB", (32, 32)).save(buf, "PNG")
            payload["imageBase64"] = base64.b64encode(buf.getvalue()).decode()
    runner.submit.return_value = "fc-fixture"
    key = {"Idempotency-Key": "clip-1"}
    with api() as client:
        response = client.post("/api/videos", json=payload, headers=key)
        assert response.status_code == 202
        job = response.json()
        job_id = UUID(job["id"])
        assert job["status"] == "PENDING"
        assert client.post("/api/videos", json=payload, headers=key).json()["id"] == job["id"]
        assert runner.submit.call_count == 1
        frame, frames = runner.submit.call_args.args[-2:]
        assert frames == job["numFrames"] == (345 if first_frame else 124)
        assert (
            client.post("/api/videos", json={**payload, "numFrames": 192}, headers=key).status_code
            == 409
        )
        assert (
            client.post("/api/videos", json={**payload, "numFrames": 360}, headers=key).status_code
            == 422
        )
        if first_frame:
            with Image.open(BytesIO(frame)) as normalized:
                assert normalized.format == "JPEG"
        else:
            assert frame is None
    with api() as restarted:
        assert restarted.get("/api/jobs").json() == []
        assert restarted.get("/api/jobs?kind=video").json()[0]["id"] == job["id"]
        record = {
            "job_id": str(job_id),
            "model": MODEL_ID,
            "model_revision": REVISION,
            "seed": job["seed"],
            "completed_at": utc_now(),
            "inference_seconds": 12,
        }
        # A missing Modal result can be reconciled against the private MP4.
        runner.poll.side_effect = Uncertain()
        videos.completion.return_value = record
        url = f"/api/jobs/{job_id}"
        detail = restarted.get(url).json()
        assert detail["numFrames"] == frames
        assert detail["status"] == "COMPLETED" and detail["objectKey"] == video_key(job_id)
        assert restarted.get(f"{url}/image-url").status_code == 409
        videos.presign.return_value = "https://fixture.invalid/clip.mp4"
        link = restarted.get(f"{url}/video-url?download=true")
        assert link.json()["videoUrl"] == videos.presign.return_value
        assert link.headers["cache-control"] == "no-store"
        videos.presign.assert_called_once_with(job_id, download=True)
        assert restarted.delete(url).status_code == 204
        videos.delete.assert_called_once_with(job_id)


def test_video_cost_gate_and_invalid_frame(database: str) -> None:
    runner = MagicMock(spec=Runner)
    key = {"Idempotency-Key": "clip-1"}
    for enabled, code in [(False, 503), (True, 422)]:
        with TestClient(
            create_app(
                database,
                Runner(),
                Storage(),
                cloud_enabled=True,
                video_enabled=enabled,
                video_runner=runner,
            ),
            base_url="http://localhost",
        ) as client:
            assert client.get("/api/videos/config").json() == {"enabled": enabled}
            payload = {"prompt": "A pan", "imageBase64": "ZmFrZQ=="}
            assert client.post("/api/videos", json=payload, headers=key).status_code == code
            assert (
                client.post(
                    "/api/videos",
                    json=payload,
                    headers={**key, "Origin": "https://elsewhere.invalid"},
                ).status_code
                == 403
            )
    runner.submit.assert_not_called()
