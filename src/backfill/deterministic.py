import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from typing import List


@dataclass(frozen=True)
class BackfillRequest:
    start_ts: datetime
    end_ts: datetime
    seed: int
    feature_version: str


def _utc(ts: datetime) -> datetime:
    if ts.tzinfo is None:
        return ts.replace(tzinfo=timezone.utc)
    return ts.astimezone(timezone.utc)


def request_hash(request: BackfillRequest) -> str:
    payload = asdict(request)
    payload["start_ts"] = _utc(request.start_ts).isoformat()
    payload["end_ts"] = _utc(request.end_ts).isoformat()
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def enumerate_batch_hours(start_ts: datetime, end_ts: datetime, step_hours: int = 1) -> List[datetime]:
    start_ts = _utc(start_ts)
    end_ts = _utc(end_ts)
    if end_ts < start_ts:
        raise ValueError("end_ts must be >= start_ts")
    out = []
    cursor = start_ts
    while cursor <= end_ts:
        out.append(cursor)
        cursor = cursor + timedelta(hours=step_hours)
    return out

