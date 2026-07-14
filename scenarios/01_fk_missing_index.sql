-- シナリオ1: FKにインデックスがない深いJOIN
-- 特定顧客の購入履歴（注文明細まで）を取得する、実務で最頻出のクエリ

-- === BEFORE ===
-- orders.customer_id / order_items.order_id にインデックスが無い状態
EXPLAIN (ANALYZE, BUFFERS)
SELECT o.id AS order_id, o.ordered_at, oi.product_id, oi.quantity, oi.unit_price
FROM customers c
JOIN orders o ON o.customer_id = c.id
JOIN order_items oi ON oi.order_id = o.id
WHERE c.email = 'user00149999@example.com';

-- === FIX ===
CREATE INDEX idx_orders_customer_id ON orders (customer_id);
CREATE INDEX idx_order_items_order_id ON order_items (order_id);

-- === AFTER ===
EXPLAIN (ANALYZE, BUFFERS)
SELECT o.id AS order_id, o.ordered_at, oi.product_id, oi.quantity, oi.unit_price
FROM customers c
JOIN orders o ON o.customer_id = c.id
JOIN order_items oi ON oi.order_id = o.id
WHERE c.email = 'user00149999@example.com';
