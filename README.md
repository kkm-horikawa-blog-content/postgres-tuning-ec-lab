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
