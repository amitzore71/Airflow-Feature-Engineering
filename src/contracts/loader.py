from pathlib import Path
from typing import Any, Dict

import yaml

from src.contracts.models import (
    ColumnPolicy,
    DriftThresholds,
    FeatureContract,
    LeakageRules,
    PublishPolicy,
)


def _to_float_or_none(value: Any):
    if value is None:
        return None
    return float(value)


def _to_int_or_none(value: Any):
    if value is None:
        return None
    return int(value)


def _load_column_policies(raw_columns: Dict[str, Dict[str, Any]]) -> Dict[str, ColumnPolicy]:
    policies = {}
    for column_name, raw_policy in raw_columns.items():
        raw_policy = raw_policy or {}
        policies[column_name] = ColumnPolicy(
            null_max_rate=_to_float_or_none(raw_policy.get("null_max_rate")),
            min_value=_to_float_or_none(raw_policy.get("min")),
            max_value=_to_float_or_none(raw_policy.get("max")),
            max_cardinality=_to_int_or_none(raw_policy.get("max_cardinality")),
        )
    return policies


def load_contract(path: Path) -> FeatureContract:
    with path.open("r", encoding="utf-8") as handle:
        raw = yaml.safe_load(handle)

    if not raw:
        raise ValueError(f"Contract file is empty: {path}")

    columns = _load_column_policies(raw.get("columns", {}))
    raw_leakage = raw.get("leakage_rules")
    leakage_rules = None
    if raw_leakage:
        leakage_rules = LeakageRules(
            feature_timestamp_column=raw_leakage["feature_timestamp_column"],
            label_timestamp_column=raw_leakage["label_timestamp_column"],
            max_allowed_future_seconds=int(raw_leakage.get("max_allowed_future_seconds", 0)),
        )

    raw_drift = raw.get("drift_thresholds", {})
    drift_thresholds = DriftThresholds(
        psi_warn=float(raw_drift.get("psi_warn", 0.1)),
        psi_crit=float(raw_drift.get("psi_crit", 0.2)),
        ks_pvalue_min=float(raw_drift.get("ks_pvalue_min", 0.05)),
    )

    raw_publish = raw.get("publish_policy", {})
    publish_policy = PublishPolicy(
        canary_percent=float(raw_publish.get("canary_percent", 0.1)),
        min_canary_sample_size=int(raw_publish.get("min_canary_sample_size", 200)),
        min_canary_parity=float(raw_publish.get("min_canary_parity", 0.99)),
        min_canary_key_availability=float(raw_publish.get("min_canary_key_availability", 0.98)),
        max_canary_p95_latency_ms=float(raw_publish.get("max_canary_p95_latency_ms", 50.0)),
        rollback_on_parity_drop_below=float(raw_publish.get("rollback_on_parity_drop_below", 0.98)),
    )

    raw_versioning = raw.get("versioning", {})
    version = raw_versioning.get("feature_version", "v1")

    return FeatureContract(
        feature_set_name=raw["feature_set_name"],
        owner=raw["owner"],
        entities=list(raw.get("entities", [])),
        schedule=raw["schedule"],
        freshness_sla_minutes=int(raw["freshness_sla_minutes"]),
        version=version,
        columns=columns,
        leakage_rules=leakage_rules,
        drift_thresholds=drift_thresholds,
        publish_policy=publish_policy,
    )

