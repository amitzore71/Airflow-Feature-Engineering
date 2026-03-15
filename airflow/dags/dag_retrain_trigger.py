from datetime import datetime, timedelta
from pathlib import Path
import sys

from airflow import DAG
from airflow.operators.python import PythonOperator

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.append(str(REPO_ROOT))

from src.tasks import airflow_task_retrain_trigger


default_args = {
    "owner": "ml-platform",
    "depends_on_past": False,
    "retries": 1,
    "retry_delay": timedelta(minutes=2),
}

with DAG(
    dag_id="dag_retrain_trigger",
    description="Emit retraining trigger when drift/freshness breach persists",
    schedule="*/15 * * * *",
    start_date=datetime(2026, 1, 1),
    catchup=False,
    default_args=default_args,
    tags=["features", "retraining", "mlflow"],
) as dag:
    PythonOperator(
        task_id="evaluate_and_emit_trigger",
        python_callable=airflow_task_retrain_trigger,
    )
