import numpy as np

from src.contracts.models import DriftThresholds
from src.drift import calculate_ks_statistic, calculate_psi, evaluate_feature_drift


def test_psi_zeroish_for_same_distribution():
    rng = np.random.default_rng(1)
    expected = rng.normal(0, 1, 5000)
    actual = expected.copy()
    psi = calculate_psi(expected, actual, bins=10)
    assert psi < 0.02


def test_ks_detects_shift():
    rng = np.random.default_rng(1)
    expected = rng.normal(0, 1, 3000)
    actual = rng.normal(2, 1, 3000)
    ks_stat, ks_pvalue = calculate_ks_statistic(expected, actual)
    assert ks_stat > 0.3
    assert ks_pvalue < 0.05


def test_evaluate_feature_drift_status():
    rng = np.random.default_rng(2)
    expected = rng.normal(0, 1, 3000)
    actual = rng.normal(1.5, 1, 3000)
    result = evaluate_feature_drift(expected, actual, DriftThresholds(psi_warn=0.1, psi_crit=0.2, ks_pvalue_min=0.05))
    assert result["status"] in {"warn", "critical"}
