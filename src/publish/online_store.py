import json
import os
import time
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

import pandas as pd

try:
    import redis
except ImportError:  # pragma: no cover - runtime dependency in deployment env
    redis = None


class RedisOnlineStore:
    def __init__(self, redis_url: str = None, namespace: str = "features"):
        if redis is None:
            raise RuntimeError("redis package not installed")
        self.redis_url = redis_url or os.getenv("REDIS_URL", "redis://localhost:6379/0")
        self.namespace = namespace
        self.client = redis.from_url(self.redis_url, decode_responses=True)

    def _row_key(self, row: pd.Series, key_columns: Sequence[str]) -> str:
        parts = [str(row[column]) for column in key_columns]
        return f"{self.namespace}:{':'.join(parts)}"

    def _coerce_feature_payload(self, row: pd.Series, feature_columns: Sequence[str]) -> Dict[str, str]:
        payload: Dict[str, str] = {}
        for col in feature_columns:
            value = row[col]
            if pd.isna(value):
                continue
            payload[col] = str(value)
        return payload

    def publish_rows(
        self,
        df: pd.DataFrame,
        key_columns: Sequence[str],
        feature_columns: Sequence[str],
        sample_ratio: float = 1.0,
        random_seed: int = 42,
    ) -> Dict[str, object]:
        if df.empty:
            return {"written": 0, "keys": [], "p95_latency_ms": 0.0}

        sample_ratio = max(0.0, min(1.0, sample_ratio))
        if sample_ratio < 1.0:
            sample_df = df.sample(frac=sample_ratio, random_state=random_seed)
        else:
            sample_df = df
        sample_df = sample_df.reset_index(drop=True)

        keys: List[str] = []
        latencies_ms: List[float] = []
        for _, row in sample_df.iterrows():
            key = self._row_key(row, key_columns)
            payload = self._coerce_feature_payload(row, feature_columns)
            start = time.perf_counter()
            self.client.hset(name=key, mapping=payload)
            latencies_ms.append((time.perf_counter() - start) * 1000.0)
            keys.append(key)

        p95_latency = float(pd.Series(latencies_ms).quantile(0.95)) if latencies_ms else 0.0
        return {"written": len(keys), "keys": keys, "p95_latency_ms": p95_latency}

    def fetch_rows(
        self,
        keys: Sequence[str],
        key_columns: Sequence[str],
        feature_columns: Sequence[str],
    ) -> pd.DataFrame:
        rows = []
        for key in keys:
            values = self.client.hgetall(key)
            if not values:
                continue
            key_suffix = key.split(":", 1)[1]
            key_parts = key_suffix.split(":")
            row = {k: key_parts[idx] for idx, k in enumerate(key_columns)}
            for col in feature_columns:
                row[col] = values.get(col)
            rows.append(row)
        return pd.DataFrame(rows)


def write_rollout_record(path: Path, payload: Dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True, default=str)

