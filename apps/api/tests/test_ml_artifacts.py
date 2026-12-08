from __future__ import annotations

import uuid

import pytest

from app.modules.ml.artifacts import load_artifact, save_artifact


def test_artifact_round_trip_stays_under_root(tmp_path):
    payload = {"model": "lightgbm", "metrics": {"mae": 1.2}}
    relative = save_artifact("demand", str(uuid.uuid4()), payload, root=tmp_path)

    assert relative.startswith("demand/")
    assert load_artifact(relative, root=tmp_path) == payload


def test_artifact_loader_rejects_paths_outside_root(tmp_path):
    with pytest.raises(ValueError):
        load_artifact("../secrets.joblib", root=tmp_path)
