-- シナリオ8: データ量が増えるほど線形に劣化するCOUNT(*)問題
-- 「全123,456件」のような一覧画面の総件数表示は、テーブルが育つほど遅くなる

-- === BEFORE (正確な件数) ===
EXPLAIN (ANALYZE, BUFFERS)
SELECT count(*) FROM access_logs;
-- 実測 569.2ms (2000万行のSeq Scan)

-- === AFTER (概算件数) ===
-- 統計情報(ANALYZEで更新される推定行数)を使う。
-- 数件のズレは許容できる「だいたいの件数」表示に使う
EXPLAIN (ANALYZE, BUFFERS)
SELECT reltuples::bigint AS estimated_count FROM pg_class WHERE relname = 'access_logs';
-- 実測 0.049ms
