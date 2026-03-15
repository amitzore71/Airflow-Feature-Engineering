from dataclasses import dataclass
from datetime import datetime, timezone

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class SyntheticBatchConfig:
    start_ts: datetime
    end_ts: datetime
    rows: int = 60000
    n_users: int = 2000
    n_items: int = 500
    seed: int = 4242
    drift_strength: float = 0.0
    delayed_fraction: float = 0.0


def _as_utc(ts: datetime) -> datetime:
    if ts.tzinfo is None:
        return ts.replace(tzinfo=timezone.utc)
    return ts.astimezone(timezone.utc)


def generate_events(config: SyntheticBatchConfig) -> pd.DataFrame:
    """
    Generate deterministic recommendation events with optional drift/freshness stress knobs.
    """
    start_ts = _as_utc(config.start_ts)
    end_ts = _as_utc(config.end_ts)
    if end_ts <= start_ts:
        raise ValueError("end_ts must be greater than start_ts")

    rng = np.random.default_rng(config.seed)

    user_ids = rng.integers(1, config.n_users + 1, size=config.rows, dtype=np.int64)
    item_ids = rng.integers(1, config.n_items + 1, size=config.rows, dtype=np.int64)
    categories = np.array(["sports", "fashion", "books", "electronics", "home"])
    category_idx = item_ids % len(categories)

    time_span_seconds = int((end_ts - start_ts).total_seconds())
    event_offsets = rng.integers(0, max(time_span_seconds, 1), size=config.rows, dtype=np.int64)
    event_ts = pd.to_datetime(start_ts) + pd.to_timedelta(event_offsets, unit="s")

    # Drift injection: lift click/purchase on a deterministic subset of items.
    item_popularity_boost = ((item_ids % 10) == 0).astype(float) * config.drift_strength

    impression_prob = np.clip(0.65 - 0.10 * item_popularity_boost, 0.20, 0.90)
    click_prob = np.clip(0.28 + 0.15 * item_popularity_boost, 0.05, 0.75)
    purchase_prob = np.clip(0.07 + 0.10 * item_popularity_boost, 0.01, 0.40)
    cart_prob = np.clip(1.0 - (impression_prob + click_prob + purchase_prob), 0.01, 0.40)

    row_u = rng.random(config.rows)
    event_type = np.where(
        row_u < impression_prob,
        "impression",
        np.where(
            row_u < impression_prob + click_prob,
            "click",
            np.where(
                row_u < impression_prob + click_prob + purchase_prob,
                "purchase",
                "add_to_cart",
            ),
        ),
    )

    # Some rows intentionally stale to test freshness breach behavior.
    delayed_rows = rng.random(config.rows) < np.clip(config.delayed_fraction, 0.0, 1.0)
    delay_hours = rng.integers(1, 4, size=config.rows, dtype=np.int64)
    event_ts = event_ts - pd.to_timedelta(delay_hours * delayed_rows, unit="h")

    label_ts = event_ts + pd.to_timedelta(rng.integers(5, 90, size=config.rows), unit="m")

    df = pd.DataFrame(
        {
            "user_id": user_ids.astype(int),
            "item_id": item_ids.astype(int),
            "category": categories[category_idx],
            "event_type": event_type,
            "event_ts": pd.to_datetime(event_ts, utc=True),
            "label_ts": pd.to_datetime(label_ts, utc=True),
        }
    )

    return df.sort_values("event_ts").reset_index(drop=True)

