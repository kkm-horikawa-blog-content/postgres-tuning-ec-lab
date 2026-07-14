-- シナリオ10: 拡張統計(CREATE STATISTICS)でプランナの見積もりミスを補正
-- customers.prefecture と orders.shipping_prefecture は8割一致するよう生成している。
-- CREATE STATISTICSは同一テーブル内の列にしか使えないため、
-- 実務でよくある「顧客属性をスナップショットとして注文テーブルに複製する」設計を再現し、
-- orders.customer_prefecture として同じテーブルに持たせている。

ALTER TABLE orders ADD COLUMN customer_prefecture VARCHAR(10);
UPDATE orders o SET customer_prefecture = c.prefecture FROM customers c WHERE c.id = o.customer_id;
ANALYZE orders;

-- === BEFORE ===
EXPLAIN (ANALYZE, BUFFERS)
SELECT o.id, oi.product_id, oi.quantity
FROM orders o
JOIN order_items oi ON oi.order_id = o.id
WHERE o.customer_prefecture = '東京都' AND o.shipping_prefecture = '東京都';
-- 実測 2403.0ms。行数見積り1162 vs 実際30151(約26倍の過小評価) → Nested Loopを選択

-- === FIX ===
CREATE STATISTICS stx_orders_pref_mcv (mcv) ON customer_prefecture, shipping_prefecture FROM orders;
ANALYZE orders;

-- === AFTER ===
EXPLAIN (ANALYZE, BUFFERS)
SELECT o.id, oi.product_id, oi.quantity
FROM orders o
JOIN order_items oi ON oi.order_id = o.id
WHERE o.customer_prefecture = '東京都' AND o.shipping_prefecture = '東京都';
-- 実測 829.0ms。行数見積り38667(実際30151に近い) → Hash Joinに変わる
