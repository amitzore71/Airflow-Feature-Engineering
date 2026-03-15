from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass(frozen=True)
class ColumnPolicy:
    null_max_rate: Optional[float] = None
    min_value: Optional[float] = None
    max_value: Optional[float] = None
    max_cardinality: Optional[int] = None


@dataclass(frozen=True)
class LeakageRules:
    feature_timestamp_column: str
    label_timestamp_column: str
    max_allowed_future_seconds: int = 0


@dataclass(frozen=True)
class DriftThresholds:
    psi_warn: float = 0.1
    psi_crit: float = 0.2
    ks_pvalue_min: float = 0.05


@dataclass(frozen=True)
class PublishPolicy:
    canary_percent: float = 0.1
    min_canary_sample_size: int = 200
    min_canary_parity: float = 0.99
    min_canary_key_availability: float = 0.98
    max_canary_p95_latency_ms: float = 50.0
    rollback_on_parity_drop_below: float = 0.98


@dataclass(frozen=True)
class FeatureContract:
    feature_set_name: str
    owner: str
    entities: List[str]
    schedule: str
    freshness_sla_minutes: int
    version: str
    columns: Dict[str, ColumnPolicy] = field(default_factory=dict)
    leakage_rules: Optional[LeakageRules] = None
    drift_thresholds: DriftThresholds = field(default_factory=DriftThresholds)
    publish_policy: PublishPolicy = field(default_factory=PublishPolicy)

