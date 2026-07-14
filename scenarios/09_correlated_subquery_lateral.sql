-- シナリオ9: 相関サブクエリ(N+1的) → LATERAL JOIN
-- 「各顧客の直近注文」を求める典型パターン

-- === BEFORE (相関サブクエリを列ごとに2回) ===
EXPLAIN (ANALYZE, BUFFERS)
SELECT c.id, c.name,
  (SELECT o.id FROM orders o WHERE o.customer_id = c.id ORDER BY o.ordered_at DESC LIMIT 1) AS latest_order_id,
  (SELECT o.total_amount FROM orders o WHERE o.customer_id = c.id ORDER BY o.ordered_at DESC LIMIT 1) AS latest_amount
FROM customers c;
-- 実測 31906.2ms (30万顧客 x 2回 = 60万回のサブクエリ実行)

-- === FIX ===
CREATE INDEX idx_orders_customer_orderedat ON orders (customer_id, ordered_at DESC);

-- === AFTER (LATERAL JOINで1回にまとめる) ===
EXPLAIN (ANALYZE, BUFFERS)
SELECT c.id, c.name, lo.id AS latest_order_id, lo.total_amount AS latest_amount
FROM customers c
LEFT JOIN LATERAL (
  SELECT o.id, o.total_amount
  FROM orders o
  WHERE o.customer_id = c.id
  ORDER BY o.ordered_at DESC
  LIMIT 1
) lo ON true;
-- 実測 1521.1ms (約21倍)
