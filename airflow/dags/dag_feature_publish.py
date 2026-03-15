from datetime import datetime, timedelta
from pathlib import Path
import sys

from airflow import DAG
from airflow.operators.python import PythonOperator

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.append(str(REPO_ROOT))

from src.tasks import (
    airflow_task_finalize_publish,
    airflow_task_publish_canary,
    airflow_task_require_validation,
)


default_args = {
    "owner": "ml-platform",
    "depends_on_past": False,
    "retries": 1,
    "retry_delay": timedelta(minutes=2),
}

with DAG(
    dag_id="dag_feature_publish",
    description="Canary + promotion workflow for online feature publishing",
    schedule="*/15 * * * *",
    start_date=datetime(2026, 1, 1),
    catchup=False,
    default_args=default_args,
    tags=["features", "publish", "online"],
) as dag:
    gate = PythonOperator(
        task_id="require_validation_pass",
        python_callable=airflow_task_require_validation,
    )
    canary = PythonOperator(
        task_id="publish_canary",
        python_callable=airflow_task_publish_canary,
    )
    finalize = PythonOperator(
        task_id="finalize_publish",
        python_callable=airflow_task_finalize_publish,
    )

    gate >> canary >> finalize
