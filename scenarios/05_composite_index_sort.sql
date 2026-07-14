-- シナリオ5: 複合WHERE+ORDER BYと外部ソート

-- === BEFORE ===
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, customer_id, ordered_at, total_amount
FROM orders
WHERE status = 'pending' AND shipping_prefecture = '東京都'
ORDER BY ordered_at DESC
LIMIT 50;
-- 実測 119.8ms (Parallel Seq Scan → top-N heapsort)

-- === FIX ===
CREATE INDEX idx_orders_status_pref_orderedat ON orders (status, shipping_prefecture, ordered_at DESC);

-- === AFTER ===
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, customer_id, ordered_at, total_amount
FROM orders
WHERE status = 'pending' AND shipping_prefecture = '東京都'
ORDER BY ordered_at DESC
LIMIT 50;
-- 実測 0.465ms (Index Scan、Sortノードが消える)
