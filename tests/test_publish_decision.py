from src.contracts.models import PublishPolicy
from src.publish import CanaryMetrics, decide_canary_action


def test_canary_promotes_when_all_thresholds_pass():
    metrics = CanaryMetrics(
        sample_size=500,
        parity_ratio=0.995,
        key_availability=0.99,
        p95_latency_ms=15.0,
    )
    policy = PublishPolicy()
    result = decide_canary_action(metrics, policy)
    assert result["action"] == "promote"


def test_canary_rolls_back_on_hard_parity_drop():
    metrics = CanaryMetrics(
        sample_size=500,
        parity_ratio=0.90,
        key_availability=0.99,
        p95_latency_ms=15.0,
    )
    policy = PublishPolicy(rollback_on_parity_drop_below=0.95)
    result = decide_canary_action(metrics, policy)
    assert result["action"] == "rollback"


def test_canary_holds_on_small_sample():
    metrics = CanaryMetrics(
        sample_size=50,
        parity_ratio=1.0,
        key_availability=1.0,
        p95_latency_ms=1.0,
    )
    policy = PublishPolicy(min_canary_sample_size=200)
    result = decide_canary_action(metrics, policy)
    assert result["action"] == "hold"
