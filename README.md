# PostgreSQL EC Tuning Lab

kkm-mako.com向けのPostgreSQLパフォーマンスチューニング記事検証用リポジトリです。

## 概要

実務でよくあるDBパフォーマンス問題を Before（遅い）→ 原因 → 対処 → After（速い）の形で検証するための実験台を提供します。

**重要：** 本リポジトリは土台の提供のみで、実際のBefore/After実行と数値測定はユーザーが手動で行います。

## セットアップ

前提条件:
- Docker & Docker Compose
- Python 3.8+

最小限のセットアップで20テーブルのECドメインスキーマを構築し、スケール指定でデータを投入できます。

```bash
make up              # PostgreSQL起動
make schema          # スキーマを作成
make load SCALE=1000000  # SCALE=1000000でデータ投入
make psql            # PostgreSQLに接続
make down            # PostgreSQL停止
```

## スケール計算式

`--scale <N>`引数により各テーブルの行数が決定されます（`N=1000000`が基準）。

| テーブル | 計算式 | N=1M時の行数 |
|---|---|---|
| customers | N × 0.3 | 300,000 |
| addresses | N × 0.4 | 400,000 |
| products | N × 0.05 | 50,000 |
| product_images | N × 0.15 | 150,000 |
| inventories | N × 0.1 | 100,000 |
| product_categories | 固定 | 40 |
| product_tags | N × 0.08 | 80,000 |
| tags | 固定 | 500 |
| warehouses | 固定 | 15 |
| carts | N × 0.3 | 300,000 |
| cart_items | N × 0.6 | 600,000 |
| coupons | 固定 | 100 |
| orders | N × 5 | 5,000,000 |
| order_items | N × 15 | 15,000,000 |
| order_coupons | N × 0.5 | 500,000 |
| payments | N × 5 | 5,000,000 |
| shipments | N × 5 | 5,000,000 |
| reviews | N × 2 | 2,000,000 |
| review_comments | N × 3 | 3,000,000 |
| access_logs | N × 20 | 20,000,000 |

## テーブル一覧

### 顧客関連
1. **customers** - 顧客情報（ID, 名前, メール, 都道府県, セグメント）
2. **addresses** - 配送先住所（顧客1人あたり1〜3件）

### 商品関連
3. **product_categories** - 商品カテゴリ（2階層）
4. **products** - 商品マスタ（価格, 属性JSON）
5. **product_images** - 商品画像（商品1つあたり2〜5枚）
6. **tags** - タグマスタ（〜500個）
7. **product_tags** - 商品タグ関連（商品1つあたり1〜4タグ）

### 在庫関連
8. **warehouses** - 倉庫マスタ（〜15個）
9. **inventories** - 在庫（ロック競合デモ用に50の人気商品を集約）

### ショッピングカート
10. **carts** - カート
11. **cart_items** - カート内の商品

### クーポン
12. **coupons** - クーポンマスタ

### 注文関連
13. **orders** - 注文（status分布: completed 90%, pending 5%, refunded 4%, cancelled 1%）
14. **order_items** - 注文明細（注文1件あたり1〜5明細）
15. **order_coupons** - 注文に適用されたクーポン（〜10%の注文に適用）

### 配送・決済
16. **payments** - 支払い情報（1:1）
17. **shipments** - 配送情報（1:1）

### レビュー
18. **reviews** - 商品レビュー
19. **review_comments** - レビューへの返信（レビュー1件あたり0〜3件）

### アクセスログ
20. **access_logs** - 過去2年間のアクセスログ（月ごとに均等分散）
21. **access_logs_by_month** - パーティション版（空の構造のみ）

## 設計の特徴

- **意図的にインデックスなし**: PK/UNIQUE制約による自動インデックスのみ。チューニング記事のBeforeシナリオを再現
- **種プール増幅方式**: Faker生成とランダムサンプリング組み合わせで数千万行を高速投入
- **現実的なデータ分布**: ステータス偏り、都道府県相関、人気商品集約など業務的な偏りを再現
- **パーティション準備**: access_logs_by_monthで月次パーティショニング検証の下準備

## ローカル接続

```bash
make psql
# または
psql -h localhost -p 5455 -U lab -d ectuning
```

PostgreSQL設定（docker-compose.yml）:
- `shared_buffers=128MB`
- `work_mem=4MB`
- `track_io_timing=on`
- `effective_cache_size=1GB`

（本番巨大インスタンスではなく、普通のDB環境を再現）

## 実測結果

`results/SUMMARY.md` に15シナリオの実測値一覧があります。個別の生ログ(EXPLAIN出力)は `results/*.txt`、各シナリオの再現SQLは `scenarios/*.sql` にあります。

## DBeaverで再現してスクリーンショットを撮る

### 1. 接続設定(最初の1回だけ)

DBeaverで「新しい接続」→ PostgreSQL を選択し、以下を入力します。

| 項目 | 値 |
|---|---|
| Host | `localhost` |
| Port | `5455` |
| Database | `ectuning` |
| Username | `lab` |
| Password | `lab` |

接続テストが通ったら保存してください。`make up` でコンテナが起動している必要があります。

### 2. 基本操作: SQLエディタと実行計画の見方

1. 接続を選んだ状態で `SQL Editor → New SQL Script` を開く
2. 各シナリオの `-- === BEFORE ===` の下のSQLを貼り付ける
3. カーソルをそのSQL文の中に置いた状態で `Ctrl+Enter`(単文実行)ではなく、**実行計画付きで実行**したい場合は SQL文の頭に `EXPLAIN (ANALYZE, BUFFERS)` が付いているものをそのまま実行する
4. 結果パネルの下に出る「Explain plan」タブ(または `Execution Plan` タブ)をクリックすると、Seq Scan/Index Scan/Sort/Nested Loopなどがツリー表示・図示される。ここをスクリーンショットする
5. `scenarios/*.sql` の `-- === FIX ===` のSQLを実行してインデックス等を作成する
6. 同じBEFOREのSQLをもう一度実行し、Explain plainタブが変化していることを確認・スクリーンショットする(`-- === AFTER ===` に実測値のコメントあり)

### 3. シナリオ別の注意点

ほとんどのシナリオは「BEFORE実行 → FIX実行 → 同じSQLをAFTERとして再実行」で再現できますが、一部だけ注意が必要です。

- **既にすべての対処(インデックス等)が適用済みの状態で `make load` している場合**: 現在のDBは筆者がBEFORE→AFTERを一通り実行し終えた状態(=全て対処済み)です。BEFOREの状態を再現してスクリーンショットを撮りたい場合は、対応する `DROP INDEX` / `DROP STATISTICS` / `DROP MATERIALIZED VIEW` を先に実行してから同じSQLを流し、確認後に `scenarios/*.sql` の `FIX` を再実行して元に戻してください(索引名は各 `scenarios/*.sql` に記載)。
- **シナリオ4(マテリアライズドビュー)**: `DROP MATERIALIZED VIEW mv_prefecture_category_sales;` でBEFORE状態に戻せます。
- **シナリオ9・10**: 追加した複合インデックス/拡張統計をそれぞれ `DROP INDEX idx_orders_customer_orderedat;` / `DROP STATISTICS stx_orders_pref_mcv;` + `ANALYZE orders;` で外せます。
- **シナリオ13(同時アクセス)**: DBeaverのExplain plainでは再現できません。ターミナルで `bench/13_hotrow_before.sql` / `bench/13_hotrow_after.sql` を `pgbench` に渡して実行し、ターミナルの出力(tps・latency average)をキャプチャしてください。
  ```bash
  docker compose exec postgres pgbench -U lab -d ectuning -c 32 -j 32 -T 8 -f /path/to/13_hotrow_before.sql
  ```
- **シナリオ14(パーティショニング/削除)**: `DELETE FROM access_logs WHERE occurred_at < '2024-08-01'` は既に1回実行済みで2024年7月分のデータは実際に削除されています。同じ規模の削除をもう一度見せたい場合は、別の月(例: `occurred_at >= '2024-08-01' AND occurred_at < '2024-09-01'`)に対して同じ手順(モノリシックのDELETE vs `access_logs_by_month` の該当パーティションを `DETACH PARTITION` + `DROP TABLE`)を実行してください。

