from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, Optional, Tuple

from src.utils import read_json, write_json

try:
    import mlflow
except ImportError:  # pragma: no cover - optional in some local test environments
    mlflow = None


def _to_utc(ts: datetime) -> datetime:
    if ts.tzinfo is None:
        return ts.replace(tzinfo=timezone.utc)
    return ts.astimezone(timezone.utc)


@dataclass(frozen=True)
class RetrainPolicy:
    cooldown_minutes: int = 120
    consecutive_breach_windows: int = 2


@dataclass
class RetrainGateState:
    consecutive_breaches: int = 0
    last_triggered_at: Optional[datetime] = None

    def to_dict(self) -> Dict[str, object]:
        payload = asdict(self)
        if self.last_triggered_at is not None:
            payload["last_triggered_at"] = self.last_triggered_at.isoformat()
        return payload

    @classmethod
    def from_dict(cls, payload: Dict[str, object]) -> "RetrainGateState":
        raw_time = payload.get("last_triggered_at")
        parsed_time = None
        if raw_time:
            parsed_time = datetime.fromisoformat(str(raw_time))
            parsed_time = _to_utc(parsed_time)
        return cls(
            consecutive_breaches=int(payload.get("consecutive_breaches", 0)),
            last_triggered_at=parsed_time,
        )


def evaluate_retrain_gate(
    state: RetrainGateState,
    breach_detected: bool,
    policy: RetrainPolicy,
    now_ts: datetime,
) -> Tuple[bool, RetrainGateState]:
    now_ts = _to_utc(now_ts)
    next_state = RetrainGateState(
        consecutive_breaches=state.consecutive_breaches,
        last_triggered_at=state.last_triggered_at,
    )

    if breach_detected:
        next_state.consecutive_breaches += 1
    else:
        next_state.consecutive_breaches = 0
        return False, next_state

    if next_state.consecutive_breaches < policy.consecutive_breach_windows:
        return False, next_state

    if next_state.last_triggered_at:
        elapsed = now_ts - _to_utc(next_state.last_triggered_at)
        if elapsed < timedelta(minutes=policy.cooldown_minutes):
            return False, next_state

    next_state.last_triggered_at = now_ts
    next_state.consecutive_breaches = 0
    return True, next_state


def load_state(path: Path) -> RetrainGateState:
    if not path.exists():
        return RetrainGateState()
    return RetrainGateState.from_dict(read_json(path))


def save_state(path: Path, state: RetrainGateState) -> None:
    write_json(path, state.to_dict())


def emit_mlflow_trigger(
    tracking_uri: str,
    feature_set: str,
    feature_version: str,
    trigger_reason: str,
    output_fallback_path: Path,
) -> Dict[str, object]:
    payload = {
        "feature_set": feature_set,
        "feature_version": feature_version,
        "trigger_reason": trigger_reason,
        "triggered_at": datetime.now(timezone.utc).isoformat(),
    }

    if mlflow is None:
        write_json(output_fallback_path, {"status": "mlflow_unavailable", **payload})
        return {"status": "mlflow_unavailable", **payload}

    mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_experiment("feature_retraining_triggers")
    with mlflow.start_run(run_name=f"retrain_trigger_{feature_set}") as run:
        mlflow.set_tags(payload)
        run_id = run.info.run_id

    payload["status"] = "logged"
    payload["run_id"] = run_id
    write_json(output_fallback_path, payload)
    return payload

