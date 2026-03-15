import math
from typing import Dict, Iterable, Tuple

import numpy as np

from src.contracts.models import DriftThresholds


def _to_clean_array(values: Iterable[float]) -> np.ndarray:
    arr = np.asarray(list(values), dtype=float)
    if arr.size == 0:
        return arr
    return arr[np.isfinite(arr)]


def _bin_edges(expected: np.ndarray, bins: int) -> np.ndarray:
    q = np.linspace(0, 1, bins + 1)
    edges = np.quantile(expected, q)
    edges = np.unique(edges)
    if edges.size < 2:
        point = float(expected.mean()) if expected.size else 0.0
        edges = np.array([point - 0.5, point + 0.5], dtype=float)
    return edges


def calculate_psi(expected_values: Iterable[float], actual_values: Iterable[float], bins: int = 10) -> float:
    expected = _to_clean_array(expected_values)
    actual = _to_clean_array(actual_values)
    if expected.size == 0 or actual.size == 0:
        return 0.0

    edges = _bin_edges(expected, bins=bins)
    expected_counts, _ = np.histogram(expected, bins=edges)
    actual_counts, _ = np.histogram(actual, bins=edges)

    eps = 1e-8
    expected_pct = expected_counts / max(expected_counts.sum(), 1) + eps
    actual_pct = actual_counts / max(actual_counts.sum(), 1) + eps

    psi = np.sum((actual_pct - expected_pct) * np.log(actual_pct / expected_pct))
    return float(psi)


def calculate_ks_statistic(expected_values: Iterable[float], actual_values: Iterable[float]) -> Tuple[float, float]:
    expected = np.sort(_to_clean_array(expected_values))
    actual = np.sort(_to_clean_array(actual_values))
    n1, n2 = expected.size, actual.size
    if n1 == 0 or n2 == 0:
        return 0.0, 1.0

    combined = np.sort(np.concatenate([expected, actual]))
    cdf_expected = np.searchsorted(expected, combined, side="right") / n1
    cdf_actual = np.searchsorted(actual, combined, side="right") / n2
    d_stat = float(np.max(np.abs(cdf_expected - cdf_actual)))

    # Asymptotic p-value approximation for two-sample KS.
    en = math.sqrt((n1 * n2) / (n1 + n2))
    lam = (en + 0.12 + 0.11 / max(en, 1e-9)) * d_stat
    series_sum = 0.0
    for j in range(1, 101):
        series_sum += ((-1) ** (j - 1)) * math.exp(-2 * (j**2) * (lam**2))
    p_value = max(0.0, min(1.0, 2 * series_sum))
    return d_stat, p_value


def evaluate_feature_drift(
    expected_values: Iterable[float],
    actual_values: Iterable[float],
    thresholds: DriftThresholds,
) -> Dict[str, float]:
    psi = calculate_psi(expected_values, actual_values)
    ks_stat, ks_pvalue = calculate_ks_statistic(expected_values, actual_values)

    status = "ok"
    if psi >= thresholds.psi_crit or ks_pvalue < thresholds.ks_pvalue_min:
        status = "critical"
    elif psi >= thresholds.psi_warn:
        status = "warn"

    return {
        "psi": float(psi),
        "ks_stat": float(ks_stat),
        "ks_pvalue": float(ks_pvalue),
        "status": status,
    }

