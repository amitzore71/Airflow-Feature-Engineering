# Architecture

## End-to-end flow
1. Synthetic recommendation events are generated for the latest 7-day window.
2. Airflow `dag_feature_build` computes feature tables via SQL over DuckDB.
3. `dag_feature_validate` applies contract checks (null/range/cardinality/leakage).
4. `dag_feature_publish` performs canary publish to Redis, then promote/rollback decision.
5. `dag_feature_monitor` evaluates freshness SLA and drift against baseline.
6. `dag_retrain_trigger` emits MLflow trigger events after sustained breaches.
7. `dag_backfill_features` rebuilds historical windows deterministically.

## Storage
- Offline features: `data/offline/features/event_date=YYYY-MM-DD/event_hour=HH/*.parquet`
- Online features: Redis hash keys under `recommendation_features:<user_id>:<item_id>`
- Metadata/artifacts: `artifacts/*`

## Consistency controls
- Shared SQL transformation logic in `sql/feature_build.sql`.
- Contract-based schema and quality bounds in `contracts/recommendation_features.yaml`.
- Round-trip parity check during canary publish.
- Version metadata attached to each feature row (`feature_version`).
