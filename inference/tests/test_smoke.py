from io import BytesIO
from pathlib import Path
from unittest.mock import Mock
from uuid import UUID

import pytest
from PIL import Image

from inference import modal_app
from inference.r2 import R2_ENV
from inference.smoke import HEIGHT, WIDTH, Measurement, Result, save_png, validate_inputs


def image_bytes(size: tuple[int, int]) -> bytes:
    encoded = BytesIO()
    Image.new("RGB", size).save(encoded, format="PNG")
    return encoded.getvalue()


@pytest.mark.parametrize(("prompt", "seed"), [("  ", 42), ("a mug", -1), ("a mug", 2**63)])
def test_invalid_inputs(prompt: str, seed: int) -> None:
    with pytest.raises(ValueError):
        validate_inputs(prompt, seed)


def test_smoke_cli_retrieves_image(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    output = tmp_path / "out" / "result.png"
    worker = Mock()
    monkeypatch.setattr(modal_app, "Inference", worker)
    volume = Mock()
    volume.read_file.return_value = iter([])
    monkeypatch.setattr(modal_app, "volume", volume)
    data = image_bytes((WIDTH, HEIGHT))
    worker.return_value.generate.remote.return_value = Result(
        data, Measurement("fixture", 10, 1.0, 4, 2.5, 5, 8)
    )
    modal_app.smoke("private test prompt", 42, str(output))
    assert output.read_bytes() == data
    text = capsys.readouterr().out
    assert "private test prompt" not in text
    assert '"inference_seconds": 2.5' in text
    with pytest.raises(FileExistsError):
        modal_app.smoke("private test prompt", 42, str(output))
    worker.return_value.generate.remote.assert_called_once_with("private test prompt", 42)


def test_missing_cache_stops_before_gpu(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    volume = Mock()
    volume.read_file.side_effect = FileNotFoundError()
    worker = Mock()
    monkeypatch.setattr(modal_app, "volume", volume)
    monkeypatch.setattr(modal_app, "Inference", worker)
    with pytest.raises(FileNotFoundError, match="CPU download"):
        modal_app.smoke("a mug", 42, str(tmp_path / "out.png"))
    worker.assert_not_called()


def test_r2_smoke_attaches_secret_when_invoking_worker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    job_id = UUID("00000000-0000-4000-8000-000000000001")
    output = tmp_path / "r2.png"
    secret_lookup = Mock()
    storage_factory = Mock()
    worker = Mock()
    download = Mock()
    monkeypatch.setenv("MODAL_R2_SECRET_NAME", "test-r2-secret")
    monkeypatch.setattr("inference.modal_app.modal.Secret.from_name", secret_lookup)
    monkeypatch.setattr("inference.modal_app.R2Storage.from_env", storage_factory)
    monkeypatch.setattr(modal_app, "Inference", worker)
    monkeypatch.setattr(modal_app, "require_model_cache", Mock())
    monkeypatch.setattr(modal_app, "uuid4", lambda: job_id)
    monkeypatch.setattr(modal_app, "verify_private_download", download)
    remote = worker.with_options.return_value.return_value.generate_to_r2.remote
    remote.return_value = {"object_key": f"images/{job_id}.png"}

    modal_app.smoke_r2("a mug", 42, str(output))

    secret_lookup.assert_called_once_with("test-r2-secret", required_keys=list(R2_ENV))
    worker.with_options.assert_called_once_with(secrets=[secret_lookup.return_value])
    remote.assert_called_once_with(job_id, "a mug", 42)
    download.assert_called_once_with(storage_factory.return_value, job_id, output)


@pytest.mark.parametrize("data", [b"invalid", image_bytes((2, 2))])
def test_invalid_response_creates_no_image(tmp_path: Path, data: bytes) -> None:
    path = tmp_path / "out.png"
    with pytest.raises((OSError, ValueError)):
        save_png(data, path)
    assert not path.exists()
