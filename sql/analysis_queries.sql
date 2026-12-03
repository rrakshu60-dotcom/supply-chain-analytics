-- =============================================================================
-- Supply-chain analysis queries (SQLite 3.25+ : CTEs + window functions)
-- Run with:  python -m src.sql_runner      (results -> reports/sql/<name>.csv)
-- Double-brace placeholders (e.g. fraud_order_status) are filled from config/settings.json (top-level string values) — no literal status codes here.
-- Each query starts with a line  "-- name: <query_name>"  so the runner can split and label them.
-- Tables: customers, products, orders, order_items, web_hits  (built by src/model.py)
-- Order statuses excluded from delivery KPIs are flagged in orders.is_excluded_status (config-driven).
-- =============================================================================

-- name: 01_kpi_overview
SELECT COUNT(DISTINCT o.order_id)                               AS orders,
       COUNT(*)                                                 AS order_lines,
       ROUND(SUM(i.sales), 2)                                   AS revenue,
       ROUND(SUM(i.order_profit), 2)                            AS profit,
       ROUND(SUM(i.order_profit) / SUM(i.sales), 4)             AS profit_margin,
       ROUND(SUM(i.sales) / COUNT(DISTINCT o.order_id), 2)      AS avg_order_value,
       ROUND(AVG(CASE WHEN o.is_excluded_status = 0 THEN 1.0 - o.is_late END), 4) AS on_time_rate_lines
FROM order_items i JOIN orders o USING (order_id);

-- name: 02_shipping_mode_promise_vs_actual
-- The core finding: is the delivery promise realistic for each service level?
SELECT shipping_mode,
       COUNT(*)                                   AS orders,
       ROUND(AVG(scheduled_days), 2)              AS avg_promised_days,
       ROUND(AVG(actual_days), 2)                 AS avg_actual_days,
       ROUND(AVG(days_late), 2)                   AS avg_days_late,
       ROUND(AVG(is_late), 4)                     AS late_rate
FROM orders
WHERE is_excluded_status = 0
GROUP BY shipping_mode
ORDER BY late_rate DESC;

-- name: 03_market_mode_late_matrix
SELECT market, shipping_mode, COUNT(*) AS orders, ROUND(AVG(is_late), 4) AS late_rate
FROM orders WHERE is_excluded_status = 0
GROUP BY market, shipping_mode
ORDER BY market, shipping_mode;

-- name: 04_monthly_trend_mom
-- Month-over-month change with LAG and a 3-month moving average
WITH m AS (
    SELECT substr(o.order_date, 1, 7)               AS month,
           COUNT(DISTINCT o.order_id)               AS orders,
           SUM(i.sales)                             AS revenue
    FROM orders o JOIN order_items i USING (order_id)
    GROUP BY month
)
SELECT month, orders, ROUND(revenue, 2) AS revenue,
       ROUND(revenue / orders, 2)                                            AS avg_order_value,
       ROUND(100.0 * (revenue - LAG(revenue) OVER w) / LAG(revenue) OVER w, 1) AS revenue_mom_pct,
       ROUND(AVG(revenue) OVER (ORDER BY month ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 2) AS revenue_3m_avg
FROM m
WINDOW w AS (ORDER BY month)
ORDER BY month;

-- name: 05_top_products_by_category
-- Top 3 products by revenue inside each category (DENSE_RANK window partition)
WITH p AS (
    SELECT pr.category_name, pr.product_name, SUM(i.sales) AS revenue, SUM(i.order_profit) AS profit
    FROM order_items i JOIN products pr USING (product_id)
    GROUP BY pr.category_name, pr.product_name
), r AS (
    SELECT *, DENSE_RANK() OVER (PARTITION BY category_name ORDER BY revenue DESC) AS rnk,
              revenue / SUM(revenue) OVER (PARTITION BY category_name) AS share_of_category
    FROM p
)
SELECT category_name, rnk, product_name, ROUND(revenue, 2) AS revenue, ROUND(profit, 2) AS profit,
       ROUND(share_of_category, 4) AS share_of_category
FROM r WHERE rnk <= 3
ORDER BY (SELECT SUM(revenue) FROM p p2 WHERE p2.category_name = r.category_name) DESC, rnk;

-- name: 06_pareto_products
-- Cumulative revenue share: how many products make 80% of revenue?
WITH p AS (
    SELECT product_id, SUM(sales) AS revenue FROM order_items GROUP BY product_id
), c AS (
    SELECT product_id, revenue,
           SUM(revenue) OVER (ORDER BY revenue DESC ROWS UNBOUNDED PRECEDING) / SUM(revenue) OVER () AS cum_share,
           ROW_NUMBER() OVER (ORDER BY revenue DESC) AS rn
    FROM p
)
SELECT MIN(rn) AS products_for_80pct_revenue, (SELECT COUNT(*) FROM p) AS total_products
FROM c WHERE cum_share >= 0.8;

-- name: 07_customer_cohort_retention
-- Customers by first-order quarter; share placing another order in later quarters
WITH first AS (
    SELECT customer_id, MIN(substr(order_date, 1, 4) || '-Q' || ((CAST(substr(order_date, 6, 2) AS INT) + 2) / 3)) AS cohort
    FROM orders GROUP BY customer_id
), act AS (
    SELECT DISTINCT o.customer_id, f.cohort,
           substr(o.order_date, 1, 4) || '-Q' || ((CAST(substr(o.order_date, 6, 2) AS INT) + 2) / 3) AS quarter
    FROM orders o JOIN first f USING (customer_id)
)
SELECT cohort,
       COUNT(DISTINCT customer_id)                                         AS cohort_size,
       COUNT(DISTINCT CASE WHEN quarter > cohort THEN customer_id END)     AS returned_later,
       ROUND(1.0 * COUNT(DISTINCT CASE WHEN quarter > cohort THEN customer_id END) / COUNT(DISTINCT customer_id), 4) AS repeat_rate
FROM act GROUP BY cohort ORDER BY cohort;

-- name: 08_loss_making_lines_by_discount_band
SELECT CASE WHEN order_item_discount_rate < 0.05 THEN '0-5%'
            WHEN order_item_discount_rate < 0.10 THEN '5-10%'
            WHEN order_item_discount_rate < 0.15 THEN '10-15%'
            WHEN order_item_discount_rate < 0.20 THEN '15-20%'
            ELSE '20%+' END                                  AS discount_band,
       COUNT(*)                                              AS lines,
       ROUND(AVG(order_profit < 0), 4)                       AS loss_line_share,
       ROUND(SUM(order_profit) / SUM(sales), 4)              AS margin
FROM order_items GROUP BY discount_band ORDER BY MIN(order_item_discount_rate);

-- name: 09_status_risk_by_payment_type
SELECT payment_type, COUNT(*) AS orders,
       ROUND(AVG(order_status = '{{fraud_order_status}}'), 4) AS fraud_flag_rate,
       ROUND(AVG(order_status = '{{cancelled_order_status}}'), 4)        AS cancel_rate
FROM orders GROUP BY payment_type ORDER BY fraud_flag_rate DESC;

-- name: 10_web_views_vs_orders_monthly
WITH v AS (SELECT substr(log_timestamp, 1, 7) AS month, COUNT(*) AS page_views FROM web_hits GROUP BY month),
     s AS (SELECT substr(order_date, 1, 7) AS month, COUNT(*) AS orders FROM orders GROUP BY month)
SELECT v.month, v.page_views, s.orders, ROUND(1000.0 * s.orders / v.page_views, 2) AS orders_per_1000_views
FROM v LEFT JOIN s USING (month) ORDER BY v.month;
