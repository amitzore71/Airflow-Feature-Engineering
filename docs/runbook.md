# Runbook

## Start services
```bash
docker compose build
docker compose up airflow-init
docker compose up -d airflow-scheduler airflow-webserver redis mlflow
```

## DAG run order for demo
1. Trigger `dag_feature_build`
2. Trigger `dag_feature_validate`
3. Trigger `dag_feature_publish`
4. Trigger `dag_feature_monitor`
5. Trigger `dag_retrain_trigger`

## Backfill demo
- Trigger `dag_backfill_features` with params:
  - `start_date=2026-01-01`
  - `end_date=2026-01-02`
  - `seed=4242`

## Failure demo script
1. Manually edit latest feature parquet to violate a contract bound.
2. Run `dag_feature_validate` and verify `passed=false`.
3. Run `dag_feature_publish` and confirm gate task blocks promotion.
4. Restore corrected data and rerun to show successful promotion.
