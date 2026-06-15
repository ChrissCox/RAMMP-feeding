"""Configurable model-checkpoint resolution with clear, actionable errors.

Model weights (DECA/FLAME, FLAIR food nets, GroundingDINO/SAM, the mouth model, ...) are
large and are NOT vendored in this repo. This helper resolves a checkpoint path --
honouring an optional environment-variable override -- and raises a clear
``CheckpointNotFoundError`` naming the file and how to obtain it, instead of a cryptic
deep-stack failure at load time. Keeps every weight path configurable per the deployment
brief.
"""

from __future__ import annotations

import os
from pathlib import Path


class CheckpointNotFoundError(FileNotFoundError):
    """A required model checkpoint / data file is missing."""


def resolve_checkpoint(
    default_path,
    *,
    env_var: str | None = None,
    description: str = "model checkpoint",
    fetch_hint: str | None = None,
) -> Path:
    """Resolve a checkpoint path, env override first, raising clearly if missing.

    Args:
        default_path: path used when ``env_var`` is unset/empty.
        env_var: optional env var that overrides ``default_path`` when set.
        description: human label for the file (used in the error message).
        fetch_hint: optional one-liner on how to obtain the file.

    Returns:
        The resolved, existing ``Path``.

    Raises:
        CheckpointNotFoundError: if the resolved path does not exist.
    """
    path = None
    if env_var:
        value = os.environ.get(env_var)
        if value:
            path = Path(value)
    if path is None:
        path = Path(default_path)

    if not path.exists():
        lines = [f"Missing {description}: {path}"]
        if env_var:
            lines.append(f"  Set {env_var} to its location, or place the file at the path above.")
        if fetch_hint:
            lines.append(f"  {fetch_hint}")
        raise CheckpointNotFoundError("\n".join(lines))
    return path
