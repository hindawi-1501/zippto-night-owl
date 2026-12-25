
-- Q1: Total cleaned delivered orders
SELECT COUNT(*) AS delivered_orders
FROM cleaned_orders;

-- Q2: Net GMV by city, ranked
SELECT city,
       ROUND(SUM(net_gmv), 2) AS net_gmv,
       RANK() OVER (ORDER BY SUM(net_gmv) DESC) AS rank
FROM launch_orders
GROUP BY city
ORDER BY rank;

-- Q3: Percentage of night orders
SELECT ROUND(
    100.0 * COUNT(*) FILTER (WHERE hour_band = 'Night')
    / COUNT(*), 2
) AS night_order_percentage
FROM launch_orders;

-- Q4: Average order value
SELECT hour_band,
       ROUND(AVG(gmv), 2) AS average_order_value
FROM launch_orders
GROUP BY hour_band;

-- Q5: On-time delivery percentage
SELECT hour_band,
       ROUND(100.0 * AVG(CAST(on_time AS INTEGER)), 2)
       AS on_time_percentage
FROM launch_orders
GROUP BY hour_band;

-- Q6: Contribution margin per order
WITH margins AS (
    SELECT hour_band,
           COUNT(*) AS orders,
           SUM(contribution_margin) AS margin
    FROM launch_orders
    GROUP BY hour_band
)
SELECT hour_band,
       ROUND(
           (margin - CASE WHEN hour_band = 'Night'
               THEN (
                   SELECT COALESCE(SUM(night_store_cost), 0)
                   FROM store_nights
                   WHERE night_order_count = 0
               )
               ELSE 0 END) / orders, 2
       ) AS margin_per_order
FROM margins;

-- Q7: Worst night margin city
WITH city_margins AS (
    SELECT city,
           COUNT(*) AS orders,
           SUM(contribution_margin) AS margin
    FROM launch_orders
    WHERE hour_band = 'Night'
    GROUP BY city
),
empty_costs AS (
    SELECT city, SUM(night_store_cost) AS cost
    FROM store_nights
    WHERE night_order_count = 0
    GROUP BY city
)
SELECT m.city,
       ROUND((m.margin - COALESCE(e.cost, 0))
       / m.orders, 2) AS margin_per_order
FROM city_margins m
LEFT JOIN empty_costs e ON m.city = e.city
ORDER BY margin_per_order
LIMIT 1;

-- Q8: Night repeat rate
WITH customer_orders AS (
    SELECT customer_id, COUNT(*) AS night_orders
    FROM launch_orders
    WHERE hour_band = 'Night'
    GROUP BY customer_id
)
SELECT ROUND(
    100.0 * COUNT(*) FILTER (WHERE night_orders >= 2)
    / COUNT(*), 2
) AS night_repeat_percentage
FROM customer_orders;

-- Q9: Refund rate
SELECT hour_band,
       ROUND(100.0 * SUM(refund_amount)
       / SUM(gmv), 2) AS refund_percentage
FROM launch_orders
GROUP BY hour_band;

-- Q10: Duplicate rows removed
SELECT CAST(Value AS BIGINT) AS duplicates_removed
FROM cleaning_summary
WHERE Metric = 'Total duplicates removed';

-- Q11: Raw UTC rows
SELECT COUNT(*) AS utc_rows
FROM raw_orders
WHERE ends_with(created_at, 'Z');

-- Q12: Experiment frequency and lift
WITH user_orders AS (
    SELECT a.customer_id,
           a.experiment_group,
           COUNT(o.order_id) AS night_orders
    FROM assignments a
    LEFT JOIN launch_orders o
        ON a.customer_id = o.customer_id
        AND o.hour_band = 'Night'
    GROUP BY a.customer_id, a.experiment_group
),
group_stats AS (
    SELECT experiment_group,
           COUNT(*) AS assigned_users,
           SUM(night_orders) AS night_orders,
           AVG(night_orders) AS orders_per_user
    FROM user_orders
    GROUP BY experiment_group
)
SELECT
    MAX(CASE WHEN experiment_group = 'free_delivery'
        THEN assigned_users END) AS free_users,
    MAX(CASE WHEN experiment_group = 'control'
        THEN assigned_users END) AS control_users,
    ROUND(MAX(CASE WHEN experiment_group = 'free_delivery'
        THEN orders_per_user END), 6) AS free_frequency,
    ROUND(MAX(CASE WHEN experiment_group = 'control'
        THEN orders_per_user END), 6) AS control_frequency,
    ROUND(100.0 * (
        MAX(CASE WHEN experiment_group = 'free_delivery'
            THEN orders_per_user END)
        / MAX(CASE WHEN experiment_group = 'control'
            THEN orders_per_user END) - 1
    ), 2) AS lift_percentage
FROM group_stats;
