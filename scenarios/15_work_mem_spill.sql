-- シナリオ15: work_mem不足によるディスクソート/ハッシュのスピル

-- === BEFORE (work_mem=4MB、コンテナのデフォルト寄り設定) ===
EXPLAIN (ANALYZE, BUFFERS)
SELECT customer_id, count(*) AS cnt
FROM access_logs
WHERE customer_id IS NOT NULL
GROUP BY customer_id
ORDER BY cnt DESC
LIMIT 20;
-- 実測 4919.0ms
-- "Planned Partitions: 4  Batches: 5 ... Disk Usage: 84896kB"
-- "Sort Method: external merge  Disk: 7640kB" ← ディスクにスピルしている証拠

-- === FIX ===
SET work_mem = '256MB';

-- === AFTER ===
EXPLAIN (ANALYZE, BUFFERS)
SELECT customer_id, count(*) AS cnt
FROM access_logs
WHERE customer_id IS NOT NULL
GROUP BY customer_id
ORDER BY cnt DESC
LIMIT 20;
-- 実測 2092.8ms (約2.35倍)
-- "Batches: 1  Memory Usage: 24601kB" ← スピルが消えている
