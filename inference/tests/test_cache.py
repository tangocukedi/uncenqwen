from pathlib import Path
from unittest.mock import Mock

import pytest

from inference.cache import (
    BASE_FILES,
    BASE_ID,
    MODEL_ID,
    MODEL_REVISION,
    VARIANT,
    Bundle,
    prepare_bundle,
)


def fetch_fixture(repo: str, revision: str, filename: str, destination: Path) -> None:
    path = destination / filename
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_bytes(b"fixture")


def test_preparation_publishes_complete_bundle_and_reuses_it(tmp_path: Path) -> None:
    bundle = Bundle(tmp_path, "a" * 40, "b" * 40)
    fetch = Mock(side_effect=fetch_fixture)
    committed: list[bool] = []

    def commit() -> None:
        committed.append((bundle.path / "READY").exists())

    prepare_bundle(bundle, commit, fetch)
    assert committed == [False, True]
    assert [call.args for call in fetch.call_args_list] == [
        *((BASE_ID, bundle.base_revision, f, bundle.path / "base") for f in BASE_FILES),
        (MODEL_ID, bundle.model_revision, VARIANT, bundle.path),
    ]
    assert [f for f in BASE_FILES if f.startswith("transformer/")] == ["transformer/config.json"]
    fetch.reset_mock()
    prepare_bundle(bundle, commit, fetch)
    fetch.assert_not_called()
    bundle.require_complete()
    (bundle.path / VARIANT).unlink()
    with pytest.raises(FileNotFoundError, match="component"):
        bundle.require_complete()
    prepare_bundle(bundle, commit, fetch)
    bundle.require_complete()


def test_failed_commit_leaves_no_ready_marker(tmp_path: Path) -> None:
    bundle = Bundle(tmp_path, "a" * 40, "b" * 40)
    with pytest.raises(OSError, match="commit"):
        prepare_bundle(bundle, Mock(side_effect=OSError("commit")), fetch_fixture)
    with pytest.raises(FileNotFoundError, match="CPU download"):
        bundle.require_complete()
    prepare_bundle(bundle, Mock(), fetch_fixture)
    bundle.require_complete()


def test_wrong_gguf_digest_cannot_be_published(tmp_path: Path) -> None:
    bundle = Bundle(tmp_path, "a" * 40, MODEL_REVISION)
    commit = Mock()
    with pytest.raises(ValueError, match="SHA-256"):
        prepare_bundle(bundle, commit, fetch_fixture)
    commit.assert_not_called()
    assert not (bundle.path / "READY").exists()


@pytest.mark.parametrize("revision", ["main", "../evil", "ab1234", "z" * 40])
def test_revisions_are_immutable_commits(tmp_path: Path, revision: str) -> None:
    with pytest.raises(ValueError, match="commit"):
        Bundle(tmp_path, revision, "b" * 40)
