from datetime import datetime, timedelta
from pathlib import Path
import sys

from airflow import DAG
from airflow.models.param import Param
from airflow.operators.python import PythonOperator

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.append(str(REPO_ROOT))

from src.tasks import airflow_task_backfill


default_args = {
    "owner": "ml-platform",
    "depends_on_past": False,
    "retries": 0,
    "retry_delay": timedelta(minutes=1),
}

with DAG(
    dag_id="dag_backfill_features",
    description="Deterministic historical backfill for training windows",
    schedule=None,
    start_date=datetime(2026, 1, 1),
    catchup=False,
    default_args=default_args,
    params={
        "start_date": Param("2026-01-01", type="string"),
        "end_date": Param("2026-01-02", type="string"),
        "seed": Param(4242, type="integer"),
    },
    tags=["features", "backfill", "training"],
) as dag:
    PythonOperator(
        task_id="run_deterministic_backfill",
        python_callable=airflow_task_backfill,
    )
