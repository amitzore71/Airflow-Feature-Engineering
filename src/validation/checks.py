from dataclasses import asdict, dataclass, field
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from src.contracts.models import FeatureContract


@dataclass
class ValidationReport:
    passed: bool
    violations: List[str] = field(default_factory=list)
    metrics: Dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, object]:
        return asdict(self)


def _null_rate(series: pd.Series) -> float:
    if len(series) == 0:
        return 0.0
    return float(series.isna().mean())


def _safe_numeric(series: pd.Series) -> np.ndarray:
    return pd.to_numeric(series, errors="coerce").dropna().to_numpy(dtype=float)


def _validate_required_columns(
    df: pd.DataFrame,
    contract: FeatureContract,
    violations: List[str],
    metrics: Dict[str, float],
) -> None:
    missing = [column for column in contract.columns.keys() if column not in df.columns]
    metrics["missing_columns_count"] = int(len(missing))
    for column in missing:
        violations.append(f"Missing required contract column '{column}'")


def _validate_nulls(df: pd.DataFrame, contract: FeatureContract, violations: List[str], metrics: Dict[str, float]) -> None:
    for column, policy in contract.columns.items():
        if policy.null_max_rate is None or column not in df.columns:
            continue
        rate = _null_rate(df[column])
        metrics[f"null_rate::{column}"] = rate
        if rate > policy.null_max_rate:
            violations.append(
                f"Column '{column}' null rate {rate:.4f} exceeded contract max {policy.null_max_rate:.4f}"
            )


def _validate_ranges(df: pd.DataFrame, contract: FeatureContract, violations: List[str], metrics: Dict[str, float]) -> None:
    for column, policy in contract.columns.items():
        if column not in df.columns:
            continue
        values = _safe_numeric(df[column])
        if values.size == 0:
            continue
        col_min = float(values.min())
        col_max = float(values.max())
        metrics[f"min::{column}"] = col_min
        metrics[f"max::{column}"] = col_max
        if policy.min_value is not None and col_min < policy.min_value:
            violations.append(
                f"Column '{column}' min value {col_min:.6f} is below contract min {policy.min_value:.6f}"
            )
        if policy.max_value is not None and col_max > policy.max_value:
            violations.append(
                f"Column '{column}' max value {col_max:.6f} exceeded contract max {policy.max_value:.6f}"
            )


def _validate_cardinality(
    df: pd.DataFrame, contract: FeatureContract, violations: List[str], metrics: Dict[str, float]
) -> None:
    for column, policy in contract.columns.items():
        if policy.max_cardinality is None or column not in df.columns:
            continue
        cardinality = int(df[column].nunique(dropna=True))
        metrics[f"cardinality::{column}"] = cardinality
        if cardinality > policy.max_cardinality:
            violations.append(
                f"Column '{column}' cardinality {cardinality} exceeded max {policy.max_cardinality}"
            )


def _validate_leakage(df: pd.DataFrame, contract: FeatureContract, violations: List[str], metrics: Dict[str, float]) -> None:
    rules = contract.leakage_rules
    if not rules:
        return

    feature_col = rules.feature_timestamp_column
    label_col = rules.label_timestamp_column
    missing = [col for col in [feature_col, label_col] if col not in df.columns]
    if missing:
        violations.append(
            "Leakage rule columns missing: " + ", ".join(missing)
        )
        metrics["leakage_row_count"] = -1
        return

    feature_ts = pd.to_datetime(df[feature_col], utc=True, errors="coerce")
    label_ts = pd.to_datetime(df[label_col], utc=True, errors="coerce")
    future_seconds = (feature_ts - label_ts).dt.total_seconds()
    leakage_count = int((future_seconds > rules.max_allowed_future_seconds).sum())
    metrics["leakage_row_count"] = leakage_count
    if leakage_count > 0:
        violations.append(
            f"Detected {leakage_count} rows with feature timestamp beyond label timestamp allowance"
        )


def run_contract_checks(df: pd.DataFrame, contract: FeatureContract) -> ValidationReport:
    violations: List[str] = []
    metrics: Dict[str, float] = {"row_count": int(len(df))}

    _validate_required_columns(df, contract, violations, metrics)
    _validate_nulls(df, contract, violations, metrics)
    _validate_ranges(df, contract, violations, metrics)
    _validate_cardinality(df, contract, violations, metrics)
    _validate_leakage(df, contract, violations, metrics)

    return ValidationReport(passed=(len(violations) == 0), violations=violations, metrics=metrics)
