-- シナリオ4: 大量JOIN(星型結合)の劣化と、繰り返し集計クエリの本当の対処法
-- 「都道府県×カテゴリ別の完了注文売上」レポート。

-- === BEFORE ===
-- (1) SELECT/GROUP BYで使っていないpayments/shipmentsまでJOINしている(ORMのeager loadあるある)
-- (2) work_mem=4MB(デフォルト寄り)だとHash Joinがディスクスピルする(Batches: 64, temp read/written多数)
EXPLAIN (ANALYZE, BUFFERS)
SELECT c.prefecture, pc.name AS category, SUM(oi.quantity * oi.unit_price) AS revenue
FROM orders o
JOIN customers c ON c.id = o.customer_id
JOIN order_items oi ON oi.order_id = o.id
JOIN products p ON p.id = oi.product_id
JOIN product_categories pc ON pc.id = p.category_id
JOIN payments pay ON pay.order_id = o.id
JOIN shipments s ON s.order_id = o.id
WHERE o.status = 'completed'
GROUP BY c.prefecture, pc.name;
-- 実測 7276ms

-- === 対処1(部分的): 不要なJOINを外す + work_memを上げる ===
-- payments/shipmentsを外し、SET work_mem='64MB'でディスクスピルを止める
-- 実測 5224ms (Batches:1になりスピルは消えるが、まだ遅い)
--
-- ここで気づくべきこと: status='completed'は全体の90%を占めるため、
-- インデックスを足しても意味がない(ほぼ全件読むのでSeq Scanが正解のプラン)。
-- つまりこの遅さは「インデックス不足」ではなく「毎回ゼロから15,000,000行を
-- 集計し直している」こと自体が問題。

-- === 対処2(本質的な対処): マテリアライズドビューに逃がす ===
CREATE MATERIALIZED VIEW mv_prefecture_category_sales AS
SELECT c.prefecture, pc.name AS category, SUM(oi.quantity * oi.unit_price) AS revenue
FROM orders o
JOIN customers c ON c.id = o.customer_id
JOIN order_items oi ON oi.order_id = o.id
JOIN products p ON p.id = oi.product_id
JOIN product_categories pc ON pc.id = p.category_id
WHERE o.status = 'completed'
GROUP BY c.prefecture, pc.name;

-- 更新は日次バッチ等で REFRESH MATERIALIZED VIEW CONCURRENTLY mv_prefecture_category_sales;

-- === AFTER ===
EXPLAIN (ANALYZE, BUFFERS)
SELECT * FROM mv_prefecture_category_sales;
-- 実測 0.124ms
