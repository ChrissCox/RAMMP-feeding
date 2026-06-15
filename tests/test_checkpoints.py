"""Tests for the configurable checkpoint resolver."""

from __future__ import annotations

import pytest

from feeding_deployment.utils.checkpoints import (
    CheckpointNotFoundError,
    resolve_checkpoint,
)


def test_returns_existing_default_path(tmp_path):
    f = tmp_path / "model.tar"
    f.write_bytes(b"x")
    assert resolve_checkpoint(f, description="m") == f


def test_env_override_takes_precedence(tmp_path, monkeypatch):
    real = tmp_path / "real.pth"
    real.write_bytes(b"x")
    monkeypatch.setenv("FD_TEST_CKPT", str(real))
    # default doesn't exist, but the env override does -> resolves to the override
    resolved = resolve_checkpoint(tmp_path / "missing.pth", env_var="FD_TEST_CKPT", description="m")
    assert resolved == real


def test_missing_raises_clear_error(tmp_path):
    missing = tmp_path / "absent.tar"
    with pytest.raises(CheckpointNotFoundError) as exc:
        resolve_checkpoint(
            missing,
            env_var="FD_SOME_VAR",
            description="DECA model weights (deca_model.tar)",
            fetch_hint="Run fetch_data.sh.",
        )
    msg = str(exc.value)
    assert "DECA model weights (deca_model.tar)" in msg
    assert str(missing) in msg
    assert "FD_SOME_VAR" in msg          # tells the user how to override
    assert "Run fetch_data.sh." in msg   # tells the user how to obtain it


def test_unset_env_falls_back_to_default(tmp_path, monkeypatch):
    monkeypatch.delenv("FD_TEST_CKPT", raising=False)
    f = tmp_path / "default.pth"
    f.write_bytes(b"x")
    assert resolve_checkpoint(f, env_var="FD_TEST_CKPT", description="m") == f
