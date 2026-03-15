# Feature Contracts

Primary contract: `contracts/recommendation_features.yaml`

## Contract guarantees
- Owners and cadence for the feature set.
- Per-column null rate and numeric range limits.
- Cardinality control for version columns.
- Leakage policy (`feature_event_ts` must not exceed `label_ts`).
- Drift thresholds (PSI and KS p-value).
- Publish policy for canary thresholds and rollback guardrails.

## How contract checks are enforced
- Validation DAG writes an artifact under `artifacts/validation/`.
- Publish DAG reads latest validation artifact and blocks publish on failure.
- Monitoring DAG uses drift thresholds from the same contract file.
