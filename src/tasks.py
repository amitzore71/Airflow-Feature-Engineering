import os
import hashlib
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd

from src.backfill import BackfillRequest, enumerate_batch_hours, request_hash
from src.build import (
    build_features_from_events,
    find_latest_feature_file,
    load_features,
    persist_events,
    persist_features,
)
from src.config import (
    BACKFILL_ARTIFACT_DIR,
    BUILD_ARTIFACT_DIR,
    CONTRACT_PATH,
    DEFAULT_RANDOM_SEED,
    FEATURE_SET_NAME,
    FEATURE_SQL_PATH,
    FEATURE_VERSION,
    MONITORING_ARTIFACT_DIR,
    PUBLISH_ARTIFACT_DIR,
    TRIGGER_ARTIFACT_DIR,
    VALIDATION_ARTIFACT_DIR,
)
from src.contracts import load_contract
from src.drift import evaluate_feature_drift
from src.generator import SyntheticBatchConfig, generate_events
from src.monitor import evaluate_freshness_minutes
from src.parity import compute_parity
from src.publish import CanaryMetrics, PublishAction, RedisOnlineStore, decide_canary_action
from src.triggers import (
    RetrainPolicy,
    emit_mlflow_trigger,
    evaluate_retrain_gate,
    load_state,
    save_state,
)
from src.utils import ensure_dirs, latest_file, now_utc, read_json, timestamp_slug, write_json
from src.validation import run_contract_checks


def _ensure_runtime_dirs() -> None:
    ensure_dirs(
        [
            BUILD_ARTIFACT_DIR,
            VALIDATION_ARTIFACT_DIR,
            PUBLISH_ARTIFACT_DIR,
            MONITORING_ARTIFACT_DIR,
            TRIGGER_ARTIFACT_DIR,
            BACKFILL_ARTIFACT_DIR,
        ]
    )


def _to_utc(ts: datetime) -> datetime:
    if ts.tzinfo is None:
        return ts.replace(tzinfo=timezone.utc)
    return ts.astimezone(timezone.utc)


def _latest_or_raise(directory: Path, prefix: str) -> Path:
    path = latest_file(directory, suffix=".json", prefix=prefix)
    if path is None:
        raise RuntimeError(f"No artifacts found in {directory} with prefix {prefix}")
    return path


def _feature_columns_for_online(df: pd.DataFrame) -> List[str]:
    excluded = {"user_id", "item_id", "feature_event_ts", "feature_created_ts", "label_ts"}
    return [c for c in df.columns if c not in excluded]


def _sample_df_from_keys(df: pd.DataFrame, keys: List[str], namespace: str, key_columns: List[str]) -> pd.DataFrame:
    if df.empty or not keys:
        return pd.DataFrame(columns=df.columns)
    keyed = df.copy()
    keyed["_online_key"] = (
        namespace
        + ":"
        + keyed[key_columns[0]].astype(str)
        + ":"
        + keyed[key_columns[1]].astype(str)
    )
    sampled = keyed[keyed["_online_key"].isin(keys)].drop(columns=["_online_key"])
    return sampled


def build_feature_batch(
    execution_ts: datetime,
    seed: int = DEFAULT_RANDOM_SEED,
    drift_strength: float = 0.0,
    delayed_fraction: float = 0.0,
) -> Dict[str, object]:
    _ensure_runtime_dirs()
    execution_ts = _to_utc(execution_ts)
    slug = timestamp_slug(execution_ts)

    config = SyntheticBatchConfig(
        start_ts=execution_ts - timedelta(days=7),
        end_ts=execution_ts,
        rows=60000,
        n_users=2000,
        n_items=500,
        seed=int(seed + execution_ts.timestamp()) % 2_000_000_000,
        drift_strength=drift_strength,
        delayed_fraction=delayed_fraction,
    )
    events = generate_events(config)
    events_path = persist_events(events, execution_ts)

    features = build_features_from_events(events, execution_ts, FEATURE_VERSION)
    if features.empty:
        raise RuntimeError("Feature build produced zero rows")
    features_path = persist_features(features, execution_ts)

    manifest = {
        "execution_ts": execution_ts.isoformat(),
        "events_path": events_path.as_posix(),
        "feature_path": features_path.as_posix(),
        "event_rows": int(len(events)),
        "feature_rows": int(len(features)),
        "feature_version": FEATURE_VERSION,
        "lineage_sql_sha256": hashlib.sha256(FEATURE_SQL_PATH.read_bytes()).hexdigest(),
        "upstream_sources": ["synthetic_events"],
        "drift_strength": drift_strength,
        "delayed_fraction": delayed_fraction,
    }
    artifact = BUILD_ARTIFACT_DIR / f"build_{slug}.json"
    write_json(artifact, manifest)
    return manifest


def validate_latest_features() -> Dict[str, object]:
    _ensure_runtime_dirs()
    contract = load_contract(CONTRACT_PATH)
    latest_feature_path = find_latest_feature_file()
    if latest_feature_path is None:
        raise RuntimeError("No offline feature parquet found to validate")
    df = load_features(latest_feature_path)
    report = run_contract_checks(df, contract)

    payload = {
        "validated_at": now_utc().isoformat(),
        "feature_path": latest_feature_path.as_posix(),
        "feature_set": contract.feature_set_name,
        "feature_version": contract.version,
        "passed": report.passed,
        "violations": report.violations,
        "metrics": report.metrics,
    }
    artifact = VALIDATION_ARTIFACT_DIR / f"validation_{timestamp_slug(now_utc())}.json"
    write_json(artifact, payload)
    return payload


def require_validation_pass() -> Dict[str, object]:
    latest_validation = _latest_or_raise(VALIDATION_ARTIFACT_DIR, "validation_")
    payload = read_json(latest_validation)
    if not payload.get("passed", False):
        raise RuntimeError(f"Latest validation failed: {latest_validation.as_posix()}")

    latest_feature_path = find_latest_feature_file()
    if latest_feature_path is None:
        raise RuntimeError("No offline feature parquet found for validation gating")
    validated_feature_path = payload.get("feature_path")
    if validated_feature_path != latest_feature_path.as_posix():
        raise RuntimeError(
            "Latest validation artifact does not match latest feature batch; "
            f"validated={validated_feature_path}, latest={latest_feature_path.as_posix()}"
        )
    return payload


def publish_canary(validated_feature_path: Optional[str] = None) -> Dict[str, object]:
    _ensure_runtime_dirs()
    validation_payload = require_validation_pass()
    contract = load_contract(CONTRACT_PATH)
    selected_feature_path = validated_feature_path or validation_payload.get("feature_path")
    if not selected_feature_path:
        latest_feature_path = find_latest_feature_file()
        if latest_feature_path is None:
            raise RuntimeError("No offline feature parquet found for canary publish")
        selected_feature_path = latest_feature_path.as_posix()
    features_df = load_features(Path(selected_feature_path))
    key_columns = ["user_id", "item_id"]
    value_columns = _feature_columns_for_online(features_df)
    namespace = FEATURE_SET_NAME

    report = {
        "published_at": now_utc().isoformat(),
        "feature_path": selected_feature_path,
        "canary_percent": contract.publish_policy.canary_percent,
        "status": "pending",
    }
    try:
        store = RedisOnlineStore(namespace=namespace)
        publish_result = store.publish_rows(
            features_df,
            key_columns=key_columns,
            feature_columns=value_columns,
            sample_ratio=contract.publish_policy.canary_percent,
            random_seed=42,
        )
        keys = publish_result["keys"]
        online_df = store.fetch_rows(keys, key_columns=key_columns, feature_columns=value_columns)
        expected_canary_df = _sample_df_from_keys(features_df, keys, namespace, key_columns)

        parity = compute_parity(
            offline_df=expected_canary_df[key_columns + value_columns],
            online_df=online_df[key_columns + value_columns] if not online_df.empty else online_df,
            key_columns=key_columns,
            value_columns=value_columns,
        )
        key_availability = (len(online_df) / len(keys)) if keys else 0.0
        metrics = CanaryMetrics(
            sample_size=int(len(keys)),
            parity_ratio=parity.parity_ratio,
            key_availability=float(key_availability),
            p95_latency_ms=float(publish_result["p95_latency_ms"]),
        )
        decision = decide_canary_action(metrics, contract.publish_policy)

        report.update(
            {
                "status": "complete",
                "metrics": {
                    "sample_size": metrics.sample_size,
                    "parity_ratio": metrics.parity_ratio,
                    "key_availability": metrics.key_availability,
                    "p95_latency_ms": metrics.p95_latency_ms,
                },
                "parity_report": parity.to_dict(),
                "decision": decision,
            }
        )
    except Exception as exc:  # broad by design to avoid dropping run context
        report.update(
            {
                "status": "error",
                "decision": {"action": PublishAction.HOLD.value, "reasons": [f"publish error: {exc}"]},
            }
        )

    artifact = PUBLISH_ARTIFACT_DIR / f"canary_{timestamp_slug(now_utc())}.json"
    write_json(artifact, report)
    return report


def finalize_publish() -> Dict[str, object]:
    _ensure_runtime_dirs()
    latest_canary = _latest_or_raise(PUBLISH_ARTIFACT_DIR, "canary_")
    canary = read_json(latest_canary)
    action = canary.get("decision", {}).get("action", PublishAction.HOLD.value)
    canary_feature_path = canary.get("feature_path")
    if not canary_feature_path:
        latest_feature_path = find_latest_feature_file()
        if latest_feature_path is None:
            raise RuntimeError("No features found for publish finalization")
        canary_feature_path = latest_feature_path.as_posix()

    final_report: Dict[str, object] = {
        "finalized_at": now_utc().isoformat(),
        "canary_report": latest_canary.as_posix(),
        "requested_action": action,
        "feature_path": canary_feature_path,
    }

    if action != PublishAction.PROMOTE.value:
        final_report["status"] = "not_promoted"
        final_report["effective_action"] = PublishAction.ROLLBACK.value if action == PublishAction.ROLLBACK.value else PublishAction.HOLD.value
        final_artifact = PUBLISH_ARTIFACT_DIR / f"publish_{timestamp_slug(now_utc())}.json"
        write_json(final_artifact, final_report)
        return final_report

    features_df = load_features(Path(canary_feature_path))
    key_columns = ["user_id", "item_id"]
    value_columns = _feature_columns_for_online(features_df)
    namespace = FEATURE_SET_NAME
    try:
        store = RedisOnlineStore(namespace=namespace)
        publish_result = store.publish_rows(
            features_df,
            key_columns=key_columns,
            feature_columns=value_columns,
            sample_ratio=1.0,
            random_seed=42,
        )
        final_report["status"] = "promoted"
        final_report["effective_action"] = PublishAction.PROMOTE.value
        final_report["written_keys"] = int(publish_result["written"])
        final_report["p95_latency_ms"] = float(publish_result["p95_latency_ms"])
    except Exception as exc:  # broad by design for operational resilience
        final_report["status"] = "error"
        final_report["effective_action"] = PublishAction.ROLLBACK.value
        final_report["error"] = str(exc)

    final_artifact = PUBLISH_ARTIFACT_DIR / f"publish_{timestamp_slug(now_utc())}.json"
    write_json(final_artifact, final_report)
    return final_report


def _baseline_file_path() -> Path:
    return MONITORING_ARTIFACT_DIR / "baseline_values.json"


def _numeric_feature_columns(df: pd.DataFrame) -> List[str]:
    skip = {"user_id", "item_id", "feature_event_ts", "feature_created_ts", "label_ts"}
    out: List[str] = []
    for col in df.columns:
        if col in skip:
            continue
        if pd.api.types.is_numeric_dtype(df[col]):
            out.append(col)
    return out


def monitor_latest_features() -> Dict[str, object]:
    _ensure_runtime_dirs()
    contract = load_contract(CONTRACT_PATH)
    latest_feature_path = find_latest_feature_file()
    if latest_feature_path is None:
        raise RuntimeError("No features found for monitoring")
    df = load_features(latest_feature_path)

    numeric_columns = _numeric_feature_columns(df)
    baseline_path = _baseline_file_path()
    now = now_utc()

    if "feature_event_ts" not in df.columns:
        raise RuntimeError("feature_event_ts missing from features; freshness cannot be computed")
    latest_event_ts = pd.to_datetime(df["feature_event_ts"], utc=True, errors="coerce").max().to_pydatetime()
    freshness = evaluate_freshness_minutes(
        latest_feature_ts=latest_event_ts,
        now_ts=now,
        sla_minutes=contract.freshness_sla_minutes,
    )

    drift_by_feature: Dict[str, Dict[str, float]] = {}
    overall_drift_status = "cold_start"
    if baseline_path.exists():
        baseline = read_json(baseline_path)
        for col in numeric_columns:
            baseline_values = baseline.get(col, [])
            current_values = pd.to_numeric(df[col], errors="coerce").dropna().tolist()
            if not baseline_values or not current_values:
                continue
            result = evaluate_feature_drift(
                expected_values=baseline_values,
                actual_values=current_values,
                thresholds=contract.drift_thresholds,
            )
            drift_by_feature[col] = result

        if drift_by_feature:
            statuses = {payload["status"] for payload in drift_by_feature.values()}
            if "critical" in statuses:
                overall_drift_status = "critical"
            elif "warn" in statuses:
                overall_drift_status = "warn"
            else:
                overall_drift_status = "ok"
    else:
        baseline_payload = {}
        for col in numeric_columns:
            baseline_payload[col] = pd.to_numeric(df[col], errors="coerce").dropna().head(5000).tolist()
        write_json(baseline_path, baseline_payload)

    report = {
        "monitored_at": now.isoformat(),
        "feature_path": latest_feature_path.as_posix(),
        "feature_set": contract.feature_set_name,
        "feature_version": contract.version,
        "freshness": freshness,
        "drift_by_feature": drift_by_feature,
        "overall_drift_status": overall_drift_status,
    }
    artifact = MONITORING_ARTIFACT_DIR / f"monitor_{timestamp_slug(now)}.json"
    write_json(artifact, report)
    return report


def evaluate_and_emit_retrain_trigger() -> Dict[str, object]:
    _ensure_runtime_dirs()
    latest_monitor_path = _latest_or_raise(MONITORING_ARTIFACT_DIR, "monitor_")
    monitor_payload = read_json(latest_monitor_path)

    drift_breach = monitor_payload.get("overall_drift_status") == "critical"
    freshness_breach = monitor_payload.get("freshness", {}).get("status") == "breach"
    breach_detected = bool(drift_breach or freshness_breach)
    reason = "freshness_breach" if freshness_breach else ("critical_drift" if drift_breach else "healthy")

    state_path = TRIGGER_ARTIFACT_DIR / "state.json"
    state = load_state(state_path)
    policy = RetrainPolicy(cooldown_minutes=120, consecutive_breach_windows=2)
    triggered, next_state = evaluate_retrain_gate(
        state=state,
        breach_detected=breach_detected,
        policy=policy,
        now_ts=now_utc(),
    )
    save_state(state_path, next_state)

    trigger_payload: Dict[str, object] = {
        "evaluated_at": now_utc().isoformat(),
        "monitor_report": latest_monitor_path.as_posix(),
        "breach_detected": breach_detected,
        "reason": reason,
        "triggered": triggered,
    }

    if triggered:
        mlflow_uri = os.getenv("MLFLOW_TRACKING_URI", "http://localhost:5000")
        fallback = TRIGGER_ARTIFACT_DIR / f"mlflow_trigger_{timestamp_slug(now_utc())}.json"
        mlflow_result = emit_mlflow_trigger(
            tracking_uri=mlflow_uri,
            feature_set=FEATURE_SET_NAME,
            feature_version=FEATURE_VERSION,
            trigger_reason=reason,
            output_fallback_path=fallback,
        )
        trigger_payload["mlflow"] = mlflow_result

    artifact = TRIGGER_ARTIFACT_DIR / f"trigger_{timestamp_slug(now_utc())}.json"
    write_json(artifact, trigger_payload)
    return trigger_payload


def run_backfill(
    start_ts: datetime,
    end_ts: datetime,
    seed: int = DEFAULT_RANDOM_SEED,
) -> Dict[str, object]:
    _ensure_runtime_dirs()
    start_ts = _to_utc(start_ts)
    end_ts = _to_utc(end_ts)
    request = BackfillRequest(
        start_ts=start_ts,
        end_ts=end_ts,
        seed=seed,
        feature_version=FEATURE_VERSION,
    )
    batches = enumerate_batch_hours(start_ts, end_ts, step_hours=1)
    request_id = request_hash(request)

    manifests = []
    for batch_ts in batches:
        manifests.append(
            build_feature_batch(
                execution_ts=batch_ts,
                seed=seed,
                drift_strength=0.0,
                delayed_fraction=0.0,
            )
        )

    payload = {
        "request_id": request_id,
        "start_ts": start_ts.isoformat(),
        "end_ts": end_ts.isoformat(),
        "seed": seed,
        "batch_count": len(batches),
        "first_batch_ts": batches[0].isoformat() if batches else None,
        "last_batch_ts": batches[-1].isoformat() if batches else None,
        "sample_manifest": manifests[0] if manifests else None,
    }
    artifact = BACKFILL_ARTIFACT_DIR / f"backfill_{timestamp_slug(now_utc())}.json"
    write_json(artifact, payload)
    return payload


def airflow_task_build_features(**context):
    logical_date = context.get("logical_date") or now_utc()
    return build_feature_batch(execution_ts=logical_date)


def airflow_task_validate_features(**context):
    _ = context
    return validate_latest_features()


def airflow_task_require_validation(**context):
    _ = context
    return require_validation_pass()


def airflow_task_publish_canary(**context):
    ti = context.get("ti")
    validated_feature_path = None
    if ti:
        validation_payload = ti.xcom_pull(task_ids="require_validation_pass")
        if isinstance(validation_payload, dict):
            validated_feature_path = validation_payload.get("feature_path")
    return publish_canary(validated_feature_path=validated_feature_path)


def airflow_task_finalize_publish(**context):
    _ = context
    return finalize_publish()


def airflow_task_monitor_features(**context):
    _ = context
    return monitor_latest_features()


def airflow_task_retrain_trigger(**context):
    _ = context
    return evaluate_and_emit_retrain_trigger()


def airflow_task_backfill(**context):
    params = context.get("params", {}) if context else {}
    start_date_str = params.get("start_date")
    end_date_str = params.get("end_date")
    if not start_date_str or not end_date_str:
        raise RuntimeError("Backfill params must include start_date and end_date in YYYY-MM-DD format")
    start_ts = datetime.fromisoformat(f"{start_date_str}T00:00:00+00:00")
    end_ts = datetime.fromisoformat(f"{end_date_str}T23:00:00+00:00")
    seed = int(params.get("seed", DEFAULT_RANDOM_SEED))
    return run_backfill(start_ts=start_ts, end_ts=end_ts, seed=seed)
