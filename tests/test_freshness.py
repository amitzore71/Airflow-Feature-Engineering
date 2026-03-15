from datetime import datetime, timedelta, timezone

from src.monitor import evaluate_freshness_minutes


def test_freshness_within_sla():
    now = datetime.now(timezone.utc)
    latest = now - timedelta(minutes=10)
    result = evaluate_freshness_minutes(latest, now, sla_minutes=20)
    assert result["within_sla"] is True
    assert result["status"] == "ok"


def test_freshness_breach():
    now = datetime.now(timezone.utc)
    latest = now - timedelta(minutes=45)
    result = evaluate_freshness_minutes(latest, now, sla_minutes=20)
    assert result["within_sla"] is False
    assert result["status"] == "breach"
