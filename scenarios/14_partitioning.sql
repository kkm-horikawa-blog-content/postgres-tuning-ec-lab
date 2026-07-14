-- シナリオ14: パーティショニングで大規模時系列テーブルの検索・削除を高速化
-- access_logs(2000万行)を月次RANGEパーティションのaccess_logs_by_monthと比較

-- === BEFORE: 特定月の検索(単一の巨大テーブル) ===
EXPLAIN (ANALYZE, BUFFERS)
SELECT count(*) FROM access_logs WHERE occurred_at >= '2026-06-01' AND occurred_at < '2026-07-01';
-- 実測 370.6ms (2000万行のSeq Scan)

-- === FIX: 月次RANGEパーティション化 + データ移行 ===
-- CREATE TABLE access_logs_y2026m06 PARTITION OF access_logs_by_month
--   FOR VALUES FROM ('2026-06-01') TO ('2026-07-01'); -- 他の月も同様に作成
-- INSERT INTO access_logs_by_month SELECT * FROM access_logs;

-- === AFTER: 同じ検索(パーティション済み) ===
EXPLAIN (ANALYZE, BUFFERS)
SELECT count(*) FROM access_logs_by_month WHERE occurred_at >= '2026-06-01' AND occurred_at < '2026-07-01';
-- 実測 46.3ms (Partition Pruningで対象月のパーティションだけをスキャン。約8倍)

-- === BEFORE: 古いデータの削除(単一テーブル) ===
EXPLAIN (ANALYZE, BUFFERS)
DELETE FROM access_logs WHERE occurred_at < '2024-08-01';
-- 実測 4131.1ms (48万行、Seq Scan + 1行ずつDELETE。VACUUMも別途必要)

-- === AFTER: 古いパーティションを丸ごと破棄 ===
ALTER TABLE access_logs_by_month DETACH PARTITION access_logs_y2024m07;
DROP TABLE access_logs_y2024m07;
-- 実測 46ms (約90倍。デッドタプルも発生しないためVACUUM不要)
