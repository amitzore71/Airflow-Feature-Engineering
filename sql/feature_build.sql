WITH current_window AS (
    SELECT
        CAST('{{CURRENT_TS}}' AS TIMESTAMP) AS current_ts,
        CAST('{{CURRENT_TS}}' AS TIMESTAMP) - INTERVAL '1 hour' AS window_1h_start,
        CAST('{{CURRENT_TS}}' AS TIMESTAMP) - INTERVAL '24 hour' AS window_24h_start,
        CAST('{{CURRENT_TS}}' AS TIMESTAMP) - INTERVAL '7 day' AS window_7d_start
),
typed_events AS (
    SELECT
        user_id,
        item_id,
        category,
        CAST(event_ts AS TIMESTAMP) AS event_ts,
        CAST(label_ts AS TIMESTAMP) AS label_ts,
        event_type,
        CASE WHEN event_type = 'impression' THEN 1 ELSE 0 END AS is_impression,
        CASE WHEN event_type = 'click' THEN 1 ELSE 0 END AS is_click,
        CASE WHEN event_type = 'purchase' THEN 1 ELSE 0 END AS is_purchase
    FROM events
),
user_agg AS (
    SELECT
        e.user_id,
        SUM(CASE WHEN e.event_ts >= w.window_1h_start AND e.is_click = 1 THEN 1 ELSE 0 END)::DOUBLE
            / NULLIF(SUM(CASE WHEN e.event_ts >= w.window_1h_start THEN 1 ELSE 0 END), 0) AS user_click_rate_1h,
        SUM(CASE WHEN e.event_ts >= w.window_24h_start AND e.is_click = 1 THEN 1 ELSE 0 END)::DOUBLE
            / NULLIF(SUM(CASE WHEN e.event_ts >= w.window_24h_start THEN 1 ELSE 0 END), 0) AS user_click_rate_24h,
        SUM(CASE WHEN e.event_ts >= w.window_7d_start AND e.is_purchase = 1 THEN 1 ELSE 0 END)::DOUBLE
            / NULLIF(SUM(CASE WHEN e.event_ts >= w.window_7d_start THEN 1 ELSE 0 END), 0) AS user_purchase_rate_7d
    FROM typed_events e
    CROSS JOIN current_window w
    GROUP BY e.user_id
),
item_agg AS (
    SELECT
        e.item_id,
        SUM(CASE WHEN e.event_ts >= w.window_1h_start AND e.is_click = 1 THEN 1 ELSE 0 END)::DOUBLE
            / NULLIF(SUM(CASE WHEN e.event_ts >= w.window_1h_start AND e.is_impression = 1 THEN 1 ELSE 0 END), 0) AS item_ctr_1h,
        SUM(CASE WHEN e.event_ts >= w.window_24h_start AND e.is_click = 1 THEN 1 ELSE 0 END)::DOUBLE
            / NULLIF(SUM(CASE WHEN e.event_ts >= w.window_24h_start AND e.is_impression = 1 THEN 1 ELSE 0 END), 0) AS item_ctr_24h,
        SUM(CASE WHEN e.event_ts >= w.window_7d_start AND e.is_purchase = 1 THEN 1 ELSE 0 END)::DOUBLE
            / NULLIF(SUM(CASE WHEN e.event_ts >= w.window_7d_start AND e.is_click = 1 THEN 1 ELSE 0 END), 0) AS item_conversion_7d
    FROM typed_events e
    CROSS JOIN current_window w
    GROUP BY e.item_id
),
interaction_agg AS (
    SELECT
        e.user_id,
        e.item_id,
        SUM(CASE WHEN e.event_ts >= w.window_7d_start AND e.is_click = 1 THEN 1 ELSE 0 END) AS user_item_affinity_7d
    FROM typed_events e
    CROSS JOIN current_window w
    GROUP BY e.user_id, e.item_id
),
user_category_agg AS (
    SELECT
        e.user_id,
        e.category,
        SUM(CASE WHEN e.event_ts >= w.window_7d_start AND e.is_click = 1 THEN 1 ELSE 0 END) AS user_category_affinity_7d
    FROM typed_events e
    CROSS JOIN current_window w
    GROUP BY e.user_id, e.category
),
interaction_with_category AS (
    SELECT
        i.user_id,
        i.item_id,
        i.user_item_affinity_7d,
        COALESCE(uca.user_category_affinity_7d, 0) AS user_category_affinity_7d
    FROM interaction_agg i
    LEFT JOIN (
        SELECT
            e.user_id,
            e.item_id,
            e.category
        FROM typed_events e
        QUALIFY ROW_NUMBER() OVER (PARTITION BY e.user_id, e.item_id ORDER BY e.event_ts DESC) = 1
    ) latest_category
      ON i.user_id = latest_category.user_id AND i.item_id = latest_category.item_id
    LEFT JOIN user_category_agg uca
      ON uca.user_id = latest_category.user_id AND uca.category = latest_category.category
)
SELECT
    i.user_id,
    i.item_id,
    COALESCE(u.user_click_rate_1h, 0.0) AS user_click_rate_1h,
    COALESCE(u.user_click_rate_24h, 0.0) AS user_click_rate_24h,
    COALESCE(u.user_purchase_rate_7d, 0.0) AS user_purchase_rate_7d,
    COALESCE(it.item_ctr_1h, 0.0) AS item_ctr_1h,
    COALESCE(it.item_ctr_24h, 0.0) AS item_ctr_24h,
    COALESCE(it.item_conversion_7d, 0.0) AS item_conversion_7d,
    COALESCE(i.user_item_affinity_7d, 0.0) AS user_item_affinity_7d,
    COALESCE(i.user_category_affinity_7d, 0.0) AS user_category_affinity_7d,
    MAX(e.event_ts) AS feature_event_ts,
    MAX(e.label_ts) AS label_ts
FROM interaction_with_category i
JOIN typed_events e
  ON e.user_id = i.user_id AND e.item_id = i.item_id
LEFT JOIN user_agg u
  ON u.user_id = i.user_id
LEFT JOIN item_agg it
  ON it.item_id = i.item_id
GROUP BY
    i.user_id,
    i.item_id,
    u.user_click_rate_1h,
    u.user_click_rate_24h,
    u.user_purchase_rate_7d,
    it.item_ctr_1h,
    it.item_ctr_24h,
    it.item_conversion_7d,
    i.user_item_affinity_7d,
    i.user_category_affinity_7d;
