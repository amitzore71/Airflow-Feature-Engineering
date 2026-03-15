from pathlib import Path

import pytest

try:
    from airflow.models import DagBag
except Exception:  # pragma: no cover - environment-dependent dependency
    pytest.skip("apache-airflow not installed", allow_module_level=True)


def test_dagbag_imports_cleanly():
    dags_path = Path(__file__).resolve().parents[1] / "airflow" / "dags"
    dagbag = DagBag(dag_folder=str(dags_path), include_examples=False)
    assert dagbag.import_errors == {}
    expected = {
        "dag_feature_build",
        "dag_feature_validate",
        "dag_feature_publish",
        "dag_feature_monitor",
        "dag_retrain_trigger",
        "dag_backfill_features",
    }
    assert expected.issubset(set(dagbag.dags.keys()))
