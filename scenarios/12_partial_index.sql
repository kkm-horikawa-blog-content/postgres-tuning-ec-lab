-- シナリオ12: 偏った分布への部分インデックス
-- orders.statusは cancelled が全体の約1%しかない

-- === BEFORE ===
-- (シナリオ5で作った複合インデックスidx_orders_status_pref_orderedatがある状態でも)
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, customer_id, ordered_at, total_amount
FROM orders
WHERE status = 'cancelled'
ORDER BY ordered_at DESC
LIMIT 100;
-- 実測 175.6ms (Bitmap Heap Scan → Sort)

-- === FIX ===
CREATE INDEX idx_orders_cancelled_orderedat ON orders (ordered_at DESC) WHERE status = 'cancelled';

-- === AFTER ===
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, customer_id, ordered_at, total_amount
FROM orders
WHERE status = 'cancelled'
ORDER BY ordered_at DESC
LIMIT 100;
-- 実測 0.668ms (Index Scanのみ、Sort消滅。約263倍)

-- インデックスサイズ比較: 全件対象の複合インデックス86MB に対し、
-- 部分インデックスは360kB(約240分の1)。更新コストも小さい。
