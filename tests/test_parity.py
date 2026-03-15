import pandas as pd

from src.parity import compute_parity


def test_compute_parity_perfect_match():
    offline = pd.DataFrame(
        {
            "user_id": [1, 2],
            "item_id": [10, 11],
            "item_ctr_24h": [0.2, 0.4],
        }
    )
    online = offline.copy()
    report = compute_parity(
        offline_df=offline,
        online_df=online,
        key_columns=["user_id", "item_id"],
        value_columns=["item_ctr_24h"],
    )
    assert report.parity_ratio == 1.0
    assert report.mismatch_count == 0


def test_compute_parity_handles_key_type_mismatch():
    offline = pd.DataFrame(
        {
            "user_id": [1, 2],
            "item_id": [10, 11],
            "item_ctr_24h": [0.2, 0.4],
        }
    )
    online = pd.DataFrame(
        {
            "user_id": ["1", "2"],
            "item_id": ["10", "11"],
            "item_ctr_24h": ["0.2", "0.4"],
        }
    )
    report = compute_parity(
        offline_df=offline,
        online_df=online,
        key_columns=["user_id", "item_id"],
        value_columns=["item_ctr_24h"],
    )
    assert report.parity_ratio == 1.0
    assert report.mismatch_count == 0


def test_compute_parity_handles_timestamp_string_equivalence():
    ts = pd.Timestamp("2026-02-17T10:15:00Z")
    offline = pd.DataFrame(
        {
            "user_id": [1],
            "item_id": [10],
            "feature_event_ts": [ts],
        }
    )
    online = pd.DataFrame(
        {
            "user_id": ["1"],
            "item_id": ["10"],
            "feature_event_ts": ["2026-02-17 10:15:00+00:00"],
        }
    )
    report = compute_parity(
        offline_df=offline,
        online_df=online,
        key_columns=["user_id", "item_id"],
        value_columns=["feature_event_ts"],
    )
    assert report.parity_ratio == 1.0
