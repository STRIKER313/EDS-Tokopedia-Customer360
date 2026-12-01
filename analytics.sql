SET search_path TO eds;
CREATE OR REPLACE VIEW product_ratings AS
SELECT product_id, count(*) AS review_count, round(avg(rating), 2) AS avg_rating,
       round(100.0 * count(*) FILTER (WHERE rating <= 2) / count(*), 2) AS low_pct
FROM reviews
GROUP BY product_id;

CREATE OR REPLACE VIEW order_totals AS
SELECT o.*, coalesce(i.total, 0) AS total
FROM orders o
LEFT JOIN (
    SELECT order_id, sum(quantity * unit_price) AS total
    FROM order_items GROUP BY order_id
) i USING (order_id);

CREATE OR REPLACE VIEW customer_360 AS
SELECT c.customer_id, c.customer_name,
       coalesce(s.sessions, 0) AS sessions,
       coalesce(s.events, 0) AS events,
       DATE '2026-04-01' - o.last_order::date AS recency,
       coalesce(o.frequency, 0) AS frequency,
       coalesce(o.monetary, 0) AS monetary,
       CASE WHEN o.frequency IS NULL THEN 'Belum bertransaksi'
            WHEN DATE '2026-04-01' - o.last_order::date > 45 THEN 'Lama tidak membeli'
            WHEN o.frequency >= 3 AND o.monetary >= 500000 THEN 'Pelanggan loyal'
            WHEN o.frequency >= 2 THEN 'Pembeli berulang'
            ELSE 'Pembeli satu kali' END AS segment
FROM customers c
LEFT JOIN (
    SELECT customer_id, max(order_at) AS last_order, count(*) AS frequency,
           sum(total) AS monetary
    FROM order_totals
    WHERE status = 'completed' AND order_at >= '2026-01-01' AND order_at < '2026-04-01'
    GROUP BY customer_id
) o USING (customer_id)
LEFT JOIN (
    SELECT s.customer_id, count(DISTINCT s.session_id) AS sessions, count(e.event_id) AS events
    FROM sessions s LEFT JOIN events e USING (session_id)
    GROUP BY s.customer_id
) s USING (customer_id);

CREATE OR REPLACE VIEW funnel_sessions AS
WITH viewed AS (
    SELECT session_id, product_id, min(event_at) AS viewed_at
    FROM events WHERE event_type = 'view_product' GROUP BY session_id, product_id
), carted AS (
    SELECT v.session_id, v.product_id, min(e.event_at) AS carted_at
    FROM viewed v JOIN events e USING (session_id, product_id)
    WHERE e.event_type = 'add_to_cart' AND e.event_at > v.viewed_at
    GROUP BY v.session_id, v.product_id
)
SELECT v.session_id, v.product_id, c.carted_at IS NOT NULL AS carted,
       EXISTS (
           SELECT 1 FROM orders o JOIN order_items i USING (order_id)
           WHERE o.session_id = v.session_id AND i.product_id = v.product_id
             AND o.status = 'completed' AND o.order_at > c.carted_at
       ) AS purchased
FROM viewed v LEFT JOIN carted c USING (session_id, product_id);

