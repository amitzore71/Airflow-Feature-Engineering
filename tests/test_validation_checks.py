import pandas as pd

from src.config import CONTRACT_PATH
from src.contracts import load_contract
from src.validation import run_contract_checks


def test_leakage_check_passes_when_feature_not_in_future_of_label():
    contract = load_contract(CONTRACT_PATH)
    df = pd.DataFrame(
        {
            "user_id": [1],
            "item_id": [10],
            "user_click_rate_1h": [0.5],
            "user_click_rate_24h": [0.5],
            "user_purchase_rate_7d": [0.1],
            "item_ctr_1h": [0.2],
            "item_ctr_24h": [0.3],
            "item_conversion_7d": [0.1],
            "user_item_affinity_7d": [4.0],
            "user_category_affinity_7d": [6.0],
            "feature_version": ["v1"],
            "feature_event_ts": [pd.Timestamp("2026-02-17T10:00:00Z")],
            "label_ts": [pd.Timestamp("2026-02-17T10:30:00Z")],
        }
    )
    report = run_contract_checks(df, contract)
    assert report.passed is True
    assert report.metrics["leakage_row_count"] == 0


def test_leakage_check_fails_when_feature_timestamp_is_after_label():
    contract = load_contract(CONTRACT_PATH)
    df = pd.DataFrame(
        {
            "user_id": [1],
            "item_id": [10],
            "user_click_rate_1h": [0.5],
            "user_click_rate_24h": [0.5],
            "user_purchase_rate_7d": [0.1],
            "item_ctr_1h": [0.2],
            "item_ctr_24h": [0.3],
            "item_conversion_7d": [0.1],
            "user_item_affinity_7d": [4.0],
            "user_category_affinity_7d": [6.0],
            "feature_version": ["v1"],
            "feature_event_ts": [pd.Timestamp("2026-02-17T11:00:00Z")],
            "label_ts": [pd.Timestamp("2026-02-17T10:30:00Z")],
        }
    )
    report = run_contract_checks(df, contract)
    assert report.passed is False
    assert report.metrics["leakage_row_count"] == 1


def test_validation_fails_when_required_contract_column_missing():
    contract = load_contract(CONTRACT_PATH)
    df = pd.DataFrame(
        {
            "user_id": [1],
            "item_id": [10],
            # user_click_rate_1h intentionally missing
            "user_click_rate_24h": [0.5],
            "user_purchase_rate_7d": [0.1],
            "item_ctr_1h": [0.2],
            "item_ctr_24h": [0.3],
            "item_conversion_7d": [0.1],
            "user_item_affinity_7d": [4.0],
            "user_category_affinity_7d": [6.0],
            "feature_version": ["v1"],
            "feature_event_ts": [pd.Timestamp("2026-02-17T10:00:00Z")],
            "label_ts": [pd.Timestamp("2026-02-17T10:30:00Z")],
        }
    )
    report = run_contract_checks(df, contract)
    assert report.passed is False
    assert report.metrics["missing_columns_count"] >= 1
    assert any("user_click_rate_1h" in violation for violation in report.violations)


def test_validation_fails_when_leakage_columns_missing():
    contract = load_contract(CONTRACT_PATH)
    df = pd.DataFrame(
        {
            "user_id": [1],
            "item_id": [10],
            "user_click_rate_1h": [0.5],
            "user_click_rate_24h": [0.5],
            "user_purchase_rate_7d": [0.1],
            "item_ctr_1h": [0.2],
            "item_ctr_24h": [0.3],
            "item_conversion_7d": [0.1],
            "user_item_affinity_7d": [4.0],
            "user_category_affinity_7d": [6.0],
            "feature_version": ["v1"],
            # feature_event_ts missing
            # label_ts missing
        }
    )
    report = run_contract_checks(df, contract)
    assert report.passed is False
    assert any("Leakage rule columns missing" in violation for violation in report.violations)
