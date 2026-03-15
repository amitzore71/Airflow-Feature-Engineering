from datetime import datetime, timedelta, timezone

from src.triggers import RetrainGateState, RetrainPolicy, evaluate_retrain_gate


def test_retrain_trigger_requires_consecutive_breaches():
    policy = RetrainPolicy(cooldown_minutes=60, consecutive_breach_windows=2)
    state = RetrainGateState()
    now = datetime.now(timezone.utc)

    triggered, state = evaluate_retrain_gate(state, breach_detected=True, policy=policy, now_ts=now)
    assert triggered is False
    assert state.consecutive_breaches == 1

    triggered, state = evaluate_retrain_gate(state, breach_detected=True, policy=policy, now_ts=now + timedelta(minutes=15))
    assert triggered is True
    assert state.consecutive_breaches == 0


def test_retrain_trigger_respects_cooldown():
    policy = RetrainPolicy(cooldown_minutes=60, consecutive_breach_windows=1)
    now = datetime.now(timezone.utc)
    state = RetrainGateState(consecutive_breaches=0, last_triggered_at=now - timedelta(minutes=30))

    triggered, next_state = evaluate_retrain_gate(state, breach_detected=True, policy=policy, now_ts=now)
    assert triggered is False
    assert next_state.last_triggered_at == state.last_triggered_at
