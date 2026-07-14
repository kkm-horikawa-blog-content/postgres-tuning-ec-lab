-- シナリオ7: OFFSETページネーションの劣化 → keyset方式
-- インデックスは変えず、クエリの書き方だけを変える

-- === BEFORE (OFFSET) ===
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, product_id, rating, created_at
FROM reviews
ORDER BY id
OFFSET 1900000 LIMIT 20;
-- 実測 318.0ms (190万行を読み飛ばしてから20件返す)

-- === AFTER (keyset / シーク方式) ===
-- 直前のページの最後のidを覚えておき、そこから続きを取る
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, product_id, rating, created_at
FROM reviews
WHERE id > 1900000
ORDER BY id
LIMIT 20;
-- 実測 0.330ms (読み飛ばしが発生しない)
