from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import pandas as pd

from src.config import FEATURE_SQL_PATH, OFFLINE_FEATURE_DIR, RAW_EVENTS_DIR
from src.utils import ensure_dirs


def _utc(ts: datetime) -> datetime:
    if ts.tzinfo is None:
        return ts.replace(tzinfo=timezone.utc)
    return ts.astimezone(timezone.utc)


def _escape_sql_literal(text: str) -> str:
    return text.replace("'", "''")


def _duckdb():
    try:
        import duckdb  # type: ignore
    except ImportError as exc:
        raise RuntimeError("duckdb is required for feature build persistence") from exc
    return duckdb


def build_features_from_events(events: pd.DataFrame, current_ts: datetime, feature_version: str) -> pd.DataFrame:
    current_ts = _utc(current_ts)
    sql_template = FEATURE_SQL_PATH.read_text(encoding="utf-8")
    sql = sql_template.replace("{{CURRENT_TS}}", _escape_sql_literal(current_ts.isoformat()))

    con = _duckdb().connect(database=":memory:")
    try:
        con.register("events", events)
        features = con.execute(sql).df()
    finally:
        con.close()

    features["feature_event_ts"] = pd.to_datetime(features["feature_event_ts"], utc=True)
    if "label_ts" in features.columns:
        features["label_ts"] = pd.to_datetime(features["label_ts"], utc=True)
    features["feature_created_ts"] = current_ts
    features["feature_version"] = feature_version
    return features


def persist_events(events: pd.DataFrame, batch_ts: datetime) -> Path:
    batch_ts = _utc(batch_ts)
    ensure_dirs([RAW_EVENTS_DIR])
    out = RAW_EVENTS_DIR / f"events_{batch_ts.strftime('%Y%m%dT%H%M%SZ')}.parquet"
    con = _duckdb().connect(database=":memory:")
    try:
        con.register("events_df", events)
        con.execute(f"COPY events_df TO '{out.as_posix()}' (FORMAT PARQUET)")
    finally:
        con.close()
    return out


def persist_features(features: pd.DataFrame, batch_ts: datetime) -> Path:
    batch_ts = _utc(batch_ts)
    date_part = batch_ts.strftime("%Y-%m-%d")
    hour_part = batch_ts.strftime("%H")
    partition_dir = OFFLINE_FEATURE_DIR / f"event_date={date_part}" / f"event_hour={hour_part}"
    ensure_dirs([partition_dir])
    out = partition_dir / f"features_{batch_ts.strftime('%Y%m%dT%H%M%SZ')}.parquet"

    con = _duckdb().connect(database=":memory:")
    try:
        con.register("features_df", features)
        con.execute(f"COPY features_df TO '{out.as_posix()}' (FORMAT PARQUET)")
    finally:
        con.close()

    return out


def find_latest_feature_file(base_dir: Path = OFFLINE_FEATURE_DIR) -> Optional[Path]:
    if not base_dir.exists():
        return None
    candidates = list(base_dir.rglob("*.parquet"))
    if not candidates:
        return None
    return max(candidates, key=lambda p: p.stat().st_mtime)


def load_features(path: Path) -> pd.DataFrame:
    con = _duckdb().connect(database=":memory:")
    try:
        return con.execute(f"SELECT * FROM read_parquet('{path.as_posix()}')").df()
    finally:
        con.close()
