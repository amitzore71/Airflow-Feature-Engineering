# Airflow Feature Engineering

This platform manages feature engineering for recommendation systems. It handles everything from raw events to online serving. It keeps training data and serving data identical. We use DuckDB for offline processing and Redis for retrieval. The system handles high throughput with ease.

## How it works

The system uses Airflow DAGs to move data. Contracts define the data specs. Metadata checkpoints and data contracts decouple each stage.

```mermaid
graph TD
    A[Synthetic Event Source] -->|Parquet| B(DAG: feature_build)
    B -->|DuckDB SQL| C[(Offline Store: DuckDB)]
    C --> D(DAG: feature_validate)
    D -->|Quality Gates| E{Contract Passed?}
    E -->|No| F[Alert & Halt]
    E -->|Yes| G(DAG: feature_publish)
    G -->|Canary Publish| H[(Online Store: Redis)]
    H --> I[Recommendation Service]
    I --> J(DAG: feature_monitor)
    J -->|Drift/Freshness| K{Threshold Breached?}
    K -->|Yes| L(DAG: retrain_trigger)
    L -->|Trigger| M[MLflow Retraining]
```

## What it does

- **Contract-Driven Engineering**: Human-readable YAML contracts govern all features. They define types, ranges, nullability, and freshness SLAs.
- **Hybrid Storage Parity**: Shared SQL logic ensures training data matches serving features exactly.
- **Quality-Gated Promotion**: Features only reach production if they pass validation. We check null rates, range bounds, and leakage.
- **Canary Release Strategy**: The system supports fractional rollouts to Redis. Automated parity checks and rollback triggers keep it safe.
- **Closed-Loop Monitoring**: Built-in tools watch for drift (PSI/KS) and freshness. They signal MLflow to retrain when needed.

## Project Structure

```text
├── airflow/
│   └── dags/           # Core DAG definitions (build, validate, publish, etc.)
├── artifacts/          # Metadata from validation and monitoring runs
├── contracts/          # YAML definitions for schemas and quality bounds
├── data/
│   ├── offline/        # Partitioned Parquet files
│   ├── online/         # Local Redis simulation state
│   └── raw/            # Raw synthetic event data
├── docs/               # Technical deep-dives and runbooks
├── sql/                # SQL transformation logic
├── src/                # Shared Python modules
├── tests/              # Unit tests and DAG validation
├── docker-compose.yml  # Full stack (Airflow, Redis, MLflow)
└── requirements.txt    # Python dependencies
```

## The DAGs

| DAG                     | Purpose           | Key Operations                                                |
| :---------------------- | :---------------- | :------------------------------------------------------------ |
| `dag_feature_build`     | Generation        | Aggregates raw events into feature sets using DuckDB SQL.     |
| `dag_feature_validate`  | Quality Assurance | Enforces property-based testing against the Feature Contract. |
| `dag_feature_publish`   | Delivery          | Synchronizes offline features to Redis via a Canary strategy. |
| `dag_feature_monitor`   | Observability     | Monitors PSI (Population Stability Index) and Freshness SLAs. |
| `dag_retrain_trigger`   | Intelligence      | Detects sustained drift and emits MLflow retraining signals.  |
| `dag_backfill_features` | Maintenance       | Rebuilds historical snapshots for model training windows.     |

## Contracts

Contracts live in `contracts/recommendation_features.yaml`. They define schemas, quality bounds, and leakage rules. They ensure you don't compute features using "future" data. The publish policy controls canary rollouts with 10% samples and latency thresholds.

## Start here

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Launch the stack

We provide a Docker environment for Airflow, Redis, and MLflow.

```bash
docker compose up airflow-init
docker compose up -d
```

### 3. Run the pipeline

1. Open `http://localhost:8080`. Use `admin` / `admin`.
2. Trigger `dag_feature_build` to start.
3. Watch the downstream DAGs validate, publish, and monitor the features.

## Stack

- Airflow
- DuckDB
- Redis
- Parquet
- MLflow
- Docker
