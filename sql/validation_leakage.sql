SELECT COUNT(*) AS leakage_rows
FROM feature_rows
WHERE feature_event_ts > label_ts;
