from datetime import datetime, timezone
from typing import Dict


def _to_utc(ts: datetime) -> datetime:
    if ts.tzinfo is None:
        return ts.replace(tzinfo=timezone.utc)
    return ts.astimezone(timezone.utc)


def evaluate_freshness_minutes(latest_feature_ts: datetime, now_ts: datetime, sla_minutes: int) -> Dict[str, object]:
    latest_feature_ts = _to_utc(latest_feature_ts)
    now_ts = _to_utc(now_ts)
    freshness_minutes = (now_ts - latest_feature_ts).total_seconds() / 60.0
    within_sla = freshness_minutes <= float(sla_minutes)
    return {
        "freshness_minutes": float(freshness_minutes),
        "sla_minutes": int(sla_minutes),
        "within_sla": bool(within_sla),
        "status": "ok" if within_sla else "breach",
    }

