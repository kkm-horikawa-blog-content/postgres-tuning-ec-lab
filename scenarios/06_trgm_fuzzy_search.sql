-- シナリオ6: LIKE全文検索 → pg_trgm + GIN
-- 選択率(全体のうちどれだけ絞り込めるか)が効果を大きく左右する例として、
-- access_logs(2000万行)のuser_agentに対する約1%選択率の検索で計測。

-- === BEFORE ===
EXPLAIN (ANALYZE, BUFFERS)
SELECT id FROM access_logs WHERE user_agent ILIKE '%Mozilla 42%';
-- 実測 2358.9ms (Parallel Seq Scan)

-- === FIX ===
CREATE EXTENSION IF NOT EXISTS pg_trgm; -- 本番でも実際に使っている拡張
CREATE INDEX idx_access_logs_useragent_trgm ON access_logs USING gin (user_agent gin_trgm_ops);

-- === AFTER ===
-- work_memが小さいとBitmap Heap Scanがlossy(ページ単位の再チェック)になり
-- 効果が薄れるため、大きめのwork_memと合わせて評価する
SET work_mem = '64MB';
EXPLAIN (ANALYZE, BUFFERS)
SELECT id FROM access_logs WHERE user_agent ILIKE '%Mozilla 42%';
-- 実測 1339.5ms (約1.8倍。1%程度の選択率ではGINの効果は限定的というのも重要な学び)
