import hashlib
from email.message import Message
from io import BytesIO
from pathlib import Path
from unittest.mock import MagicMock
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit
from uuid import UUID

import pytest
from botocore.stub import Stubber

from inference.r2 import R2Storage, image_key
from inference.r2_smoke import verify_private_download
from inference.smoke import HEIGHT, WIDTH
from inference.tests.test_smoke import image_bytes

JOB = UUID("00000000-0000-4000-8000-000000000001")


@pytest.fixture
def r2(monkeypatch: pytest.MonkeyPatch) -> R2Storage:
    monkeypatch.setenv("R2_ACCOUNT_ID", "a" * 32)
    monkeypatch.setenv("R2_ACCESS_KEY_ID", "fake-access-key")
    monkeypatch.setenv("R2_SECRET_ACCESS_KEY", "fake-secret")
    monkeypatch.setenv("R2_BUCKET_NAME", "test-bucket")
    return R2Storage.from_env()


def test_upload_request_and_signed_url(r2: R2Storage) -> None:
    png = b"fixture"
    with Stubber(r2.client) as stub:
        stub.add_response(
            "put_object",
            {},
            {
                "Bucket": "test-bucket",
                "Key": f"images/{JOB}.png",
                "Body": png,
                "ContentType": "image/png",
                "IfNoneMatch": "*",
                "Metadata": {"width": "768", "sha256": hashlib.sha256(png).hexdigest()},
            },
        )
        assert r2.upload_image(JOB, png, {"width": "768"}) == image_key(JOB)
    url = urlsplit(r2.presign_image(JOB))
    assert url.path == f"/test-bucket/images/{JOB}.png"
    params = parse_qs(url.query)
    assert params["X-Amz-Expires"] == ["300"]
    assert params["X-Amz-Signature"]
    download = urlsplit(r2.presign_image(JOB, download=True))
    assert parse_qs(download.query)["response-content-disposition"] == [
        f'attachment; filename="{JOB}.png"'
    ]


@pytest.mark.parametrize("same_image", [True, False])
def test_existing_image_is_reconciled_without_overwrite(r2: R2Storage, same_image: bool) -> None:
    png = b"fixture"
    digest = hashlib.sha256(png if same_image else b"other").hexdigest()
    with Stubber(r2.client) as stub:
        stub.add_client_error("put_object", "PreconditionFailed", http_status_code=412)
        stub.add_response(
            "head_object",
            {"Metadata": {"sha256": digest}},
            {"Bucket": "test-bucket", "Key": image_key(JOB)},
        )
        if same_image:
            assert r2.upload_image(JOB, png, {}) == image_key(JOB)
        else:
            with pytest.raises(FileExistsError):
                r2.upload_image(JOB, png, {})
        stub.assert_no_pending_responses()


def test_permission_error_is_sanitized(r2: R2Storage) -> None:
    with Stubber(r2.client) as stub:
        stub.add_client_error(
            "put_object", "AccessDenied", service_message="sensitive detail", http_status_code=403
        )
        with pytest.raises(RuntimeError, match=r"^R2 image upload failed\.$"):
            r2.upload_image(JOB, b"fixture", {})


@pytest.mark.parametrize(
    ("status", "body"),
    [
        (403, b""),
        (
            400,
            b"<Error><Code>InvalidArgument</Code><Message>Authorization error</Message></Error>",
        ),
    ],
)
def test_private_download(
    r2: R2Storage, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, status: int, body: bytes
) -> None:
    unsigned = r2.unsigned_image_url(JOB)
    response = MagicMock()
    response.__enter__.return_value.read.return_value = image_bytes((WIDTH, HEIGHT))
    opener = MagicMock(
        side_effect=[HTTPError(unsigned, status, "Denied", Message(), BytesIO(body)), response]
    )
    monkeypatch.setattr("inference.r2_smoke.urlopen", opener)
    path = tmp_path / "download.png"
    verify_private_download(r2, JOB, path)
    assert path.read_bytes().startswith(b"\x89PNG")
    assert opener.call_args_list[0].args == (unsigned,)
    assert "X-Amz-Signature=" in opener.call_args_list[1].args[0]


def test_unrelated_bad_request_fails_smoke(
    r2: R2Storage, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    body = b"<Error><Code>InvalidArgument</Code><Message>Invalid range</Message></Error>"
    error = HTTPError(r2.unsigned_image_url(JOB), 400, "Bad Request", Message(), BytesIO(body))
    opener = MagicMock(side_effect=error)
    monkeypatch.setattr("inference.r2_smoke.urlopen", opener)
    with pytest.raises(RuntimeError, match="Unsigned R2 request returned HTTP 400"):
        verify_private_download(r2, JOB, tmp_path / "download.png")
    opener.assert_called_once()


def test_public_object_fails_smoke(
    r2: R2Storage, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    response = MagicMock()
    response.__enter__.return_value.status = 200
    opener = MagicMock(return_value=response)
    monkeypatch.setattr("inference.r2_smoke.urlopen", opener)
    path = tmp_path / "download.png"
    with pytest.raises(RuntimeError, match="Unsigned R2 request unexpectedly"):
        verify_private_download(r2, JOB, path)
    opener.assert_called_once()
    assert not path.exists()


def test_private_video_content_type_key_and_download_name(r2: R2Storage) -> None:
    data = b"mock-mp4"
    key = f"videos/{JOB}.mp4"
    with Stubber(r2.client) as stub:
        stub.add_response(
            "put_object",
            {},
            {
                "Bucket": r2.bucket,
                "Key": key,
                "ContentType": "video/mp4",
                "Body": data,
                "IfNoneMatch": "*",
                "Metadata": {"sha256": hashlib.sha256(data).hexdigest()},
            },
        )
        assert r2.upload_video(JOB, data, {}) == key
    parsed = urlsplit(r2.presign(key, download=True))
    assert parsed.path.endswith("/" + key)
    params = parse_qs(parsed.query)
    assert params["response-content-disposition"] == [f'attachment; filename="{JOB}.mp4"']
    assert params["X-Amz-Expires"] == ["300"]
