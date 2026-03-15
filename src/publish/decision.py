from dataclasses import dataclass
from enum import Enum
from typing import Dict, List

from src.contracts.models import PublishPolicy


class PublishAction(str, Enum):
    HOLD = "hold"
    PROMOTE = "promote"
    ROLLBACK = "rollback"


@dataclass(frozen=True)
class CanaryMetrics:
    sample_size: int
    parity_ratio: float
    key_availability: float
    p95_latency_ms: float


def decide_canary_action(metrics: CanaryMetrics, policy: PublishPolicy) -> Dict[str, object]:
    reasons: List[str] = []

    if metrics.sample_size < policy.min_canary_sample_size:
        reasons.append(
            f"canary sample size {metrics.sample_size} below minimum {policy.min_canary_sample_size}"
        )
        return {"action": PublishAction.HOLD.value, "reasons": reasons}

    if metrics.parity_ratio < policy.rollback_on_parity_drop_below:
        reasons.append(
            f"parity ratio {metrics.parity_ratio:.4f} below rollback threshold {policy.rollback_on_parity_drop_below:.4f}"
        )
        return {"action": PublishAction.ROLLBACK.value, "reasons": reasons}

    if metrics.parity_ratio < policy.min_canary_parity:
        reasons.append(
            f"parity ratio {metrics.parity_ratio:.4f} below promotion threshold {policy.min_canary_parity:.4f}"
        )
        return {"action": PublishAction.HOLD.value, "reasons": reasons}

    if metrics.key_availability < policy.min_canary_key_availability:
        reasons.append(
            f"key availability {metrics.key_availability:.4f} below minimum {policy.min_canary_key_availability:.4f}"
        )
        return {"action": PublishAction.HOLD.value, "reasons": reasons}

    if metrics.p95_latency_ms > policy.max_canary_p95_latency_ms:
        reasons.append(
            f"p95 latency {metrics.p95_latency_ms:.2f} ms exceeded max {policy.max_canary_p95_latency_ms:.2f} ms"
        )
        return {"action": PublishAction.HOLD.value, "reasons": reasons}

    return {"action": PublishAction.PROMOTE.value, "reasons": ["canary checks passed"]}

