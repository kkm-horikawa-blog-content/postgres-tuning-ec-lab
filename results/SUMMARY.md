# 15シナリオ実測サマリー

全て `postgres:18-alpine` / `shared_buffers=128MB` / `work_mem=4MB`(デフォルト寄り) の同一コンテナ上で実測。数字は `results/*.txt` の生ログから転記(捏造なし)。

| # | シナリオ | Before | After | 倍率 | 対処 |
|---|---|---|---|---|---|
| 1 | FKにインデックスがない深いJOIN | 655.4 ms | 1.6 ms | 約400倍 | `orders.customer_id` / `order_items.order_id` にインデックス |
| 2 | 外部キー制約のない結合(coupon_code) | 65.7 ms | 27.8 ms | 約2.4倍 | `order_coupons.coupon_code` にインデックス |
| 3 | N+1 → バッチ取得(prefetch_related相当) | 4844 ms(80往復) | 63 ms(2往復) | 約77倍 | `product_id = ANY(...)` + インデックス |
| 4 | 不要JOIN + 繰り返し集計 | 7276 ms | 0.124 ms | 約58,000倍 | 不要JOIN削除 → 最終的にマテリアライズドビュー化 |
| 5 | 複合WHERE+ORDER BYの外部ソート | 119.8 ms | 0.465 ms | 約257倍 | `(status, shipping_prefecture, ordered_at DESC)` 複合インデックス |
| 6 | LIKE検索 → pg_trgm GIN | 2358.9 ms | 1339.5 ms | 約1.8倍 | GIN(trgm) + work_mem調整(lossy bitmap回避) |
| 7 | OFFSETページネーション → keyset | 318.0 ms | 0.330 ms | 約964倍 | `WHERE id > 前回ID` に書き換え(インデックス変更なし) |
| 8 | データ量に比例して劣化するCOUNT(*) | 569.2 ms | 0.049 ms | 約11,600倍 | `pg_class.reltuples` による概算件数 |
| 9 | 相関サブクエリ(N+1的) → LATERAL | 31906.2 ms | 1521.1 ms | 約21倍 | LATERAL JOIN書き換え + `(customer_id, ordered_at DESC)` 複合インデックス |
| 10 | 拡張統計でプランナ誤推定を補正 | 2403.0 ms | 829.0 ms | 約2.9倍 | `CREATE STATISTICS ... (mcv)` (Nested Loop→Hash Joinにプラン変化) |
| 11 | JSONB属性検索 → GIN(jsonb_path_ops) | 7.9 ms | 2.6 ms | 約3倍 | `attributes` にGIN(jsonb_path_ops) |
| 12 | 偏った分布への部分インデックス | 175.6 ms | 0.668 ms | 約263倍 | `WHERE status='cancelled'` の部分インデックス(サイズ86MB→360kB) |
| 13 | 同時アクセス数に比例して劣化するロック競合 | TPS 3296 / latency 19.4ms(c=64) | TPS 7293 / latency 8.7ms(c=64) | TPS約2.2倍・レイテンシ半分以下 | 在庫を16バケットに分割 + `FOR UPDATE SKIP LOCKED` |
| 14 | パーティショニング(検索/削除) | 検索370.6ms / 削除4131.1ms | 検索46.3ms / 削除46ms(DROP PARTITION) | 検索約8倍・削除約90倍 | 月次RANGEパーティション化 |
| 15 | work_mem不足によるディスクスピル | 4919.0 ms | 2092.8 ms | 約2.35倍 | セッション`work_mem`を4MB→256MBに |

## 誠実さのためのメモ

- 全て同一マシン・同一コンテナでの実測値。キャッシュの温まり具合で多少上下するため、記事には「実行のたびに多少ブレる」旨も明記する。
- シナリオ6・11は、合成データ(Fakerの種プール由来で文字列パターンが少ない/JSONBの値の種類が少ない)の影響で、本番相当のデータほど劇的な差にはならなかった。これは「インデックスを足せば必ず速くなるわけではなく、選択率(全体に対してどれだけ絞り込めるか)次第」という実務上重要な教訓でもあるため、素直にその通り書く。
- シナリオ4は「不要JOINを外す」「work_memを上げる」だけでは根本解決にならず、最終的に「そもそも毎回集計しない(マテリアライズドビュー)」に行き着いた。1つの遅いクエリに複数の原因が重なっているケースの実例として扱う。
