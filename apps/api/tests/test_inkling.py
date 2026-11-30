import base64
import binascii
import json
from io import BytesIO
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from apps.api.main import create_app
from apps.api.tests.test_jobs import Runner, Storage
from apps.api.tests.test_jobs import database as database
from inference.inkling_app import chat_payload, parse_answer


def inkling_client(database: str, enabled: bool = True) -> TestClient:
    return TestClient(
        create_app(database, Runner(), Storage(), inkling_enabled=enabled),
        base_url="http://localhost",
    )


@pytest.mark.parametrize("with_image", [False, True])
def test_inkling_submits_once_and_polls_modal(
    database: str, monkeypatch: pytest.MonkeyPatch, with_image: bool
) -> None:
    lookup = MagicMock()
    spawn = lookup.return_value.return_value.answer.spawn
    spawn.return_value.object_id = "fc-InklingFixture"
    call = MagicMock()
    call.return_value.get.side_effect = [TimeoutError(), "A blue mug."]
    monkeypatch.setattr("apps.api.inkling.modal.Cls.from_name", lookup)
    monkeypatch.setattr("apps.api.inkling.modal.FunctionCall.from_id", call)
    api = inkling_client(database)
    payload = {"prompt": "What do you see?"}
    if with_image:
        image = BytesIO()
        Image.new("RGB", (32, 32), "blue").save(image, format="PNG")
        payload["imageBase64"] = base64.b64encode(image.getvalue()).decode("ascii")

    reply = api.post("/api/inkling", json=payload)
    assert reply.status_code == 202
    assert reply.headers["Cache-Control"] == "no-store"
    lookup.assert_called_once_with("qwen-inkling", "Inkling")
    spawn.assert_called_once()
    prompt, url = spawn.call_args.args
    assert prompt == "What do you see?"
    if with_image:
        prefix, raw = url.split(",")
        assert prefix == "data:image/jpeg;base64"
        with Image.open(BytesIO(binascii.a2b_base64(raw))) as converted:
            assert converted.format == "JPEG"
    else:
        assert url is None
    ticket = reply.json()["id"]
    tampered = ticket[:-1] + ("1" if ticket.endswith("0") else "0")
    assert api.get(f"/api/inkling/{tampered}").status_code == 404
    call.assert_not_called()
    assert api.get(f"/api/inkling/{ticket}").json()["status"] == "PENDING"
    assert api.get(f"/api/inkling/{ticket}").json()["text"] == "A blue mug."
    assert call.return_value.get.call_count == 2
    call.return_value.get.assert_called_with(timeout=0)


def test_bad_image_cross_origin_and_disabled_gate_never_reach_modal(
    database: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    lookup = MagicMock()
    monkeypatch.setattr("apps.api.inkling.modal.Cls.from_name", lookup)
    api = inkling_client(database)
    invalid_image = api.post("/api/inkling", json={"prompt": "Test", "imageBase64": "aHR0cHM6Ly8="})
    assert invalid_image.status_code == 422
    cross_origin = api.post(
        "/api/inkling", json={"prompt": "Test"}, headers={"Origin": "https://example.com"}
    )
    assert cross_origin.status_code == 403
    assert (
        inkling_client(database, False).post("/api/inkling", json={"prompt": "Test"}).status_code
        == 503
    )
    lookup.assert_not_called()


def test_worker_rejects_remote_image_urls() -> None:
    with pytest.raises(ValueError, match="inline JPEG"):
        chat_payload("Describe it", "https://example.com/photo.png")


@pytest.mark.parametrize("reason", ["stop", "length"])
def test_worker_preserves_length_finish_reason(reason: str) -> None:
    assert json.loads(chat_payload("Describe it", None))["max_tokens"] == 2048
    payload = {"choices": [{"finish_reason": reason, "message": {"content": "A blue mug"}}]}
    assert parse_answer(json.dumps(payload).encode()) == {
        "text": "A blue mug",
        "truncated": reason == "length",
    }


def test_length_limited_result_reaches_status_endpoint(
    database: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    lookup = MagicMock()
    lookup.return_value.return_value.answer.spawn.return_value.object_id = "fc-InklingFixture"
    call = MagicMock()
    call.return_value.get.side_effect = [
        {"text": "A blue mug", "truncated": True},
        {"text": "", "truncated": True},
    ]
    monkeypatch.setattr("apps.api.inkling.modal.Cls.from_name", lookup)
    monkeypatch.setattr("apps.api.inkling.modal.FunctionCall.from_id", call)
    api = inkling_client(database)
    ticket = api.post("/api/inkling", json={"prompt": "Describe it"}).json()["id"]

    answer = api.get(f"/api/inkling/{ticket}").json()
    assert answer == {"status": "COMPLETED", "text": "A blue mug", "error": None, "truncated": True}
    empty = api.get(f"/api/inkling/{ticket}").json()
    assert empty["status"] == "FAILED"
    assert empty["error"] == "Inkling reached its limit before returning an answer."
