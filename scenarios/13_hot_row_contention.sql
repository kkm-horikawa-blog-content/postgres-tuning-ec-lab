-- シナリオ13: 同時アクセス数が増えるほど線形に劣化するロック競合
-- 人気商品1点の在庫を単一行で持ち、同時に大量の注文が引き当てる状況をpgbenchで再現

-- 準備: product_id=1 を「人気商品」として在庫を1行にまとめる
-- UPDATE inventories SET stock = 10000000 WHERE product_id = 1;

-- === BEFORE (bench/13_hotrow_before.sql) ===
-- UPDATE inventories SET stock = stock - 1 WHERE product_id = 1 AND stock > 0;
--
-- pgbench -c {1,8,32,64} -j {同数} -T 8 -f bench/13_hotrow_before.sql
-- concurrency=1  : tps=1529.94  latency avg=0.653 ms
-- concurrency=8  : tps=4455.26  latency avg=1.795 ms
-- concurrency=32 : tps=3303.87  latency avg=9.676 ms
-- concurrency=64 : tps=3295.77  latency avg=19.381 ms
-- → 同時実行数を上げてもTPSは頭打ち、レイテンシは同時実行数にほぼ比例して悪化

-- === FIX: 在庫を16バケットに分割 ===
-- INSERT INTO inventories (product_id, warehouse_id, stock)
-- SELECT 1, (SELECT id FROM warehouses ORDER BY id LIMIT 1), 1000000
-- FROM generate_series(1,15);

-- === AFTER (bench/13_hotrow_after.sql) ===
-- WITH bucket AS (
--   SELECT id FROM inventories
--   WHERE product_id = 1 AND stock > 0
--   ORDER BY random()
--   LIMIT 1
--   FOR UPDATE SKIP LOCKED
-- )
-- UPDATE inventories SET stock = stock - 1 WHERE id = (SELECT id FROM bucket);
--
-- concurrency=1  : tps=1211.60  latency avg=0.825 ms
-- concurrency=8  : tps=5362.94  latency avg=1.491 ms
-- concurrency=32 : tps=6628.56  latency avg=4.801 ms
-- concurrency=64 : tps=7293.11  latency avg=8.738 ms
-- → 同時実行数を上げるほどTPSが伸び続ける。concurrency=64でBeforeの約2.2倍・レイテンシ半分以下
