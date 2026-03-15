from pathlib import Path

import pytest

import src.tasks as tasks


def test_require_validation_pass_accepts_matching_feature_path(monkeypatch):
    monkeypatch.setattr(tasks, "_latest_or_raise", lambda *_: Path("/tmp/validation.json"))
    monkeypatch.setattr(
        tasks,
        "read_json",
        lambda *_: {"passed": True, "feature_path": "/tmp/features_latest.parquet"},
    )
    monkeypatch.setattr(tasks, "find_latest_feature_file", lambda: Path("/tmp/features_latest.parquet"))

    payload = tasks.require_validation_pass()
    assert payload["passed"] is True


def test_require_validation_pass_rejects_stale_validation(monkeypatch):
    monkeypatch.setattr(tasks, "_latest_or_raise", lambda *_: Path("/tmp/validation.json"))
    monkeypatch.setattr(
        tasks,
        "read_json",
        lambda *_: {"passed": True, "feature_path": "/tmp/features_old.parquet"},
    )
    monkeypatch.setattr(tasks, "find_latest_feature_file", lambda: Path("/tmp/features_new.parquet"))

    with pytest.raises(RuntimeError, match="does not match latest feature batch"):
        tasks.require_validation_pass()


def test_airflow_task_publish_canary_uses_validation_xcom_path(monkeypatch):
    captured = {}

    def fake_publish_canary(validated_feature_path=None):
        captured["path"] = validated_feature_path
        return {"ok": True, "feature_path": validated_feature_path}

    monkeypatch.setattr(tasks, "publish_canary", fake_publish_canary)

    class DummyTi:
        def xcom_pull(self, task_ids):
            assert task_ids == "require_validation_pass"
            return {"feature_path": "/tmp/features_xcom.parquet"}

    result = tasks.airflow_task_publish_canary(ti=DummyTi())
    assert result["ok"] is True
    assert captured["path"] == "/tmp/features_xcom.parquet"

