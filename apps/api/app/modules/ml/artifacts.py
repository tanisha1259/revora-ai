"""Shared infrastructure for persisted model artifacts and run lifecycle."""

from __future__ import annotations

from pathlib import Path

from app.core.config import get_settings


def artifact_root(root: str | Path | None = None) -> Path:
    """Resolve the configured artifact directory without creating it."""

    configured = root if root is not None else get_settings().model_artifact_dir
    return Path(configured).expanduser().resolve()


def save_artifact(
    kind: str,
    model_id: str,
    payload: dict[str, object],
    *,
    root: str | Path | None = None,
) -> str:
    """Persist an app-created model artifact and return its relative path."""

    import joblib

    base = artifact_root(root)
    directory = base / kind
    directory.mkdir(parents=True, exist_ok=True)
    path = (directory / f"{model_id}.joblib").resolve()
    if base not in path.parents:
        raise ValueError("Artifact path escapes the configured directory.")
    temporary = path.with_suffix(".joblib.tmp")
    joblib.dump(payload, temporary)
    temporary.replace(path)
    return path.relative_to(base).as_posix()


def load_artifact(relative_path: str, *, root: str | Path | None = None) -> dict[str, object]:
    """Load only an artifact stored under the configured directory.

    Artifacts are created by this application during training. No value from a
    request is ever deserialized.
    """

    import joblib

    base = artifact_root(root)
    candidate = (base / relative_path).resolve()
    if base not in candidate.parents or not candidate.is_file():
        raise ValueError("Unknown model artifact.")
    payload = joblib.load(candidate)
    if not isinstance(payload, dict):
        raise ValueError("Invalid model artifact.")
    return payload
